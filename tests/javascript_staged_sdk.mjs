import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {readFileSync} from 'node:fs';
import {inspect} from 'node:util';
import {TripleBitStagedWriter, StagedUpdatePlan, StagedTransaction, StagedTransactionRejected,
  StagedTransactionStateUnknown, StagedTransactionOutcomeUnknown, TripleBitAuthenticatedReader} from '../sdk/javascript/client.mjs';

const bearer=process.env.TB_SYNTHETIC_OWNER;
const other=process.env.TB_SYNTHETIC_OTHER;
const read=process.env.TB_SYNTHETIC_READ;
const session='S'.repeat(43);
const [mode, portText, caPath, original, requestId]=process.argv.slice(2);
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
const hidden=(e,...texts)=>texts.every(t=>!inspect(e).includes(t)&&!String(e).includes(t));
const parts=['INSERT DATA { <urn:node-staged-a> <urn:p> "staged" };\n',
  'INSERT DATA { GRAPH <urn:node-staged-g> { <urn:node-staged-b> <urn:p> "staged" } }'];
const plan=new StagedUpdatePlan(requestId??'1'.repeat(32),original??'1-2',parts);
const staged=(options={})=>new TripleBitStagedWriter({port:Number(portText),token:bearer,
  ...(caPath&&caPath!=='-'?{tls:true,ca:readFileSync(caPath,'utf8')}:{}),...options});
const rejected=(phase,status,code,expected=plan)=>e=>e instanceof StagedTransactionRejected&&
  e.phase===phase&&e.status===status&&e.code===code&&e.requestId===expected.requestId&&
  e.expectedVersion===expected.expectedVersion&&e.scriptSha256===expected.scriptSha256&&
  e.writeOutcome===(phase==='commit'?'not_committed':null)&&hidden(e,bearer,session,parts[0]);
const state=(phase,sequence=null,expected=plan)=>e=>e instanceof StagedTransactionStateUnknown&&
  e.phase===phase&&e.sequence===sequence&&e.requestId===expected.requestId&&
  e.expectedVersion===expected.expectedVersion&&e.scriptSha256===expected.scriptSha256&&
  e.writeOutcome===null&&hidden(e,bearer,session,parts[0]);
const uncertain=(cause,expected=plan)=>e=>e instanceof StagedTransactionOutcomeUnknown&&
  e.phase==='commit'&&e.requestId===expected.requestId&&e.expectedVersion===expected.expectedVersion&&
  e.scriptSha256===expected.scriptSha256&&e.writeOutcome==='unknown'&&
  (cause===undefined||e.causeCode===cause)&&hidden(e,bearer,session,parts[0]);

if(mode==='wire') {
  const source=[new Uint8Array([97]),'轴'];
  const copy=new StagedUpdatePlan('2'.repeat(32),'1-2',source);
  source[0][0]=98;source[1]='changed';
  const returned=copy.fragments;returned[0][0]=99;
  assert.equal(copy.scriptSha256,hash(Buffer.from('a轴')));
  assert.equal(Buffer.concat(copy.fragments.map(x=>Buffer.from(x))).toString(),'a轴');
  assert(Object.isFrozen(copy));assert(Object.isFrozen(returned));
  assert(!inspect(plan).includes('INSERT DATA')&&!JSON.stringify(plan).includes('INSERT DATA'));
  assert.equal(plan.byteCount,Buffer.byteLength(parts.join('')));
  assert.equal(plan.scriptSha256,hash(Buffer.from(parts.join(''))));
  for(const version of ['0-0','01-2','1-02','1-2\n','18446744073709551616-1','1-18446744073709551616'])
    assert.throws(()=>new StagedUpdatePlan('1'.repeat(32),version,['a']),TypeError);
  for(const fragments of [[],[''],[new Uint8Array([255])],['\ud800'],['a'.repeat(65537)],Array(33).fill('a'),
      Array(17).fill('a'.repeat(65536))])
    assert.throws(()=>new StagedUpdatePlan('1'.repeat(32),'1-2',fragments),error=>error instanceof TypeError||error instanceof RangeError);
  assert.throws(()=>new StagedUpdatePlan('A'.repeat(32),'1-2',['x']),TypeError);
  assert.throws(()=>new StagedTransaction(),TypeError);
  assert.throws(()=>new TripleBitStagedWriter({port:1,tls:true}),TypeError);
  assert.throws(()=>new TripleBitStagedWriter({port:1,token:bearer,ca:'bad'}),TypeError);
  assert.throws(()=>new TripleBitStagedWriter({port:1,token:bearer,tls:true,host:'example.invalid'}),TypeError);
  assert.throws(()=>new TripleBitStagedWriter({port:1,token:bearer,tls:true,rejectUnauthorized:false}),TypeError);

  let spec;
  const seen=[];
  const server=createServer((req,res)=>{
    const chunks=[];
    req.on('data',chunk=>chunks.push(chunk));
    req.on('end',()=>{
      seen.push([req.method,req.url,req.headers,Buffer.concat(chunks)]);
      const send=()=>{
        if(spec.drop){req.socket.destroy();return;}
        const raw=Buffer.concat([Buffer.from(['HTTP/1.1 '+spec.status+' Test','Connection: close',...spec.headers,'',''].join('\r\n')),spec.raw]);
        req.socket.end(raw);
      };
      if(spec.delay)setTimeout(send,spec.delay);else send();
    });
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try {
    const writer=new TripleBitStagedWriter({port:server.address().port,token:bearer});
    const manifest=(operations,{begin=false,state='staging',everSubmitted=false}={})=>{
      const data=Buffer.from(parts.slice(0,operations).join(''));
      const result={request_id:plan.requestId,expected_version:plan.expectedVersion,operations,script_sha256:hash(data),
        bytes:data.length,state,ever_submitted:everSubmitted,expires_in_ms:290000};
      if(begin)result.token=session;
      return result;
    };
    const reply=(status,value,{omit=[],extra=[],raw,drop=false,delay=0}={})=>{
      const payload=raw===undefined?Buffer.from(value===undefined?'':JSON.stringify(value)):Buffer.from(raw);
      const headers=['X-TripleBit-API-Version: 1','Cache-Control: no-store'];
      if(status!==204)headers.push('Content-Type: application/json','Content-Length: '+payload.length);
      return {status,raw:payload,headers:headers.filter(h=>!omit.some(k=>h.startsWith(k+':'))).concat(extra),drop,delay};
    };
    const item='/v1/transactions/'+plan.requestId;
    async function run(response, invoke, expected, method, path, body, sequence) {
      spec=response;
      const before=seen.length;
      let result;
      if(expected)await assert.rejects(invoke(),expected);else result=await invoke();
      assert.equal(seen.length,before+1);
      const [verb,route,headers,payload]=seen.at(-1);
      assert.equal(verb,method);assert.equal(route,path);
      assert.equal(headers.authorization,'Bearer '+bearer);
      assert.equal(headers['x-triplebit-transaction-token'],path==='/v1/transactions'?undefined:session);
      assert.equal(headers['x-triplebit-transaction-sequence'],sequence===undefined?undefined:String(sequence));
      assert.deepEqual(payload,Buffer.from(body??''));
      return result;
    }
    const beginBody=JSON.stringify({request_id:plan.requestId,expected_version:plan.expectedVersion});
    const commitBody=JSON.stringify({operations:2,script_sha256:plan.scriptSha256});
    const begin=()=>writer.beginStagedTransaction(plan);
    const got=await run(reply(201,manifest(0,{begin:true})),begin,null,'POST','/v1/transactions',beginBody);
    assert(!inspect(got).includes(session)&&!JSON.stringify(got).includes(session));
    assert.equal(got.plan,plan);
    const first=await run(reply(200,manifest(1)),()=>got.append(0),null,'POST',item+'/operations',parts[0],0);
    assert(Object.isFrozen(first));assert.equal(first.operations,1);assert.equal(first.scriptSha256,hash(Buffer.from(parts[0])));
    await run(reply(200,manifest(2)),()=>got.append(1),null,'POST',item+'/operations',parts[1],1);
    await run(reply(200,manifest(2)),()=>got.status(),null,'GET',item);
    const before=seen.length;
    await assert.rejects(got.append(true),TypeError);
    await assert.rejects(got.append(2),TypeError);
    await assert.rejects(writer.beginStagedTransaction({}),TypeError);
    await assert.rejects(writer.beginStagedTransaction(plan,{reconcile:'yes'}),TypeError);
    assert.equal(seen.length,before);
    // One explicitly pending action prevents a second from dispatching.
    spec=reply(200,manifest(2),{delay:80});
    const pending=got.status();
    await assert.rejects(got.append(0),TypeError);
    await pending;assert.equal(seen.length,before+1);

    const beginResponse=manifest(0,{begin:true});
    for(const response of [
      reply(201,{...beginResponse,token:bearer}),
      reply(201,{...beginResponse,token:'bad'}),
      reply(201,{...beginResponse,expected_version:'2-3'}),
      reply(201,{...beginResponse,script_sha256:'0'.repeat(64)}),
      reply(201,beginResponse,{raw:JSON.stringify(beginResponse).replace('"operations":0','"operations":0.0')}),
      reply(201,beginResponse,{raw:JSON.stringify(beginResponse).replace('"operations":0','"operations":0,"operatio\\u006es":0')}),
      reply(201,beginResponse,{extra:['Content-Length: 0']}),
      reply(201,beginResponse,{extra:['X-TripleBit-API-Version: 1']}),
      reply(201,beginResponse,{omit:['Cache-Control']}),
      reply(302,{}, {extra:['Location: http://127.0.0.1:1/'+session]}),
    ])await run(response,begin,state('begin'),'POST','/v1/transactions',beginBody);
    await run(reply(200,manifest(0)),()=>got.append(0),state('append',0),'POST',item+'/operations',parts[0],0);
    await run(reply(200,{...manifest(2),token:session}),()=>got.status(),state('status'),'GET',item);
    await run(reply(404,{code:'not_found',message:session}),()=>got.status(),rejected('status',404,'not_found'),'GET',item);

    const busy={code:'busy',message:'service queue is full'};
    const stale={code:'stale_write_catalog',message:bearer,write_outcome:'not_committed'};
    await run(reply(503,busy,{omit:['Cache-Control'],extra:['Retry-After: 1']}),()=>got.commit(),
      rejected('commit',503,'busy'),'POST',item+'/commit',commitBody);
    await run(reply(409,stale),()=>got.commit(),rejected('commit',409,'stale_write_catalog'),'POST',item+'/commit',commitBody);
    for(const response of [
      reply(204,undefined,{drop:true}),reply(204,undefined,{extra:['Content-Length: 1']}),
      reply(204,undefined,{extra:['Content-Type: application/json']}),
      reply(503,{code:session,message:bearer,write_outcome:'unknown'}),
      reply(503,busy,{omit:['Cache-Control']}),
      reply(307,{}, {extra:['Location: https://127.0.0.1:1/'+session]}),
      reply(503,busy,{extra:['Content-Length: 8193']})
    ])await run(response,()=>got.commit(),uncertain(),'POST',item+'/commit',commitBody);
    await run(reply(409,stale),()=>got.commit(),uncertain('stale_write_catalog'),'POST',item+'/commit',commitBody);
    const count=seen.length;
    await assert.rejects(got.rollback(),uncertain('reconciliation_required'));
    assert.equal(seen.length,count);
    await run(reply(204),()=>got.commit(),null,'POST',item+'/commit',commitBody);
    await run(reply(204),()=>got.commit(),null,'POST',item+'/commit',commitBody);
    const prior=await run(reply(200,manifest(2,{begin:true,state:'frozen',everSubmitted:true})),begin,null,'POST','/v1/transactions',beginBody);
    await run(reply(409,stale),()=>prior.commit(),uncertain('stale_write_catalog'),'POST',item+'/commit',commitBody);
    const inFlight=await run(reply(200,manifest(2,{begin:true,state:'committing',everSubmitted:true})),begin,null,'POST','/v1/transactions',beginBody);
    await run(reply(503,{code:'busy',message:'transaction commit already in flight'},{extra:['Retry-After: 1']}),()=>inFlight.commit(),
      uncertain('busy'),'POST',item+'/commit',commitBody);
    const reconciled=await run(reply(201,beginResponse),()=>writer.beginStagedTransaction(plan,{reconcile:true}),null,'POST','/v1/transactions',beginBody);
    await run(reply(409,stale),()=>reconciled.commit(),uncertain('stale_write_catalog'),'POST',item+'/commit',commitBody);
    const discard=await run(reply(201,beginResponse),begin,null,'POST','/v1/transactions',beginBody);
    await run(reply(204),()=>discard.rollback(),null,'DELETE',item);
  } finally {
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
  console.log('Node staged exact immutable plan + malformed/known/unknown concurrent transport contract PASS');
} else if(mode==='phase1') {
  const w=staged();
  const tx=await w.beginStagedTransaction(plan);
  assert.equal((await tx.status()).operations,0);
  assert(!inspect(tx).includes(bearer)&&!JSON.stringify(tx).includes(bearer)&&!inspect(tx).includes('INSERT DATA'));
  await assert.rejects(tx.append(0),state('append',0));
  assert.equal((await tx.status()).operations,1);
  assert.equal((await tx.append(0)).operations,1);
  const changed=new StagedUpdatePlan(plan.requestId,plan.expectedVersion,['INSERT DATA {}',parts[1]]);
  await assert.rejects(w.beginStagedTransaction(changed),state('begin',null,changed));
  const otherTx=await staged({token:other}).beginStagedTransaction(plan);
  assert.equal((await otherTx.status()).operations,0);
  await otherTx.rollback();
  await assert.rejects(staged({token:read}).beginStagedTransaction(plan),rejected('begin',403,'forbidden'));
  assert.equal((await tx.append(1)).operations,2);
  const reader=new TripleBitAuthenticatedReader({port:Number(portText),token:read,
    ...(caPath!=='-'?{tls:true,ca:readFileSync(caPath,'utf8')}: {})});
  assert.equal(await reader.ask('ASK { <urn:node-staged-a> <urn:p> "staged" }'),false);
  await assert.rejects(tx.commit(),uncertain());
  assert.equal(await reader.ask('ASK { <urn:node-staged-a> <urn:p> "staged" }'),true);
  assert.equal(await reader.ask('ASK { GRAPH <urn:node-staged-g> { <urn:node-staged-b> <urn:p> "staged" } }'),true);
  await assert.rejects(tx.rollback(),uncertain('reconciliation_required'));
  console.log('Node staged real lost append and commit acknowledgement, exact owner and visibility PASS');
} else if(mode==='recover') {
  const tx=await staged().beginStagedTransaction(plan,{reconcile:true});
  assert.equal((await tx.status()).operations,0);
  await tx.append(0);await tx.append(1);
  await tx.commit();await tx.commit();
  const stale=new StagedUpdatePlan('9'.repeat(32),plan.expectedVersion,['INSERT DATA { <urn:stale> <urn:p> <urn:o> }']);
  const fresh=await staged().beginStagedTransaction(stale);
  await fresh.append(0);
  await assert.rejects(fresh.commit(),rejected('commit',409,'stale_write_catalog',stale));
  const prior=new StagedUpdatePlan('8'.repeat(32),plan.expectedVersion,stale.fragments);
  const unreconciled=await staged().beginStagedTransaction(prior,{reconcile:true});
  await unreconciled.append(0);
  await assert.rejects(unreconciled.commit(),uncertain('stale_write_catalog',prior));
  console.log('Node staged real restart exact replay and attempt-only refusal PASS');
} else if(mode==='unknown') {
  const options=caPath==='-'?{tls:true}: {};
  await assert.rejects(staged(options).beginStagedTransaction(plan),state('begin'));
} else throw Error('unexpected staged fixture mode');
