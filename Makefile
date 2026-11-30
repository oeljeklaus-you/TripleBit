CXXFLAGS ?= -O2
CXXFLAGS += -std=c++20 -Wall -Wextra -Wpedantic
CPPFLAGS += -I.
CPPFLAGS += -pthread
LDLIBS += -pthread
BUILD ?= build
CORE = syntax.cpp storage.cpp scan.cpp parallel_scan.cpp execution.cpp snapshot.cpp
OBJECTS = $(CORE:%.cpp=$(BUILD)/%.o)

.PHONY: all test clean
all: $(BUILD)/tripbit

$(BUILD)/tripbit: $(OBJECTS) $(BUILD)/main.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/tripbit_tests: $(OBJECTS) $(BUILD)/tests.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/%.o: %.cpp tripbit.hpp | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@

$(BUILD)/tests.o: tests/engine.cpp tripbit.hpp | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

$(BUILD):
	mkdir -p $(BUILD)

test: $(BUILD)/tripbit_tests
	$(BUILD)/tripbit_tests

clean:
	rm -rf $(BUILD)

$(BUILD)/benchmark.o: tests/benchmark.cpp tripbit.hpp | $(BUILD)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

$(BUILD)/tripbit_bench: $(OBJECTS) $(BUILD)/benchmark.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(OBJECTS:.o=.d)
