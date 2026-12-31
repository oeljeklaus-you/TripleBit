"""Fixed UPC four-group genuine resident SELECT admission."""
SCOPE='Current-main UPC per-request unbound predicate count memo: four fixed genuine resident SELECT groups, including separately labeled exact donor in-memory analyzed statistics (not persisted reload); sampled P50/P95/P99, no disk/HTTP/durable/merge claim'
ROLES={'off':'off','on':'on'}
GROUPS={str(i):['off','on','on','off'] for i in range(4)}
STACKS=('default',)
TARGET='upc_timing'
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':10,'all_four_class_floor_before_ratio':True,'pair_indices':[[0,1],[3,2]],'sampled_individual_percentiles':[50,95,99],'samples_per_class':4096,'primary_classes':[2,3,4,6,7,8,9],'controls':[0,1,5],'target_only_group3_review_only':True,'primary_metrics':'API/call-wall QPS >=1.10 and sampled P95 <=0.90; direct QPS >=1.10','all_classes_max_regression':'all three QPS >=0.95; API/call-wall sampled P50/P95/P99 <=1.05','child_memory_max_ratio':1.05,'aggregate_peak_max_ratio':1.05,'whole_native_guard_and_outer_max_ratio':1.05,'whole_native_wall_inside_guard':True,'no_automatic_merge':True,'persisted_reload_timing':False}
