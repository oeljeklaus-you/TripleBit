"""Independent pure EEIE-resident-specific kernel exit-stop proof verifier; never performs OS actions."""
import math, struct, pathlib, re
import recovery_guard as g
import eeie_resident_bench_receipts as receipt
import prework_guard as h
import eeie_scope as scope
SCOPE=scope.SCOPE
def exact_receipt(stdout,stderr,mode,bundle):
    g.need(mode in scope.ROLES and stderr==b'' and stdout.startswith(h.PREWORK_READY) and type(bundle) is int and 0<=bundle<14 and len(stdout)<=g.OUTPUT_MAX,'exact fixed EEIE resident receipt')
    work,group=scope.workload(bundle)
    plan,raw=receipt.load_plan(pathlib.Path(__file__).resolve(strict=True).parent/'eeie-resident-bench-plan.json')
    g.need(g.sha(raw)=='bdbc7d13b220096a30a1cfcba6dd9aedf03dabec1aacca4f6ed65cd59f484db8','exact fixed plan bytes')
    classes=receipt.parse(stdout[len(h.PREWORK_READY):],plan,work,group)
    g.need(len(classes)==len(plan['groups'][group]['classes']) and sum(c['calls'] for c in classes)==sum(c['calls'] for c in plan['groups'][group]['classes']),'exact fixed resident receipt count')
    return {'bundle':bundle,'mode':mode,'work':work,'group':group,'classes':classes,'logical_frames':len(classes),'timed_queries':sum(c['calls'] for c in classes),'direct_class_sum_ns':sum(c['direct_wall_ns'] for c in classes),'verified':True,'stdout_sha256':g.sha(stdout),'body_stdout_sha256':g.sha(stdout[len(h.PREWORK_READY):]),'prework_marker_sha256':g.sha(h.PREWORK_READY)}

REVISION='owned-kernel-exit-stop-v1'
SEIZE=0x4206; OPTIONS=0x100040; GETSIGINFO=0x4202; GETEVENTMSG=0x4201; CONT=7
STOP=0x6057f; SI_CODE=0x605
def exact_int(x,y):return type(x) is int and x==y
def exact_list(x,expected):
    return type(x) is list and len(x)==len(expected) and all(exact_int(a,b) for a,b in zip(x,expected))
def positive_number(x):return type(x) in (float,int) and math.isfinite(x) and x>0
def raw_state(stat,status,ident,parent,traced_stop):
    g.need(type(stat) is str and stat.isascii() and len(stat)<=65536 and type(status) is str and status.isascii() and len(status)<=65536,'bounded raw proc records')
    p=ident['pid']; f=stat[stat.rfind(')')+2:].split()
    g.need(stat.rfind(')')>0 and len(f)>19 and int(stat.split(' ',1)[0])==p and int(f[19])==ident['start'] and int(f[3])==ident['sid'] and int(f[2])==ident['pgid'] and int(f[1])==parent,'exact raw PID/start/session/group/parent')
    if traced_stop:g.need(f[0]=='t','actual tracing stop')
    def field(k):
        rows=[r.split(':',1)[1].strip() for r in status.splitlines() if r.startswith(k+':')]
        g.need(len(rows)==1,'unique proc status field '+k);return rows[0]
    g.need(int(field('TracerPid'))==parent and int(field('Pid'))==p and int(field('PPid'))==parent and int(field('Threads'))==1,'actual tracer, owned sole task')
    g.need(field('NoNewPrivs')=='1' and field('CapEff')=='0000000000000000' and field('CapPrm')=='0000000000000000' and field('Seccomp')=='2','unchanged confined privilege and seccomp mode')
    if traced_stop:g.need(field('State').split()[0]=='t','actual raw status tracing stop')
    rows=[r for r in status.splitlines() if r.startswith('VmSize:')]
    g.need(len(rows)==1,'unique exact VmSize field')
    match=re.fullmatch(r'VmSize:[ \t]+([1-9][0-9]{0,15})[ \t]+kB',rows[0])
    g.need(match is not None,'canonical positive integer kB VmSize')
    return int(match.group(1))*1024
def raw_event(pid,status,sig,message):
    g.need(exact_int(pid,pid) and pid>0 and exact_int(status,STOP) and type(sig) is str and len(sig)==256 and type(message) is str and len(message)==16,'exact raw exit stop shape')
    g.need(struct.unpack('<iii',bytes.fromhex(sig)[:12])==(5,0,SI_CODE) and struct.unpack('<Q',bytes.fromhex(message))[0]==0,'exact kernel siginfo and exit event raw0')
    return True
def sample(s,d):
    g.need(type(s) is dict and set(s)=={'elapsed_s','rss','workspace','tmp','scratch'} and positive_number(s['elapsed_s']) and s['elapsed_s']<g.DEADLINE-g.CLEANUP_RESERVE and all(type(s[k]) is int for k in ('rss','workspace','tmp','scratch')) and 0<s['rss']<=d['peak_aggregate_rss']<=g.RSS_MAX and g.WORK_MIN<=d['workspace_free_min']<=s['workspace'] and g.TMP_MIN<=d['tmp_free_min']<=s['tmp'] and 0<=s['scratch']<=d['scratch_peak']<=g.SCRATCH_MAX,'original exact caps')
def verify(d,stdout,stderr,status):
    g.need(d['ptrace_revision']==REVISION and d['exit_race'] is None and d['fd_exit_race'] is None and d['phase']=='pass' and d['failure'] is None and d['failure_oserror'] is None and d['cleanup_errors']==d['cleanup_oserrors']==d['remaining_owned_children']==[] and exact_int(d['exitcode'],0) and d['child_reaped'] is True,'distinct actual clean kernel exit proof only')
    a=d['ptrace_attach'];x=d['ptrace_exit_stop'];z=d['ptrace_continue'];actions=d['ptrace_actions'];i=d['positive_exec']['identity'];p=i['pid'];pre=d['positive_prework'];ready=d['positive_preexec'];pf=pre['pidfd_number'];parent=a['supervisor_pid']
    g.need(set(a)=={'identity','pidfd','fdinfo','pidfd_poll','tasks','owned','desc','proc_fds','limits','proc_stat','proc_status','supervisor_pid','elapsed_s','preexec_ack_elapsed_s'} and set(x)=={'wait_pid','wait_status','wait_elapsed_s','siginfo_hex','eventmsg_hex','identity','pidfd','fdinfo','pidfd_poll','tasks','owned','desc','proc_fds','limits','proc_stat','proc_status','exe','stream_hashes','stream_sizes','eof','drained_to_eagain','receipt_sha256','supervisor_as','child_vms','sample','elapsed_s'} and set(z)=={'fdinfo_before','fdinfo_after','poll_ms','poll_started_s','poll_elapsed_s','pidfd_events','wait_pid','wait_status','wait_elapsed_s','stream_hashes','stream_sizes','eof','owned','sample'},'exact trace evidence record keys')
    g.need(type(parent) is int and parent>0 and parent!=p and a['identity']==x['identity']==ready['identity']==pre['identity']==i and a['proc_fds']==ready['observed_fds']==ready['expected_fds'] and x['proc_fds']==d['positive_exec']['observed_fds']==d['positive_exec']['expected_fds'] and a['limits']==x['limits']==ready['limits']==[g.AS_SOFT,g.AS_HARD] and x['exe']==d['positive_exec']['actual_exe']==[i['dev'],i['ino']],'exact preexec and stopped live FD/identity/inode/limits')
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
    g.need(x['eof']==['status'] and x['drained_to_eagain'] is True and d['scope']==SCOPE and stderr==status==b'' and g.canon(d['result'])==g.canon(exact_receipt(stdout,stderr,d['result']['mode'],d['result']['bundle'])) and x['stream_hashes']==[g.sha(stdout),g.sha(stderr),g.sha(status)] and exact_list(x['stream_sizes'],[len(stdout),0,0]) and x['receipt_sha256']==g.sha(g.canon(d['result'])),'exact stopped drained EEIE-resident-specific complete receipt; no early EOF')
    g.need(type(x['supervisor_as']) is list and len(x['supervisor_as'])==2 and all(type(v) is int and v>0 for v in x['supervisor_as']) and x['supervisor_as'][0]==x['supervisor_as'][1]==g.AS_HARD-vms and exact_int(x['child_vms'],vms) and vms<=g.AS_SOFT,'conservative unchanged aggregate bound through kernel teardown')
    sample(x['sample'],d);sample(z['sample'],d)
    g.need(z['fdinfo_before']==z['fdinfo_after']==pre['pidfd_fdinfo'] and type(z['pidfd_events']) is list and len(z['pidfd_events'])==1 and exact_list(z['pidfd_events'][0],[pf,1]) and exact_int(z['wait_pid'],p) and exact_int(z['wait_status'],0) and z['eof']==['status','stderr','stdout'] and z['stream_hashes']==x['stream_hashes'] and z['stream_sizes']==x['stream_sizes'] and z['owned']==[],'same actual zero exit, unchanged streams/all EOF/empty owner')
    g.need(type(z['poll_ms']) is int and 1<=z['poll_ms']<=50 and positive_number(z['poll_elapsed_s']) and z['poll_elapsed_s']<=z['poll_ms']/1000,'single bounded final PIDFD wait')
    times=[actions[0]['elapsed_s'],a['elapsed_s'],a['preexec_ack_elapsed_s'],pre['marker_elapsed_s'],pre['grant_elapsed_s'],pre['writer_close_elapsed_s'],x['wait_elapsed_s'],actions[1]['elapsed_s'],actions[2]['elapsed_s'],x['sample']['elapsed_s'],x['elapsed_s'],actions[3]['elapsed_s'],z['poll_started_s'],z['poll_started_s']+z['poll_elapsed_s'],z['wait_elapsed_s'],z['sample']['elapsed_s']]
    g.need(all(positive_number(t) for t in times) and times==sorted(times) and times[-1]<g.DEADLINE-g.CLEANUP_RESERVE and times[-1]<=d['elapsed_s']<g.DEADLINE,'actual ordered attach before ACK/G, kernel stop, receipt, continue, bounded reap and cleanup')
    return True
