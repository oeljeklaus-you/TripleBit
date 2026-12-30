"""Independent exact native trace consumer and hypothetical cache replay, never a cache implementation."""
import collections,json,pathlib,sys
MASK=(1<<64)-1
def need(x,msg):
    if not x:raise ValueError(msg)
def slot(d,e,p):
    h=(e*0x9e3779b185ebca87^p*0xc2b2ae3d27d4eb4f^d*0x165667b19e3779f9)&MASK
    h^=h>>33;h=(h*0xff51afd7ed558ccd)&MASK;h^=h>>33
    return h&63
class Posting:
    def __init__(self,counts):
        self.values=dict(counts);self.bits=[];self.first=0
        entries=sorted(counts)
        if len(entries)<8:return
        code=[];budget=4*len(entries);first=entries[0]//7;group=first;i=0
        def fill(marker,length):
            while length:
                if code and code[-1]&0xc0==marker:
                    add=min(length,63-(code[-1]&0x3f));code[-1]+=add;length-=add
                    if not length:return
                add=min(length,63);code.append(marker|add);length-=add
        while i<len(entries):
            nxt=entries[i]//7;gap=nxt-group
            if gap//63>=budget-len(code):return
            fill(0x80,gap);literal=0
            while i<len(entries) and entries[i]//7==nxt:
                literal|=1<<(entries[i]%7);i+=1
            if literal==0x7f:fill(0xc0,1)
            else:code.append(literal)
            if len(code)>=budget:return
            group=nxt+1
        self.first=first;self.bits=code
    def visits(self,p):
        target=p//7
        if not self.bits or target<self.first:return 0
        group=self.first
        for index,code in enumerate(self.bits,1):
            if code<0x80:
                if target==group:return index
                group+=1
            else:
                run=code&0x3f
                if target<group+run:return index
                group+=run
        return len(self.bits)
class Replay:
    def __init__(self):
        self.slots=[None]*64;self.phase='pilot';self.window=self.window_hits=self.window_all=0;self.stats=collections.Counter()
    def observe(self,event):
        join,call,pattern,d,present,e,p,value,bytes_,visits=event
        self.stats['native_posting_lookups']+=1
        if not present:self.stats['absent_posting']+=1;return
        self.stats['native_degree_calls']+=1;self.stats['native_codes']+=visits
        if self.phase=='disabled':
            self.stats['modeled_degree_calls']+=1;self.stats['modeled_codes']+=visits;self.stats['disabled_bypass']+=1;return
        self.window_all+=1
        if bytes_<8:
            self.stats['cheap_bypass']+=1;self.stats['modeled_degree_calls']+=1;self.stats['modeled_codes']+=visits;self.finish();return
        key=(d,e,p);idx=slot(*key);prior=self.slots[idx]
        self.stats['modeled_tag_probes']+=1;self.window+=1
        if prior is not None and prior[:3]==key:
            need(prior[3]==value,'actual per-join exact full-tag degree stable')
            self.stats['modeled_hits']+=1;self.window_hits+=1
        else:
            if prior is not None:self.stats['modeled_collisions']+=1
            self.stats['modeled_degree_calls']+=1;self.stats['modeled_codes']+=visits
            if visits>=8:self.slots[idx]=(*key,value);self.stats['modeled_installs']+=1
            else:self.stats['cheap_target_miss']+=1
        self.finish()
    def finish(self):
        if self.phase=='pilot' and (self.window>=32 or self.window_all>=64):
            self.phase='active' if self.window_hits>=4 and 8*self.window_hits>=self.window else 'disabled'
            self.stats['pilot_enabled' if self.phase=='active' else 'pilot_disabled']+=1
            self.window=self.window_hits=self.window_all=0
        elif self.phase=='active' and (self.window>=64 or self.window_all>=128):
            if self.window_hits<8 or 8*self.window_hits<self.window:
                self.phase='disabled';self.stats['rolling_disabled']+=1
            self.window=self.window_hits=self.window_all=0
def case(header,rows,degrees,estimates,choices):
    name=header[0];fields=tuple(map(int,header[1:]));need(len(fields)==12,'exact CASE header')
    forced,disk,strategy,result_rows,bag,joins,eligible,disk_count,shape,groups,forced_first,calls=fields
    need(forced in (0,1) and disk in (0,1) and 0<=eligible<=joins and 0<=calls<=65536,'bounded case counters')
    need(len(rows)==len(set(rows)),'exact unique fixture rows')
    pred=collections.Counter();post=[collections.defaultdict(collections.Counter),collections.defaultdict(collections.Counter)]
    for s,p,o in rows:
        need(0<min(s,p,o)<=max(s,p,o)<=2**32-1,'valid fixture IDs')
        pred[p]+=1;post[0][s][p]+=1;post[1][o][p]+=1
    posts=[{k:Posting(v) for k,v in d.items()} for d in post]
    by_degree=collections.defaultdict(list);by_call=collections.defaultdict(list);by_choice={}
    model={};last=0;stable={}
    for event in degrees:
        j,c,i,d,present,e,p,v,encoded,seen=event
        need(1<=j<=joins and 1<=c<=calls and c>=last and d in (0,1) and present in (0,1) and e>0 and p>0,'actual ordered eager trace identity')
        last=c;actual=posts[d].get(e)
        need(bool(actual)==bool(present),'exact independently rebuilt posting presence')
        expect=(actual.values.get(p,0),len(actual.bits),actual.visits(p)) if actual else (0,0,0)
        need((v,encoded,seen)==expect,'independent exact degree, WAH bytes and actual code-visit oracle')
        key=(j,d,e,p);need(key not in stable or stable[key]==v,'same join exact immutable full tag');stable[key]=v
        by_degree[j,c,i].append(event)
        model.setdefault(j,Replay()).observe(event)
    for e in estimates:
        j,c,i,s,p,o,count=e;need(1<=j<=joins and 1<=c<=calls and p>0,'fixed nonzero eager estimate trace')
        expected=pred[p];want=[]
        if p in pred:
            for d,end in enumerate((s,o)):
                if end:
                    a=posts[d].get(end);v=a.values.get(p,0) if a else 0
                    expected=min(expected,v);want.append((d,bool(a),end,p,v))
        actual=[(x[3],bool(x[4]),x[5],x[6],x[7]) for x in by_degree.pop((j,c,i),[])]
        need(actual==want and count==expected,'actual exact eager min estimate and degree lookup order')
        by_call[j,c].append((i,(s,p,o),count))
    need(not by_degree,'no degree outside exact estimate')
    for j,c,i,n in choices:
        need((j,c) not in by_choice and 3<=n<=32,'exact one choice per eligible trace call');by_choice[j,c]=(i,n)
    need(set(by_choice)==set(by_call) and len(by_call)==calls,'complete estimate and choice trace')
    for k,items in by_call.items():
        indices=[x[0] for x in items];need(indices==sorted(set(indices)),'actual candidate scan order')
        chosen,n=by_choice[k];need(all(i<n for i in indices),'in-range candidates')
        zeros=[x for x in items if x[2]==0]
        if zeros:need(len(zeros)==1 and items[-1]==zeros[0] and chosen==n,'exact early zero pruning')
        else:need(chosen==min(items,key=lambda x:(x[2],-sum(bool(v) for v in x[1]),x[0]))[0],'exact min estimate/tie-break')
    if disk or name in ('two-pattern','variable-predicate'):
        need(not degrees and not estimates and not choices,'excluded disk/two-pattern/variable scope')
    stats=collections.Counter()
    for a in model.values():stats.update(a.stats)
    stats.setdefault('native_degree_calls',0);stats.setdefault('native_codes',0);stats.setdefault('modeled_degree_calls',0);stats.setdefault('modeled_codes',0);stats.setdefault('modeled_hits',0)
    need(stats['modeled_degree_calls']+stats['modeled_hits']==stats['native_degree_calls'],'cache replay preserves every native degree lookup')
    stats['modeled_codes_saved']=stats['native_codes']-stats['modeled_codes']
    need(stats['modeled_codes_saved']>=0,'nonnegative modeled saved WAH code visits')
    return {'name':name,'forced_indexed':bool(forced),'disk':bool(disk),'strategy':strategy,'exact_result_rows':result_rows,
            'bag_fingerprint':bag,'fixture_unique_triples':len(rows),'joins':joins,'eligible_joins':eligible,
            'disk_joins':disk_count,'shape_bypass':shape,'group_bypass':groups,'forced_seed_bypass':forced_first,'actual_choice_calls':calls,
            'actual_estimate_calls':len(estimates),'stats':dict(stats)}
def read(path):
    current=None;cases=[]
    for line in path.read_text().splitlines():
        a=line.split(' ');tag=a.pop(0)
        if tag=='CASE':
            need(current is None,'no nested raw cases');current=[a,[],[],[],[]]
        elif tag in ('R','D','E','C'):
            need(current is not None,'record inside case')
            expected={'R':3,'D':10,'E':7,'C':4}[tag];need(len(a)==expected,'exact diagnostic row fields')
            current[{'R':1,'D':2,'E':3,'C':4}[tag]].append(tuple(map(int,a)))
        elif tag=='END':
            need(current is not None and not a,'exact ending');cases.append(case(*current));current=None
        else:raise ValueError('unknown raw trace line')
    need(current is None and len(cases)==18 and len({c['name'] for c in cases})==len(cases),'complete fixed case inventory')
    by={x['name']:x for x in cases}
    for n in ('hot-out','hot-in'):
        need(by[n]['stats']['modeled_hits']>0 and by[n]['stats']['modeled_codes_saved']>0,'actual native repeated expensive trace, not timing')
    need(by['cheap-star']['stats']['modeled_hits']==0 and by['cheap-star']['stats']['native_codes']==0,'actual cheap control')
    need(by['early-target']['stats'].get('cheap_target_miss',0)>0,'actual compressed long but early cheap target')
    for n,count in [('lubm-q2',1),('lubm-q9',2),('lubm-q9-bag',2)]:
        for suffix in ('-forced','-natural'):need(by[n+suffix]['exact_result_rows']==count,'exact shipped LUBM fixture bag count')
    return {'kind':'jdc-native-trace-model-replay-v1','performance_measured':False,'product_cache_activated':False,'cases':cases}
if __name__=='__main__':
    result=read(pathlib.Path(sys.argv[1]));pathlib.Path(sys.argv[2]).write_text(json.dumps(result,sort_keys=True,indent=2)+'\n');print(json.dumps(result,sort_keys=True))
