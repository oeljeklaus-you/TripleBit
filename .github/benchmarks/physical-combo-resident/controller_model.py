"""Source-only policy and pure verification; no subprocess, OS or native I/O."""
import hashlib,math,re,sys
import physical_combo_receipts as receipt
MIB=1048576
SEQUENCE=('OFF','ON','ON','OFF')
FRAMES=tuple(sum((n+255)//256 for n in x) for x in receipt.SAMPLES)
BOUNDS=tuple(5*sum(x)+32*f+4096 for x,f in zip(receipt.SAMPLES,FRAMES))
JOB=('bundle-a0','bundle-a1','bundle-b','bundle-c')
HEX=re.compile('[0-9a-f]{64}')
def need(ok,reason):
    if not ok:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def sha_shape(s):return type(s) is str and HEX.fullmatch(s) is not None
def exact_scope(bundle,job):
    need(type(bundle) is int and 0<=bundle<4 and job==JOB[bundle],'fixed bundle-job identity')
    return f'PHYSICAL-COMBO-LEB128-V1 bundle={bundle} same-algorithm architecture overhead only'
def arm_path(bundle,index):
    need(type(bundle) is int and 0<=bundle<4 and type(index) is int and 0<=index<4,'fixed bundle and sequential arm')
    return f'/bench/physical-combo-{bundle}-arm-{index}'
def env_for_arm(base,bundle,index):
    # Controller passes env explicitly. Guard's existing allocator_env copies it
    # unchanged except its already approved allocator setting.
    need(type(base) is dict and not any(k in base for k in ('TMPDIR','TMP','TEMP','TEMPDIR')),'no inherited temp override')
    need(not any(k.startswith(('MALLOC_','LD_','GLIBC_')) for k in base),'unchanged loader/allocator admission')
    return {**base,'TMPDIR':arm_path(bundle,index)}
def executable_name(bundle,mode):
    need(type(bundle) is int and 0<=bundle<4 and mode in ('OFF','ON'),'fixed binary identity')
    return f'physical-combo-{mode.lower()}-{bundle}'
def verify_artifact_inventory(members):
    # Actual ZIP provider check is separate: digest/CRC/regular archive entries,
    # exact manifest and verified static proof. This checks exact extracted map.
    names={executable_name(b,m) for b in range(4) for m in ('OFF','ON')}|{'manifest.json','SHA256SUMS'}
    need(type(members) is dict and set(members)==names,'exact ten-member compile artifact')
    need(all(type(z) is tuple and len(z)==2 and type(z[0]) is int and 0<z[0]<=8*MIB and sha_shape(z[1]) for z in members.values()),'exact bounded size/digest')
    need(sum(z[0] for z in members.values())<=28*MIB,'bounded uncompressed artifact')
    return True
def completed_wire(raw,stderr,bundle,mode):
    need(mode in ('OFF','ON') and type(bundle) is int and 0<=bundle<4,'fixed wire identity')
    need(len(raw)<=BOUNDS[bundle]<=MIB,'exact conservative wire bound')
    result=receipt.read_receipts(raw,stderr,bundle)
    need(len(result['classes'])==len(receipt.SAMPLES[bundle]) and result['bundle']==bundle and result['verified'] is True,'exact original parser result')
    need(sum(r['samples'] for r in result['classes'])==sum(receipt.SAMPLES[bundle]),'exact raw query count')
    return {**result,'mode':mode,'wire':'canonical-uleb128-v1','logical_frames':FRAMES[bundle],
            'timed_queries':sum(receipt.SAMPLES[bundle]),'body_stdout_sha256':sha(raw[len(receipt.READY):]),'prework_marker_sha256':sha(receipt.READY)}
def exact_live_tmpdir(raw,bundle,index):
    # Bounded NUL-delimited /proc/pid/environ contents. Do not retain raw
    # environment or values other than the one fixed safe TMPDIR.
    need(type(raw) is bytes and 0<len(raw)<=65536 and raw.endswith(b'\0'),'bounded exact proc environ')
    records=raw[:-1].split(b'\0')
    need(all(v and b'=' in v and v.split(b'=',1)[0] for v in records),'complete nonempty environment assignments')
    env_keys=[v.split(b'=',1)[0] for v in records]
    need(len(env_keys)==len(set(env_keys)) and not set(env_keys)&{b'TMP',b'TEMP',b'TEMPDIR'},'no duplicated or competing environment key')
    want=('TMPDIR='+arm_path(bundle,index)).encode()
    need([v for v in records if v.split(b'=',1)[0]==b'TMPDIR']==[want],'exact one owned TMPDIR')
    return sha(want)
def check_tmp_evidence(e,bundle,index,actual_pid,owned_root):
    # Producer's direct live cwd and bounded environ observation before G.
    # Never retain complete child environment values in evidence.
    target=arm_path(bundle,index)
    need(type(e) is dict and set(e)=={'path','pid','cwd_dev_ino','owned_root_dev_ino','tmpdir_sha256','seen_exact_once','elapsed_s'},'exact tmp binding schema')
    need(e['path']==target and type(e['pid']) is int and e['pid']==actual_pid>0,'exact live child path identity')
    need(type(owned_root) is list and len(owned_root)==2 and all(type(x) is int and x>0 for x in owned_root),'owned guard scratch root inode')
    need(e['cwd_dev_ino']==e['owned_root_dev_ino']==owned_root,'exact child cwd/root inode')
    need(e['seen_exact_once'] is True and e['tmpdir_sha256']==sha(('TMPDIR='+target).encode()),'exact sole TMPDIR path proof')
    need(type(e['elapsed_s']) in (int,float) and math.isfinite(e['elapsed_s']) and 0<=e['elapsed_s']<175,'before unchanged cleanup reserve')
    return True
def complete_batch(arms,bundle,ci):
    # Called ONLY after independently observing normal return and full marker
    # / terminal / native bytes / kernel proof for each actual fresh controller.
    need(type(bundle) is int and 0<=bundle<4 and type(ci) is dict and set(ci)=={'job','run_attempt','head_sha','run_id'} and ci['job']==JOB[bundle] and ci['run_attempt']=='1' and type(ci['head_sha']) is str and re.fullmatch('[0-9a-f]{40}',ci['head_sha']) is not None and type(ci['run_id']) is str and re.fullmatch('[1-9][0-9]*',ci['run_id']) is not None,'exact same-job first CI context')
    need(type(arms) is list and len(arms)==4,'reject partial observation')
    results=[]
    for i,a in enumerate(arms):
        need(type(a['index']) is int and a['index']==i and a['mode']==SEQUENCE[i] and a['ci']==ci and a['observed_normal_return'] is True and a['gate_verified'] is True and a['kernel_verified'] is True and a['tmp_verified'] is True,'independent actual guard admission/result proof required')
        need(all(sha_shape(a[k]) for k in ('provider_sha256','plan_sha256','prework_sha256','terminal_sha256','stdout_sha256')),'bound actual proof identity')
        r=a['result']
        need(r['stdout_sha256']==a['stdout_sha256'] and r['bundle']==bundle and r['mode']==SEQUENCE[i] and r['timed_queries']==sum(receipt.SAMPLES[bundle]) and r['logical_frames']==FRAMES[bundle] and r['verified'] is True,'actual fixed receipt identity')
        api=sum(z['total_api_ns'] for z in r['classes'])
        elapsed=a['controller_elapsed_s'];guard=a['guard_elapsed_s']
        need(type(elapsed) in (float,int) and type(guard) in (float,int) and all(math.isfinite(z) for z in (elapsed,guard)) and 0<guard<=elapsed<180,'actual controller/guard elapsed')
        # Timed API intervals are serial and nonoverlapping. Each timed-class
        # wall duration is >= its API sum. Do not invent direct wall timing.
        need(api>0 and api<=guard*1e9,'API intervals fit measured enclosing native guard wall')
        need(type(a['peak_aggregate_rss']) is int and 0<a['peak_aggregate_rss']<=1024*MIB,'actual RSS cap')
        results.append(r)
    for k in ('provider_sha256','plan_sha256','prework_sha256'):
        need(len({a[k] for a in arms})==1,'same exact immutable admission per arm')
    need(len({a['terminal_sha256'] for a in arms})==4,'fresh distinct observed terminal identities')
    d=receipt.compare(results)
    return {**d,'class_wall_proof':'serial disjoint API sum lower bound; direct class wall unmeasured',
            'wall_bounds_ns':[[r['total_api_ns'] for r in a['result']['classes']] for a in arms],
            'controller_wall_s':[a['controller_elapsed_s'] for a in arms],
            'aggregate_rss_bytes':[a['peak_aggregate_rss'] for a in arms],
            'scope':'same-algorithm architecture overhead only; no automatic merge or broad query speed claim'}
