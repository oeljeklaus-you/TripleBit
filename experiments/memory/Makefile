# Invoke from checkout root with: make -f Makefile -f experiments/memory/Makefile build/memory_probe
MEMORY_PROBE = $(BUILD)/experiments/memory/memory_adjacency.o $(BUILD)/experiments/memory/probe.o
$(MEMORY_PROBE): CPPFLAGS += -Isrc
$(BUILD)/memory_probe: $(OBJECTS) $(MEMORY_PROBE)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(MEMORY_PROBE:.o=.d)
