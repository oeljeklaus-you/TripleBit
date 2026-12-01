cmake_minimum_required(VERSION 3.20)
project(TripleBit VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_EXTENSIONS OFF)
find_package(Threads REQUIRED)
add_library(triplebit_core syntax.cpp storage.cpp scan.cpp parallel_scan.cpp query_workers.cpp execution.cpp algebra.cpp rdf_value.cpp sparql_update.cpp snapshot.cpp)
target_link_libraries(triplebit_core PUBLIC Threads::Threads)
target_compile_features(triplebit_core PUBLIC cxx_std_20)
target_include_directories(triplebit_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")
add_executable(triplebit main.cpp)
target_link_libraries(triplebit PRIVATE triplebit_core)

include(CTest)
if(BUILD_TESTING)
    add_executable(triplebit_tests tests/engine.cpp)
    target_link_libraries(triplebit_tests PRIVATE triplebit_core)
    add_test(NAME engine COMMAND triplebit_tests)
endif()

include(GNUInstallDirs)
install(TARGETS triplebit RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}")

add_executable(triplebit_bench EXCLUDE_FROM_ALL tests/benchmark.cpp)
target_link_libraries(triplebit_bench PRIVATE triplebit_core)
