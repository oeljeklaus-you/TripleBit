import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitRecordedWriter, TripleBitReceiptReader, RecordedWriteRejected,
  RecordedWriteOutcomeUnknown} from '../sdk/javascript/client.mjs';

const [mode,portText,version]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_WRITE, readToken=process.env.TB_SYNTHETIC_READ;
const id='a'.repeat(32), lostId='b'.repeat(32);
const scope={requestId:id,expectedVersion:version,dataGraph:'DEFAULT',shapesGraph:'urn:rules'};
const body='INSERT DATA { <urn:focus> <urn:p> <urn:new> }';
const bad='DELETE DATA { <urn:focus> <urn:p> <urn:old> }';
const lostBody='INSERT DATA { <urn:focus> <urn:p> <urn:lost> }';
const writer=new TripleBitRecordedWriter({port:Number(portText),token,timeoutMs:15000});
const reader=new TripleBitReceiptReader({port:Number(portText),token});
const unknown=(requestId,cause)=>e=>e instanceof RecordedWriteOutcomeUnknown&&e.requestId===requestId&&
  e.writeOutcome==='unknown'&&(!cause||e.causeCode===cause)&&!e.message.includes(token);
const rejected=(code,status)=>e=>e instanceof RecordedWriteRejected&&e.code===code&&e.status===status&&e.writeOutcome==='not_committed';

if(mode==='wire') {
  const options={...scope,expectedVersion:'1-2'};
  const good='{"status":"committed","request_id":"'+id+'","previous_version":"1-2","committed_version":"3-4","inserted":18446744073709551615,"deleted":0}';
  const no='{"status":"rejected","request_id":"'+id+'","version":"1-2","data_graph":null,"shapes_graph":"urn:rules","shacl_conforms":false,"results":[{"shape":"<urn:r>","focus":"<urn:focus>","path":"<urn:p>","constraint":"minCount","count":0,"bound":1,"messages":["\\"必填\\"@zh"]}]}';
  let status=200,response=good,calls=0;
  const fixture=createServer((req,res)=>{
    calls++;
    assert.equal(req.method,'POST');
    assert.equal(req.url,'/v1/guarded-recorded-sparql?data=DEFAULT&shapes=urn%3Arules');
    assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers['x-triplebit-write-id'],id);
    assert.equal(req.headers['x-triplebit-write-expect-version'],'1-2');
    let chunks=[];req.on('data',c=>chunks.push(c));req.on('end',()=>{
      assert.equal(Buffer.concat(chunks).toString(),body);
      res.writeHead(status,{'Content-Type':'application/json','X-TripleBit-API-Version':'1',
        'Content-Length':Buffer.byteLength(response)});res.end(response);
    });
  });
  await new Promise(resolve=>fixture.listen(0,'127.0.0.1',resolve));
  const client=new TripleBitRecordedWriter({port:fixture.address().port,token});
  const invoke=()=>client.updateRecordedValidatedAt(body,options);
  try {
    let r=await invoke();
    assert.deepEqual(r,{status:'committed',requestId:id,previousVersion:'1-2',committedVersion:'3-4',inserted:18446744073709551615n,deleted:0n});
    assert.ok(Object.isFrozen(r));
    response=no;r=await invoke();assert.equal(r.status,'rejected');assert.equal(r.report.results[0].messages[0],'"必填"@zh');
    assert.ok(Object.isFrozen(r)&&Object.isFrozen(r.report.results));
    for(const malformed of [
      good.replace('18446744073709551615','18446744073709551616'),
      good.replace('"deleted":0','"deleted":true'),
      good.replace('"deleted":0','"deleted":0,"deleted":0'),
      good.replace('"previous_version":"1-2"','"previous_version":"3-4"'),
      good.replace(id,lostId), no.replace('"data_graph":null','"data_graph":"urn:other"'),
      no.replace('"shacl_conforms":false','"shacl_conforms":true'),
      no.replace('"shapes_graph":"urn:rules"','"shapes_graph":"urn:other"'),
      no.replace('"status":"rejected"','"status":"rejected","inserted":0')
    ]) {response=malformed;const n=calls;await assert.rejects(invoke(),unknown(id,'response_format'));assert.equal(calls,n+1);}
    for(const [http,code,outcome] of [
      [504,'guarded_write_timeout','unknown'],[500,'guarded_write_unknown','unknown'],
      [503,'busy','unknown'],[409,'stale_write_catalog',null],[504,'write_admission_timeout','invalid'],[507,'storage_reserve',null],[503,'storage_probe_unavailable','unknown']
    ]) {
      status=http;response=JSON.stringify({code,message:token,write_outcome:outcome});const n=calls;
      await assert.rejects(invoke(),unknown(id));assert.equal(calls,n+1);
    }
    for(const [http,code,outcome] of [[409,'stale_write_catalog','not_committed'],[503,'busy',null],[403,'forbidden',null],[507,'storage_reserve','not_committed'],[503,'storage_probe_unavailable','not_committed']]) {
      status=http;response=JSON.stringify({code,message:token,write_outcome:outcome});const n=calls;
      await assert.rejects(invoke(),e=>rejected(code,http)(e)&&!e.message.includes(token));assert.equal(calls,n+1);
    }
    status=204;response='';await assert.rejects(invoke(),unknown(id,'unexpected_status'));
    const n=calls;
    for(const changed of [{requestId:'X'.repeat(32)},{expectedVersion:'latest'},{dataGraph:'urn:rules'},{shapesGraph:'DEFAULT'},{unknown:true}])
      await assert.rejects(client.updateRecordedValidatedAt(body,{...options,...changed}),TypeError);
    await assert.rejects(new TripleBitRecordedWriter({port:fixture.address().port}).updateRecordedValidatedAt(body,options),TypeError);
    assert.equal(calls,n);
  }finally{await new Promise(resolve=>fixture.close(resolve));}
}else if(mode==='live'){
  const violation=await writer.updateRecordedValidatedAt(bad,scope);
  assert.equal(violation.status,'rejected');assert.equal(violation.report.results[0].count,0n);
  assert.equal(await reader.writeReceipt(id),null);
  const receipt=await writer.updateRecordedValidatedAt(body,scope);
  assert.equal(receipt.status,'committed');assert.equal(receipt.previousVersion,version);
  assert.equal(receipt.inserted,1n);assert.equal(receipt.deleted,0n);
  const {status,...expected}=receipt;
  assert.deepEqual(await reader.writeReceipt(id),expected);
  assert.deepEqual(await writer.updateRecordedValidatedAt(body,scope),receipt);
  await assert.rejects(writer.updateRecordedValidatedAt(bad,scope),unknown(id));
  await assert.rejects(writer.updateRecordedValidatedAt(body,{...scope,requestId:'d'.repeat(32)}),rejected('stale_write_catalog',409));
  await assert.rejects(new TripleBitRecordedWriter({port:Number(portText),token:readToken})
    .updateRecordedValidatedAt(body,{...scope,requestId:'d'.repeat(32)}),rejected('forbidden',403));
}else if(mode==='lost'){
  await assert.rejects(writer.updateRecordedValidatedAt(lostBody,{...scope,requestId:lostId}),unknown(lostId));
}else if(mode==='recover'){
  const receipt=await reader.writeReceipt(lostId);assert.equal(receipt.previousVersion,version);
  assert.deepEqual(await writer.updateRecordedValidatedAt(lostBody,{...scope,requestId:lostId}),{status:'committed',...receipt});
}else if(mode==='reserve'){
  const pending='f'.repeat(32);
  await assert.rejects(writer.updateRecordedValidatedAt(body,{...scope,requestId:pending}),rejected('storage_reserve',507));
  assert.equal(await reader.writeReceipt(pending),null);
}else if(mode==='timeout'){
  const pending='e'.repeat(32);
  await assert.rejects(writer.updateRecordedValidatedAt(body,{...scope,requestId:pending}),unknown(pending,'guarded_write_timeout'));
}else throw Error('unknown fixture mode');
console.log('Node guarded write '+mode+': exact typed result and known/unknown attempt outcomes');
