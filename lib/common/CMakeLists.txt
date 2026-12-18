add_library(oran_common
  src/version.cpp)
add_library(oran::common ALIAS oran_common)

target_include_directories(oran_common PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>)
target_compile_definitions(oran_common PRIVATE
  ORAN_VERSION_STRING="${PROJECT_VERSION}")
target_link_libraries(oran_common PRIVATE oran::options)
