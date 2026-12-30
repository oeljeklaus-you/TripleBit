"""Fixed compact WRI original/compact resident-only roles and seven immutable bundles."""
SCOPE='Distinct compact WRI cursor state: Original WRI ON vs compact WRI ON, fixed resident public SELECT, original WRI performance HOLD; no disk/HTTP/durable or merge claim'
ROLES={'ORIGINAL':'original','COMPACT':'compact'}
GROUPS={str(i):['ORIGINAL','COMPACT','COMPACT','ORIGINAL'] for i in range(7)}
STACKS=('default','max')
TARGET='wri_timing'
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':5,'sampled_percentiles':[50,95,99],
 'all_four_class_floor_before_ratio':True,'pair_indices':[[0,1],[3,2]],'four_new_onebound_targets':True,
 'primary_metrics':'API QPS >=1.05 and API P95 <=0.95 in both pairs',
 'all_classes_max_regression':'API QPS and direct-class QPS >=0.95; API and call-wall P50/P95/P99 <=1.05',
 'peak_aggregate_rss_max_ratio':1.05,'no_automatic_merge':True,'old_original_wri_performance_hold':True}
