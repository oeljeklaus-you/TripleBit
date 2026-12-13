import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {TripleBitGraphReader, TripleBitReadError, TripleBitReader} from '../sdk/javascript/client.mjs';

const [phase, saved, iri, eagerPort, diskPort, redirectPort, invalidPort, invalidNeighborhoodPort] = process.argv.slice(2);
const reader = port => new TripleBitReader({port: Number(port)});
const db = reader(eagerPort);
const disk = reader(diskPort);
const error = (code, status) => e => e instanceof TripleBitReadError && e.code === code && e.status === status;

if (phase === 'initial') {
  const first = await db.listGraphs({limit: 1});
  assert.deepEqual(first.graphs, [null]);
  assert.deepEqual(first.nextCursor, {version: first.version, offset: 1});
  assert.deepEqual(await disk.listGraphs({limit: 1}), first);
  const remaining = await db.listGraphs({limit: 2, cursor: first.nextCursor});
  assert.deepEqual(remaining, {version: first.version, graphs: [iri, 'urn:empty'], nextCursor: null});
  const all = await db.listGraphs();
  assert.deepEqual(all.graphs, [null, iri, 'urn:empty']);
  assert.deepEqual(await db.listGraphs({cursor: {version: all.version, offset: 3}}),
    {version: all.version, graphs: [], nextCursor: null});
  assert.equal(await db.ask('ASK { <urn:part> <urn:label> "visible" }',
    {defaultGraphUris: [remaining.graphs[0]]}), true);
  assert.equal(await db.ask('ASK { GRAPH <urn:empty> {} }', {namedGraphUris: ['urn:empty']}), true);
  await assert.rejects(reader(redirectPort).listGraphs(), error('http_status', 307));
  const invalid = reader(invalidPort);
  for (const options of [{limit: 1}, {limit: 2}, {limit: 3, cursor: {version: '1-2', offset: 1}},
    {limit: 4, cursor: {version: '1-2', offset: 1}}]) {
    await assert.rejects(invalid.listGraphs(options), error('response_format', 200));
  }
  await assert.rejects(invalid.listGraphs({limit: 5, cursor: {version: '1-2', offset: 1}}), error('http_status', 409));
  for (const options of [{limit: 0}, {limit: 101}, {limit: 1.5}, {cursor: {offset: 1}},
    {cursor: {version: '1-2\n', offset: 1}}, {cursor: {version: '1-2', offset: 0}},
    {cursor: {version: '1-2', offset: Number.MAX_SAFE_INTEGER + 1}}, {token: 'not-a-catalog-option'}]) {
    await assert.rejects(invalid.listGraphs(options), e => e instanceof TypeError || e instanceof RangeError);
  }
  assert.equal(typeof new TripleBitGraphReader({port: Number(eagerPort), token: 'a'.repeat(43)}).listGraphs, 'undefined');
  const scope = {graph: iri, predicates: ['<urn:chain>'], maxHops: 2, version: first.version};
  const view = await db.neighborhood('<urn:start>', scope);
  assert.deepEqual(await disk.neighborhood('urn:start', scope), view);
  assert.equal(view.root, '<urn:start>');
  assert.equal(view.version, first.version);
  assert.equal(view.truncated, false);
  assert.deepEqual(view.edges.map(edge => edge.hop), [1, 2]);
  const blank = view.edges[0].neighbor;
  assert.match(blank, /^_:/u);
  assert.deepEqual(view.edges, [
    {graph: '<' + iri + '>', subject: '<urn:start>', predicate: '<urn:chain>', object: blank,
     neighbor: blank, direction: 'out', hop: 1},
    {graph: '<' + iri + '>', subject: blank, predicate: '<urn:chain>', object: '"leaf"@en',
     neighbor: '"leaf"@en', direction: 'out', hop: 2},
  ]);
  const centered = await disk.neighborhood(blank, scope);
  assert.equal(centered.root, blank);
  assert.deepEqual(centered.edges, [{...view.edges[1], hop: 1}]);
  assert.equal((await db.neighborhood('urn:start', {...scope, maxEdges: 1})).truncated, true);
  const one = await db.neighborhood('urn:start', {maxHops: 1});
  assert.deepEqual(one.edges.map(x => [x.graph, x.neighbor]), [[null, '<urn:default-child>']]);
  const incoming = await db.neighborhood('urn:start', {direction: 'in', maxHops: 1});
  assert.deepEqual(incoming.edges.map(x => [x.direction, x.neighbor]), [['in', '<urn:up>']]);
  const both = await db.neighborhood('urn:start', {direction: 'both', maxHops: 1});
  assert.deepEqual(new Set(both.edges.map(x => x.neighbor)), new Set(['<urn:default-child>', '<urn:up>']));
  const allGraphs = await disk.neighborhood('urn:start', {allGraphs: true, predicates: ['urn:chain'], maxHops: 1});
  assert.deepEqual(new Set(allGraphs.edges.map(x => x.graph)), new Set([null, '<' + iri + '>']));
  assert.deepEqual((await db.neighborhood('urn:start', {graph: 'urn:empty'})).edges, []);
  await assert.rejects(reader(redirectPort).neighborhood('urn:start'), error('http_status', 307));
  const invalidNeighborhood = reader(invalidNeighborhoodPort);
  for (const options of [{maxEdges: 1}, {maxEdges: 2, version: '1-2'}, {maxEdges: 3},
    {maxEdges: 4}, {maxEdges: 6}, {maxEdges: 7, predicates: ['urn:chosen']}]) {
    await assert.rejects(invalidNeighborhood.neighborhood('urn:start', options), error('response_format', 200));
  }
  await assert.rejects(invalidNeighborhood.neighborhood('urn:start', {maxEdges: 5}), error('http_status', 409));
  const argumentError = e => e instanceof TypeError || e instanceof RangeError;
  for (const options of [{graph: iri, allGraphs: true}, {direction: 'sideways'}, {maxHops: 65}, {maxEdges: 0},
    {predicates: ['urn:chain', '<urn:chain>']}, {predicates: 'urn:chain'}, {predicates: Array(1)},
    {version: '1-2\n'}, {token: 'no'},
    {predicates: Array.from({length: 8}, (_, i) => 'urn:' + i + '%'.repeat(600))}]) {
    await assert.rejects(invalidNeighborhood.neighborhood('urn:start', options), argumentError);
  }
  await assert.rejects(invalidNeighborhood.neighborhood(blank), argumentError);
  await assert.rejects(invalidNeighborhood.neighborhood('<relative>'), argumentError);
  assert.equal(typeof new TripleBitGraphReader({port: Number(eagerPort), token: 'a'.repeat(43)}).neighborhood, 'undefined');
  writeFileSync(saved, JSON.stringify({cursor: first.nextCursor, blank}));

} else {
  assert.equal(phase, 'stale');
  const {cursor, blank} = JSON.parse(readFileSync(saved, 'utf8'));
  for (const client of [db, disk]) {
    await assert.rejects(client.listGraphs({cursor}), error('stale_dataset', 409));
    await assert.rejects(client.neighborhood(blank, {graph: iri, version: cursor.version}), error('stale_dataset', 409));
    const freshView = await client.neighborhood('urn:start', {graph: iri, predicates: ['urn:chain']});
    assert.notEqual(freshView.version, cursor.version);
    assert.deepEqual(freshView.edges.map(edge => edge.hop), [1, 2]);
    const fresh = await client.listGraphs({cursor: null});
    assert.notEqual(fresh.version, cursor.version);
    assert.deepEqual(fresh.graphs, [null, iri, 'urn:new']);
  }
}
