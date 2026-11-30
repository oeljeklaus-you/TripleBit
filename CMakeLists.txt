cmake_minimum_required(VERSION 3.20)
project(TripBit VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_EXTENSIONS OFF)
find_package(Threads REQUIRED)
add_library(tripbit_core syntax.cpp storage.cpp scan.cpp parallel_scan.cpp execution.cpp snapshot.cpp)
target_link_libraries(tripbit_core PUBLIC Threads::Threads)
target_compile_features(tripbit_core PUBLIC cxx_std_20)
target_include_directories(tripbit_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")
add_executable(tripbit main.cpp)
target_link_libraries(tripbit PRIVATE tripbit_core)

include(CTest)
if(BUILD_TESTING)
    add_executable(tripbit_tests tests/engine.cpp)
    target_link_libraries(tripbit_tests PRIVATE tripbit_core)
    add_test(NAME engine COMMAND tripbit_tests)
endif()

include(GNUInstallDirs)
install(TARGETS tripbit RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}")

add_executable(tripbit_bench EXCLUDE_FROM_ALL tests/benchmark.cpp)
target_link_libraries(tripbit_bench PRIVATE tripbit_core)
