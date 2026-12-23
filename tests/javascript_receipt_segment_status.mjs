import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator,TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port,version,stale,segment,state]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_OPERATOR;
const op=new TripleBitOperator({port:Number(port),token});
const error=(code,status)=>e=>e instanceof TripleBitReadError&&e.code===code&&e.status===status;
if(state==='healthy'){
  const actual=await op.receiptSegmentStatus({version,queryId:'segment-status-node'});
  assert.deepEqual(actual,{version,used:1n,limit:1024n,remaining:1023n,segmentIds:[segment],
    segmentsUsed:1n,segmentsLimit:64n,segmentsRemaining:63n,archivedReceipts:2n,entriesPerSegmentLimit:4096n});
  assert(Object.isFrozen(actual)&&Object.isFrozen(actual.segmentIds));
  await assert.rejects(op.receiptSegmentStatus({version:stale}),error('stale_dataset',409));
  for(const r of ['READ','WRITE','RECEIPT_MONITOR'])await assert.rejects(new TripleBitOperator({
    port:Number(port),token:process.env['TB_SYNTHETIC_'+r]}).receiptSegmentStatus({version}),error('forbidden',403));
}else if(state==='damaged'){
  await assert.rejects(op.receiptSegmentStatus({version}),error('verification_failed',500));
}else{
  await assert.rejects(op.receiptSegmentStatus({version}),error('not_found',404));
  const id='a'.repeat(64);
  const good=JSON.stringify({receipt_usage:{version:'1-3',used:'MAX',limit:1024,remaining:0},
    segment_ids:[id],cold_usage:{segments_used:1,segments_limit:64,segments_remaining:63,
      archived_receipts:2,entries_per_segment_limit:4096}}).replace('"MAX"','18446744073709551615');
  let body=good,status=200,calls=0;
  const mock=createServer((req,res)=>{
    calls++;assert.equal(req.method,'GET');assert.equal(req.url,'/v1/maintenance/receipt-segment-status?version=1-3');
    assert.equal(req.headers.authorization,'Bearer '+token);assert.equal(req.headers['x-triplebit-query-id'],'segment-check');
    res.writeHead(status,{'Content-Type':'application/json','X-TripleBit-API-Version':'1'});res.end(body);
  });
  await new Promise(r=>mock.listen(0,'127.0.0.1',r));
  try{
    const c=new TripleBitOperator({port:mock.address().port,token});
    const get=()=>c.receiptSegmentStatus({version:'1-3',queryId:'segment-check'});
    const result=await get();assert.equal(result.used,18446744073709551615n);assert(Object.isFrozen(result.segmentIds));
    for(const bad of [{},{version:'bad'},{version:'1-3',queryId:'bad/id'},{version:'1-3',graph:'DEFAULT'}])
      await assert.rejects(c.receiptSegmentStatus(bad),TypeError);
    assert.equal(calls,1);
    for(const bad of [good.replace('1-3','1-4'),good.replace('18446744073709551615','18446744073709551616'),
      good.replace('"remaining":0','"remaining":1'),good.replace(id,id+'\\n'),
      good.replace('"'+id+'"','"'+id+'","'+id+'"'),good.replace('"segments_remaining":63','"segments_remaining":64'),
      good.replace('"archived_receipts":2','"archived_receipts":4097'),good.replace('"archived_receipts":2','"archived_receipts":0'),
      good.replace('"archived_receipts":2','"archived_receipts":2,"archived_receipts":2'),
      good.replace('"archived_receipts":2','"archived_receipts":true'),good+'{}']){
      body=bad;await assert.rejects(get(),error('response_format',200));
    }
    body=good+' '.repeat(8192);await assert.rejects(get(),error('response_too_large',200));
    for(const [http,code] of [[401,'unauthenticated'],[403,'forbidden'],[404,'not_found'],[409,'stale_dataset'],
       [409,'query_cancelled'],[422,'memory_budget'],[500,'verification_failed'],[503,'busy'],[504,'timeout']]){
      status=http;body=JSON.stringify({code,message:'private diagnostic'});
      await assert.rejects(get(),e=>error(code,http)(e)&&!e.message.includes('private diagnostic'));
    }
  }finally{await new Promise(r=>mock.close(r));}
}
console.log('Node receipt segment status: '+state);
