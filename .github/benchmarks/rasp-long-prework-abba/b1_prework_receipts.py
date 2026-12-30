"""Pure B1 pre-work marker wrapper; exact historical body parser unchanged."""
import math,re
import recovery_guard as g
import prework_guard as h
need=g.need
FINAL=['0f98c90a722982a847c0f1a09fd684d9a44f9957873174e50c81d8db21e29bb7','f3138e86fa7f0ba5ab3e20f90488f604145692b5ead1ffc018e5b79da86c11fc','22e419012619ee5ccf0d384a469dbac248587910f17b26496a064376c03e07ea','af5d3e4b3d778dc73985de8baa4846d8f04855d1ff4860d35be39e520d45c8c4']
def number(s,maxv=2**63-1):
    need(re.fullmatch(r'0|[1-9][0-9]*',s) is not None and len(s)<=19,'canonical unsigned value');v=int(s);need(v<=maxv,'bounded value');return v

def verify_body_receipts(stdout,stderr):
    # Actual pinned writer emits ACCOUNT, four LANE + 128 EVENT blocks and
    # final PASS. No inferred path counts or test hooks in timed artifacts.
    need(not stderr and 0<len(stdout)<=g.OUTPUT_MAX and stdout.endswith(b'\n') and b'\r' not in stdout and b'\0' not in stdout,'canonical complete stdout/empty stderr')
    lines=stdout.decode('ascii').splitlines();need(len(lines)==518 and lines[0]=='ACCOUNT 4 512 512 512 512 4','exact native account/actual four-way overlap')
    k=1;epochs=[];latencies=[];lane_sums=[]
    for l in range(4):
        t=lines[k].split(' ');need(len(t)==8 and t[0]=='LANE' and number(t[1])==l and number(t[6])==160 and t[7]==FINAL[l],'exact final lane and RDF')
        epoch=tuple(number(x,2**32-1) for x in t[2:6]);need(any(epoch) and epoch not in epochs,'distinct nonzero graph epochs');epochs.append(epoch);k+=1;local=[]
        for j in range(128):
            t=lines[k].split(' ');need(len(t)==5 and t[0]=='EVENT' and number(t[1])==l and number(t[2])==j and number(t[3])==33+j,'exact ordered commit receipt')
            v=number(t[4]);need(v>0,'positive native API ns');local.append(v);latencies.append(v);k+=1
        lane_sums.append(sum(local))
    t=lines[k].split(' ');need(len(t)==2 and t[0]=='PASS' and k==517,'exact terminal record');wall=number(t[1]);need(0<wall<int(g.DEADLINE*1e9) and max(lane_sums)<=wall and sum(lane_sums)>wall,'positive consistent native wall and actual overlap')
    ordered=sorted(latencies);stats={f'p{p}_ns':ordered[math.ceil(p/100*len(ordered))-1] for p in (50,95,99)}
    return {'verified':True,'workers':4,'validated':512,'triple_edits':1024,'lane_versions':[160]*4,'lane_epochs':epochs,'exact_final_bags':FINAL,'wall_ns':wall,'api_ns':stats,'commits_per_second':512e9/wall,'stdout_sha256':g.sha(stdout)}

def typed_body_failure(stdout,stderr):
    # Only canonical ACCOUNT + ERROR failure records; never partial PASS.
    try:
        need(not stderr and 0<len(stdout)<=4096 and stdout.endswith(b'\n'),'bounded failure records')
        lines=stdout.decode('ascii').splitlines();need(2<=len(lines)<=6,'failure record count');a=lines[0].split(' ');need(len(a)==7 and a[0]=='ACCOUNT','failure account');n,offered,issued,returned,valid,peak=map(number,a[1:]);need(n==4 and offered==512 and 0<=valid<=returned<=issued<=offered and 0<=peak<=4,'failure counts')
        errors={}
        for row in lines[1:]:
            x=row.split(' ');need(len(x)==3 and x[0]=='ERROR' and 0<=number(x[1])<=4 and x[2] in ('BUSY','STALE','OOM','EXCEPTION','UNKNOWN','SETUP') and x[1] not in errors,'typed failure line');errors[x[1]]=x[2]
        return {'native_partial_account':{'offered':offered,'issued':issued,'returned':returned,'valid':valid,'peak':peak},'errors':errors,'exact_work':False}
    except (ValueError,UnicodeError,g.Hold):return None


def verify_receipts(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and stdout.startswith(h.PREWORK_READY) and len(stdout)+len(stderr)<=g.OUTPUT_MAX,'exact bounded prework marker plus body')
    body=stdout[len(h.PREWORK_READY):]
    result=verify_body_receipts(body,stderr)
    need(result['stdout_sha256']==g.sha(body) and stdout.count(b'\n')==519 and body.count(b'\n')==518,'exact full 519 and original 518 receipt frames')
    return {**result,'body_stdout_sha256':g.sha(body),'stdout_sha256':g.sha(stdout),'prework_marker_sha256':g.sha(h.PREWORK_READY),'raw_receipt_frames':519,'body_receipt_frames':518}

def typed_failure(stdout,stderr):
    if type(stdout) is not bytes or not stdout.startswith(h.PREWORK_READY) or len(stdout)+len(stderr)>g.OUTPUT_MAX:return None
    return typed_body_failure(stdout[len(h.PREWORK_READY):],stderr)
