"""Two disjoint immutable ABBA comparison scopes, no pooling."""
SCOPE="Resident monotone adaptive natural SELECT: independent OFF-to-adaptive end-to-end seven groups and RANGE-to-adaptive incremental seven groups, exact 9 predeclared classes, all-call marginal histograms and retained Store; no disk/HTTP/durable/merge claim"
ROLES={"off":"off","range":"range","adaptive":"adaptive"}
GROUPS={str(i):(["off","adaptive","adaptive","off"] if i<7 else ["range","adaptive","adaptive","range"]) for i in range(14)}
COMPARISONS={str(i):("end-to-end" if i<7 else "incremental") for i in range(14)}
NATIVE_GROUPS={str(i):i%7 for i in range(14)}
STACKS=("default",)
TARGET="mono_timing"
DECISION={"floor_ns":100000000,"target_min_pct":10,"adverse_max_pct":5,"all_four_class_floor_before_ratio":True,"pair_indices":[[0,1],[3,2]],"all_call_marginal_percentiles":[50,95,99],"end_to_end_target_classes":[0,2],"end_to_end_control_classes":[1,3,4,5,6,7,8],"incremental_control_classes":[0,1,2,3,4,5,6,7,8],"primary_metrics":"API/WALL/DIRECT QPS >=1.10 and API/WALL P95 <=0.90","control_metrics":"all three QPS >=0.95 and API/WALL P95 <=1.05","all_class_p50_p99_max_ratio":1.05,"child_memory_max_ratio":1.05,"aggregate_peak_max_ratio":1.05,"whole_native_guard_and_outer_max_ratio":1.05,"whole_native_wall_inside_guard":True,"no_automatic_merge":True,"no_pooling":True}
