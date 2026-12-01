CXXFLAGS ?= -O2
CXXFLAGS += -std=c++20 -Wall -Wextra -Wpedantic
CPPFLAGS += -Iinclude
CPPFLAGS += -pthread
LDLIBS += -pthread
ifneq ($(shell uname -s),Darwin)
LDLIBS += -lcrypto
endif
BUILD ?= build
CORE = src/rdf/digest.cpp src/rdf/rdf_value.cpp \
       src/sparql/syntax.cpp src/sparql/sparql_update.cpp \
       src/query/algebra.cpp src/query/execution.cpp \
       src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp \
       src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp
OBJECTS = $(CORE:%.cpp=$(BUILD)/%.o)
CLI = $(BUILD)/src/cli/main.o
TESTS = $(BUILD)/tests/engine.o
BENCH = $(BUILD)/tests/benchmark.o

.PHONY: all test clean
all: $(BUILD)/triplebit

$(OBJECTS) $(TESTS): CPPFLAGS += -Isrc

$(BUILD)/triplebit: $(OBJECTS) $(CLI)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_tests: $(OBJECTS) $(TESTS)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/%.o: %.cpp
	mkdir -p $(@D)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@

test: $(BUILD)/triplebit_tests
	$(BUILD)/triplebit_tests

clean:
	rm -rf $(BUILD)

$(BUILD)/triplebit_bench: $(OBJECTS) $(BENCH)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(OBJECTS:.o=.d) $(CLI:.o=.d) $(TESTS:.o=.d) $(BENCH:.o=.d)
