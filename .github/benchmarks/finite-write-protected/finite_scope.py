"""Private finite same-graph accepted-write groups; no generic executable/argument input."""
SCOPE='Private finite typed Owner U sparse D dense H skewed accepted-write bursts only; no public Store/Owner, stock, sustained or production throughput claim'
ROLES={}
GROUPS={}
for shape in 'UDH':
    for mode in 'PMS':
        for kind in ('official','diagnostic'):
            role=f'{shape}-{mode}-{kind}'
            ROLES[role]=(kind,mode,shape)
    for base in 'MS':
        GROUPS[f'{shape.lower()}-p{base.lower()}']=[f'{shape}-{m}-official' for m in (base,'P','P',base)]
    GROUPS[f'{shape.lower()}-diagnostic']=[f'{shape}-{m}-diagnostic' for m in ('S','M','P')]
STACKS=('default16',)
TARGETS={'official':'triplebit_apc_finite_write_official_bench','diagnostic':'triplebit_apc_finite_write_diagnostic_bench'}
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':10,'sampled_percentiles':[50,95,99],
 'all_classes_all_arms_before_ratio':True,'pair_indices':[[0,1],[3,2]],'fixed_bursts_per_arm':128,
 'accepted_per_burst':2,'primary_metrics':'accepted burst QPS >=1.10 and accepted end-to-end P95 <=0.90 both pairs',
 'controls':'accepted P50/P99 <=1.05, full class accepted QPS >=0.95 and aggregate peak RSS <=1.05 both pairs',
 'diagnostic_no_ratio':True,'no_automatic_merge':True,'prior_stock_owner_hold':True,'prior_actual_allocation_failure_hold':True}
