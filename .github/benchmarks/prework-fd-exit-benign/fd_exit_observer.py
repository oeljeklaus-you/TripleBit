"""Independent logical FD-directory EACCES terminal oracle. No OS actions."""
import errno,math,select
import recovery_guard as g
NEED=g.need
REV='owned-fd-eacces-immediate-pidfd-zombie-v1'
def verify_fd_exit(d,stdout,stderr,status):
    NEED(type(d) is dict and d.get('fd_exit_revision')==REV and 'fd_exit_race' in d,'explicit distinct FD-denial proof revision')
    NEED(d['phase']=='pass' and d['failure'] is None and d['failure_oserror'] is None and d['cleanup_errors']==d['cleanup_oserrors']==d['remaining_owned_children']==[] and d['child_reaped'] is True and d['exitcode']==0,'complete normal owner reap and clean resource/status evidence')
    q=d['fd_exit_race']
    if q is None:return True
    keys={'exception','identity_before_denied','phase','fresh_exe','fresh_limits','denied_elapsed_s','pidfd_number','pidfd_fdinfo','pidfd_poll_events','pidfd_ready_elapsed_s','zombie_stat','zombie_identity','zombie_observed_elapsed_s','pidfd_fdinfo_after_ready','owned_before_wait','child_tasks_before_wait','descendants_before_wait','waited_pid','wait_status','waited_elapsed_s','remaining_owned_children','drained_eof','stdout_sha256','stderr_sha256','status_sha256','stdout_bytes','stderr_bytes','post_reap_sample','complete'}
    NEED(type(q) is dict and set(q)==keys and d['exit_race'] is None and q['complete'] is True and q['phase']=='executed','exact separate completed post-grant FD denial; not base ENOENT case')
    pre=d['positive_preexec'];exe=d['positive_exec'];work=d['positive_prework'];i=pre['identity'];pid=i['pid']
    NEED(type(pid) is int and pid>0 and i==exe['identity']==work['identity']==q['identity_before_denied']==q['zombie_identity'] and i['sid']==i['pgid']==pid and i['start']>0,'same exact preexec/exec/work/current/zombie identity')
    NEED(pre['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True and work['status_eof'] is True and work['grant_hex']=='47' and type(work['grant_written_bytes']) is int and work['grant_written_bytes']==1 and work['writer_closed'] is True and work['writer_close_errno']==errno.EBADF,'actual positive proof and grant+EOF')
    NEED(q['exception']=={'errno':errno.EACCES,'path':f'/proc/{pid}/fd','type':'PermissionError'} and type(q['exception']['errno']) is int,'only exact directory EACCES')
    NEED(q['fresh_exe']==exe['actual_exe']==[i['dev'],i['ino']] and q['fresh_limits']==pre['limits']==exe['limits']==[g.AS_SOFT,g.AS_HARD] and all(type(v) is int for v in q['fresh_exe']+q['fresh_limits']),'fresh executable and limits before denial')
    fd=q['pidfd_number'];info=q['pidfd_fdinfo'];events=q['pidfd_poll_events']
    NEED(type(fd) is int and fd>=0 and fd==work['pidfd_number'] and type(info) is str and info.isascii() and 0<len(info)<=65536 and '\0' not in info and info==q['pidfd_fdinfo_after_ready']==work['pidfd_fdinfo'],'same actual PIDFD before and after readiness bound to prior work grant')
    NEED([x.split() for x in info.splitlines() if x.startswith('Pid:')]==[['Pid:',str(pid)]] and events==[[fd,select.POLLIN]] and all(type(v) is int for v in events[0]),'actual immediately signaled exact PIDFD, never empty/wrong event')
    r=q['zombie_stat'];NEED(type(r) is str and r.isascii() and 0<len(r)<=65536 and '\0' not in r,'bounded actual proc stat')
    left,sep,right=r.rpartition(')');fields=right.split()
    NEED(sep==')' and len(fields)>19 and left.split(' ',1)[0]==str(pid) and fields[0]=='Z' and int(fields[19])==i['start'] and int(fields[3])==i['sid'] and int(fields[2])==i['pgid'],'actual unreaped zombie Z and exact raw stat identity')
    NEED(q['owned_before_wait']==q['child_tasks_before_wait']==[pid] and all(type(x[0]) is int for x in (q['owned_before_wait'],q['child_tasks_before_wait'])) and q['descendants_before_wait']==q['remaining_owned_children']==[],'exact only owned task and no descendants')
    NEED(type(q['waited_pid']) is int and q['waited_pid']==pid and type(q['wait_status']) is int and q['wait_status']==0,'exact waitpid raw zero')
    NEED(q['drained_eof']==['status','stderr','stdout'] and type(stdout) is bytes and type(stderr) is bytes and type(status) is bytes and stderr==status==b'' and 0<len(stdout)<=g.OUTPUT_MAX and q['stdout_sha256']==d['stdout_sha256']==g.sha(stdout) and q['stderr_sha256']==d['stderr_sha256']==g.sha(stderr) and q['status_sha256']==d['gate_status_sha256']==g.sha(status) and type(q['stdout_bytes']) is int and q['stdout_bytes']==d['stdout_bytes']==len(stdout) and type(q['stderr_bytes']) is int and q['stderr_bytes']==d['stderr_bytes']==0,'exact bounded fully drained raw receipt')
    s=q['post_reap_sample'];NEED(type(s) is dict and set(s)=={'elapsed_s','rss','workspace','tmp','scratch'},'exact post-reap resource sample')
    ts=[work['writer_close_elapsed_s'],q['denied_elapsed_s'],q['pidfd_ready_elapsed_s'],q['zombie_observed_elapsed_s'],q['waited_elapsed_s'],s['elapsed_s'],d['elapsed_s']]
    NEED(all(type(v) in (float,int) and math.isfinite(v) for v in ts) and 0<ts[0] and ts==sorted(ts) and ts[-2]<g.DEADLINE-g.CLEANUP_RESERVE and ts[-1]<g.DEADLINE,'actual ordered post-grant evidence before original deadline')
    NEED(all(type(s[k]) is int for k in ('rss','workspace','tmp','scratch')) and 0<s['rss']<=d['peak_aggregate_rss']<=g.RSS_MAX and g.WORK_MIN<=d['workspace_free_min']<=s['workspace'] and g.TMP_MIN<=d['tmp_free_min']<=s['tmp'] and 0<=s['scratch']<=d['scratch_peak']<=g.SCRATCH_MAX,'unchanged exact final resources')
    return True
