import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator,TripleBitReceiptReader,TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port,version,stale,state]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_OPERATOR;
const op=new TripleBitOperator({port:Number(port),token});
const error=(code,status)=>e=>e instanceof TripleBitReadError&&e.code===code&&e.status===status;
if(state==='active') {
  const first=await op.activeReceipts({limit:2,version});
  assert.equal(first.usage.version,version);assert.equal(first.usage.used,3n);
  assert.equal(first.receipts.length,2);assert.equal(first.nextAfter,'2'.padStart(32,'0'));
  const last=await op.activeReceipts({limit:2,after:first.nextAfter,version});
  assert.deepEqual(last.usage,first.usage);assert.equal(last.receipts.length,1);assert.equal(last.nextAfter,null);
  const writer=new TripleBitReceiptReader({port:Number(port),token:process.env.TB_SYNTHETIC_WRITE});
  for(const r of [...first.receipts,...last.receipts]) assert.deepEqual(r,await writer.writeReceipt(r.requestId));
  await assert.rejects(op.activeReceipts({limit:2,after:first.nextAfter,version:stale}),error('stale_dataset',409));
  for(const role of ['READ','WRITE','RECEIPT_MONITOR']) await assert.rejects(new TripleBitOperator({
    port:Number(port),token:process.env['TB_SYNTHETIC_'+role]}).activeReceipts(),error('http_status',403));
} else {
  await assert.rejects(op.activeReceipts(),error('http_status',404));
  const id='a'.repeat(32),other='b'.repeat(32);
  const good=JSON.stringify({scope:'active_receipts',receipt_usage:{version:'1-3',used:2,limit:1024,remaining:1022},
    receipts:[{status:'committed',request_id:id,previous_version:'1-1',committed_version:'1-2',inserted:'MAX',deleted:0}],
    next_after:id}).replace('"MAX"','18446744073709551615');
  let body=good,status=200,calls=0;
  const mock=createServer((req,res)=>{
    calls++;assert.equal(req.method,'GET');assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers['cache-control'],'no-cache');
    res.writeHead(status,{'Content-Type':'application/json','X-TripleBit-API-Version':'1'});res.end(body);
  });
  await new Promise(r=>mock.listen(0,'127.0.0.1',r));
  try {
    const client=new TripleBitOperator({port:mock.address().port,token});
    const get=()=>client.activeReceipts({limit:1,version:'1-3'});
    const result=await get();assert.equal(result.receipts[0].inserted,18446744073709551615n);
    assert(Object.isFrozen(result)&&Object.isFrozen(result.receipts)&&Object.isFrozen(result.receipts[0]));
    for(const bad of [{limit:0},{limit:101},{limit:1.5},{after:id},{after:id+'\n',version:'1-3'},
      {version:'bad'},{extra:true},null]) await assert.rejects(client.activeReceipts(bad),TypeError);
    assert.equal(calls,1);
    for(const bad of [good.replace('active_receipts','cold_receipts'),good.replace('1022','1023'),
      good.replace('18446744073709551615','18446744073709551616'),good.replace('"deleted":0','"deleted":0,"deleted":0'),
      good.replace('"deleted":0','"deleted":0,"digest":"secret"'),good.replace('"next_after":"'+id+'"','"next_after":null'),
      good.replace('"next_after":"'+id+'"','"next_after":"'+other+'"'),good.replace('1-3','1-4'),
      good.replace('1-2','1-1'),good+'{}']) {
      body=bad;await assert.rejects(get(),error('response_format',200));
    }
    body=good;await assert.rejects(client.activeReceipts({limit:1,after:id,version:'1-3'}),error('response_format',200));
    body=good+' '.repeat(65536);await assert.rejects(get(),error('response_too_large',200));
    status=409;body='{"code":"stale_dataset","message":"private"}';
    await assert.rejects(get(),error('stale_dataset',409));
    body='{"code":"stale_dataset","code":"stale_dataset","message":"private"}';
    await assert.rejects(get(),error('response_format',409));
  } finally {await new Promise(r=>mock.close(r));}
}
console.log('Node active receipt page: '+state);
