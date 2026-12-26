import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {TripleBitRecordedWriter, TripleBitBoundGraphWriter, TripleBitReceiptReader,
  TripleBitReceiptMonitor, TripleBitGraphWriter, TripleBitAuthenticatedReader, GraphCreationOutcomeUnknown, TripleBitWriteError,
  TripleBitRecordedWriter as Writer, TripleBitReadError,
  RecordedWriteRejected, RecordedWriteOutcomeUnknown, RecordedGraphAppendRejected,
  RecordedGraphAppendOutcomeUnknown} from '../sdk/javascript/client.mjs';

const [mode, portText, caPath, version, operation] = process.argv.slice(2);
const port = Number(portText), ca = readFileSync(caPath, 'utf8');
const write = process.env.TB_SYNTHETIC_WRITE, read = process.env.TB_SYNTHETIC_READ;
const monitorToken = process.env.TB_SYNTHETIC_MONITOR, bound = process.env.TB_SYNTHETIC_BOUND;
const options = {port, token: write, tls: true, ca, timeoutMs: 10000};
const writer = new Writer(options), receipts = new TripleBitReceiptReader(options);
const monitor = new TripleBitReceiptMonitor({...options, token: monitorToken});
const append = new TripleBitBoundGraphWriter({...options, token: bound});
const id = 'a'.repeat(32), fencedId = 'b'.repeat(32), guardedId = 'c'.repeat(32);
const lost = 'd'.repeat(32), lostGuard = 'e'.repeat(32), lostAppend = 'f'.repeat(32);
const busyId = '9'.repeat(32);
const body = 'INSERT DATA { <urn:node-tls> <urn:p> "ordinary" }';
const fencedBody = 'INSERT DATA { <urn:node-tls> <urn:p> "fenced" }';
const guardBody = 'INSERT DATA { <urn:focus> <urn:p> "guarded" }';
const lostBody = 'INSERT DATA { <urn:node-tls> <urn:p> "lost" }';
const lostGuardBody = 'INSERT DATA { <urn:focus> <urn:p> "lost guarded" }';
const rdf = '<urn:bound> <urn:p> "bound" .\n', lostRdf = '<urn:bound> <urn:p> "lost bound" .\n';
const busyBody = 'INSERT DATA { <urn:busy> <urn:p> "once" }';

const safe = error => !error.message.includes(write) && !error.message.includes(bound);
const unknown = (requestId, cause) => error => error instanceof RecordedWriteOutcomeUnknown &&
  error.requestId === requestId && error.writeOutcome === 'unknown' &&
  (cause === undefined || error.causeCode === cause) && safe(error);
const rejected = (requestId,status,code) => error => error instanceof RecordedWriteRejected &&
  error.requestId === requestId && error.status === status && error.code === code && error.writeOutcome === 'not_committed' && safe(error);
const appendUnknown = (cause) => error => error instanceof RecordedGraphAppendOutcomeUnknown &&
  error.requestId === lostAppend && error.expectedVersion === version && error.writeOutcome === 'unknown' &&
  (cause === undefined || error.causeCode === cause) && safe(error);
const readError = (code,status) => error => error instanceof TripleBitReadError &&
  error.code === code && (status === undefined || error.status === status) && safe(error);
const guard = (requestId, expectedVersion) => ({requestId, expectedVersion, dataGraph:'DEFAULT', shapesGraph:'urn:rules'});

const createPayload = '<urn:node-tls-create> <urn:p> "once" .\n';
const creator = new TripleBitGraphWriter(options);
const creationUnknown = cause => e => e instanceof GraphCreationOutcomeUnknown &&
  e.writeOutcome === 'unknown' && e.causeCode === cause && safe(e);
if (mode === 'create') {
  await assert.rejects(new TripleBitGraphWriter({...options,token:read}).createGraph(createPayload),
    e => e instanceof TripleBitWriteError && e.status === 403 && e.writeOutcome === 'not_committed' && safe(e));
  await assert.rejects(creator.createGraph('<urn:invalid>'), e => e instanceof TripleBitWriteError &&
    e.status === 400 && e.writeOutcome === 'not_committed' && safe(e));
  const iri = await creator.createGraph(createPayload);
  assert.match(iri, /^urn:uuid:[0-9a-f-]{36}$/u);
  assert.equal(await new TripleBitAuthenticatedReader({...options,token:read}).getGraph(iri),createPayload);
} else if (mode === 'create-busy') {
  await assert.rejects(creator.createGraph(createPayload),e => e instanceof TripleBitWriteError &&
    e.status === 503 && e.code === 'busy' && e.writeOutcome === 'not_committed' && safe(e));
} else if (mode === 'create-bound-denied') {
  await assert.rejects(new TripleBitGraphWriter({...options,token:bound}).createGraph(createPayload),
    e => e instanceof TripleBitWriteError && e.status === 403 && e.writeOutcome === 'not_committed' && safe(e));
} else if (mode === 'create-malformed') {
  await assert.rejects(creator.createGraph(createPayload),creationUnknown('response_format'));
} else if (mode === 'create-lost') {
  await assert.rejects(creator.createGraph(createPayload),creationUnknown('transport_error'));
} else if (mode === 'create-wrong') {
  await assert.rejects(creator.createGraph(createPayload),creationUnknown('transport_error'));
} else if (mode === 'create-untrusted') {
  await assert.rejects(new TripleBitGraphWriter({port,token:write,tls:true}).createGraph(createPayload),
    creationUnknown('transport_error'));
} else if (mode === 'create-redirect') {
  await assert.rejects(creator.createGraph(createPayload),creationUnknown('redirect_refused'));
} else if (mode === 'create-default') {
  assert.match(await new TripleBitGraphWriter({port,token:write,tls:true}).createGraph(createPayload),
    /^urn:uuid:[0-9a-f-]{36}$/u);
} else if (mode === 'live') {
  assert.throws(() => new TripleBitGraphWriter({...options,token:undefined}), TypeError);
  assert.throws(() => new TripleBitGraphWriter({...options,tls:false}), TypeError);
  assert.throws(() => new TripleBitGraphWriter({...options,rejectUnauthorized:false}), TypeError);
  assert.throws(() => new TripleBitGraphWriter({...options,host:'example.invalid'}), TypeError);
  for (const klass of [TripleBitRecordedWriter, TripleBitBoundGraphWriter, TripleBitReceiptMonitor, TripleBitReceiptReader]) {
    assert.throws(() => new klass({...options, token:undefined}), TypeError);
    assert.throws(() => new klass({...options, tls:false}), TypeError);
    assert.throws(() => new klass({...options, rejectUnauthorized:false}), TypeError);
    assert.throws(() => new klass({...options, host:'example.invalid'}), TypeError);
  }
  const first = await monitor.writeReceiptUsage();
  assert.equal(first.used, 0n);
  assert.equal(await receipts.writeReceipt(id), null);
  await assert.rejects(new Writer({...options,token:read}).updateRecorded(body,{requestId:id}),rejected(id,403,'forbidden'));
  await assert.rejects(new TripleBitReceiptReader({...options,token:monitorToken}).writeReceipt(id),readError('http_status',403));
  await assert.rejects(new TripleBitReceiptReader({...options,token:read}).writeReceipt(id),readError('http_status',403));
  await writer.updateRecorded(body,{requestId:id});
  const ordinary = await receipts.writeReceipt(id);
  assert.equal(ordinary.inserted,1n);
  await writer.updateRecorded(body,{requestId:id});
  assert.deepEqual(await receipts.writeReceipt(id),ordinary);
  await writer.updateRecordedAt(fencedBody,{requestId:fencedId,expectedVersion:ordinary.committedVersion});
  const fenced = await receipts.writeReceipt(fencedId);
  assert.equal(fenced.previousVersion,ordinary.committedVersion);
  await writer.updateRecordedAt(fencedBody,{requestId:fencedId,expectedVersion:ordinary.committedVersion});
  assert.deepEqual(await receipts.writeReceipt(fencedId),fenced);
  const rejection = await writer.updateRecordedValidatedAt('DELETE DATA { <urn:focus> <urn:p> <urn:old> }',
    guard(guardedId,fenced.committedVersion));
  assert.equal(rejection.status,'rejected');
  assert.equal(await receipts.writeReceipt(guardedId),null);
  const guarded = await writer.updateRecordedValidatedAt(guardBody,guard(guardedId,fenced.committedVersion));
  assert.equal(guarded.status,'committed');
  assert.equal(guarded.inserted,1n);
  assert.deepEqual(await writer.updateRecordedValidatedAt(guardBody,guard(guardedId,fenced.committedVersion)),guarded);
  assert.equal((await monitor.writeReceiptUsage()).used,3n);
  await assert.rejects(writer.updateRecordedAt(lostBody,{requestId:lost,expectedVersion:first.version}),
    rejected(lost,409,'stale_write_catalog'));
  assert.equal(await receipts.writeReceipt(lost),null);
} else if (mode === 'default') {
  const opts = {port, token:write, tls:true};
  const w = new Writer(opts);
  const r = new TripleBitReceiptReader(opts);
  const m = new TripleBitReceiptMonitor(opts);
  const pin = (await m.writeReceiptUsage()).version, requestId = '8'.repeat(32);
  await w.updateRecordedAt('INSERT DATA { <urn:default-tls> <urn:p> "trusted" }',{requestId,expectedVersion:pin});
  assert.equal((await r.writeReceipt(requestId)).inserted,1n);
} else if (mode === 'lost') {
  if(operation==='ordinary') await assert.rejects(writer.updateRecorded(lostBody,{requestId:lost}),unknown(lost));
  else if(operation==='fenced') await assert.rejects(writer.updateRecordedAt(lostBody.replace('"lost"','"lost fenced"'),
    {requestId:'7'.repeat(32),expectedVersion:version}),unknown('7'.repeat(32)));
  else if(operation==='guarded') await assert.rejects(writer.updateRecordedValidatedAt(lostGuardBody,guard(lostGuard,version)),unknown(lostGuard));
  else if(operation==='bound') await assert.rejects(append.appendBoundGraphRecordedAt(lostRdf,{requestId:lostAppend,expectedVersion:version}),appendUnknown());
  else throw Error('unknown lost operation');
} else if(mode==='recover') {
  if(operation==='bound') {
    const r=await append.appendBoundGraphRecordedAt(lostRdf,{requestId:lostAppend,expectedVersion:version});
    assert.equal(r.previousVersion,version);assert.equal(r.inserted,1n);
    assert.deepEqual(await append.appendBoundGraphRecordedAt(lostRdf,{requestId:lostAppend,expectedVersion:version}),r);
    await assert.rejects(new TripleBitReceiptReader({...options,token:bound}).writeReceipt(lostAppend),readError('http_status',403));
  } else {
    const requestId = operation==='ordinary'?lost:operation==='fenced'?'7'.repeat(32):lostGuard;
    const original=await receipts.writeReceipt(requestId);assert.equal(original.inserted,1n);
    const usage=await monitor.writeReceiptUsage();
    if(operation==='ordinary')await writer.updateRecorded(lostBody,{requestId});
    else if(operation==='fenced') {
      assert.equal(original.previousVersion,version);
      await writer.updateRecordedAt(lostBody.replace('"lost"','"lost fenced"'),{requestId,expectedVersion:version});
    } else {
      assert.equal(original.previousVersion,version);
      const guarded=await writer.updateRecordedValidatedAt(lostGuardBody,guard(requestId,version));
      assert.equal(guarded.committedVersion,original.committedVersion);
    }
    assert.deepEqual(await receipts.writeReceipt(requestId),original);
    assert.deepEqual(await monitor.writeReceiptUsage(),usage);
  }
} else if(mode==='append') {
  assert.equal(await append.appendBoundGraph(rdf),1n);
  assert.equal(await append.appendBoundGraph(rdf),0n);
  await assert.rejects(new TripleBitReceiptMonitor({...options,token:bound}).writeReceiptUsage(),readError('http_status',403));
} else if(mode==='busy') {
  await assert.rejects(writer.updateRecordedAt(busyBody,{requestId:busyId,expectedVersion:version}),rejected(busyId,503,'busy'));
} else if(mode==='closed') {
  await assert.rejects(writer.updateRecordedAt(busyBody,{requestId:busyId,expectedVersion:version}),unknown(busyId));
} else if(mode==='retry') {
  assert.equal(await receipts.writeReceipt(busyId),null);
  await writer.updateRecordedAt(busyBody,{requestId:busyId,expectedVersion:version});
  const receipt=await receipts.writeReceipt(busyId);assert.equal(receipt.inserted,1n);
  await writer.updateRecordedAt(busyBody,{requestId:busyId,expectedVersion:version});
  assert.deepEqual(await receipts.writeReceipt(busyId),receipt);
} else if(mode==='wrong'||mode==='untrusted') {
  const opts=mode==='untrusted'?{port,token:write,tls:true}:options;
  await assert.rejects(new Writer(opts).updateRecorded(body,{requestId:id}),unknown(id,'transport_error'));
  await assert.rejects(new TripleBitReceiptReader(opts).writeReceipt(id),readError('transport'));
} else if(mode==='redirect') {
  await assert.rejects(writer.updateRecorded(body,{requestId:id}),unknown(id,'redirect_refused'));
  await assert.rejects(receipts.writeReceipt(id),readError('http_status',307));
  await assert.rejects(monitor.writeReceiptUsage(),readError('http_status',307));
  await assert.rejects(append.appendBoundGraphRecordedAt(rdf,{requestId:lostAppend,expectedVersion:version}),appendUnknown('redirect_refused'));
} else if(mode==='oversized') {
  await assert.rejects(writer.updateRecorded(body,{requestId:id}),unknown(id,'response_format'));
} else if(mode==='append-oversized') {
  await assert.rejects(append.appendBoundGraphRecordedAt(rdf,{requestId:lostAppend,expectedVersion:version}),appendUnknown('response_format'));
} else if(mode==='malformed-ca') {
  const bad=new Writer({...options,ca:'not a certificate'});
  await assert.rejects(bad.updateRecorded(body,{requestId:id}),unknown(id,'transport_error'));
} else throw Error('unknown fixture mode');
console.log('Node HTTPS writer '+mode+' PASS');
