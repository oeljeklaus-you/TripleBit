"""Exact current source-pinned fixed J2 ABBA coordinate; no arbitrary mode, payload or argv."""
import pathlib
import recovery_guard as g
import expiry_chain as expiry
import pair_archive as pair
ORDER=(0,1,1,0)
BRANCH='refs/heads/validation/corpus-uniprot-j2-protected-abba-20261231'
JOB='corpus-j2-protected-abba'
COORD='fixed-arm-coordinate.json'
def verify(x,ci,source,provider,transport):
    g.need(type(x) is dict and set(x)=={'kind','ci','index','mode','binary_sha256','binary_bytes','source_set_sha256','provider_sha256','transport_receipt_sha256','batch_intent_sha256','previous_arm_normal_sha256'} and x['kind']=='fixed-j2-protected-arm-coordinate-v1' and x['ci']==ci,'exact fixed arm coordinate schema/CI')
    i=x['index'];g.need(type(i) is int and 0<=i<4 and type(x['mode']) is int and x['mode']==ORDER[i],'exact ABBA coordinate and mode')
    m=pair.PINS['on' if x['mode'] else 'off']
    g.need(x['binary_sha256']==m['sha256'] and x['binary_bytes']==m['bytes'] and x['source_set_sha256']==source and x['provider_sha256']==provider and x['transport_receipt_sha256']==transport and all(g.shape(v) for v in (source,provider,transport,x['batch_intent_sha256'])),'exact source-bound arm binary/host provider/transport')
    g.need(x['previous_arm_normal_sha256'] is None if i==0 else g.shape(x['previous_arm_normal_sha256']),'exact required preceding arm observation identity')
    return x
def read(w,ci,source,provider,transport):
    raw=expiry.read_immutable(pathlib.Path(w)/COORD,g.MIB);x=g.unique_json(raw)
    g.need(raw==expiry.canonical(x),'canonical immutable fixed coordinate')
    return verify(x,ci,source,provider,transport)
