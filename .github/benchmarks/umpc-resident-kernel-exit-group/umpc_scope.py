"""Fixed UMPC resident-only roles and six immutable groups."""
SCOPE='Distinct UMPC ABC000 resident public SELECT OFF versus ON fixed six groups; nine scenes; retained child RSS/HWM exact kernel stop; old budget8 performance HOLD; no disk/HTTP/durable/merge claim'
ROLES={"off":"off","on":"on"}
GROUPS={str(i):["off","on","on","off"] for i in range(6)}
STACKS=("default",)
TARGET="umpc_timing"
DECISION={'floor_ns': 100000000, 'adverse_max_pct': 5, 'target_min_pct': 10, 'all_four_class_floor_before_ratio': True, 'pair_indices': [[0, 1], [3, 2]], 'full_sample_percentiles': [50, 95, 99], 'primary_group': 0, 'primary_metrics': 'API and call-wall QPS >=1.10 and P95 <=0.90; direct QPS >=1.10', 'all_classes_max_regression': 'all three QPS >=0.95; API/call-wall P50/P95/P99 <=1.05', 'child_memory_max_ratio': 1.05, 'aggregate_peak_rss_disclosure_only': True, 'no_automatic_merge': True, 'old_budget8_performance_hold': True}
