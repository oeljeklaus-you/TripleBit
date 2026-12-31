"""Exact protected Posting pilot scope; no authority."""
SCOPE="Stage posting-run memo synthetic private same-graph serial stage pilot; no commit/publication/multiwriter/HTTP/durable/production claim"
ROLES={"off":"off","on":"on"}
GROUPS={"0":["off","on","on","off"]}
STACKS=("default",)
TARGET="posting_stage_timing"
DECISION={"floor_ns":100000000,"target_min_pct":10,"adverse_max_pct":5,"all_four_class_floor_before_ratio":True,"pair_indices":[[0,1],[3,2]],"eight_scenes":list(range(1,9)),"targets":[2,3,4,5],"controls":[1,6,7,8],"samples_each_arm":5000,"attempts_each_arm":35840,"sampled_percentiles":[50,95,99],"two_clocks":["direct","class_loop"],"all_classes_qps_min_ratio":0.95,"all_classes_sampled_tail_max_ratio":1.05,"target_two_qps_min_ratio":1.10,"target_sampled_p95_max_ratio":0.90,"child_memory_max_ratio":1.05,"aggregate_peak_max_ratio":1.05,"no_pooled_ratio":True,"no_automatic_merge":True}
