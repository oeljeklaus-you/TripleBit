// Types for the source-only Node.js ESM reader in client.mjs.

interface LocalConnection {
  port?: number;
  timeoutMs?: number;
}

export interface ReaderOptions extends LocalConnection {
  token?: never;
}

export interface GraphReaderOptions extends LocalConnection {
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

export class TripleBitReader {
  #private;
  constructor(options?: ReaderOptions);
  select(sparql: string, dataset?: ReadDataset): Promise<SelectResult>;
  ask(sparql: string, dataset?: ReadDataset): Promise<boolean>;
  /** Return one graph as N-Triples, optionally at an exact catalog version. */
  getGraph(iri?: string | null, options?: {version?: string}): Promise<string>;
  listGraphs(options?: GraphCatalogOptions): Promise<GraphCatalogPage>;
  neighborhood(node: string, options?: NeighborhoodOptions): Promise<NeighborhoodResult>;
  shortestPath(source: string, target: string, options?: ShortestPathOptions): Promise<ShortestPathResult>;
  retrieveKeyword(options: KeywordOptions): Promise<EvidenceResult<KeywordHit>>;
  retrieve(options: RankedOptions): Promise<EvidenceResult<RankedHit>>;
}

export class TripleBitGraphReader {
  #private;
  constructor(options: GraphReaderOptions);
  ask(sparql: string, dataset?: undefined): Promise<boolean>;
  selectTsv(sparql: string, dataset?: undefined): Promise<string>;
}
