"""Exact four fixed current-main natural SELECT diagnostic groups."""
SCOPE='Private natural SELECT bottleneck diagnostic on exact current main: four fixed synthetic shape groups, matched OFF/DIAG binaries, separate parse and absolute exclusive stage clocks; no official speed, no retained graph RSS, no analyzed donor or merge'
ROLES={"off":"off","on":"on"}
GROUPS={str(i):['off','on','on','off'] for i in range(4)}
STACKS=("default",)
TARGET="trace_diagnostic"
DECISION={'floor_ns':100000000,'perturbation_review_pct':5,'diagnostic_only':True,'external_pair_indices':[[0,1],[3,2]],'inner_pair_indices':[[0,1],[3,2]],'no_official_performance_claim':True,'uncounted_stage_overhead_not_subtracted':True,'no_automatic_merge':True,'store_retained_at_exit':False,'no_whole_native_or_direct_class_clock':True}
