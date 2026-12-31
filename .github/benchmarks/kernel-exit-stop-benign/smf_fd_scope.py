"""Exact fixed owned maps FD metadata only. No resnapshot exception or native launcher."""
import os,pathlib,stat,select,re,math,dataclasses,time
import recovery_guard as g
FD=3
REVISION='owned-stable-maps-fd3-v1'
PERMITTED_FLAGS={'02000000','02100000'} # O_CLOEXEC plus optional Linux x86-64 O_LARGEFILE, O_RDONLY=0
def identity_dict(ident):
    return dataclasses.asdict(ident) if dataclasses.is_dataclass(ident) else ident
def fdmap(v):
    g.need(type(v) is dict and all(type(k) is str and re.fullmatch(r'0|[1-9][0-9]*',k) and type(x) is list and len(x)==4 and all(type(z) is int and z>=0 for z in x) for k,x in v.items()),'exact canonical FD map')
    return v
def canon_map(v):
    return fdmap({str(k):list(x) for k,x in v.items()})
def parse_fdinfo(raw):
    g.need(type(raw) is str and raw.isascii() and len(raw)<=4096 and raw.endswith('\n'),'bounded actual maps fdinfo')
    rows={}
    for line in raw.splitlines():
        m=re.fullmatch(r'(pos|flags|mnt_id|ino):[ \t]+([0-9]+)',line)
        g.need(m is not None and m[1] not in rows,'exact unique fdinfo metadata');rows[m[1]]=m[2]
    g.need(set(rows)=={'pos','flags','mnt_id','ino'} and rows['flags'] in PERMITTED_FLAGS,'only actual readonly CLOEXEC maps FD, no unexpected flags')
    for key in ('pos','mnt_id','ino'):
        g.need(re.fullmatch(r'0|[1-9][0-9]{0,19}',rows[key]) and int(rows[key])<1<<64 and (key=='pos' or int(rows[key])>0),'canonical bounded fdinfo integers')
    return {'pos':int(rows['pos']),'flags':rows['flags'],'mnt_id':int(rows['mnt_id']),'ino':int(rows['ino'])}
def same_metadata(a,b):
    return all(a[k]==b[k] for k in ('flags','mnt_id','ino'))
def verify(q,expected_identity,expected_pidfd,pre_fds,expected_uid,initial,prior=None):
    fields={'kind','identity_before','identity_after','pidfd','pidfd_info_before','pidfd_info_after','pidfd_events_before','pidfd_events_after','fdmap_before','fdmap_after','fd','target_before','target_after','fd_stat_before','fd_stat_after','target_stat_before','target_stat_after','fdinfo_before','fdinfo_after','elapsed_s'}
    g.need(type(q) is dict and set(q)==fields and q['kind']==REVISION and type(initial) is bool and type(expected_uid) is int and expected_uid>=0,'exact stable maps proof schema')
    ident=identity_dict(expected_identity);pid=ident['pid']
    g.need(type(pid) is int and pid>0 and q['identity_before']==q['identity_after']==ident and type(q['pidfd']) is int and q['pidfd']==expected_pidfd and type(expected_pidfd) is int and expected_pidfd>=0 and q['pidfd_events_before']==q['pidfd_events_after']==[] and q['pidfd_info_before']==q['pidfd_info_after'],'same owned live process and exact bound PIDFD before/after')
    g.need(type(q['pidfd_info_before']) is str and q['pidfd_info_before'].isascii(),'actual PIDFD info');g.exit_pidfd_binding(q['pidfd_info_before'].encode('ascii'),pid)
    a=fdmap(q['fdmap_before']);b=fdmap(q['fdmap_after']);p=fdmap(pre_fds)
    g.need(set(p)>={'0','1','2'} and a==b and set(a)=={'0','1','2','3'} and all(a[k]==p[k] for k in ('0','1','2')) and type(q['fd']) is int and q['fd']==FD,'same complete exact three inherited stdio plus one pinned maps FD')
    name=f'/proc/{pid}/maps'
    g.need(q['target_before']==q['target_after']==name,'exact own maps object symlink (no deleted or foreign target)')
    st=q['fd_stat_before'];g.need(type(st) is list and len(st)==5 and all(type(x) is int and x>=0 for x in st) and st==q['fd_stat_after']==q['target_stat_before']==q['target_stat_after'] and stat.S_ISREG(st[2]) and stat.S_IMODE(st[2])==0o444 and st[3]==expected_uid and st[1]>0 and st[4]==1,'exact readonly proc maps object device/inode/mode/owner/link count')
    g.need(a['3']==[st[0],st[1],stat.S_IFREG,os.O_CLOEXEC],'actual exact FD3 identity and CLOEXEC')
    i=parse_fdinfo(q['fdinfo_before']);j=parse_fdinfo(q['fdinfo_after']);g.need(same_metadata(i,j) and i['ino']==st[1],'same exact FD metadata, only offset may change')
    g.need(type(q['elapsed_s']) in (int,float) and math.isfinite(q['elapsed_s']) and 0<=q['elapsed_s']<g.DEADLINE-g.CLEANUP_RESERVE,'unchanged deadline')
    if initial:
        g.need(prior is None and i['pos']==j['pos']==0,'no maps reads before G and exact offset zero')
    else:
        g.need(type(prior) is dict and q['identity_before']==prior['identity_before'] and q['pidfd']==prior['pidfd'] and q['pidfd_info_before']==prior['pidfd_info_before'] and q['fdmap_before']==prior['fdmap_before'] and q['fd_stat_before']==prior['fd_stat_before'] and q['target_before']==prior['target_before'] and same_metadata(i,parse_fdinfo(prior['fdinfo_before'])) and prior['elapsed_s']<=q['elapsed_s'],'no change to admitted maps FD; no re-open or resnapshot fallback')
    return True
def capture(pid,pidfd,ident,pre_fds,start,initial,prior=None):
    # Existing guard owns pid and PIDFD. Metadata only, never opens child fd3 or reads maps.
    g.need(type(pid) is int and pid==ident.pid and pid>0 and g.check_pidfd(pidfd,pid),'exact actual owned PIDFD')
    def obs():
        poll=select.poll();poll.register(pidfd,select.POLLIN)
        info=g.proc_bytes(f'/proc/self/fdinfo/{pidfd}').decode('ascii')
        g.exit_pidfd_binding(info.encode('ascii'),pid)
        identity=g.proc_identity(pid,ident.dev,ident.ino)
        g.need(identity==ident,'exact owned live identity')
        fds=canon_map(g.proc_fds(pid))
        fp=pathlib.Path(f'/proc/{pid}/fd/3');tp=pathlib.Path(f'/proc/{pid}/maps')
        # Exact fd link and the same target's stat; no maps contents.
        target=os.readlink(fp);a=fp.stat();b=tp.stat()
        def meta(s):return [s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink]
        raw=g.proc_bytes(f'/proc/{pid}/fdinfo/3').decode('ascii')
        return dataclasses.asdict(identity),info,[list(x) for x in poll.poll(0)],fds,target,meta(a),meta(b),raw
    before=obs();after=obs()
    g.need(g.check_pidfd(pidfd,pid),'same live bound PIDFD after complete metadata')
    q={'kind':REVISION,'identity_before':before[0],'identity_after':after[0],'pidfd':pidfd,'pidfd_info_before':before[1],'pidfd_info_after':after[1],'pidfd_events_before':before[2],'pidfd_events_after':after[2],'fdmap_before':before[3],'fdmap_after':after[3],'fd':FD,'target_before':before[4],'target_after':after[4],'fd_stat_before':before[5],'fd_stat_after':after[5],'target_stat_before':before[6],'target_stat_after':after[6],'fdinfo_before':before[7],'fdinfo_after':after[7],'elapsed_s':time.monotonic()-start}
    g.need(verify(q,ident,pidfd,canon_map(pre_fds),os.getuid(),initial,prior) is True,'exact full stable maps metadata only')
    return q
