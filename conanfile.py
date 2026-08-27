import os
from conan import ConanFile
from conan.tools.cmake import CMakeToolchain, CMakeDeps
from conan.tools.files import copy

class RoR(ConanFile):
    name = "Rigs of Rods"
    settings = "os", "compiler", "build_type", "arch"
    default_options = {
        "ogre3d*:resourcemanager_strict": "off",
        "ogre3d*:profiling": "True"
    }

    def layout(self):
        self.folders.generators = os.path.join(self.folders.build, "generators")

    def requirements(self):
        if self.settings.os == "Macos":
            # Upstream forces AS_MAX_PORTABILITY on every Apple arm64 target,
            # which rejects almost all of RoR's native-calling-convention
            # script API registrations. See cmake/conan-recipes/angelscript-macos.
            self.requires("angelscript/2.35.1@rigsofrods/macos", force=True)
        else:
            self.requires("angelscript/2.35.1")
        self.requires("discord-rpc/3.4.0@anotherfoxguy/stable")
        self.requires("libcurl/8.2.1")
        self.requires("fmt/12.2.0")
        # anotherfoxguy's 3.4.1 recipe still patches CMake/Utils/PrecompiledHeader.cmake,
        # a file that no longer exists as of MyGUI 3.4.1 (recipe was written for 3.4.0's
        # layout). See cmake/conan-recipes/mygui-fix.
        self.requires("mygui/3.4.1@rigsofrods/custom", force=True)
        self.requires("ogre3d-caelum/2025.10@anotherfoxguy/stable")
        self.requires("ogre3d-pagedgeometry/2025.10@anotherfoxguy/stable")
        if self.settings.os == "Macos":
            # anotherfoxguy's package only builds the Windows-only D3D9/D3D11
            # rendersystems and assumes the Xcode generator for framework
            # bundling, both broken on macOS. See cmake/conan-recipes/ogre3d-macos.
            self.requires("ogre3d/14.5.2@rigsofrods/macos", force=True)
        else:
            self.requires("ogre3d/14.5.2@anotherfoxguy/stable", force=True)
        self.requires("ois/1.4.1@rigsofrods/custom")
        self.requires("openal-soft/1.24.3")
        self.requires("openssl/3.6.3", force=True)
        self.requires("rapidjson/cci.20230929", force=True)
        self.requires("socketw/3.11.0@anotherfoxguy/stable")

        self.requires("jasper/4.2.4", override=True)
        self.requires("libpng/1.6.58", override=True)
        self.requires("libwebp/1.6.0", override=True)
        self.requires("zlib/1.3.2", override=True)
        self.requires("zziplib/0.13.78@anotherfoxguy/stable", override=True)

    def generate(self):
        tc = CMakeToolchain(self)
        tc.generate()
        deps = CMakeDeps(self)
        deps.generate()
        if self.settings.os == "Windows" and self.settings.build_type == "Release":
            deps.configuration = "RelWithDebInfo"
            deps.generate()

        for dep in self.dependencies.values():
            for f in dep.cpp_info.bindirs:
                self.cp_data(f)
            for f in dep.cpp_info.libdirs:
                self.cp_data(f)

    def cp_data(self, src):
        bindir = os.path.join(self.build_folder, "bin")
        copy(self, "*.dll", src, bindir, False)
        copy(self, "*.so*", src, bindir, False)
