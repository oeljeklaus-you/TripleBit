"""Fixed AST public parse+SELECT private memo one-binary finite admission."""
SCOPE='Private AST memo matched public parse+Store SELECT callback and private eager stage; eight fixed groups; no CLI lifecycle, transport, HTTP, durable, owner, retained graph, or default claim'
ROLES={'off':'ast-api','on':'ast-api'}
MODE_ARG={'off':'OFF','on':'ON'}
GROUPS={str(i):['off','on','on','off'] for i in range(8)}
STACKS=('default',)
TARGET='ast_api_timing'
DECISION={'floor_ns':100000000,'adverse_max_pct':5,'target_min_pct':10,'all_four_class_floor_before_ratio':True,'pair_indices':[[0,1],[3,2]],'exact_individual_percentiles':[50,95,99],'fixed_timed_calls':[131072,131072,131072,131072,131072,16384,16384,184320],'primary_groups':[0,4],'all_other_groups_controls':True,'direct_qps_and_aggregate_rss_adverse_max_pct':5,'no_automatic_merge':True,'no_cli_transport_claim':True,'private_eager_stage_only':True,'untimed_fixture_and_warmups_in_each_arm':True}
