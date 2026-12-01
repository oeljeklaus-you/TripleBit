CXXFLAGS ?= -O2
CXXFLAGS += -std=c++20 -Wall -Wextra -Wpedantic
CPPFLAGS += -I.
CPPFLAGS += -pthread
LDLIBS += -pthread
BUILD ?= build
CORE = syntax.cpp storage.cpp scan.cpp parallel_scan.cpp query_workers.cpp execution.cpp algebra.cpp rdf_value.cpp sparql_update.cpp snapshot.cpp
OBJECTS = $(CORE:%.cpp=$(BUILD)/%.o)

.PHONY: all test clean
all: $(BUILD)/triplebit

$(BUILD)/triplebit: $(OBJECTS) $(BUILD)/main.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_tests: $(OBJECTS) $(BUILD)/tests.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/%.o: %.cpp triplebit.hpp | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@

$(BUILD)/tests.o: tests/engine.cpp triplebit.hpp | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

$(BUILD):
	mkdir -p $(BUILD)

test: $(BUILD)/triplebit_tests
	$(BUILD)/triplebit_tests

clean:
	rm -rf $(BUILD)

$(BUILD)/benchmark.o: tests/benchmark.cpp triplebit.hpp | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

$(BUILD)/triplebit_bench: $(OBJECTS) $(BUILD)/benchmark.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(OBJECTS:.o=.d)
