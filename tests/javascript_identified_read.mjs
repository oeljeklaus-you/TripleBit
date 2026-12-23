import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitReader,TripleBitOperator,TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port,managedPort]=process.argv.slice(2).map(Number);
const reader=new TripleBitReader({port,timeoutMs:20000});
const operator=new TripleBitOperator({port,token:'a'.repeat(43)});
const match=(code,status)=>e=>e instanceof TripleBitReadError&&e.code===code&&e.status===status;
const slow='SELECT (COUNT(*) AS ?n) { ?s <p> ?x . ?t <p> ?y . ?u <p> ?z }';
const running=reader.select(slow,undefined,{queryId:'node-long'});
const cancelled=assert.rejects(running,match('query_cancelled',409));
for(let tries=0;;tries++){
    if((await operator.listQueries()).some(q=>q.id==='node-long'&&q.state==='running'))break;
    assert(tries<1000);await new Promise(r=>setTimeout(r,10));
}
await assert.rejects(reader.ask('ASK {}',undefined,{queryId:'node-long'}),match('duplicate_query',409));
await operator.cancelQuery('node-long');
await cancelled;
assert.equal(await reader.ask('ASK {}',undefined,{queryId:'node-long'}),true);
assert.deepEqual(await operator.listQueries(),[]);
const managed=new TripleBitReader({port:managedPort});
assert.equal(await managed.ask('ASK { <urn:only> <urn:p> <urn:o> }',{defaultGraphUris:['urn:scope']},{queryId:'scope-A'}),true);
assert.equal(await managed.ask('ASK { <urn:only> <urn:p> <urn:o> }',undefined,{queryId:'scope-B'}),false);
let count=0,status=409,body='{"code":"duplicate_query","message":"synthetic secret"}';
const fake=createServer((req,res)=>{
    count++;assert.equal(req.headers['x-triplebit-query-id'],'fake');
    res.writeHead(status,{'Content-Type':'application/json','X-TripleBit-API-Version':'1'});res.end(body);
});
await new Promise(r=>fake.listen(0,'127.0.0.1',r));
try {
    const f=new TripleBitReader({port:fake.address().port});
    for(const bad of ['', 'x'.repeat(65),'x/y','x\n',null,123]) await assert.rejects(f.ask('ASK {}',undefined,{queryId:bad}),TypeError);
    assert.equal(count,0);
    await assert.rejects(f.ask('ASK {}',undefined,{queryId:'fake'}),e=>match('duplicate_query',409)(e)&&!e.message.includes('synthetic secret'));
    for(const bad of ['{"code":"duplicate_query","code":"query_cancelled","message":"x"}','{"code":"duplicate_query"}','null','{']) {
        body=bad;await assert.rejects(f.ask('ASK {}',undefined,{queryId:'fake'}),match('response_format',409));
    }
    status=504;body='{"code":"timeout","message":"x"}';await assert.rejects(f.ask('ASK {}',undefined,{queryId:'fake'}),match('timeout',504));
}finally{await new Promise(r=>fake.close(r));}
console.log('Node identified SELECT cancellation, duplicate ID, reuse, scoped ASK and invalid wire responses');
