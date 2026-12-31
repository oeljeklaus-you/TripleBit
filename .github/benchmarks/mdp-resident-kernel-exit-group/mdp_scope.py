"""Fixed genuine analyzed resident MDP default-stack natural total SELECT groups."""
SCOPE='Distinct hub-witness V2 current-main MDP default-stack natural resident SELECT; identical genuine analyzed constructor; prior V1 (52881699165), EEIE, disk and PRB measured HOLD retained; no default/merge claim'
ROLES={'OFF':'off','ON':'on'}
GROUPS={str(i):['OFF','ON','ON','OFF'] for i in range(8)}
STACKS=('default',)
TARGET='mdp_timing'
def workload(bundle):
    assert type(bundle) is int and 0<=bundle<8
    return ('select',bundle)
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':10,'sampled_percentiles':[50,95,99],
 'all_four_class_floor_before_ratio':True,'pair_indices':[[0,1],[3,2]],'natural_total_select_only':True,
 'primary_metrics':'API QPS >=1.10 and sampled API P95 <=0.90 in both pairs',
 'all_classes_max_regression':'API, call-wall and direct-class QPS >=0.95; API and call-wall sampled P50/P95/P99 <=1.05',
 'guard_elapsed_wall_and_peak_aggregate_rss_max_ratio':1.05,'no_automatic_merge':True,'old_eeie_disk_and_prb_performance_hold':True,'prior_mdp_v1_performance_hold':True}
