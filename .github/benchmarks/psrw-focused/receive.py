"""Exact PSRW no-file logical receiver. No timing or native authority."""
import re
INVALID=("zero predicate","absent predicate bucket","empty keys","small domain63","oversized domain4097","mismatched decisions","empty opposite","zero candidate","unsorted candidates","duplicate candidates","stale witness decision","stale absent decision")
DIRECT=((64,64,0),(64,0,49),(64,16,48),(64,64,0),(65,0,0),(64,0,64),(64,16,48),(64,64,0))
# Exact direct Graph profile: one boundary chunk per >=16-key surveyed run,
# one open per admitted dense cluster, one open+chunk per paid candidate;
# direct fixture has exactly one join row per B. Block::at only adds bytes.
DIRECT_PROFILES={
 0:((0,4,0),(1,1,49),(1,2,48),(0,1,0),(0,1,0),(2,2,64),(1,2,48),(0,4,0)),
 1:((64,68,64),(1,1,49),(17,18,64),(64,65,64),(0,1,0),(2,2,64),(17,18,64),(64,68,64),(64,68,64))
}
ROWS=(1024,64,32,33,56,32)
COUNT={0:58,1:78}
def need(ok,why):
 if not ok:raise ValueError(why)
def receive(raw,mode):
 need(type(mode) is int and mode in COUNT and type(raw) is bytes and 0<len(raw)<=65536,"exact mode/raw cap")
 text=raw.decode("ascii","strict");need(text.endswith("\n"),"LF terminal")
 lines=text[:-1].split("\n");i=0;out=[]
 def pop():
  nonlocal i
  need(i<len(lines),"complete ordered raw receipt");v=lines[i];i+=1;return v
 def literal(want):need(pop()==want,"exact typed receipt "+want)
 def nums(prefix,labels):
  pattern=re.escape(prefix)+''.join(' '+re.escape(label)+' (0|[1-9][0-9]{0,9})' for label in labels)
  m=re.fullmatch(pattern,pop());need(m is not None,"canonical numeric "+prefix)
  x=list(map(int,m.groups()));need(all(0<=v<=4294967295 for v in x),"bounded counter");return x
 def item(label,answer,route=0,paid=0,cluster=0,detail=0):
  out.append((label,answer,route,paid,cluster,detail))
 literal(f"PSRW_MODE {mode}")
 for ori in range(2):
  for shape,answer in enumerate(ROWS):
   if shape==2 and mode:
    opens,chunks,rows,decoded=nums("paid-profile",("opens","chunks","rows","bytes"))
    need(opens>=64 and chunks>=68 and rows>=64 and decoded>0,"actual reduction profile")
   n=nums(f"shape {shape} orientation {ori}",("rows","points","range","learned","raw","boundary_decodes","sequential_decodes","witnesses","paid-runs","paid-keys","paid-anchor","paid-prefix","paid-rows","paid-membership","admitted","rejected"))
   rows,points,ranges,learned,headers,boundary,seq,wit,runs,keys,anchor,prefix,step,member,cluster,rejected=n
   need(rows==answer,"independent known projection multiplicity")
   if shape==2 and mode:
    need((points,runs,keys,anchor,prefix+step,member,cluster,rejected,seq,wit)==(8,4,64,420,348,64,0,64,0,0),"exact broad paid path")
   else:
    need((runs,keys,anchor,prefix,step,member)==(0,0,0,0,0,0),"non-target has zero paid work")
    if shape==0:need(points==8 and cluster==2048 and seq>0 and wit>0 and learned>0,"exact dense cluster")
    if shape in (1,2,4):
     need(points==72 and cluster==seq==wit==0,"exact sparse/broad fallback")
     if shape==2:need(rejected==64,"original broad rejection")
     if shape==1:need(learned>0,"exact learned route")
    if shape in (3,5):need(points>=9,"exact split fallback")
   item(f"shape.{ori}.{shape}",answer,points,keys,cluster,member)
 for ori in range(2):
  def direct(index,spec):
   expected,paid,cluster=spec
   keys,resolved,p,c,opens,chunks,rows,decoded=nums("direct route",("keys","resolved","paid","cluster","opens","chunks","rows","bytes"))
   need((keys,resolved,p,c)==(expected,cluster+mode*paid,mode*paid,cluster),"exact independent direct route")
   need((opens,chunks,rows)==DIRECT_PROFILES[mode][index] and decoded>0,"exact actual direct Graph profile")
   item(f"direct.{ori}.{index}",keys,resolved,p,c,rows)
  direct(0,DIRECT[0])
  for n,label in enumerate(INVALID):
   literal(f"invalid direct {label} rejected");item(f"invalid.{ori}.{n}",1)
  literal(f"PSRW_BUDGET {ori} 256 32 264 0");item(f"budget.{ori}",256,264)
  for index in range(1,7):direct(index,DIRECT[index])
  literal(f"PSRW_LIFETIME {ori} 33");item(f"lifetime.{ori}",33)
  direct(7,DIRECT[7])
  if mode:
   direct(8,DIRECT[0])
   literal(f"PSRW_PARTIAL {ori} 17 16 0 64");item(f"onlyon.partial.{ori}",0,17,16,64)
   for stage in (2,6,12,14,15,16,17):
    literal(f"PSRW_CANCEL_STAGE {ori} {stage} 0");item(f"onlyon.stage.{ori}.{stage}",0,stage)
   literal(f"PSRW_SHIFT {ori} 32 420 4 380 64");item(f"onlyon.shift.{ori}",32,420,4,380,64)
 literal("PSRW_NEGATIVE 4");item("negative",4)
 literal("PSRW_OLD_CANCEL 2 0");item("oldcancel",0,2)
 literal(f"PSRW_TERMINAL {mode} 1")
 need(i==len(lines) and len(out)==COUNT[mode] and len({x[0] for x in out})==len(out),"closed logical receipts")
 return out
