# Test-overlay only; two independent processes, no product target changes.
add_executable(delta_caps_fixture tests-private/posting_delta.cpp)
target_include_directories(delta_caps_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(delta_caps_fixture PRIVATE triplebit_core)
add_executable(delta_degree_fixture tests-private/posting_degree.cpp)
target_include_directories(delta_degree_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(delta_degree_fixture PRIVATE triplebit_core)
