"""Bounded synthetic native functionality for exact adaptive tail branch. Not a timing test."""
import argparse,collections,hashlib,importlib.util,json,pathlib,sys,tempfile,subprocess,os,re
sys.dont_write_bytecode=True
HERE=pathlib.Path(__file__).resolve().parent
PRIOR=HERE.parent/'private_adaptive_posting'
sys.path.insert(0,str(PRIOR))
from protocol import Session
from adaptive_protocol import fixture,insert,bag
def need(x,m):
    if not x:raise RuntimeError(m)
def digest(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('--lane',choices=('discriminator','mitigation'),required=True);p.add_argument('--mode',choices=('off','on'),required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    binary=a.binary.resolve(strict=True);need(not a.output.exists(),'fresh receipt destination')
    rows=fixture(512,512,0,False)
    expected=collections.Counter((p,) for s,p,o in rows if (s,o)==('<urn:s>','<urn:o>'))
    need(len(rows)==len(set(rows))==3158 and sum(expected.values())==256,'exact original graph/target cardinality')
    need(digest(insert(rows).encode())=='20323529d5a9c8aa6b67f841e4cd5fbca3f74c93d18d9d68fb086d776a34a2b6','original source-order DATA hash')
    def rdf_digest(rs):return digest('\n'.join('\t'.join(r) for r in sorted(rs)).encode())
    need(rdf_digest(rows)=='73715cb2820eec4873d6190d31e57f6bfec7343e44144319b3884c70c1f7a972','exact full RDF pin')
    need(rdf_digest(expected.elements())=='07f7edf4b27477824210bb8184d240d6df668313b623926279aa6605644f37a5','exact projected RDF pin')
    q='SELECT ?p WHERE { <urn:s> ?p <urn:o> }'
    need(digest(q.encode())=='057b907394c2bb8ee95092aab3137a618b863338bc42eb5b7bdbcff3e78c4899','query bytes')
    batches=[rows[i:i+128] for i in range(0,len(rows),128)]
    need(len(batches)==25 and sum(map(len,batches))==len(rows),'exact seed schedule')
    trace=a.lane=='discriminator';model=None
    if trace:
        sp=importlib.util.spec_from_file_location('trace_receipt_model',HERE/'trace-receipt-model.py')
        model=importlib.util.module_from_spec(sp);sp.loader.exec_module(model);model.selftest()
    receipts=[];q_hashes=[];seed_receipts=[];neg=0
    with tempfile.TemporaryDirectory(prefix='adaptive-tail-functional-') as d:
        root=pathlib.Path(d)
        need(trace,'this repair is trace-only')
        fatal_zero=[]
        for kind in ('Q','U'):
            cwd=root/('fatal-zero-'+kind);cwd.mkdir()
            proc=subprocess.run([str(binary),'memory-session','--address-space-mib','128','--timeout-ms','5000'],
                input=(kind+' 0\n').encode(),capture_output=True,timeout=8,cwd=cwd,env={**os.environ,'TMPDIR':str(cwd)})
            need(proc.returncode!=0 and re.fullmatch(rb'READY volatile-v1 [0-9a-f]{32} 134217728\n',proc.stdout)
                and b'invalid memory-session request size' in proc.stderr and not list(cwd.iterdir()),
                'Q/U zero-size frame must remain fatal even in trace build')
            cwd.rmdir()
            fatal_zero.append({'kind':kind,'fatal':True,'request_size_diagnostic':True})
        with Session(binary,root/'session') as s:
            def bad_t(body=''):
                nonlocal neg
                payload=s.send('T',body,s.version,ok=False,error='no successful previous Q trace or nonempty T body')
                need(payload==b'no successful previous Q trace or nonempty T body','exact T refusal');neg+=1
            if trace:bad_t()
            for i,chunk in enumerate(batches,1):
                request=insert(chunk);n=len(request.encode())
                # Known parser workspace 4 MiB, conservative 64*bytes plus
                # one per triple group+template charge and flat ASCII terms.
                charge=64*n+4096*(4*len(chunk)+14)+8*sum(len(s)+len(p) for s,p,o in chunk)
                need(0<n<=8192 and charge<=4*1024**2 and len(chunk)<=128,'bounded original seed request')
                s.update(request,i,len(chunk),0)
                seed_receipts.append({'version':i,'rows':len(chunk),'sha256':digest(request.encode()),'bytes':n})
            v=25;need(s.version==v,'final seed revision')
            if trace:bad_t()
            s.exact(set(rows),v);seq=1
            def projected():
                nonlocal seq
                r=s.send('Q',q,v,media='text/tab-separated-values');seq+=1
                need(len(r)==3587 and bag(r,('p',))==expected,'exact same projection bag and bytes')
                q_hashes.append(digest(r));return r
            def receipt():
                t=s.send('T','',v,media='application/json')
                need(len(t)<=16384,'bounded one-shot diagnostic receipt')
                m=json.loads(t);proof=model.verify_receipt(m,seq,v,a.mode,False)
                # Preserve actual observed counters even if source-order model
                # fails, to make an unambiguous path-attribution HOLD.
                print(json.dumps({'trace_sequence':seq,'profile':m['profile'],'describe':m['describe'],'non_describe':m['non_describe'],'model_match':proof['source_order_model_match']},sort_keys=True),flush=True)
                need(proof['wall_attribution_available'] and proof['cpu_attribution_available'],'native source-phase clock unavailable')
                need(proof['source_order_model_match'],'unexpected actual posting work vs pinned source-order model')
                if receipts:need(proof['profile_probe']==receipts[0]['verified']['profile_probe'],'same exact actual scan receipts')
                receipts.append({'record':m,'verified':proof})
            if trace:
                projected();receipt();bad_t()
                projected();bad_t('bad');bad_t()
                projected();s.update(insert([rows[0]]),v,0,0);bad_t()
                projected();s.send('Q','SELECT ?s WHERE { GRAPH <urn:g> { ?s <urn:p> ?o } }',v,ok=False,error='memory-session supports default-graph SELECT and ASK');bad_t()
                projected();receipt();bad_t()
            else:
                for _ in range(5):projected()
            s.exact(set(rows),v)
            need(s.version==v and len(q_hashes)==5 and len(set(q_hashes))==1,'exact final state and stable result')
    if trace:need(len(receipts)==2 and neg==8,'exact T receipt/refusal inventory')
    out={'lane':a.lane,'mode':a.mode,'normalized':{'graph_rows':3158,'seed_receipts':seed_receipts,'version':25,'query':q,
        'result_bag_sha256':rdf_digest(expected.elements()),'full_rdf_sha256':rdf_digest(rows),'projected_q_sha256':q_hashes,'projected_rows':256,
        'projected_bytes':3587,'fatal_zero_frames':fatal_zero,'trace_refusals':neg,'trace_profile_probe':receipts[0]['verified']['profile_probe'] if receipts else None},
        'trace_receipts':receipts,'performance_benchmark_executed':False}
    with a.output.open('x') as f:json.dump(out,f,sort_keys=True,indent=2);f.write('\n')
    print('PASS exact bounded seeded RDF/SELECT functionality, private T receipts if enabled; no timing claim',flush=True)
if __name__=='__main__':main()
