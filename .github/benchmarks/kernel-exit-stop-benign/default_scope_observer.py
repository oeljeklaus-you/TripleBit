"""Pure verifier for distinct default-allocator stack16 scope. No proc/native actions."""
import math,re
import recovery_guard as g
KIND='default-allocator-stack16-owned-scope-v1'
STACK=16777216
ENV_PREFIXES=('MALLOC_','GLIBC_','LD_')
def names_ok(names):
    g.need(type(names) is list and names and names==sorted(set(names)) and all(type(x) is str and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',x) and not x.startswith(ENV_PREFIXES) for x in names),'exact unique default allocator/loader environment names')
    return True
def parse_env(raw):
    g.need(type(raw) is bytes and 0<len(raw)<=65536 and raw.endswith(b'\0'),'actual bounded nonempty child environment')
    names=[]
    for row in raw[:-1].split(b'\0'):
        g.need(row and b'=' in row,'actual environment NUL framing')
        names.append(row.split(b'=',1)[0].decode('ascii'))
    names.sort();names_ok(names);return names
def parse_limits(raw):
    g.need(type(raw) is bytes and 0<len(raw)<=65536,'actual bounded limits')
    lines=raw.decode('ascii').splitlines()
    stack=[x for x in lines if x.startswith('Max stack size')]
    addr=[x for x in lines if x.startswith('Max address space')]
    g.need(len(stack)==len(addr)==1 and stack[0].split()==['Max','stack','size',str(STACK),'unlimited','bytes'] and addr[0].split()==['Max','address','space',str(g.AS_SOFT),str(g.AS_HARD),'bytes'],'actual stack16MiB/unlimited and original child AS caps')
    return {'stack_line':stack[0],'as_line':addr[0]}
def supervisor_ok(x):
    g.need(type(x) is dict and set(x)=={'stack','env_names'} and x['stack']==[STACK,'unlimited'] and names_ok(x['env_names']),'actual supervisor exact stack and default env scope')
    return True
def verify_scope(raw,d):
    x=g.unique_json(raw);g.need(type(x) is dict and set(x)=={'kind','supervisor_before','supervisor_after','records'} and x['kind']==KIND and raw==g.canon(x)+b'\n','exact canonical default scope witness')
    g.need(supervisor_ok(x['supervisor_before']) and supervisor_ok(x['supervisor_after']) and x['supervisor_before']==x['supervisor_after'],'unchanged supervisor default stack scope')
    records=x['records'];g.need(type(records) is list and len(records)==3,'three actual owned child scope observations')
    i=d['positive_exec']['identity'];pre=d['positive_prework'];attach=d['ptrace_attach'];stop=d['ptrace_exit_stop'];parent=attach['supervisor_pid'];pid=i['pid'];pf=pre['pidfd_number']
    stages=['preexec','live-before-grant','kernel-exit-stop'];bounds=[(attach['elapsed_s'],attach['preexec_ack_elapsed_s']),(pre['exec_verified_elapsed_s'],pre['grant_elapsed_s']),(stop['wait_elapsed_s'],stop['elapsed_s'])]
    for q,stage,(lo,hi) in zip(records,stages,bounds):
        g.need(type(q) is dict and set(q)=={'stage','identity','parent','pidfd','fdinfo','events','tasks','owned','descendants','stack_line','as_line','env_names','env_bytes','env_sha256','begin_elapsed_s','end_elapsed_s'} and q['stage']==stage,'exact scope phase record')
        g.need(q['identity']==i and type(q['parent']) is int and q['parent']==parent and type(q['pidfd']) is int and q['pidfd']==pf and q['fdinfo']==pre['pidfd_fdinfo'] and q['events']==[] and q['tasks']==[pid] and q['owned']==[pid] and q['descendants']==[],'same exact owned child scope and unreadable PIDFD')
        g.exit_pidfd_binding(q['fdinfo'].encode('ascii'),pid)
        g.need(parse_limits((q['stack_line']+'\n'+q['as_line']+'\n').encode('ascii'))=={'stack_line':q['stack_line'],'as_line':q['as_line']} and names_ok(q['env_names']) and type(q['env_bytes']) is int and sum(len(name)+2 for name in q['env_names'])<=q['env_bytes']<=65536 and g.shape(q['env_sha256']),'actual scope record limits and env names')
        begin,end=q['begin_elapsed_s'],q['end_elapsed_s']
        g.need(type(begin) in (float,int) and type(end) in (float,int) and math.isfinite(begin) and math.isfinite(end) and 0<lo<=begin<=end<=hi<g.DEADLINE-g.CLEANUP_RESERVE,'actual scope observation inside existing live proof phases')
    g.need(records[1]['env_names']==records[2]['env_names']==x['supervisor_before']['env_names'] and records[1]['env_bytes']==records[2]['env_bytes'] and records[1]['env_sha256']==records[2]['env_sha256'],'same exact postexec environment through kernel stop')
    return x
