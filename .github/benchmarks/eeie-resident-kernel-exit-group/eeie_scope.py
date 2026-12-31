"""Fixed genuine analyzed resident EEIE default-stack separate public Explain/SELECT groups."""
SCOPE='Distinct genuine analyzed resident EEIE default-stack natural Explain and SELECT; no protected disk, previous disk and PRB performance HOLD; no default/merge claim'
ROLES={'OFF':'off','ON':'on'}
GROUPS={str(i):['OFF','ON','ON','OFF'] for i in range(14)}
STACKS=('default',)
TARGET='triplebit_eeie_resident_bench'
def workload(bundle):
    assert type(bundle) is int and 0<=bundle<14
    return ('explain' if bundle<7 else 'select',bundle%7)
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':5,'sampled_percentiles':[50,95,99],
 'all_four_class_floor_before_ratio':True,'pair_indices':[[0,1],[3,2]],'separate_explain_and_select':True,
 'primary_metrics':'API QPS >=1.05 and sampled API P95 <=0.95 in both pairs',
 'all_classes_max_regression':'API, call-wall and direct-class QPS >=0.95; API and call-wall sampled P50/P95/P99 <=1.05',
 'guard_elapsed_wall_and_peak_aggregate_rss_max_ratio':1.05,'no_automatic_merge':True,'old_disk_and_prb_performance_hold':True}
