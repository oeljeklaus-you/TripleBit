"""Historical SMF evidence replay only; no live guard or OS action.
Exact original pure terminal/receipt projections; explicit archived UID derived
from pinned original canonical host identity/approval.  Current live verifier
still requires os.getuid() unchanged.  This module is never used for live launch.
"""
from prework_guard import *
import smf_kernel_exit_observer as oracle
import smf_fd_scope as smf
import smf_prework_probe as benign_launch
def verify_maps_witness(d,archived_uid):
    m=d['stable_maps'];need(type(m) is dict and set(m)=={'kind','owner_uid','initial','last','stop','samples'} and m['kind']==smf.REVISION and type(m['owner_uid']) is int and m['owner_uid']==archived_uid>0 and type(archived_uid) is int and type(m['samples']) is int and m['samples']>0,'actual owner and bounded positive maps sample witness')
    ident=d['positive_exec']['identity'];pf=d['positive_prework']['pidfd_number'];pre=d['positive_preexec']['observed_fds'];start=m['initial'];last=m['last'];stop=m['stop']
    need(smf.verify(start,ident,pf,pre,m['owner_uid'],True) is True and smf.verify(stop,ident,pf,pre,m['owner_uid'],False,start) is True and smf.verify(last,ident,pf,pre,m['owner_uid'],False,stop) is True,'exact initial, stopped and final current maps metadata')
    e=d['positive_exec'];p=d['positive_prework'];x=d['ptrace_exit_stop']
    need(start['fdmap_before']==e['expected_fds']==e['observed_fds']==stop['fdmap_before']==last['fdmap_before']==x['proc_fds'] and start['pidfd_info_before']==p['pidfd_fdinfo']==x['fdinfo'],'actual exact stable descriptor from pre-G through kernel stop')
    need(0<p['marker_elapsed_s']<=start['elapsed_s']<=p['exec_verified_elapsed_s']<=p['grant_elapsed_s']<=p['writer_close_elapsed_s']<=x['wait_elapsed_s']<=stop['elapsed_s']<=last['elapsed_s']<=x['elapsed_s']<d['elapsed_s']<DEADLINE,'actual marker, maps admission, G+EOF, stop metadata and unchanged cleanup order')
    return True

def prework_terminal(disk,stdout,stderr,status,archived_uid):
    """Pure positive proof; caller must independently observe actual return0."""
    need(g.exit_race_terminal(disk) is True,'exact v3 terminal and late-exit proof')
    need(disk.get('typed_native_failure') is None and len(disk['quiet_cpu_samples'])==5 and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=25 for v in disk['quiet_cpu_samples']),'actual five quiet samples and no typed failure')
    need(type(disk['elapsed_s']) in (float,int) and math.isfinite(disk['elapsed_s']) and 0<disk['elapsed_s']<DEADLINE and all(type(disk[k]) is int for k in ('peak_aggregate_rss','workspace_free_min','tmp_free_min','scratch_peak')) and 0<disk['peak_aggregate_rss']<=RSS_MAX and disk['workspace_free_min']>=WORK_MIN and disk['tmp_free_min']>=TMP_MIN and 0<=disk['scratch_peak']<=SCRATCH_MAX,'actual unchanged resource and deadline evidence')
    need(disk.get('prework_revision')==PREWORK_REVISION and type(disk.get('positive_prework')) is dict,'exact new prework-aware terminal')
    p=disk['positive_prework'];expected={'protocol','marker_sha256','marker_bytes','marker_elapsed_s','exec_verified_elapsed_s','last_live_sample_elapsed_s','identity','positive_exec_sha256','status_eof','child_tasks','remaining_child_descendants','pidfd_number','pidfd_fdinfo','pidfd_poll_events','stdin_identity','stdin_access_mode','stdin_blocking','parent_writer_fd','parent_writer_identity','parent_writer_access_mode','parent_writer_blocking','tracked_parent_pipe_fds','grant_hex','grant_written_bytes','grant_elapsed_s','writer_closed','writer_close_errno','writer_close_elapsed_s'}
    need(set(p)==expected and p['protocol']==PREWORK_PROTOCOL and p['marker_sha256']==sha(PREWORK_READY) and type(p['marker_bytes']) is int and p['marker_bytes']==len(PREWORK_READY),'exact prework marker proof')
    ready=disk['positive_preexec'];exe=disk['positive_exec'];ident=ready['identity'];pid=ident['pid']
    need(type(ident) is dict and set(ident)=={'pid','start','sid','pgid','dev','ino'} and all(type(v) is int and v>=0 for v in ident.values()) and type(pid) is int and pid>0 and ident==exe['identity']==p['identity'] and ident['sid']==ident['pgid']==pid and ident['start']>0 and exe['actual_exe']==[ident['dev'],ident['ino']] and ready['limits']==exe['limits']==[AS_SOFT,AS_HARD] and ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True and p['status_eof'] is True and g.shape(ready['ready_frame_sha256']) and p['positive_exec_sha256']==sha(canon(exe)),'exact positive preexec, live exec, inode, limits and status EOF before workload grant')
    rfd=ready['expected_fds'];efd=exe['expected_fds']
    need(rfd==ready['observed_fds'] and efd==exe['observed_fds'] and len(rfd)==6 and set(efd)=={'0','1','2','3'} and all(efd[k]==rfd[k] for k in ('0','1','2')),'positive exact six-FD preexec and three inherited stdio plus independently pinned maps FD')
    need(all(type(k) is str and k.isdigit() and type(v) is list and len(v)==4 and all(type(x) is int and x>=0 for x in v) for k,v in rfd.items()),'canonical complete FD identity')
    extras={k:v for k,v in rfd.items() if k not in ('0','1','2')};pinned=[v for v in extras.values() if v[:2]==[ident['dev'],ident['ino']]]
    need(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extras.values()) and all(efd[k][3]==0 for k in ('0','1','2')) and efd['3'][3]==os.O_CLOEXEC,'pinned executable FD and exact close-on-exec evidence')
    need(p['child_tasks']==[pid] and type(p['child_tasks'][0]) is int and p['remaining_child_descendants']==[],'only main task before grant, no descendants')
    pf=p['pidfd_number'];info=p['pidfd_fdinfo']
    need(type(pf) is int and pf>=0 and type(info) is str and info.isascii() and 0<len(info)<=65536 and p['pidfd_poll_events']==[],'same actual live PIDFD not exit-ready before workload grant')
    g.exit_pidfd_binding(info.encode('ascii'),pid)
    if disk['exit_race'] is not None:
        need(disk['exit_race']['pidfd_number']==pf and disk['exit_race']['pidfd_fdinfo']==info,'same actual PIDFD across prework grant and narrow late exit')
    read_pipe=p['stdin_identity'];writer=p['parent_writer_identity'];fd=p['parent_writer_fd']
    need(type(read_pipe) is list and len(read_pipe)==4 and read_pipe==efd['0'] and read_pipe[2:]==[stat.S_IFIFO,0] and all(type(x) is int and x>=0 for x in read_pipe),'exact child stdin pipe identity')
    need(type(writer) is list and len(writer)==4 and writer[:3]==read_pipe[:3] and writer[3]==os.O_CLOEXEC and all(type(x) is int and x>=0 for x in writer) and type(fd) is int and fd>2 and str(fd) not in rfd,'matching sole parent pipe writer excluded from child FD map')
    need(type(p['stdin_access_mode']) is int and p['stdin_access_mode']==os.O_RDONLY and type(p['parent_writer_access_mode']) is int and p['parent_writer_access_mode']==os.O_WRONLY and p['stdin_blocking'] is True and p['parent_writer_blocking'] is True and p['tracked_parent_pipe_fds']==[fd] and type(p['tracked_parent_pipe_fds'][0]) is int,'exact blocking one-way pipe access and sole tracked writer')
    need(p['grant_hex']==PREWORK_GRANT.hex() and type(p['grant_written_bytes']) is int and p['grant_written_bytes']==1 and p['writer_closed'] is True and type(p['writer_close_errno']) is int and p['writer_close_errno']==errno.EBADF,'exact one granted byte, actual writer closure enables EOF')
    times=[p[k] for k in ('marker_elapsed_s','exec_verified_elapsed_s','last_live_sample_elapsed_s','grant_elapsed_s','writer_close_elapsed_s')]
    need(all(type(x) in (int,float) and math.isfinite(x) for x in times) and 0<times[0]<=times[1]<=times[2]<=times[3]<=times[4]<DEADLINE-CLEANUP_RESERVE and times[4]<=disk['elapsed_s']<DEADLINE,'actual ordered marker, exec, live sample, grant and EOF under original deadline')
    # The helper's exact source proves no graph/seeds/threads/body until one
    # grant then EOF. Raw marker+body are preserved, never synthesize receipts.
    need(type(stdout) is bytes and type(stderr) is bytes and type(status) is bytes and stdout.startswith(PREWORK_READY) and len(stdout)>len(PREWORK_READY) and len(stdout)+len(stderr)<=OUTPUT_MAX and stderr==status==b'','exact bounded marker and native body, no stderr/status')
    need(disk['stdout_sha256']==sha(stdout) and disk['stdout_bytes']==len(stdout) and disk['stderr_sha256']==sha(stderr) and disk['stderr_bytes']==0 and disk['gate_status_sha256']==sha(status),'native raw output and status digests')
    need(type(disk['result']) is dict and disk['result'].get('verified') is True,'unchanged exact workload receipt adapter PASS')
    need(disk['fd_exit_race'] is None and disk['exit_race'] is None and fd_exit_terminal(disk,stdout,stderr,status) is True,'no exit race exemption for exact stable descriptor proof')
    verify_maps_witness(disk,archived_uid)
    need(oracle.verify(disk,stdout,stderr,status) is True,'exact independent fixed harmless kernel exit proof')
    return True

def validate_completion(returned,terminal_bytes,marker_bytes,stdout,stderr,status,elapsed,archived_uid):
    """Independent envelope validation only after actual observed launcher return."""
    need(type(returned) is dict and returned.get('final_event')=='PASS' and type(elapsed) in (int,float) and math.isfinite(elapsed) and 0<elapsed<DEADLINE,'actual normal bounded controller return')
    disk=g.unique_json(terminal_bytes);marker=g.unique_json(marker_bytes)
    need(terminal_bytes==canon({**returned,'final_event':'PASS_PENDING_COMPLETION_MARKER'})+b'\n' and marker_bytes==canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':sha(terminal_bytes),'completion_candidate':True})+b'\n' and type(marker) is dict,'exact return, terminal, and candidate marker readback')
    need(prework_terminal(disk,stdout,stderr,status,archived_uid) is True,'exact independent prework terminal')
    return disk

def archived_completion(returned,terminal,marker,stdout,stderr,status,x,elapsed,archived_uid):
    need(type(archived_uid) is int and archived_uid>0 and x['runner_identity']['uid']==archived_uid,'exact original archived approval owner, never current UID')
    d=validate_completion(returned,terminal,marker,stdout,stderr,status,elapsed,archived_uid)
    b=x['binary'];need(d['scope']==benign_launch.SCOPE and d['positive_exec']['actual_exe']==[b['dev'],b['ino']] and d['result']==benign_launch.BenignPrework.verify_receipts(stdout,stderr) and d['stable_maps']['owner_uid']==x['runner_identity']['uid'],'same actual approved benign inode and exact harmless receipt')
    return {'kind':'smf-benign-kernel-exit-verification-v1','final_event':'PREWORK_PROBE_PASS','scope':benign_launch.SCOPE,'terminal_sha256':g.sha(terminal),'completion_candidate_sha256':g.sha(marker),'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'ptrace_revision':d['ptrace_revision'],'kernel_exit_stop_observed':True,'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'build_proof_sha256':x['build_proof_sha256'],'positive_prework':True,'stable_maps_revision':smf.REVISION,'runner_identity_sha256':x['runner_identity_sha256'],'stable_maps_evidence_sha256':g.sha(g.canon(d['stable_maps'])),'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}
