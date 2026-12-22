import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [port, version, stale, iri, state] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_OPERATOR;
const readToken = process.env.TB_SYNTHETIC_READ;
const operator = new TripleBitOperator({port: Number(port), token});
const code = (value, status) => error =>
  error instanceof TripleBitReadError && error.code === value && error.status === status;
const ready = graph => ({graph, ready: true, version, walSegments: 1n});
const missing = graph => ({graph, ready: false, reason: 'metadata_unavailable'});
assert.deepEqual(await operator.graphHealth({graph: iri, version}),
  state === 'selected_missing' ? missing(iri) : ready(iri));
assert.deepEqual(await operator.graphHealth({version}),
  state === 'other_missing' ? missing(null) : ready(null));
await assert.rejects(operator.graphHealth({graph: iri, version: stale}), code('stale_dataset', 409));
await assert.rejects(new TripleBitOperator({port: Number(port), token: readToken}).graphHealth(), code('http_status', 403));
if (state === 'healthy') {
  for (const options of [{graph: null}, {graph: 'relative'}, {graph: 'urn:x%zz'}, {graph: '<urn:x>'},
                         {version: 'bad'}, {unknown: true}]) {
    await assert.rejects(operator.graphHealth(options), TypeError);
  }
  const good = '{"status":"ready","scope":"single_graph","check":"metadata","graph":null,"version":"1-2","wal_segments":18446744073709551615}';
  const badHealth = '{"status":"not_ready","scope":"single_graph","check":"metadata","graph":null,"reason":"probe_busy"}';
  let response = good, status = 200, media = 'application/json', api = '1';
  const fixture = createServer((req, res) => {
    assert.equal(req.method, 'GET');
    assert.equal(req.url, '/v1/maintenance/health?graph=DEFAULT&version=1-2');
    assert.equal(req.headers.authorization, 'Bearer ' + token);
    res.writeHead(status, {'Content-Type': media, 'X-TripleBit-API-Version': api});
    res.end(response);
  });
  await new Promise(resolve => fixture.listen(0, '127.0.0.1', resolve));
  try {
    const client = new TripleBitOperator({port: fixture.address().port, token});
    const probe = () => client.graphHealth({version: '1-2'});
    assert.deepEqual(await probe(), {graph:null, ready:true, version:'1-2', walSegments:18446744073709551615n});
    for (const malformed of [
      good.replace('18446744073709551615','18446744073709551616'),
      good.replace('18446744073709551615','1.0'),
      good.replace('18446744073709551615','true'),
      good.replace('18446744073709551615','-1'),
      good.replace('"version":"1-2"','"version":"1-3"'),
      good.replace('"graph":null','"graph":"urn:other"'),
      good.replace('single_graph','all_graphs'),
      good.replace('metadata','integrity'),
      good.replace('"graph":null','"graph":null,"gr\\u0061ph":null'),
      badHealth,
    ]) {
      response = malformed;
      await assert.rejects(probe(), code('response_format', 200));
    }
    status = 503;
    for (const reason of ['metadata_unavailable','probe_timeout','probe_busy','probe_failed']) {
      response = badHealth.replace('probe_busy',reason);
      assert.deepEqual(await probe(), {graph:null, ready:false, reason});
    }
    for (const malformed of [good, badHealth.replace('probe_busy','other'),
      badHealth.replace('"graph":null','"graph":"urn:other"'),
      badHealth.replace('"reason":','"version":"1-2","reason":'),
      badHealth.replace('"reason":','"wal_segments":0,"reason":'),
      badHealth.replace('"reason":','"reason":"probe_busy","reason":'),
      '{"code":"unavailable"}']) {
      response = malformed;
      await assert.rejects(probe(), code('response_format', 503));
    }
    response = badHealth + ' '.repeat(8192);
    await assert.rejects(probe(), code('response_too_large', 503));
    response = badHealth; media = 'text/plain';
    await assert.rejects(probe(), code('response_format', 503));
    media = 'application/json'; api = '2';
    await assert.rejects(probe(), code('version_mismatch', 503));
    api = '1'; status = 307;
    await assert.rejects(probe(), code('http_status', 307));
  } finally {
    await new Promise(resolve => fixture.close(resolve));
  }
}
console.log('Node operator scoped graph readiness: ' + state);
