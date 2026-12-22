import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFileSync} from 'node:fs';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [port, catalogPath, stale] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_OPERATOR;
const readToken = process.env.TB_SYNTHETIC_READ;
const expected = JSON.parse(readFileSync(catalogPath, 'utf8'));
const operator = new TripleBitOperator({port: Number(port), token});
const code = (value, status) => error =>
  error instanceof TripleBitReadError && error.code === value && error.status === status;
const first = await operator.walInventory({limit: 1});
assert.deepEqual(first, {version: expected.version,
  graphs: [{graph: null, walSegments: 1n, walLogicalBytes: BigInt(expected.wal_logical_bytes[0])}],
  nextCursor: {version: expected.version, offset: 1}});
const next = await operator.walInventory({limit: 2, cursor: first.nextCursor});
assert.deepEqual(next, {version: expected.version,
  graphs: [{graph: 'urn:empty', walSegments: 0n, walLogicalBytes: 0n},
           {graph: 'urn:hot', walSegments: 2n, walLogicalBytes: BigInt(expected.wal_logical_bytes[2])}],
  nextCursor: null});
await assert.rejects(operator.walInventory({cursor: {version: stale, offset: 1}}), code('stale_dataset', 409));
await assert.rejects(new TripleBitOperator({port: Number(port), token: readToken}).walInventory(), code('http_status', 403));
const preview = await operator.checkpointPlan({mode: 'wal', version: expected.version});
assert.deepEqual(preview, {version: expected.version, mode: 'wal', minWalSegments: 2,
  eligibleGraphs: [{graph: 'urn:hot', walSegments: 2n}], skippedGraphs: 2n,
  eligibleGraphLimit: 32, graphLimitExceeded: false});
assert.deepEqual(await operator.checkpointPlan({graph: 'DEFAULT', version: expected.version}), {
  version: expected.version, mode: 'full', minWalSegments: 1,
  eligibleGraphs: [{graph: null, walSegments: 1n}], skippedGraphs: 0n,
  eligibleGraphLimit: null, graphLimitExceeded: null});
await assert.rejects(operator.checkpointPlan({version: stale}), code('stale_dataset', 409));
await assert.rejects(new TripleBitOperator({port: Number(port), token: readToken}).checkpointPlan(), code('http_status', 403));
for (const bad of [{mode: 'execute'}, {mode: 'wal', minWalSegments: 1},
                   {graph: 'relative'}, {graph: 'urn:x%zz'}, {version: 'bad'}, {minWalSegments: true}]) {
  await assert.rejects(operator.checkpointPlan(bad), error => error instanceof RangeError || error instanceof TypeError);
}
assert.throws(() => new TripleBitOperator({port: Number(port)}), TypeError);
await assert.rejects(operator.walInventory({limit: 101}), RangeError);
await assert.rejects(operator.walInventory({cursor: {version: '1-2', offset: 0}}), TypeError);

const valid = '{"version":"1-2","graphs":[null,"urn:hot"],"wal_segments":[0,2],'+
              '"wal_logical_bytes":[0,18446744073709551615],"next_offset":null}';
let response = valid;
let redirect = false;
let checkpoint = false;
let received = 0;
const fixture = createServer((req, res) => {
  received++;
  assert.equal(req.method, 'GET');
  assert.equal(req.url, checkpoint ? '/v1/maintenance/checkpoint?mode=wal' : '/v1/maintenance/wal?limit=50');
  assert.equal(req.headers.authorization, 'Bearer ' + token);
  if (redirect) {
    res.writeHead(307, {Location: '/not-allowed'});
    res.end();
    return;
  }
  res.writeHead(200, {'Content-Type': 'application/json', 'X-TripleBit-API-Version': '1'});
  res.end(response);
});
await new Promise(resolve => fixture.listen(0, '127.0.0.1', resolve));
try {
  const client = new TripleBitOperator({port: fixture.address().port, token});
  assert.equal((await client.walInventory()).graphs[1].walLogicalBytes, 18446744073709551615n);
  for (const malformed of [
    valid.replace('18446744073709551615', '18446744073709551616'),
    valid.replace('"wal_segments":[0,2]', '"wal_segments":[0,true]'),
    valid.replace('"wal_segments":[0,2]', '"wal_segments":[0,2.0]'),
    valid.replace('"wal_segments":[0,2]', '"wal_segments":[0]'),
    valid.replace('"wal_logical_bytes":[0,', '"wal_logical_bytes":[1,'),
    valid.replace('"urn:hot"', 'null'),
    valid.replace('"urn:hot"', '"relative"'),
    valid.replace('"version":"1-2"', '"version":"1-2","version":"1-2"'),
    valid.replace('"version":"1-2"', '"version":"1-2","ver\\u0073ion":"1-2"'),
    valid.replace('"next_offset":null', '"next_offset":1'),
    valid.replace('"next_offset":null', '"unknown":null'),
  ]) {
    response = malformed;
    await assert.rejects(client.walInventory(), code('response_format', 200), malformed);
  }
  checkpoint = true;
  const plan = '{"scope":"wal_compaction_plan","version":"1-2","min_wal_segments":2,' +
    '"eligible_graphs":[{"graph":"urn:hot","wal_segments":18446744073709551615}],' +
    '"skipped_graphs":1,"eligible_graph_limit":32,"graph_limit_exceeded":false}';
  response = plan;
  assert.equal((await client.checkpointPlan({mode: 'wal'})).eligibleGraphs[0].walSegments, 18446744073709551615n);
  for (const malformed of [
    plan.replace('false', 'true'), plan.replace('wal_compaction_plan', 'checkpoint_plan'),
    plan.replace('"min_wal_segments":2', '"min_wal_segments":1'),
    plan.replace('"wal_segments":18446744073709551615', '"wal_segments":1'),
    plan.replace('"graph":"urn:hot"', '"graph":"urn:hot","graph":"urn:hot"'),
    plan.replace('"skipped_graphs":1', '"skipped_graphs":false'),
    plan.replace('"eligible_graph_limit":32', '"eligible_graph_limit":0'),
  ]) {
    response = malformed;
    await assert.rejects(client.checkpointPlan({mode: 'wal'}), code('response_format', 200), malformed);
  }
  checkpoint = false;
  const before = received;
  redirect = true;
  await assert.rejects(client.walInventory(), code('http_status', 307));
  assert.equal(received, before + 1);
} finally {
  await new Promise(resolve => fixture.close(resolve));
}
console.log('Node operator WAL inventory matches real CLI bytes, rejects stale and unauthorized, preserves uint64 and refuses malformed or redirected responses');
