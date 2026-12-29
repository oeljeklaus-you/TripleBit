# Validation-only append to the exact candidate friend source.
add_executable(adaptive_posting_fixture tests-private/adaptive_posting.cpp)
target_include_directories(adaptive_posting_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(adaptive_posting_fixture PRIVATE triplebit_core)
