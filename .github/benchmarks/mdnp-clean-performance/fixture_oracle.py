"""MDNP fixed clean private-stage fixture oracle: no execution or external data."""
import hashlib,json
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
def iri(x):return '<https://mdnp.invalid/'+x+'>'
def t(s,p,o):return (iri(s),iri(p),iri(o))
def line(x):return ' '.join(x)+' .\n'
def text(rows):return ''.join(line(x) for x in sorted(rows))
def req(ins,rows):return ('INSERT DATA { ' if ins else 'DELETE DATA { ')+text(rows)+' }'
a=t('a','p','b');empty=t('a','emptied','b');literal=(iri('a'),iri('p'),'"typed"')
small={a,t('b','p','a'),empty,t('only_s','marker','a'),t('a','marker','only_o'),literal}
dense={t('s'+str(i),'p','o'+str(j)) for i in range(64) for j in range(64)}
sparse={t('s'+str(i),'p'+str(i%8),'o'+str(i)) for i in range(4096)}
s0=t('s0','p','o0');s1=t('s0','p0','o0');m1=t('missing1','p','b')
def fixed(group,label,kind,probe,requests,counts,n=65536):
    rows={'small':small,'emptied':small-{empty},'dense':dense,'sparse':sparse}[kind]
    sample=sorted(2*((2*j+1)*(n//2)//1024)+p for p in range(2) for j in range(512))
    assert len(set(sample))==1024 and sample[-1]<n
    h=hashlib.sha256()
    for i in range(n):
        d,b=counts[i%2];q=requests[i%2]
        h.update((str(i)+'|'+str(d)+'|'+str(b)+'|'+str(len(q.encode()))+'|'+q+'\n').encode())
    return dict(group=group,label=label,kind=kind,probe=list(probe),requests=requests,counts=counts,count=n,initial_count=len(rows),final_count=len(rows),deleted=sum(x[0] for x in counts)*n//2,inserted=sum(x[1] for x in counts)*n//2,seed_sha=sha(text(rows)),final_sha=sha(text(rows)),receipt_sha=h.hexdigest(),sample_sha=sha(' '.join(map(str,sample))+'\n'))
def absent(g,l,k,p,requests=None,n=65536):
    q=req(False,{p})
    return fixed(g,l,k,p,requests or [q,q],[[0,0],[0,0]],n)
def changed(g,l,k,p,n=65536):
    return fixed(g,l,k,p,[req(False,{p}),req(True,{p})],[[1,0],[0,1]],n)
def specs():
    r=[absent(0,'T01_missing_subject','small',t('unknown_s','p','b')),absent(0,'T02_missing_object','small',t('a','p','unknown_o')),absent(0,'T03_missing_predicate','small',t('a','unknown_p','b')),absent(0,'T04_all_missing','small',t('unknown_s','unknown_p','unknown_o')),absent(0,'T05_predicate_only_as_subject','small',t('a','only_s','b')),absent(0,'T06_predicate_only_as_object','small',t('a','only_o','b')),absent(0,'T07_emptied','emptied',empty),absent(1,'T08_dense_missing_subject','dense',t('missing_dense','p','o0')),absent(1,'C01_dense_known_absent','dense',t('s0','p','s1'),n=4096),changed(1,'C02_dense_changed','dense',s0,4096),absent(2,'T09_sparse_missing_object','sparse',t('s0','p0','missing_sparse')),absent(2,'C03_sparse_known_absent','sparse',t('s0','p0','o1'),n=4096),changed(2,'C04_sparse_changed','sparse',s1,4096),absent(3,'C05_known_absent','small',t('a','p','a')),absent(3,'C06_literal_fallback','small',(iri('unknown_s'),iri('p'),'"never"')),absent(3,'C07_nonascii_fallback','small',t('a','p','nonascii-é')),changed(3,'C08_small_changed','small',a),absent(3,'C09_set_missing_two','small',a,[req(False,{m1,t('missing2','p','b')})]*2),fixed(3,'C10_multi_net_zero','small',a,[req(False,{a})+'; '+req(True,{a})]*2,[[1,1],[1,1]]),absent(3,'C11_duplicate_insert','small',a,[req(True,{a})]*2)]
    assert [sum(x['count'] for x in r if x['group']==g) for g in range(4)]==[458752,73728,73728,458752]
    return r
if __name__=='__main__':print(json.dumps(specs(),sort_keys=True,separators=(',',':'),ensure_ascii=False))
