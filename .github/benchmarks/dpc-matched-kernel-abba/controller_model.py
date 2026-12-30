"""Single class compact receipt summary; actual raw bitmap independently retained."""
import recovery_guard as g
import dpc_resident_receipts as receipt
SEQUENCE=('OFF','ON','ON','OFF')
JOBS={n:i for i,n in enumerate(receipt.NAMES)}
def exact_scope(bundle,job):
    g.need(type(bundle) is int and 0<=bundle<5 and JOBS.get(job)==bundle,'fixed shape/job identity')
    return f'DPC private serial matched stage ABBA shape={receipt.NAMES[bundle]}'
def completed_wire(raw,stderr,bundle,mode):
    g.need(type(bundle) is int and 0<=bundle<5 and mode in SEQUENCE and stderr==b'' and 0<len(raw)<=receipt.WIRE<=g.OUTPUT_MAX,'exact bounded DPC raw stage receipt and empty stderr')
    parsed=receipt.parse(raw,mode.lower(),bundle);v=parsed['classes'][0]
    klass={k:v[k] for k in ('id','name','samples','changed','deleted','inserted','rate_basis','adequate')}
    klass.update(total_api_ns=v['api_ns'],direct_wall_ns=v['wall_ns'],metrics=receipt.metrics(v))
    g.need(0<klass['total_api_ns']<=klass['direct_wall_ns']==parsed['total_wall_ns'],'exact stage API and verification-inclusive wall')
    return {'verified':True,'bundle':bundle,'mode':mode,'wire':'DPC_MATCH_V1','logical_frames':1,'timed_stages':128,'classes':[klass],'total_wall_ns':parsed['total_wall_ns'],'stdout_sha256':g.sha(raw),'body_stdout_sha256':g.sha(raw[len(receipt.READY):]),'prework_marker_sha256':g.sha(receipt.READY)}
