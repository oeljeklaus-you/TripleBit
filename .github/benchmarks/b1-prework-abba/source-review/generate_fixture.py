"""Private deterministic fixture plan only. Executes no native program."""
from hashlib import sha256
from pathlib import Path
import json

LANES=4
ROWS=8192
CHUNK=512
WARM=16
TIMED=256
def digest(x):return sha256(x).hexdigest()
def iri(lane,kind,index):return f'<urn:w0:l{lane}:{kind}{index:05d}>'
def triple(lane,index):return iri(lane,"s",index),f'<urn:w0:l{lane}:p00>',iri(lane,"o",index)
def bag(rows):
    assert len(rows)==ROWS
    return digest("\n".join("\t".join(x) for x in sorted(rows)).encode("utf-8"))
def body(rows):return "INSERT DATA { "+" ".join(" ".join(x)+" ." for x in rows)+" }"
def edit(before,after):
    return "DELETE DATA { "+" ".join(before)+" . }; INSERT DATA { "+" ".join(after)+" . }"

plan={
    'scope':'fixed four independent volatile default graphs; no cross-graph query; not same graph or durable throughput',
    'w0_commit':'1d730b1a5c44a2802ef7362557faf750bbd68248',
    'w0_tree':'b903385a6c3f1c22bbc34d9df0be09ff6a9e6e65',
    'base_commit':'c659ad79740804313959d580304361ee31010796',
    'layout':{'lanes':LANES,'rows_per_lane':ROWS,'rows_total':LANES*ROWS,'seed_chunk':CHUNK,'seed_requests_per_lane':ROWS//CHUNK},
    'per_lane_limits':{'readers':2,'generations':2,'graph_triples':ROWS,'committed_input_bytes':1024*1024},
    'aggregate_limits':{'readers':8,'generations':8,'graph_triples':LANES*ROWS,'committed_input_bytes':LANES*1024*1024},
    'warm_updates_per_lane':WARM,'timed_updates_per_lane':TIMED,'timed_updates_total':LANES*TIMED,
    'workers':{'1':[[0,1,2,3]],'2':[[0,2],[1,3]],'4':[[0],[1],[2],[3]]},
    'lane_schedule':'each worker cycles its fixed lane list in ascending mapped order, one active request maximum per lane; lane-local event sequence 0..271 identical in all arms',
    'status':'fixture generation only; no native build, execution, timing, CI or branch change',
    'fixture':{}
}
for lane in range(LANES):
    rows={triple(lane,i) for i in range(ROWS)}
    seeds=[body([triple(lane,j) for j in range(i,i+CHUNK)]) for i in range(0,ROWS,CHUNK)]
    seed_bytes=[len(s.encode()) for s in seeds]
    expected_initial=bag(rows)
    edits=[];warm_sha=None;targets=set()
    for j in range(WARM+TIMED):
        # Unique even subjects; their replacement object is the permanently
        # present odd subject's object, so every term is already interned.
        target=2*((31*j)% (ROWS//2))
        assert target not in targets
        targets.add(target)
        before=triple(lane,target)
        after=before[:2]+(iri(lane,"o",target+1),)
        assert before in rows and after not in rows and triple(lane,target+1) in rows
        request=edit(before,after)
        rows.remove(before);rows.add(after)
        edits.append({'index':j,'target':target,'prior_revision':ROWS//CHUNK+j,
                      'new_revision':ROWS//CHUNK+j+1,'inserted':1,'deleted':1,
                      'request_bytes':len(request.encode()),'request_sha256':digest(request.encode())})
        if j==WARM-1:warm_sha=bag(rows)
    total_bytes=sum(seed_bytes)+sum(e['request_bytes'] for e in edits)
    assert total_bytes<=plan['per_lane_limits']['committed_input_bytes'] and warm_sha
    plan['fixture'][str(lane)]={'seed_bytes':seed_bytes,'seed_request_sha256':[digest(v.encode()) for v in seeds],
        'initial_rdf_sha256':expected_initial,'warm_rdf_sha256':warm_sha,'final_rdf_sha256':bag(rows),
        'initial_revision':ROWS//CHUNK,'warm_revision':ROWS//CHUNK+WARM,
        'final_revision':ROWS//CHUNK+WARM+TIMED,'all_changed_input_bytes':total_bytes,
        'edits':edits}
for workers,lanes in plan['workers'].items():
    assert len(lanes)==int(workers) and sorted(v for group in lanes for v in group)==list(range(LANES))
assert len({i['all_changed_input_bytes'] for i in plan['fixture'].values()})==1
out=Path(__file__).with_name("fixture.json")
out.write_text(json.dumps(plan,sort_keys=True,indent=2)+"\n")
print('fixture SHA',digest(out.read_bytes()))
for lane,m in plan['fixture'].items(): print('lane',lane,'revs',m['initial_revision'],m['warm_revision'],m['final_revision'],'bytes',m['all_changed_input_bytes'],'initial',m['initial_rdf_sha256'],'warm',m['warm_rdf_sha256'],'final',m['final_rdf_sha256'])
print('total committed input bytes',sum(x['all_changed_input_bytes'] for x in plan['fixture'].values()))
