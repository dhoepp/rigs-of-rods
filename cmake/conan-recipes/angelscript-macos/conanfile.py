from conan import ConanFile
from conan.tools.build import valid_min_cppstd
from conan.tools.cmake import CMake, CMakeToolchain, cmake_layout
from conan.tools.files import apply_conandata_patches, get, export_conandata_patches, load, replace_in_file, rmdir, save
from conan.tools.microsoft import is_msvc
import os
import re

required_conan_version = ">=1.53.0"


class AngelScriptConan(ConanFile):
    name = "angelscript"
    description = (
        "An extremely flexible cross-platform scripting library designed to "
        "allow applications to extend their functionality through external scripts."
    )
    license = "Zlib"
    url = "https://github.com/conan-io/conan-center-index"
    homepage = "http://www.angelcode.com/angelscript"
    topics = ("angelcode", "embedded", "scripting", "language", "compiler", "interpreter")

    package_type = "library"
    settings = "os", "arch", "compiler", "build_type"
    options = {
        "shared": [False, True],
        "fPIC": [False, True],
        "no_exceptions": [False, True],
    }
    default_options = {
        "shared": False,
        "fPIC": True,
        "no_exceptions": False,
    }

    short_paths = True

    def export_sources(self):
        export_conandata_patches(self)

    def config_options(self):
        if self.settings.os == "Windows":
            del self.options.fPIC

    def configure(self):
        if self.options.shared:
            self.options.rm_safe("fPIC")

    def layout(self):
        cmake_layout(self, src_folder="src")

    def source(self):
        # Website blocks default user agent string.
        get(
            self,
            **self.conan_data["sources"][self.version],
            destination=self.source_folder,
            headers={"User-Agent": "ConanCenter"},
            strip_root=True,
        )

    def _patch_sources_macos_arm64(self):
        # Upstream's as_config.h forces AS_MAX_PORTABILITY for *every* Apple
        # arm64 target (Mac or iOS alike) - it dates back to early iPhone
        # arm64 devices ("iPhone 5S+" in the comment) and was never revisited
        # for Apple Silicon Macs. Under AS_MAX_PORTABILITY, AngelScript only
        # accepts asCALL_GENERIC registrations; every RegisterObjectMethod/
        # RegisterGlobalFunction call using a native calling convention
        # (asCALL_CDECL, asCALL_THISCALL, asCALL_CDECL_OBJFIRST, ...) fails
        # with asNOT_SUPPORTED instead. RoR registers its entire script API
        # (terrain scripts, vehicle scripts, gameplay scripts, ...) with
        # native calling conventions, so on macOS arm64 this broke ~all of
        # it silently (each failure just logs and the registration is
        # skipped - nothing crashes, scripts just can't call into the
        # engine).
        #
        # Apple Silicon uses the same AAPCS64 calling convention as Linux
        # arm64, where AngelScript's native calling implementation
        # (as_callfunc_arm64.cpp + as_callfunc_arm64_gcc.S, already compiled
        # into this same build for Linux arm64) works. So instead of
        # AS_MAX_PORTABILITY, define AS_ARM64 with the same companion
        # defines used on Linux's `__aarch64__` branch (as_config.h) to
        # route Apple arm64 through that already-proven native path.
        # The SDK zip from angelcode.com ships this file with CRLF line endings;
        # normalize to LF first so a plain \n-based replace_in_file is reliable
        # (this file isn't touched by the apple-clang portability patch above,
        # so normalizing it here doesn't interact with that patch).
        config_h = os.path.join(self.source_folder, "angelscript", "source", "as_config.h")
        content = load(self, config_h)
        content = content.replace("\r\n", "\n")
        save(self, config_h, content)

        replace_in_file(
            self,
            config_h,
            "\t\t\t// The IPhone 5S+ uses an ARM64 processor\n"
            "\n"
            "\t\t\t// AngelScript currently doesn't support native calling\n"
            "\t\t\t// for 64bit ARM processors so it's necessary to turn on\n"
            "\t\t\t// portability mode\n"
            "\t\t\t#define AS_MAX_PORTABILITY\n",
            "\t\t\t// Apple Silicon (M1+) and other Apple arm64 targets: see\n"
            "\t\t\t// angelscript-macos conan recipe for why this isn't\n"
            "\t\t\t// AS_MAX_PORTABILITY like upstream - Apple arm64 uses the\n"
            "\t\t\t// same AAPCS64 convention as Linux arm64, where AngelScript's\n"
            "\t\t\t// native calling already works, so route through that instead.\n"
            "\t\t\t#define AS_ARM64\n"
            "\n"
            "\t\t\t#undef GNU_STYLE_VIRTUAL_METHOD\n"
            "\t\t\t#undef AS_NO_THISCALL_FUNCTOR_METHOD\n"
            "\n"
            "\t\t\t#define HAS_128_BIT_PRIMITIVES\n"
            "\n"
            "\t\t\t#define CDECL_RETURN_SIMPLE_IN_MEMORY\n"
            "\t\t\t#define STDCALL_RETURN_SIMPLE_IN_MEMORY\n"
            "\t\t\t#define THISCALL_RETURN_SIMPLE_IN_MEMORY\n"
            "\n"
            "\t\t\t#undef THISCALL_RETURN_SIMPLE_IN_MEMORY_MIN_SIZE\n"
            "\t\t\t#undef CDECL_RETURN_SIMPLE_IN_MEMORY_MIN_SIZE\n"
            "\t\t\t#undef STDCALL_RETURN_SIMPLE_IN_MEMORY_MIN_SIZE\n"
            "\n"
            "\t\t\t#define THISCALL_RETURN_SIMPLE_IN_MEMORY_MIN_SIZE 5\n"
            "\t\t\t#define CDECL_RETURN_SIMPLE_IN_MEMORY_MIN_SIZE    5\n"
            "\t\t\t#define STDCALL_RETURN_SIMPLE_IN_MEMORY_MIN_SIZE  5\n",
        )

        # as_callfunc_arm64_gcc.S also needs its CFI (call-frame-info) unwind
        # directives stripped on Apple's assembler - Apple's `as` doesn't
        # support .cfi_* the way the Linux/GNU assembler this file was written
        # for does. The apple-clang patch above already strips the (separate)
        # ELF-only `.type` directives; this handles the CFI ones the same way.
        callfunc_s = os.path.join(self.source_folder, "angelscript", "source", "as_callfunc_arm64_gcc.S")
        content = load(self, callfunc_s)
        content = content.replace("\r\n", "\n")
        lines = content.split("\n")
        out_lines = []
        for line in lines:
            if line.strip().startswith(".cfi_"):
                out_lines.append("#ifndef __APPLE__")
                out_lines.append(line)
                out_lines.append("#endif")
            else:
                out_lines.append(line)
        content = "\n".join(out_lines)

        # This file was written for the Linux/GNU ELF ABI, where C symbols
        # aren't underscore-prefixed. Mach-O (Apple's linker) requires every
        # C-visible symbol to start with an underscore, so as written the
        # linker can never find these entry points on Apple - prefix the
        # .global declarations, their label definitions, and internal `bl`
        # references. \b boundaries keep this from matching CallARM64 inside
        # CallARM64Double/Float/etc (word chars either side, so no boundary).
        for symbol in ("GetHFAReturnDouble", "GetHFAReturnFloat", "CallARM64Ret128",
                        "CallARM64RetInMemory", "CallARM64Double", "CallARM64Float", "CallARM64"):
            content = re.sub(r"\b" + symbol + r"\b", "_" + symbol, content)

        save(self, callfunc_s, content)

    def generate(self):
        tc = CMakeToolchain(self)
        tc.variables["AS_NO_EXCEPTIONS"] = self.options.no_exceptions
        if not valid_min_cppstd(self, 11):
            tc.variables["CMAKE_CXX_STANDARD"] = 11
        # Honor BUILD_SHARED_LIBS from conan_toolchain (see https://github.com/conan-io/conan/issues/11840)
        tc.cache_variables["CMAKE_POLICY_DEFAULT_CMP0077"] = "NEW"
        tc.generate()

    def build(self):
        apply_conandata_patches(self)
        if self.settings.os == "Macos" and "arm" in str(self.settings.arch):
            self._patch_sources_macos_arm64()
        cmake = CMake(self)
        cmake.configure(build_script_folder=os.path.join(self.source_folder, "angelscript", "projects", "cmake"))
        cmake.build()

    def _extract_license(self):
        header = load(self, os.path.join(self.source_folder, "angelscript", "include", "angelscript.h"))
        return header[header.find("/*", 1) + 3 : header.find("*/", 1)]

    def package(self):
        save(self, os.path.join(self.package_folder, "licenses", "LICENSE"), self._extract_license())
        cmake = CMake(self)
        cmake.install()
        rmdir(self, os.path.join(self.package_folder, "lib", "cmake"))

    def package_info(self):
        self.cpp_info.set_property("cmake_file_name", "Angelscript")
        self.cpp_info.set_property("cmake_target_name", "Angelscript::angelscript")
        postfix = "d" if is_msvc(self) and self.settings.build_type == "Debug" else ""
        # TODO: back to global scope in conan v2 once cmake_find_package* generators removed
        self.cpp_info.components["_angelscript"].libs = [f"angelscript{postfix}"]
        if self.settings.os in ("Linux", "FreeBSD", "SunOS"):
            self.cpp_info.components["_angelscript"].system_libs.extend(["m", "pthread"])

        # TODO: to remove in conan v2 once cmake_find_package* generators removed
        self.cpp_info.names["cmake_find_package"] = "Angelscript"
        self.cpp_info.names["cmake_find_package_multi"] = "Angelscript"
        self.cpp_info.components["_angelscript"].names["cmake_find_package"] = "angelscript"
        self.cpp_info.components["_angelscript"].names["cmake_find_package_multi"] = "angelscript"
        self.cpp_info.components["_angelscript"].set_property("cmake_target_name", "Angelscript::angelscript")
