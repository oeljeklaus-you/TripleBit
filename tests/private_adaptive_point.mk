$(BUILD)/tests/private_adaptive_point.o: CPPFLAGS += -Isrc
$(BUILD)/triplebit_a0_test: $(OBJECTS) $(BUILD)/tests/private_adaptive_point.o
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
-include $(BUILD)/tests/private_adaptive_point.d
