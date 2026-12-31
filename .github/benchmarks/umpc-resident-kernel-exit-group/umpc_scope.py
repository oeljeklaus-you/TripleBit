"""WPR genuine resident fixed seven matched groups; true API and direct class clocks only."""
SCOPE="Current-main WPR winner-only route deferral, true public EXPLAIN and SELECT genuine resident matched nohook OFF/ON; seven independent same-host ABBA groups, ten fixed classes, actual per-call duration stream, live retained Store, no persisted reload/HTTP/durable/merge claim"
ROLES={'off':'off','on':'on'}
GROUPS={str(i):['off','on','on','off'] for i in range(7)}
STACKS=('default',)
TARGET='wprd_timing'
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':10,'all_four_all_class_both_api_and_direct_floor_before_ratio':True,'pair_indices':[[0,1],[3,2]],'all_individual_api_percentiles':[50,95,99],'target_classes':[1,2],'control_classes':[0,3,4,5,6,7,8,9],'target_metrics':'API QPS >=1.10 and API P95 <=0.90 per EXPLAIN and SELECT','all_class_adverse':'API and DIRECT QPS >=0.95; API P50/P95/P99 <=1.05','child_memory_max_ratio':1.05,'aggregate_peak_max_ratio':1.05,'whole_native_guard_and_outer_max_ratio':1.05,'whole_native_wall_inside_guard':True,'no_automatic_merge':True,'persisted_reload_timing':False,'no_pooled_timing':True}
