CXXFLAGS ?= -O2
CXXFLAGS += -std=c++20 -Wall -Wextra -Wpedantic
CPPFLAGS += -Iinclude
# Uniform HOGC qualification flags for every Make TU.
CPPFLAGS += -DTRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT=1 -DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1 -DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1 -DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1
CPPFLAGS += -pthread
LDLIBS += -pthread
ifneq ($(shell uname -s),Darwin)
LDLIBS += -lcrypto
endif
PCRE2_CFLAGS ?= $(shell pkg-config --cflags libpcre2-8 2>/dev/null)
PCRE2_LIBS ?= $(shell pkg-config --libs libpcre2-8 2>/dev/null || echo -lpcre2-8)
CPPFLAGS += $(PCRE2_CFLAGS)
LDLIBS += $(PCRE2_LIBS)
BUILD ?= build
CORE = src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp \
       src/sparql/syntax.cpp src/sparql/sparql_update.cpp \
       src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp \
       src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp \
       src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp
OBJECTS = $(CORE:%.cpp=$(BUILD)/%.o)
CLI = $(BUILD)/src/cli/main.o
TESTS = $(BUILD)/tests/engine.o
RECEIPT_PAGE_TEST = $(BUILD)/tests/receipt_page.o
VACUUM_TEST = $(BUILD)/tests/vacuum_prepare.o
RECOVERY_TEST = $(BUILD)/tests/managed_recovery_rounds.o
CONTENTION_TEST = $(BUILD)/tests/p2_managed_contention.o
ADMISSION_TEST = $(BUILD)/tests/embedded_graph_write_admission.o
BENCH = $(BUILD)/tests/benchmark.o
MATRIX = $(BUILD)/tests/parallel_matrix.o
VECTORS = $(BUILD)/tests/benchmark_vectors.o
SWAR_TEST = $(BUILD)/tests/swar_decode.o
SCALAR_SWAR_TEST = $(BUILD)/tests/swar_decode_scalar.o
SCALAR_STORAGE = $(BUILD)/src/storage/storage_scalar.o

.PHONY: all test clean
all: $(BUILD)/triplebit

$(OBJECTS) $(TESTS) $(RECOVERY_TEST) $(CONTENTION_TEST) $(RECEIPT_PAGE_TEST) $(BUILD)/tests/personalized_rank.o: CPPFLAGS += -Isrc

$(BUILD)/triplebit: $(OBJECTS) $(CLI)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_tests: $(OBJECTS) $(TESTS)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_recovery_rounds: $(OBJECTS) $(RECOVERY_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_contention: $(OBJECTS) $(CONTENTION_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_personalized_rank_test: $(OBJECTS) $(BUILD)/tests/personalized_rank.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_eager_factorized_star_test: $(OBJECTS) $(BUILD)/tests/eager_factorized_star.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_checked_cursor_interior_test: $(OBJECTS) $(BUILD)/tests/checked_cursor_interior.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_exact_pair_replay_test: $(OBJECTS) $(BUILD)/tests/exact_pair_replay.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(SWAR_TEST) $(SCALAR_SWAR_TEST) $(SCALAR_STORAGE): CPPFLAGS += -Isrc
$(SCALAR_SWAR_TEST) $(SCALAR_STORAGE): CPPFLAGS += -DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1

$(SCALAR_SWAR_TEST): tests/swar_decode.cpp
	@mkdir -p $(@D)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@

$(SCALAR_STORAGE): src/storage/storage.cpp
	@mkdir -p $(@D)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@

$(BUILD)/triplebit_swar_decode_test: $(OBJECTS) $(SWAR_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

# Explicit object list excludes default storage; never link both definitions.
$(BUILD)/triplebit_swar_decode_scalar_test: $(filter-out $(BUILD)/src/storage/storage.o,$(OBJECTS)) $(SCALAR_STORAGE) $(SCALAR_SWAR_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_embedded_admission: $(OBJECTS) $(ADMISSION_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_vacuum_prepare: $(OBJECTS) $(VACUUM_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_receipt_page_test: $(BUILD)/src/rdf/digest.o $(RECEIPT_PAGE_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/%.o: %.cpp
	mkdir -p $(@D)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@

FROZEN_DICTIONARY_TEST = $(BUILD)/tests/frozen_dictionary.o
FROZEN_DICTIONARY_TARGET = $(BUILD)/triplebit_frozen_dictionary_test
$(FROZEN_DICTIONARY_TEST): CPPFLAGS += -Isrc
$(FROZEN_DICTIONARY_TARGET): $(OBJECTS) $(FROZEN_DICTIONARY_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(FROZEN_DICTIONARY_TEST:.o=.d)

# Internal volatile-generation concurrency regression, Linux only.
ifeq ($(shell uname -s),Linux)
MEMORY_GENERATION_TEST = $(BUILD)/tests/memory_generation.o
MEMORY_GENERATION_TARGET = $(BUILD)/triplebit_memory_generation_test
$(MEMORY_GENERATION_TEST): CPPFLAGS += -Isrc
$(MEMORY_GENERATION_TARGET): $(OBJECTS) $(MEMORY_GENERATION_TEST)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(MEMORY_GENERATION_TEST:.o=.d)
endif

HOGC_ORACLE_OBJECT = $(BUILD)/tests/private_hogc/oracle.o
HOGC_ORACLE_TARGET = $(BUILD)/triplebit_private_hogc_oracle
$(HOGC_ORACLE_OBJECT): CPPFLAGS += -Isrc
$(HOGC_ORACLE_TARGET): $(OBJECTS) $(HOGC_ORACLE_OBJECT)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(HOGC_ORACLE_OBJECT:.o=.d)

test: $(HOGC_ORACLE_TARGET) $(BUILD)/triplebit_receipt_page_test $(BUILD)/triplebit_vacuum_prepare $(BUILD)/triplebit_tests $(BUILD)/triplebit_recovery_rounds $(BUILD)/triplebit_contention $(BUILD)/triplebit_embedded_admission $(BUILD)/triplebit_personalized_rank_test $(BUILD)/triplebit_checked_cursor_interior_test $(BUILD)/triplebit_exact_pair_replay_test $(BUILD)/triplebit_eager_factorized_star_test $(BUILD)/triplebit_swar_decode_test $(BUILD)/triplebit_swar_decode_scalar_test $(MEMORY_GENERATION_TARGET) $(FROZEN_DICTIONARY_TARGET)
	ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 $(HOGC_ORACLE_TARGET)
	$(FROZEN_DICTIONARY_TARGET)
	$(BUILD)/triplebit_receipt_page_test
	$(BUILD)/triplebit_vacuum_prepare
	$(BUILD)/triplebit_tests
	$(BUILD)/triplebit_recovery_rounds
	$(BUILD)/triplebit_contention --smoke --phases
	$(BUILD)/triplebit_contention --smoke --admission
	$(BUILD)/triplebit_embedded_admission
	$(BUILD)/triplebit_personalized_rank_test
	$(BUILD)/triplebit_checked_cursor_interior_test
	$(BUILD)/triplebit_exact_pair_replay_test
	$(BUILD)/triplebit_eager_factorized_star_test
	ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 $(BUILD)/triplebit_swar_decode_test
	ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 $(BUILD)/triplebit_swar_decode_scalar_test
ifeq ($(shell uname -s),Linux)
	$(MEMORY_GENERATION_TARGET)
endif

clean:
	rm -rf $(BUILD)

$(BUILD)/triplebit_bench: $(OBJECTS) $(BENCH)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_parallel_bench: $(OBJECTS) $(MATRIX)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

$(BUILD)/triplebit_vector_bench: $(OBJECTS) $(VECTORS)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(RECEIPT_PAGE_TEST:.o=.d) $(VECTORS:.o=.d) $(MATRIX:.o=.d) $(OBJECTS:.o=.d) $(CLI:.o=.d) $(TESTS:.o=.d) $(VACUUM_TEST:.o=.d) $(RECOVERY_TEST:.o=.d) $(CONTENTION_TEST:.o=.d) $(ADMISSION_TEST:.o=.d) $(BENCH:.o=.d)

$(BUILD)/triplebit_retrieval_bench: $(OBJECTS) $(BUILD)/tests/benchmark_retrieval.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(BUILD)/tests/benchmark_retrieval.d

$(BUILD)/s3_read: $(OBJECTS) $(BUILD)/tests/s3_read.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(BUILD)/tests/s3_read.d

$(BUILD)/lubm_scale: $(OBJECTS) $(BUILD)/tests/lubm_scale.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(BUILD)/tests/lubm_scale.d

# Explicit opt-in Linux resource/durability qualification, not part of all/test.
ifeq ($(shell uname -s),Linux)
LIVE_SOAK = $(BUILD)/tests/managed_backup_soak.o
$(LIVE_SOAK): CPPFLAGS += -Isrc
$(BUILD)/triplebit_managed_backup_soak: $(OBJECTS) $(LIVE_SOAK)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(LIVE_SOAK:.o=.d)
endif

$(BUILD)/triplebit_eager_count_bench: $(OBJECTS) $(BUILD)/tests/benchmark_eager_metadata_counts.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@

-include $(BUILD)/tests/benchmark_eager_metadata_counts.d

-include $(BUILD)/tests/personalized_rank.d

-include $(BUILD)/tests/checked_cursor_interior.d $(BUILD)/tests/exact_pair_replay.d

-include $(BUILD)/tests/eager_factorized_star.d

-include $(SWAR_TEST:.o=.d) $(SCALAR_SWAR_TEST:.o=.d) $(SCALAR_STORAGE:.o=.d)
