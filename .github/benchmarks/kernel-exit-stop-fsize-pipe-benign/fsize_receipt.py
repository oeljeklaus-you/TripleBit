"""Pure limits/receipt validation for one fixed harmless FSIZE pipe qualification.
No OS actions, native execution, artifact acquisition or authority."""
import hashlib,json,math,re,stat
FSIZE=65536
AS=[268435456,1073741824]
OUTPUT_MAX=1048576
READY=b'B1_WORKLOAD_READY_V1\n'
DONE=b'B1_FSIZE_PIPE_BENIGN_PASS_V1\n'
SIZE=774481
BODY_SIZE=SIZE-len(READY)-len(DONE)
REVISION='owned-fsize-pipe-benign-v1'
SCOPE='one standalone harmless fixed FSIZE pipe proof; no DB/network/benchmark; exact 774481 bytes after G+EOF'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canon(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def inherited_ok(pair):
    need(type(pair) is list and len(pair)==2 and all(type(x) is int and (x==-1 or x>=FSIZE) for x in pair),'never raise inherited soft or hard FSIZE')
    soft,hard=pair
    need(hard==-1 or (soft!=-1 and soft<=hard),'coherent inherited FSIZE pair')
    return True
def raw_limits(raw):
    need(type(raw) is str and raw.isascii() and 0<len(raw)<=65536 and raw.endswith('\n') and '\0' not in raw,'bounded exact proc limits')
    def field(prefix,name):
        rows=[s for s in raw.splitlines() if s.startswith(prefix)]
        need(len(rows)==1,'unique exact proc limit '+name)
        m=re.fullmatch(re.escape(name)+r'[ \t]+([0-9]+)[ \t]+([0-9]+)[ \t]+bytes[ \t]*',rows[0])
        need(m is not None,'exact numeric byte units '+name)
        return [int(m[1]),int(m[2])]
    a=field('Max address space','Max address space')
    f=field('Max file size','Max file size')
    need(a==AS and f==[FSIZE,FSIZE],'actual exact AS and FSIZE soft/hard')
    return {'as':a,'fsize':f}
def expected_stdout():
    alphabet=b'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    body=(alphabet*((BODY_SIZE+25)//26))[:BODY_SIZE]
    return READY+body+DONE
def receipt(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and not stderr and len(stdout)==SIZE and len(stdout)+len(stderr)<=OUTPUT_MAX and stdout==expected_stdout(),'exact fixed benign stream only')
    return {'verified':True,'kind':REVISION,'stdout_bytes':SIZE,'stdout_sha256':sha(stdout),'body_sha256':sha(stdout[len(READY):]),'performance_claim':False}
def ready(raw,parent):
    need(type(raw) is bytes and raw.endswith(b'\n') and raw.count(b'\n')==1 and 0<len(raw)<=1024,'bounded unique exact READY')
    def pairs(v):
        d={}
        for k,x in v:
            need(k not in d,'duplicate READY field');d[k]=x
        return d
    m=json.loads(raw,object_pairs_hook=pairs)
    need(raw==canon(m)+b'\n' and type(m) is dict and set(m)=={'ready','identity','limits','fsize_inherited','fsize_limits'} and m['ready'] is True and m['limits']==AS and all(type(x) is int for x in m['limits']) and m['fsize_limits']==[FSIZE,FSIZE] and all(type(x) is int for x in m['fsize_limits']),'strict new child ready limits')
    inherited_ok(parent);inherited_ok(m['fsize_inherited'])
    need(m['fsize_inherited']==parent and type(m['identity']) is dict and set(m['identity'])=={'pid','start','sid','pgid','dev','ino'} and all(type(x) is int and x>=0 for x in m['identity'].values()) and m['identity']['pid']>0 and m['identity']['start']>0,'same inherited limit and child identity')
    return m
def verify(terminal,stdout,stderr,status):
    need(type(terminal) is dict and status==b'' and canon(terminal.get('result'))==canon(receipt(stdout,stderr)) and type(terminal.get('fsize_pipe')) is dict,'actual exact harmless receipt and new FSIZE proof')
    proof=terminal['fsize_pipe']
    need(set(proof)=={'revision','parent_inherited','parent_final','child_ready_ascii','observations'} and proof['revision']==REVISION and type(proof['child_ready_ascii']) is str and proof['child_ready_ascii'].isascii(),'closed versioned physical proof')
    inherited_ok(proof['parent_final']);need(proof['parent_final']==proof['parent_inherited'],'parent FSIZE unchanged')
    m=ready(proof['child_ready_ascii'].encode('ascii'),proof['parent_inherited'])
    v=proof['observations'];need(type(v) is list and len(v)==3,'all three actual phase limits')
    ident=terminal['positive_exec']['identity'];before=terminal['positive_preexec'];after=terminal['positive_exec'];stop=terminal['ptrace_exit_stop'];pre=terminal['positive_prework'];attach=terminal['ptrace_attach']
    need(ident==m['identity'] and before['ready_frame_sha256']==sha(proof['child_ready_ascii'].encode('ascii')),'bind raw child READY to old physical proof')
    need(before['identity']==after['identity']==stop['identity']==ident and before['observed_fds']==before['expected_fds'] and after['observed_fds']==after['expected_fds']==stop['proc_fds'],'same actual identity and descriptors')
    for phase,rec,old in zip(('preexec','postexec','exit-stop'),v,(before,after,stop)):
        need(type(rec) is dict and set(rec)=={'phase','identity','fd_map','raw_proc_limits','as','fsize','elapsed_s'} and rec['phase']==phase and rec['identity']==ident and rec['fd_map']==(old['proc_fds'] if phase=='exit-stop' else old['observed_fds']),'strict phase identity and fds')
        cap=raw_limits(rec['raw_proc_limits']);need(rec['as']==cap['as'] and rec['fsize']==cap['fsize'] and all(type(x) is int for x in rec['as']+rec['fsize']),'strict typed actual observed limits')
        f=rec['fd_map'];need(type(f) is dict and all(k in f and type(f[k]) is list and len(f[k])==4 and all(type(x) is int and x>=0 for x in f[k]) and f[k][2:]==[stat.S_IFIFO,0] for k in ('0','1','2')),'exact three FIFO standard descriptors')
        need(len({tuple(f[k][:2]) for k in ('0','1','2')})==3 and (len(f)==6 if phase=='preexec' else set(f)=={'0','1','2'}),'distinct pipes and no extra live descriptors')
    times=[q['elapsed_s'] for q in v]
    need(all(type(x) in (float,int) and math.isfinite(x) and 0<x<175 for x in times) and times==sorted(times) and times[0]<=attach['elapsed_s']<attach['preexec_ack_elapsed_s']<pre['marker_elapsed_s']<=times[1]<=pre['grant_elapsed_s']<stop['wait_elapsed_s']<=times[2]<=stop['elapsed_s']<175,'ordered actual preexec/postexec/stop cap proof')
    return True
