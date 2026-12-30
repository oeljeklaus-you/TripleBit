"""Three fixed synthetic pre-fork refusal admissions, not native handshake tests."""
import errno,fcntl,os,pathlib,resource,stat,shutil,time
import recovery_guard as g
import corpus_guard as h
import corpus_observer as oracle
import corpus_provider as provider
import benign_probe as normal
import expiry_chain as expiry
NAMES=('wrong-hash','missing-write-seal','writable-handle')
WRONG=b'X'+h.PAYLOAD[1:]
def inspect(fd):
    s=os.fstat(fd);pos=os.lseek(fd,0,os.SEEK_CUR);raw=os.pread(fd,len(h.PAYLOAD)+1,0)
    g.need(stat.S_ISREG(s.st_mode) and s.st_size==len(h.PAYLOAD) and os.lseek(fd,0,os.SEEK_CUR)==pos,'fixed harmless wrong-condition evidence')
    return {'dev':s.st_dev,'ino':s.st_ino,'mode':s.st_mode,'size':s.st_size,'blocks':s.st_blocks,'offset':pos,'flags':fcntl.fcntl(fd,fcntl.F_GETFL),'seals':fcntl.fcntl(fd,fcntl.F_GET_SEALS),'fdflags':fcntl.fcntl(fd,fcntl.F_GETFD),'sha256':g.sha(raw)}
def absence(fd):
    try:fcntl.fcntl(fd,fcntl.F_GETFD)
    except OSError as e:g.need(e.errno==errno.EBADF,'actual negative handle close')
    else:raise g.Hold('negative handle remains')
def verify(rec):
    g.need(type(rec) is dict and set(rec)=={'kind','ci','page_size','cases','no_fork_no_ack_no_r_no_g','elapsed_s'} and rec['kind']=='fixed-synthetic-corpus-prefork-refusal-v1' and rec['no_fork_no_ack_no_r_no_g'] is True and type(rec['elapsed_s']) in (int,float) and 0<rec['elapsed_s']<g.DEADLINE,'exact pre-fork refusal receipt only')
    page=rec['page_size'];g.need(type(page) is int and 4096<=page<=65536 and page&(page-1)==0,'actual page size')
    g.need(type(rec['cases']) is list and [x['case'] for x in rec['cases']]==list(NAMES),'three exact negative cases, not retries')
    for x in rec['cases']:
        reason='Hold: exact immutable bytes and unchanged offset' if x['case']=='wrong-hash' else 'Hold: exact owned sealed corpus descriptor'
        g.need(set(x)=={'case','fd','rw_fd','rw_closed_before_check','actual','rejection','children_before','children_after','closed_fds','sample','elapsed_s','expiry_admission','expiry_finish'} and x['children_before']==x['children_after']==[] and x['rejection']==reason,'exact intended refusal reason, no owned child')
        y=x['actual'];g.need(set(y)=={'dev','ino','mode','size','blocks','offset','flags','seals','fdflags','sha256'} and all(type(v) is int and v>=0 for k,v in y.items() if k!='sha256') and y['ino']>0 and y['mode']==stat.S_IFREG|0o400 and y['size']==len(h.PAYLOAD) and y['offset']==0 and y['fdflags']==fcntl.FD_CLOEXEC,'actual exact synthetic descriptor evidence')
        expected_seals=h.SEALS if x['case']!='missing-write-seal' else h.SEALS&~0x8
        expected_access=os.O_RDWR if x['case']=='writable-handle' else os.O_RDONLY
        expected_sha=g.sha(WRONG) if x['case']=='wrong-hash' else h.PAYLOAD_SHA
        g.need(y['seals']==expected_seals and oracle.exact_access_flags(y['flags'],expected_access) and y['sha256']==expected_sha and type(x['rw_closed_before_check']) is bool and x['rw_closed_before_check']==(x['case']!='writable-handle') and type(x['fd']) is int and x['fd']>2 and x['fd']!=h.INPUT_FD and type(x['rw_fd']) is int and x['rw_fd']>2 and x['rw_fd']!=h.INPUT_FD and (x['fd']==x['rw_fd'])==(x['case']=='writable-handle') and x['closed_fds']==sorted(set((x['fd'],x['rw_fd']))),'exact only one intentional violation, all handles closed')
        s=x['sample'];charge=max(((len(h.PAYLOAD)+page-1)//page)*page,y['blocks']*512)
        g.need(set(s)=={'raw_rss','raw_scratch','charged_rss','charged_scratch','workspace_free','tmp_free','charge_bytes'} and all(type(v) is int and v>=0 for v in s.values()) and s['charge_bytes']==charge and s['charged_rss']==s['raw_rss']+charge<=g.RSS_MAX and s['charged_scratch']==s['raw_scratch']+charge<=g.SCRATCH_MAX and s['workspace_free']>=g.WORK_MIN and s['tmp_free']>=g.TMP_MIN,'actual full page/block backing charged under original caps')
    utc=0
    for case in rec['cases']:utc=expiry.ordered(utc,[('arm',case['expiry_admission']),('finish',case['expiry_finish'])])
    times=[x['elapsed_s'] for x in rec['cases']];g.need(all(type(t) in (int,float) and 0<t<rec['elapsed_s'] for t in times) and times==sorted(times),'bounded exact negative order')
    return True
def run(workspace,ci):
    g.need(normal.ci_context()==ci and not g.proc_children(os.getpid()) and len(os.listdir('/proc/self/task'))==1,'exact confined same-job pre-fork synthetic refusal process')
    resource.setrlimit(resource.RLIMIT_AS,(g.AS_HARD,g.AS_HARD));g.need(resource.getrlimit(resource.RLIMIT_AS)==(g.AS_HARD,g.AS_HARD),'unchanged supervisor AS')
    start=time.monotonic();page=os.sysconf('SC_PAGE_SIZE');g.need(type(page) is int and 4096<=page<=65536 and page&(page-1)==0,'actual page size')
    roots=(workspace,);inventory=g.root_inventory(roots);cases=[]
    for name in NAMES:
        admit=provider.all_live('arm');g.need(not g.proc_children(os.getpid()),'no child before refusal')
        rw=os.memfd_create('tb-fixed-refusal-v1',h.MFD_FLAGS);fd=rw;openfds={rw}
        try:
            g.need(fcntl.fcntl(rw,fcntl.F_GET_SEALS)==0x20 and rw!=h.INPUT_FD,'actual noexec memfd, no fixed child FD')
            payload=WRONG if name=='wrong-hash' else h.PAYLOAD
            g.need(os.write(rw,payload)==len(payload),'exact bounded synthetic refusal payload')
            os.fchmod(rw,0o400);fcntl.fcntl(rw,fcntl.F_ADD_SEALS,h.SEALS if name!='missing-write-seal' else h.SEALS&~0x8)
            if name=='writable-handle':os.lseek(rw,0,os.SEEK_SET)
            else:
                fd=os.open(f'/proc/self/fd/{rw}',os.O_RDONLY|os.O_CLOEXEC);openfds.add(fd);os.close(rw);openfds.remove(rw);absence(rw)
            rec=inspect(fd)
            charge=max(((len(h.PAYLOAD)+page-1)//page)*page,rec['blocks']*512)
            rss=g.proc_rss(os.getpid());scratch=g.logical_size(roots,inventory)
            sample={'raw_rss':rss,'raw_scratch':scratch,'charged_rss':rss+charge,'charged_scratch':scratch+charge,'workspace_free':shutil.disk_usage(workspace).free,'tmp_free':shutil.disk_usage('/tmp').free,'charge_bytes':charge}
            g.need(sample['charged_rss']<=g.RSS_MAX and sample['charged_scratch']<=g.SCRATCH_MAX and sample['workspace_free']>=g.WORK_MIN and sample['tmp_free']>=g.TMP_MIN,'original caps during refused input')
            try:h.exact_record(fd,0,h.SEALS,os.O_RDONLY)
            except g.Hold as e:rejection='Hold: '+str(e)
            else:raise g.Hold('negative admission unexpectedly accepted')
        finally:
            for q in sorted(openfds):os.close(q);absence(q)
        g.need(not g.proc_children(os.getpid()),'no child after refusal')
        cases.append({'case':name,'fd':fd,'rw_fd':rw,'rw_closed_before_check':name!='writable-handle','actual':rec,'rejection':rejection,'children_before':[],'children_after':[],'closed_fds':sorted(set((fd,rw))),'sample':sample,'elapsed_s':time.monotonic()-start,'expiry_admission':admit,'expiry_finish':provider.all_live('finish')})
    result={'kind':'fixed-synthetic-corpus-prefork-refusal-v1','ci':ci,'page_size':page,'cases':cases,'no_fork_no_ack_no_r_no_g':True,'elapsed_s':time.monotonic()-start}
    g.need(verify(result),'independent exact refusal record');return result
