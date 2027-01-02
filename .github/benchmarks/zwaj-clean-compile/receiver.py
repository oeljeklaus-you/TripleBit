"""Finite exact clean ZWAJ public-callback correctness receipt. No timing."""
CAP=65536
ROSTER=[{"id":"singleton16","graph":48,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"singleton24","graph":72,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"singleton32_reversed","graph":96,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"stream16_prefix1","graph":4144,"callbacks":259,"by_h":[1,257,1,0],"full":259},{"id":"stream16_prefix129","graph":6192,"callbacks":387,"by_h":[1,385,1,0],"full":387},{"id":"stream24_prefix129_prospective","graph":7224,"callbacks":301,"by_h":[1,299,1,0],"full":301},{"id":"stream32_prefix1","graph":4192,"callbacks":131,"by_h":[1,129,1,0],"full":131},{"id":"stream32_prefix129_duplicates","graph":8288,"callbacks":259,"by_h":[1,257,1,0],"full":259},{"id":"complete_peer2_late","graph":64,"callbacks":4,"by_h":[1,2,1,0],"full":4},{"id":"stream_peer2_early","graph":4144,"callbacks":516,"by_h":[1,514,1,0],"full":516},{"id":"stream_peer2_late","graph":4192,"callbacks":260,"by_h":[1,258,1,0],"full":260},{"id":"two_stream_stale32","graph":4192,"callbacks":16643,"by_h":[1,16641,1,0],"full":16643},{"id":"exact_buffer_cap32","graph":4160,"callbacks":130,"by_h":[1,128,1,0],"full":130},{"id":"short2","graph":6,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"no_convergence16","graph":48,"callbacks":0,"by_h":[0,0,0,0],"full":0},{"id":"short15","graph":45,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"long33","graph":99,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"worker2","graph":48,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"dataset_default","graph":48,"callbacks":3,"by_h":[1,1,1,0],"full":3},{"id":"distinct","graph":4144,"callbacks":3,"by_h":[1,1,1,0],"full":259},{"id":"offset","graph":4144,"callbacks":257,"by_h":[0,256,1,0],"full":259}]
def need(ok,why):
    if not ok:raise ValueError(why)
def expected(role):
    need(type(role) is str and role in ('OFF','ON'),'exact role')
    lines=['ZWAJ_CLEAN_V1 '+role+' 21']
    for c in ROSTER:
        lines.append('CASE '+c['id']+' '+str(c['graph'])+' '+str(c['callbacks'])+' '+' '.join(str(x) for x in c['by_h']))
    lines.append('DONE 21 19174 19432')
    return ('\n'.join(lines)+'\n').encode('ascii')
def parse(raw,role):
    need(type(raw) is bytes and 0<len(raw)<=CAP,'bounded clean stdout')
    need(raw==expected(role),'exact all21 clean cases, public helper lexical oracle')
    rows=[]
    for line,c in zip(raw.decode('ascii').splitlines()[1:-1],ROSTER):
        f=line.split(' ');need(len(f)==8 and f[0]=='CASE' and f[1]==c['id'],'exact case schema')
        graph,count,*h=map(int,f[2:]);need(graph==c['graph'] and count==c['callbacks'] and h==c['by_h'] and sum(h)==count,'exact actual per-hub counts')
        rows.append({'id':f[1],'graph':graph,'callbacks':count,'by_h':h,'full':c['full']})
    need(len(rows)==21 and sum(x['callbacks'] for x in rows)==19174 and sum(x['full'] for x in rows)==19432,'exact complete receipt')
    return rows
def pair(off,on):
    a,b=parse(off,'OFF'),parse(on,'ON');need(a==b,'exact paired clean public-callback results')
    return {'cases':21,'callbacks_per_role':19174,'full_rows_per_role':19432,'native_performance':False,'rows':a,'candidate_rows':b}
