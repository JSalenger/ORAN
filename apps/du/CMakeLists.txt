add_executable(oran_du main.cpp)
set_target_properties(oran_du PROPERTIES OUTPUT_NAME oran-du)
target_link_libraries(oran_du PRIVATE oran::common oran::options)
install(TARGETS oran_du RUNTIME DESTINATION bin)
