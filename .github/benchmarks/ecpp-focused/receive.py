"""HARD source-only exact ECPP focused receipt receiver; no launch/compile."""
MAX=65536
def need(x,why):
    if not x:raise ValueError(why)
def integer(t):
    need(type(t) is str and t.isascii() and t.isdigit() and str(int(t))==t and int(t)<2**64,"exact canonical unsigned integer")
    return int(t)
# label,d,i,before,after,route,resealed. Route codes: density decline D,
# lexical decline L, multi-op M, candidate A, injected decline F, pre/post cancel Z/C, rejection Z.
CASES=[
 ("boundary_2079",0,1,2079,2080,"D",0),
 ("boundary_2080",0,1,2080,2081,"A",2),
 ("boundary_2081",0,1,2081,2082,"A",2),
 ("dense_delete",1,0,4096,4095,"A",2),
 ("dense_insert",0,1,4095,4096,"A",2),
 ("known_duplicate",0,0,4096,4096,"A",0),
 ("known_new_predicate",0,1,4096,4097,"A",2),
 ("last_predicate_delete",1,0,4097,4096,"A",2),
 ("self_new_endpoint",0,1,4096,4097,"A",2),
 ("self_last_endpoint",1,0,4097,4096,"A",1),
 ("precancel",0,0,4096,4096,"Z",0),
 ("postcopycancel",0,0,4096,4096,"C",2),
 ("decline_after_copy",1,0,4096,4095,"F",2),
 ("after_decline_insert",0,1,4095,4096,"A",2),
 ("unknown_delete",0,0,4096,4096,"L",0),
 ("novel_insert",0,1,4096,4097,"L",0),
 ("literal_insert",0,1,4097,4098,"L",0),
 ("multi_op",1,1,4098,4098,"M",0),
 ("invalid_var",0,0,4098,4098,"Z",0),
 ("where_reject",0,0,4098,4098,"Z",0),
 ("named_reject",0,0,4098,4098,"Z",0),
 ("sparse_delete",1,0,4096,4095,"D",0),
 ("retained_dictionary_delete",1,0,4096,4095,"A",2),
 ("retained_dictionary_insert",0,1,4095,4096,"A",2),
]
INTERNAL=[("inline_to_wah",1,0,1),("wah_to_inline",1,1,0),("wide_budget_inline",1,0,0)]
def expected(mode,s2):
    need(type(mode) is type(s2) is int and mode in (0,1) and s2 in (0,1),"exact isolated mode and frozen dictionary role")
    lines=[f"ECPP_MODE {mode} {s2}"]
    for label,d,i,before,after,route,reseal in CASES:
        if route=="C" and not mode:continue
        changed=bool(d or i)
        frozen=s2 if label.startswith("retained_dictionary_") else 0
        if route=="Z":
            fields=[0]*15
        elif route=="C":
            fields=[1,1,1,1,1,2,2,0,0,0,0,0,0,0,0]
        else:
            candidate=bool(mode and route in ("A","F"))
            witness=candidate and changed
            patched=witness and route=="A"
            dropped=witness and route=="F"
            rebuilt=changed and not patched
            fields=[int(bool(mode and route!="M")),int(bool(mode and route in ("L","A","F"))),int(candidate),int(witness),int(witness),
                    2*int(witness),reseal*int(witness),int(patched),int(rebuilt),2*after*int(rebuilt),int(not changed),int(changed),int(dropped),frozen,frozen]
        lines.append(" ".join(map(str,["ECPP_CASE",label,d,i,before,after,*fields])))
    lines.extend(" ".join(map(str,["ECPP_INTERNAL",*v])) for v in INTERNAL)
    if mode:lines.extend(f"ECPP_CORRUPT {i} 1" for i in range(5))
    lines.append(f"ECPP_TERMINAL {mode} {s2} 1")
    return lines
def receive(raw,mode,s2):
    need(type(raw) is bytes and 0<len(raw)<=MAX and raw.endswith(b"\n"),"bounded exact stdout")
    need(raw==("\n".join(expected(mode,s2))+"\n").encode("ascii"),"exact literal-LF ASCII closed route/counter/receipt inventory")
    return {"mode":mode,"s2":s2,"cases":len(CASES)-(0 if mode else 1),"internal":3,"corrupt":5 if mode else 0,"source_only_model":True,"performance_claim":False}
def main():
    raise RuntimeError("HARD HOLD: no native or compiler authority")
if __name__=="__main__":main()
