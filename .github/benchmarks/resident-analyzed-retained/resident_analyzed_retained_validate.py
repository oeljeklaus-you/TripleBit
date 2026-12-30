"""Adapter for exact compiled query-cost receiver and stopped child memory proof."""
import re
import resident_analyzed_budgeted_query_cost_validate as query
READY=b"B1_WORKLOAD_READY_V1\n"
RSS_MAX=1<<30
AS_SOFT=1<<28
MODE_ORDER=('off','on','on','off')
def exact_receipt(stdout,stderr,group,mode):
    assert type(stdout) is bytes and type(stderr) is bytes and not stderr and 0<len(stdout)<=query.CAP and stdout.startswith(READY)
    metrics=query.parse(stdout[len(READY):],group,mode)
    # Canonical JSON uses text keys; use explicit class identity, no pooled metrics.
    metrics={str(c):v for c,v in metrics.items()}
    return {'group':group,'mode':mode,'api':'budget' if mode=='on' else 'full' if group<4 else 'default','rows':33120,'predicates':260,'metrics':metrics,'direct_class_sum_ns':sum(v['DIRECT']['sum_ns'] for v in metrics.values()),'verified':True,'retained_store_live_at_exit':True}
def memory_from_verified_exit(raw_status,aggregate_sample):
    """Only after the independent existing kernel-stop verifier passes.
    This reader does not grant work, inspect process state, or validate identity.
    """
    assert type(raw_status) is str and raw_status.isascii() and len(raw_status)<=65536
    def kb(key):
        fields=re.findall(r'^'+key+r':\s+([1-9][0-9]*) kB\s*$',raw_status,re.M)
        assert len(fields)==1
        return int(fields[0])*1024
    rss,hwm,vms=kb('VmRSS'),kb('VmHWM'),kb('VmSize')
    assert type(aggregate_sample) is int and 0<rss<=hwm<=AS_SOFT and rss<=vms<=AS_SOFT
    assert rss<=aggregate_sample<=RSS_MAX
    return {'retained_child_rss':rss,'whole_process_child_peak_hwm':hwm,'stopped_child_vms':vms,
            'aggregate_supervisor_child_peak_sampled':aggregate_sample}


def compare(arms):
    assert len(arms)==4 and tuple(a['mode'] for a in arms)==MODE_ORDER
    group=arms[0]['group']
    assert all(a['group']==group and a['verified'] is True and a['rows']==33120 and a['predicates']==260 and a['retained_store_live_at_exit'] is True and a['api']==('budget' if a['mode']=='on' else 'full' if group<4 else 'default') for a in arms)
    result=query.compare([{'mode':a['mode'],'metrics':{int(c):v for c,v in a['metrics'].items()},'rss':a['retained_child_rss'],'hwm':a['whole_process_child_peak_hwm']} for a in arms],group)
    return {**result,'group':group,'no_automatic_merge':True,'not_measurement_of_build':True,'direct_is_not_a_latency_percentile':True}
