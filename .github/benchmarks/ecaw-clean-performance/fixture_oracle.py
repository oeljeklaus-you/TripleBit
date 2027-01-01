"""Pure independent BHES fixed synthetic fixture and lexical-order certificate. No graph/native."""
import hashlib,itertools,json,struct
CLASSES=[["G0","dense8_full",4096,256,"target",8,[2,2,2,2,2,2,2,2]],["G0","dense16_mixed",16384,32,"target",16,[2,2,2,2,2]],["G0","dense32_mixed",16384,32,"target",32,[2,2,2,2,2]],["G0","boundary16",16384,32,"target",8,[2,2,2,2,2]],["G1","boundary15",16384,75,"control",8,[3,5,5]],["G1","boundary18",16384,54,"target",8,[2,3,3,3]],["G1","sparse_singletons",65536,1,"control",8,[]],["G1","single_wide",32768,12,"control",8,[12]],["G2","k7",8192,128,"control",7,[2,2,2,2,2,2,2]],["G2","k33",16384,32,"control",33,[2,2,2,2,2]],["G2","shared_leaf_empty",65536,0,"control",8,[2,2,2,2,2]],["G2","repeated_hub",32768,16,"control",8,[2,2,2,2,2]],["G3","dense8_ask",65536,1,"control",8,[2,2,2,2,2,2,2,2]],["G3","dense8_offset2_limit5",32768,5,"control",8,[2,2,2,2,2,2,2,2]],["G3","one_streamed_ask",8192,1,"control",8,[513,40,40,40,40,40,40,40]],["G3","two_streamed_ask",8192,1,"control",8,[513,513,40,40,40,40,40,40]],["G3","chain8_32paths",16384,32,"control",8,[]]]
def sha(s):
 return hashlib.sha256(s.encode() if isinstance(s,str) else s).hexdigest()
def iri(x):return '<urn:bhes:'+x+'>'
def leaf(i,j):return iri('leaf'+str(i)+'_'+str(j))
def wire(rows):
 def u(x):return struct.pack('<Q',x)
 out=bytearray(u(len(rows)))
 for r in rows:
  out+=u(len(r))
  for s in r:
   b=s.encode('ascii');out+=u(len(b))+b
 return bytes(out)
def fixture(c):
 group,label,N,R,gate,k,head=c;group=int(group[1]);counts=head+[1]*(k-len(head));mixed=label in ('dense16_mixed','dense32_mixed');permute=mixed
 order=list(reversed(range(k))) if permute else list(range(k))
 hub=iri('hub');rev=[mixed and i%2!=0 for i in range(k)];const=[mixed and counts[i]==1 and i%3==0 for i in range(k)]
 data='';parts=[];proj=['?h']+['?v'+str(i) for i in range(k) if not const[i]]
 if label=='chain8_32paths':
  data=''.join(iri('chain'+str(j)+'_'+str(i))+' '+iri('cp'+str(i))+' '+iri('chain'+str(j)+'_'+str(i+1))+' .\n' for j in range(32) for i in range(8))
  proj=['?v'+str(i) for i in range(9)]
  parts=['?v'+str(i)+' '+iri('cp'+str(i))+' ?v'+str(i+1)+' . ' for i in range(8)]
  rows=[[iri('chain'+str(j)+'_'+str(i)) for i in range(9)] for j in range(32)]
  query='SELECT '+' '.join(proj)+' WHERE { '+''.join(parts)+' } '
  strategy='SemiJoin';ask=False
 else:
  for i in range(k):
   p=iri('p'+str(i))
   for j in range(counts[i]):
    data+=(leaf(i,j)+' '+p+' '+hub if rev[i] else hub+' '+p+' '+leaf(i,j))+' .\n'
  for i in order:
   term=leaf(i,0) if const[i] else '?v'+str(i)
   if label=='shared_leaf_empty' and i==1:term='?v0'
   if label=='repeated_hub' and i==0:term='?h'
   p=iri('p'+str(i));parts.append((term+' '+p+' ?h' if rev[i] else '?h '+p+' '+term)+' . ')
  if label=='shared_leaf_empty':proj.remove('?v1')
  if label=='repeated_hub':proj.remove('?v0');data+=hub+' '+iri('p0')+' '+hub+' .\n'
  ask=label.endswith('_ask');suffix='OFFSET 2 LIMIT 5' if label=='dense8_offset2_limit5' else ''
  query=('ASK' if ask else 'SELECT '+' '.join(proj))+' WHERE { '+''.join(parts)+' } '+suffix
  strategy='MergeJoin'
  if ask: rows=[['true']]
  elif label=='shared_leaf_empty':rows=[]
  else:
   count=counts.copy()
   if label=='repeated_hub':count[0]=1
   ranked=sorted(order,key=lambda i:(count[i],not const[i]))
   rows=[]
   for values in itertools.product(*(range(count[i]) for i in ranked)):
    chosen=dict(zip(ranked,values))
    rows.append([hub]+[leaf(i,chosen[i]) for i in range(k) if not const[i] and not(label=='repeated_hub' and i==0)])
   if suffix:rows=rows[2:7]
 assert len(rows)==R
 ords=[(i+1)*N//1024-1 for i in range(1024)]
 assert N%1024==0 and len(set(ords))==1024
 return {'group':group,'label':label,'n':N,'rows':R,'gate':gate,'k':k,'head':head,'mixed':mixed,'strategy':strategy,'ask':ask,'data_sha256':sha(data),'query_sha256':sha(query),'ordered_sha256':sha(wire(rows)),'bag_sha256':sha(wire(sorted(rows))),'sample_sha256':sha(' '.join(map(str,ords))+'\n'),'edge_count':data.count('\n')}
def certificate():
 rows=[{'id':i,**fixture(c)} for i,c in enumerate(CLASSES)]
 return {'kind':'BHES exact synthetic lexical query fixture oracle-v1','classes':rows,'warmups':32,'samples':1024,'groups':[{'group':g,'classes':sum(x['group']==g for x in rows),'calls':sum(x['n'] for x in rows if x['group']==g)} for g in range(4)],'no_native':True,'performance_claim':False}
if __name__=='__main__':print(json.dumps(certificate(),sort_keys=True,separators=(',',':')))
