# Append only to independent test-overlay staging copies, never product source.
add_executable(s2_dictionary_fixture tests-private/dictionary_sharing.cpp)
target_include_directories(s2_dictionary_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(s2_dictionary_fixture PRIVATE triplebit_core)
