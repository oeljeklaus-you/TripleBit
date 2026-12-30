"""Fixed wrong-final-grant proof only. Never recognizes a successful workload or executes a child."""
import sys
sys.path.insert(1,'/bench-code')
from corpus_observer import *
import corpus_observer as positive
import struct
NEG_SCOPE='one fixed harmless sealed corpus witness wrong final grant X; 36 bytes only; no DB/network/benchmark'
NEG_PROTOCOL='sealed-memfd-synthetic-r-close-x-eof-available-v1'
NEG_RESULT='FIXED_SYNTHETIC_WRONG_FINAL_GRANT_REFUSED'
NEG_PENDING='NEGATIVE_REFUSAL_PENDING_MARKER'
def receipts(stdout,stderr):
    need(type(stdout) is bytes and stdout==PREWORK_READY+CLOSED and len(stdout)==39 and sha(stdout)=='3335d8871d5ed50f8f081f5a557ab6df007110ef2ec73aa4904488de8d77f2b4' and stderr==b'','exact 39-byte READY+CLOSED refusal, no DONE')
    return {'verified_refusal':True,'kind':NEG_RESULT,'stdout_sha256':sha(stdout),'payload_sha256':PAYLOAD_SHA,'payload_bytes':36,'valid_G_written':False,'native_exitcode':2,'positive_qualification':False,'real_corpus_used':False,'product_native_executed':False,'performance_claim':False}
def raw_event(pid,status,sig,message):
    need(type(pid) is int and pid>0 and exact_int(status,STOP) and type(sig) is str and len(sig)==256 and type(message) is str and len(message)==16,'exact negative raw kernel stop shape')
    sb=bytes.fromhex(sig);mb=bytes.fromhex(message)
    need(len(sb)==128 and len(mb)==8 and struct.unpack('<iii',sb[:12])==(5,0,0x605) and mb==b'\x00\x02'+b'\x00'*6,'exact raw siginfo and fixed 2<<8 exit event')
    return True
def checkpoint(q,d,expected,offset):
    need(type(q) is dict and set(q)=={'snapshot','input_fdinfo','sample','elapsed_s'},'exact live capability checkpoint')
    s=q['snapshot'];p=d['negative_grant'];i=p['identity'];pid=i['pid'];parent=d['ptrace_attach']['supervisor_pid']
    need(set(s)=={'identity','pidfd','fdinfo','pidfd_poll','tasks','owned','desc','proc_fds','limits','proc_stat','proc_status','exe'} and s['identity']==i and s['pidfd']==p['pidfd_number'] and s['fdinfo']==p['pidfd_fdinfo'] and s['pidfd_poll']==[] and s['desc']==[] and exact_list(s['tasks'],[pid]) and exact_list(s['owned'],[pid]) and s['proc_fds']==expected and s['limits']==[AS_SOFT,AS_HARD] and s['exe']==[i['dev'],i['ino']],'same positive live owned task, PIDFD, exec inode, exact complete descriptor map')
    g.exit_pidfd_binding(s['fdinfo'].encode('ascii'),pid);raw_state(s['proc_stat'],s['proc_status'],i,parent,False)
    base=d['ptrace_attach']['proc_status']
    def filters(raw):
        a=[r.split() for r in raw.splitlines() if r.startswith('Seccomp_filters:')]
        need(len(a)==1 and len(a[0])==2 and a[0][1].isdigit() and int(a[0][1])>0,'actual existing filter count');return int(a[0][1])
    need(filters(base)==filters(s['proc_status']),'unchanged live confinement')
    if INPUT in expected:
        child_info(q['input_fdinfo'],expected[INPUT],offset);need(q['input_fdinfo']['blocks']==d['corpus_capability']['sealed']['blocks'],'same live child backing')
    else:need(q['input_fdinfo'] is None,'actual no input FD after close')
    check_charge(q['sample'],d)
    need(positive_number(q['elapsed_s']) and q['sample']['elapsed_s']<=q['elapsed_s']<DEADLINE-CLEANUP_RESERVE,'ordered live charge')
def verify_input(d,stdout,stderr,status):
    c=d['corpus_capability'];p=d['negative_grant'];r=d['positive_preexec'];e=d['positive_exec'];ident=e['expected_fds'][INPUT];normal={k:v for k,v in e['expected_fds'].items() if k!=INPUT}
    need(d['scope']==NEG_SCOPE and d['result']==receipts(stdout,stderr) and status==b'','exact fixed harmless result; no other data')
    need(type(c) is dict and set(c)=={'read_samples','charge_checks','page_size','rounded_bytes','observed_block_bytes','revision','mfd_flags','rw_fd','ro_fd','rw_closed_errno','sealed','opened','charged_bytes','created_sample','preexec_fdinfo','preexec_parent','preexec_roles','preexec_raw_fds','exec_fdinfo','exec_parent','read_snapshot','read_writer','R_written','R_elapsed_s','closed_marker_elapsed_s','close_snapshot','closed_parent','parent_closed_elapsed_s','parent_closed_errno'},'exact corpus evidence schema')
    need(c['revision']==PREWORK_PROTOCOL and exact_int(c['mfd_flags'],0xb) and exact_int(c['rw_closed_errno'],errno.EBADF) and exact_int(c['parent_closed_errno'],errno.EBADF) and all(type(c[v]) is int and c[v]>2 and c[v]!=198 for v in ('rw_fd','ro_fd')) and c['ro_fd']!=c['rw_fd'] and str(c['ro_fd']) not in r['expected_fds'],'exact distinct owned parent capabilities and proven close')
    for name,offset,access in (('sealed',len(PAYLOAD),os.O_RDWR),('opened',0,os.O_RDONLY),('preexec_parent',0,os.O_RDONLY),('exec_parent',0,os.O_RDONLY),('closed_parent',len(PAYLOAD),os.O_RDONLY)):
        z=c[name];record(z,offset,access)
        need(all(z[k]==c['sealed'][k] for k in ('dev','ino','mode','size','mtime_ns','ctime_ns','blocks','seals','sha256')),'same immutable sealed inode through every observation')
    page=c['page_size'];need(type(page) is int and 4096<=page<=65536 and page&(page-1)==0,'actual bounded power-of-two sysconf page size')
    rounded=((len(PAYLOAD)+page-1)//page)*page
    blockbytes=c['sealed']['blocks']*512
    charge=max(rounded,blockbytes)
    need(exact_int(c['rounded_bytes'],rounded) and exact_int(c['observed_block_bytes'],blockbytes) and exact_int(c['charged_bytes'],charge) and 0<charge<=min(RSS_MAX,SCRATCH_MAX),'actual max of page-rounded payload and observed block backing')
    need(ident==[c['opened']['dev'],c['opened']['ino'],stat.S_IFREG,0] and r['expected_fds'][INPUT]==ident and normal.keys()=={'0','1','2'},'exact preexec and exec child capability and restored map')
    need(preexec_inventory(r['expected_fds'],e['expected_fds'],p['identity'],c['preexec_roles'],c['preexec_raw_fds']),'strict actual distinct preexec FD roles and raw flags')
    child_info(c['preexec_fdinfo'],ident,0);child_info(c['exec_fdinfo'],ident,0)
    need(c['preexec_raw_fds']['198']==c['preexec_fdinfo']['raw_fdinfo'],'same exact raw preexec fixed input info')
    need(c['preexec_fdinfo']['blocks']==c['exec_fdinfo']['blocks']==c['sealed']['blocks'],'same observed child backing')
    charges=c['charge_checks'];need(type(charges) is list and 1<=len(charges)<=512,'bounded actual charge observation inventory')
    last=0;observed=False
    for j in charges:
        need(type(j) is dict and set(j)=={'raw','charged','cleanup','backing_observed','charge_bytes'} and type(j['cleanup']) is bool and type(j['backing_observed']) is bool,'raw and charged resource capture')
        rj,sj=j['raw'],j['charged'];need(type(rj) is dict and set(rj)==set(sj)=={'elapsed_s','rss','workspace','tmp','scratch'} and all(type(rj[k]) is int and rj[k]>=0 for k in ('rss','workspace','tmp','scratch')) and rj['elapsed_s']==sj['elapsed_s'] and positive_number(sj['elapsed_s']) and last<=sj['elapsed_s']<DEADLINE and (j['cleanup'] or sj['elapsed_s']<DEADLINE-CLEANUP_RESERVE),'exact bounded monotonic raw sampling')
        need(not observed or j['backing_observed'],'no backing observation regression');observed=j['backing_observed']
        amount=charge if observed else rounded
        need(exact_int(j['charge_bytes'],amount) and sj=={**rj,'rss':rj['rss']+amount,'scratch':rj['scratch']+amount},'actual full conservative corpus backing charge on each sample')
        need(sj['rss']<=RSS_MAX and sj['scratch']<=SCRATCH_MAX and sj['workspace']>=WORK_MIN and sj['tmp']>=TMP_MIN,'unchanged resource caps')
        last=sj['elapsed_s']
    need(observed and next(j['charged'] for j in charges if j['backing_observed'])==c['created_sample'],'first observed backing charged at creation')
    pre_x=[j for j in charges if j['charged']['elapsed_s']<=p['grant_elapsed_s']]
    need(bool(pre_x),'actual charged sample inventory before X')
    latest=pre_x[-1]
    need(latest['charged']['elapsed_s']==p['last_live_sample_elapsed_s'] and latest['raw']['elapsed_s']==p['last_live_sample_elapsed_s'] and d['negative_intent']['intent_elapsed_s']<=p['last_live_sample_elapsed_s']<=p['grant_elapsed_s'] and latest['cleanup'] is False and latest['backing_observed'] is True,'exact latest charged post-intent live sample before X')
    charged=[j['charged'] for j in charges]
    need(max(j['rss'] for j in charged)==d['peak_aggregate_rss'] and max(j['scratch'] for j in charged)==d['scratch_peak'] and min(j['workspace'] for j in charged)==d['workspace_free_min'] and min(j['tmp'] for j in charged)==d['tmp_free_min'],'actual charged observations equal terminal peaks/minima')
    need(all(v in charged for v in (c['created_sample'],c['read_snapshot']['sample'],c['close_snapshot']['sample'],d['ptrace_exit_stop']['sample'],d['ptrace_continue']['sample'])),'all positive resource witnesses charged and present')
    check_charge(c['created_sample'],d)
    checkpoint(c['read_snapshot'],d,e['expected_fds'],0);checkpoint(c['close_snapshot'],d,normal,None)
    obs=c['read_samples'];need(type(obs) is list and 1<=len(obs)<=64,'bounded actual monotonic removal observations')
    absent=False;lastpos=0;lasttime=c['R_elapsed_s']
    for v in obs:
        need(type(v) is dict and set(v)=={'fdmap','input_fdinfo','elapsed_s'} and positive_number(v['elapsed_s']) and lasttime<=v['elapsed_s']<=c['close_snapshot']['elapsed_s'],'actual ordered read-phase observations')
        if v['fdmap']==normal:
            need(v['input_fdinfo'] is None,'no input evidence when absent');absent=True
        else:
            need(not absent and v['fdmap']==e['expected_fds'] and type(v['input_fdinfo']) is dict,'no additional or reappearing descriptors')
            pos=v['input_fdinfo']['offset'];need(type(pos) is int and lastpos<=pos<=len(PAYLOAD),'bounded monotonic child offset')
            child_info(v['input_fdinfo'],ident,pos);need(v['input_fdinfo']['blocks']==c['sealed']['blocks'],'same sampled child backing');lastpos=pos
        lasttime=v['elapsed_s']
    need(absent and obs[-1]['fdmap']==normal,'actual observed deletion before G')
    w=c['read_writer']
    need(type(w) is dict and set(w)=={'fd','identity','tracked','stdin_flags','writer_flags'} and exact_int(w['fd'],p['parent_writer_fd']) and w['identity']==p['parent_writer_identity'] and w['tracked']==p['tracked_parent_pipe_fds'] and exact_access_flags(w['stdin_flags'],os.O_RDONLY,regular=False) and exact_access_flags(w['writer_flags'],os.O_WRONLY,regular=False) and exact_int(c['R_written'],1),'same sole live writer across R and G')
    times=[c['created_sample']['elapsed_s'],d['ptrace_attach']['elapsed_s'],d['ptrace_attach']['preexec_ack_elapsed_s'],p['marker_elapsed_s'],p['exec_verified_elapsed_s'],c['read_snapshot']['elapsed_s'],c['R_elapsed_s'],c['closed_marker_elapsed_s'],c['close_snapshot']['elapsed_s'],c['parent_closed_elapsed_s'],p['last_live_sample_elapsed_s'],p['grant_elapsed_s'],p['writer_close_elapsed_s']]
    need(all(positive_number(t) for t in times) and times==sorted(times) and times[-1]<DEADLINE-CLEANUP_RESERVE,'actual ordered read permit, close evidence, final grant and EOF')
    for q in (d['ptrace_exit_stop'],d['ptrace_continue']):check_charge(q['sample'],d)
    return True
def negative_terminal(disk,stdout,stderr,status):
    """Pure positive proof; caller must independently observe actual return0."""
    need(type(disk) is dict and set(disk)=={'kind','original_guard_recovered','scope','final_event','failure','failure_oserror','exit_readiness_revision','prework_revision','fd_exit_revision','fd_exit_race','positive_prework','negative_grant','negative_intent','negative_intent_sha256','negative_work_granted','negative_protocol','corpus_capability','ptrace_revision','ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions','exit_race','cleanup_oserrors','phase','quiet_cpu_samples','positive_preexec','positive_exec','result','typed_native_failure','cleanup_errors','remaining_owned_children','child_reaped','exitcode','stdout_sha256','stderr_sha256','stdout_bytes','stderr_bytes','gate_status_sha256','peak_aggregate_rss','workspace_free_min','tmp_free_min','scratch_peak','elapsed_s'} and disk['kind']=='fixed-negative-guard-recovery-candidate-v1' and disk['original_guard_recovered'] is False and disk['final_event'] in (NEG_RESULT,NEG_PENDING),'exact complete fixed negative terminal schema')
    need(disk['exit_readiness_revision']==g.EXIT_READINESS_REVISION and disk['exit_race'] is None and disk['fd_exit_race'] is None and disk['fd_exit_revision']==FD_EXIT_REVISION and disk['positive_prework'] is None and disk['negative_work_granted'] is False and disk['negative_protocol']==NEG_PROTOCOL,'exact negative-only terminal; no accepted race or positive grant')
    need(disk.get('typed_native_failure') is None and len(disk['quiet_cpu_samples'])==5 and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=25 for v in disk['quiet_cpu_samples']),'actual five quiet samples and no typed failure')
    need(type(disk['elapsed_s']) in (float,int) and math.isfinite(disk['elapsed_s']) and 0<disk['elapsed_s']<DEADLINE and all(type(disk[k]) is int for k in ('peak_aggregate_rss','workspace_free_min','tmp_free_min','scratch_peak')) and 0<disk['peak_aggregate_rss']<=RSS_MAX and disk['workspace_free_min']>=WORK_MIN and disk['tmp_free_min']>=TMP_MIN and 0<=disk['scratch_peak']<=SCRATCH_MAX,'actual unchanged resource and deadline evidence')
    need(disk.get('prework_revision')==PREWORK_REVISION and type(disk.get('negative_grant')) is dict,'exact new prework-aware terminal')
    p=disk['negative_grant'];expected={'protocol','marker_sha256','marker_bytes','marker_elapsed_s','exec_verified_elapsed_s','last_live_sample_elapsed_s','identity','positive_exec_sha256','status_eof','child_tasks','remaining_child_descendants','pidfd_number','pidfd_fdinfo','pidfd_poll_events','stdin_identity','stdin_access_mode','stdin_blocking','parent_writer_fd','parent_writer_identity','parent_writer_access_mode','parent_writer_blocking','tracked_parent_pipe_fds','grant_hex','grant_written_bytes','grant_elapsed_s','writer_closed','writer_close_errno','writer_close_elapsed_s','valid_G_written','positive_grant_called','grant_before_close_snapshot_sha256'}
    need(p['valid_G_written'] is False and p['positive_grant_called'] is False and p['grant_before_close_snapshot_sha256']==sha(canon(disk['corpus_capability']['close_snapshot'])) and set(p)==expected and p['protocol']==NEG_PROTOCOL and p['marker_sha256']==sha(PREWORK_READY) and type(p['marker_bytes']) is int and p['marker_bytes']==len(PREWORK_READY),'exact prework marker proof')
    ready=disk['positive_preexec'];exe=disk['positive_exec'];ident=ready['identity'];pid=ident['pid']
    need(type(ident) is dict and set(ident)=={'pid','start','sid','pgid','dev','ino'} and all(type(v) is int and v>=0 for v in ident.values()) and type(pid) is int and pid>0 and ident==exe['identity']==p['identity'] and ident['sid']==ident['pgid']==pid and ident['start']>0 and exe['actual_exe']==[ident['dev'],ident['ino']] and ready['limits']==exe['limits']==[AS_SOFT,AS_HARD] and ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True and p['status_eof'] is True and g.shape(ready['ready_frame_sha256']) and p['positive_exec_sha256']==sha(canon(exe)),'exact positive preexec, live exec, inode, limits and status EOF before workload grant')
    q=disk['negative_intent']
    need(type(q) is dict and set(q)=={'kind','protocol','identity','positive_exec_sha256','close_snapshot_sha256','pidfd','pidfd_fdinfo','closed_parent_offset','closed_parent_errno','writer_fd','writer_identity','tracked_parent_pipe_fds','valid_G_written','wrong_grant_hex','expected_wait_raw','intent_elapsed_s'} and q['kind']=='fixed-wrong-final-grant-intent-v1' and q['protocol']==NEG_PROTOCOL and q['identity']==ident and q['positive_exec_sha256']==p['positive_exec_sha256'] and q['close_snapshot_sha256']==p['grant_before_close_snapshot_sha256'] and q['pidfd']==p['pidfd_number'] and q['pidfd_fdinfo']==p['pidfd_fdinfo'] and exact_int(q['closed_parent_offset'],36) and exact_int(q['closed_parent_errno'],errno.EBADF) and q['writer_fd']==p['parent_writer_fd'] and q['writer_identity']==p['parent_writer_identity'] and q['tracked_parent_pipe_fds']==p['tracked_parent_pipe_fds'] and q['valid_G_written'] is False and q['wrong_grant_hex']=='58' and exact_int(q['expected_wait_raw'],0x200) and positive_number(q['intent_elapsed_s']) and disk['corpus_capability']['parent_closed_elapsed_s']<=q['intent_elapsed_s']<=p['last_live_sample_elapsed_s']<=p['grant_elapsed_s'] and disk['negative_intent_sha256']==sha(canon(q)+b'\n'),'exact immutable intent, source-bound close proof and fresh pre-X sample')
    rfd=ready['expected_fds'];efd=exe['expected_fds']
    need(rfd==ready['observed_fds'] and efd==exe['observed_fds'] and len(rfd)==7 and set(efd)=={'0','1','2','198'} and efd=={k:rfd[k] for k in efd},'positive exact six-FD preexec and three-FD exec')
    need(all(type(k) is str and k.isdigit() and type(v) is list and len(v)==4 and all(type(x) is int and x>=0 for x in v) for k,v in rfd.items()),'canonical complete FD identity')
    extras={k:v for k,v in rfd.items() if k not in efd};pinned=[v for v in extras.values() if v[:2]==[ident['dev'],ident['ino']]]
    need(preexec_inventory(rfd,efd,ident,disk['corpus_capability']['preexec_roles'],disk['corpus_capability']['preexec_raw_fds']),'independent strict preexec role/flag and inode inventory')
    need(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extras.values()) and all(v[3]==0 for v in efd.values()),'pinned executable FD and exact close-on-exec evidence')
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
    need(p['grant_hex']=='58' and type(p['grant_written_bytes']) is int and p['grant_written_bytes']==1 and p['writer_closed'] is True and type(p['writer_close_errno']) is int and p['writer_close_errno']==errno.EBADF,'exact one granted byte, actual writer closure enables EOF')
    times=[p[k] for k in ('marker_elapsed_s','exec_verified_elapsed_s','last_live_sample_elapsed_s','grant_elapsed_s','writer_close_elapsed_s')]
    need(all(type(x) in (int,float) and math.isfinite(x) for x in times) and 0<times[0]<=times[1]<=times[2]<=times[3]<=times[4]<DEADLINE-CLEANUP_RESERVE and times[4]<=disk['elapsed_s']<DEADLINE,'actual ordered marker, exec, live sample, grant and EOF under original deadline')
    # The helper's exact source proves no graph/seeds/threads/body until one
    # grant then EOF. Raw marker+body are preserved, never synthesize receipts.
    need(type(stdout) is bytes and type(stderr) is bytes and type(status) is bytes and stdout==PREWORK_READY+CLOSED and len(stdout)+len(stderr)<=OUTPUT_MAX and stderr==status==b'','exact bounded marker and native body, no stderr/status')
    need(disk['stdout_sha256']==sha(stdout) and disk['stdout_bytes']==len(stdout) and disk['stderr_sha256']==sha(stderr) and disk['stderr_bytes']==0 and disk['gate_status_sha256']==sha(status),'native raw output and status digests')
    need(type(disk['result']) is dict and disk['result']==receipts(stdout,stderr),'unchanged exact workload receipt adapter PASS')
    need(disk['fd_exit_race'] is None and disk['exit_race'] is None,'no accepted old exit race')
    return True

def verify(d,stdout,stderr,status):
    g.need(d['ptrace_revision']==REVISION and d['exit_race'] is None and d['fd_exit_race'] is None and d['phase']=='negative-complete' and d['failure'] is None and d['failure_oserror'] is None and d['cleanup_errors']==d['cleanup_oserrors']==d['remaining_owned_children']==[] and exact_int(d['exitcode'],2) and d['child_reaped'] is True,'distinct actual clean kernel exit proof only')
    a=d['ptrace_attach'];x=d['ptrace_exit_stop'];z=d['ptrace_continue'];actions=d['ptrace_actions'];i=d['positive_exec']['identity'];p=i['pid'];pre=d['negative_grant'];ready=d['positive_preexec'];pf=pre['pidfd_number'];parent=a['supervisor_pid']
    g.need(set(a)=={'identity','pidfd','fdinfo','pidfd_poll','tasks','owned','desc','proc_fds','limits','proc_stat','proc_status','supervisor_pid','elapsed_s','preexec_ack_elapsed_s'} and set(x)=={'wait_pid','wait_status','wait_elapsed_s','siginfo_hex','eventmsg_hex','identity','pidfd','fdinfo','pidfd_poll','tasks','owned','desc','proc_fds','limits','proc_stat','proc_status','exe','stream_hashes','stream_sizes','eof','drained_to_eagain','receipt_sha256','supervisor_as','child_vms','sample','elapsed_s'} and set(z)=={'fdinfo_before','fdinfo_after','poll_ms','poll_started_s','poll_elapsed_s','pidfd_events','wait_pid','wait_status','wait_elapsed_s','stream_hashes','stream_sizes','eof','owned','sample'},'exact trace evidence record keys')
    g.need(type(parent) is int and parent>0 and parent!=p and a['identity']==x['identity']==ready['identity']==pre['identity']==i and a['proc_fds']==ready['observed_fds']==ready['expected_fds'] and x['proc_fds']=={q:f for q,f in d['positive_exec']['observed_fds'].items() if q!='198'} and d['positive_exec']['observed_fds']==d['positive_exec']['expected_fds'] and a['limits']==x['limits']==ready['limits']==[g.AS_SOFT,g.AS_HARD] and x['exe']==d['positive_exec']['actual_exe']==[i['dev'],i['ino']],'exact preexec and stopped live FD/identity/inode/limits')
    g.need(all(exact_int(q['pidfd'],pf) and q['fdinfo']==pre['pidfd_fdinfo'] and q['pidfd_poll']==[] and exact_list(q['tasks'],[p]) and exact_list(q['owned'],[p]) and q['desc']==[] for q in (a,x)),'same live bound unreadable PIDFD and sole owned child/task')
    g.exit_pidfd_binding(pre['pidfd_fdinfo'].encode('ascii'),p)
    raw_state(a['proc_stat'],a['proc_status'],i,parent,False); vms=raw_state(x['proc_stat'],x['proc_status'],i,parent,True)
    def filters(raw):
        rows=[line.split() for line in raw.splitlines() if line.startswith('Seccomp_filters:')]
        g.need(len(rows)==1 and len(rows[0])==2 and rows[0][1].isdigit() and int(rows[0][1])>0,'actual existing seccomp filter count');return int(rows[0][1])
    g.need(filters(a['proc_status'])==filters(x['proc_status']),'unchanged seccomp filter count; no policy modification')
    g.need(raw_event(x['wait_pid'],x['wait_status'],x['siginfo_hex'],x['eventmsg_hex']) and exact_int(x['wait_pid'],p),'exact owned raw exit event')
    g.need(type(actions) is list and len(actions)==4,'exact four ptrace calls')
    for call,req,arg in zip(actions,(SEIZE,GETSIGINFO,GETEVENTMSG,CONT),(OPTIONS,'siginfo-output','eventmsg-output',0)):
        g.need(set(call)=={'request','pid','addr','data','return','errno','elapsed_s'} and exact_int(call['request'],req) and exact_int(call['pid'],p) and exact_int(call['addr'],0) and type(call['data'])==type(arg) and call['data']==arg and exact_int(call['return'],0) and exact_int(call['errno'],0) and positive_number(call['elapsed_s']),'exact owned ptrace operation and result')
    g.need(x['eof']==['status'] and x['drained_to_eagain'] is True and stdout==PREWORK_READY+CLOSED and stderr==status==b'' and x['stream_hashes']==[g.sha(stdout),g.sha(stderr),g.sha(status)] and exact_list(x['stream_sizes'],[len(stdout),0,0]) and x['receipt_sha256']==g.sha(g.canon(d['result'])),'exact stopped drained harmless receipt; no early EOF')
    g.need(type(x['supervisor_as']) is list and len(x['supervisor_as'])==2 and all(type(v) is int and v>0 for v in x['supervisor_as']) and x['supervisor_as'][0]==x['supervisor_as'][1]==g.AS_HARD-vms and exact_int(x['child_vms'],vms) and vms<=g.AS_SOFT,'conservative unchanged aggregate bound through kernel teardown')
    sample(x['sample'],d);sample(z['sample'],d)
    g.need(z['fdinfo_before']==z['fdinfo_after']==pre['pidfd_fdinfo'] and type(z['pidfd_events']) is list and len(z['pidfd_events'])==1 and exact_list(z['pidfd_events'][0],[pf,1]) and exact_int(z['wait_pid'],p) and exact_int(z['wait_status'],0x200) and z['eof']==['status','stderr','stdout'] and z['stream_hashes']==x['stream_hashes'] and z['stream_sizes']==x['stream_sizes'] and z['owned']==[],'same actual zero exit, unchanged streams/all EOF/empty owner')
    g.need(type(z['poll_ms']) is int and 1<=z['poll_ms']<=50 and positive_number(z['poll_elapsed_s']) and z['poll_elapsed_s']<=z['poll_ms']/1000,'single bounded final PIDFD wait')
    times=[actions[0]['elapsed_s'],a['elapsed_s'],a['preexec_ack_elapsed_s'],pre['marker_elapsed_s'],pre['grant_elapsed_s'],pre['writer_close_elapsed_s'],x['wait_elapsed_s'],actions[1]['elapsed_s'],actions[2]['elapsed_s'],x['sample']['elapsed_s'],x['elapsed_s'],actions[3]['elapsed_s'],z['poll_started_s'],z['poll_started_s']+z['poll_elapsed_s'],z['wait_elapsed_s'],z['sample']['elapsed_s']]
    g.need(all(positive_number(t) for t in times) and times==sorted(times) and times[-1]<g.DEADLINE-g.CLEANUP_RESERVE and times[-1]<=d['elapsed_s']<g.DEADLINE,'actual ordered attach before ACK/G, kernel stop, receipt, continue, bounded reap and cleanup')
    return True
