// Types for the source-only Node.js ESM client in client.mjs.

interface LocalConnection {
  port?: number;
  timeoutMs?: number;
}

export interface ReaderOptions extends LocalConnection {
  token?: never;
}

export interface GraphReaderOptions extends LocalConnection, VerifiedLocalTlsOptions {
  token: string;
}

/** Locally registered graph IRIs. Runtime validation requires at least one entry. */
export type ReadDataset =
  | {defaultGraphUris: readonly string[]; namedGraphUris?: readonly string[]}
  | {defaultGraphUris?: readonly string[]; namedGraphUris: readonly string[]};

export type RdfTerm =
  | {type: 'uri' | 'bnode'; value: string}
  | {type: 'literal'; value: string; 'xml:lang'?: string; datatype?: string};

export interface SelectResult {
  variables: string[];
  /** Unbound variables have no entry. */
  bindings: Array<Record<string, RdfTerm | undefined>>;
}

export interface GraphCatalogCursor {
  version: string;
  offset: number;
}

export interface GraphCatalogPage {
  version: string;
  /** Raw graph IRIs in catalog order; null is the default graph. */
  graphs: Array<string | null>;
  nextCursor: GraphCatalogCursor | null;
}

export interface GraphWalEntry {
  /** Null is the default graph. Counts and logical bytes are exact unsigned 64-bit values. */
  graph: string | null;
  walSegments: bigint;
  walLogicalBytes: bigint;
}

export interface GraphWalPage {
  version: string;
  graphs: GraphWalEntry[];
  nextCursor: GraphCatalogCursor | null;
}

export interface CheckpointPlanOptions {
  mode?: 'full' | 'wal';
  minWalSegments?: number;
  /** Omit for all graphs, DEFAULT for the default graph, or a raw named IRI. */
  graph?: string;
  version?: string;
}

export interface CheckpointCandidate {
  graph: string | null;
  walSegments: bigint;
}

export interface CheckpointPlan {
  version: string;
  mode: 'full' | 'wal';
  minWalSegments: number;
  eligibleGraphs: CheckpointCandidate[];
  skippedGraphs: bigint;
  eligibleGraphLimit: number | null;
  graphLimitExceeded: boolean | null;
}

export interface GraphHealthOptions {
  /** DEFAULT (the default) or a raw named graph IRI. */
  graph?: string;
  version?: string;
}

export interface VerificationOptions { version: string; graph?: string; queryId?: string; withTripleCount?: boolean; }
export type DatasetVerification =
  | Readonly<{scope: 'dataset'; version: string; graphs: bigint}>
  | Readonly<{scope: 'single_graph'; version: string; graph: string | null; triples?: bigint}>;

export interface ReceiptPreflightOptions { version: string; queryId?: string; }
export type ReceiptPreflight = Readonly<{version:string; used:bigint; limit:bigint; remaining:bigint;
  verifiedPages:bigint; verifiedInline:bigint; permanentReaderLock:boolean; rotationAuthorized:false}>;

export interface GraphInfoOptions { version: string; graph?: string; queryId?: string; }
export type GraphInfo = Readonly<{graph:string | null; version:string; triples:bigint; walSegments:bigint}>;

export interface SubclassMembershipOptions { dataGraph:string; schemaGraph:string; version:string; queryId?:string; }
export type MembershipPair = Readonly<{entity:string;classIri:string}>;
export type SubclassMembership = Readonly<{version:string;dataGraph:string;schemaGraph:string;pairs:readonly MembershipPair[]}>;
export type DomainRangeMembership = SubclassMembership & Readonly<{profile:"domain_range_subclass"}>;
export type SubpropertyMembership = SubclassMembership & Readonly<{profile:"subproperty_domain_range_subclass"}>;
export type EquivalentClassMembership = SubclassMembership & Readonly<{profile:"equivalent_class_subclass"}>;

export type DatasetReadiness =
  | Readonly<{ready: true; graphs: bigint; namedGraphs: bigint; walSegments: bigint; version: string | null}>
  | Readonly<{ready: false; reason: 'stale_dataset' | 'metadata_unavailable' | 'probe_busy' | 'probe_timeout' | 'probe_failed'}>;

export type GraphReadiness =
  | {graph: string | null; ready: true; version: string; walSegments: bigint}
  | {graph: string | null; ready: false; reason: 'metadata_unavailable' | 'probe_timeout' | 'probe_busy' | 'probe_failed'};

export interface ShaclOptions {
  /** DEFAULT or a raw named graph IRI. */
  dataGraph: string;
  shapesGraph: string;
  version?: string;
}

export type ShaclViolation = Readonly<{
  shape: string;
  focus: string;
  path: string | null;
  constraint: string;
  inversePredicate?: string;
  count?: bigint;
  bound?: bigint;
  value?: string;
  length?: bigint | null;
  language?: string;
  expected?: string;
  comparisonValue?: string;
  messages?: readonly string[];
  severity?: string;
}>;

export interface ShaclReport {
  readonly conforms: boolean;
  readonly version: string;
  readonly dataGraph: string | null;
  readonly shapesGraph: string;
  readonly results: readonly ShaclViolation[];
}

export type UpdatePreviewOptions = {version: string} & (
  | {dataGraph?: never; shapesGraph?: never}
  | {dataGraph: string; shapesGraph: string}
);
export type UpdatePreview = Readonly<{
  status: 'preview'; version: string; stagedInserted: bigint; stagedDeleted: bigint;
  registeredGraphs: readonly string[]; removedGraphs: readonly string[]; shaclConforms: true | null;
}>;
export type UpdatePreviewRejection = Readonly<{
  status: 'rejected'; version: string; shaclConforms: false; report: ShaclReport;
}>;
export type UpdatePreviewResult = UpdatePreview | UpdatePreviewRejection;

export type OperatorOptions = LocalConnection & {token: string} &
  ({tls?: false; ca?: never} | {tls: true; ca?: string});

export interface GraphCatalogOptions {
  limit?: number;
  cursor?: GraphCatalogCursor | null;
}

export type NeighborhoodOptions = {
  predicates?: readonly string[];
  direction?: 'out' | 'in' | 'both';
  maxHops?: number;
  maxEdges?: number;
  version?: string;
} & (
  | {graph?: string | null; allGraphs?: false}
  | {graph?: null; allGraphs: true}
);

export interface NeighborhoodEdge extends RdfWitness {
  /** Original RDF graph term, or null for the default graph. */
  graph: string | null;
  neighbor: string;
  direction: 'out' | 'in';
  hop: number;
}

export interface NeighborhoodResult {
  root: string;
  version: string;
  examinedEdges: number;
  truncated: boolean;
  edges: NeighborhoodEdge[];
}

export type ShortestPathOptions = NeighborhoodOptions;

export type ShortestPathEdge = Omit<NeighborhoodEdge, 'hop'>;

export type ShortestPathResult = {
  /** Normalized endpoints of the request, as original RDF resource terms. */
  source: string;
  target: string;
  version: string;
  examinedEdges: number;
} & (
  | {status: 'found'; edges: ShortestPathEdge[]}
  | {status: 'unreachable' | 'hop_limit' | 'edge_limit'; edges: []}
);

interface EvidenceOptions {
  /** Absolute graph IRI without brackets, or null for the default graph. */
  graph: string | null;
  filter?: string;
  limit?: number;
}

export interface KeywordOptions extends EvidenceOptions {
  text: string;
  vector?: never;
  candidates?: never;
  vectorBudget?: never;
}

export type RankedOptions = EvidenceOptions & {candidates?: number} & (
  | {text: string; vector?: never; vectorBudget?: 0}
  | {text?: string; vector: readonly number[]; vectorBudget?: number}
);

export interface RdfWitness {
  subject: string;
  predicate: string;
  object: string;
}

export type EvidenceSource =
  | {state: 'complete'; reason: null; document: string; revision: string;
     representation: string; start: number; end: number; quote: string}
  | {state: 'missing' | 'partial' | 'invalid'; reason: string; document: string | null;
     revision: string | null; representation: string | null; start: null; end: null; quote: null};

export interface KeywordHit {
  resource: string;
  score: number;
  textRank: number;
  text: RdfWitness;
  source: EvidenceSource;
}

export type RankedHit = (
  | (KeywordHit & {vectorRank: 0; cosine: null; embedding: null})
  | (Omit<KeywordHit, 'text'> & {
      text: RdfWitness | null; vectorRank: number; cosine: number; embedding: RdfWitness;
    })
);

export interface EvidenceResult<Hit> {
  /** Result RDF graph term, including angle brackets for a named graph. */
  graph: string | null;
  version: string;
  hits: Hit[];
}

export class TripleBitReadError extends Error {
  constructor(code: string, message: string, status?: number | null);
  name: 'TripleBitReadError';
  code: string;
  status: number | null;
}

export interface IdentifiedQueryOptions { queryId: string; }

export class TripleBitReader {
  #private;
  constructor(options?: ReaderOptions);
  select(sparql: string, dataset?: ReadDataset, options?: IdentifiedQueryOptions): Promise<SelectResult>;
  ask(sparql: string, dataset?: ReadDataset, options?: IdentifiedQueryOptions): Promise<boolean>;
  /** Return a CONSTRUCT or DESCRIBE query's exact UTF-8 N-Triples graph. */
  graph(sparql: string, dataset?: ReadDataset, options?: IdentifiedQueryOptions): Promise<string>;
  /** Estimated query plan as UTF-8 plain text; does not execute the query. */
  explain(sparql: string): Promise<string>;
  /** Return one graph as N-Triples, optionally at an exact catalog version. */
  getGraph(iri?: string | null, options?: {version?: string}): Promise<string>;
  listGraphs(options?: GraphCatalogOptions): Promise<GraphCatalogPage>;
  neighborhood(node: string, options?: NeighborhoodOptions): Promise<NeighborhoodResult>;
  shortestPath(source: string, target: string, options?: ShortestPathOptions): Promise<ShortestPathResult>;
  retrieveKeyword(options: KeywordOptions): Promise<EvidenceResult<KeywordHit>>;
  retrieve(options: RankedOptions): Promise<EvidenceResult<RankedHit>>;
}

/** Explicit verified numeric-loopback HTTPS; never a public-host option. */
export interface VerifiedLocalTlsOptions {
  /** Defaults to false; a valid API credential is required for true. */
  tls?: boolean;
  /** Optional CA PEM text, accepted only with tls: true. */
  ca?: string;
}

/** Broad v1/v2 read credential for the configured local database, not a graph-scoped token. */
export interface AuthenticatedReaderOptions extends LocalConnection, VerifiedLocalTlsOptions {
  token: string;
}

export interface PersonalizedRankOptions {
  predicates: readonly string[];
  graph?: string | null;
  version?: string;
  queryId?: string;
  maxHops?: number;
  maxNodes?: number;
  maxEdges?: number;
  iterations?: number;
  topK?: number;
}
export type PersonalizedRankNode = Readonly<{iri:string;hop:number;score:number}>;
export type PersonalizedRankResult = Readonly<{
  status: 'complete' | 'unknown_seed' | 'node_limit' | 'edge_limit' | 'term_limit' | 'label_limit' | 'workspace_limit';
  seed:string;graph:string|null;predicates:readonly string[];version:string;
  maxHops:number;maxNodes:number;maxEdges:number;topK:number;requestedIterations:number;damping:0.85;
  examinedEdges:number;transitionEdges:number;discoveredNodes:number;expandedNodes:number;
  iterations:number;totalMass:number;ranks:readonly PersonalizedRankNode[];
}>;

export interface BulkTsvExportOptions {
  /** Exact catalog version; never refreshed or inferred by the SDK. */
  version: string;
  queryId?: string;
  /** Optional local cancellation; no cancellation reason is sent or exposed. */
  signal?: AbortSignal;
}

/** Fully verified UTF-8 RDF TSV bytes, owned private spool; always close. */
export interface VerifiedBulkTsvResult {
  readonly datasetVersion: string;
  readonly byteCount: number;
  readonly sha256: string;
  /** One-shot, bounded chunks of the exact bytes; no temporary path is exposed. */
  openStream(): AsyncIterable<Uint8Array>;
  /** Stop reading and delete the private spool. Idempotent; retry if cleanup fails. */
  close(): Promise<void>;
}

export class TripleBitAuthenticatedReader {
  #private;
  constructor(options: AuthenticatedReaderOptions);
  select(sparql: string, dataset?: ReadDataset, options?: IdentifiedQueryOptions): Promise<SelectResult>;
  ask(sparql: string, dataset?: ReadDataset, options?: IdentifiedQueryOptions): Promise<boolean>;
  graph(sparql: string, dataset?: ReadDataset, options?: IdentifiedQueryOptions): Promise<string>;
  exportDefaultQueryTsv(sparql: string, options: BulkTsvExportOptions): Promise<VerifiedBulkTsvResult>;
  exportNamedQueryTsv(rawGraphIri: string, sparql: string, options: BulkTsvExportOptions): Promise<VerifiedBulkTsvResult>;
  explain(sparql: string): Promise<string>;
  /** Graph Store download as N-Triples, optionally pinned to a catalog version. */
  getGraph(iri?: string | null, options?: {version?: string}): Promise<string>;
  /** Page only from the selected catalog version when a cursor is supplied. */
  listGraphs(options?: GraphCatalogOptions): Promise<GraphCatalogPage>;
  neighborhood(node: string, options?: NeighborhoodOptions): Promise<NeighborhoodResult>;
  shortestPath(source: string, target: string, options?: ShortestPathOptions): Promise<ShortestPathResult>;
  /** Opt-in authenticated loopback HTTP or verified HTTPS, one graph and selected predicates only. */
  personalizedRank(seed: string, options: PersonalizedRankOptions): Promise<PersonalizedRankResult>;
}

export interface ActiveQuery {
  readonly id: string;
  readonly state: 'queued' | 'running' | 'cancelling';
  readonly elapsedMs: bigint;
}

export class TripleBitOperator {
  #private;
  constructor(options: OperatorOptions);
  /** Estimated query plan under the original local operator credential. */
  explain(sparql: string): Promise<string>;
  activeReceipts(options?: ActiveReceiptOptions): Promise<ActiveReceiptPage>;
  listQueries(): Promise<readonly ActiveQuery[]>;
  cancelQuery(id: string): Promise<void>;
  walInventory(options?: GraphCatalogOptions): Promise<GraphWalPage>;
  checkpointPlan(options?: CheckpointPlanOptions): Promise<CheckpointPlan>;
  verifyDataset(options: VerificationOptions): Promise<DatasetVerification>;
  receiptPreflight(options: ReceiptPreflightOptions): Promise<ReceiptPreflight>;
  receiptSegmentStatus(options: ReceiptPreflightOptions): Promise<ReceiptSegmentStatus>;
  graphInfo(options: GraphInfoOptions): Promise<GraphInfo>;
  subclassMembership(options: SubclassMembershipOptions): Promise<SubclassMembership>;
  domainRangeMembership(options: SubclassMembershipOptions): Promise<DomainRangeMembership>;
  subpropertyMembership(options: SubclassMembershipOptions): Promise<SubpropertyMembership>;
  equivalentClassMembership(options: SubclassMembershipOptions): Promise<EquivalentClassMembership>;
  datasetReadiness(): Promise<DatasetReadiness>;
  graphHealth(options?: GraphHealthOptions): Promise<GraphReadiness>;
  validateShacl(options: ShaclOptions): Promise<ShaclReport>;
  previewUpdate(sparql: string, options: UpdatePreviewOptions): Promise<UpdatePreviewResult>;
}

/** Dedicated local monitor for committed recorded-write receipt capacity. */
export interface ReceiptMonitorOptions extends LocalConnection, VerifiedLocalTlsOptions {
  token: string;
}
export interface WriteReceiptUsage {
  readonly version: string;
  readonly used: bigint;
  readonly limit: bigint;
  readonly remaining: bigint;
}
export interface ReceiptSegmentStatus extends WriteReceiptUsage {
  readonly segmentIds: readonly string[];
  readonly segmentsUsed: bigint;
  readonly segmentsLimit: bigint;
  readonly segmentsRemaining: bigint;
  readonly archivedReceipts: bigint;
  readonly entriesPerSegmentLimit: bigint;
}
export class TripleBitReceiptMonitor {
  #private;
  constructor(options: ReceiptMonitorOptions);
  writeReceiptUsage(): Promise<WriteReceiptUsage>;
}

export interface ReceiptReaderOptions extends LocalConnection, VerifiedLocalTlsOptions {
  token: string;
}
export interface WriteReceipt {
  readonly requestId: string;
  readonly previousVersion: string;
  readonly committedVersion: string;
  readonly inserted: bigint;
  readonly deleted: bigint;
}
export interface ActiveReceiptOptions {
  limit?: number;
  after?: string;
  version?: string;
}
export interface ActiveReceiptPage {
  readonly usage: WriteReceiptUsage;
  readonly receipts: readonly WriteReceipt[];
  readonly nextAfter: string | null;
}
export class TripleBitReceiptReader {
  #private;
  constructor(options: ReceiptReaderOptions);
  writeReceipt(requestId: string): Promise<WriteReceipt | null>;
}

export class TripleBitGraphReader {
  #private;
  constructor(options: GraphReaderOptions);
  ask(sparql: string, dataset?: undefined): Promise<boolean>;
  selectTsv(sparql: string, dataset?: undefined): Promise<string>;
}

export interface GraphExporterOptions extends LocalConnection, VerifiedLocalTlsOptions {
  token: string;
}
/** Version-3 export-only credential. No graph selector, query or write method. */
export class TripleBitGraphExporter {
  #private;
  constructor(options: GraphExporterOptions);
  /** Exact UTF-8 Turtle text, including the empty document, bounded to 1 MiB. */
  exportBoundGraph(): Promise<string>;
}

/** Broad write credential, if the local server requires one. No remote host option. */
export type GraphWriterOptions = LocalConnection & (
  {token?: string; tls?: false; ca?: never} | {token: string; tls: true; ca?: string}
);
export interface GraphCreationOptions {
  contentType?: 'application/n-triples' | 'text/turtle' | 'application/rdf+xml' | 'application/ld+json';
}
export class TripleBitWriteError extends Error {
  constructor(code: string, message: string, status: number | null, writeOutcome?: 'not_committed' | 'unknown');
  code: string;
  status: number | null;
  writeOutcome: 'not_committed' | 'unknown';
}
export class GraphCreationOutcomeUnknown extends TripleBitWriteError {
  constructor(status?: number | null, causeCode?: string);
  name: 'GraphCreationOutcomeUnknown';
  code: 'graph_creation_outcome_unknown';
  writeOutcome: 'unknown';
  causeCode: string;
}
/** An explicitly separate single-attempt graph writer; the reader classes remain read-only. */
export class TripleBitGraphWriter {
  #private;
  constructor(options?: GraphWriterOptions);
  /** Return the server-assigned canonical UUIDv4 URN, not a URL to fetch. */
  createGraph(rdf: string | Uint8Array, options?: GraphCreationOptions): Promise<string>;
}

/** Dedicated fixed-graph write credential; no remote host or graph selector. */
export interface BoundGraphWriterOptions extends LocalConnection, VerifiedLocalTlsOptions {
  token: string;
}
export class GraphAppendOutcomeUnknown extends TripleBitWriteError {
  constructor(status?: number | null, causeCode?: string);
  name: 'GraphAppendOutcomeUnknown';
  code: 'graph_append_outcome_unknown';
  writeOutcome: 'unknown';
  causeCode: string;
}
export class GraphAppendRejected extends TripleBitWriteError {
  constructor(code: string, status: number);
  writeOutcome: 'not_committed';
}
export class RecordedGraphAppendOutcomeUnknown extends TripleBitWriteError {
  constructor(requestId: string, expectedVersion: string, status?: number | null, causeCode?: string);
  name: 'RecordedGraphAppendOutcomeUnknown';
  code: 'recorded_append_outcome_unknown';
  writeOutcome: 'unknown';
  requestId: string;
  expectedVersion: string;
  causeCode: string;
}
export class RecordedGraphAppendRejected extends TripleBitWriteError {
  constructor(requestId: string, expectedVersion: string, status: number, code: string);
  name: 'RecordedGraphAppendRejected';
  writeOutcome: 'not_committed';
  requestId: string;
  expectedVersion: string;
}
/** Single attempt; the server chooses the graph using the dedicated token. */
export class TripleBitBoundGraphWriter {
  #private;
  constructor(options: BoundGraphWriterOptions);
  appendBoundGraph(rdf: string | Uint8Array): Promise<bigint>;
  /** Persist the original RDF bytes, ID and version; replay exactly those on unknown. */
  appendBoundGraphRecordedAt(rdf: string | Uint8Array, options: FencedRecordedWriteOptions): Promise<WriteReceipt>;
}

export interface RecordedWriteOptions {
  requestId: string;
}
export interface FencedRecordedWriteOptions extends RecordedWriteOptions {
  expectedVersion: string;
}
export interface GuardedRecordedWriteOptions extends FencedRecordedWriteOptions {
  dataGraph: string;
  shapesGraph: string;
}
export type GuardedWriteReceipt = Readonly<WriteReceipt & {status: 'committed'}>;
export type GuardedWriteRejection = Readonly<{
  status: 'rejected'; requestId: string; version: string; shaclConforms: false; report: ShaclReport;
}>;
export type GuardedWriteResult = GuardedWriteReceipt | GuardedWriteRejection;
export class RecordedWriteOutcomeUnknown extends TripleBitWriteError {
  constructor(requestId: string, status?: number | null, causeCode?: string);
  readonly requestId: string;
  readonly causeCode: string;
  readonly code: 'write_outcome_unknown';
  readonly writeOutcome: 'unknown';
}
export class RecordedWriteRejected extends TripleBitWriteError {
  constructor(requestId: string, code: string, status: number);
  readonly requestId: string;
  readonly writeOutcome: 'not_committed';
}
/** HTTPS is opt-in and always requires a credential. Anonymous HTTP remains available. */
export type RecordedWriterOptions = GraphWriterOptions &
  ({tls?: false; ca?: never} | {tls: true; token: string; ca?: string});
/** Explicit single-attempt recorded writes; never automatically retries. */
export class TripleBitRecordedWriter {
  #private;
  constructor(options?: RecordedWriterOptions);
  updateRecorded(sparql: string, options: RecordedWriteOptions): Promise<void>;
  updateRecordedAt(sparql: string, options: FencedRecordedWriteOptions): Promise<void>;
  updateRecordedValidatedAt(sparql: string, options: GuardedRecordedWriteOptions): Promise<GuardedWriteResult>;
}

/** Exact immutable byte plan. The getter returns defensive copies, not internal bytes. */
export class StagedUpdatePlan {
  constructor(requestId: string, expectedVersion: string, fragments: readonly (string | Uint8Array)[]);
  readonly requestId: string;
  readonly expectedVersion: string;
  readonly scriptSha256: string;
  readonly byteCount: number;
  readonly fragmentCount: number;
  readonly fragments: readonly Uint8Array[];
}
export type StagedPhase = 'begin' | 'append' | 'status' | 'commit' | 'rollback';
/** Volatile staging metadata, not a durable commit receipt. */
export type StagedTransactionStatus = Readonly<{
  requestId: string;
  expectedVersion: string;
  operations: number;
  scriptSha256: string;
  bytes: number;
  state: 'staging' | 'frozen' | 'committing';
  everSubmitted: boolean;
  expiresInMs: number;
}>;
declare class StagedTransactionError extends Error {
  readonly status: number | null;
  readonly code: string;
  readonly requestId: string;
  readonly expectedVersion: string;
  readonly scriptSha256: string;
  readonly phase: StagedPhase;
  readonly sequence: number | null;
  readonly writeOutcome: 'not_committed' | 'unknown' | null;
}
/** A recognized refusal of this attempt only, not a prior ambiguous submission. */
export class StagedTransactionRejected extends StagedTransactionError {
  readonly writeOutcome: 'not_committed' | null;
}
export class StagedTransactionStateUnknown extends StagedTransactionError {
  readonly code: 'transaction_state_unknown';
  readonly causeCode: string;
  readonly writeOutcome: null;
}
export class StagedTransactionOutcomeUnknown extends StagedTransactionError {
  readonly code: 'transaction_outcome_unknown';
  readonly phase: 'commit';
  readonly causeCode: string;
  readonly writeOutcome: 'unknown';
}
export interface StagedWriterOptions extends LocalConnection, VerifiedLocalTlsOptions {
  token: string;
}
/** Opaque session, created only by beginStagedTransaction. Use sequentially. */
export class StagedTransaction {
  #private;
  private constructor();
  readonly plan: StagedUpdatePlan;
  append(sequence: number): Promise<StagedTransactionStatus>;
  status(): Promise<StagedTransactionStatus>;
  commit(): Promise<void>;
  rollback(): Promise<void>;
}
export class TripleBitStagedWriter {
  #private;
  constructor(options: StagedWriterOptions);
  beginStagedTransaction(plan: StagedUpdatePlan, options?: {reconcile?: boolean}): Promise<StagedTransaction>;
}
