"""Fixed distinct TPS six-group resident-role admission."""
SCOPE='Distinct TPS two-pattern statistics reuse ABC000, UMPC+bypass ON both, six fixed genuine resident Explain and SELECT groups; 4096 sampled individual P50/P95/P99; prior old benchmark HOLD; no disk/HTTP/durable/merge claim'
ROLES={"off":"off","on":"on"}
GROUPS={'0': ['off', 'on', 'on', 'off'], '1': ['off', 'on', 'on', 'off'], '2': ['off', 'on', 'on', 'off'], '3': ['off', 'on', 'on', 'off'], '4': ['off', 'on', 'on', 'off'], '5': ['off', 'on', 'on', 'off']}
STACKS=("default",)
TARGET="tps_timing"
DECISION={'floor_ns': 100000000, 'adverse_max_pct': 5, 'target_min_pct': 10, 'all_four_class_floor_before_ratio': True, 'pair_indices': [[0, 1], [3, 2]], 'sampled_individual_percentiles': [50, 95, 99], 'samples_per_class': 4096, 'primary_groups': [0, 3], 'primary_classes': [0, 1, 2, 3], 'explain_groups_diagnostic_only': [0, 1, 2], 'primary_metrics': 'API/call-wall QPS >=1.10 and sampled P95 <=0.90; direct QPS >=1.10', 'all_classes_max_regression': 'all three QPS >=0.95; API/call-wall sampled P50/P95/P99 <=1.05', 'child_memory_max_ratio': 1.05, 'aggregate_peak_max_ratio': 1.05, 'whole_native_and_outer_max_ratio': 1.05, 'whole_native_wall_inside_guard': True, 'no_automatic_merge': True, 'old_budget8_performance_hold': True}
