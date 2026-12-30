"""Compact independent BCE binary receipt summary; no mode-dependent native output."""
import recovery_guard as g
import bce_resident_receipts as receipt
SEQUENCE=('OFF','ON','ON','OFF')
JOBS={'stack-default':0,'stack-max':1}
def exact_scope(bundle,job):
    g.need(type(bundle) is int and bundle in (0,1) and JOBS.get(job)==bundle,'fixed stack/job identity')
    return f'BCE resident 18-class guarded ABBA stack={bundle}'
def completed_wire(raw,stderr,bundle,mode):
    g.need(type(bundle) is int and bundle in (0,1) and mode in SEQUENCE and stderr==b'' and len(raw)==receipt.WIRE<=g.OUTPUT_MAX,'exact fixed binary receipt and empty stderr')
    parsed=receipt.parse(raw,mode.lower());classes=[]
    for v in parsed['classes']:
        classes.append({'id':v['id'],'name':v['name'],'samples':len(v['raw_ns']),'count':v['count'],'hash':v['hash'],'strategy':v['strategy'],'work':v['work'],'total_api_ns':v['api_ns'],'direct_wall_ns':v['wall_ns'],'adequate':v['adequate'],'metrics':receipt.metrics(v) if v['adequate'] else None})
    g.need(len(classes)==18 and sum(c['samples'] for c in classes)==254976 and sum(c['direct_wall_ns'] for c in classes)<=parsed['total_wall_ns'],'all exact chronological classes and actual direct wall')
    return {'verified':True,'bundle':bundle,'mode':mode,'wire':'BCEBIN1','logical_frames':18,'timed_queries':254976,'classes':classes,'total_wall_ns':parsed['total_wall_ns'],'stdout_sha256':g.sha(raw),'body_stdout_sha256':g.sha(raw[len(receipt.READY):]),'prework_marker_sha256':g.sha(receipt.READY)}
