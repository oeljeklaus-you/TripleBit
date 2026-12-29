# Validation-only append to the exact candidate friend source.
add_executable(swar_id_decode_fixture tests-private/swar_decode.cpp)
target_include_directories(swar_id_decode_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(swar_id_decode_fixture PRIVATE triplebit_core)
