import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitReader, TripleBitGraphReader, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [port, phase, version, disabled] = process.argv.slice(2);
const reader = new TripleBitReader({port: Number(port)});
const query = {graph: 'urn:evidence', text: 'bearing', filter: 'published', limit: 1};
const hasError = (code, status) => err =>
  err instanceof TripleBitReadError && err.code === code && err.status === status;

if (phase === 'stale') {
  await assert.rejects(reader.retrieveKeyword(query), hasError('stale_evidence', 409));
} else {
  const reply = await reader.retrieveKeyword(query);
  assert.equal(reply.graph, '<urn:evidence>');
  assert.equal(reply.version, version);
  assert.equal(reply.hits.length, 1);
  const [hit] = reply.hits;
  assert.equal(hit.resource, '<urn:hit>');
  assert.equal(hit.textRank, 1);
  assert.deepEqual(hit.text, {subject: '<urn:hit>', predicate: '<urn:label>', object: '"bearing"'});
  assert.deepEqual(hit.source, {state: 'complete', reason: null, document: '<urn:doc>',
    revision: phase === 'initial' ? 'r1' : 'r2', representation: '<urn:rep>', start: 1, end: 3,
    quote: phase === 'initial' ? '😀轴' : '😀泵'});
}

if (phase === 'initial') {
  const broad = await reader.retrieveKeyword({graph: query.graph, text: query.text});
  const missing = broad.hits.find(hit => hit.resource === '<urn:missing>');
  assert.equal(broad.hits.length, 2);
  assert.equal(missing.source.state, 'missing');
  assert.ok(missing.source.reason);
  assert.equal(missing.source.quote, null);
  assert.deepEqual((await reader.retrieveKeyword({...query, limit: 0})).hits, []);
  assert.deepEqual((await reader.retrieveKeyword({...query, text: 'unmatched'})).hits, []);
  const defaultResult = await reader.retrieveKeyword({graph: null, text: 'bearing'});
  assert.equal(defaultResult.graph, null);
  assert.equal(defaultResult.version, version);
  assert.equal(defaultResult.hits[0].resource, '<urn:default>');
  await assert.rejects(reader.retrieveKeyword({...query, graph: 'urn:unregistered'}), hasError('http_status', 404));
  await assert.rejects(reader.retrieveKeyword({...query, filter: 'not_registered'}), hasError('http_status', 400));
  await assert.rejects(new TripleBitReader({port: Number(disabled)}).retrieveKeyword(query), hasError('http_status', 404));
  assert.equal(TripleBitGraphReader.prototype.retrieveKeyword, undefined);

  // Reject wrong graph, invented vector data and impossible Unicode spans before returning results.
  const {text, source} = broad.hits.find(hit => hit.resource === '<urn:hit>');
  const good = {graph: '<urn:evidence>', version, hits: [{resource: '<urn:hit>', score: 1,
    text_rank: 1, text: {...text, depth: 0}, vector_rank: 0, embedding: null, cosine: null,
    edges: [], paths: [], source}]};
  const replies = [
    [200, {...good, graph: '<urn:wrong>'}, 'response_format'],
    [200, {...good, hits: [{...good.hits[0], vector_rank: 1}]}, 'response_format'],
    [200, {...good, hits: [{...good.hits[0], source: {...source, end: 4}}]}, 'response_format'],
    [200, Buffer.from([0xff]), 'response_format'],
    [409, {code: 'query_cancelled', message: 'arbitrary remote message'}, 'http_status'],
  ];
  let sent = 0;
  const fake = createServer(async (req, res) => {
    assert.equal(req.url, '/v1/retrieve');
    assert.equal(req.method, 'POST');
    assert.equal(req.headers.authorization, undefined);
    const parts = [];
    for await (const chunk of req) parts.push(chunk);
    assert.deepEqual(JSON.parse(Buffer.concat(parts)), {...query, candidates: 32});
    const [status, payload] = replies[sent++];
    res.writeHead(status, {'Content-Type': 'application/json', 'X-TripleBit-API-Version': '1'});
    res.end(Buffer.isBuffer(payload) ? payload : JSON.stringify(payload));
  });
  await new Promise(resolve => fake.listen(0, '127.0.0.1', resolve));
  try {
    const client = new TripleBitReader({port: fake.address().port});
    for (const [status, _, code] of replies) {
      await assert.rejects(client.retrieveKeyword(query), err =>
        hasError(code, status)(err) && !String(err).includes('arbitrary remote message'));
    }
    assert.equal(sent, replies.length);
  } finally {
    await new Promise(resolve => fake.close(resolve));
  }
}
