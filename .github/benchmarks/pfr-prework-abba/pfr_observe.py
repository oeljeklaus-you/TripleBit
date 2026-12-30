"""Independent terminal verifier. Never launches a controller or a binary."""
import stat,os
import recovery_guard as g
import prework_guard as h
from b1_prework_observe import read_native,verify_exit_race
import pfr_receipts as oracle
import pfr_group as groups
def verify_arm(spec,ret,out,elapsed):
    # The outer supervisor must independently observe actual bounded return0,
    # exact canonical stdout, and empty stderr before calling this function.
    g.need(type(ret) is dict and ret.get('final_event')=='PASS' and 0<elapsed<g.DEADLINE,'actual bounded result')
    raw=g.read_regular(out/'terminal.json',g.MIB);marker=g.read_regular(out/'completion.json',4096);d=g.unique_json(raw)
    g.need(d['kind']=='new-guard-recovery-candidate-v1' and d['original_guard_recovered'] is False and d['scope']==spec.scope and d['phase']=='pass' and d['failure'] is None and d['cleanup_errors']==[] and d['cleanup_oserrors']==[] and d['failure_oserror'] is None and d['remaining_owned_children']==[] and d['child_reaped'] is True and d['exitcode']==0 and d['typed_native_failure'] is None,'exact normal validated arm and cleanup')
    g.need(d['exit_readiness_revision']=='pidfd-single-bounded-wait-v3','exact v3 readiness contract')
    ready=d['positive_preexec'];exe=d['positive_exec'];ident=ready['identity'];st=spec.binary.stat()
    g.need(ident==exe['identity'] and ident['sid']==ident['pgid']==ident['pid']>0 and ident['start']>0 and (ident['dev'],ident['ino'])==(st.st_dev,st.st_ino) and exe['actual_exe']==[st.st_dev,st.st_ino],'actual pinned inode/process')
    stdout=read_native(out/'native.stdout',g.OUTPUT_MAX);stderr=read_native(out/'native.stderr',g.OUTPUT_MAX);gate=read_native(out/'gate-status.partial',g.OUTPUT_MAX)
    # h.validate_completion checks positive exact six/three FDs, live PIDFD,
    # resource gates, data/status EOF, exact G + closure, timing, output
    # attribution and canonical actual return/disk terminal marker.
    g.need(h.validate_completion(ret,raw,marker,stdout,stderr,gate,elapsed)==d and spec.prework_protocol==h.PREWORK_PROTOCOL and h.PREWORK_READY==oracle.READY,'exact separately observed current prework and source protocol')
    actual=g.unique_json(g.canon(oracle.verify_receipts(stdout,stderr,spec.mode,spec.group)))
    g.need(actual==d['result'] and actual['group']==spec.group and actual['validated']==groups.CALLS[spec.group] and set(actual['scenes'])==set(map(str,groups.CLASSES[spec.group])) and actual['stdout_sha256']==g.sha(stdout),'independent exact group native pair receipts')
    verify_exit_race(d,ready,exe,stdout,stderr,gate)
    return d,actual,g.sha(raw),g.sha(marker)
