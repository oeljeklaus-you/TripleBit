import {TripleBitGraphWriter, GraphCreationOutcomeUnknown, TripleBitWriteError} from '../sdk/javascript/client.mjs';
import {TripleBitGraphReader, TripleBitReader, TripleBitReadError} from '../sdk/javascript/client.mjs';
import type {EvidenceSource, GraphCatalogPage, NeighborhoodResult, RdfWitness, SelectResult, ShortestPathResult} from '../sdk/javascript/client.mjs';

// Strict compile-only fixture. Server I/O is covered by javascript_sdk.py.
const db = new TripleBitReader();
const dataset = {defaultGraphUris: ['urn:local']} as const;
const selected: SelectResult = await db.select('SELECT * WHERE { ?s ?p ?o }', dataset);
const ask: boolean = await db.ask('ASK { ?s ?p ?o }', {namedGraphUris: ['urn:local']});
const identified: boolean = await db.ask('ASK {}', undefined, {queryId: 'query-1'});
const identifiedScoped: SelectResult = await db.select('SELECT * WHERE { ?s ?p ?o }', dataset, {queryId: 'query-2'});
// @ts-expect-error Identifiers must be strings.
await db.ask('ASK {}', undefined, {queryId: 1});
void identified; void identifiedScoped;
const graphDocument: string = await db.getGraph('urn:local');
const pinnedGraph: string = await db.getGraph('urn:local', {version: '1-2'});
void pinnedGraph;
// @ts-expect-error version is an opaque string, not a number
await db.getGraph(null, {version: 1});
const label = selected.bindings[0]?.label;
const language: string | undefined = label?.type === 'literal' ? label['xml:lang'] : undefined;

const result = await db.retrieveKeyword({graph: null, text: 'bearing'});
for (const hit of result.hits) {
  const original: string = hit.text.object;
  const source: EvidenceSource = hit.source;
  if (source.state === 'complete') {
    const quote: string = source.quote;
    const from: number = source.start;
    const reason: null = source.reason;
  } else {
    const quote: null = source.quote;
    const reason: string = source.reason;
    // @ts-expect-error Incomplete sources do not have quote text.
    source.quote.trim();
  }
  // @ts-expect-error Keyword-only results do not have vector metadata.
  hit.vectorRank;
}

const graphs: GraphCatalogPage = await db.listGraphs({limit: 1});
const firstGraph: string | null | undefined = graphs.graphs[0];
if (graphs.nextCursor !== null) {
  const next: GraphCatalogPage = await db.listGraphs({cursor: graphs.nextCursor, limit: 25});
}
// @ts-expect-error An offset must carry its version token.
await db.listGraphs({cursor: {offset: 1}});
// @ts-expect-error The version needs an explicit offset.
await db.listGraphs({cursor: {version: '1-2'}});

const neighborhood: NeighborhoodResult = await db.neighborhood('urn:start',
  {graph: 'urn:local', predicates: ['urn:edge'] as const, maxHops: 2, direction: 'both', version: graphs.version});
const hop: number | undefined = neighborhood.edges[0]?.hop;
const across: NeighborhoodResult = await db.neighborhood('urn:start', {allGraphs: true});
// @ts-expect-error Graph scopes are exclusive.
await db.neighborhood('urn:start', {allGraphs: true, graph: 'urn:local'});
// @ts-expect-error Only out, in and both are valid.
await db.neighborhood('urn:start', {direction: 'sideways'});

const path: ShortestPathResult = await db.shortestPath('urn:start', 'urn:end',
  {allGraphs: true, predicates: ['urn:edge'] as const, direction: 'in', version: graphs.version});
if (path.status === 'found') {
  const graphOfFirstEdge: string | null | undefined = path.edges[0]?.graph;
  const direction: 'in' | 'out' | undefined = path.edges[0]?.direction;
} else {
  const empty: [] = path.edges;
}
// @ts-expect-error Both endpoint arguments are required.
await db.shortestPath('urn:start');
// @ts-expect-error Named and all-graphs scope are mutually exclusive.
await db.shortestPath('urn:start', 'urn:end', {graph: 'urn:local', allGraphs: true});
// @ts-expect-error Path endpoint arguments must be strings.
await db.shortestPath('urn:start', 3);

const vector = [0.3, 0.7] as const;
const ranked = await db.retrieve({graph: 'urn:local', vector, limit: 7});
await db.retrieve({graph: null, text: 'bearing', vector, candidates: 20, vectorBudget: 100});
await db.retrieve({graph: null, text: 'bearing', vectorBudget: 0});
for (const hit of ranked.hits) {
  if (hit.embedding === null) {
    const cosine: null = hit.cosine;
    const text: RdfWitness = hit.text;
  } else {
    const cosine: number = hit.cosine;
    const term: string = hit.embedding.object;
  }
}

const graphReader = new TripleBitGraphReader({token: 'compile-only'});
const raw: string = await graphReader.selectTsv('SELECT * WHERE { ?s ?p ?o }');
const allowed: boolean = await graphReader.ask('ASK { ?s ?p ?o }', undefined);
try {
  await graphReader.ask('ASK { ?s ?p ?o }');
} catch (err: unknown) {
  if (err instanceof TripleBitReadError) {
    const code: string = err.code;
    const status: number | null = err.status;
  }
}

import {TripleBitGraphExporter} from '../sdk/javascript/client.mjs';
const exporter = new TripleBitGraphExporter({token:'compile-only'});
const turtle: string = await exporter.exportBoundGraph();
void turtle;
const secureGraphExporter = new TripleBitGraphExporter({token:'compile-only',tls:true,ca:'CA PEM'});
const secureExportTurtle: string = await secureGraphExporter.exportBoundGraph();
void secureExportTurtle;
// @ts-expect-error No insecure TLS bypass on credential-bound export.
new TripleBitGraphExporter({token:'compile-only',tls:true,rejectUnauthorized:false});
// @ts-expect-error TLS does not enable graph selectors.
await secureGraphExporter.exportBoundGraph('urn:other');
// @ts-expect-error Exporter requires a dedicated credential.
new TripleBitGraphExporter({port:7878});
// @ts-expect-error No graph selector on bound export.
await exporter.exportBoundGraph('urn:unrelated');
// @ts-expect-error Export-only credential does not query.
await exporter.ask('ASK {}');
// @ts-expect-error Export-only credential does not write.
await exporter.appendBoundGraph('');
// @ts-expect-error Uncredentialed reader cannot export a bound graph.
await db.exportBoundGraph();

const constructed: string = await db.graph('CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }',
  {defaultGraphUris: ['urn:orders']}, {queryId:'materialize-view'});
const described: string = await db.graph('DESCRIBE <urn:part>');
void constructed; void described;
// @ts-expect-error Query IDs must be strings.
await db.graph('DESCRIBE <urn:part>',undefined,{queryId:42});
// @ts-expect-error Explicit protocol dataset cannot omit selectors.
await db.graph('DESCRIBE <urn:part>',{});
// @ts-expect-error Bound graph reader is constrained to SELECT and ASK.
await graphReader.graph('DESCRIBE <urn:part>');
// @ts-expect-error Export-only credential cannot materialize a query.
await exporter.graph('DESCRIBE <urn:part>');

import {TripleBitAuthenticatedReader} from '../sdk/javascript/client.mjs';
const authenticated = new TripleBitAuthenticatedReader({token:'compile-only',port:7878});
const secureAuthenticated = new TripleBitAuthenticatedReader({token:'compile-only',port:7878,tls:true,ca:'CA PEM'});
import type {BulkTsvExportOptions, VerifiedBulkTsvResult} from '../sdk/javascript/client.mjs';
const bulkOptions: BulkTsvExportOptions = {version: '1-2', queryId: 'report_1', signal: new AbortController().signal};
const bulk: VerifiedBulkTsvResult = await authenticated.exportDefaultQueryTsv('SELECT * WHERE {}', bulkOptions);
const pinnedTsv: VerifiedBulkTsvResult = await secureAuthenticated.exportNamedQueryTsv('urn:report', 'SELECT * WHERE {}', {version: '1-2'});
const bulkVersion: string = bulk.datasetVersion;
const bulkBytes: number = bulk.byteCount;
const bulkDigest: string = bulk.sha256;
for await (const chunk of bulk.openStream()) { const bytes: Uint8Array = chunk; void bytes; }
await bulk.close(); await pinnedTsv.close();
void bulkVersion; void bulkBytes; void bulkDigest;
// @ts-expect-error A version pin is mandatory.
await authenticated.exportDefaultQueryTsv('SELECT * WHERE {}', {});
// @ts-expect-error No caller-selected output path.
await authenticated.exportDefaultQueryTsv('SELECT * WHERE {}', {version:'1-2',path:'/tmp/output'});
// @ts-expect-error Query ID is a string.
await authenticated.exportDefaultQueryTsv('SELECT * WHERE {}', {version:'1-2',queryId:42});
// @ts-expect-error Named graph is explicit and not null.
await authenticated.exportNamedQueryTsv(null,'SELECT * WHERE {}',{version:'1-2'});
// @ts-expect-error The anonymous reader cannot bulk export.
await db.exportDefaultQueryTsv('SELECT * WHERE {}',{version:'1-2'});
// @ts-expect-error The fixed-graph credential cannot select arbitrary bulk scope.
await exporter.exportNamedQueryTsv('urn:report','SELECT * WHERE {}',{version:'1-2'});
// @ts-expect-error Private temporary paths are not part of the result.
bulk.path;
// @ts-expect-error Verified metadata is readonly.
bulk.byteCount = 10;
const secureAsk: boolean = await secureAuthenticated.ask('ASK {}');
void secureAsk;
const secureBoundReader = new TripleBitGraphReader({token:'compile-only',port:7878,tls:true,ca:'CA PEM'});
const secureBoundAsk: boolean = await secureBoundReader.ask('ASK {}');
const secureBoundTsv: string = await secureBoundReader.selectTsv('SELECT ?s WHERE { ?s ?p ?o }');
void [secureBoundAsk,secureBoundTsv];
// @ts-expect-error Bound graph reader cannot override the verified TLS transport.
new TripleBitGraphReader({token:'compile-only',port:7878,tls:true,rejectUnauthorized:false});
// @ts-expect-error TLS does not allow a graph selector.
await secureBoundReader.selectTsv('SELECT ?s WHERE { ?s ?p ?o }',{defaultGraphUris:['urn:g']});
// @ts-expect-error A CA must be PEM text, not an arbitrary context.
new TripleBitAuthenticatedReader({token:'compile-only',tls:true,ca:42});
// @ts-expect-error No insecure TLS bypass.
new TripleBitAuthenticatedReader({token:'compile-only',tls:true,rejectUnauthorized:false});
const authRows: SelectResult = await authenticated.select('SELECT * WHERE {}',dataset,{queryId:'auth-query'});
const authExists: boolean = await authenticated.ask('ASK {}');
const authGraph: string = await authenticated.graph('DESCRIBE <urn:part>',dataset);
const authPlan: string = await authenticated.explain('SELECT * WHERE {}');
void authRows; void authExists; void authGraph; void authPlan;
const authenticatedPage: GraphCatalogPage = await authenticated.listGraphs({limit: 3});
const pinnedAuthenticatedGraph: string = await authenticated.getGraph(null,{version:authenticatedPage.version});
if (authenticatedPage.nextCursor !== null) await authenticated.listGraphs({cursor:authenticatedPage.nextCursor});
void pinnedAuthenticatedGraph;
const authenticatedPath: ShortestPathResult = await authenticated.shortestPath('urn:a','urn:b',
  {graph:'urn:local',version:authenticatedPage.version});
const authenticatedNeighbors: NeighborhoodResult = await authenticated.neighborhood('urn:a',{allGraphs:true});
void authenticatedPath; void authenticatedNeighbors;
import type {PersonalizedRankResult} from '../sdk/javascript/client.mjs';
const personalized: PersonalizedRankResult = await authenticated.personalizedRank('urn:a',
  {predicates:['urn:p'],graph:'urn:g',version:authenticatedPage.version,queryId:'rank-1'});
void personalized;
const secureRank: PersonalizedRankResult = await secureAuthenticated.personalizedRank('urn:a',
  {predicates:['urn:p'],version:authenticatedPage.version,queryId:'rank-tls'});
void secureRank;
// @ts-expect-error Predicate list is required.
await authenticated.personalizedRank('urn:a',{graph:'urn:g'});
// @ts-expect-error The model only ranks one graph.
await authenticated.personalizedRank('urn:a',{predicates:['urn:p'],allGraphs:true});
// @ts-expect-error Anonymous reader does not expose rank.
await db.personalizedRank('urn:a',{predicates:['urn:p']});
// @ts-expect-error Explicit graph scope is exclusive with all graph scope.
await authenticated.shortestPath('urn:a','urn:b',{graph:'urn:g',allGraphs:true});
// @ts-expect-error Caller cannot choose a raw route or add per-call credential.
await authenticated.neighborhood('urn:a',{token:'secret'});

// @ts-expect-error Graph version tokens are strings.
await authenticated.getGraph(null,{version:1});
// @ts-expect-error Numeric offsets must carry a version.
await authenticated.listGraphs({cursor:{offset:1}});
// @ts-expect-error Catalog is a read-only endpoint, no arbitrary route.
await authenticated.listGraphs({path:'/v1/data'});

// @ts-expect-error Broad authenticated reader requires a credential.
new TripleBitAuthenticatedReader({port:7878});
// @ts-expect-error No configurable external destination.
new TripleBitAuthenticatedReader({token:'compile-only',host:'example.invalid'});
// @ts-expect-error No write method.
await authenticated.update('INSERT DATA {}');
// @ts-expect-error No operator controls.
await authenticated.cancelQuery('auth-query');
// @ts-expect-error No graph-bound export route.
await authenticated.exportBoundGraph();
// @ts-expect-error EXPLAIN only accepts query text.
await authenticated.explain('ASK {}',dataset);

const queryPlan: string = await db.explain('SELECT * WHERE { ?s ?p ?o }');
void queryPlan;
// @ts-expect-error EXPLAIN does not take graph selectors or arbitrary options.
await db.explain('ASK {}', dataset);
// @ts-expect-error Credential-bound query reader does not expose a plan.
await graphReader.explain('ASK {}');
// @ts-expect-error Bound exporter does not expose a plan.
await exporter.explain('ASK {}');

// @ts-expect-error Projection variables can be absent.
const alwaysBound: string = selected.bindings[0].s.value;
// @ts-expect-error An explicit dataset must select a graph.
await db.select('SELECT * WHERE { ?s ?p ?o }', {});
// @ts-expect-error The keyword-only method rejects vector options.
await db.retrieveKeyword({graph: null, text: 'bearing', vector});
// @ts-expect-error A ranked request needs text or a vector.
await db.retrieve({graph: null});
// @ts-expect-error A positive vector budget requires a vector.
await db.retrieve({graph: null, text: 'bearing', vectorBudget: 150});
// @ts-expect-error A graph-bound reader requires a token.
new TripleBitGraphReader({port: 7878});
// @ts-expect-error The uncredentialed reader has no token option.
new TripleBitReader({token: 'compile-only'});
// @ts-expect-error The credential fixes the graph.
await graphReader.selectTsv('SELECT * WHERE { ?s ?p ?o }', dataset);
// @ts-expect-error The bound reader does not expose evidence endpoints.
await graphReader.retrieveKeyword({graph: null, text: 'bearing'});
// @ts-expect-error Graph credentials do not expose the catalog.
await graphReader.listGraphs();
// @ts-expect-error Bound credentials do not expose traversal endpoints.
await graphReader.neighborhood('urn:start');
// @ts-expect-error Bound credentials do not expose shortest paths.
await graphReader.shortestPath('urn:start', 'urn:end');
// @ts-expect-error This is a read-only SDK.
await db.update('INSERT DATA {}');

const writer = new TripleBitGraphWriter({port: 7878, token: 'compile-only'});
const generated: string = await writer.createGraph('<urn:s> <urn:p> <urn:o> .');
await writer.createGraph(new Uint8Array(), {contentType: 'application/n-triples'});
try {
  await writer.createGraph('');
} catch (err: unknown) {
  if (err instanceof GraphCreationOutcomeUnknown) {
    const outcome: 'unknown' = err.writeOutcome;
    const cause: string = err.causeCode;
  } else if (err instanceof TripleBitWriteError) {
    const status: number | null = err.status;
  }
}
// @ts-expect-error Creation is not exposed by general or bound readers.
await db.createGraph('');
// @ts-expect-error Creation is not exposed by bound readers.
await graphReader.createGraph('');
// @ts-expect-error The writer is not a read client.
await writer.select('SELECT * WHERE { ?s ?p ?o }');
// @ts-expect-error No remote connection target.
new TripleBitGraphWriter({host: 'external.invalid'});
// @ts-expect-error Only single-document RDF media types.
await writer.createGraph('', {contentType: 'multipart/form-data'});
// @ts-expect-error Only strings or UTF-8 byte arrays.
await writer.createGraph(42);

import {TripleBitOperator} from '../sdk/javascript/client.mjs';
import type {GraphWalPage} from '../sdk/javascript/client.mjs';
const operator = new TripleBitOperator({port: 7878, token: 'compile-only'});
const secureOperator = new TripleBitOperator({port:7878,token:'compile-only',tls:true,ca:'PEM'});
await secureOperator.listQueries();
await secureOperator.cancelQuery('read-1');
// @ts-expect-error TLS operator requires a credential.
new TripleBitOperator({tls:true});
// @ts-expect-error CA requires explicit TLS.
new TripleBitOperator({token:'compile-only',tls:false,ca:'PEM'});
// @ts-expect-error An operator may not override peer verification.
new TripleBitOperator({token:'compile-only',tls:true,rejectUnauthorized:false});
// @ts-expect-error Fixed numeric loopback only.
new TripleBitOperator({token:'compile-only',tls:true,host:'example.invalid'});

const operatorPlan: string = await operator.explain('ASK {}'); void operatorPlan;
const walPage: GraphWalPage = await operator.walInventory({limit: 1});
if (walPage.graphs[0]) {
  const segments: bigint = walPage.graphs[0].walSegments;
  const bytes: bigint = walPage.graphs[0].walLogicalBytes;
  void [segments, bytes];
  // @ts-expect-error Counters are exact bigint, not number.
  const rounded: number = walPage.graphs[0].walLogicalBytes;
}
if (walPage.nextCursor) await operator.walInventory({cursor: walPage.nextCursor});
// @ts-expect-error The reader does not expose the operator route.
await db.walInventory();
// @ts-expect-error Operator client is not a writer or broad query client.
await operator.update('INSERT DATA {}');
// @ts-expect-error A token is required.
new TripleBitOperator({port: 7878});

import type {CheckpointPlan} from '../sdk/javascript/client.mjs';
const preview: CheckpointPlan = await operator.checkpointPlan({mode: 'wal', minWalSegments: 2});
if (preview.eligibleGraphs[0]) {
  const segments: bigint = preview.eligibleGraphs[0].walSegments;
  void segments;
}
// @ts-expect-error Preview does not execute maintenance.
await operator.checkpointPlan({mode: 'execute'});
// @ts-expect-error General reader does not expose checkpoint preview.
await db.checkpointPlan();

import type {GraphReadiness, DatasetReadiness} from '../sdk/javascript/client.mjs';
const datasetReady: DatasetReadiness = await operator.datasetReadiness();
if (datasetReady.ready) { const exact: bigint = datasetReady.graphs; void exact; }
else { const reason: string = datasetReady.reason; void reason; }
const health: GraphReadiness = await operator.graphHealth({graph: 'urn:hot', version: walPage.version});
if (health.ready) {
  const count: bigint = health.walSegments;
  void count;
} else {
  const reason: string = health.reason;
  void reason;
  // @ts-expect-error No success token on not-ready results.
  health.version;
}
// @ts-expect-error Metadata health is operator-only.
await db.graphHealth();
// @ts-expect-error Only a named IRI or DEFAULT, not a null graph option.
await operator.graphHealth({graph: null});

import type {ShaclReport} from '../sdk/javascript/client.mjs';
const validation: ShaclReport = await operator.validateShacl({dataGraph:'DEFAULT', shapesGraph:'urn:rules', version:walPage.version});
if (validation.results[0]?.count !== undefined) {
  const count: bigint = validation.results[0].count;
  void count;
}
const severity: string | undefined = validation.results[0]?.severity;
void severity;
const messages: readonly string[] | undefined = validation.results[0]?.messages;
if (messages) {
  // @ts-expect-error Explicit messages must remain immutable.
  messages.push('unsupported');
}
// @ts-expect-error Immutable report.
validation.conforms = false;
// @ts-expect-error Operator-only.
await db.validateShacl({dataGraph:'DEFAULT', shapesGraph:'urn:rules'});
// @ts-expect-error Shapes graph required.
await operator.validateShacl({dataGraph:'DEFAULT'});
// @ts-expect-error Version must be a string.
await operator.validateShacl({dataGraph:'DEFAULT', shapesGraph:'urn:rules', version:1});

import {TripleBitReceiptMonitor} from '../sdk/javascript/client.mjs';
import type {WriteReceiptUsage} from '../sdk/javascript/client.mjs';
const receiptMonitor = new TripleBitReceiptMonitor({token: 'synthetic'});
const secureUsage = await new TripleBitReceiptMonitor({token:'synthetic',tls:true,ca:'PEM'}).writeReceiptUsage();
void secureUsage;
const receiptUsage: WriteReceiptUsage = await receiptMonitor.writeReceiptUsage();
const remainingReceiptSlots: bigint = receiptUsage.remaining;
void remainingReceiptSlots;
// @ts-expect-error Receipt monitor cannot submit writes.
await receiptMonitor.update('INSERT DATA {}');
// @ts-expect-error Capacity counters must not be coerced to JS number.
const receiptCount: number = receiptUsage.used;
void receiptCount;

import {TripleBitReceiptReader} from '../sdk/javascript/client.mjs';
import type {WriteReceipt} from '../sdk/javascript/client.mjs';
const receiptReader = new TripleBitReceiptReader({token: 'synthetic'});
const secureReceipt = await new TripleBitReceiptReader({token:'synthetic',tls:true}).writeReceipt('a'.repeat(32));
void secureReceipt;
const recordedReceipt: WriteReceipt | null = await receiptReader.writeReceipt('a'.repeat(32));
if (recordedReceipt !== null) {
  const recordedCount: bigint = recordedReceipt.inserted;
  void recordedCount;
  // @ts-expect-error A receipt's counters are immutable.
  recordedReceipt.deleted = 1n;
}
// @ts-expect-error Receipt reader cannot submit writes.
await receiptReader.update('INSERT DATA {}');

import {TripleBitRecordedWriter, RecordedWriteOutcomeUnknown, RecordedWriteRejected} from '../sdk/javascript/client.mjs';
const recordedWriter = new TripleBitRecordedWriter({token:'synthetic'});
const secureRecordedWriter = new TripleBitRecordedWriter({token:'synthetic',tls:true,ca:'PEM'});
await secureRecordedWriter.updateRecordedAt('INSERT DATA {}',{requestId:'a'.repeat(32),expectedVersion:'1-2'});
// @ts-expect-error TLS writer requires a credential.
new TripleBitRecordedWriter({tls:true});
// @ts-expect-error CA cannot be supplied with an HTTP writer.
new TripleBitRecordedWriter({token:'synthetic',tls:false,ca:'PEM'});
const secureCreate = new TripleBitGraphWriter({token:'synthetic',tls:true,ca:'PEM'});
await secureCreate.createGraph('');
// @ts-expect-error TLS graph creation requires a credential.
new TripleBitGraphWriter({tls:true});
// @ts-expect-error CA cannot be supplied with HTTP.
new TripleBitGraphWriter({token:'synthetic',tls:false,ca:'PEM'});
await recordedWriter.updateRecorded('INSERT DATA {}',{requestId:'a'.repeat(32)});
await recordedWriter.updateRecordedAt('INSERT DATA {}',{requestId:'a'.repeat(32),expectedVersion:'1-2'});
// @ts-expect-error A fenced update requires an original version.
await recordedWriter.updateRecordedAt('INSERT DATA {}',{requestId:'a'.repeat(32)});
// @ts-expect-error Unfenced method cannot accept a fence.
await recordedWriter.updateRecorded('INSERT DATA {}',{requestId:'a'.repeat(32),expectedVersion:'1-2'});
const uncertain: RecordedWriteOutcomeUnknown = new RecordedWriteOutcomeUnknown('a'.repeat(32));
const notCommitted: RecordedWriteRejected = new RecordedWriteRejected('a'.repeat(32),'conflict',409);
const outcomeUnknown: 'unknown' = uncertain.writeOutcome;
const outcomeRejected: 'not_committed' = notCommitted.writeOutcome;
void outcomeUnknown;
void outcomeRejected;

import type {ActiveQuery} from '../sdk/javascript/client.mjs';
const liveQueries: readonly ActiveQuery[] = await new TripleBitOperator({token:'synthetic'}).listQueries();
for(const q of liveQueries) {
  const elapsed: bigint = q.elapsedMs;
  void elapsed;
}
await new TripleBitOperator({token:'synthetic'}).cancelQuery('read-1');
// @ts-expect-error Query identifiers are strings.
await new TripleBitOperator({token:'synthetic'}).cancelQuery(1);

import type {DatasetVerification} from '../sdk/javascript/client.mjs';
const verified: DatasetVerification = await operator.verifyDataset({version:'1-2',queryId:'verify-id'});
if (verified.scope==='dataset') { const exactCount:bigint=verified.graphs; void exactCount; }
else { const name:string|null=verified.graph; void name; }
const counted: DatasetVerification = await operator.verifyDataset({version:'1-2',graph:'DEFAULT',withTripleCount:true});
if (counted.scope === 'single_graph') { const triples: bigint|undefined = counted.triples; void triples; }
// @ts-expect-error exact version required
await operator.verifyDataset({graph:'DEFAULT'});
// @ts-expect-error flag is boolean, not a string
await operator.verifyDataset({version:'1-2',graph:'DEFAULT',withTripleCount:'true'});


import {TripleBitBoundGraphWriter, GraphAppendOutcomeUnknown, GraphAppendRejected,
  RecordedGraphAppendOutcomeUnknown, RecordedGraphAppendRejected} from '../sdk/javascript/client.mjs';
const appender = new TripleBitBoundGraphWriter({port: 7878, token: 'compile-only'});
const secureBound = new TripleBitBoundGraphWriter({token:'synthetic',tls:true,ca:'PEM'});
const secureBoundCount: bigint = await secureBound.appendBoundGraph('<urn:a> <urn:p> <urn:b> .');
void secureBoundCount;
const inserted: bigint = await appender.appendBoundGraph(new Uint8Array());
void inserted;
try {
  await appender.appendBoundGraph('');
} catch (err: unknown) {
  if (err instanceof GraphAppendOutcomeUnknown) {
    const outcome: 'unknown' = err.writeOutcome;
    void outcome;
  } else if (err instanceof GraphAppendRejected) {
    const rejected: 'not_committed' = err.writeOutcome;
    void rejected;
  }
}
const durableReceipt: WriteReceipt = await appender.appendBoundGraphRecordedAt('rdf',
  {requestId:'a'.repeat(32),expectedVersion:'1-2'});
const committed: string = durableReceipt.committedVersion;
const durableInserted: bigint = durableReceipt.inserted;
void committed; void durableInserted;
try {
  await appender.appendBoundGraphRecordedAt('rdf',{requestId:'a'.repeat(32),expectedVersion:'1-2'});
} catch (err: unknown) {
  if (err instanceof RecordedGraphAppendOutcomeUnknown) {
    const outcome: 'unknown' = err.writeOutcome;
    const originalVersion: string = err.expectedVersion;
    void outcome; void originalVersion;
  } else if (err instanceof RecordedGraphAppendRejected) {
    const rejected: 'not_committed' = err.writeOutcome;
    const originalId: string = err.requestId;
    void rejected; void originalId;
  }
}
// @ts-expect-error The original catalog version is required.
await appender.appendBoundGraphRecordedAt('',{requestId:'a'.repeat(32)});
// @ts-expect-error No caller-selected graph on the recorded route.
await appender.appendBoundGraphRecordedAt('',{requestId:'a'.repeat(32),expectedVersion:'1-2',graph:'urn:b'});
// @ts-expect-error Read-only reader cannot do recorded append.
await graphReader.appendBoundGraphRecordedAt('',{requestId:'a'.repeat(32),expectedVersion:'1-2'});
// @ts-expect-error A dedicated token is required.
new TripleBitBoundGraphWriter({port: 7878});
// @ts-expect-error No graph selector.
await appender.appendBoundGraph('', {graph: 'urn:other'});
// @ts-expect-error No arbitrary writes.
await appender.createGraph('');
// @ts-expect-error Read-only reader cannot append.
await graphReader.appendBoundGraph('');


import type {GraphInfo} from '../sdk/javascript/client.mjs';
const graphInfo: GraphInfo = await operator.graphInfo({version:'1-2',graph:'urn:orders',queryId:'count-A'});
const countedTriples: bigint = graphInfo.triples;
const countedSegments: bigint = graphInfo.walSegments;
void countedTriples; void countedSegments;
// @ts-expect-error exact version is required
await operator.graphInfo({graph:'DEFAULT'});
// @ts-expect-error not an anonymous read operation
await db.graphInfo({version:'1-2'});

import type {ReceiptPreflight} from '../sdk/javascript/client.mjs';
const preflight: ReceiptPreflight = await operator.receiptPreflight({version:'1-2',queryId:'receipt-check'});
const exactReceiptPages: bigint = preflight.verifiedPages;
const neverAuthorized: false = preflight.rotationAuthorized;
void [exactReceiptPages,neverAuthorized];
// @ts-expect-error Exact version is required.
await operator.receiptPreflight({queryId:'check'});
// @ts-expect-error Cannot scope this receipt-only route to graphs.
await operator.receiptPreflight({version:'1-2',graph:'DEFAULT'});
// @ts-expect-error Anonymous reader has no operator method.
await db.receiptPreflight({version:'1-2'});

import type {SubclassMembership, MembershipPair} from '../sdk/javascript/client.mjs';
const membership: SubclassMembership = await operator.subclassMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});
const pair: MembershipPair|undefined = membership.pairs[0];
void pair;
// @ts-expect-error Exact version required.
await operator.subclassMembership({dataGraph:'urn:data',schemaGraph:'urn:schema'});
// @ts-expect-error Anonymous reader cannot inspect memberships.
await db.subclassMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});
// @ts-expect-error Results are immutable.
membership.pairs.push({entity:'<urn:e>',classIri:'<urn:C>'});

import type {DomainRangeMembership} from '../sdk/javascript/client.mjs';
const domainRange: DomainRangeMembership = await operator.domainRangeMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});
const domainProfile: 'domain_range_subclass' = domainRange.profile;
void domainProfile;
// @ts-expect-error Anonymous reader has no domain/range operator method.
await db.domainRangeMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});

import type {SubpropertyMembership} from '../sdk/javascript/client.mjs';
const inherited: SubpropertyMembership = await operator.subpropertyMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});
const inheritedProfile: 'subproperty_domain_range_subclass' = inherited.profile;
void inheritedProfile;
// @ts-expect-error Anonymous reader has no subproperty operator method.
await db.subpropertyMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});

import type {ActiveReceiptPage} from '../sdk/javascript/client.mjs';
const activeReceipts: ActiveReceiptPage = await operator.activeReceipts({limit:2,version:'1-2'});
const activeReceiptCount: bigint = activeReceipts.usage.used;
if (activeReceipts.nextAfter !== null) await operator.activeReceipts({limit:2,after:activeReceipts.nextAfter,version:activeReceipts.usage.version});

import type {ReceiptSegmentStatus} from '../sdk/javascript/client.mjs';
const segmentStatus: ReceiptSegmentStatus = await operator.receiptSegmentStatus({version:'1-2'});
const archivedReceipts: bigint = segmentStatus.archivedReceipts;
void archivedReceipts;
// @ts-expect-error Ordinary readers do not expose the operator status.
await db.receiptSegmentStatus({version:'1-2'});

import type {EquivalentClassMembership} from '../sdk/javascript/client.mjs';
const equivalent: EquivalentClassMembership = await operator.equivalentClassMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});
const equivalentProfile: 'equivalent_class_subclass' = equivalent.profile;
void equivalentProfile;
// @ts-expect-error The ordinary reader has no equivalent-class operator method.
await db.equivalentClassMembership({dataGraph:'urn:data',schemaGraph:'urn:schema',version:'1-2'});

import type {UpdatePreviewResult} from '../sdk/javascript/client.mjs';
const staged: UpdatePreviewResult = await operator.previewUpdate('INSERT DATA {}', {version:walPage.version});
if (staged.status === 'preview') {
  const inserted: bigint = staged.stagedInserted;
  // @ts-expect-error immutable graph names
  staged.registeredGraphs.push('urn:other');
} else {
  const findings: readonly import('../sdk/javascript/client.mjs').ShaclViolation[] = staged.report.results;
  // @ts-expect-error a rejected preview has no success counts
  staged.stagedInserted;
}
await operator.previewUpdate('INSERT DATA {}', {version:walPage.version,dataGraph:'DEFAULT',shapesGraph:'urn:rules'});
// @ts-expect-error original catalog version is mandatory
await operator.previewUpdate('INSERT DATA {}', {});
// @ts-expect-error data and shapes must be paired
await operator.previewUpdate('INSERT DATA {}', {version:walPage.version,dataGraph:'DEFAULT'});
// @ts-expect-error not a write or ordinary read client capability
await db.previewUpdate('INSERT DATA {}', {version:walPage.version});

import type {GuardedWriteResult} from '../sdk/javascript/client.mjs';
const guarded: GuardedWriteResult = await recordedWriter.updateRecordedValidatedAt('INSERT DATA {}',
  {requestId:'a'.repeat(32),expectedVersion:'1-2',dataGraph:'DEFAULT',shapesGraph:'urn:rules'});
if(guarded.status==='committed') {
  const inserted:bigint=guarded.inserted;
  void inserted;
  // @ts-expect-error a committed result is not a rejection
  guarded.report;
} else {
  const report: import('../sdk/javascript/client.mjs').ShaclReport=guarded.report;
  void report;
  // @ts-expect-error rejected guard has no successful counts
  guarded.inserted;
}
// @ts-expect-error guarded write requires scopes
await recordedWriter.updateRecordedValidatedAt('INSERT DATA {}',{requestId:'a'.repeat(32),expectedVersion:'1-2'});


import {StagedUpdatePlan, TripleBitStagedWriter, StagedTransaction,
  StagedTransactionRejected, StagedTransactionStateUnknown, StagedTransactionOutcomeUnknown} from '../sdk/javascript/client.mjs';
import type {StagedTransactionStatus} from '../sdk/javascript/client.mjs';
const stagedPlan = new StagedUpdatePlan('a'.repeat(32),'1-2',['INSERT DATA {};',new Uint8Array([32])]);
const pinnedHashes: string = stagedPlan.scriptSha256;
const pinnedFragments: readonly Uint8Array[] = stagedPlan.fragments;
void pinnedHashes; void pinnedFragments;
const stagedWriter = new TripleBitStagedWriter({token:'synthetic',tls:true,ca:'PEM'});
const transaction: StagedTransaction = await stagedWriter.beginStagedTransaction(stagedPlan,{reconcile:true});
const stagedStatus: StagedTransactionStatus = await transaction.append(0);
const phaseCount: number = stagedStatus.operations;
void phaseCount;
await transaction.status();
await transaction.commit();
await transaction.rollback();
// @ts-expect-error exact pinned plan required
await stagedWriter.beginStagedTransaction({requestId:'a',expectedVersion:'1-2'});
// @ts-expect-error immutable metadata
stagedPlan.requestId='different';
// @ts-expect-error opaque session cannot be constructed or read from the SDK
new StagedTransaction();
// @ts-expect-error no token exposure
transaction.token;
// @ts-expect-error no digestless receipt lookup
await transaction.writeReceipt();
// @ts-expect-error sequence is numeric
await transaction.append('0');
// @ts-expect-error no anonymous transaction session
new TripleBitStagedWriter({port:7878});
try { await transaction.commit(); }
catch(e) {
  if(e instanceof StagedTransactionOutcomeUnknown) {
    const value: 'unknown'=e.writeOutcome;
    const fence: string=e.expectedVersion;
    void value; void fence;
  } else if(e instanceof StagedTransactionRejected) {
    const value: 'not_committed'|null=e.writeOutcome;
    void value;
  } else if(e instanceof StagedTransactionStateUnknown) {
    const sequence: number|null=e.sequence;
    void sequence;
  }
}
