import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port,version,stale,state] = process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_OPERATOR;
const operator=new TripleBitOperator({port:Number(port),token});
const code=(value,status)=>e=>e instanceof TripleBitReadError&&e.code===value&&e.status===status;
if(state==='healthy') {
  const actual=await operator.receiptPreflight({version,queryId:'receipt-check'});
  assert(Object.isFrozen(actual));
  assert.equal(actual.version,version);assert.equal(actual.used,3n);assert.equal(actual.limit,1024n);
  assert.equal(actual.remaining,1021n);assert(actual.verifiedPages>0n);assert.equal(actual.permanentReaderLock,true);
  assert.equal(actual.rotationAuthorized,false);
  await assert.rejects(operator.receiptPreflight({version:stale}),code('stale_dataset',409));
  for(const role of ['READ','WRITE']) await assert.rejects(
    new TripleBitOperator({port:Number(port),token:process.env['TB_SYNTHETIC_'+role]}).receiptPreflight({version}),code('forbidden',403));
} else {
  await assert.rejects(operator.receiptPreflight({version}),code('not_found',404));
  const good='{"receipt_usage":{"version":"1-2","used":18446744073709551615,"limit":1024,"remaining":0},"verified_pages":1,"verified_inline":0,"permanent_reader_lock":true,"rotation_authorized":false}';
  let body=good,status=200,media='application/json',api='1',calls=0;
  const fixture=createServer((req,res)=>{
    calls++;assert.equal(req.method,'GET');assert.equal(req.url,'/v1/maintenance/receipt-preflight?version=1-2');
    assert.equal(req.headers.authorization,'Bearer '+token);assert.equal(req.headers['cache-control'],'no-cache');
    assert.equal(req.headers['x-triplebit-query-id'],'preflight-A');
    res.writeHead(status,{'Content-Type':media,'X-TripleBit-API-Version':api,Location:'/redirect'});res.end(body);
  });
  await new Promise(r=>fixture.listen(0,'127.0.0.1',r));
  try {
    const c=new TripleBitOperator({port:fixture.address().port,token});
    const get=()=>c.receiptPreflight({version:'1-2',queryId:'preflight-A'});
    assert.deepEqual(await get(),{version:'1-2',used:18446744073709551615n,limit:1024n,remaining:0n,
      verifiedPages:1n,verifiedInline:0n,permanentReaderLock:true,rotationAuthorized:false});
    for(const bad of [{},{version:'bad'},{version:'1-2',graph:'DEFAULT'},{version:'1-2',queryId:'bad/id'},Object.create({version:'1-2'})])
      await assert.rejects(c.receiptPreflight(bad),TypeError);
    assert.equal(calls,1);
    for(const bad of [good.replace('18446744073709551615','18446744073709551616'),good.replace('18446744073709551615','0'),
      good.replace('"remaining":0','"remaining":1'),good.replace('"limit":1024','"limit":0'),
      good.replace('"rotation_authorized":false','"rotation_authorized":true'),good.replace('"permanent_reader_lock":true','"permanent_reader_lock":1'),
      good.replace('"verified_inline":0','"verified_inline":0.0'),good.replace('"verified_pages":1','"verified_pages":false'),
      good.replace('"verified_pages":1','"verified_pages":1,"verified_pages":2'),
      good.replace('"used":','"u\\u0073ed":0,"used":'),good.replace('"1-2"','"1-3"'),good+'{}',
      good.slice(0,-1)+',"extra":1}']) {body=bad;await assert.rejects(get(),code('response_format',200));}
    for(const [http,error] of [[401,'unauthenticated'],[403,'forbidden'],[404,'not_found'],[409,'stale_dataset'],
      [409,'query_cancelled'],[422,'memory_budget'],[500,'verification_failed'],[503,'busy'],[504,'timeout']]) {
      status=http; body=JSON.stringify({code:error,message:'private text'});await assert.rejects(get(),e=>code(error,http)(e)&&!e.message.includes('private text'));
    }
    status=200;body=good+' '.repeat(8192);await assert.rejects(get(),code('response_too_large',200));
    body=good;media='text/plain';await assert.rejects(get(),code('response_format',200));media='application/json';
    api='2';await assert.rejects(get(),code('version_mismatch',200));api='1';status=307;
    await assert.rejects(get(),code('http_status',307));
  } finally {await new Promise(r=>fixture.close(r));}
}
console.log('Node receipt preflight: '+state);
