add_executable(oran_cu main.cpp)
set_target_properties(oran_cu PROPERTIES OUTPUT_NAME oran-cu)
target_link_libraries(oran_cu PRIVATE oran::common oran::options)
install(TARGETS oran_cu RUNTIME DESTINATION bin)
