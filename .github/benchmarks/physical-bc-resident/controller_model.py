"""Pure exact BC resident receipt scope. No product/native launch."""
import hashlib
import physical_combo_receipts as r
SEQUENCE=('OFF','ON','ON','OFF')
JOB=('bc-resident',)
SCOPE='Resident BC00 versus BC11 combined architecture overhead only; four exact classes; no factorial synergy or automatic merge'
def need(x,s):
    if not x:raise ValueError(s)
def sha(b):return hashlib.sha256(b).hexdigest()
def exact_scope(bundle,job):
    need(type(bundle) is int and bundle==0 and job==JOB[0],'fixed BC resident scope')
    return SCOPE
def completed_wire(stdout,stderr,bundle,mode):
    exact_scope(bundle,JOB[0]);need(mode in ('OFF','ON'),'fixed BC pair mode')
    result=r.read_receipts(stdout,stderr)
    need(result['timed_queries']==66176 and result['logical_frames']==259 and len(result['classes'])==4 and result['wire']=='canonical-uleb128-v2-class-wall' and result['verified'] is True,'exact BC direct-wall result')
    return {**result,'bundle':0,'mode':mode,'body_stdout_sha256':sha(stdout[len(r.READY):]),'prework_marker_sha256':sha(r.READY)}
