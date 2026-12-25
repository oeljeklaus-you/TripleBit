import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createServer} from 'node:https';
import {inspect} from 'node:util';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [mode, portText, caPath, version='1-2', stale='2-3', keyPath]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_OPERATOR;
const options={port:Number(portText),token,tls:true,timeoutMs:5000,
  ...(caPath==='-'?{}:{ca:readFileSync(caPath,'utf8')})};
const op=extra=>new TripleBitOperator({...options,...extra});
const denied=(code,status)=>e=>e instanceof TripleBitReadError&&e.code===code&&
  (status===undefined||e.status===status)&&!inspect(e).includes(token);
const rejectedRole=e=>e instanceof TripleBitReadError&&e.status===403&&!inspect(e).includes(token);
const unknown=e=>e instanceof TripleBitReadError&&['transport','timeout','response_format'].includes(e.code)&&!inspect(e).includes(token);
const dataGraph='urn:data', shapesGraph='urn:rules';
if(mode==='managed'){
  const operator=op();
  for(const invalid of [{tls:false,ca:'PEM'},{tls:'yes'},{host:'example.invalid'},{rejectUnauthorized:false},
      {token:undefined},{ca:12}])assert.throws(()=>op(invalid),TypeError);
  assert(!inspect(operator).includes(token));
  assert.equal(typeof operator.update,'undefined');
  assert.equal(typeof operator.checkpoint,'undefined');
  assert.equal(typeof operator.execute,'undefined');
  const ready=await operator.datasetReadiness();
  assert.equal(ready.ready,true);assert.equal(ready.version,null);
  assert.equal(ready.graphs,4n);
  const wal=await operator.walInventory({limit:2});
  assert.equal(wal.version,version);assert.equal(wal.graphs.length,2);
  const next=await operator.walInventory({limit:2,cursor:wal.nextCursor});
  assert.equal(next.version,version);assert.equal(next.graphs.length,2);
  const info=await operator.graphInfo({version,graph:dataGraph,queryId:'info-tls'});
  assert.equal(info.graph,dataGraph);assert.equal(info.version,version);assert.equal(info.triples,2n);
  assert.equal(info.walSegments,[...wal.graphs,...next.graphs].find(g=>g.graph===dataGraph).walSegments);
  assert.equal((await operator.graphHealth({version,graph:dataGraph})).version,version);
  assert.equal((await operator.checkpointPlan({version})).version,version);
  assert.deepEqual(await operator.verifyDataset({version,queryId:'verify-tls'}),{scope:'dataset',version,graphs:4n});
  const preflight=await operator.receiptPreflight({version,queryId:'receipt-tls'});
  assert.equal(preflight.version,version);assert.equal(preflight.used,1n);assert.equal(preflight.rotationAuthorized,false);
  const segments=await operator.receiptSegmentStatus({version,queryId:'segments-tls'});
  assert.equal(segments.version,version);assert.equal(segments.used,1n);assert.equal(segments.segmentsUsed,0n);
  const active=await operator.activeReceipts({version,limit:1});
  assert.equal(active.usage.version,version);assert.equal(active.usage.used,1n);assert.equal(active.receipts.length,1);
  assert.equal(active.receipts[0].requestId,'1'.padStart(32,'0'));assert.equal(active.nextAfter,null);
  const validated=await operator.validateShacl({version,dataGraph,shapesGraph});
  assert.equal(validated.conforms,true);assert.equal(validated.version,version);assert.deepEqual(validated.results,[]);
  const preview=await operator.previewUpdate('INSERT DATA { GRAPH <urn:data> { <urn:extra> <urn:p> <urn:o> } }',{version});
  assert.equal(preview.status,'preview');assert.equal(preview.stagedInserted,1n);assert.equal(preview.version,version);
  const membership=await operator.subclassMembership({version,dataGraph,schemaGraph:'urn:schema'});
  assert(membership.pairs.length>0);assert.equal(membership.version,version);
  assert((await operator.explain('SELECT ?s WHERE { ?s <urn:p> ?o }')).trim());
  assert.deepEqual(await operator.listQueries(),[]);
  for(const invoke of [()=>operator.graphInfo({version:stale,graph:dataGraph}),()=>operator.verifyDataset({version:stale}),
      ()=>operator.receiptPreflight({version:stale}),()=>operator.walInventory({cursor:{version:stale,offset:1}}),
      ()=>operator.validateShacl({version:stale,dataGraph,shapesGraph}),()=>operator.previewUpdate('INSERT DATA {}',{version:stale})])
    await assert.rejects(invoke(),denied('stale_dataset',409));
  for(const role of ['READ','WRITE','RECEIPT_MONITOR']){
    const unauthorized=op({token:process.env['TB_SYNTHETIC_'+role]});
    for(const call of [()=>unauthorized.listQueries(),()=>unauthorized.cancelQuery('not-active'),
      ()=>unauthorized.verifyDataset({version}),()=>unauthorized.activeReceipts({version}),
      ()=>unauthorized.walInventory(),()=>unauthorized.previewUpdate('INSERT DATA {}',{version})])
      await assert.rejects(call(),rejectedRole);
  }
  await assert.rejects(operator.cancelQuery('not-active'),denied('unknown_query',404));
} else if(mode==='control'){
  const operator=op();
  const queries=await operator.listQueries();
  assert.deepEqual(queries.map(({id,state})=>[id,state]),[['long','running'],['pending','queued']]);
  assert(Object.isFrozen(queries)&&queries.every(q=>Object.isFrozen(q)&&q.elapsedMs>=0n));
  for(const invalid of ['','a'.repeat(65),'../a','a/b','a?b','a\n',123])
    await assert.rejects(operator.cancelQuery(invalid),TypeError);
  await operator.cancelQuery('pending');
  await assert.rejects(operator.cancelQuery('long'),unknown); // real successful cancellation, ACK deliberately lost
  await assert.rejects(op({token:process.env.TB_SYNTHETIC_READ}).cancelQuery('long'),rejectedRole);
} else if(mode==='scoped'){
  for(const call of [()=>op().listQueries(),()=>op().cancelQuery('would-be-id'),()=>op().verifyDataset({version}),
      ()=>op().walInventory(),()=>op().checkpointPlan({version})])
    await assert.rejects(call(),e=>e instanceof TripleBitReadError&&[403,404].includes(e.status));
} else if(mode==='wrong'||mode==='untrusted'){
  await assert.rejects(op().listQueries(),denied('transport'));
  await assert.rejects(op().cancelQuery('a'),denied('transport'));
} else if(mode==='wire'){
  let spec;
  const seen=[];
  const peer=createServer({cert:readFileSync(caPath),key:readFileSync(keyPath)},(req,res)=>{
    seen.push([req.method,req.url,req.headers.authorization]);
    if(spec===null){req.socket.destroy();return;}
    req.socket.end(spec);
  });
  await new Promise(resolve=>peer.listen(0,'127.0.0.1',resolve));
  try{
    const operator=op({port:peer.address().port});
    const ack=(status,body='',extra=[],omit=[])=>{
      const headers=['X-TripleBit-API-Version: 1','Cache-Control: no-store','Connection: close'];
      if(status!==204)headers.push('Content-Type: application/json','Content-Length: '+Buffer.byteLength(body));
      return Buffer.from(['HTTP/1.1 '+status+' Test',...headers.filter(h=>!omit.some(k=>h.startsWith(k+':'))),
        ...extra,'',''].join('\r\n')+body);
    };
    async function run(value,expected){
      spec=value;const before=seen.length;
      if(expected)await assert.rejects(operator.cancelQuery('a'),expected);else await operator.cancelQuery('a');
      assert.equal(seen.length,before+1);
      assert.deepEqual(seen.at(-1),['DELETE','/v1/queries/a','Bearer '+token]);
    }
    await run(ack(204),null);
    await run(ack(204,'',['Content-Length: 0']),null);
    await run(ack(404,JSON.stringify({code:'unknown_query',message:token})),denied('unknown_query',404));
    await run(null,unknown);
    for(const value of [
      ack(204,'',[],['Cache-Control']),
      ack(204,'',['Cache-Control: no-store']),
      ack(204,'',['Content-Length: 1']),
      ack(204,'',['Content-Length: 0','Content-Length: 0']),
      ack(204,'',['Content-Type: application/json']),
      ack(204,'',['Transfer-Encoding: chunked']),
      ack(204,'',['Content-Encoding: gzip']),
      ack(204,'',['Location: https://127.0.0.1:1/'+token]),
      ack(204,'',['X-TripleBit-API-Version: 1']),
      ack(204,'BAD'),  // unsolicited bytes following a bodyless acknowledgement
      ack(404,'{"code":"unknown_query","code":"unknown_query","message":"gone"}'),
      ack(404,'{"code":"unknown_query"}'),
      ack(404,'{"code":"unknown_query","message":"gone","extra":true}'),
      ack(404,'{"code":"unknown_query","message":"gone"}',[],['Cache-Control']),
    ]) await run(value,unknownOrVersion);
    await run(ack(307,'{}',['Location: https://127.0.0.1:1/'+token]),denied('http_status',307));
    function unknownOrVersion(e){return unknown(e)||denied('version_mismatch',204)(e);}
  }finally{
    peer.closeAllConnections();
    await new Promise(resolve=>peer.close(resolve));
  }
} else throw Error('unknown operator HTTPS fixture mode');
console.log('Node verified TLS operator '+mode+' PASS');
