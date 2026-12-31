"""Independent pure exact sealed synthetic input + kernel proof. No OS actions."""
import math, os, stat, re
import transport_codec as codec
import uniprot_count_path_receipts as receiver
import recovery_guard as g
import prework_guard as prior
from kernel_exit_observer import REVISION,SEIZE,OPTIONS,GETSIGINFO,GETEVENTMSG,CONT,STOP,raw_state,raw_event,sample,exact_int,exact_list,positive_number
from recovery_guard import AS_SOFT,AS_HARD,RSS_MAX,WORK_MIN,TMP_MIN,SCRATCH_MAX,OUTPUT_MAX,DEADLINE,CLEANUP_RESERVE,need,sha,canon
from prework_guard import PREWORK_REVISION,FD_EXIT_REVISION
import errno
PREWORK_PROTOCOL='sealed-memfd-fixed-uniprot-count-r-d-c-close-g-eof-v1'
PREWORK_READY=b'TB_DB_CORPUS_READY_V1\n'
DIGEST=b'TB_DB_CORPUS_DIGEST_COMPLETE_V1\n'
CLOSED=b'TB_DB_CORPUS_CLOSED_V1\n'
DONE=b'TB_DB_COUNT_PATH_TIMING_COMPLETE_V2\n'
PREWORK_GRANT=b'G'
PAYLOAD_SIZE=14470954
PAYLOAD_SHA='8d3572ccb85c21ba5916ec224b9717c1cff08f43876ebd441c74d106be93e01b'
SEALS=0x2f
INPUT='198'
SCOPE='one fixed sealed UniProt 2026_04 historical COUNT matched resident query arm, 14470954 bytes only; no network/write'
# Linux x86_64 kernel flags: Python os.O_LARGEFILE is 0 on LP64, but
# F_GETFL and fdinfo may expose the kernel's actual O_LARGEFILE=0x8000.
KERNEL_LARGEFILE=0x8000
def readonly_transport_flags(*flags):
    # Linux statvfs ST_RDONLY is the canonical mount capability witness;
    # other actual filesystem flags are not used as authorization.
    return len(flags) in (2,3) and os.ST_RDONLY==1 and all(type(v) is int and v>=0 and v&os.ST_RDONLY==os.ST_RDONLY for v in flags)
def strict_vms(raw):
    need(type(raw) is str and raw.isascii() and 0<len(raw)<=65536,'bounded raw proc VmSize')
    rows=[r for r in raw.splitlines() if r.startswith('VmSize:')]
    need(len(rows)==1,'exactly one named VmSize row')
    m=re.fullmatch(r'VmSize:[ 	]+([1-9][0-9]{0,15})[ 	]+kB',rows[0])
    need(m is not None,'canonical positive integer kB VmSize')
    return int(m.group(1))*1024
def strict_child_vms(rawstat,rawstatus,identity,parent):
    vms=strict_vms(rawstatus)
    need(0<vms<=AS_SOFT and raw_state(rawstat,rawstatus,identity,parent,True)==vms,'exact bounded traced child VmSize and unchanged raw identity')
    return vms
def exact_access_flags(flags,access,cloexec=False,regular=True):
    if type(flags) is not int or type(access) is not int or access not in (os.O_RDONLY,os.O_WRONLY,os.O_RDWR) or type(cloexec) is not bool or type(regular) is not bool:return False
    base=access|(os.O_CLOEXEC if cloexec else 0)
    return flags==base or (regular and flags==(base|KERNEL_LARGEFILE))
def parse_fdinfo(raw):
    need(type(raw) is str and raw.isascii() and 0<len(raw)<=65536,'bounded actual raw fdinfo')
    fields={}
    for row in raw.splitlines():
        k,sep,v=row.partition(':');need(bool(sep) and k not in fields,'unique raw fdinfo key');fields[k]=v.strip()
    need({'flags','pos','mnt_id','ino'}<=fields.keys() and re.fullmatch(r'0[0-7]{1,15}',fields['flags']) is not None and all(re.fullmatch(r'[0-9]+',fields[k]) is not None for k in ('pos','mnt_id','ino')),'strict raw octal flags and decimal fdinfo')
    return int(fields['flags'],8),int(fields['pos']),int(fields['ino'])
def preexec_inventory(rfd,efd,identity,roles,raw_fields):
    need(type(rfd) is dict and type(efd) is dict and len(rfd)==7 and set(efd)=={'0','1','2','198'} and efd=={k:rfd[k] for k in efd},'exact seven preexec and four postexec descriptor maps')
    need(all(type(k) is str and re.fullmatch(r'0|[1-9][0-9]*',k) and type(v) is list and len(v)==4 and all(type(z) is int and z>=0 for z in v) and v[1]>0 for k,v in rfd.items()),'canonical full FD identity')
    need(len({tuple(v[:2]) for v in rfd.values()})==7,'no backing inode alias across any descriptor')
    need(type(roles) is dict and set(roles)=={'executable','ack_read','status_write','stdin','stdout','stderr','input'} and all(type(v) is int and v>=0 for v in roles.values()) and len(set(roles.values()))==7 and {str(v) for v in roles.values()}==set(rfd),'exact distinct source-known role identifiers')
    need(roles['stdin']==0 and roles['stdout']==1 and roles['stderr']==2 and roles['input']==198 and all(roles[k]>2 and roles[k]!=198 for k in ('executable','ack_read','status_write')),'fixed stdio and capability descriptor identities')
    need(rfd[str(roles['executable'])]==[identity['dev'],identity['ino'],stat.S_IFREG,os.O_CLOEXEC] and rfd['198'][2:]==[stat.S_IFREG,0] and all(rfd[str(roles[k])][2:]==[stat.S_IFIFO,os.O_CLOEXEC if k in ('ack_read','status_write') else 0] for k in ('ack_read','status_write','stdin','stdout','stderr')),'exact pinned executable, two distinct ACK/status CLOEXEC pipes, distinct stdio and capability')
    need(type(raw_fields) is dict and set(raw_fields)==set(rfd),'complete actual preexec raw fdinfo')
    for role,number in roles.items():
        key=str(number);flags,pos,ino=parse_fdinfo(raw_fields[key])
        regular=role in ('executable','input');clo=role in ('executable','ack_read','status_write');access=os.O_WRONLY if role in ('status_write','stdout','stderr') else os.O_RDONLY
        # The actual pinned executable is opened with O_NOFOLLOW by the
        # reviewed launcher, unlike the sealed input and every pipe. Require
        # that exact Linux x86_64 raw flag combination only for this role.
        admitted=(exact_int(flags,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|KERNEL_LARGEFILE)
                  if role=='executable' else exact_access_flags(flags,access,clo,regular))
        need(admitted and pos==0 and ino==rfd[key][1],'exact source-known role raw access/position/inode')
    return True
def receipts(stdout,stderr,role):
    # Role is fixed by reviewed external arm coordinate, never inferred from child bytes.
    need(type(role) is str and role in ('control','candidate'),'exact external COUNT role')
    result=receiver.verify(stdout,stderr,role)
    need(result['actual_count']==4608 and result['warmup_count']==96 and len(result['untimed_controls'])==3 and type(result['mode']) is int and result['mode']==0 and result['role']==role and result['full_ordinal_correctness']['ordinal_total']==156897,'exact full correctness and six COUNT timing classes and three untimed controls')
    return {'verified':True,'probe_only':False,'stdout_sha256':sha(stdout),'payload_sha256':PAYLOAD_SHA,'payload_bytes':PAYLOAD_SIZE,'product_native_executed':True,'count_timing_receipt':result,'mode':0,'role':role,'performance_claim':False}
def record(x,offset,access):
    need(type(x) is dict and set(x)=={'dev','ino','mode','size','mtime_ns','ctime_ns','blocks','flags','fdflags','seals','offset','sha256'},'exact parent capability fields')
    need(all(type(x[k]) is int and x[k]>=0 for k in x if k!='sha256') and x['ino']>0 and x['mode']==stat.S_IFREG|0o400 and x['size']==PAYLOAD_SIZE and x['offset']==offset and x['sha256']==PAYLOAD_SHA and x['seals']==SEALS and x['fdflags']==1 and exact_access_flags(x['flags'],access),'exact parent immutable bytes/flags/seal/offset')
def child_info(x,ident,offset):
    need(type(x) is dict and set(x)=={'identity','mode','size','blocks','offset','flags','raw_fdinfo'} and x['identity']==ident and exact_int(x['mode'],stat.S_IFREG|0o400) and exact_int(x['size'],PAYLOAD_SIZE) and exact_int(x['offset'],offset) and type(x['blocks']) is int and x['blocks']>=0,'actual exact child capability identity and file shape')
    flags,pos,ino=parse_fdinfo(x['raw_fdinfo'])
    need(exact_int(x['flags'],flags) and exact_int(pos,offset) and exact_int(ino,ident[1]) and exact_access_flags(flags,os.O_RDONLY),'actual child readonly exact whitelisted flags and offset')
def check_charge(s,d):
    sample(s,d);charge=d['corpus_capability']['charged_bytes'];need(s['rss']>=charge and s['scratch']>=charge,'full page-rounded or observed corpus backing conservatively charged')
def checkpoint(q,d,expected,offset):
    need(type(q) is dict and set(q)=={'snapshot','input_fdinfo','sample','elapsed_s'},'exact live capability checkpoint')
    s=q['snapshot'];p=d['positive_prework'];i=p['identity'];pid=i['pid'];parent=d['ptrace_attach']['supervisor_pid']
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
def verify_input(d,stdout,stderr,status,role):
    c=d['corpus_capability'];p=d['positive_prework'];r=d['positive_preexec'];e=d['positive_exec'];ident=e['expected_fds'][INPUT];normal={k:v for k,v in e['expected_fds'].items() if k!=INPUT}
    need(d['scope']==SCOPE and d['result']==receipts(stdout,stderr,role) and status==b'','exact fixed harmless result; no other data')
    need(type(c) is dict and set(c)=={'read_samples','charge_checks','hash_passes','materialization','page_size','rounded_bytes','observed_block_bytes','revision','mfd_flags','rw_fd','ro_fd','rw_closed_errno','sealed','opened','charged_bytes','created_sample','preexec_fdinfo','preexec_parent','preexec_roles','preexec_raw_fds','exec_fdinfo','exec_parent','read_snapshot','read_writer','R_written','R_elapsed_s','digest_marker_elapsed_s','digest_parent','digest_snapshot','C_transition','closed_marker_elapsed_s','close_snapshot','closed_parent','parent_closed_elapsed_s','parent_closed_errno'},'exact corpus evidence schema')
    need(c['revision']==PREWORK_PROTOCOL and exact_int(c['mfd_flags'],0xb) and exact_int(c['rw_closed_errno'],errno.EBADF) and exact_int(c['parent_closed_errno'],errno.EBADF) and all(type(c[v]) is int and c[v]>2 and c[v]!=198 for v in ('rw_fd','ro_fd')) and c['ro_fd']!=c['rw_fd'] and str(c['ro_fd']) not in r['expected_fds'],'exact distinct owned parent capabilities and proven close')
    for name,offset,access in (('sealed',PAYLOAD_SIZE,os.O_RDWR),('opened',0,os.O_RDONLY),('preexec_parent',0,os.O_RDONLY),('exec_parent',0,os.O_RDONLY),('digest_parent',PAYLOAD_SIZE,os.O_RDONLY),('closed_parent',PAYLOAD_SIZE,os.O_RDONLY)):
        z=c[name];record(z,offset,access)
        need(all(z[k]==c['sealed'][k] for k in ('dev','ino','mode','size','mtime_ns','ctime_ns','blocks','seals','sha256')),'same immutable sealed inode through every observation')
    page=c['page_size'];need(type(page) is int and 4096<=page<=65536 and page&(page-1)==0,'actual bounded power-of-two sysconf page size')
    rounded=((PAYLOAD_SIZE+page-1)//page)*page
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
    charged=[j['charged'] for j in charges]
    need(max(j['rss'] for j in charged)==d['peak_aggregate_rss'] and max(j['scratch'] for j in charged)==d['scratch_peak'] and min(j['workspace'] for j in charged)==d['workspace_free_min'] and min(j['tmp'] for j in charged)==d['tmp_free_min'],'actual charged observations equal terminal peaks/minima')
    need(all(v in charged for v in (c['created_sample'],c['read_snapshot']['sample'],c['digest_snapshot']['sample'],c['close_snapshot']['sample'],d['ptrace_exit_stop']['sample'],d['ptrace_continue']['sample'])),'all positive resource witnesses charged and present')
    def cadence(points,steps,observed):
        need(type(points) is list and 2<=len(points)<=512,'bounded complete streaming cadence samples')
        need(points[0]['steps']==0 and points[-1]['steps']==steps,'exact start/end streaming step count')
        prior=None
        for q in points:
            need(type(q) is dict and set(q)=={'sample_index','complete_elapsed_s','steps'} and type(q['sample_index']) is int and 0<=q['sample_index']<len(charges) and type(q['steps']) is int and 0<=q['steps']<=steps and positive_number(q['complete_elapsed_s']),'exact streaming cadence point')
            j=charges[q['sample_index']]
            need(j['cleanup'] is False and j['backing_observed'] is observed and j['charged']['elapsed_s']<=q['complete_elapsed_s']<DEADLINE-CLEANUP_RESERVE,'actual full charged streaming observation')
            if prior is not None:need(q['sample_index']==prior['sample_index']+1 and (0 if q is points[-1] else 1)<=q['steps']-prior['steps']<=16 and prior['complete_elapsed_s']<=j['charged']['elapsed_s']<=q['complete_elapsed_s'] and 0<=q['complete_elapsed_s']-prior['complete_elapsed_s']<=g.POLL,'adjacent charged samples and original <=50ms full completion cadence')
            prior=q
        return points[0]['sample_index'],points[-1]['sample_index']
    mat=c['materialization']
    need(type(mat) is dict and set(mat)=={'compressed_bytes','compressed_sha256','raw_bytes','raw_sha256','lf','last_byte','crc32','isize','read_chunks','write_chunks','steps','single_member','cadence','host_receipt_sha256','input_fd_closed_errno','readonly_mount_flags'},'strict bounded materialization fields')
    need(type(mat['readonly_mount_flags']) is list and len(mat['readonly_mount_flags'])==3 and readonly_transport_flags(*mat['readonly_mount_flags']),'exact actual readonly mount flags before open and after open')
    need(exact_int(mat['compressed_bytes'],codec.COMPRESSED_SIZE) and mat['compressed_sha256']==codec.COMPRESSED_SHA and exact_int(mat['raw_bytes'],PAYLOAD_SIZE) and mat['raw_sha256']==PAYLOAD_SHA and exact_int(mat['lf'],codec.RAW_LF) and exact_int(mat['last_byte'],10) and mat['crc32']==f'{codec.CRC32:08x}' and exact_int(mat['isize'],PAYLOAD_SIZE) and mat['single_member'] is True and exact_int(mat['read_chunks'],20) and type(mat['write_chunks']) is int and 221<=mat['write_chunks']<=codec.MAX_STEPS and type(mat['steps']) is int and mat['write_chunks']+mat['read_chunks']<=mat['steps']<=codec.MAX_STEPS and g.shape(mat['host_receipt_sha256']) and exact_int(mat['input_fd_closed_errno'],errno.EBADF),'exact streamed compressed/raw/CRC/line/EOF witness')
    spans=[cadence(mat['cadence'],mat['steps'],False)]
    hp=c['hash_passes'];need(type(hp) is list and [v['name'] for v in hp]==['sealed','opened','preexec','exec','digest','closed'],'six exact named independent parent passes')
    for v in hp:
        need(type(v) is dict and set(v)=={'name','sha256','bytes','lf','last_byte','chunks','eof','cadence'} and v['sha256']==PAYLOAD_SHA and exact_int(v['bytes'],PAYLOAD_SIZE) and exact_int(v['lf'],codec.RAW_LF) and exact_int(v['last_byte'],10) and exact_int(v['chunks'],221) and v['eof'] is True,'exact immutable independent streaming hash pass')
        spans.append(cadence(v['cadence'],222,v['name'] not in ('sealed','opened')))
    need(all(a[1]<b[0] for a,b in zip(spans,spans[1:])) and charges[spans[2][1]]['charged']['elapsed_s']<=c['created_sample']['elapsed_s'],'ordered creation and hash observation spans')
    need(0<=hp[0]['cadence'][0]['complete_elapsed_s']-mat['cadence'][-1]['complete_elapsed_s']<=g.POLL and 0<=hp[1]['cadence'][0]['complete_elapsed_s']-hp[0]['cadence'][-1]['complete_elapsed_s']<=g.POLL,'no sampling cadence reset between materialization and adjacent hashes')
    need(c['created_sample']['elapsed_s']<=hp[2]['cadence'][0]['complete_elapsed_s']<=hp[2]['cadence'][-1]['complete_elapsed_s']<=d['ptrace_attach']['elapsed_s'] and p['exec_verified_elapsed_s']<=hp[3]['cadence'][0]['complete_elapsed_s']<=hp[3]['cadence'][-1]['complete_elapsed_s']<=c['read_snapshot']['sample']['elapsed_s'],'exact preexec and exec independent hash phases')
    need(c['digest_marker_elapsed_s']<=hp[4]['cadence'][0]['complete_elapsed_s']<=hp[4]['cadence'][-1]['complete_elapsed_s']<=c['digest_snapshot']['sample']['elapsed_s'] and c['close_snapshot']['elapsed_s']<=hp[5]['cadence'][0]['complete_elapsed_s']<=hp[5]['cadence'][-1]['complete_elapsed_s']<=c['parent_closed_elapsed_s'],'all costly parent hash passes strictly outside the one C pump window')
    check_charge(c['created_sample'],d)
    checkpoint(c['read_snapshot'],d,e['expected_fds'],0);checkpoint(c['digest_snapshot'],d,e['expected_fds'],PAYLOAD_SIZE);checkpoint(c['close_snapshot'],d,normal,None)
    obs=c['read_samples'];need(type(obs) is list and 1<=len(obs)<=64,'bounded actual monotonic removal observations')
    lastpos=0;lasttime=c['R_elapsed_s']
    for v in obs:
        need(type(v) is dict and set(v)=={'fdmap','input_fdinfo','elapsed_s'} and positive_number(v['elapsed_s']) and lasttime<=v['elapsed_s']<=c['digest_snapshot']['elapsed_s'],'actual ordered held read-phase observations')
        need(v['fdmap']==e['expected_fds'] and type(v['input_fdinfo']) is dict,'full FD map retained before C')
        pos=v['input_fdinfo']['offset'];need(type(pos) is int and lastpos<=pos<=PAYLOAD_SIZE,'bounded monotonic child offset')
        child_info(v['input_fdinfo'],ident,pos);need(v['input_fdinfo']['blocks']==c['sealed']['blocks'],'same sampled backing')
        lastpos=pos;lasttime=v['elapsed_s']
    need(lastpos==PAYLOAD_SIZE,'actual held D offset exact before C')
    x=c['C_transition']
    need(type(x) is dict and set(x)=={'grant_hex','written_bytes','grant_elapsed_s','grant_written_elapsed_s','pump_count','pump_start_elapsed_s','pump_timeout_s','pump_end_elapsed_s','pre_complete_elapsed_s','post_complete_elapsed_s'} and x['grant_hex']=='43' and exact_int(x['written_bytes'],1) and exact_int(x['pump_count'],1),'one exact C and one pump only')
    t=[x[k] for k in ('pre_complete_elapsed_s','grant_elapsed_s','grant_written_elapsed_s','pump_start_elapsed_s','pump_end_elapsed_s','post_complete_elapsed_s')]
    need(all(positive_number(v) for v in t) and t==sorted(t) and t[0]==c['digest_snapshot']['elapsed_s'] and t[-1]==c['close_snapshot']['elapsed_s'] and t[-2]==c['closed_marker_elapsed_s'] and t[-1]-t[0]<=g.POLL and positive_number(x['pump_timeout_s']) and x['pump_timeout_s']<=g.POLL-(t[3]-t[0]) and t[4]-t[3]<=x['pump_timeout_s'] and t[-1]<DEADLINE-CLEANUP_RESERVE,'one bounded intersample transition and full evidence before G')
    # No sample can be inserted during the authorized close transition.
    before=c['digest_snapshot']['sample'];after=c['close_snapshot']['sample']
    need(c['digest_marker_elapsed_s']<=lasttime<=before['elapsed_s']<=t[0] and t[4]<=after['elapsed_s']<=t[-1],'actual held D observation before full preclose raw sample; full postclose raw sample after sole pump')
    bi=charged.index(before);ai=charged.index(after)
    need(ai==bi+1 and len([v for v in charged if v==before])==len([v for v in charged if v==after])==1 and charges[bi]['cleanup'] is False and charges[ai]['cleanup'] is False and charges[bi]['backing_observed'] is True and charges[ai]['backing_observed'] is True,'adjacent unique full charged samples across C')
    w=c['read_writer']
    need(type(w) is dict and set(w)=={'fd','identity','tracked','stdin_flags','writer_flags'} and exact_int(w['fd'],p['parent_writer_fd']) and w['identity']==p['parent_writer_identity'] and w['tracked']==p['tracked_parent_pipe_fds'] and exact_access_flags(w['stdin_flags'],os.O_RDONLY,regular=False) and exact_access_flags(w['writer_flags'],os.O_WRONLY,regular=False) and exact_int(c['R_written'],1),'same sole live writer across R and G')
    times=[c['created_sample']['elapsed_s'],d['ptrace_attach']['elapsed_s'],d['ptrace_attach']['preexec_ack_elapsed_s'],p['marker_elapsed_s'],p['exec_verified_elapsed_s'],c['read_snapshot']['elapsed_s'],c['R_elapsed_s'],c['digest_marker_elapsed_s'],c['digest_snapshot']['elapsed_s'],c['C_transition']['grant_elapsed_s'],c['closed_marker_elapsed_s'],c['close_snapshot']['elapsed_s'],c['parent_closed_elapsed_s'],p['last_live_sample_elapsed_s'],p['grant_elapsed_s'],p['writer_close_elapsed_s']]
    need(all(positive_number(t) for t in times) and times==sorted(times) and times[-1]<DEADLINE-CLEANUP_RESERVE,'actual ordered read permit, close evidence, final grant and EOF')
    for q in (d['ptrace_exit_stop'],d['ptrace_continue']):check_charge(q['sample'],d)
    return True
def prework_terminal(disk,stdout,stderr,status,role):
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
    need(p['grant_hex']==PREWORK_GRANT.hex() and type(p['grant_written_bytes']) is int and p['grant_written_bytes']==1 and p['writer_closed'] is True and type(p['writer_close_errno']) is int and p['writer_close_errno']==errno.EBADF,'exact one granted byte, actual writer closure enables EOF')
    times=[p[k] for k in ('marker_elapsed_s','exec_verified_elapsed_s','last_live_sample_elapsed_s','grant_elapsed_s','writer_close_elapsed_s')]
    need(all(type(x) in (int,float) and math.isfinite(x) for x in times) and 0<times[0]<=times[1]<=times[2]<=times[3]<=times[4]<DEADLINE-CLEANUP_RESERVE and times[4]<=disk['elapsed_s']<DEADLINE,'actual ordered marker, exec, live sample, grant and EOF under original deadline')
    # The helper's exact source proves no graph/seeds/threads/body until one
    # grant then EOF. Raw marker+body are preserved, never synthesize receipts.
    need(type(stdout) is bytes and type(stderr) is bytes and type(status) is bytes and len(stdout)+len(stderr)<=OUTPUT_MAX and disk['result']==receipts(stdout,stderr,role) and stderr==status==b'','exact bounded marker and native body, no stderr/status')
    need(disk['stdout_sha256']==sha(stdout) and disk['stdout_bytes']==len(stdout) and disk['stderr_sha256']==sha(stderr) and disk['stderr_bytes']==0 and disk['gate_status_sha256']==sha(status),'native raw output and status digests')
    need(type(disk['result']) is dict and disk['result'].get('verified') is True,'unchanged exact workload receipt adapter PASS')
    need(prior.fd_exit_terminal(disk,stdout,stderr,status) is True and disk['fd_exit_race'] is None and disk['exit_race'] is None,'no accepted old exit race')
    return True

def verify(d,stdout,stderr,status,role):
    g.need(d['ptrace_revision']==REVISION and d['exit_race'] is None and d['fd_exit_race'] is None and d['phase']=='pass' and d['failure'] is None and d['failure_oserror'] is None and d['cleanup_errors']==d['cleanup_oserrors']==d['remaining_owned_children']==[] and exact_int(d['exitcode'],0) and d['child_reaped'] is True,'distinct actual clean kernel exit proof only')
    a=d['ptrace_attach'];x=d['ptrace_exit_stop'];z=d['ptrace_continue'];actions=d['ptrace_actions'];i=d['positive_exec']['identity'];p=i['pid'];pre=d['positive_prework'];ready=d['positive_preexec'];pf=pre['pidfd_number'];parent=a['supervisor_pid']
    g.need(set(a)=={'identity','pidfd','fdinfo','pidfd_poll','tasks','owned','desc','proc_fds','limits','proc_stat','proc_status','supervisor_pid','elapsed_s','preexec_ack_elapsed_s'} and set(x)=={'wait_pid','wait_status','wait_elapsed_s','siginfo_hex','eventmsg_hex','identity','pidfd','fdinfo','pidfd_poll','tasks','owned','desc','proc_fds','limits','proc_stat','proc_status','exe','stream_hashes','stream_sizes','eof','drained_to_eagain','receipt_sha256','supervisor_as','child_vms','sample','elapsed_s'} and set(z)=={'fdinfo_before','fdinfo_after','poll_ms','poll_started_s','poll_elapsed_s','pidfd_events','wait_pid','wait_status','wait_elapsed_s','stream_hashes','stream_sizes','eof','owned','sample'},'exact trace evidence record keys')
    g.need(type(parent) is int and parent>0 and parent!=p and a['identity']==x['identity']==ready['identity']==pre['identity']==i and a['proc_fds']==ready['observed_fds']==ready['expected_fds'] and x['proc_fds']=={q:f for q,f in d['positive_exec']['observed_fds'].items() if q!='198'} and d['positive_exec']['observed_fds']==d['positive_exec']['expected_fds'] and a['limits']==x['limits']==ready['limits']==[g.AS_SOFT,g.AS_HARD] and x['exe']==d['positive_exec']['actual_exe']==[i['dev'],i['ino']],'exact preexec and stopped live FD/identity/inode/limits')
    g.need(all(exact_int(q['pidfd'],pf) and q['fdinfo']==pre['pidfd_fdinfo'] and q['pidfd_poll']==[] and exact_list(q['tasks'],[p]) and exact_list(q['owned'],[p]) and q['desc']==[] for q in (a,x)),'same live bound unreadable PIDFD and sole owned child/task')
    g.exit_pidfd_binding(pre['pidfd_fdinfo'].encode('ascii'),p)
    raw_state(a['proc_stat'],a['proc_status'],i,parent,False); vms=strict_child_vms(x['proc_stat'],x['proc_status'],i,parent)
    def filters(raw):
        rows=[line.split() for line in raw.splitlines() if line.startswith('Seccomp_filters:')]
        g.need(len(rows)==1 and len(rows[0])==2 and rows[0][1].isdigit() and int(rows[0][1])>0,'actual existing seccomp filter count');return int(rows[0][1])
    g.need(filters(a['proc_status'])==filters(x['proc_status']),'unchanged seccomp filter count; no policy modification')
    g.need(raw_event(x['wait_pid'],x['wait_status'],x['siginfo_hex'],x['eventmsg_hex']) and exact_int(x['wait_pid'],p),'exact owned raw exit event')
    g.need(type(actions) is list and len(actions)==4,'exact four ptrace calls')
    for call,req,arg in zip(actions,(SEIZE,GETSIGINFO,GETEVENTMSG,CONT),(OPTIONS,'siginfo-output','eventmsg-output',0)):
        g.need(set(call)=={'request','pid','addr','data','return','errno','elapsed_s'} and exact_int(call['request'],req) and exact_int(call['pid'],p) and exact_int(call['addr'],0) and type(call['data'])==type(arg) and call['data']==arg and exact_int(call['return'],0) and exact_int(call['errno'],0) and positive_number(call['elapsed_s']),'exact owned ptrace operation and result')
    g.need(x['eof']==['status'] and x['drained_to_eagain'] is True and d['result']==receipts(stdout,stderr,role) and stderr==status==b'' and x['stream_hashes']==[g.sha(stdout),g.sha(stderr),g.sha(status)] and exact_list(x['stream_sizes'],[len(stdout),0,0]) and x['receipt_sha256']==g.sha(g.canon(d['result'])),'exact stopped drained harmless receipt; no early EOF')
    g.need(type(x['supervisor_as']) is list and len(x['supervisor_as'])==2 and all(type(v) is int and v>0 for v in x['supervisor_as']) and x['supervisor_as']==[g.AS_HARD-vms]*2 and exact_int(x['child_vms'],vms) and vms<=g.AS_SOFT,'conservative unchanged aggregate bound through kernel teardown')
    sample(x['sample'],d);sample(z['sample'],d)
    g.need(z['fdinfo_before']==z['fdinfo_after']==pre['pidfd_fdinfo'] and type(z['pidfd_events']) is list and len(z['pidfd_events'])==1 and exact_list(z['pidfd_events'][0],[pf,1]) and exact_int(z['wait_pid'],p) and exact_int(z['wait_status'],0) and z['eof']==['status','stderr','stdout'] and z['stream_hashes']==x['stream_hashes'] and z['stream_sizes']==x['stream_sizes'] and z['owned']==[],'same actual zero exit, unchanged streams/all EOF/empty owner')
    g.need(type(z['poll_ms']) is int and 1<=z['poll_ms']<=50 and positive_number(z['poll_elapsed_s']) and z['poll_elapsed_s']<=z['poll_ms']/1000,'single bounded final PIDFD wait')
    times=[actions[0]['elapsed_s'],a['elapsed_s'],a['preexec_ack_elapsed_s'],pre['marker_elapsed_s'],pre['grant_elapsed_s'],pre['writer_close_elapsed_s'],x['wait_elapsed_s'],actions[1]['elapsed_s'],actions[2]['elapsed_s'],x['sample']['elapsed_s'],x['elapsed_s'],actions[3]['elapsed_s'],z['poll_started_s'],z['poll_started_s']+z['poll_elapsed_s'],z['wait_elapsed_s'],z['sample']['elapsed_s']]
    g.need(all(positive_number(t) for t in times) and times==sorted(times) and times[-1]<g.DEADLINE-g.CLEANUP_RESERVE and times[-1]<=d['elapsed_s']<g.DEADLINE,'actual ordered attach before ACK/G, kernel stop, receipt, continue, bounded reap and cleanup')
    return True
