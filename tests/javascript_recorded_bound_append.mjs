import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {
  TripleBitBoundGraphWriter, RecordedGraphAppendOutcomeUnknown, RecordedGraphAppendRejected,
  TripleBitReader, TripleBitGraphReader, TripleBitGraphWriter, TripleBitRecordedWriter
} from '../sdk/javascript/client.mjs';

const [mode, portText, lostPortText, initialVersion] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_APPEND_A;
const other = process.env.TB_SYNTHETIC_APPEND_B;
const rdf = '<urn:a> <urn:p> "Ω" .\n';
const key = 'a'.repeat(32), lostKey = 'b'.repeat(32);
const options = {requestId: key, expectedVersion: initialVersion ?? '1-2'};
const unknown = (cause, expected = options) => error =>
  error instanceof RecordedGraphAppendOutcomeUnknown && error.writeOutcome === 'unknown' &&
  error.requestId === expected.requestId && error.expectedVersion === expected.expectedVersion &&
  (cause === undefined || error.causeCode === cause) && !error.message.includes(token) &&
  !error.message.includes(rdf);
const rejected = (status, code, expected = options) => error =>
  error instanceof RecordedGraphAppendRejected && error.status === status && error.code === code &&
  error.writeOutcome === 'not_committed' && error.requestId === expected.requestId &&
  error.expectedVersion === expected.expectedVersion && !error.message.includes(token) &&
  !error.message.includes(rdf);

if (mode === 'fake') {
  const seen = [];
  let response;
  const server = createServer((req, res) => {
    const chunks = [];
    req.on('data', chunk => chunks.push(chunk));
    req.on('end', () => {
      seen.push([req.method, req.url, req.headers.authorization, req.headers['content-type'],
        req.headers['x-triplebit-write-id'], req.headers['x-triplebit-write-expect-version'], Buffer.concat(chunks)]);
      if (response.drop) return req.socket.destroy();
      if (response.slow) return;
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 ' + response.status + ' Test', 'Connection: close', ...response.headers, '', ''
      ].join('\r\n')), response.body]));
    });
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const config = {token, port: server.address().port};
  const writer = new TripleBitBoundGraphWriter(config);
  const receipt = {status: 'committed', request_id: key, previous_version: options.expectedVersion,
    committed_version: '1-3', inserted: 5, deleted: 0};
  const expected = {requestId: key, previousVersion: options.expectedVersion,
    committedVersion: '1-3', inserted: 5n, deleted: 0n};
  const run = async (raw, result, {status = 200, headers, drop = false, slow = false,
      submitted = rdf, client = writer} = {}) => {
    const body = typeof raw === 'string' || raw instanceof Uint8Array ? Buffer.from(raw) : Buffer.from(JSON.stringify(raw));
    response = {status, headers: headers ?? ['X-TripleBit-API-Version: 1', 'Content-Type: application/json',
      'Content-Length: ' + body.length], body, drop, slow};
    const before = seen.length;
    const promise = client.appendBoundGraphRecordedAt(submitted, options);
    if (typeof result === 'function') await assert.rejects(promise, result);
    else {
      const actual = await promise;
      assert.deepEqual(actual, result);
      assert(Object.isFrozen(actual));
    }
    assert.equal(seen.length, before + 1);
    assert.deepEqual(seen.at(-1), ['POST', '/v1/recorded-append-graph', 'Bearer ' + token,
      'application/n-triples', options.requestId, options.expectedVersion, Buffer.from(submitted)]);
  };
  try {
    await run(receipt, expected, {submitted: new Uint8Array(Buffer.from(rdf))});
    await run({...receipt, inserted: 0}, {...expected, inserted: 0n});
    await run({...receipt, inserted: 65536}, {...expected, inserted: 65536n});
    for (const invalid of [{...receipt, request_id: lostKey}, {...receipt, previous_version: '1-1'},
      {...receipt, committed_version: options.expectedVersion}, {...receipt, committed_version: 'fake'},
      {...receipt, inserted: true}, {...receipt, inserted: -1}, {...receipt, inserted: 65537},
      {...receipt, inserted: '1'}, {...receipt, deleted: 1}, {...receipt, extra: 1},
      JSON.stringify(receipt).replace('"inserted":5', '"inserted":5e0'),
      JSON.stringify(receipt).replace('"inserted":5', '"inserted":5.0'),
      JSON.stringify(receipt).replace('"inserted":5', '"inserted":5,"ins\\u0065rted":5'),
      JSON.stringify(receipt) + ' trailing', '\ufeff' + JSON.stringify(receipt), [], {}, new Uint8Array([255])]) {
      await run(invalid, unknown('response_format'));
    }
    const body = JSON.stringify(receipt);
    const common = ['X-TripleBit-API-Version: 1', 'Content-Type: application/json', 'Content-Length: ' + Buffer.byteLength(body)];
    for (const extra of ['Content-Encoding: gzip','Location: urn:ignored','X-TripleBit-API-Version: 1',
      'Content-Type: application/json']) await run(body, unknown(), {headers: [...common, extra]});
    await run(body, unknown('version_mismatch'), {headers: common.map(h => h.replace('Version: 1','Version: 2'))});
    await run(body, unknown('response_format'), {headers: [...common.slice(0, 2),'Content-Length: 8193']});
    await run('', unknown('redirect_refused'), {status:307, headers:[
      'X-TripleBit-API-Version: 1','Content-Length: 0','Location: http://127.0.0.1:' + lostPortText + '/trap']});
    await run('', unknown('unexpected_status'), {status:204});
    await run('', unknown(), {drop:true});
    await run('', unknown('timeout'), {slow:true,client:new TripleBitBoundGraphWriter({...config,timeoutMs:1500})});
    for (const [status,code] of [[409,'stale_write_catalog'],[400,'invalid_ground_batch'],
      [409,'write_request_conflict'],[507,'storage_reserve'],[507,'receipt_capacity'],[404,'graph_unavailable'],
      [503,'storage_probe_unavailable'],[504,'write_admission_timeout'],[503,'busy']]) {
      await run({code,message:token+body,write_outcome:'not_committed'},rejected(status,code),{status});
      await run({code,message:token+body},unknown(status >= 500 ? 'server_error':'unconfirmed_rejection'),{status});
      await run({code,message:token+body,write_outcome:'unknown'},unknown(status >= 500 ? 'server_error':'unconfirmed_rejection'),{status});
    }
    await run({code:'unauthenticated',message:token},rejected(401,'unauthenticated'),{status:401});
    await run({code:'recorded_append_outcome_unknown',message:token,write_outcome:'unknown'},
      unknown('recorded_append_outcome_unknown'),{status:503});
    await run('{"code":"stale_write_catalog","message":"x","write_outcome":"unknown","write_outcome":"not_committed"}',
      unknown('response_format'),{status:409});
    const before = seen.length;
    for (const invalid of ['', new Uint8Array(), new Uint8Array([255]), '\ud800', '轴'.repeat(22000), null])
      await assert.rejects(writer.appendBoundGraphRecordedAt(invalid, options), error =>
        error instanceof TypeError || error instanceof RangeError);
    for (const invalid of [{requestId:'x',expectedVersion:'1-2'}, {...options,requestId:key+'\n'},
      {...options,expectedVersion:'1-2\n'}, {...options,graph:'urn:b'}, null,
      {requestId:key}, {expectedVersion:'1-2'}])
      await assert.rejects(writer.appendBoundGraphRecordedAt(rdf, invalid), TypeError);
    await assert.rejects(writer.appendBoundGraphRecordedAt(rdf, options, 'ignored'), TypeError);
    assert.equal(seen.length,before);
    for (const klass of [TripleBitReader,TripleBitGraphReader,TripleBitGraphWriter,TripleBitRecordedWriter])
      assert.equal(klass.prototype.appendBoundGraphRecordedAt,undefined);
  } finally {
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
  console.log('Node recorded append strictly validates receipts, errors and exact single POST');
} else if (mode === 'live') {
  const a = new TripleBitBoundGraphWriter({port:Number(portText),token});
  const b = new TripleBitBoundGraphWriter({port:Number(portText),token:other});
  const r = await a.appendBoundGraphRecordedAt(rdf,options);
  assert.equal(r.inserted,1n);
  assert.deepEqual(await a.appendBoundGraphRecordedAt(rdf,options),r);
  await assert.rejects(b.appendBoundGraphRecordedAt(rdf,options),rejected(409,'stale_write_catalog'));
  await assert.rejects(a.appendBoundGraphRecordedAt('<urn:x> <urn:p> "changed" .',options),
    rejected(409,'write_request_conflict'));
  // Exact retry after forwarding one successful native write and dropping its acknowledgement.
  const lostOptions = {requestId:lostKey,expectedVersion:r.committedVersion};
  const lostRdf = '<urn:x> <urn:p> "lost" .\n';
  const lost = new TripleBitBoundGraphWriter({port:Number(lostPortText),token});
  await assert.rejects(lost.appendBoundGraphRecordedAt(lostRdf,lostOptions),unknown(undefined,lostOptions));
  const rr = await a.appendBoundGraphRecordedAt(lostRdf,lostOptions);
  assert.equal(rr.inserted,1n);
  assert.equal(rr.previousVersion,r.committedVersion);
  assert.deepEqual(await a.appendBoundGraphRecordedAt(lostRdf,lostOptions),rr);
  console.log(JSON.stringify({version:rr.committedVersion}));
} else throw new Error('Unknown mode');
