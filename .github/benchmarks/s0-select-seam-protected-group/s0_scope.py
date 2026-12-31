"""S0 nine natural controls only, no RCC or target gain."""
SCOPE='S0 clean select seam baseline overhead: three fixed ordinary SELECT control groups old/seam; no RCC, no disk/HTTP/durable/merge claim'
ROLES={'old':'old','seam':'seam'}
GROUPS={str(i):['old','seam','seam','old'] for i in range(3)}
STACKS=('default',)
TARGET='select_seam_timing'
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':None,'all_four_class_floor_before_ratio':True,'pair_indices':[[0,1],[3,2]],'sampled_individual_percentiles':[50,95,99],'samples_per_class':4096,'primary_classes':[],'controls':list(range(9)),'excluded_donor_class9':'HOLD_NOT_CLEAN_API','required_gain':False,'all_classes_max_regression':'all three QPS >=0.95; API/call-wall sampled P50/P95/P99 <=1.05','child_memory_max_ratio':1.05,'aggregate_peak_max_ratio':1.05,'whole_native_guard_and_outer_max_ratio':1.05,'whole_native_wall_inside_guard':True,'no_automatic_merge':True,'persisted_reload_timing':False}
