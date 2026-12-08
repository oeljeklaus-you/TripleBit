# Invoke from checkout root with: make -f Makefile -f experiments/memory/Makefile build/memory_probe
MEMORY_PROBE = $(BUILD)/experiments/memory/memory_adjacency.o $(BUILD)/experiments/memory/probe.o
$(MEMORY_PROBE): CPPFLAGS += -Isrc
$(BUILD)/memory_probe: $(OBJECTS) $(MEMORY_PROBE)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(MEMORY_PROBE:.o=.d)

MEMORY_WORKER = $(BUILD)/experiments/memory/worker.o $(BUILD)/experiments/memory/memory_adjacency.o
$(MEMORY_WORKER): CPPFLAGS += -Isrc
$(BUILD)/memory_worker: $(OBJECTS) $(MEMORY_WORKER)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(MEMORY_WORKER:.o=.d)
