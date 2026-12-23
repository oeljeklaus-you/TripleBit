import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitReceiptMonitor, TripleBitReceiptReader, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [port,version,count,state,previousVersion] = process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_MONITOR, reader=process.env.TB_SYNTHETIC_READ;
const writer=process.env.TB_SYNTHETIC_WRITE;
const match=(value,status)=>error=>error instanceof TripleBitReadError && error.code===value && error.status===status;
const usage={version,used:BigInt(count),limit:1024n,remaining:1024n-BigInt(count)};
for (const auth of [token,writer]) {
  const monitor=new TripleBitReceiptMonitor({port:Number(port),token:auth});
  const result=await monitor.writeReceiptUsage();
  assert.deepEqual(result,usage); assert(Object.isFrozen(result));
  assert.equal(monitor.update,undefined);
  assert.equal(monitor.writeReceipt,undefined);
}
await assert.rejects(new TripleBitReceiptMonitor({port:Number(port),token:reader}).writeReceiptUsage(),match('http_status',403));
const requestId='a'.repeat(32);
const lookup=new TripleBitReceiptReader({port:Number(port),token:writer});
assert.equal(lookup.update,undefined);
assert.equal(await lookup.writeReceipt('b'.repeat(32)),null);
const observed=await lookup.writeReceipt(requestId);
if(state==='empty') assert.equal(observed,null);
else {
  assert.deepEqual(observed,{requestId,previousVersion,committedVersion:version,inserted:1n,deleted:0n});
  assert(Object.isFrozen(observed));
}
for(const auth of [token,reader]) {
  await assert.rejects(new TripleBitReceiptReader({port:Number(port),token:auth}).writeReceipt(requestId),match('http_status',403));
}
await assert.rejects(new TripleBitReceiptReader({port:Number(port),token:'z'.repeat(43)}).writeReceipt(requestId),match('http_status',401));
for(const badId of [undefined,'A'.repeat(32),'a'.repeat(31),'a'.repeat(32)+'\n','../x',32]) {
  await assert.rejects(lookup.writeReceipt(badId),TypeError);
}
if(state==='empty') {
  for(const invalidToken of [undefined,'x','a'.repeat(42)+'\n','a'.repeat(44)]) {
    assert.throws(()=>new TripleBitReceiptMonitor({token:invalidToken}),TypeError);
  }
  let body='{"version":"1-2","used":18446744073709551615,"limit":1024,"remaining":0}';
  let status=200, media='application/json', api='1';
  const fixture=createServer((req,res)=>{
    assert.equal(req.method,'GET'); assert.equal(req.url,'/v1/write-receipts');
    assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers['cache-control'],'no-cache');
    res.writeHead(status,{'Content-Type':media,'X-TripleBit-API-Version':api,'Location':'http://127.0.0.1:1/'});
    res.end(body);
  });
  await new Promise(resolve=>fixture.listen(0,'127.0.0.1',resolve));
  try {
    const client=new TripleBitReceiptMonitor({port:fixture.address().port,token});
    const get=()=>client.writeReceiptUsage();
    const good=body;
    assert.deepEqual(await get(),{version:'1-2',used:18446744073709551615n,limit:1024n,remaining:0n});
    body='{"version":"1-2","used":0,"limit":18446744073709551615,"remaining":18446744073709551615}';
    assert.deepEqual(await get(),{version:'1-2',used:0n,limit:18446744073709551615n,remaining:18446744073709551615n});
    for(const malformed of [good.replace('18446744073709551615','18446744073709551616'),
      good.replace('18446744073709551615','1.0'),good.replace('18446744073709551615','-1'),
      good.replace('18446744073709551615','true'),good.replace('18446744073709551615','"1"'),
      good.replace('"remaining":0','"remaining":1'),good.replace('"limit":1024','"limit":0'),
      good.replace('"version":"1-2"','"version":"bad"'),good.replace('"used":','"u\\u0073ed":0,"used":'),
      good.replace(',"remaining":0',''),good.replace('"remaining":0','"remaining":0,"extra":1')]) {
      body=malformed;await assert.rejects(get(),match('response_format',200));
    }
    body=good+' '.repeat(4096);await assert.rejects(get(),match('response_too_large',200));
    body=good;media='text/plain';await assert.rejects(get(),match('response_format',200));
    media='application/json';api='2';await assert.rejects(get(),match('version_mismatch',200));
    api='1';
    for(const code of [401,403,404,409,503,504,307]) { status=code;await assert.rejects(get(),match('http_status',code)); }
  } finally { await new Promise(resolve=>fixture.close(resolve)); }
}
console.log('Node receipt capacity monitor '+state+': exact unsigned counters, local auth and bounded validation');

if(state==='empty') {
  const good=JSON.stringify({status:'committed',request_id:requestId,previous_version:'1-2',committed_version:'1-3',inserted:'MAX',deleted:0}).replace('"MAX"','18446744073709551615');
  let body=good,status=200,media='application/json',api='1';
  const fixture=createServer((req,res)=>{
    assert.equal(req.method,'GET');assert.equal(req.url,'/v1/write-receipts/'+requestId);
    assert.equal(req.headers.authorization,'Bearer '+writer);
    assert.equal(req.headers['cache-control'],'no-cache');
    res.writeHead(status,{'Content-Type':media,'X-TripleBit-API-Version':api,'Location':'http://127.0.0.1:1/'});
    res.end(body);
  });
  await new Promise(resolve=>fixture.listen(0,'127.0.0.1',resolve));
  try {
    const c=new TripleBitReceiptReader({port:fixture.address().port,token:writer});
    const get=()=>c.writeReceipt(requestId);
    assert.deepEqual(await get(),{requestId,previousVersion:'1-2',committedVersion:'1-3',inserted:18446744073709551615n,deleted:0n});
    for(const bad of ['null','{}',good.replace(requestId,'b'.repeat(32)),good.replace('1-3','1-2'),
      good.replace('1-3','invalid'),good.replace('committed"','unobserved"'),
      good.replace('18446744073709551615','18446744073709551616'),good.replace('18446744073709551615','1.0'),
      good.replace('18446744073709551615','"1"'),good.replace('18446744073709551615','true'),
      good.replace('"deleted":0','"deleted":-1'),good.replace(',"deleted":0',''),
      good.replace('"deleted":0','"deleted":0,"delet\u0065d":0'),
      good.replace('"deleted":0','"deleted":0,"extra":1')]) {
      body=bad;await assert.rejects(get(),match('response_format',200));
    }
    body=good+' '.repeat(4096);await assert.rejects(get(),match('response_too_large',200));
    body=good;media='text/plain';await assert.rejects(get(),match('response_format',200));
    media='application/json';api='2';await assert.rejects(get(),match('version_mismatch',200));api='1';
    status=404;body=JSON.stringify({code:'receipt_not_observed',message:'Not observed'});assert.equal(await get(),null);
    body='{"code":"not_found"}';await assert.rejects(get(),match('http_status',404));
    body='{"code":"not_found","code":"receipt_not_observed"}';await assert.rejects(get(),match('response_format',404));
    body='null';await assert.rejects(get(),match('http_status',404));
    for(const code of [401,403,409,503,504,307]) {status=code;await assert.rejects(get(),match('http_status',code));}
  } finally { await new Promise(resolve=>fixture.close(resolve)); }
}
console.log('Node individual recorded receipt '+state+': authorized read only, exact identity and versions');
