import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {TripleBitAuthenticatedReader, TripleBitReader, TripleBitOperator, TripleBitGraphReader,
  TripleBitGraphExporter, TripleBitGraphWriter, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [mode, rawPort, path] = process.argv.slice(2);
const port = Number(rawPort), token = process.env.TB_SYNTHETIC_TOKEN, ca = readFileSync(path, 'utf8');
const options = {port, token, tls: true, ca};
const client = new TripleBitAuthenticatedReader(options);
const failure = e => e instanceof TripleBitReadError && !e.message.includes(token);
if (mode === 'live') {
  for (const Unsupported of [TripleBitReader]) {
    assert.throws(() => new Unsupported(options), TypeError);
  }
  assert.throws(() => new TripleBitAuthenticatedReader({port, token, ca}), TypeError);
  assert.throws(() => new TripleBitGraphWriter({port,tls:true,ca}), TypeError);
  await assert.rejects(new TripleBitOperator(options).listQueries(), e => failure(e) && e.status === 403);
  await assert.rejects(new TripleBitGraphReader(options).ask('ASK {}'), e => failure(e) && e.status === 404);
  await assert.rejects(new TripleBitGraphExporter(options).exportBoundGraph(), e => failure(e) && e.status === 404);
  assert.throws(() => new TripleBitAuthenticatedReader({...options, rejectUnauthorized: false}), TypeError);
  assert.equal(await client.ask('ASK { <urn:default> <urn:p> "default" }'), true);
  const rows = await client.select('SELECT ?x WHERE { <urn:start> <urn:step> ?x }',
    {defaultGraphUris: ['urn:orders']});
  assert.deepEqual(rows.bindings, [{x: {type: 'uri', value: 'urn:middle'}}]);
  const page = await client.listGraphs();
  const graph = await client.getGraph('urn:orders', {version: page.version});
  const queryGraph = await client.graph('CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }',
    {defaultGraphUris: ['urn:orders']});
  assert.deepEqual(queryGraph.trim().split('\n').sort(), graph.trim().split('\n').sort());
  const plan = await client.explain('SELECT ?s WHERE { ?s <urn:p> ?o }');
  const route = await client.shortestPath('urn:start', 'urn:goal',
    {graph: 'urn:orders', predicates: ['urn:step'], version: page.version});
  assert.equal(route.status, 'found');
  const nearby = await client.neighborhood('urn:start',
    {graph: 'urn:orders', predicates: ['urn:step'], version: page.version});
  assert.equal(nearby.edges.length, 2);
  console.log(JSON.stringify({graph, plan, version: page.version, graphs: page.graphs, hops: route.edges.length}));
} else if (mode === 'default') {
  assert.equal(await new TripleBitAuthenticatedReader({port, token, tls: true}).ask('ASK {}'), true);
} else if (mode === 'untrusted') {
  await assert.rejects(new TripleBitAuthenticatedReader({port, token, tls: true}).ask('ASK {}'),
    e => failure(e) && e.code === 'transport');
} else if (mode === 'wrong') {
  await assert.rejects(client.ask('ASK {}'), e => failure(e) && e.code === 'transport');
} else if (mode === 'redirect') {
  for (const request of [
    () => client.ask('ASK {}'), () => client.explain('ASK {}'), () => client.listGraphs(),
    () => client.getGraph(), () => client.shortestPath('urn:a', 'urn:b'), () => client.neighborhood('urn:a')
  ]) await assert.rejects(request(), e => failure(e) && e.status === 307);
} else throw new Error('unexpected fixture mode');
