# The library and nothing else, for projects that fetch KaHyPar
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

# Sources without .git (Nix, tarballs) can pass the SHA1
if(NOT KAHYPAR_VERSION_GIT_SHA1)
  include(GetGitRevisionDescription)
  get_git_head_revision(KAHYPAR_VERSION_GIT_REFSPEC KAHYPAR_VERSION_GIT_SHA1)
endif()
configure_file(${PROJECT_SOURCE_DIR}/kahypar/git_revision.h.in ${PROJECT_BINARY_DIR}/kahypar/git_revision.h)

add_library(kahypar ../libkahypar.cc)
set_target_properties(kahypar PROPERTIES
  CXX_STANDARD 17
  CXX_STANDARD_REQUIRED ON
  CXX_VISIBILITY_PRESET hidden
  VISIBILITY_INLINES_HIDDEN ON
  PUBLIC_HEADER ${PROJECT_SOURCE_DIR}/include/libkahypar.h)
target_include_directories(kahypar
  PUBLIC
    $<BUILD_INTERFACE:${PROJECT_SOURCE_DIR}/include>
    $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)
target_include_directories(kahypar SYSTEM PRIVATE
  ${PROJECT_SOURCE_DIR}
  ${PROJECT_SOURCE_DIR}/external_tools
  ${PROJECT_SOURCE_DIR}/external_tools/kahypar-shared-resources
  ${PROJECT_SOURCE_DIR}/external_tools/mini_deps
  ${PROJECT_BINARY_DIR})
target_compile_definitions(kahypar PRIVATE KAHYPAR_BUILD KAHYPAR_LIBRARY_ONLY KAHYPAR_INPUT_VALIDATION)
if(BUILD_SHARED_LIBS)
  target_compile_definitions(kahypar PRIVATE KAHYPAR_BUILD_SHARED)
else()
  target_compile_definitions(kahypar PUBLIC KAHYPAR_BUILD_STATIC)
endif()

set(KAHYPAR_CMAKE_DIR ${CMAKE_INSTALL_LIBDIR}/cmake/kahypar)
install(TARGETS kahypar EXPORT kahyparTargets
  RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
  LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
  ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
  PUBLIC_HEADER DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
install(EXPORT kahyparTargets FILE kahyparConfig.cmake DESTINATION ${KAHYPAR_CMAKE_DIR})
export(TARGETS kahypar FILE ${PROJECT_BINARY_DIR}/kahyparConfig.cmake)
write_basic_package_version_file(${PROJECT_BINARY_DIR}/kahyparConfigVersion.cmake COMPATIBILITY SameMajorVersion)
install(FILES ${PROJECT_BINARY_DIR}/kahyparConfigVersion.cmake DESTINATION ${KAHYPAR_CMAKE_DIR})
install(FILES ${PROJECT_SOURCE_DIR}/LICENSE.txt DESTINATION ${CMAKE_INSTALL_DATADIR}/licenses/kahypar)

if(CMAKE_SOURCE_DIR STREQUAL PROJECT_SOURCE_DIR)
  include(CTest)
  if(BUILD_TESTING)
    add_subdirectory(${PROJECT_SOURCE_DIR}/tests/standalone ${PROJECT_BINARY_DIR}/tests)
  endif()
endif()
