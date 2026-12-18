cmake_minimum_required(VERSION 3.22)

project(oran
  VERSION 0.1.0
  DESCRIPTION "Open source O-RAN CU and DU"
  LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(ORAN_BUILD_TESTS "Build unit tests" ON)
option(ORAN_WARNINGS_AS_ERRORS "Treat compiler warnings as errors" OFF)
option(ORAN_ENABLE_SANITIZERS "Build with AddressSanitizer and UBSan" OFF)

list(APPEND CMAKE_MODULE_PATH ${CMAKE_CURRENT_SOURCE_DIR}/cmake)
include(OranCompilerOptions)

add_subdirectory(lib)
add_subdirectory(apps)

if(ORAN_BUILD_TESTS)
  enable_testing()
  add_subdirectory(tests)
endif()
