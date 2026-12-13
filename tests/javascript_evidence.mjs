import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitReader, TripleBitGraphReader, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [port, phase, version, disabled] = process.argv.slice(2);
const reader = new TripleBitReader({port: Number(port)});
const query = {graph: 'urn:evidence', text: 'bearing', filter: 'published', limit: 1};
const ranked = {...query, vector: [1, 0], candidates: 1, vectorBudget: 1};
const hasError = (code, status) => err =>
  err instanceof TripleBitReadError && err.code === code && err.status === status;

if (phase === 'stale') {
  await assert.rejects(reader.retrieveKeyword(query), hasError('stale_evidence', 409));
  await assert.rejects(reader.retrieve(ranked), hasError('stale_evidence', 409));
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
  const hybrid = await reader.retrieve(ranked);
  assert.equal(hybrid.graph, reply.graph);
  assert.equal(hybrid.version, version);
  assert.equal(hybrid.hits.length, 1);
  const [combined] = hybrid.hits;
  assert.equal(combined.resource, hit.resource);
  assert.equal(combined.textRank, 1);
  assert.equal(combined.vectorRank, 1);
  assert.deepEqual(combined.text, hit.text);
  assert.deepEqual(combined.embedding, {subject: '<urn:hit>', predicate: '<urn:embedding>',
    object: '"[0.8,0.6]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON>'});
  assert.ok(Math.abs(combined.cosine - 0.8) < 1e-6);
  assert.deepEqual(combined.source, hit.source);
  assert.deepEqual((await reader.retrieve({...ranked, vectorBudget: 0})).hits, hybrid.hits);
  assert.deepEqual(Object.keys(hit), ['resource', 'score', 'textRank', 'text', 'source']);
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
  assert.equal(TripleBitGraphReader.prototype.retrieve, undefined);

  // Exact search finds the closer but unapproved resource; filtering before a
  // one-candidate window must still be able to return the approved result.
  const vector = await reader.retrieve({graph: query.graph, vector: [1, 0], limit: 1, candidates: 1});
  assert.equal(vector.version, version);
  assert.equal(vector.hits[0].resource, '<urn:nearest>');
  assert.equal(vector.hits[0].vectorRank, 1);
  assert.equal(vector.hits[0].cosine, 1);
  assert.equal(vector.hits[0].textRank, 0);
  assert.equal(vector.hits[0].text, null);
  const mixed = await reader.retrieve({graph: query.graph, text: query.text, vector: [1, 0]});
  assert.equal(mixed.hits.length, 3);
  const onlyText = mixed.hits.find(x => x.resource === '<urn:missing>');
  const onlyVector = mixed.hits.find(x => x.resource === '<urn:nearest>');
  assert.equal(onlyText.vectorRank, 0);
  assert.equal(onlyText.cosine, null);
  assert.equal(onlyText.embedding, null);
  assert.equal(onlyVector.textRank, 0);
  assert.equal(onlyVector.text, null);
  assert.ok(onlyVector.embedding);
  assert.deepEqual((await reader.retrieve({...ranked, limit: 0, candidates: 0})).hits, []);

  // Reject wrong graph, invented vector data and impossible Unicode spans before returning results.
  const {text, source} = broad.hits.find(hit => hit.resource === '<urn:hit>');
  const good = {graph: '<urn:evidence>', version, hits: [{resource: '<urn:hit>', score: 1,
    text_rank: 1, text: {...text, depth: 0}, vector_rank: 0, embedding: null, cosine: null,
    edges: [], paths: [], source}]};
  const rankedGood = {...good, hits: [{...good.hits[0], vector_rank: 1, cosine: 0.8,
    embedding: {subject: '<urn:hit>', predicate: '<urn:embedding>', object: '"[0.8,0.6]"', depth: 0}}]};
  const replies = [
    [200, {...good, graph: '<urn:wrong>'}, 'response_format'],
    [200, {...good, hits: [{...good.hits[0], vector_rank: 1}]}, 'response_format'],
    [200, {...good, hits: [{...good.hits[0], source: {...source, end: 4}}]}, 'response_format'],
    [200, Buffer.from([0xff]), 'response_format'],
    [409, {code: 'query_cancelled', message: 'arbitrary remote message'}, 'http_status'],
    [200, {...rankedGood, hits: [{...rankedGood.hits[0], cosine: 1.01}]}, 'response_format', true],
    [200, {...rankedGood, hits: [{...rankedGood.hits[0], embedding: null}]}, 'response_format', true],
  ];
  let sent = 0;
  const fake = createServer(async (req, res) => {
    assert.equal(req.url, '/v1/retrieve');
    assert.equal(req.method, 'POST');
    assert.equal(req.headers.authorization, undefined);
    const parts = [];
    for await (const chunk of req) parts.push(chunk);
    const [status, payload, _, multimodal] = replies[sent++];
    assert.deepEqual(JSON.parse(Buffer.concat(parts)), multimodal
      ? {...query, candidates: 1, vector: [1, 0], vector_budget: 1} : {...query, candidates: 32});
    res.writeHead(status, {'Content-Type': 'application/json', 'X-TripleBit-API-Version': '1'});
    res.end(Buffer.isBuffer(payload) ? payload : JSON.stringify(payload));
  });
  await new Promise(resolve => fake.listen(0, '127.0.0.1', resolve));
  try {
    const client = new TripleBitReader({port: fake.address().port});
    for (const vector of [null, [], new Array(2), [0, -0], [1, NaN], [1, Infinity], ['1'], [1e40],
      [1e-100, 1], Array(4097).fill(1), new Float32Array([1, 0])]) {
      await assert.rejects(client.retrieve({graph: query.graph, vector}), err =>
        err instanceof TypeError || err instanceof RangeError);
    }
    for (const invalid of [{...ranked, limit: 2}, {...ranked, candidates: 129}, {...ranked, vectorBudget: 100001},
      {...ranked, text: '   '}, {...query, vectorBudget: 1}, {...query, text: ''}]) {
      await assert.rejects(client.retrieve(invalid), err => err instanceof TypeError || err instanceof RangeError);
    }
    assert.equal(sent, 0);
    for (const [status, _, code, multimodal] of replies) {
      await assert.rejects(multimodal ? client.retrieve(ranked) : client.retrieveKeyword(query), err =>
        hasError(code, status)(err) && !String(err).includes('arbitrary remote message'));
    }
    assert.equal(sent, replies.length);
  } finally {
    await new Promise(resolve => fake.close(resolve));
  }
}
