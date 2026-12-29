$(BUILD)/tests/range_offset_reuse.o: CPPFLAGS += -Isrc
$(BUILD)/triplebit_range_offset_reuse_test: $(OBJECTS) $(BUILD)/tests/range_offset_reuse.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(BUILD)/tests/range_offset_reuse.d
