import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitGraphWriter, TripleBitReader, TripleBitGraphReader,
  TripleBitWriteError, GraphCreationOutcomeUnknown} from '../sdk/javascript/client.mjs';

const [mode, portText, extra, ...args] = process.argv.slice(2);
const port = Number(portText);
const token = process.env.TRIPLEBIT_TEST_GRAPH_TOKEN;
const payload = '<urn:node-sdk:exact> <urn:p> "Ω" .\n';
const unknown = cause => error => error instanceof GraphCreationOutcomeUnknown &&
  error.writeOutcome === 'unknown' && error.code === 'graph_creation_outcome_unknown' &&
  (cause === undefined || error.causeCode === cause) &&
  !error.message.includes(token ?? 'unavailable-test-token') && !error.message.includes(payload);
const denied = (status, code) => error => error instanceof TripleBitWriteError &&
  !(error instanceof GraphCreationOutcomeUnknown) && error.status === status &&
  error.code === code && error.writeOutcome === 'not_committed' &&
  !error.message.includes(token ?? 'unavailable-test-token') && !error.message.includes(payload);

if (mode === 'fake') {
  const visits = [];
  const expected = 'urn:uuid:11111111-2222-4333-8444-555555555555';
  const version = [['X-TripleBit-API-Version', '1']];
  const empty = [['Content-Length', '0']];
  const valid = [...version, ...empty, ['Location', expected]];
  let spec;
  const fake = createServer((req, res) => {
    const parts = [];
    req.on('data', chunk => parts.push(chunk));
    req.on('end', () => {
      visits.push({method: req.method, url: req.url, body: Buffer.concat(parts),
                   token: req.headers.authorization, media: req.headers['content-type']});
      if (spec.drop) return req.socket.destroy();
      if (spec.slow) return; // client deadline closes this connection
      const lines = ['HTTP/1.1 ' + spec.status + ' Test', 'Connection: close',
        ...spec.headers.map(([key, value]) => key + ': ' + value), '', ''];
      // Write wire headers directly so duplicate and malformed framing are
      // not silently repaired by ServerResponse's serialization.
      req.socket.end(Buffer.concat([Buffer.from(lines.join('\r\n')), spec.body]));
    });
  });
  await new Promise(resolve => fake.listen(0, '127.0.0.1', resolve));
  const options = {port: fake.address().port};
  const writer = new TripleBitGraphWriter({...options, token});
  const plain = new TripleBitGraphWriter(options);
  const caseRun = async ({status = 201, headers = valid, body = Buffer.alloc(0), check,
                          client = writer, drop = false, slow = false, rdf = payload}) => {
    spec = {status, headers, body, drop, slow};
    const before = visits.length;
    const promise = client.createGraph(rdf);
    if (check) await assert.rejects(promise, check);
    else assert.equal(await promise, expected);
    assert.equal(visits.length, before + 1);
    const sent = visits.at(-1);
    assert.equal(sent.method, 'POST');
    assert.equal(sent.url, '/v1/data');
    assert.deepEqual(sent.body, Buffer.from(rdf));
    assert.equal(sent.token, client === writer ? 'Bearer ' + token : undefined);
    assert.equal(sent.media, 'application/n-triples');
  };
  const problem = async (status, code, outcome, check, override) => {
    const body = override ?? Buffer.from(JSON.stringify({code, message: token + payload, write_outcome: outcome}));
    await caseRun({status, headers: [...version, ['Content-Type', 'application/json'],
      ['Content-Length', String(body.length)]], body, check});
  };

  try {
    await caseRun({});
    await caseRun({client: plain, rdf: ''});
    await caseRun({client: plain, rdf: new Uint8Array(Buffer.from(payload))});
    for (const status of [301, 302, 303, 307, 308]) {
      const headers = [...version, ...empty, ['Location', extra + '/redirect-trap']];
      await caseRun({status, headers, check: unknown('redirect_refused')});
      await caseRun({status, headers, check: unknown('redirect_refused'), client: plain});
    }
    // A peer that indicates 201 but fails to provide a usable identifier
    // must not be treated as a confirmed rejection or retried.
    await caseRun({headers: [...version, ...empty], check: error =>
      unknown('response_format')(error) && error.status === 201});
    for (const [headers, cause] of [
      [[...empty, ['Location', expected]], 'version_mismatch'],
      [[...valid, ...version], 'version_mismatch'],
      [[...empty, ['Location', expected], ['X-TripleBit-API-Version', '2']], 'version_mismatch'],
      [[...version, ...empty], 'response_format'],
      [[...valid, ['Location', expected]], 'response_format'],
      [[...version, ['Location', expected]], 'response_format'],
      [[...valid, ['Content-Encoding', 'gzip']], 'response_format'],
      [[...version, ['Transfer-Encoding', 'chunked'], ['Location', expected]], 'response_format'],
      // Node may reject duplicate or malformed length before invoking the response callback.
      [[...valid, ...empty], undefined],
      [[...version, ['Location', expected], ['Content-Length', 'invalid']], undefined],
    ]) await caseRun({headers, check: unknown(cause)});
    for (const location of ['https://external.invalid/', '/relative', expected.toUpperCase(),
      expected.replace('-4333-', '-1333-'), expected.replace('-8444-', '-7444-'), expected + '?a=x', '']) {
      await caseRun({headers: [...version, ...empty, ['Location', location]], check: unknown('response_format')});
    }
    await caseRun({headers: [...version, ['Content-Length', '1'], ['Location', expected]],
      body: Buffer.from('x'), check: unknown('response_format')});
    for (const status of [200, 204]) await caseRun({status, check: unknown('unexpected_status')});
    await caseRun({status: 101, headers: [...version, ['Upgrade', 'other-protocol']], check: unknown()});
    await caseRun({status: 100, headers: [], check: unknown()});
    await caseRun({drop: true, check: unknown()});
    await caseRun({slow: true, client: new TripleBitGraphWriter({...options, timeoutMs: 150}), check: unknown('timeout')});

    for (const [status, code] of [[400, 'invalid_rdf'], [401, 'unauthenticated'], [403, 'forbidden'],
      [403, 'read_only'], [404, 'not_found'], [413, 'request_too_large'], [415, 'rdf_dependency'],
      [503, 'busy'], [504, 'write_admission_timeout']]) {
      await problem(status, code, undefined, denied(status, code));
    }
    for (const code of ['graph_exists', 'conflict']) await problem(409, code, 'not_committed', denied(409, code));
    await problem(409, 'graph_exists', undefined, unknown('unconfirmed_rejection'));
    await problem(400, 'invalid_rdf', 'committed', unknown('unconfirmed_rejection'));
    await problem(500, 'engine_error', undefined, unknown('server_error'));
    await problem(504, 'timeout', undefined, unknown('server_error'));
    await problem(418, 'secret' + token, undefined, unknown('unconfirmed_rejection'));
    for (const body of [
      '{"code":"truncated","code":"invalid_rdf","message":"ambiguous"}',
      '{"code":"truncated","c\\u006fde":"invalid_rdf","message":"ambiguous"}',
      '{"code":"invalid_rdf","message":"one","message":"two"}',
      '{"code":"invalid_rdf","message":"bad","write_outcome":"unknown","write_outcome":"not_committed"}',
      '{"code":"invalid_rdf","message":{"nested":true}}',
      '{"code":"invalid_rdf","message":"bad",}',
      '{"code":"invalid_rdf","message":"bad"} extra',
      'not json', 'x'.repeat(8193),
    ]) await problem(400, 'invalid_rdf', undefined, unknown('response_format'), Buffer.from(body));
    await problem(400, 'invalid_rdf', undefined, unknown('response_format'), Buffer.from([255]));
    await caseRun({status: 400, headers: [...version, ['Content-Type', 'application/json'],
      ['Content-Length', '100']], body: Buffer.from('{}'), check: unknown()});

    const before = visits.length;
    assert.throws(() => new TripleBitGraphWriter({host: 'external.invalid'}), TypeError);
    assert.throws(() => new TripleBitGraphWriter({port: 65536}), RangeError);
    assert.throws(() => new TripleBitGraphWriter({token: 'short'}), TypeError);
    await assert.rejects(plain.createGraph('\ud800'), TypeError);
    await assert.rejects(plain.createGraph(new Uint8Array([255])), TypeError);
    await assert.rejects(plain.createGraph('é'.repeat(524289)), RangeError);
    await assert.rejects(plain.createGraph(new Uint8Array(1024 * 1024 + 1)), RangeError);
    await assert.rejects(plain.createGraph('', {contentType: 'text/plain'}), TypeError);
    await assert.rejects(plain.createGraph('', {contentType: 'text/turtle\r\nX: 1'}), TypeError);
    await assert.rejects(plain.createGraph(null), TypeError);
    await assert.rejects(plain.createGraph('', {url: 'external.invalid'}), TypeError);
    assert.equal(visits.length, before);
    assert.equal(typeof TripleBitReader.prototype.createGraph, 'undefined');
    assert.equal(typeof TripleBitGraphReader.prototype.createGraph, 'undefined');

    // Mutable byte inputs are copied before the asynchronous send.
    const bytes = new Uint8Array(Buffer.from(payload));
    spec = {status: 201, headers: valid, body: Buffer.alloc(0)};
    const send = plain.createGraph(bytes);
    bytes.fill(0);
    assert.equal(await send, expected);
    assert.deepEqual(visits.at(-1).body, Buffer.from(payload));
    assert.equal(visits.length, before + 1);
  } finally {
    fake.closeAllConnections();
    await new Promise(resolve => fake.close(resolve));
  }
  console.log('Node graph creation wire: exact single POST, validation, strict responses, redaction, no redirect/proxy, unknown outcomes');
} else if (mode === 'live') {
  const reader = new TripleBitReader({port});
  const writer = new TripleBitGraphWriter({port});
  const seed = await reader.getGraph();
  const a = await writer.createGraph(payload);
  const b = await writer.createGraph(new Uint8Array(Buffer.from(payload)));
  const empty = await writer.createGraph('');
  const known = {[a]: payload, [b]: payload, [empty]: ''};
  assert.equal(new Set([a, b, empty]).size, 3);
  if (extra === 'rdf') {
    for (const [media, rdf, expected] of [
      ['text/turtle', '@prefix e: <urn:e:> . e:s e:p "ttl" .', '<urn:e:s> <urn:e:p> "ttl" .\n'],
      ['application/rdf+xml', '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:p="urn:x:"><rdf:Description rdf:about="urn:x:s"><p:p>xml</p:p></rdf:Description></rdf:RDF>', '<urn:x:s> <urn:x:p> "xml" .\n'],
      ['application/ld+json', '{"@id":"urn:x:s","urn:x:p":"json"}', '<urn:x:s> <urn:x:p> "json" .\n'],
    ]) {
      const iri = await writer.createGraph(rdf, {contentType: media});
      known[iri] = expected;
    }
  } else {
    await assert.rejects(writer.createGraph('<urn:s> <urn:p> <urn:o> .', {contentType: 'text/turtle'}),
      denied(415, 'rdf_dependency'));
  }
  await assert.rejects(writer.createGraph('<urn:s> <urn:p>'), denied(400, 'invalid_rdf'));
  for (const [iri, rdf] of Object.entries(known)) assert.equal(await reader.getGraph(iri), rdf);
  assert.equal(await reader.getGraph(), seed);
  assert.deepEqual(new Set((await reader.listGraphs()).graphs), new Set([null, ...Object.keys(known)]));
  console.log(JSON.stringify(known));
} else if (mode === 'reject') {
  const writer = new TripleBitGraphWriter({port, ...(extra === 'auth' ? {token} : {})});
  await assert.rejects(writer.createGraph(payload), denied(Number(args[0]), args[1]));
} else if (mode === 'auth-create') {
  const writer = new TripleBitGraphWriter({port, token});
  console.log(await writer.createGraph(payload));
} else if (mode === 'lost') {
  const writer = new TripleBitGraphWriter({port});
  await assert.rejects(writer.createGraph(payload), unknown());
  console.log('Unconfirmed result; no automatic retry');
} else {
  throw new Error('Unknown graph creation test mode');
}
