"""Fixed independent resident monotone natural SELECT roles."""
SCOPE="Resident monotone range natural SELECT paired nohook OFF/ON, six fixed independent same-host ABBA groups with eight predeclared classes and exact all-call marginal histograms, live retained Store, no disk/HTTP/durable or merge claim"
ROLES={"off":"off","on":"on"}
GROUPS={"0":["off","on","on","off"],"1":["off","on","on","off"],"2":["off","on","on","off"],"3":["off","on","on","off"],"4":["off","on","on","off"],"5":["off","on","on","off"]}
STACKS=("default",)
TARGET="mono_timing"
DECISION={"floor_ns":100000000,"target_min_pct":10,"adverse_max_pct":5,"all_four_class_floor_before_ratio":True,"pair_indices":[[0,1],[3,2]],"all_call_marginal_percentiles":[50,95,99],"target_classes":[0,2],"control_classes":[1,3,4,5,6,7],"primary_metrics":"API/WALL/DIRECT QPS >=1.10 and API/WALL P95 <=0.90","control_metrics":"all three QPS >=0.95 and API/WALL P95 <=1.05","all_class_p50_p99_max_ratio":1.05,"child_memory_max_ratio":1.05,"aggregate_peak_max_ratio":1.05,"whole_native_and_outer_max_ratio":1.05,"whole_native_wall_inside_guard":True,"no_automatic_merge":True}
