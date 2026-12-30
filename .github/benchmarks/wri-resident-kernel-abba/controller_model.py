"""Independent compact WRI receipt profile; composite group 0..9 fixes stack and native bundle."""
import recovery_guard as g
import wri_resident_receipts as receipt
SEQUENCE=('OFF','ON','ON','OFF')
JOBS={'stack-default-bundle-0':0,'stack-default-bundle-1':1,'stack-default-bundle-2':2,'stack-default-bundle-3':3,'stack-default-bundle-4':4,'stack-max-bundle-0':5,'stack-max-bundle-1':6,'stack-max-bundle-2':7,'stack-max-bundle-3':8,'stack-max-bundle-4':9}
def exact_scope(bundle,job):
    g.need(type(bundle) is int and bundle in range(10) and JOBS.get(job)==bundle,'fixed stack, native bundle and job identity')
    return f'WRI resident guarded ABBA stack={bundle//5} group={bundle%5}'
def completed_wire(raw,stderr,bundle,mode):
    g.need(type(bundle) is int and bundle in range(10) and mode in SEQUENCE and stderr==b'','exact fixed group and empty stderr')
    native=receipt.SPEC['bundles'][bundle%5]
    g.need(len(raw)==native['wire_with_marker']<g.OUTPUT_MAX,'exact bounded binary receipt')
    parsed=receipt.parse(raw,bundle%5,mode);classes=[]
    for v in parsed['classes']:
        enough=v['api_ns']>=receipt.MIN_NS and v['class_wall_ns']>=receipt.MIN_NS
        classes.append({'id':v['id'],'name':v['name'],'samples':v['n'],'count':v['rows'],'hash':v['bag_hash'],'strategy':v['strategy'],'opens':v['opens'],'scan_rows':v['scan_rows'],'chunks':v['chunks'],'decoded_bytes':v['decoded_bytes'],'total_api_ns':v['api_ns'],'total_call_wall_ns':v['call_wall_ns'],'direct_wall_ns':v['class_wall_ns'],'adequate':enough,'metrics':receipt.metrics(v) if enough else None})
    g.need(len(classes)==len(native['cases']) and sum(c['samples'] for c in classes)==native['samples'] and 0<sum(c['total_api_ns'] for c in classes)<=sum(c['total_call_wall_ns'] for c in classes)<=sum(c['direct_wall_ns'] for c in classes)<=parsed['total_wall_ns'],'all exact chronological classes and actual direct wall')
    return {'verified':True,'bundle':bundle,'mode':mode,'wire':'WRIBIN1','logical_frames':len(native['cases']),'timed_queries':native['samples'],'classes':classes,'total_wall_ns':parsed['total_wall_ns'],'stdout_sha256':g.sha(raw),'body_stdout_sha256':g.sha(raw[len(receipt.READY):]),'prework_marker_sha256':g.sha(receipt.READY)}
