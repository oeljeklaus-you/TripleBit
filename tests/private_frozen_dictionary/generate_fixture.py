"""Deterministic private novel-ID qualification fixture; no native execution."""
from hashlib import sha256
from pathlib import Path
import json
LANES=4;ROWS=8192;CHUNK=512;WARM=16;RETAINED=256;MEASURED=64
def digest(b):return sha256(b).hexdigest()
def iri(lane,kind,index):return f'<urn:w0:l{lane}:{kind}{index:05d}>'
def triple(lane,index):return iri(lane,'s',index),f'<urn:w0:l{lane}:p00>',iri(lane,'o',index)
def bag(rows):
    assert len(rows)==ROWS
    return digest('\n'.join('\t'.join(x) for x in sorted(rows)).encode())
def body(rows):return 'INSERT DATA { '+' '.join(' '.join(x)+' .' for x in rows)+' }'
def edit(before,after):return 'DELETE DATA { '+' '.join(before)+' . }; INSERT DATA { '+' '.join(after)+' . }'
plan={'kind':'w0-frozen-dictionary-novel256-fixture-v1','layout':{'lanes':4,'rows_per_lane':8192,'seed_chunk':512,'seed_requests_per_lane':16},
      'per_lane_limits':{'readers':2,'generations':2,'graph_triples':8192,'committed_input_bytes':1024*1024},
      'warm_updates_per_lane':WARM,'warm_updates_total':LANES*WARM,'warm_class':'EXISTING0',
      'retained_timed_requests_per_lane':RETAINED,'timed_updates_per_lane':MEASURED,'timed_updates_total':LANES*MEASURED,
      'timed_class':'NOVEL1','worker_count':4,'scope':'4 independent volatile lanes; exact shared warm state then one distinct new IRI per measured request; no same-graph or production claim','fixture':{}}
for l in range(LANES):
    rows={triple(l,i) for i in range(ROWS)}
    lexical={term for row in rows for term in row};assert len(lexical)==16385
    seeds=[body([triple(l,j) for j in range(i,i+CHUNK)]) for i in range(0,ROWS,CHUNK)]
    initial=bag(rows);targets=set();edits=[];warm_sha=measured_sha=None
    for j in range(WARM+RETAINED):
        target=2*((31*j)%4096);assert target not in targets;targets.add(target)
        before=triple(l,target);kind='o' if j<WARM else 'n';index=target+1 if j<WARM else target
        after=before[:2]+(iri(l,kind,index),)
        novel={x for x in after if x not in lexical}
        assert before in rows and after not in rows and len(novel)==int(j>=WARM)
        if j<WARM:assert triple(l,target+1) in rows
        request=edit(before,after);rows.remove(before);rows.add(after);lexical.update(after)
        edits.append({'index':j,'target':target,'new_object':after[2],'eligibility':'EXISTING0' if j<WARM else 'NOVEL1',
            'predicted_new_term_count':len(novel),'prior_revision':16+j,'new_revision':17+j,'inserted':1,'deleted':1,
            'request_bytes':len(request.encode()),'request_sha256':digest(request.encode())})
        if j==WARM-1:warm_sha=bag(rows);assert len(lexical)==16385
        if j==WARM+MEASURED-1:measured_sha=bag(rows);assert len(lexical)==16385+MEASURED
    seed_bytes=[len(x.encode()) for x in seeds];total=sum(seed_bytes)+sum(x['request_bytes'] for x in edits);assert total==498160
    hashes=[digest(x.encode()) for x in seeds]+[e['request_sha256'] for e in edits]
    assert len(hashes)==288 and warm_sha and measured_sha
    plan['fixture'][str(l)]={'seed_bytes':seed_bytes,'seed_request_sha256':hashes[:16],
       'initial_rdf_sha256':initial,'warm_rdf_sha256':warm_sha,'measured_rdf_sha256':measured_sha,'retained_final_rdf_sha256':bag(rows),
       'all_changed_input_bytes':total,'request_chain_sha256':digest(''.join(hashes).encode()),
       'initial_revision':16,'warm_revision':32,'measured_revision':96,'expected_dictionary_slots_initial':16386,
       'expected_dictionary_slots_warm':16386,'expected_dictionary_slots_measured':16450,'edits':edits}
out=Path(__file__).with_name('fixture.json');out.write_text(json.dumps(plan,sort_keys=True,indent=2)+'\n')
print('fixture SHA',digest(out.read_bytes()))
for lane,e in plan['fixture'].items():print(lane,e['initial_rdf_sha256'],e['warm_rdf_sha256'],e['measured_rdf_sha256'],e['request_chain_sha256'])
