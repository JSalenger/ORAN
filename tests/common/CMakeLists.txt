add_executable(common_test version_test.cpp)
target_link_libraries(common_test PRIVATE oran::common oran::options GTest::gtest_main)
gtest_discover_tests(common_test)
