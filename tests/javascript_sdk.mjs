import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitReader, TripleBitGraphReader, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [live, redirect, version, oversized, slow, truncated, scopedPort, diskPort] = process.argv.slice(2).map(Number);
const reader = new TripleBitReader({port: live});
const {variables, bindings: [row, ...rest]} = await reader.select(
  'SELECT ?s ?label ?n ?missing WHERE { GRAPH <urn:fixture> { ?s <urn:label> ?label ; <urn:n> ?n . OPTIONAL { ?s <urn:missing> ?missing } } }');
assert.deepEqual(variables, ['s', 'label', 'n', 'missing']);
assert.deepEqual(rest, []);
assert.deepEqual(row.s, {type: 'uri', value: 'urn:part'});
assert.deepEqual(row.label, {type: 'literal', value: 'révision 中文', 'xml:lang': 'fr'});
assert.deepEqual(row.n, {type: 'literal', value: '0007', datatype: 'http://www.w3.org/2001/XMLSchema#integer'});
assert.equal(Object.hasOwn(row, 'missing'), false);
assert.equal(await reader.ask('ASK { GRAPH <urn:fixture> { <urn:part> <urn:label> ?label } }'), true);
assert.equal(await reader.ask('ASK { GRAPH <urn:other> { <urn:part> <urn:label> ?label } }'), false);
assert.deepEqual(await reader.select('SELECT ?s WHERE { GRAPH <urn:other> { ?s <urn:label> ?label } }'),
                 {variables: ['s'], bindings: []});

const ask = 'ASK { ?s ?p ?o }';
const hasCode = (code, status = null) => error =>
  error instanceof TripleBitReadError && error.code === code && error.status === status;
await assert.rejects(reader.select(ask), hasCode('response_format'));
await assert.rejects(reader.ask('not a query'), hasCode('http_status', 400));
await assert.rejects(reader.ask('é'.repeat(40000)), RangeError);
await assert.rejects(new TripleBitReader({port: redirect}).ask(ask), hasCode('http_status', 307));
await assert.rejects(new TripleBitReader({port: version}).ask(ask), hasCode('version_mismatch', 200));
await assert.rejects(new TripleBitReader({port: oversized}).ask(ask), hasCode('response_too_large', 200));
await assert.rejects(new TripleBitReader({port: slow, timeoutMs: 350}).ask(ask), hasCode('timeout'));
await assert.rejects(new TripleBitReader({port: truncated}).ask(ask), hasCode('transport'));
assert.throws(() => new TripleBitReader({port: 'http://example.invalid:7878'}), RangeError);
console.log('Node.js SDK verified on real managed SELECT and ASK; bounded responses, timeout and loopback transport');

const encoded = 'https://example.invalid/café?q=a+b&keep=%2B#片';
const choose = {defaultGraphUris: ['urn:fixture', encoded], namedGraphUris: ['urn:other']};
for (const port of [live, diskPort]) {
  const managed = new TripleBitReader({port});
  // An HTTP-shaped local graph name must round-trip exactly, not be resolved
  // externally or split on its form delimiters.
  const result = await managed.select('SELECT ?s ?label WHERE { ?s <urn:label> ?label } ORDER BY ?s', choose);
  assert.deepEqual(result.bindings, [
    {s: {type: 'uri', value: 'urn:encoded'}, label: {type: 'literal', value: 'encoded'}},
    {s: {type: 'uri', value: 'urn:part'}, label: {type: 'literal', value: 'révision 中文', 'xml:lang': 'fr'}},
  ]);
  assert.equal(await managed.ask('ASK { GRAPH <urn:other> { <urn:private> <urn:p> ?o } }', choose), true);
  assert.equal(await managed.ask('ASK { GRAPH <urn:fixture> { ?s ?p ?o } }', choose), false);
  assert.equal(await managed.ask('ASK FROM <urn:other> { <urn:part> <urn:label> ?o }', choose), true);
  assert.equal(await managed.ask('ASK FROM NAMED <urn:fixture> { GRAPH <urn:fixture> { ?s ?p ?o } }', choose), false);
  assert.equal(await managed.ask('ASK { <urn:fallback> ?p ?o }', {namedGraphUris: ['urn:other']}), false);
  assert.equal(await managed.ask('ASK { <urn:fallback> ?p ?o }'), true);
  assert.equal(await managed.ask(ask, {defaultGraphUris: Array(16).fill('urn:fixture')}), true);
  assert.equal(await managed.ask(ask + '\n#' + 'é'.repeat(32000), choose), true);
  await assert.rejects(managed.ask(ask, {defaultGraphUris: ['urn:missing']}), hasCode('http_status', 400));
}
for (const port of [live, diskPort]) {
  const managed = new TripleBitReader({port});
  assert.equal(await managed.getGraph(), '<urn:fallback> <urn:label> "ordinary default" .\n');
  assert.equal(await managed.getGraph(encoded), '<urn:encoded> <urn:label> "encoded" .\n');
  assert.equal(await managed.getGraph('urn:node-gsp:empty'), '');
  await assert.rejects(managed.getGraph('urn:node-gsp:missing'), hasCode('graph_not_found', 404));
}
for (const port of [live, diskPort]) {
  const managed = new TripleBitReader({port});
  const {version: reviewed} = await managed.listGraphs();
  const stale = reviewed === '1-2' ? '1-3' : '1-2';
  assert.equal(await managed.getGraph(encoded, {version: reviewed}), '<urn:encoded> <urn:label> "encoded" .\n');
  assert.equal(await managed.getGraph('urn:node-gsp:empty', {version: reviewed}), '');
  assert.equal(await managed.getGraph(null, {version: reviewed}), '<urn:fallback> <urn:label> "ordinary default" .\n');
  await assert.rejects(managed.getGraph('urn:node-gsp:missing', {version: reviewed}), hasCode('graph_not_found', 404));
  await assert.rejects(managed.getGraph(encoded, {version: stale}), hasCode('stale_dataset', 409));
}
let stubCalls = 0;
const stub = createServer((req, res) => {
  stubCalls++;
  assert.equal(req.headers['x-triplebit-expect-version'], '1-2');
  assert.equal(req.method, 'GET');
  const headers = {'Content-Type': 'application/n-triples', 'X-TripleBit-API-Version': '1'};
  if (req.url.endsWith('mismatch')) headers['X-TripleBit-Dataset-Version'] = '1-3';
  if (req.url.endsWith('duplicate')) headers['X-TripleBit-Dataset-Version'] = ['1-2', '1-2'];
  res.writeHead(200, headers);
  res.end('<urn:z> <urn:p> <urn:o> .\n');
});
await new Promise(resolve => stub.listen(0, '127.0.0.1', resolve));
try {
  const client = new TripleBitReader({port: stub.address().port});
  for (const bad of [null, [], {version: null}, {version: '1-2\n'}, {graph: 'urn:outside'}]) {
    await assert.rejects(client.getGraph(null, bad), TypeError);
  }
  for (const graph of ['urn:legacy', 'urn:mismatch', 'urn:duplicate']) {
    await assert.rejects(client.getGraph(graph, {version: '1-2'}), hasCode('response_format', 200));
  }
  assert.equal(stubCalls, 3, 'invalid options are rejected before transport');
} finally {
  await new Promise(resolve => stub.close(resolve));
}
console.log('Node.js Graph Store verifies exact dataset versions and rejects stale or unconfirmed reads');
await assert.rejects(new TripleBitReader({port: redirect}).getGraph(), hasCode('http_status', 307));
await assert.rejects(new TripleBitReader({port: oversized}).getGraph(), hasCode('response_too_large', 200));
await assert.rejects(new TripleBitReader({port: truncated}).getGraph(), hasCode('transport'));
console.log('Node.js Graph Store reads exactly one graph, distinguishes missing and empty, and rejects incomplete documents');

const unopened = new TripleBitReader({port: redirect});
for (const invalid of [1, '', 'relative', '<urn:fixture>', 'urn:a b', 'urn:a\uD800']) {
  await assert.rejects(unopened.getGraph(invalid), TypeError);
}
await assert.rejects(unopened.ask(ask, choose), hasCode('http_status', 307));
const evidence = {graph: 'urn:fixture', text: 'bearing'};
await assert.rejects(unopened.retrieveKeyword(evidence), hasCode('http_status', 307));
await assert.rejects(unopened.retrieve({graph: evidence.graph, vector: [1, 0]}), hasCode('http_status', 307));
for (const invalid of [null, {text: 'bearing'}, {...evidence, graph: '<urn:fixture>'},
  {...evidence, text: '\uD800'}, {...evidence, text: 'a\0b'}, {...evidence, filter: 'bad\n'},
  {...evidence, vector: [1]}, {...evidence, expand: 'urn:p'}, {...evidence, token: 'never sent'}]) {
  await assert.rejects(unopened.retrieveKeyword(invalid), TypeError);
}
await assert.rejects(unopened.retrieveKeyword({...evidence, text: '泵'.repeat(3000)}), RangeError);
await assert.rejects(unopened.retrieveKeyword({...evidence, limit: 33}), RangeError);
for (const bad of [null, [], {namedGraphURI: ['urn:fixture']}, {defaultGraphUris: 'urn:fixture'},
  {defaultGraphUris: [1]}, {defaultGraphUris: Array(1)}, {namedGraphUris: ['relative']},
  {namedGraphUris: ['urn:x\nurn:y']}, {namedGraphUris: ['urn:x\uD800']},
  {namedGraphUris: ['urn:' + 'é'.repeat(1023)]}]) {
  await assert.rejects(unopened.ask(ask, bad), TypeError);
}
for (const bad of [{}, {defaultGraphUris: [], namedGraphUris: []},
  {defaultGraphUris: Array(16).fill('urn:fixture'), namedGraphUris: ['urn:other']}]) {
  await assert.rejects(unopened.ask(ask, bad), RangeError);
}
await assert.rejects(unopened.ask('\uD800', choose), TypeError);
console.log('Node.js scoped SELECT and ASK preserve exact graph names, override FROM, and reject invalid scopes before transport');

const token = process.env.TRIPLEBIT_TEST_GRAPH_TOKEN;
delete process.env.TRIPLEBIT_TEST_GRAPH_TOKEN;
const scoped = new TripleBitGraphReader({port: scopedPort, token});
const scopedSelect = 'SELECT ?s ?label ?missing WHERE { ?s <urn:label> ?label . OPTIONAL { ?s <urn:missing> ?missing } }';
assert.equal(await scoped.selectTsv(scopedSelect), '?s\t?label\t?missing\n<urn:part>\t"révision 中文"@fr\t\n');
assert.equal(await scoped.selectTsv('SELECT ?s WHERE { ?s <urn:missing> ?o }'), '?s\n');
assert.equal(await scoped.ask(ask), true);
await assert.rejects(scoped.ask(ask, choose), TypeError);
await assert.rejects(scoped.selectTsv(scopedSelect, choose), TypeError);
assert.equal(await scoped.ask('ASK { <urn:private> <urn:p> ?o }'), false);
assert.equal(await scoped.ask('ASK { GRAPH <urn:fixture> { ?s ?p ?o } }'), false);
assert.equal(await scoped.ask('ASK { ?s <urn:missing> ?o }'), false);
await assert.rejects(scoped.selectTsv(ask), hasCode('response_format', 200));
await assert.rejects(scoped.ask(scopedSelect), hasCode('response_format', 200));
await assert.rejects(scoped.ask('ASK FROM <urn:other> { ?s ?p ?o }'), hasCode('http_status', 400));
await assert.rejects(new TripleBitGraphReader({port: live, token}).ask(ask), hasCode('http_status', 404));
await assert.rejects(new TripleBitReader({port: scopedPort}).ask(ask), hasCode('http_status', 401));
await assert.rejects(new TripleBitReader({port: scopedPort}).ask(ask, choose), hasCode('http_status', 401));
const otherToken = (token[0] === 'A' ? 'B' : 'A') + token.slice(1);
const denied = status => error =>
  hasCode('http_status', status)(error) && !String(error.stack).includes(token) &&
  !String(error.stack).includes(otherToken);
await assert.rejects(new TripleBitGraphReader({port: scopedPort, token: otherToken}).ask(ask), denied(401));
await assert.rejects(new TripleBitGraphReader({port: redirect, token}).ask(ask), denied(307));
assert.throws(() => new TripleBitGraphReader({port: live, token: token.slice(1) + '\n'}), TypeError);
assert.throws(() => new TripleBitGraphReader({port: live}), TypeError);
assert.equal(Object.keys(scoped).length, 0);
console.log('Node.js graph query verified with an actual local v4 credential; exact TSV, ASK and bound graph scope');
