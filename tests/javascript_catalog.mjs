import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {TripleBitGraphReader, TripleBitReadError, TripleBitReader} from '../sdk/javascript/client.mjs';

const [phase, saved, iri, eagerPort, diskPort, redirectPort, invalidPort] = process.argv.slice(2);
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
  writeFileSync(saved, JSON.stringify(first.nextCursor));
} else {
  assert.equal(phase, 'stale');
  const cursor = JSON.parse(readFileSync(saved, 'utf8'));
  for (const client of [db, disk]) {
    await assert.rejects(client.listGraphs({cursor}), error('stale_dataset', 409));
    const fresh = await client.listGraphs({cursor: null});
    assert.notEqual(fresh.version, cursor.version);
    assert.deepEqual(fresh.graphs, [null, iri, 'urn:new']);
  }
}
