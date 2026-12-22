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
assert.throws(() => new TripleBitOperator({port: Number(port)}), TypeError);
await assert.rejects(operator.walInventory({limit: 101}), RangeError);
await assert.rejects(operator.walInventory({cursor: {version: '1-2', offset: 0}}), TypeError);

const valid = '{"version":"1-2","graphs":[null,"urn:hot"],"wal_segments":[0,2],'+
              '"wal_logical_bytes":[0,18446744073709551615],"next_offset":null}';
let response = valid;
let redirect = false;
let received = 0;
const fixture = createServer((req, res) => {
  received++;
  assert.equal(req.method, 'GET');
  assert.equal(req.url, '/v1/maintenance/wal?limit=50');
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
  const before = received;
  redirect = true;
  await assert.rejects(client.walInventory(), code('http_status', 307));
  assert.equal(received, before + 1);
} finally {
  await new Promise(resolve => fixture.close(resolve));
}
console.log('Node operator WAL inventory matches real CLI bytes, rejects stale and unauthorized, preserves uint64 and refuses malformed or redirected responses');
