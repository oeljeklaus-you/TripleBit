"""Pure diagnostic evidence verification and exact completed-native file sealing."""
import errno,math,stat
import recovery_guard as g
import finite_admission as c
import finite_first_error as d
import finite_kernel_exit_observer as kernel
def finite(x):return type(x) in (int,float) and math.isfinite(x)
def integer(x):return type(x) is int and x>=0
def digest(x):return type(x) is str and g.shape(x)
def snapshot(s,at):
    keys={'guard_start_s','guard_end_s','phase','executed','work_granted','identity','pid','pidfd_number','reaped','exitcode','last_wait_event','stream_sizes','stream_sha256','maps_samples','maps_sha256','peak_aggregate_rss','workspace_free_min','tmp_free_min','scratch_peak'}
    g.need(type(s) is dict and set(s)==keys and finite(s['guard_start_s']) and s['guard_end_s']==s['guard_start_s']+g.DEADLINE and s['guard_start_s']<=at<s['guard_end_s']-g.CLEANUP_RESERVE,'exact already observed inner deadline')
    g.need(s['phase'] in ('init','quiet','ready','executed','pass') and all(type(s[k]) is bool for k in ('executed','work_granted','reaped')) and (s['pid'] is None or integer(s['pid']) and s['pid']>0) and (s['pidfd_number'] is None or integer(s['pidfd_number'])) and (s['exitcode'] is None or type(s['exitcode']) is int),'strict driver fields')
    i=s['identity']
    if i is not None:g.need(type(i) is dict and set(i)=={'pid','start','sid','pgid','dev','ino'} and all(integer(x) for x in i.values()) and i['pid']==s['pid']==i['sid']==i['pgid'] and i['pid']>0 and i['start']>0,'observed owned identity')
    e=s['last_wait_event']
    if e is not None:g.need(type(e) is dict and set(e)=={'wait_pid','wait_status','wait_elapsed_s'} and type(e['wait_pid']) is int and e['wait_pid']==s['pid'] and integer(e['wait_status']) and finite(e['wait_elapsed_s']) and 0<=e['wait_elapsed_s']<=at-s['guard_start_s'],'actual prior owned wait event')
    n=s['stream_sizes'];h=s['stream_sha256'];m=s['maps_sha256']
    g.need(type(n) is list and len(n)==3 and all(integer(x) for x in n) and n[0]+n[1]<=g.OUTPUT_MAX and n[2]<=g.OUTPUT_MAX and type(h) is list and len(h)==3 and all(digest(x) for x in h),'bounded observed stream prefixes')
    g.need(type(m) is list and len(m)==3 and all(x is None or digest(x) for x in m) and integer(s['maps_samples']) and all(integer(s[k]) for k in ('peak_aggregate_rss','workspace_free_min','tmp_free_min','scratch_peak')),'bounded maps and resource observations')
def same_progress(previous,current):
    g.need(previous['guard_start_s']==current['guard_start_s'] and previous['guard_end_s']==current['guard_end_s'] and (previous['identity'] is None or previous['identity']==current['identity']) and (previous['pidfd_number'] is None or previous['pidfd_number']==current['pidfd_number']) and (not previous['work_granted'] or current['work_granted']) and (not previous['executed'] or current['executed']),'stable identity and monotonic lifecycle')
    g.need(all(a<=b for a,b in zip(previous['stream_sizes'],current['stream_sizes'])) and previous['maps_samples']<=current['maps_samples'] and previous['peak_aggregate_rss']<=current['peak_aggregate_rss'] and previous['scratch_peak']<=current['scratch_peak'] and previous['workspace_free_min']>=current['workspace_free_min'] and previous['tmp_free_min']>=current['tmp_free_min'] and (previous['maps_sha256'][0] is None or previous['maps_sha256'][0]==current['maps_sha256'][0]),'monotonic observed evidence')
def verify_child_bytes(records,binding,start,require_complete=False,timeout_at=None):
    # Each key is the exact relative path, every value a sealed/externally
    # verified raw canonical record. Missing evidence always stays HOLD.
    g.need(type(records) is dict and type(start) in (int,float) and math.isfinite(start) and start>0 and (timeout_at is None or finite(timeout_at) and timeout_at>=start),'exact diagnostic record collection')
    names={'guard-entry':'proof/first-error-guard-entry.json','driver-ready':'inner/first-error-driver-ready.json','grant-eof':'inner/first-error-grant-eof.json','kernel-exit-stop':'inner/first-error-kernel-exit-stop.json'}
    errors={'proof/first-error-first-error.json','inner/first-error-first-error.json'}
    g.need(set(records)<=set(names.values())|errors and len(set(records)&errors)<=1 and len(records)<=6 and sum(len(x) for x in records.values())<=d.CHILD_TOTAL,'exact bounded diagnostic inventory')
    seen=[];last=None;last_time=start;prev=None;grant=None;stop=None;first_error=None
    def decode(path,name):
        nonlocal last,last_time,prev
        raw=records[path];g.need(type(raw) is bytes and 0<len(raw)<=d.CHILD_LIMIT,'bounded raw child record');q=g.unique_json(raw)
        g.need(raw==g.canon(q)+b'\n' and set(q)=={'kind','binding','stage','observed_monotonic_s','outer_elapsed_s','previous_sha256','payload'} and q['kind']=='finite-first-error-child-v1' and q['binding']==binding and q['stage']==name and q['previous_sha256']==last,'exact canonical child custody chain')
        at=q['observed_monotonic_s'];g.need(finite(at) and last_time<=at<start+g.DEADLINE-g.CLEANUP_RESERVE and q['outer_elapsed_s']==at-start and (timeout_at is None or at<=timeout_at),'strict chronological original deadline')
        pl=q['payload'];g.need(type(pl) is dict and set(pl)=={'driver','event'},'exact payload shape')
        s=pl['driver']
        if s is not None:
            snapshot(s,at)
            if prev is not None:same_progress(prev,s)
            prev=s
        else:g.need(prev is None,'no loss of existing driver evidence')
        last=g.sha(raw);last_time=at
        return q
    for name in d.STAGES:
        path=names[name]
        if path not in records:break
        q=decode(path,name);seen.append(name);pl=q['payload'];s=pl['driver'];e=pl['event']
        if name=='guard-entry':g.need(s is None and type(e) is dict and set(e)=={'launch_sha256','attempt_sha256'} and e['launch_sha256']==binding['child_launch_sha256'] and e['attempt_sha256']==binding['child_attempt_sha256'],'exact actual guard entry')
        elif name=='driver-ready':g.need(s is not None and s['phase']=='init' and s['identity'] is None and s['pid'] is None and s['pidfd_number'] is None and not s['executed'] and not s['work_granted'] and s['stream_sizes']==[0,0,0] and s['last_wait_event'] is None and e is None,'actual constructed driver before native')
        elif name=='grant-eof':
            g.need(s is not None and s['phase']=='executed' and s['executed'] and s['work_granted'] and s['identity'] is not None and integer(s['pidfd_number']) and s['maps_sha256'][0] is not None and type(e) is dict and set(e)=={'positive_prework_sha256','grant_hex','grant_written_bytes','writer_closed','writer_close_errno','grant_elapsed_s','writer_close_elapsed_s','positive_exec_sha256','pidfd_info_sha256','fd3_identity'},'actual grant schema')
            f=e['fd3_identity'];g.need(type(f) is list and len(f)==4 and all(integer(x) for x in f) and f[2]==stat.S_IFREG and f[3]==g.os.O_CLOEXEC and e['grant_hex']=='47' and type(e['grant_written_bytes']) is int and e['grant_written_bytes']==1 and e['writer_closed'] is True and type(e['writer_close_errno']) is int and e['writer_close_errno']==errno.EBADF and all(digest(e[k]) for k in ('positive_prework_sha256','positive_exec_sha256','pidfd_info_sha256')) and finite(e['grant_elapsed_s']) and finite(e['writer_close_elapsed_s']) and 0<e['grant_elapsed_s']<=e['writer_close_elapsed_s']<g.DEADLINE-g.CLEANUP_RESERVE and e['writer_close_elapsed_s']<=q['observed_monotonic_s']-s['guard_start_s'],'exact observed positive G plus writer EOF, pinned FD3 metadata')
            grant=q
        elif name=='kernel-exit-stop':
            g.need(grant is not None and s is not None and s['work_granted'] and not s['reaped'] and type(e) is dict and set(e)=={'wait_pid','wait_status','wait_elapsed_s'} and e==s['last_wait_event'] and e['wait_status']==kernel.STOP and e['wait_pid']==s['pid'] and grant['payload']['event']['writer_close_elapsed_s']<=e['wait_elapsed_s'],'existing exact observed kernel stop, no inferred CONT')
            stop=q
    g.need(all(names[n] in records if n in seen else names[n] not in records for n in d.STAGES),'no missing or out-of-order milestone')
    if set(records)&errors:
        path=next(iter(set(records)&errors));first_error=decode(path,'first-error');e=first_error['payload']['event'];s=first_error['payload']['driver']
        g.need(type(e) is dict and set(e)=={'location','error'} and e['location'] in ('execute-before-cleanup','cleanup','post-cleanup-capture','post-cleanup-terminal-validation','guard-call-boundary') and type(e['error']) is dict and set(e['error'])=={'type','repr','os_error'},'exact first observed exception')
        er=e['error'];oserr=er['os_error'];g.need(type(er['type']) is str and 0<len(er['type'])<=128 and type(er['repr']) is str and 0<len(er['repr'])<=4096 and (oserr is None or type(oserr) is dict and set(oserr)=={'errno','path','type'} and oserr['type']==er['type'] and (oserr['errno'] is None or type(oserr['errno']) is int) and (oserr['path'] is None or type(oserr['path']) is str and len(oserr['path'])<=4096)),'bounded exact error detail')
        g.need((path.startswith('inner/') and 'driver-ready' in seen and s is not None) or (path.startswith('proof/') and 'driver-ready' not in seen and s is None),'first-error located at existing stage')
    if require_complete:g.need(seen==list(d.STAGES) and first_error is None,'actual all milestones, never qualification')
    return {'classification':'HOLD_DIAGNOSTIC_EVIDENCE_ONLY','stages':seen,'last_sha256':last,'first_error':first_error,'grant':grant,'stop':stop}
def verify_child_records(proof,out,binding,start,require_complete=False,timeout_at=None):
    paths={}
    for p in proof.iterdir():
        if p.name.startswith('first-error-'):paths['proof/'+p.name]=c.sealed_read(p,d.CHILD_LIMIT)
    inner=out/'first-error-diagnostic'
    if inner.exists():
        d.owner_directory(inner)
        for p in inner.iterdir():
            paths['inner/'+p.name]=c.sealed_read(p,d.CHILD_LIMIT)
    return verify_child_bytes(paths,binding,start,require_complete,timeout_at)
def seal_completed_native(out):
    expected={'terminal.json':g.MIB,'completion.json':4096,'default-scope.json':g.MIB,**{n:g.OUTPUT_MAX for n in c.STREAM_FILES}}
    g.need(out.resolve(strict=True)==out and {p.name for p in out.iterdir()}==set(expected)|{'first-error-diagnostic'},'strict old native plus single distinct diagnostic directory')
    d.owner_directory(out/'first-error-diagnostic')
    for n,limit in expected.items():c.seal_existing(out/n,limit,n in c.STREAM_FILES)
def verify_timeout(raw,launch_raw,binding,expected_argv):
    l=g.unique_json(launch_raw);q=g.unique_json(raw)
    g.need(raw==g.canon(q)+b'\n' and launch_raw==g.canon(l)+b'\n' and len(raw)<=d.OUTER_LIMIT and len(launch_raw)<=d.OUTER_LIMIT and set(q)==set(l)=={'kind','stage','binding','payload'} and q['kind']==l['kind']=='finite-first-error-outer-v1' and q['stage']=='timeout' and l['stage']=='launch' and q['binding']==l['binding']==binding,'exact separate outer records')
    p=q['payload'];a=l['payload']
    g.need(set(a)=={'argv','start_monotonic_s','deadline_s','initial_scratch'} and a['argv']==expected_argv and type(expected_argv) is list and all(type(x) is str and x for x in expected_argv) and a['deadline_s']==g.DEADLINE and integer(a['initial_scratch']) and a['initial_scratch']+d.CHILD_TOTAL+d.OUTER_TOTAL<=g.SCRATCH_MAX and set(p)=={'kind','requested_s','started_monotonic_s','dispatch_monotonic_s','absolute_deadline_s','actual_argv_sha256','observed_monotonic_s','elapsed_s','controller_stream_sizes','controller_stream_sha256','launch_sha256'} and p['kind']=='TimeoutExpired' and p['launch_sha256']==g.sha(launch_raw) and p['started_monotonic_s']==a['start_monotonic_s'] and p['actual_argv_sha256']==g.sha(g.canon(expected_argv)) and all(finite(p[k]) for k in ('requested_s','started_monotonic_s','dispatch_monotonic_s','absolute_deadline_s','observed_monotonic_s','elapsed_s')) and 0<p['started_monotonic_s']<=p['dispatch_monotonic_s']<p['absolute_deadline_s']==p['started_monotonic_s']+g.DEADLINE<=p['observed_monotonic_s'] and p['requested_s']==min(g.DEADLINE,p['absolute_deadline_s']-p['dispatch_monotonic_s']) and p['elapsed_s']==p['observed_monotonic_s']-p['started_monotonic_s'],'actual controller timeout after original absolute dispatch deadline, not native cause')
    g.need(type(p['controller_stream_sizes']) is list and len(p['controller_stream_sizes'])==2 and all(integer(x) and x<=g.MIB for x in p['controller_stream_sizes']) and type(p['controller_stream_sha256']) is list and len(p['controller_stream_sha256'])==2 and all(digest(x) for x in p['controller_stream_sha256']),'bounded controller stream evidence')
    return p['observed_monotonic_s']
