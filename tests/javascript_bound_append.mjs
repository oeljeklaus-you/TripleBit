import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitBoundGraphWriter, GraphAppendOutcomeUnknown, GraphAppendRejected,
  TripleBitGraphReader, TripleBitReader, TripleBitGraphWriter} from '../sdk/javascript/client.mjs';

const [mode, portText, proxyText] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_APPEND_A;
const other = process.env.TB_SYNTHETIC_APPEND_B;
const rdf = '<urn:node:append> <urn:p> "Ω" .\n';
const unknown = cause => error => error instanceof GraphAppendOutcomeUnknown &&
  error.writeOutcome === 'unknown' && (cause === undefined || error.causeCode === cause) &&
  !error.message.includes(token) && !error.message.includes(rdf);
const rejected = (status, code) => error => error instanceof GraphAppendRejected &&
  error.status === status && error.code === code && error.writeOutcome === 'not_committed' &&
  !error.message.includes(token) && !error.message.includes(rdf);

if (mode === 'fake') {
  let response, seen = [];
  const server = createServer((req, res) => {
    const chunks = [];
    req.on('data', chunk => chunks.push(chunk));
    req.on('end', () => {
      seen.push([req.method, req.url, req.headers.authorization, req.headers['content-type'], Buffer.concat(chunks)]);
      if (response.drop) return req.socket.destroy();
      if (response.slow) return;
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 ' + response.status + ' Test', 'Connection: close',
        ...response.headers, '', '',
      ].join('\r\n')), response.body]));
    });
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const options = {token, port: server.address().port};
  const writer = new TripleBitBoundGraphWriter(options);
  const run = async (raw, expected, {status = 200, headers, drop = false, slow = false, client = writer,
      submitted = rdf} = {}) => {
    const body = Buffer.from(raw);
    response = {status, headers: headers ?? ['X-TripleBit-API-Version: 1', 'Content-Type: application/json',
      'Content-Length: ' + body.length], body, drop, slow};
    const before = seen.length;
    const promise = client.appendBoundGraph(submitted);
    if (typeof expected === 'bigint') assert.equal(await promise, expected);
    else await assert.rejects(promise, expected);
    assert.equal(seen.length, before + 1);
    assert.deepEqual(seen.at(-1), ['POST', '/v1/append-graph', 'Bearer ' + token,
      'application/n-triples', Buffer.from(submitted)]);
  };
  try {
    await run('{"inserted":0}', 0n);
    await run('{"inserted":18446744073709551615}', 18446744073709551615n,
      {submitted: new Uint8Array(Buffer.from(rdf))});
    await run(' { "ins\\u0065rted" : 9007199254740993 }\n', 9007199254740993n);
    for (const body of ['{"inserted":true}', '{"inserted":-1}', '{"inserted":1.0}',
      '{"inserted":1e0}', '{"inserted":18446744073709551616}', '{"inserted":01}',
      '{"inserted":"1"}', '{"inserted":1,"inserted":2}', '{"inserted":1,"ins\\u0065rted":2}',
      '{"inserted":1,"extra":0}', '[]', '{}', '{"inserted":1} extra', '{"inserted":1}\u2028',
      '\ufeff{"inserted":1}', 'x'.repeat(8193), new Uint8Array([255])]) {
      await run(body, unknown('response_format'));
    }
    for (const headers of [
      ['Content-Type: application/json', 'Content-Length: 14'],
      ['X-TripleBit-API-Version: 1', 'Content-Type: application/json', 'Content-Length: 100'],
      ['X-TripleBit-API-Version: 1', 'Content-Type: application/json', 'Content-Length: 14', 'Location: urn:ignored'],
      ['X-TripleBit-API-Version: 1', 'X-TripleBit-API-Version: 1', 'Content-Type: application/json', 'Content-Length: 14'],
    ]) await run('{"inserted":1}', unknown(), {headers});
    await run('', unknown('redirect_refused'), {status: 307, headers: [
      'X-TripleBit-API-Version: 1','Content-Length: 0','Location: http://127.0.0.1:' + proxyText + '/trap']});
    await run('', unknown('unexpected_status'), {status: 204});
    await run('', unknown(), {drop: true});
    await run('', unknown('timeout'), {slow: true, client: new TripleBitBoundGraphWriter({...options, timeoutMs: 1500})});
    const problem = (status, code, outcome, expected) => run(JSON.stringify({
      code, message: token + rdf, write_outcome: outcome}), expected, {status});
    await problem(400, 'invalid_ground_batch', undefined, rejected(400, 'invalid_ground_batch'));
    await problem(403, 'forbidden', 'not_committed', rejected(403, 'forbidden'));
    await problem(400, 'invalid_ground_batch', 'unknown', unknown('unconfirmed_rejection'));
    await problem(503, 'append_outcome_unknown', 'unknown', unknown('append_outcome_unknown'));
    await problem(500, 'engine_error', undefined, unknown('server_error'));
    await run('{"code":"invalid_ground_batch","code":"invalid_ground_batch","message":"x"}',
      unknown('response_format'), {status: 400});
    const before = seen.length;
    assert.throws(() => new TripleBitBoundGraphWriter({port: options.port}), TypeError);
    assert.throws(() => new TripleBitBoundGraphWriter({...options, host: 'external.invalid'}), TypeError);
    assert.throws(() => new TripleBitBoundGraphWriter({...options, graph: 'urn:b'}), TypeError);
    await assert.rejects(writer.appendBoundGraph(rdf, {graph: 'urn:b'}), TypeError);
    await assert.rejects(writer.appendBoundGraph('\ud800'), TypeError);
    await assert.rejects(writer.appendBoundGraph(new Uint8Array([255])), TypeError);
    await assert.rejects(writer.appendBoundGraph('é'.repeat(32769)), RangeError);
    await assert.rejects(writer.appendBoundGraph(new Uint8Array(65537)), RangeError);
    await assert.rejects(writer.appendBoundGraph(null), TypeError);
    assert.equal(seen.length, before);
    assert.equal(TripleBitReader.prototype.appendBoundGraph, undefined);
    assert.equal(TripleBitGraphReader.prototype.appendBoundGraph, undefined);
    assert.equal(TripleBitGraphWriter.prototype.appendBoundGraph, undefined);
    assert.equal(TripleBitBoundGraphWriter.prototype.createGraph, undefined);
    assert.equal(TripleBitBoundGraphWriter.prototype.ask, undefined);
  } finally {
    server.closeAllConnections();
    await new Promise(resolve => server.close(resolve));
  }
  console.log('Node bound append strict wire cases passed');
} else if (mode === 'live') {
  const port = Number(portText);
  const a = new TripleBitBoundGraphWriter({port, token});
  const b = new TripleBitBoundGraphWriter({port, token: other});
  assert.equal(await a.appendBoundGraph('<urn:s> <urn:p> "a" .\n'), 1n);
  assert.equal(await a.appendBoundGraph('<urn:s> <urn:p> "a" .\n'), 0n);
  assert.equal(await b.appendBoundGraph(new Uint8Array(Buffer.from('<urn:s> <urn:p> "b" .\n'))), 1n);
  await assert.rejects(a.appendBoundGraph('_:b <urn:p> "blank" .'), rejected(400, 'invalid_ground_batch'));
  await assert.rejects(new TripleBitGraphReader({port, token}).ask('ASK {}'));
  const lost = new TripleBitBoundGraphWriter({port: Number(proxyText), token});
  await assert.rejects(lost.appendBoundGraph('<urn:s> <urn:p> "lost" .\n'), unknown());
  console.log('Node bound append real writes and lost reply passed');
} else throw new Error('Unknown mode');
