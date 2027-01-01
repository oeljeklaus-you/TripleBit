"""Exact split ASK focused raw receipt. Pure source; no runtime authority."""
import re
EXPECTED=[["dense8",1,1,1,1,16],["mixed32",1,1,1,1,37],["k2_constant",1,1,1,1,2],["sparse8",1,1,1,1,8],["one_streamed",1,1,1,1,792],["two_streamed",1,1,1,1,1024],["duplicate_set",1,1,1,1,16],["k33",1,1,0,1,38],["offset_one",1,0,0,1,16],["offset_all",0,0,0,1,16],["limit_zero",0,0,0,0,0],["limit_one",1,1,1,1,16],["workers_two",1,0,0,1,16],["select_full",256,0,0,1,16],["select_distinct",1,0,0,1,16],["select_cutoff",5,0,0,1,16],["forced_profile",1,0,0,1,16],["variable_predicate",1,0,0,0,0],["shared_negative",0,1,0,1,13],["shared_positive",1,1,0,1,14],["repeated_negative",0,1,0,1,13],["repeated_positive",1,1,0,1,14],["missing_predicate",0,0,0,0,0],["empty_graph",0,0,0,0,0],["empty_pattern",1,0,0,0,0],["no_common_hub",0,1,0,0,0],["known_const_missing",0,0,0,0,0],["pre_cancel",0,0,0,0,0],["convergence_cancel",0,1,0,1,0],["after_cancel",1,1,1,1,16],["filter_false",0,0,0,None,None],["filter_true",1,0,0,None,None],["optional_missing",1,0,0,None,None],["manual_ask_distinct",1,0,0,1,16],["manual_ask_projection",1,0,0,1,16],["ordered_select",256,0,0,None,None],["ordered_ask",1,0,0,None,None],["ordered_ask_offset_all",0,0,0,None,None],["nested_group",1,0,0,None,None],["nested_union",1,0,0,None,None],["invalid_workers",0,0,0,0,0],["invalid_ask_form",0,0,0,0,0],["invalid_projection",0,0,0,0,0],["invalid_dataset",0,0,0,0,0],["invalid_forced_algebra",0,0,0,0,0],["allocation_before_groups",0,0,0,0,0],["allocation_after_groups",0,0,0,0,0],["cancel_after_initial",0,1,0,0,0],["cancel_before_lower_advance",0,1,0,0,0],["cancel_at_output",0,1,1,1,16],["after_phase_faults",1,1,1,1,16]]
PHASES={"dense8":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"mixed32":[[1,32,1,1,0,32],[1,32,0,1,0,32]],"k2_constant":[[1,2,1,1,0,2],[1,2,0,1,0,2]],"sparse8":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"one_streamed":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"two_streamed":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"duplicate_set":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"limit_one":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"after_cancel":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"after_phase_faults":[[1,8,1,1,0,8],[1,8,0,1,0,8]],"k33":[[1,33,1,1,None,33],[1,33,1,1,None,33]],"offset_one":[[1,8,1,1,None,8],[1,8,1,1,None,8]],"offset_all":[[1,8,1,0,None,8],[1,8,1,0,None,8]],"workers_two":[[1,8,1,1,None,8],[1,8,1,1,None,8]],"select_full":[[1,8,1,0,None,8],[1,8,1,0,None,8]],"select_distinct":[[1,8,1,0,None,8],[1,8,1,0,None,8]],"select_cutoff":[[1,8,1,0,None,8],[1,8,1,0,None,8]],"forced_profile":[[1,8,1,1,None,8],[1,8,1,1,None,8]],"shared_negative":[[1,8,1,0,None,8],[1,8,1,0,None,8]],"shared_positive":[[1,8,1,1,None,8],[1,8,1,1,None,8]],"repeated_negative":[[1,8,1,0,None,8],[1,8,1,0,None,8]],"repeated_positive":[[1,8,1,1,None,8],[1,8,1,1,None,8]],"manual_ask_distinct":[[1,8,1,1,None,8],[1,8,1,1,None,8]],"manual_ask_projection":[[1,8,1,1,None,8],[1,8,1,1,None,8]],"no_common_hub":[[1,2,1,0,None,2],[1,2,0,0,None,2]],"convergence_cancel":[[1,8,1,0,0,8],[1,8,0,0,0,8]],"missing_predicate":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"empty_graph":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"limit_zero":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"pre_cancel":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"invalid_workers":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"invalid_ask_form":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"invalid_projection":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"invalid_dataset":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"invalid_forced_algebra":[[0,0,0,0,0,0],[0,0,0,0,0,0]],"empty_pattern":[[0,0,0,1,0,0],[0,0,0,1,0,0]],"variable_predicate":[[0,0,0,1,0,0],[0,0,0,1,0,0]],"allocation_before_groups":[[0,0,0,0,0,8],[0,0,0,0,0,8]],"allocation_after_groups":[[1,0,0,0,0,8],[1,0,0,0,0,8]],"cancel_after_initial":[[1,8,1,0,0,8],[1,8,0,0,0,8]],"cancel_before_lower_advance":[[1,2,1,0,0,2],[1,2,0,0,0,2]],"cancel_at_output":[[1,8,1,0,0,8],[1,8,0,0,0,8]]}
def receive(raw,mode):
 if type(mode) is not int or mode not in (0,1) or type(raw) is not bytes or not 0<len(raw)<=8192:raise ValueError("fixed mode and cap")
 try:text=raw.decode("ascii")
 except UnicodeDecodeError as e:raise ValueError("ascii") from e
 if not text.endswith("\n"):raise ValueError("exact LF terminal")
 rows=text[:-1].split("\n")
 if len(rows)!=len(EXPECTED)+2 or rows[0]!=f"ECAW_SPLIT_MODE {mode}" or rows[-1]!=f"ECAW_SPLIT_TERMINAL {mode} 1":raise ValueError("exact raw cardinality")
 out=[]
 for line,(label,answer,shape,witness,conv,copies) in zip(rows[1:-1],EXPECTED):
  m=re.fullmatch(r"ECAW_SPLIT_CASE ([a-z0-9_]+) "+r"((?:0|[1-9][0-9]{0,4})) "*10+r"((?:0|[1-9][0-9]{0,4}))",line)
  if not m or m[1]!=label:raise ValueError("exact case order and integers")
  a,s,w,c,n,g,i,l,e,low,r=map(int,m.groups()[1:])
  if (a,s,w)!=(answer,mode*shape,mode*witness):raise ValueError("exact semantic and witness receipt")
  if not (0<=c<=4096 if conv is None else c==conv):raise ValueError("convergence")
  want=0 if mode and witness else copies
  if not (0<=n<=65536 if want is None else n==want):raise ValueError("copies")
  if n>4096*c:raise ValueError("group copy capacity per converged hub")
  phase=(g,i,l,e,low,r)
  if not all(0<=v<=65536 for v in phase) or l>g or i>r or g>r+1 or w>s or e>65536:
   raise ValueError("bounded phase counts")
  wanted=PHASES.get(label,[[None]*6,[None]*6])[mode]
  if any(v!=expect for v,expect in zip(phase,wanted) if expect is not None):raise ValueError("exact common phase receipt")
  out.append((label,a,s,w,c,n,*phase))
 return out
if __name__=="__main__":raise RuntimeError("HARD source-only receipt; no execution authority")
