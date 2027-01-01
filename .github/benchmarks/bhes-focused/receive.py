"""HARD source-only BHES exact canonical ASCII receipt receiver."""
CAP=65536
CASES=(
 ("dense8",256),("dense16",32),("dense32",32),
 ("boundary15",75),("boundary16",32),("boundary18",54),
 ("sparse_singletons",1),("single_wide",12),("k7",128),("k33",32),
 ("one_streamed",1),("two_streamed",1),("shared_leaf",0),("repeated_hub",16),("missing",0),
)
def expected(mode):
    if type(mode) is not int or mode not in (0,1):raise ValueError("exact mode")
    return ("\n".join([f"BHES_MODE {mode}",*(f"BHES_CASE {label} {rows} 1" for label,rows in CASES),f"BHES_TERMINAL {mode} 1"])+"\n").encode("ascii")
def receive(raw,mode):
    if type(raw) is not bytes or not 0<len(raw)<=CAP or raw!=expected(mode):raise ValueError("exact bounded canonical LF receipt")
    return {"mode":mode,"cases":len(CASES),"ordered_corpus_checks":10,"source_only":True,"performance_claim":False}
if __name__=="__main__":raise RuntimeError("HARD HOLD: no compiler/native authority")
