# Only appended to independent test-overlay staging copies.
add_executable(s3_edit_copy_fixture tests-private/edit_copy.cpp)
target_include_directories(s3_edit_copy_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(s3_edit_copy_fixture PRIVATE triplebit_core)
