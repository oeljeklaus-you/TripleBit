import collections,json
def v(kind,n):return f'<urn:b1dp:{kind}{n}>'
a='<urn:b1dp:a>';p='<urn:b1dp:p>'
def edge(i,variant=False):return (v('u' if variant else 's',i),p,v('b' if variant else 'o',i))
def seed():
 rows=[(v('x',0),v('q',j),v('x',0)) for j in range(7)]
 for i in range(4096):
  rows.extend([(v('x',i),a,v('s',i)),(v('x',i),a,v('u',i)),(v('o',i),a,v('x',i)),(v('b',i),a,v('x',i)),edge(i)])
 for j in range(7):
  q=v('q',j);rows.extend([(v('u',100),q,v('x',100)),(v('x',200),q,v('b',200)),(v('s',300),q,v('x',300)),(v('s',350),v('w',j),v('x',350))])
 assert len(rows)==len(set(rows))
 ids={}
 for row in rows:
  for x in row:ids.setdefault(x,len(ids)+1)
 assert len(ids)+1>=16384
 assert max(ids[v('q',j)] for j in range(7))-min(ids[v('q',j)] for j in range(7))==6
 assert abs(ids[p]-ids[v('q',0)])<16
 assert abs(ids[p]-ids[v('w',0)])//7//63>=8*4
 return rows,ids
def posts(rows):
 d=collections.defaultdict(collections.Counter)
 for s,p,o in rows:d[(False,s)][p]+=1;d[(True,o)][p]+=1
 return {k:tuple(sorted(x.items())) for k,x in d.items()}
def rank(old,new,rows,ids):
 if old is None or new is None or old[1]!=new[1] or old==new or old not in rows or new in rows:return False
 if any(t not in ids for t in new):return False
 hot=[(ids[s],ids[o]) for s,p0,o in rows if p0==old[1]]
 if not 4096<=len(hot)<=65536:return False
 for d in (0,1):
  seq=sorted(hot if not d else [(o,s) for s,o in hot]);x=(ids[old[0]],ids[old[2]]);y=(ids[new[0]],ids[new[2]])
  if d:x=x[::-1];y=y[::-1]
  idx=seq.index(x)//1024
  if len({k//1024 for k,row in enumerate(seq) if row[0]==x[0]})!=1:return False
  if len({k//1024 for k,row in enumerate(seq) if row[0]==y[0]})>1:return False
  after=sorted([r for r in seq if r!=x]+[y])
  if after[:idx*1024]!=seq[:idx*1024] or after[(idx+1)*1024:]!=seq[(idx+1)*1024:]:return False
 return True
# one baseline meaningful fusion, two nonfusion paths and explicit cap/threshold/cancel.
same=lambda i:(v('s',i),p,v('b',i))
cases=[
 ('freeze',edge(10),edge(10,True),False,False),
 ('inverse_tombstone',edge(10,True),edge(10),True,False),
 ('same_root_restore',edge(10),edge(10,True),False,False),
 ('cancel_after_private',edge(10,True),edge(10),False,True),
 ('inverse_again',edge(10,True),edge(10),False,False),
 ('cap_rebase',edge(20),edge(20,True),False,False),
 ('inverse_new_root',edge(20,True),edge(20),False,False),
 ('restore_new_root',edge(20),edge(20,True),False,False),
 ('subject_7_to_8',edge(100),edge(100,True),False,False),
 ('freeze_unrelated_subject_high',edge(30),edge(30,True),False,False),
 ('subject_8_to_7',edge(100,True),edge(100),False,False),
 ('freeze_before_object_threshold',edge(31),edge(31,True),False,False),
 ('object_7_to_8',edge(200),edge(200,True),False,False),
 ('freeze_unrelated_object_high',edge(32),edge(32,True),False,False),
 ('object_8_to_7',edge(200,True),edge(200),False,False),
 ('freeze_before_high_unchanged',edge(40),edge(40,True),False,False),
 ('high_unchanged_subject',edge(300),same(300),False,False),
 ('freeze_before_high_inline',edge(42),edge(42,True),False,False),
 ('high_inline_unchanged_subject',edge(350),same(350),False,False),
 ('freeze_before_zero_net',edge(41),edge(41,True),False,False),
 ('same_subject_bounded',edge(301),same(301),False,False),
 ('same_subject_inverse',same(301),edge(301),False,False),
 ('known_noop',edge(302,True),edge(302),False,False),
 ('novel_insert',None,(v('new',1),p,v('new',2)),False,False),
 ('nonfusion_delete',edge(303),None,False,False),
]
def record(enabled):
 seed_rows,ids=seed();graph=set(seed_rows)
 trigger=(v('x',0),a,v('s',1));assert trigger not in graph and all(t in ids for t in trigger);graph.add(trigger)
 root=None;over={};res=[]
 for label,old,new,guards,cancel in cases:
  prior=int(root is not None)
  f=int(rank(old,new,graph,ids));before=posts(graph);newgraph=graph.copy()
  d=int(old is not None and old in newgraph);i=0
  if d:newgraph.remove(old)
  if new is not None:i=int(new not in newgraph);newgraph.add(new)
  after=posts(newgraph);same_root=0;route=0
  root2=None;ov2={};decline=freeze_decline=0
  if not d and not i:
   root2=root;ov2=over.copy();same_root=prior;route=3
  elif enabled and f:
   keys={(di,e[pos]) for di,pos in ((False,0),(True,2)) for e in (old,new)}
   narrow=lambda x:x is None or len(x)<=7
   okay=all(narrow(before.get(k)) and narrow(after.get(k)) for k in keys)
   if root is None:decline=1
   elif not all(narrow(before.get(k)) and narrow(root.get(k)) for k in keys):decline=2
   elif not okay:decline=3
   if root is not None and okay and all(narrow(root.get(k)) for k in keys):
    changed={k for k in keys if before.get(k)!=after.get(k)}
    proposed=over.copy()
    for k in changed:
     proposed.pop(k,None)
     if after.get(k)!=root.get(k):proposed[k]=after.get(k)
    if len(proposed)<=4:
     root2=root;ov2=proposed;same_root=1;route=2
    else:decline=4
   if root2 is None and okay:
    root2=after.copy();route=1
   elif root2 is None:freeze_decline=1
  if root2 is not None:
   mat=root2.copy()
   for k,value in ov2.items():
    if value is None:mat.pop(k,None)
    else:mat[k]=value
   assert mat==after
  next_root=int(root2 is not None)
  values=[f,prior,route,next_root,len(ov2),sum(v is None for v in ov2.values()),same_root,6 if guards and next_root else 0,int(guards and next_root),int(cancel),decline,freeze_decline,(2 if label=='high_inline_unchanged_subject' else 1) if decline==2 else 0]
  res.append({'label':label,'deleted':0 if cancel else d,'inserted':0 if cancel else i,'cancel':cancel,'witness':values,'old':old,'new':new,'guards':guards})
  if not cancel:
   graph=newgraph;root=root2;over=ov2
   if new:
    for t in new:ids.setdefault(t,len(ids)+1)
 return res
if __name__=='__main__':
 out={'off':record(False),'on':record(True),'seed_rows':len(seed()[0]),'slots':len(seed()[1])+1}
 print(json.dumps(out,indent=2))
