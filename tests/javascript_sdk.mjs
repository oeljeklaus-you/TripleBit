import assert from 'node:assert/strict';
import {TripleBitReader, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [live, redirect, version, oversized, slow, truncated] = process.argv.slice(2).map(Number);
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
