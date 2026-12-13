import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {TripleBitGraphReader, TripleBitReadError, TripleBitReader} from '../sdk/javascript/client.mjs';

const [phase, tokenFile, iri, eager, disk, redirect, invalid] = process.argv.slice(2);
const reader = port => new TripleBitReader({port: Number(port)});
const expectedError = (code, status) => error =>
  error instanceof TripleBitReadError && error.code === code && error.status === status;
const graph = '<' + iri + '>';
const step = '<urn:step>';

if (phase === 'initial') {
  const db = reader(eager);
  const preferred = {graph: iri, predicates: [step], maxHops: 2};
  const found = await db.shortestPath('urn:start', '<urn:target>', preferred);
  assert.equal(found.source, '<urn:start>');
  assert.equal(found.target, '<urn:target>');
  assert.match(found.version, /^[0-9]+-[0-9]+$/u);
  assert.equal(found.status, 'found');
  assert.equal(found.examinedEdges, 2);
  const blank = found.edges[0].neighbor;
  assert.match(blank, /^_:/u);
  assert.deepEqual(found.edges, [
    {graph, subject: '<urn:start>', predicate: step, object: blank, neighbor: blank, direction: 'out'},
    {graph, subject: blank, predicate: step, object: '<urn:target>', neighbor: '<urn:target>', direction: 'out'},
  ]);
  assert.deepEqual(await reader(disk).shortestPath('urn:start', 'urn:target', {...preferred, version: found.version}),
    found);

  for (const client of [db, reader(disk)]) {
    const short = await client.shortestPath('urn:start', 'urn:target', {graph: iri});
    assert.equal(short.edges.length, 1);
    assert.equal(short.edges[0].predicate, '<urn:ignore>');
    const fromBlank = await client.shortestPath(blank, 'urn:target', {...preferred, version: found.version});
    assert.deepEqual(fromBlank.edges, [found.edges[1]]);
    const toBlank = await client.shortestPath('urn:target', blank,
      {...preferred, direction: 'in', version: found.version});
    assert.deepEqual(toBlank.edges, [{...found.edges[1], direction: 'in', neighbor: blank}]);
    const mixed = await client.shortestPath('urn:start', 'urn:hook',
      {allGraphs: true, direction: 'both', predicates: [step]});
    assert.equal(mixed.status, 'found');
    assert.deepEqual(mixed.edges.map(edge => [edge.graph, edge.direction, edge.neighbor]), [
      [graph, 'out', blank], ['<urn:next>', 'out', '<urn:end>'], ['<urn:next>', 'in', '<urn:hook>'],
    ]);
    assert.deepEqual((await client.shortestPath('urn:start', 'urn:default-end')).edges, [
      {graph: null, subject: '<urn:start>', predicate: '<urn:default>', object: '<urn:default-end>',
       neighbor: '<urn:default-end>', direction: 'out'},
    ]);
    for (const [from, to, options, status] of [
      ['urn:start', 'urn:target', {}, 'unreachable'],
      ['urn:start', 'urn:end', {graph: iri}, 'unreachable'],
      ['urn:start', 'urn:target', {...preferred, maxHops: 1}, 'hop_limit'],
      ['urn:start', 'urn:target', {...preferred, maxEdges: 1}, 'edge_limit'],
      ['urn:start', 'urn:start', {graph: iri, predicates: ['urn:unused']}, 'found'],
      ['urn:not-present', 'urn:not-present', {graph: iri}, 'unreachable'],
    ]) {
      const result = await client.shortestPath(from, to, options);
      assert.equal(result.status, status);
      assert.deepEqual(result.edges, []);
    }
    await assert.rejects(client.shortestPath('urn:start', 'urn:target', {graph: 'urn:missing'}),
      expectedError('http_status', 404));
  }

  await assert.rejects(reader(redirect).shortestPath('urn:start', 'urn:target'), expectedError('http_status', 307));
  const bad = reader(invalid);
  for (let maxEdges = 1; maxEdges <= 15; maxEdges++) {
    const options = {maxEdges};
    if (maxEdges === 2) options.version = '1-2';
    if (maxEdges === 7) options.predicates = ['urn:chosen'];
    const [code, status] = maxEdges === 5 ? ['http_status', 409] : maxEdges === 15
      ? ['stale_dataset', 409] : ['response_format', 200];
    await assert.rejects(bad.shortestPath('urn:start', 'urn:target', options), expectedError(code, status));
  }
  const invalidArgument = e => e instanceof TypeError || e instanceof RangeError;
  for (const [from, to, options] of [
    [blank, 'urn:target'], ['urn:start', blank], ['urn:start', '"literal"'],
    ['relative', 'urn:target'], ['urn:start', 'relative'], ['urn:start', 'urn:target', {version: '1-2\n'}],
    ['urn:start', 'urn:target', {graph: iri, allGraphs: true}], ['urn:start', 'urn:target', {maxHops: 65}],
    ['urn:start', 'urn:target', {maxEdges: 0}], ['urn:start', 'urn:target', {predicates: [step, 'urn:step']}],
    ['urn:start', 'urn:target', {predicates: Array.from({length: 8}, (_, i) => 'urn:' + i + '%'.repeat(500))}],
    ['urn:start', 'urn:target', {token: 'not-an-option'}],
  ]) await assert.rejects(bad.shortestPath(from, to, options), invalidArgument);
  assert.equal(typeof TripleBitGraphReader.prototype.shortestPath, 'undefined');
  writeFileSync(tokenFile, JSON.stringify({blank, version: found.version}));
} else {
  assert.equal(phase, 'stale');
  const {blank, version} = JSON.parse(readFileSync(tokenFile, 'utf8'));
  for (const port of [eager, disk]) {
    const db = reader(port);
    await assert.rejects(db.shortestPath(blank, 'urn:target', {graph: iri, version}), expectedError('stale_dataset', 409));
    const next = await db.shortestPath('urn:start', 'urn:target', {graph: iri});
    assert.equal(next.status, 'found');
    assert.notEqual(next.version, version);
  }
}
