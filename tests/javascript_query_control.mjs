import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator,TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_OPERATOR,readerToken=process.env.TB_SYNTHETIC_READ;
const match=(code,status)=>e=>e instanceof TripleBitReadError&&e.code===code&&e.status===status;
const operator=new TripleBitOperator({port:Number(port),token});
const unauthorized=new TripleBitOperator({port:Number(port),token:readerToken});
await assert.rejects(unauthorized.listQueries(),match('http_status',403));
await assert.rejects(unauthorized.cancelQuery('pending'),match('http_status',403));
const queries=await operator.listQueries();
assert.deepEqual(queries.map(({id,state})=>[id,state]),[['long','running'],['pending','queued']]);
assert(Object.isFrozen(queries)&&queries.every(q=>Object.isFrozen(q)&&q.elapsedMs>=0n));
await operator.cancelQuery('pending');
await operator.cancelQuery('long');
for (const invalid of ['','a'.repeat(65),'a\n','../a','a/b','a?b',123]) {
  await assert.rejects(operator.cancelQuery(invalid),TypeError);
}

let status=200,media='application/json',api='1',body='{"queries":[{"id":"a","state":"queued","elapsed_ms":18446744073709551615},{"id":"b","state":"cancelling","elapsed_ms":0}]}';
let expected='GET';
const fake=createServer((req,res)=>{
  assert.equal(req.method,expected);
  assert.equal(req.url,expected==='GET'?'/v1/queries':'/v1/queries/a');
  assert.equal(req.headers.authorization,'Bearer '+token);
  assert.equal(req.headers['cache-control'],'no-cache');
  res.writeHead(status,{'Content-Type':media,'X-TripleBit-API-Version':api});res.end(body);
});
await new Promise(resolve=>fake.listen(0,'127.0.0.1',resolve));
try {
  const client=new TripleBitOperator({port:fake.address().port,token});
  const good=body;
  assert.deepEqual(await client.listQueries(),[{id:'a',state:'queued',elapsedMs:18446744073709551615n},{id:'b',state:'cancelling',elapsedMs:0n}]);
  for(const bad of [good.replace('18446744073709551615','18446744073709551616'),
      good.replace('18446744073709551615','1.0'),good.replace('18446744073709551615','-1'),
      good.replace('18446744073709551615','true'),good.replace('queued','unknown'),
      good.replace('"id":"a"','"id":"a/b"'),good.replace('"id":"a"','"id":"b"'),
      good.replace('"id":"b"','"id":"0"'),good.replace('"state":"queued"','"state":"queued","st\\u0061te":"running"'),
      good.replace('"elapsed_ms":0','"elapsed_ms":0,"text":"secret"'),null,'{}']) {
    body=bad===null?'null':bad;await assert.rejects(client.listQueries(),match('response_format',200));
  }
  status=404;body='{"code":"not_found"}';await assert.rejects(client.listQueries(),match('http_status',404));
  expected='DELETE';status=204;body='';await client.cancelQuery('a');
  status=404;body='{"code":"unknown_query","message":"gone"}';await assert.rejects(client.cancelQuery('a'),match('unknown_query',404));
  body='{"code":"not_found"}';await assert.rejects(client.cancelQuery('a'),match('http_status',404));
  body='{"code":"not_found","code":"unknown_query"}';await assert.rejects(client.cancelQuery('a'),match('response_format',404));
  status=204;api='2';body='';await assert.rejects(client.cancelQuery('a'),match('version_mismatch',204));
  api='1';status=307;await assert.rejects(client.cancelQuery('a'),match('http_status',307));
} finally { await new Promise(resolve=>fake.close(resolve)); }
console.log('Node operator active query listing and cancellation: actual queue and running read, strict wire validation');
