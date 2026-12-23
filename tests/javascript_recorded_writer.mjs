import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitRecordedWriter, TripleBitReceiptReader, RecordedWriteRejected, RecordedWriteOutcomeUnknown} from '../sdk/javascript/client.mjs';

const [mode, portText, version] = process.argv.slice(2);
const port=Number(portText), token=process.env.TB_SYNTHETIC_WRITE;
const readToken=process.env.TB_SYNTHETIC_READ;
const id='a'.repeat(32), fencedId='b'.repeat(32), lostId='c'.repeat(32);
const payload='INSERT DATA { <urn:node:recorded> <urn:p> "Ω" . }';
const fencedPayload='INSERT DATA { <urn:node:fenced> <urn:p> <urn:o> . }';
const lostPayload='INSERT DATA { <urn:node:lost> <urn:p> <urn:o> . }';
const reserveId='d'.repeat(32), reservePayload='INSERT DATA { <urn:node:reserve> <urn:p> <urn:o> . }';
const unknown=(requestId,cause)=>error=>error instanceof RecordedWriteOutcomeUnknown&&
  error.requestId===requestId&&error.writeOutcome==='unknown'&&(!cause||error.causeCode===cause)&&
  !error.message.includes(token)&&!error.message.includes(payload);
const rejected=(requestId,status,code)=>error=>error instanceof RecordedWriteRejected&&
  error.requestId===requestId&&error.status===status&&error.code===code&&error.writeOutcome==='not_committed'&&
  !error.message.includes(token)&&!error.message.includes(payload);

if(mode==='wire') {
  let spec;
  const received=[];
  const live=createServer((req,res)=>{
    const parts=[];
    req.on('data',c=>parts.push(c));
    req.on('end',()=>{
      received.push({url:req.url,method:req.method,headers:req.headers,body:Buffer.concat(parts)});
      if(spec.drop)return req.socket.destroy();
      if(spec.slow)return;
      const lines=['HTTP/1.1 '+spec.status+' Test','Connection: close',...spec.headers.map(([k,v])=>k+': '+v),'',''];
      req.socket.end(Buffer.concat([Buffer.from(lines.join('\r\n')),spec.body]));
    });
  });
  await new Promise(resolve=>live.listen(0,'127.0.0.1',resolve));
  try {
    const client=new TripleBitRecordedWriter({port:live.address().port,token,timeoutMs:500});
    const ver=[['X-TripleBit-API-Version','1']];
    const run=async({status=204,headers=ver,body=Buffer.alloc(0),check,fenced=false,drop=false,slow=false}={})=>{
      spec={status,headers,body,drop,slow};
      const before=received.length;
      const promise=fenced?client.updateRecordedAt(payload,{requestId:id,expectedVersion:'1-2'}):client.updateRecorded(payload,{requestId:id});
      if(check)await assert.rejects(promise,check);else assert.equal(await promise,undefined);
      assert.equal(received.length,before+1);
      const r=received.at(-1);
      assert.equal(r.method,'POST');assert.equal(r.url,fenced?'/v1/recorded-sparql':'/v1/sparql');
      assert.equal(r.headers['x-triplebit-write-id'],id);
      assert.equal(r.headers['x-triplebit-write-expect-version'],fenced?'1-2':undefined);
      assert.equal(r.headers.authorization,'Bearer '+token);
      assert.equal(r.headers['content-type'],'application/sparql-update');
      assert.deepEqual(r.body,Buffer.from(payload));
    };
    const problem=async(status,code,outcome,check,raw)=>{
      const body=Buffer.from(raw??JSON.stringify({code,message:token+payload,write_outcome:outcome}));
      await run({status,headers:[...ver,['Content-Type','application/json'],['Content-Length',String(body.length)]],body,check});
    };
    await run();await run({fenced:true});
    for(const [status,code] of [[400,'invalid_sparql'],[401,'unauthenticated'],[403,'forbidden'],[409,'write_request_mismatch'],[503,'busy'],[504,'write_admission_timeout'],[507,'write_receipt_capacity']]) {
      await problem(status,code,undefined,rejected(id,status,code));
    }
    for(const code of ['conflict','stale_write_catalog','fenced_receipts_required']) {
      await problem(409,code,'not_committed',rejected(id,409,code));
      await problem(409,code,undefined,unknown(id,'unconfirmed_rejection'));
    }
    for(const [status,code] of [[507,'storage_reserve'],[503,'storage_probe_unavailable']]) {
      await problem(status,code,'not_committed',rejected(id,status,code));
      await problem(status,code,undefined,unknown(id,'server_error'));
      await problem(status,code,'unknown',unknown(id,'server_error'));
    }
    await problem(503,'audit_unavailable',undefined,unknown(id,'server_error'));
    await problem(500,'engine_error','unknown',unknown(id,'server_error'));
    await problem(409,'conflict','unknown',unknown(id,'unconfirmed_rejection'));
    await problem(409,'conflict','not_committed',unknown(id,'response_format'),
      '{"code":"conflict","message":"x","write_outcome":"unknown","write_\\u006futcome":"not_committed"}');
    await run({status:307,headers:[...ver,['Location','http://127.0.0.1:1/']],check:unknown(id,'redirect_refused')});
    await run({headers:[],check:unknown(id,'version_mismatch')});
    await run({headers:[...ver,['Content-Length','1']],check:unknown(id,'response_format')});
    await run({status:200,check:unknown(id,'unexpected_status')});
    await run({status:503,headers:[...ver,['Content-Type','application/json'],['Content-Length','4097']],check:unknown(id,'response_format')});
    await run({drop:true,check:unknown(id)});
    await run({slow:true,check:unknown(id,'timeout')});
    const before=received.length;
    for(const options of [undefined,{}, {requestId:id,expectedVersion:'1-2'}, {requestId:'A'.repeat(32)}, {requestId:id+'\n'}]) {
      await assert.rejects(client.updateRecorded(payload,options),TypeError);
    }
    for(const options of [{requestId:id},{requestId:id,expectedVersion:'bad'},{requestId:id,expectedVersion:'1-2',unsafe:true}]) {
      await assert.rejects(client.updateRecordedAt(payload,options),TypeError);
    }
    for(const bad of [undefined,{},'\ud800']) await assert.rejects(client.updateRecorded(bad,{requestId:id}),TypeError);
    for(const bad of ['', 'x'.repeat(1048577)])await assert.rejects(client.updateRecorded(bad,{requestId:id}),RangeError);
    assert.equal(received.length,before);
  } finally { await new Promise(resolve=>live.close(resolve)); }
  console.log('Node recorded writer wire: single POST, exact ID/body/fence, strict errors, no retry or redirect');
} else {
  const writer=new TripleBitRecordedWriter({port,token});
  const receipts=new TripleBitReceiptReader({port,token});
  if(mode==='live') {
    await writer.updateRecorded(payload,{requestId:id});
    const receipt=await receipts.writeReceipt(id);assert.equal(receipt.inserted,1n);
    // Explicit caller replay using the exact body and ID only.
    await writer.updateRecorded(payload,{requestId:id});assert.deepEqual(await receipts.writeReceipt(id),receipt);
    await assert.rejects(writer.updateRecorded(payload+' ',{requestId:id}),rejected(id,409,'write_request_mismatch'));
    await writer.updateRecordedAt(fencedPayload,{requestId:fencedId,expectedVersion:receipt.committedVersion});
    const fenced=await receipts.writeReceipt(fencedId);assert.equal(fenced.previousVersion,receipt.committedVersion);
    await writer.updateRecordedAt(fencedPayload,{requestId:fencedId,expectedVersion:receipt.committedVersion});
    assert.deepEqual(await receipts.writeReceipt(fencedId),fenced);
    await assert.rejects(writer.updateRecordedAt(lostPayload,{requestId:lostId,expectedVersion:receipt.committedVersion}),rejected(lostId,409,'stale_write_catalog'));
    assert.equal(await receipts.writeReceipt(lostId),null);
    await assert.rejects(new TripleBitRecordedWriter({port,token:readToken}).updateRecorded(lostPayload,{requestId:lostId}),rejected(lostId,403,'forbidden'));
  } else if(mode==='lost') {
    await assert.rejects(writer.updateRecordedAt(lostPayload,{requestId:lostId,expectedVersion:version}),unknown(lostId));
  } else if(mode==='recover') {
    const receipt=await receipts.writeReceipt(lostId);assert.equal(receipt.inserted,1n);assert.equal(receipt.previousVersion,version);
    await writer.updateRecordedAt(lostPayload,{requestId:lostId,expectedVersion:version});
    assert.deepEqual(await receipts.writeReceipt(lostId),receipt);
  } else if(mode==='reserve') {
    const prior=await receipts.writeReceipt(id);
    await writer.updateRecorded(payload,{requestId:id});
    assert.deepEqual(await receipts.writeReceipt(id),prior);
    await assert.rejects(writer.updateRecordedAt(reservePayload,{requestId:reserveId,expectedVersion:version}),
      rejected(reserveId,507,'storage_reserve'));
    assert.equal(await receipts.writeReceipt(reserveId),null);
  } else if(mode==='resume') {
    await writer.updateRecordedAt(reservePayload,{requestId:reserveId,expectedVersion:version});
    const receipt=await receipts.writeReceipt(reserveId);
    assert.equal(receipt.previousVersion,version);assert.equal(receipt.inserted,1n);
  } else throw Error('unexpected mode');
  console.log('Node recorded writer '+mode);
}
