"""Exact focused ECAW raw receipt; no timing or execution authority."""
import re
EXPECTED=[["dense8",1,1,1,1,16],["mixed32",1,1,1,1,37],["k2_constant",1,1,1,1,2],["sparse8",1,1,1,1,8],["one_streamed",1,1,1,1,792],["two_streamed",1,1,1,1,1024],["duplicate_set",1,1,1,1,16],["k33",1,1,0,1,38],["offset_one",1,0,0,1,16],["offset_all",0,0,0,1,16],["limit_zero",0,0,0,0,0],["limit_one",1,1,1,1,16],["workers_two",1,0,0,1,16],["select_full",256,0,0,1,16],["select_distinct",1,0,0,1,16],["select_cutoff",5,0,0,1,16],["forced_profile",1,0,0,1,16],["variable_predicate",1,0,0,0,0],["shared_negative",0,1,0,1,13],["shared_positive",1,1,0,1,14],["repeated_negative",0,1,0,1,13],["repeated_positive",1,1,0,1,14],["missing_predicate",0,0,0,0,0],["empty_graph",0,0,0,0,0],["empty_pattern",1,0,0,0,0],["no_common_hub",0,0,0,0,0],["known_const_missing",0,0,0,0,0],["pre_cancel",0,0,0,0,0],["convergence_cancel",0,1,0,1,0],["after_cancel",1,1,1,1,16],["filter_false",0,0,0,None,None],["filter_true",1,0,0,None,None],["optional_missing",1,0,0,None,None]]
def receive(raw,mode):
 if type(mode) is not int or mode not in (0,1) or type(raw) is not bytes or not 0<len(raw)<=8192:raise ValueError("fixed mode and cap")
 try:text=raw.decode("ascii")
 except UnicodeDecodeError as e:raise ValueError("ascii") from e
 if not text.endswith("\n"):raise ValueError("exact LF terminal")
 rows=text[:-1].split("\n")
 if len(rows)!=len(EXPECTED)+2 or rows[0]!=f"ECAW_MODE {mode}" or rows[-1]!=f"ECAW_TERMINAL {mode} 1":raise ValueError("exact raw cardinality")
 out=[]
 for line,(label,answer,shape,witness,conv,copies) in zip(rows[1:-1],EXPECTED):
  m=re.fullmatch(r"ECAW_CASE ([a-z0-9_]+) ((?:0|[1-9][0-9]{0,4})) ((?:0|[1-9][0-9]{0,4})) ((?:0|[1-9][0-9]{0,4})) ((?:0|[1-9][0-9]{0,4})) ((?:0|[1-9][0-9]{0,4}))",line)
  if not m or m[1]!=label:raise ValueError("exact case order and integers")
  a,s,w,c,n=map(int,m.groups()[1:])
  if (a,s,w)!=(answer,mode*shape,mode*witness):raise ValueError("exact semantic and witness receipt")
  if not (0<=c<=4096 if conv is None else c==conv):raise ValueError("convergence")
  want=0 if mode and witness else copies
  if not (0<=n<=65536 if want is None else n==want):raise ValueError("copies")
  if n>4096*c:raise ValueError("group copy capacity per converged hub")
  out.append((label,a,s,w,c,n))
 return out
