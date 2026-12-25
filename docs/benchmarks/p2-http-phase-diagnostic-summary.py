import collections,json,statistics,sys
from pathlib import Path
p=Path(sys.argv[1]); entries=[json.loads(l) for l in p.open()]
g=collections.defaultdict(list)
setup=[]
for x in entries:
    if x["kind"]=="setup":setup.append(x)
    elif x["kind"]=="diagnostic":g[x["items"],x["round"],x["shape"],x["mode"]].append(x)
assert setup and all(x["child_launches"]==1 for x in setup)
shapes=("point","properties","three_hop","numeric_42","category_pair","group_count")
modes=("native_frame","http_json","http_tsv","http_plain_json")
def med(v):return statistics.median(v)
def stage(xs,level,key):return med([x[level].get(key,0)/1e6 for x in xs])
def ratio(xs,level,key,baselevel,basekey):
    return 100*med([x[level].get(key,0)/x[baselevel][basekey] for x in xs])
def f(v):return f"{v:.3f}"
for size in sorted({x["items"] for x in setup}):
    print(f"\n### {size*9//2:,} triples, same-request median stages (ms)")
    for r in range(2):
        print(f"\nOrder {r}, 20 diagnostic requests / shape / mode (unless smoke)")
        print("|Query|Plain HTTP JSON wire|Observed HTTP JSON wire|HTTP TSV wire|Direct Q frame|Native body/parse/view/query/flush (within HTTP JSON)|Python protocol|Dispatch wait|Executor outer overhead|JSON encode|Temp create|Header & admission|Response copy|Client JSON decode|")
        print("|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for shape in shapes:
            js=g[size,r,shape,"http_json"]; ts=g[size,r,shape,"http_tsv"]; direct=g[size,r,shape,"native_frame"]; plain=g[size,r,shape,"http_plain_json"]
            assert len(js)==len(ts)==len(direct)==len(plain)>0
            stages=[stage(plain,"client","client_wire_ns"),stage(js,"client","client_wire_ns"),stage(ts,"client","client_wire_ns"),
                    stage(direct,"client","client_wire_ns")]
            native="/".join(f(stage(js,"native",k)) for k in ("frame_body_ns","parse_ns","view_ns","query_ns","native_response_ns"))
            overhead=med([(x["http"]["execute_ns"]-x["http"]["dispatch_ns"])/1e6 for x in js])
            pre=[stage(js,"http",k) for k in ("protocol_ns","execute_to_dispatch_ns")]
            post=[stage(js,"http",k) for k in ("json_encode_ns","temp_create_ns","header_body_admission_ns","response_copy_ns")]
            print("|"+"|".join([shape]+[f(v) for v in stages]+[native]+[f(v) for v in pre]+[f(overhead)]+[f(v) for v in post]+[f(stage(js,"client","client_decode_ns"))])+"|")
        print("\nPer-request median shares of full HTTP JSON wire time, not differences between separate p50s:")
        print("|Query|Protocol share|Executor outer overhead share|Native pin share|JSON encode share|Temp creation share|Instrumented/plain wire p50 ratio|")
        print("|---|---:|---:|---:|---:|---:|---:|")
        for shape in shapes:
            js=g[size,r,shape,"http_json"]; plain=g[size,r,shape,"http_plain_json"]
            outer=100*med([(x["http"]["execute_ns"]-x["http"]["dispatch_ns"])/x["client"]["client_wire_ns"] for x in js])
            protocol=ratio(js,"http","protocol_ns","client","client_wire_ns")
            view=ratio(js,"native","view_ns","client","client_wire_ns")
            enc=ratio(js,"http","json_encode_ns","client","client_wire_ns")
            tmp=ratio(js,"http","temp_create_ns","client","client_wire_ns")
            instrumented=stage(js,"client","client_wire_ns")/stage(plain,"client","client_wire_ns")
            print("|"+"|".join([shape]+[f"{v:.1f}%" for v in (protocol,outer,view,enc,tmp)]+[f"{instrumented:.2f}x"])+"|")
print("exact diagnostic calls:",sum(len(z) for z in g.values()),"setup-verified calls:",sum(x["verified_requests"] for x in setup),file=sys.stderr)
