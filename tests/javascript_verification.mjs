import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port,version,stale,iri,state] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_OPERATOR;
const operator = new TripleBitOperator({port:Number(port),token,timeoutMs:15000});
const code=(value,status)=>e=>e instanceof TripleBitReadError&&e.code===value&&e.status===status;
if (state==='disabled') {
  await assert.rejects(operator.verifyDataset({version}),code('not_found',404));
  const good='{"status":"verified","scope":"dataset","version":"1-2","graphs":18446744073709551615}';
  let body=good,status=200,api='1',media='application/json',calls=0;
  const fixture=createServer((req,res)=>{
    calls++;
    assert.equal(req.method,'GET');
    assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers['cache-control'],'no-cache');
    assert.equal(req.headers['x-triplebit-query-id'],'verify-A');
    assert.equal(req.url,'/v1/maintenance/verify?version=1-2');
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
  } finally { await new Promise(r=>fixture.close(r)); }
} else if(state==='healthy') {
  assert.deepEqual(await operator.verifyDataset({version}),{scope:'dataset',version,graphs:2n});
  assert.deepEqual(await operator.verifyDataset({version,graph:iri}),{scope:'single_graph',version,graph:iri});
  assert.deepEqual(await operator.verifyDataset({version,graph:'DEFAULT'}),{scope:'single_graph',version,graph:null});
  await assert.rejects(operator.verifyDataset({version:stale}),code('stale_dataset',409));
  await assert.rejects(operator.verifyDataset({version,graph:'urn:missing'}),code('graph_not_found',404));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:process.env.TB_SYNTHETIC_READ}).verifyDataset({version}),code('forbidden',403));
} else if(state==='damaged') {
  await assert.rejects(operator.verifyDataset({version}),code('verification_failed',500));
  await assert.rejects(operator.verifyDataset({version,graph:iri}),code('verification_failed',500));
  assert.deepEqual(await operator.verifyDataset({version,graph:'DEFAULT'}),{scope:'single_graph',version,graph:null});
} else if(state==='memory') {
  await assert.rejects(operator.verifyDataset({version}),code('memory_budget',422));
} else if(state==='timeout') {
  await assert.rejects(operator.verifyDataset({version}),code('timeout',504));
} else if(state==='cancel') {
  const pending=assert.rejects(operator.verifyDataset({version,queryId:'verify-node'}),code('query_cancelled',409));
  const deadline=Date.now()+5000;
  try {
    while(!(await operator.listQueries()).some(q=>q.id==='verify-node'&&q.state==='running')){
      assert(Date.now()<deadline);await new Promise(r=>setTimeout(r,10));
    }
    await assert.rejects(operator.verifyDataset({version,graph:'DEFAULT'}),code('busy',503));
  } finally {await operator.cancelQuery('verify-node');}
  await pending;
} else throw new Error('unknown scenario');
console.log('Node operator integrity verification: '+state);
