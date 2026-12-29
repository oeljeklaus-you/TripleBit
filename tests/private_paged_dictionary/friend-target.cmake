# Validation-only append to the exact candidate friend source.
add_executable(s4_paged_dictionary_fixture tests-private/paged_dictionary.cpp)
target_include_directories(s4_paged_dictionary_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(s4_paged_dictionary_fixture PRIVATE triplebit_core)
