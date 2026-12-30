"""Fixed resident-only protected role inventory, independent of provider."""
SCOPE='PRB distinct resident-only single-worker exact 41-class matched ABBA and 29-class explicit setup diagnostic; original disk/full40 and prior full native HOLD; no HTTP/durable or merge claim'
ROLES={
 'N0_STEADY_DIRECT':('off','steady-direct',0),
 'N1_STEADY_DIRECT':('on','steady-direct',1),
 'P_STEADY_PREPARED':('on','steady-prepared',1),
 'N1_ONE_SHOT_DIRECT':('on','one-shot-direct',1),
 'P_ONE_SHOT_PREPARED':('on','one-shot-prepared',1),
 'P_SETUP_ONLY':('on','setup-only',1),
}
GROUPS={
 'ordinary':['N0_STEADY_DIRECT','N1_STEADY_DIRECT','N1_STEADY_DIRECT','N0_STEADY_DIRECT'],
 'prepared':['N1_STEADY_DIRECT','P_STEADY_PREPARED','P_STEADY_PREPARED','N1_STEADY_DIRECT'],
 'one-shot':['N1_ONE_SHOT_DIRECT','P_ONE_SHOT_PREPARED','P_ONE_SHOT_PREPARED','N1_ONE_SHOT_DIRECT'],
 'setup':['P_SETUP_ONLY'],
}
STACKS=('default','max')
TARGET='triplebit_prb_resident_bench'
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':10,'sampled_percentiles':[50,95,99],
 'all_classes_all_arms_before_ratio':True,'pair_indices':[[0,1],[3,2]],'ordinary_all_adverse':True,
 'one_shot_all_adverse':True,'prepared_28_targets_both_pairs_required':True,
 'primary_metrics':'direct class QPS >=1.10 and sampled API and call-wall P95 <=0.90 in both pairs',
 'all_classes_max_regression':'direct-class QPS >=0.95 and direct class wall <=1.05; sampled API and call-wall P50/P95/P99 <=1.05; API and call-wall aggregate per call <=1.05',
 'whole_arm_wall_and_rss_max_ratio':1.05,'setup_only_no_ratio':True,'no_automatic_merge':True,
 'original_disk_and_40_performance_hold':True,'prior_old_native_resource_hold':True}
