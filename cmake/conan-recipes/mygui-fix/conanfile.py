from conan import ConanFile
from conan.tools.files import get, collect_libs, replace_in_file
from conan.tools.cmake import CMakeToolchain, CMake, CMakeDeps, cmake_layout
import os


def _replace_in_file_if_exists(conanfile, file_path, search, replace):
    if os.path.exists(file_path):
        replace_in_file(conanfile, file_path, search, replace)


class MyGUIConan(ConanFile):
    name = "mygui"
    license = "MIT"
    url = "https://github.com/AnotherFoxGuy/conan-MyGUI"
    description = "Fast, flexible and simple GUI."
    settings = "os", "compiler", "build_type", "arch"
    options = {"system_ogre": [True, False]}
    default_options = {"system_ogre": False}

    def layout(self):
        cmake_layout(self)

    def requirements(self):
        if not self.options.system_ogre:
            self.requires("ogre3d/[>=1 <15]@anotherfoxguy/stable")
            # zlib 1.3's zutil.h has a stale fdopen() macro workaround that
            # conflicts with modern macOS SDKs; 1.3.2 (already used elsewhere
            # in this project's dependency graph) doesn't have this issue.
            self.requires("zlib/1.3.2", override=True)

    def build_requirements(self):
        self.tool_requires("cmake/[>=3.22 <4]")

    def source(self):
        get(self, **self.conan_data["sources"][self.version], strip_root=True)

    def generate(self):
        tc = CMakeToolchain(self)
        tc.variables["MYGUI_BUILD_DEMOS"] = "OFF"
        tc.variables["MYGUI_BUILD_DOCS"] = "OFF"
        tc.variables["MYGUI_BUILD_TEST_APP"] = "OFF"
        tc.variables["MYGUI_BUILD_PLUGINS"] = "OFF"
        tc.variables["MYGUI_BUILD_TOOLS"] = "OFF"
        tc.variables["MYGUI_RENDERSYSTEM"] = "3"
        if self.settings.os == "Macos":
            # MyGUIEngine defaults to a shared build, which on macOS means an
            # Apple .framework bundle. conan's collect_libs() (used in
            # package_info() below) can't turn that into a linkable -l flag,
            # so the final RoR link silently drops MyGUIEngine's symbols
            # entirely. Static avoids the framework question altogether.
            tc.variables["MYGUI_STATIC"] = "TRUE"
        tc.generate()
        deps = CMakeDeps(self)
        deps.generate()

    def _patch_sources(self):
        replace_in_file(self,
            os.path.join(self.source_folder, "MyGUIEngine/CMakeLists.txt"),
            "${FREETYPE_LIBRARIES}",
            "freetype",
        )
        replace_in_file(self,
            os.path.join(self.source_folder, "CMake/Dependencies.cmake"),
            "find_package(OGRE_Old)",
            "find_package(OGRE CONFIG)",
        )
        replace_in_file(self,
            os.path.join(self.source_folder, "Platforms/Ogre/OgrePlatform/CMakeLists.txt"),
            "${OGRE_LIBRARIES}",
            "OGRE::OGRE",
        )
        # Ogre::OrientationMode/OR_DEGREE_90/getOrientationMode() (mobile/tablet
        # screen-rotation support) were removed in OGRE 14, along with the
        # OGRE_NO_VIEWPORT_ORIENTATIONMODE feature macro this code guards on.
        # An undefined macro reads as 0 in an #if, so the guard now silently
        # compiles the removed-API branch. RoR is desktop-only (no rotation),
        # so just drop the dead branch.
        replace_in_file(self,
            os.path.join(self.source_folder, "Platforms/Ogre/OgrePlatform/src/MyGUI_OgreRenderManager.cpp"),
            """#if OGRE_VERSION >= MYGUI_DEFINE_VERSION(1, 7, 0) && OGRE_NO_VIEWPORT_ORIENTATIONMODE == 0
			Ogre::OrientationMode orient = port->getOrientationMode();
			if (orient == Ogre::OR_DEGREE_90 || orient == Ogre::OR_DEGREE_270)
				setViewSize(port->getActualHeight(), port->getActualWidth());
			else
				setViewSize(port->getActualWidth(), port->getActualHeight());
#else
			setViewSize(port->getActualWidth(), port->getActualHeight());
#endif""",
            "\t\t\tsetViewSize(port->getActualWidth(), port->getActualHeight());",
        )
        # This file no longer exists as of MyGUI 3.4.1 (recipe was written
        # against 3.4.0's layout); nothing to patch in that case.
        _replace_in_file_if_exists(self,
            os.path.join(self.source_folder, "CMake/Utils/PrecompiledHeader.cmake"),
            "if (MSVC)",
            """
            target_precompile_headers(${TARGET} PRIVATE ${SRC_FILE})
            if (0)
            """,
        )

    def build(self):
        self._patch_sources()
        cmake = CMake(self)
        cmake.configure()
        cmake.build()

    def package(self):
        cmake = CMake(self)
        cmake.install()

    def package_info(self):
        self.cpp_info.set_property("cmake_module_file_name", "MyGUI")
        self.cpp_info.set_property("cmake_module_target_name", "MyGUI::MyGUI")
        self.cpp_info.set_property("cmake_file_name", "MyGUI")
        self.cpp_info.set_property("cmake_target_name", "MyGUI::MyGUI")
        self.cpp_info.includedirs = ['include/MYGUI']
        # Directories where libraries can be found
        self.cpp_info.libdirs = ['lib', f'lib/{self.settings.build_type}']
        self.cpp_info.libs = collect_libs(self)

    def package_id(self):
        if not self.info.options.system_ogre:
            self.info.requires["ogre3d"].full_recipe_mode()
