import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port,version,stale,iri,state] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_OPERATOR;
const operator = new TripleBitOperator({port:Number(port),token,timeoutMs:15000});
const code=(value,status)=>e=>e instanceof TripleBitReadError&&e.code===value&&e.status===status;
if (state==='disabled') {
  await assert.rejects(operator.verifyDataset({version}),code('not_found',404));
  assert.deepEqual(await operator.graphInfo({version}),{graph:null,version,triples:0n,walSegments:0n});
  const good='{"status":"verified","scope":"dataset","version":"1-2","graphs":18446744073709551615}';
  let body=good,status=200,api='1',media='application/json',calls=0;
  let verifyTarget='/v1/maintenance/verify?version=1-2';
  const fixture=createServer((req,res)=>{
    calls++;
    assert.equal(req.method,'GET');
    assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers['cache-control'],'no-cache');
    assert.equal(req.headers['x-triplebit-query-id'],'verify-A');
    assert.equal(req.url,verifyTarget);
    res.writeHead(status,{'Content-Type':media,'X-TripleBit-API-Version':api});res.end(body);
  });
  await new Promise(r=>fixture.listen(0,'127.0.0.1',r));
  try {
    const local=new TripleBitOperator({port:fixture.address().port,token});
    const verify=()=>local.verifyDataset({version:'1-2',queryId:'verify-A'});
    const receipt=await verify();assert(Object.isFrozen(receipt));
    assert.deepEqual(receipt,{scope:'dataset',version:'1-2',graphs:18446744073709551615n});
    for(const bad of [{},{version:'bad'},{version:'1-2',graph:null},{version:'1-2',graph:'relative'},
      {version:'1-2',queryId:'x/y'},{version:'1-2',queryId:'a'.repeat(65)},{version:'1-2',extra:1},
      Object.create({version:'1-2'})]) await assert.rejects(local.verifyDataset(bad),TypeError);
    assert.equal(calls,1);
    for(const bad of [good.replace('18446744073709551615','18446744073709551616'),good.replace('18446744073709551615','0'),
      good.replace('18446744073709551615','1.0'),good.replace('18446744073709551615','true'),
      good.replace('"graphs":','"graphs":1,"graphs":'),good.replace('"version":"1-2"','"version":"1-3"'),
      good.replace('"graphs":18446744073709551615','"graph":null'),good.replace('verified','ready')]){
      body=bad;await assert.rejects(verify(),code('response_format',200));
    }
    for(const [http,error] of [[409,'stale_dataset'],[409,'query_cancelled'],[409,'duplicate_query'],[422,'memory_budget'],
      [500,'verification_failed'],[503,'busy'],[504,'timeout']]){
      status=http; body=JSON.stringify({code:error,message:'private diagnostic'}); 
      await assert.rejects(verify(),e=>code(error,http)(e)&&!e.message.includes('private diagnostic'));
    }
    status=409;body='{"code":"stale_dataset","code":"query_cancelled","message":"private diagnostic"}';
    await assert.rejects(verify(),code('response_format',409));
    status=200;body=good+' '.repeat(8192);await assert.rejects(verify(),code('response_too_large',200));
    body=good;media='text/plain';await assert.rejects(verify(),code('response_format',200));
    media='application/json';api='2';await assert.rejects(verify(),code('version_mismatch',200));
    api='1';status=307;await assert.rejects(verify(),code('http_status',307));
    status=200; api='1'; media='application/json';
    const verifiedCount='{"status":"verified","scope":"single_graph","version":"1-2","graph":null,"triples":18446744073709551615}';
    body=verifiedCount;
    verifyTarget='/v1/maintenance/verify?version=1-2&graph=DEFAULT&with_triple_count=true';
    const verified=()=>local.verifyDataset({version:'1-2',graph:'DEFAULT',withTripleCount:true,queryId:'verify-A'});
    const proof=await verified();assert(Object.isFrozen(proof));
    assert.deepEqual(proof,{scope:'single_graph',version:'1-2',graph:null,triples:18446744073709551615n});
    body=verifiedCount.replace('18446744073709551615','0');
    assert.equal((await verified()).triples,0n);
    for(const bad of [verifiedCount.replace('18446744073709551615','18446744073709551616'),
      verifiedCount.replace('18446744073709551615','-1'),verifiedCount.replace('18446744073709551615','1.0'),
      verifiedCount.replace('18446744073709551615','true'),verifiedCount.replace('18446744073709551615','null'),
      verifiedCount.replace('"triples":','"triples":0,"triples":'),verifiedCount.replace('1-2','1-3'),
      verifiedCount.replace(',"triples":18446744073709551615',''),verifiedCount.slice(0,-1)+',"extra":0}']){
      body=bad;await assert.rejects(verified(),code('response_format',200));
    }
    const before=calls;
    for(const options of [{version:'1-2',withTripleCount:true},{version:'1-2',graph:'DEFAULT',withTripleCount:'true'},
      {version:'1-2',graph:'DEFAULT',withTripleCount:null},{version:'1-2',graph:'DEFAULT',withTripleCount:undefined}])
      await assert.rejects(local.verifyDataset(options),TypeError);
    assert.equal(calls,before);
    body=verifiedCount.replace('"graph":null','"graph":"urn:x%2F+"');
    verifyTarget='/v1/maintenance/verify?version=1-2&graph=urn%3Ax%252F%2B&with_triple_count=true';
    assert.equal((await local.verifyDataset({version:'1-2',graph:'urn:x%2F+',queryId:'verify-A',withTripleCount:true})).triples,18446744073709551615n);
    verifyTarget='/v1/maintenance/verify?version=1-2&graph=DEFAULT';
    body=verifiedCount;
    const old=()=>local.verifyDataset({version:'1-2',graph:'DEFAULT',queryId:'verify-A',withTripleCount:false});
    await assert.rejects(old(),code('response_format',200));
    body=verifiedCount.replace(',"triples":18446744073709551615','');
    assert.deepEqual(await old(),{scope:'single_graph',version:'1-2',graph:null});

  } finally { await new Promise(r=>fixture.close(r)); }
  const goodInfo='{"scope":"single_graph","graph":null,"version":"1-2","triples":9007199254740993,"wal_segments":18446744073709551615}';
  body=goodInfo;status=200;api='1';media='application/json';calls=0;
  let target='/v1/maintenance/info?graph=DEFAULT&version=1-2';
  const countFixture=createServer((req,res)=>{
    calls++;
    assert.equal(req.method,'GET');
    assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers['cache-control'],'no-cache');
    assert.equal(req.headers['x-triplebit-query-id'],'info-A');
    assert.equal(req.url,target);
    res.writeHead(status,{'Content-Type':media,'X-TripleBit-API-Version':api,Location:'/forbidden'});res.end(body);
  });
  await new Promise(r=>countFixture.listen(0,'127.0.0.1',r));
  try {
    const local=new TripleBitOperator({port:countFixture.address().port,token});
    const count=()=>local.graphInfo({version:'1-2',queryId:'info-A'});
    const receipt=await count();assert(Object.isFrozen(receipt));
    assert.deepEqual(receipt,{graph:null,version:'1-2',triples:9007199254740993n,walSegments:18446744073709551615n});
    for(const bad of [{},{version:'bad'},{version:'1-2',graph:null},{version:'1-2',graph:'relative'},
      {version:'1-2',graph:undefined},{version:'1-2',queryId:'x/y'},{version:'1-2',extra:1},
      Object.create({version:'1-2'})]) await assert.rejects(local.graphInfo(bad),TypeError);
    assert.equal(calls,1);
    for(const bad of [goodInfo.replace('9007199254740993','18446744073709551616'),
      goodInfo.replace('9007199254740993','-1'),goodInfo.replace('9007199254740993','1.0'),
      goodInfo.replace('9007199254740993','true'),goodInfo.replace('"triples":','"triples":1,"triples":'),
      goodInfo.replace('"version":"1-2"','"version":"1-3"'),goodInfo.replace('"graph":null','"graph":"urn:x"'),
      goodInfo.replace('18446744073709551615','18446744073709551616'),goodInfo.replace('18446744073709551615','false'),
      goodInfo.replace('single_graph','dataset'),goodInfo+'{}',goodInfo.slice(0,-1)+',"extra":1}']){
      body=bad;await assert.rejects(count(),code('response_format',200));
    }
    body=goodInfo.replace('"graph":null','"graph":"urn:x%2F+"').replace('9007199254740993','0');
    target='/v1/maintenance/info?graph=urn%3Ax%252F%2B&version=1-2';
    assert.deepEqual(await local.graphInfo({graph:'urn:x%2F+',version:'1-2',queryId:'info-A'}),
      {graph:'urn:x%2F+',version:'1-2',triples:0n,walSegments:18446744073709551615n});
    target='/v1/maintenance/info?graph=DEFAULT&version=1-2';
    for(const [http,error] of [[400,'graph_info_parameters'],[401,'unauthenticated'],[403,'forbidden'],
      [404,'graph_not_found'],[409,'stale_dataset'],[409,'query_cancelled'],[409,'duplicate_query'],[422,'memory_budget'],
      [500,'engine_error'],[503,'busy'],[504,'timeout']]){
      status=http; body=JSON.stringify({code:error,message:'private diagnostic'});
      await assert.rejects(count(),e=>code(error,http)(e)&&!e.message.includes('private diagnostic'));
    }
    status=409;body='{"code":"stale_dataset","code":"query_cancelled","message":"private diagnostic"}';
    await assert.rejects(count(),code('response_format',409));
    status=200;body=goodInfo+' '.repeat(8192);await assert.rejects(count(),code('response_too_large',200));
    body=goodInfo;media='text/plain';await assert.rejects(count(),code('response_format',200));
    media='application/json';api='2';await assert.rejects(count(),code('version_mismatch',200));
    api='1';status=307;const before=calls;await assert.rejects(count(),code('http_status',307));assert.equal(calls,before+1);
  } finally {await new Promise(r=>countFixture.close(r));}
} else if(state==='healthy') {
  assert.deepEqual(await operator.verifyDataset({version}),{scope:'dataset',version,graphs:2n});
  assert.deepEqual(await operator.verifyDataset({version,graph:iri}),{scope:'single_graph',version,graph:iri});
  assert.deepEqual(await operator.verifyDataset({version,graph:'DEFAULT'}),{scope:'single_graph',version,graph:null});
  assert.deepEqual(await operator.verifyDataset({version,graph:iri,withTripleCount:true}),{scope:'single_graph',version,graph:iri,triples:65537n});
  assert.deepEqual(await operator.verifyDataset({version,graph:'DEFAULT',withTripleCount:true}),{scope:'single_graph',version,graph:null,triples:0n});
  await assert.rejects(operator.verifyDataset({version:stale,graph:iri,withTripleCount:true}),code('stale_dataset',409));
  await assert.rejects(operator.verifyDataset({version:stale}),code('stale_dataset',409));
  await assert.rejects(operator.verifyDataset({version,graph:'urn:missing'}),code('graph_not_found',404));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:process.env.TB_SYNTHETIC_READ}).verifyDataset({version}),code('forbidden',403));
  assert.deepEqual(await operator.graphInfo({version,graph:iri}),{graph:iri,version,triples:65537n,walSegments:1n});
  assert.deepEqual(await operator.graphInfo({version}),{graph:null,version,triples:0n,walSegments:0n});
  await assert.rejects(operator.graphInfo({version:stale,graph:iri}),code('stale_dataset',409));
  await assert.rejects(operator.graphInfo({version,graph:'urn:missing'}),code('graph_not_found',404));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:process.env.TB_SYNTHETIC_READ}).graphInfo({version}),code('forbidden',403));
} else if(state==='damaged') {
  await assert.rejects(operator.verifyDataset({version}),code('verification_failed',500));
  await assert.rejects(operator.verifyDataset({version,graph:iri}),code('verification_failed',500));
  await assert.rejects(operator.verifyDataset({version,graph:iri,withTripleCount:true}),code('verification_failed',500));
  assert.equal((await operator.verifyDataset({version,graph:'DEFAULT',withTripleCount:true})).triples,0n);
  assert.deepEqual(await operator.verifyDataset({version,graph:'DEFAULT'}),{scope:'single_graph',version,graph:null});
  await assert.rejects(operator.graphInfo({version,graph:iri}),code('engine_error',500));
  assert.deepEqual(await operator.graphInfo({version}),{graph:null,version,triples:0n,walSegments:0n});
  await assert.rejects(operator.graphInfo({version:stale,graph:iri}),code('stale_dataset',409));
} else if(state==='memory') {
  await assert.rejects(operator.verifyDataset({version}),code('memory_budget',422));
  await assert.rejects(operator.verifyDataset({version,graph:iri,withTripleCount:true}),code('memory_budget',422));
  assert.equal((await operator.verifyDataset({version,graph:'DEFAULT',withTripleCount:true})).triples,0n);
} else if(state==='timeout') {
  await assert.rejects(operator.verifyDataset({version}),code('timeout',504));
  await assert.rejects(operator.graphInfo({version,graph:iri}),code('timeout',504));
} else if(state==='cancel') {
  const pending=assert.rejects(operator.verifyDataset({version,queryId:'verify-node'}),code('query_cancelled',409));
  const deadline=Date.now()+5000;
  try {
    while(!(await operator.listQueries()).some(q=>q.id==='verify-node'&&q.state==='running')){
      assert(Date.now()<deadline);await new Promise(r=>setTimeout(r,10));
    }
    await assert.rejects(operator.verifyDataset({version,graph:'DEFAULT'}),code('busy',503));
    await assert.rejects(operator.graphInfo({version}),code('busy',503));
  } finally {await operator.cancelQuery('verify-node');}
  await pending;
  const count=assert.rejects(operator.graphInfo({version,graph:iri,queryId:'count-node'}),code('query_cancelled',409));
  const until=Date.now()+5000;
  try {
    while(!(await operator.listQueries()).some(q=>q.id==='count-node'&&q.state==='running')){
      assert(Date.now()<until);await new Promise(r=>setTimeout(r,10));
    }
    await assert.rejects(operator.graphInfo({version}),code('busy',503));
  } finally {await operator.cancelQuery('count-node');}
  await count;
} else throw new Error('unknown scenario');
console.log('Node operator integrity verification: '+state);
