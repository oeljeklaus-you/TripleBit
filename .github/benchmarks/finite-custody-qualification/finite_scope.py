"""Exact finite SMF custody qualification only, not a performance comparison."""
SCOPE='Private finite typed Owner stable maps FD3 qualification; fixed U sparse D dense H skewed exact accepted work, no public Store/Owner, stock, sustained or production throughput claim'
ROLES={f'{shape}-{mode}-{kind}':(kind,mode,shape) for shape in 'UDH' for mode in 'SMP' for kind in ('official','diagnostic')}
GROUPS={f'{shape.lower()}-{kind}':[f'{shape}-{mode}-{kind}' for mode in 'SMP'] for shape in 'UDH' for kind in ('official','diagnostic')}
STACKS=('default16',)
TARGETS={'official':'triplebit_apc_finite_write_official_bench','diagnostic':'triplebit_apc_finite_write_diagnostic_bench'}
DECISION={'qualification_only':True,'fixed_bursts_per_arm':128,'accepted_per_burst':2,'sequence':['S','M','P'],'no_comparison_ratio':True,'performance_claim':False,'no_automatic_merge':True,'prior_stock_owner_hold':True,'prior_actual_allocation_failure_hold':True,'prior_fd_guard_hold':True}
