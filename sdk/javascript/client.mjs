import {createHash} from 'node:crypto';
import {Agent, request} from 'node:http';
import {Agent as HttpsAgent, request as httpsRequest} from 'node:https';
import {checkServerIdentity} from 'node:tls';
import {requestVerifiedBulkTsv} from './bulk-export.mjs';

const RESULTS = 'application/sparql-results+json';
const TSV = 'text/tab-separated-values';
const NTRIPLES = 'application/n-triples';
const JSON_MEDIA = 'application/json';
const QUERY_LIMIT = 64 * 1024;
const GRAPH_LIMIT = 16;
const IRI_LIMIT = 2048;
const QUERY_MEDIA = 'application/sparql-query; charset=utf-8';
const FORM_MEDIA = 'application/x-www-form-urlencoded; charset=utf-8';
const REPLY_LIMIT = 1024 * 1024;
const own = (x, key) => Object.prototype.hasOwnProperty.call(x, key);
const isRecord = x => x !== null && typeof x === 'object' && !Array.isArray(x);

export class TripleBitReadError extends Error {
  constructor(code, message, status = null) {
    super(message);
    this.name = 'TripleBitReadError';
    this.code = code;
    this.status = status;
  }
}

function invalidResponse() {
  return new TripleBitReadError('response_format', 'Expected SPARQL Results JSON');
}

function readTerm(term) {
  if (!isRecord(term) || !['uri', 'bnode', 'literal'].includes(term.type) ||
      typeof term.value !== 'string') throw invalidResponse();
  const result = {type: term.type, value: term.value};
  for (const key of ['xml:lang', 'datatype']) {
    if (own(term, key)) {
      if (term.type !== 'literal' || typeof term[key] !== 'string') throw invalidResponse();
      result[key] = term[key];
    }
  }
  return result;
}

function decodeSelect(json) {
  if (!isRecord(json) || own(json, 'boolean') || !isRecord(json.head) ||
      !isRecord(json.results) || !Array.isArray(json.head.vars) ||
      !Array.isArray(json.results.bindings)) throw invalidResponse();
  const variables = json.head.vars;
  if (variables.some(name => typeof name !== 'string' || !name) ||
      new Set(variables).size !== variables.length) throw invalidResponse();
  const known = new Set(variables);
  const bindings = json.results.bindings.map(row => {
    if (!isRecord(row)) throw invalidResponse();
    // Object.fromEntries treats variable names as own data properties.
    return Object.fromEntries(Object.entries(row).map(([name, term]) => {
      if (!known.has(name)) throw invalidResponse();
      return [name, readTerm(term)];
    }));
  });
  return {variables: [...variables], bindings};
}

function localAddress(port, timeoutMs) {
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new RangeError('Invalid TCP port');
  if (!Number.isInteger(timeoutMs) || timeoutMs < 100 || timeoutMs > 60000) {
    throw new RangeError('timeoutMs must be 100–60000');
  }
  return {port, timeoutMs};
}

// Only explicitly opting in with a credential can select the verified TLS
// transport. The fixed numeric loopback destination is not caller-controlled.
function verifiedLocalAddress(port, timeoutMs, token, tls = false, ca) {
  if (typeof tls !== 'boolean' || (ca !== undefined && (!tls || typeof ca !== 'string' ||
      !ca.length || Buffer.byteLength(ca, 'utf8') > REPLY_LIMIT))) {
    throw new TypeError('Expected explicit TLS and optional CA PEM text');
  }
  if (tls && (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/u.test(token))) {
    throw new TypeError('TLS requires a 43-character base64url API credential');
  }
  return {...localAddress(port, timeoutMs), tls, ca};
}

function localTransportAgent(tls, ca) {
  return tls
    ? new HttpsAgent({keepAlive: false, proxyEnv: {}, rejectUnauthorized: true,
      checkServerIdentity: (_host, certificate) => checkServerIdentity('127.0.0.1', certificate),
      minVersion: 'TLSv1.2', maxCachedSessions: 0, ...(ca === undefined ? {} : {ca})})
    : new Agent({keepAlive: false, proxyEnv: {}});
}

function decodeAsk(data) {
  if (!isRecord(data) || !isRecord(data.head) ||
      typeof data.boolean !== 'boolean' || own(data, 'results')) throw invalidResponse();
  return data.boolean;
}

function scopedForm(sparql, dataset) {
  const fields = ['defaultGraphUris', 'namedGraphUris'];
  if (!isRecord(dataset) || Reflect.ownKeys(dataset).some(key => !fields.includes(key))) {
    throw new TypeError('Expected a dataset with defaultGraphUris and/or namedGraphUris arrays');
  }
  const params = new URLSearchParams();
  let count = 0;
  for (const [field, parameter] of [[fields[0], 'default-graph-uri'], [fields[1], 'named-graph-uri']]) {
    if (!own(dataset, field)) continue;
    const iris = dataset[field];
    if (!Array.isArray(iris)) throw new TypeError('Expected arrays of graph IRI strings');
    const length = iris.length;
    if (length > GRAPH_LIMIT - count) throw new RangeError('Expected at most 16 graph selectors');
    for (let i = 0; i < length; i++) {
      const iri = iris[i];
      if (typeof iri !== 'string' || iri.length > IRI_LIMIT ||
          Buffer.byteLength(iri, 'utf8') > IRI_LIMIT || !iri.isWellFormed() ||
          !/^[A-Za-z][A-Za-z0-9+.-]*:/.test(iri) ||
          /[\s\u0000-\u0020\u007F-\u0085<>"{}|^`\\]/u.test(iri)) {
        throw new TypeError('Expected an absolute graph IRI up to 2048 UTF-8 bytes');
      }
      params.append(parameter, iri);
      count++;
    }
  }
  // Omitting parameters would run against the ordinary dataset, not an empty view.
  if (!count) throw new RangeError('Choose at least one graph for an explicit read dataset');
  if (!sparql.isWellFormed()) throw new TypeError('Expected a Unicode SPARQL query string');
  params.append('query', sparql);
  return params.toString();
}

function query({port, timeoutMs, path, media, token, dataset, queryOptions, tls, ca}, sparql) {
  const authenticatedQuery = token !== undefined && path === '/v1/sparql';
  if (typeof sparql !== 'string' || ((media === NTRIPLES || authenticatedQuery) && !sparql.isWellFormed()))
    throw new TypeError('Expected a SPARQL query string');
  const size = Buffer.byteLength(sparql, 'utf8');
  if (size === 0 || size > QUERY_LIMIT) throw new RangeError('Query must be 1–65536 UTF-8 bytes');

  const body = dataset === undefined ? sparql : scopedForm(sparql, dataset);
  const headers = {'Accept': media, 'Content-Type': dataset === undefined ? QUERY_MEDIA : FORM_MEDIA,
                   'Content-Length': Buffer.byteLength(body, 'utf8')};
  let queryId;
  if(queryOptions!==undefined) {
    if(!isRecord(queryOptions)||Reflect.ownKeys(queryOptions).length!==1||!own(queryOptions,'queryId')||
        !queryIdentifier(queryOptions.queryId)) throw new TypeError('Expected valid queryId option');
    queryId=queryOptions.queryId;
    headers['X-TripleBit-Query-ID']=queryId;
  }
  if (token !== undefined) headers.Authorization = 'Bearer ' + token;
  // Graph materialization uses the same read-only query/form builder as
  // SELECT/ASK, but verifies the N-Triples document and the problem framing
  // strictly. It never substitutes the whole-graph download route.
  if (media === NTRIPLES) return requestFixedReadDocument({port, timeoutMs, tls, ca}, token, {
    path, method: 'POST', mediaType: NTRIPLES, name: 'Graph query', problems: GRAPH_QUERY_PROBLEMS,
    body: Buffer.from(body, 'utf8'), contentType: headers['Content-Type'], queryId,
  });
  if (authenticatedQuery) return requestFixedReadDocument({port, timeoutMs, tls, ca}, token, {
    path, method: 'POST', mediaType: RESULTS, name: 'Authenticated query', problems: GRAPH_QUERY_PROBLEMS,
    body: Buffer.from(body, 'utf8'), contentType: headers['Content-Type'], queryId, nonempty: true,
  }).then(text => {
    try { return parseDistinctJson(text); }
    catch { throw new TripleBitReadError('response_format', 'Invalid SPARQL Results JSON', 200); }
  });
  return requestRead({port, timeoutMs, path, media, headers, queryId}, body);
}

const localJson = {
  evidence: ['Expected evidence JSON', 'stale_evidence', 'Rebuild evidence indexes for the committed dataset'],
  catalog: ['Expected graph catalog JSON', 'stale_dataset', 'The graph catalog changed; restart from the first page'],
  receiptUsage: ['Expected write receipt usage JSON', null, null],
  receiptLookup: ['Expected recorded write receipt JSON', null, null],
  activeReceipts: ['Expected active receipt page JSON', 'stale_dataset', 'The receipt catalog changed; restart from the first page'],
  activeQueries: ['Expected active query list JSON', null, null],
  queryCancel: ['Expected bodyless query cancellation response', null, null],
  wal: ['Expected WAL inventory JSON', 'stale_dataset', 'The graph catalog changed; restart WAL inventory'],
  checkpoint: ['Expected checkpoint plan JSON', 'stale_dataset', 'The graph catalog changed; refresh checkpoint preview'],
  datasetReady: ['Expected dataset readiness JSON', null, null],
  verification: ['Expected verification receipt JSON', null, null],
  receiptPreflight: ['Expected receipt preflight JSON', null, null],
  receiptSegmentStatus: ['Expected receipt segment status JSON', null, null],
  graphInfo: ['Expected graph info receipt JSON', null, null],
  subclassMembership: ['Expected subclass membership JSON', null, null],
  health: ['Expected graph readiness JSON', 'stale_dataset', 'The graph catalog changed; refresh graph readiness'],
  shacl: ['Expected SHACL validation JSON', 'stale_dataset', 'The graph catalog changed; refresh SHACL validation'],
  preview: ['Expected update preview JSON', 'stale_dataset', 'The graph catalog changed; refresh preview version'],
  neighborhood: ['Expected neighborhood JSON', 'stale_dataset', 'The graph catalog changed; restart exploration from an IRI'],
  shortestPath: ['Expected shortest path JSON', 'stale_dataset', 'The graph catalog changed; restart from IRIs'],
};

const shaclProblems = new Map([
  [400, new Set(['shacl_parameters', 'invalid_shacl'])],
  [401, new Set(['unauthenticated'])],
  [403, new Set(['forbidden'])],
  [404, new Set(['not_found', 'graph_not_found'])],
  [409, new Set(['stale_dataset'])],
  [413, new Set(['result_too_large'])],
  [422, new Set(['validation_budget', 'memory_budget'])],
  [500, new Set(['engine_error'])],
  [503, new Set(['busy', 'audit_unavailable'])],
  [504, new Set(['timeout'])],
]);

const previewProblems = new Map(shaclProblems);
previewProblems.set(400, new Set(['update_preview_parameters','invalid_shacl','invalid_sparql','encoding','truncated','write_request_id']));
previewProblems.set(411, new Set(['length_required']));
previewProblems.set(413, new Set(['result_too_large','request_too_large']));
previewProblems.set(415, new Set(['content_type']));

const verificationProblems = new Map([
  [400, new Set(['verification_parameters', 'query_id'])],
  [401, new Set(['unauthenticated'])],
  [403, new Set(['forbidden'])],
  [404, new Set(['not_found', 'graph_not_found'])],
  [409, new Set(['stale_dataset', 'duplicate_query', 'query_cancelled'])],
  [413, new Set(['result_too_large'])],
  [422, new Set(['memory_budget'])],
  [500, new Set(['verification_failed', 'engine_error'])],
  [503, new Set(['busy', 'audit_unavailable'])],
  [504, new Set(['timeout'])],
]);

const graphInfoProblems = new Map(verificationProblems);
graphInfoProblems.set(400, new Set(['graph_info_parameters','query_id']));
graphInfoProblems.set(500, new Set(['engine_error']));
const membershipProblems = new Map(graphInfoProblems);
membershipProblems.set(400,new Set(['membership_parameters','invalid_subclass_schema','query_id']));

function requestRead({port, timeoutMs, path, media, headers, method = 'POST', jsonKind = 'evidence',
                      graphVersion,queryId,tls = false,ca}, body) {
  const jsonService = media === JSON_MEDIA;
  const graphDocument = media === NTRIPLES;
  const verifiedCancellation = tls && jsonService && jsonKind === 'queryCancel';
  const formatMessage = jsonService ? localJson[jsonKind][0]
    : media === RESULTS ? 'Expected SPARQL Results JSON'
    : graphDocument ? 'Expected a UTF-8 N-Triples graph' : 'Expected SPARQL Results TSV';
  return new Promise((resolve, reject) => {
    // Do not inherit a process-wide proxy or reuse its sockets. node:http
    // exposes redirects as responses and never follows them automatically.
    const agent = localTransportAgent(tls, ca);
    const signal = AbortSignal.timeout(timeoutMs);
    const connectionError = () => signal.aborted
      ? new TripleBitReadError('timeout', 'Query deadline exceeded')
      : new TripleBitReadError('transport', 'Query connection failed');
    let req, confirmedCancellation = false;
    try { req = (tls ? httpsRequest : request)({
      hostname: '127.0.0.1', port, path, method, agent, signal, headers
    }, res => {
      res.on('error', () => reject(connectionError()));
      const rejectResponse = (code, message) => {
        reject(new TripleBitReadError(code, message, res.statusCode));
        res.destroy();
      };
      const pinnedGraph = graphDocument && graphVersion !== undefined;
      const receiptUsage = jsonService && jsonKind === 'receiptUsage';
      const receiptLookup = jsonService && jsonKind === 'receiptLookup';
      const activeReceipts = jsonService && jsonKind === 'activeReceipts';
      const activeQueries = jsonService && jsonKind === 'activeQueries';
      const cancelQuery = jsonService && jsonKind === 'queryCancel';
      const cancelled = cancelQuery && res.statusCode === 204;
      const unknownQuery = cancelQuery && res.statusCode === 404;
      const missingReceipt = receiptLookup && res.statusCode === 404;
      const staleCandidate = ((jsonService && !receiptUsage && !receiptLookup && !activeQueries && !cancelQuery && jsonKind !== 'datasetReady' && jsonKind !== 'verification' && jsonKind !== 'receiptPreflight' && jsonKind !== 'receiptSegmentStatus' && jsonKind !== 'graphInfo' && jsonKind !== 'subclassMembership') || pinnedGraph) && res.statusCode === 409;
      const missingCandidate = graphDocument && res.statusCode === 404;
      const graphProblem = missingCandidate || (pinnedGraph && staleCandidate);
      const namedQueryProblem = queryId !== undefined && [400,409,503,504].includes(res.statusCode);
      const health = jsonService && (jsonKind === 'health' || jsonKind === 'datasetReady');
      const preview = jsonService && jsonKind === 'preview';
      const shacl = jsonService && (jsonKind === 'shacl' || preview);
      const reportProblems = preview ? previewProblems : shaclProblems;
      const shaclProblem = shacl && reportProblems.has(res.statusCode);
      const verification = jsonService && (jsonKind === 'verification' || jsonKind === 'receiptPreflight' || jsonKind === 'receiptSegmentStatus');
      const graphInfo = jsonService && jsonKind === 'graphInfo';
      const membership = jsonService && jsonKind === 'subclassMembership';
      const inspection = verification || graphInfo || membership;
      const inspectionProblems = membership ? membershipProblems : graphInfo ? graphInfoProblems : verificationProblems;
      const verificationProblem = inspection && inspectionProblems.has(res.statusCode);
      const notReadyCandidate = health && res.statusCode === 503;
      if (res.statusCode !== 200 && !cancelled && !unknownQuery && !staleCandidate && !missingCandidate && !missingReceipt && !notReadyCandidate && !shaclProblem && !namedQueryProblem && !verificationProblem) {
        return rejectResponse('http_status', `Unexpected HTTP status ${res.statusCode}`);
      }
      if (res.headers['x-triplebit-api-version'] !== '1') {
        return rejectResponse('version_mismatch', 'Expected TripleBit HTTP API v1');
      }
      if (pinnedGraph && res.statusCode === 200) {
        const echoed = res.headersDistinct['x-triplebit-dataset-version'];
        if (!echoed || echoed.length !== 1 || echoed[0] !== graphVersion) {
          return rejectResponse('response_format', 'Missing or mismatched graph dataset version');
        }
      }
      if (verifiedCancellation && (cancelled || unknownQuery)) {
        // A credentialed cancellation acknowledgement is fixed metadata, not
        // a redirect, compressed document, prefetched body or cache response.
        // Keep existing plain HTTP parsing behavior unchanged.
        const fields = res.headersDistinct;
        const only = (name, value) => fields[name]?.length === 1 && fields[name][0] === value;
        const length = fields['content-length'];
        if (!only('x-triplebit-api-version', '1') || !only('cache-control', 'no-store') ||
            own(fields,'transfer-encoding') || own(fields,'content-encoding') || own(fields,'location') ||
            (cancelled ? own(fields,'content-type') || (length !== undefined && !only('content-length','0'))
              : !only('content-type',JSON_MEDIA) || !length || length.length !== 1 ||
                !/^[1-9][0-9]{0,3}$/u.test(length[0]) || Number(length[0]) > 4096))
          return rejectResponse('response_format', formatMessage);
      }
      if(cancelled && (res.headers['transfer-encoding'] || res.headers['content-encoding'] ||
          (res.headers['content-length'] !== undefined && res.headers['content-length'] !== '0'))) {
        return rejectResponse('response_format',formatMessage);
      }
      const responseMedia = graphProblem || namedQueryProblem ? JSON_MEDIA : media;
      if (!cancelled && res.headers['content-type']?.split(';', 1)[0].trim().toLowerCase() !== responseMedia) {
        return rejectResponse('response_format', formatMessage);
      }
      const bound = cancelled ? 0 : unknownQuery || namedQueryProblem ? 4096 : receiptUsage || receiptLookup ? 4096 : activeReceipts ? 65536 : graphProblem || health || shaclProblem || (inspection && (!membership || verificationProblem)) ? 8192 : shacl ? 8 * REPLY_LIMIT : REPLY_LIMIT;
      const boundMessage = membership ? (verificationProblem ? 'Membership problem exceeds 8 KiB' : 'Membership response exceeds 1 MiB') : graphInfo ? 'Graph info receipt exceeds 8 KiB' : verification ? 'Verification receipt exceeds 8 KiB' : namedQueryProblem ? 'Query problem exceeds 4 KiB' : receiptUsage || receiptLookup ? 'Write receipt response exceeds 4 KiB' : activeReceipts ? 'Active receipt page exceeds 64 KiB' : health ? 'Metadata readiness exceeds 8 KiB' : graphProblem ? 'Graph Store error exceeds 8 KiB'
        : shacl ? (shaclProblem ? 'SHACL error exceeds 8 KiB' : 'SHACL report exceeds 8 MiB') : 'Response exceeds 1 MiB';
      if (Number(res.headers['content-length']) > bound) {
        return rejectResponse('response_too_large', boundMessage);
      }
      let received = 0;
      const parts = [];
      res.on('data', chunk => {
        received += chunk.length;
        if (received > bound) rejectResponse('response_too_large', boundMessage);
        else parts.push(chunk);
      });
      res.on('close', () => {
        if (!res.complete) reject(connectionError());
      });
      res.on('end', () => {
        try {
          if (cancelled) {
            if (received !== 0 || !res.complete) throw new Error('nonempty or incomplete cancel response');
            if (verifiedCancellation) {
              // Wait for the request lifecycle to finish; a parser/transport
              // error following the header acknowledgement remains unconfirmed.
              confirmedCancellation = true;
              return;
            }
            return resolve();
          }
          const raw = !namedQueryProblem && (media === TSV || (graphDocument && !graphProblem));
          const text = new TextDecoder('utf-8', {fatal: true, ignoreBOM: raw}).decode(Buffer.concat(parts));
          const strictJson = activeReceipts || namedQueryProblem || inspection || preview || (['wal', 'checkpoint', 'health', 'datasetReady', 'shacl', 'receiptUsage', 'receiptLookup', 'activeQueries', 'queryCancel'].includes(jsonKind) && !staleCandidate && !shaclProblem);
          const decoded = raw ? text : strictJson ? parseOperatorJson(text) : JSON.parse(text);
          if (namedQueryProblem) {
            const codes = {400:['query_id'],409:['query_cancelled','duplicate_query'],503:['busy'],504:['timeout']};
            if (!isRecord(decoded) || typeof decoded.code !== 'string' || typeof decoded.message !== 'string') throw new Error('invalid problem');
            const code=decoded.code;
            reject(codes[res.statusCode].includes(code)
              ? new TripleBitReadError(code,'Identified query failed: '+code,res.statusCode)
              : new TripleBitReadError('http_status','Unexpected HTTP status '+res.statusCode,res.statusCode));
          } else if (verificationProblem) {
            if (!isRecord(decoded) || typeof decoded.code !== 'string' || typeof decoded.message !== 'string') throw new Error('invalid inspection problem');
            const code=decoded.code;
            reject(inspectionProblems.get(res.statusCode).has(code)
              ? new TripleBitReadError(code,(membership ? 'Subclass membership failed: ' : graphInfo ? 'Graph info failed: ' : 'Verification failed: ')+code,res.statusCode)
              : new TripleBitReadError('http_status','Unexpected HTTP status '+res.statusCode,res.statusCode));
          } else if (shaclProblem) {
            const code = isRecord(decoded) && decoded.code;
            reject(reportProblems.get(res.statusCode).has(code)
              ? new TripleBitReadError(code, (preview ? 'Update preview failed: ' : 'SHACL validation request failed: ') + code, res.statusCode)
              : new TripleBitReadError('http_status', 'Unexpected HTTP status ' + res.statusCode, res.statusCode));
          } else if (staleCandidate) {
            const [, code, message] = localJson[pinnedGraph ? 'catalog' : jsonKind];
            reject(isRecord(decoded) && decoded.code === code
              ? new TripleBitReadError(code, message, 409)
              : new TripleBitReadError('http_status', 'Unexpected HTTP status 409', 409));
          } else if (unknownQuery) {
            if (verifiedCancellation && (!isRecord(decoded) || Reflect.ownKeys(decoded).length !== 2 ||
                typeof decoded.code !== 'string' || typeof decoded.message !== 'string'))
              throw new Error('invalid cancellation problem');
            reject(isRecord(decoded) && decoded.code === 'unknown_query'
              ? new TripleBitReadError('unknown_query','Query no longer active',404)
              : new TripleBitReadError('http_status','Unexpected HTTP status 404',404));
          } else if (missingReceipt) {
            if (isRecord(decoded) && decoded.code === 'receipt_not_observed') resolve({status:404,data:decoded});
            else reject(new TripleBitReadError('http_status', 'Unexpected HTTP status 404', 404));
          } else if (missingCandidate) {
            reject(isRecord(decoded) && decoded.code === 'graph_not_found'
              ? new TripleBitReadError('graph_not_found', 'Named graph does not exist', 404)
              : new TripleBitReadError('http_status', 'Unexpected HTTP status 404', 404));
          } else {
            resolve(health || receiptLookup ? {status: res.statusCode, data: decoded} : decoded);
          }
        } catch {
          reject(media === RESULTS && !namedQueryProblem ? invalidResponse() : new TripleBitReadError('response_format',
            namedQueryProblem ? 'Invalid query problem response' : jsonService || graphDocument ? formatMessage : 'Invalid UTF-8 in SPARQL Results TSV',
            jsonService || graphDocument || namedQueryProblem ? res.statusCode : null));
        }
      });
    }); } catch {
      agent.destroy();
      reject(connectionError());
      return;
    }
    req.on('error', () => reject(connectionError()));
    req.on('close', () => {
      agent.destroy();
      if (verifiedCancellation && confirmedCancellation) resolve();
    });
    try { req.end(body, 'utf8'); }
    catch { req.destroy(); agent.destroy(); reject(connectionError()); }
  });
}

const keywordFields = ['graph', 'text', 'filter', 'limit'];
const rankingFields = [...keywordFields, 'vector', 'candidates', 'vectorBudget'];
const FLOAT_MAX = 3.4028234663852886e38;
const wireString = s => typeof s === 'string' && s.isWellFormed() && !s.includes('\0');

function evidenceVector(input) {
  if (!Array.isArray(input)) throw new TypeError('Expected a vector array');
  const dimensions = input.length;
  if (dimensions < 1 || dimensions > 4096) throw new RangeError('Expected 1–4096 vector dimensions');
  const vector = [];
  let nonzero = false;
  for (let i = 0; i < dimensions; i++) {
    const v = input[i];
    if (!own(input, i) || !Number.isFinite(v) || Math.abs(v) > FLOAT_MAX || (v !== 0 && Math.fround(v) === 0)) {
      throw new TypeError('Expected numeric vector entries representable at float precision');
    }
    vector.push(v);
    nonzero ||= v !== 0;
  }
  if (!nonzero) throw new RangeError('Expected a nonzero vector');
  if (Buffer.byteLength(JSON.stringify(vector), 'utf8') > 120 * 1024) throw new RangeError('Vector exceeds 120 KiB');
  return vector;
}

function evidenceRequest(options, keywordOnly) {
  const fields = keywordOnly ? keywordFields : rankingFields;
  if (!isRecord(options) || !own(options, 'graph') ||
      Reflect.ownKeys(options).some(key => !fields.includes(key))) {
    throw new TypeError('Expected evidence options with a graph');
  }
  const option = (name, fallback) => {
    const value = own(options, name) ? options[name] : undefined;
    return value === undefined ? fallback : value;
  };
  const graph = options.graph;
  const text = option('text', keywordOnly ? undefined : '');
  const vectorInput = option('vector');
  const vector = vectorInput === undefined ? undefined : evidenceVector(vectorInput);
  const filter = option('filter');
  const limit = option('limit', 10);
  const candidates = option('candidates', 32);
  const budget = option('vectorBudget', 0);
  if (graph !== null && (!wireString(graph) || Buffer.byteLength(graph, 'utf8') > IRI_LIMIT ||
      !/^[A-Za-z][A-Za-z0-9+.-]*:/.test(graph) || /[\s\u0000-\u0020\u007F-\u0085<>"{}|^`\\]/u.test(graph))) {
    throw new TypeError('Expected null or an absolute graph IRI up to 2048 UTF-8 bytes');
  }
  if (!wireString(text) || (!text.trim() && (text !== '' || vector === undefined))) {
    throw new TypeError('Expected nonblank Unicode keywords or a vector');
  }
  if (Buffer.byteLength(text, 'utf8') > 8192) throw new RangeError('Keyword query exceeds 8192 UTF-8 bytes');
  if (!Number.isInteger(limit) || limit < 0 || limit > 32) throw new RangeError('Evidence limit must be 0–32');
  if (!Number.isInteger(candidates) || candidates < limit || candidates > 128) {
    throw new RangeError('Evidence candidates must be between limit and 128');
  }
  if (!Number.isInteger(budget) || budget < 0 || budget > 100000 || (vector === undefined && budget !== 0)) {
    throw new RangeError('Evidence vector budget must be 0–100000 and requires a vector when positive');
  }
  if (filter !== undefined && (typeof filter !== 'string' || !filter || filter.length > 64 ||
      /[^A-Za-z0-9_-]/u.test(filter))) throw new TypeError('Expected a registered filter alias');
  const request = {graph, text, filter, limit, candidates};
  if (vector !== undefined) Object.assign(request, {vector, vector_budget: budget});
  return request;
}

function invalidEvidence() {
  return new TripleBitReadError('response_format', 'Invalid ranked evidence result', 200);
}

function decodeSource(source) {
  if (!isRecord(source)) throw invalidEvidence();
  const {state, reason, document, revision, representation, start, end, quote} = source;
  if ([reason, document, revision, representation, quote].some(s => s !== null && !wireString(s))) {
    throw invalidEvidence();
  }
  if (state === 'complete') {
    if (reason !== null || !document || !revision || !representation || !quote ||
        !Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 ||
        end - start !== [...quote].length) throw invalidEvidence();
  } else if (!['missing', 'partial', 'invalid'].includes(state) || !reason ||
      start !== null || end !== null || quote !== null) {
    throw invalidEvidence();
  }
  return {state, reason, document, revision, representation, start, end, quote};
}

function decodeWitness(witness, resource, rank) {
  if (rank === 0) {
    if (witness !== null) throw invalidEvidence();
    return null;
  }
  if (!isRecord(witness) || witness.subject !== resource || witness.depth !== 0 ||
      !wireString(witness.predicate) || !witness.predicate || !wireString(witness.object) || !witness.object) {
    throw invalidEvidence();
  }
  return {subject: witness.subject, predicate: witness.predicate, object: witness.object};
}

function decodeEvidence(result, {graph, limit, candidates, text: query, vector}, keywordOnly) {
  if (!isRecord(result) || typeof result.version !== 'string' ||
      !/^[0-9]{1,20}-[0-9]{1,20}$/u.test(result.version) || /[^0-9-]/.test(result.version) ||
      result.graph !== (graph === null ? null : `<${graph}>`) ||
      !Array.isArray(result.hits) || result.hits.length > limit) throw invalidEvidence();
  const seen = new Set();
  const validRank = rank => Number.isInteger(rank) && rank >= 0 && rank <= candidates;
  const hits = result.hits.map(hit => {
    if (!isRecord(hit)) throw invalidEvidence();
    const {resource, score, text_rank: textRank, vector_rank: vectorRank, cosine} = hit;
    if (!wireString(resource) || !resource || seen.has(resource) || !Number.isFinite(score) ||
        !validRank(textRank) || !validRank(vectorRank) || (textRank === 0 && vectorRank === 0) ||
        (textRank > 0 && !query) || (vectorRank > 0 && vector === undefined) ||
        (vectorRank === 0 ? cosine !== null : !Number.isFinite(cosine) || Math.abs(cosine) > 1) ||
        !Array.isArray(hit.edges) || hit.edges.length !== 0 ||
        !Array.isArray(hit.paths) || hit.paths.length !== 0) throw invalidEvidence();
    seen.add(resource);
    const text = decodeWitness(hit.text, resource, textRank);
    const embedding = decodeWitness(hit.embedding, resource, vectorRank);
    const source = decodeSource(hit.source);
    return keywordOnly ? {resource, score, textRank, text, source}
      : {resource, score, textRank, vectorRank, cosine, text, embedding, source};
  });
  return {graph: result.graph, version: result.version, hits};
}

const catalogVersion = v => typeof v === 'string' &&
  /^[0-9]{1,20}-[0-9]{1,20}$/u.test(v) && !/[^0-9-]/u.test(v);

function graphReadParameters(iri, options) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(key => key !== 'version')) {
    throw new TypeError('Expected graph read options with an optional version');
  }
  const version = own(options, 'version') ? options.version : undefined;
  if (version !== undefined && !catalogVersion(version)) throw new TypeError('Invalid dataset version');
  if (iri !== null && (typeof iri !== 'string' || iri.length > IRI_LIMIT ||
      Buffer.byteLength(iri, 'utf8') > IRI_LIMIT || !iri.isWellFormed() ||
      !/^[A-Za-z][A-Za-z0-9+.-]*:/.test(iri) ||
      /[\s\u0000-\u0020\u007F-\u0085<>"{}|^`\\]/u.test(iri))) {
    throw new TypeError('Expected a raw absolute graph IRI up to 2048 UTF-8 bytes');
  }
  const selector = iri === null ? 'default' : new URLSearchParams({graph: iri});
  return {selector, version};
}

function catalogParameters(options) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['limit', 'cursor'].includes(key))) {
    throw new TypeError('Expected graph catalog options with a limit and/or cursor');
  }
  const requestedLimit = own(options, 'limit') ? options.limit : undefined;
  const limit = requestedLimit === undefined ? 50 : requestedLimit;
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
    throw new RangeError('Graph catalog limit must be 1–100');
  }
  const cursor = own(options, 'cursor') ? options.cursor : undefined;
  const params = new URLSearchParams({limit: String(limit)});
  if (cursor === null || cursor === undefined) return {limit, cursor: null, params};
  if (!isRecord(cursor) || !own(cursor, 'version') || !own(cursor, 'offset') ||
      Reflect.ownKeys(cursor).some(key => !['version', 'offset'].includes(key))) {
    throw new TypeError('Expected a graph catalog cursor with version and offset');
  }
  const {version, offset} = cursor;
  if (!catalogVersion(version) || !Number.isSafeInteger(offset) || offset < 1) {
    throw new TypeError('Expected a catalog version token and positive safe integer offset');
  }
  params.set('version', version);
  params.set('offset', String(offset));
  return {limit, cursor: {version, offset}, params};
}

function decodeCatalog(result, {limit, cursor}) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid graph catalog page', 200);
  if (!isRecord(result)) throw invalid();
  const {version, graphs, next_offset: nextOffset} = result;
  if (!catalogVersion(version) || (cursor !== null && version !== cursor.version) ||
      !Array.isArray(graphs) || graphs.length > limit || (cursor === null && graphs[0] !== null) ||
      new Set(graphs).size !== graphs.length) throw invalid();
  for (const [i, graph] of graphs.entries()) {
    if (cursor === null && i === 0) continue;
    if (!wireString(graph) || !/^[A-Za-z][A-Za-z0-9+.-]*:/u.test(graph) ||
        /[\s\u0000-\u0020\u007F-\u0085<>"{}|^`\\]/u.test(graph)) throw invalid();
  }
  const offset = cursor?.offset ?? 0;
  if (nextOffset !== null && (!Number.isSafeInteger(nextOffset) ||
      graphs.length !== limit || nextOffset !== offset + graphs.length)) throw invalid();
  return {version, graphs, nextCursor: nextOffset === null ? null : {version, offset: nextOffset}};
}

// Node 24's JSON.parse reviver sees the original numeric token; preserve
// unsigned counters exactly. Inspect keys after JSON validation since a
// duplicate key otherwise silently replaces an earlier field.
function parseOperatorJson(text) {
  return parseDistinctJson(text, true);
}

function parseDistinctJson(text, preserveUnsigned = false) {
  const decoded = preserveUnsigned ? JSON.parse(text, (key, value, context) =>
    typeof value === 'number' && /^(0|[1-9][0-9]{0,19})$/u.test(context.source) ? BigInt(context.source) : value)
    : JSON.parse(text);
  const stack = [];
  for (const match of text.matchAll(/"(?:[^"\\]|\\.)*"|[{}\[\]]/gsu)) {
    const token = match[0];
    if (token === '{') stack.push(new Set());
    else if (token === '[') stack.push(null);
    else if (token === '}' || token === ']') stack.pop();
    else if (stack.at(-1) && /^\s*:/u.test(text.slice(match.index + token.length))) {
      const key = JSON.parse(token), keys = stack.at(-1);
      if (keys.has(key)) throw new Error('Duplicate JSON response field');
      keys.add(key);
    }
  }
  return decoded;
}

function decodeReceiptUsage(result) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid write receipt usage', 200);
  if (!isRecord(result) || Object.keys(result).length !== 4 ||
      !['version', 'used', 'limit', 'remaining'].every(k => own(result, k)) ||
      !catalogVersion(result.version)) throw invalid();
  const {version, used, limit, remaining} = result;
  const u64 = n => typeof n === 'bigint' && n >= 0n && n <= 18446744073709551615n;
  if (![used, limit, remaining].every(u64) || limit === 0n ||
      remaining !== (limit > used ? limit - used : 0n)) throw invalid();
  return Object.freeze({version, used, limit, remaining});
}

function decodeReceiptPreflight(result, version) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid receipt preflight', 200);
  const fields = ['receipt_usage','verified_pages','verified_inline','permanent_reader_lock','rotation_authorized'];
  if (!isRecord(result) || Object.keys(result).length !== fields.length || !fields.every(k => own(result,k)) ||
      result.rotation_authorized !== false || typeof result.permanent_reader_lock !== 'boolean') throw invalid();
  const usage = decodeReceiptUsage(result.receipt_usage);
  const u64 = n => typeof n === 'bigint' && n >= 0n && n <= 18446744073709551615n;
  if (usage.version !== version || !u64(result.verified_pages) || !u64(result.verified_inline) ||
      result.verified_pages > usage.used || result.verified_inline > usage.used) throw invalid();
  return Object.freeze({...usage, verifiedPages:result.verified_pages, verifiedInline:result.verified_inline,
    permanentReaderLock:result.permanent_reader_lock, rotationAuthorized:false});
}

function decodeReceiptSegmentStatus(result, version) {
  const invalid=()=>new TripleBitReadError('response_format','Invalid receipt segment status',200);
  const fields=['receipt_usage','segment_ids','cold_usage'];
  if (!isRecord(result)||Object.keys(result).length!==fields.length||!fields.every(k=>own(result,k))) throw invalid();
  const usage=decodeReceiptUsage(result.receipt_usage), ids=result.segment_ids, cold=result.cold_usage;
  const coldFields=['segments_used','segments_limit','segments_remaining','archived_receipts','entries_per_segment_limit'];
  if(usage.version!==version || !Array.isArray(ids)||ids.length>64||
      ids.some(id=>typeof id!=='string'||id.length!==64||!/^[0-9a-f]{64}$/u.test(id))||
      new Set(ids).size!==ids.length || !isRecord(cold)||Object.keys(cold).length!==coldFields.length||
      !coldFields.every(k=>own(cold,k))) throw invalid();
  const u64=n=>typeof n==='bigint'&&n>=0n&&n<=18446744073709551615n;
  const {segments_used:used,segments_limit:limit,segments_remaining:remaining,
    archived_receipts:archived,entries_per_segment_limit:per}=cold;
  if(![used,limit,remaining,archived,per].every(u64)||limit!==64n||per!==4096n||
      used!==BigInt(ids.length)||remaining!==limit-used||archived<used||archived>used*per) throw invalid();
  return Object.freeze({...usage,segmentIds:Object.freeze(ids.slice()),segmentsUsed:used,segmentsLimit:limit,
    segmentsRemaining:remaining,archivedReceipts:archived,entriesPerSegmentLimit:per});
}

function decodeWriteReceipt(reply, id) {
  if (reply.status === 404) return null;
  const result=reply.data;
  const invalid = () => new TripleBitReadError('response_format', 'Invalid recorded write receipt', 200);
  if (!isRecord(result) || Object.keys(result).length !== 6 ||
      !['status','request_id','previous_version','committed_version','inserted','deleted'].every(k => own(result,k)) ||
      result.status !== 'committed' || result.request_id !== id ||
      !catalogVersion(result.previous_version) || !catalogVersion(result.committed_version) ||
      result.previous_version === result.committed_version) throw invalid();
  const u64 = n => typeof n === 'bigint' && n >= 0n && n <= 18446744073709551615n;
  if (!u64(result.inserted) || !u64(result.deleted)) throw invalid();
  return Object.freeze({requestId:id, previousVersion:result.previous_version,
    committedVersion:result.committed_version, inserted:result.inserted, deleted:result.deleted});
}

function decodeActiveReceipts(result, limit, after, version) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid active receipt page', 200);
  const fields = ['scope','receipt_usage','receipts','next_after'];
  if (!isRecord(result) || Object.keys(result).length !== fields.length ||
      !fields.every(k => own(result,k)) || result.scope !== 'active_receipts' ||
      !Array.isArray(result.receipts)) throw invalid();
  const usage = decodeReceiptUsage(result.receipt_usage);
  const count = BigInt(result.receipts.length), bound = usage.used < BigInt(limit) ? usage.used : BigInt(limit);
  if ((version !== undefined && usage.version !== version) || count > bound ||
      (after === undefined && count !== bound)) throw invalid();
  let prior = after;
  const receipts = result.receipts.map(row => {
    const id = isRecord(row) && row.request_id;
    if (typeof id !== 'string' || id.length !== 32 || !/^[0-9a-f]{32}$/u.test(id) || (prior !== undefined && id <= prior)) throw invalid();
    prior = id;
    return decodeWriteReceipt({status:200,data:row},id);
  });
  const nextAfter = result.next_after;
  if (nextAfter !== null) {
    if (typeof nextAfter !== 'string' || receipts.length !== limit || nextAfter !== prior ||
        receipts.length === 0 || usage.used <= count) throw invalid();
  } else if (after === undefined && usage.used > count) throw invalid();
  return Object.freeze({usage,receipts:Object.freeze(receipts),nextAfter});
}

const queryIdentifier = value => typeof value === 'string' && /^[A-Za-z0-9_-]{1,64}$/u.test(value);

function decodeDatasetReadiness({status, data}) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid dataset readiness response', status);
  if (!isRecord(data) || data.check !== 'metadata') throw invalid();
  if (status === 503 && data.status === 'not_ready') {
    if (Object.keys(data).length !== 3 || !['stale_dataset', 'metadata_unavailable', 'probe_busy',
        'probe_timeout', 'probe_failed'].includes(data.reason)) throw invalid();
    return Object.freeze({ready: false, reason: data.reason});
  }
  const keys = ['status', 'check', 'graphs', 'named_graphs', 'wal_segments'];
  const pinned = own(data, 'version');
  const u64 = n => typeof n === 'bigint' && n >= 0n && n <= 18446744073709551615n;
  if (status !== 200 || data.status !== 'ready' ||
      Object.keys(data).length !== keys.length + Number(pinned) ||
      !keys.every(k => own(data, k)) || (pinned && !catalogVersion(data.version)) ||
      ![data.graphs, data.named_graphs, data.wal_segments].every(u64) ||
      data.graphs !== data.named_graphs + 1n) throw invalid();
  return Object.freeze({ready: true, graphs: data.graphs, namedGraphs: data.named_graphs,
    walSegments: data.wal_segments, version: pinned ? data.version : null});
}

function decodeActiveQueries(result) {
  const invalid = () => new TripleBitReadError('response_format','Invalid active query list',200);
  if (!isRecord(result) || Object.keys(result).length !== 1 ||
      !own(result,'queries') || !Array.isArray(result.queries)) throw invalid();
  let previous = '';
  const queries = result.queries.map(q => {
    if (!isRecord(q) || Object.keys(q).length !== 3 ||
        !['id','state','elapsed_ms'].every(k => own(q,k)) ||
        !queryIdentifier(q.id) || q.id <= previous ||
        !['queued','running','cancelling'].includes(q.state) ||
        typeof q.elapsed_ms !== 'bigint' || q.elapsed_ms < 0n ||
        q.elapsed_ms > 18446744073709551615n) throw invalid();
    previous=q.id;
    return Object.freeze({id:q.id,state:q.state,elapsedMs:q.elapsed_ms});
  });
  return Object.freeze(queries);
}

function decodeWalInventory(result, catalog) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid WAL inventory page', 200);
  if (!isRecord(result) || Object.keys(result).length !== 5 ||
      !['version', 'graphs', 'wal_segments', 'wal_logical_bytes', 'next_offset'].every(k => own(result, k))) throw invalid();
  const {wal_segments: segments, wal_logical_bytes: sizes, next_offset: next} = result;
  if (next !== null && (typeof next !== 'bigint' || next > BigInt(Number.MAX_SAFE_INTEGER))) throw invalid();
  const page = decodeCatalog({...result, next_offset: next === null ? null : Number(next)}, catalog);
  if (!Array.isArray(segments) || !Array.isArray(sizes) ||
      segments.length !== page.graphs.length || sizes.length !== page.graphs.length) throw invalid();
  const u64 = n => typeof n === 'bigint' && n >= 0n && n <= 18446744073709551615n;
  const graphs = page.graphs.map((graph, i) => {
    if (!u64(segments[i]) || !u64(sizes[i]) || (segments[i] === 0n && sizes[i] !== 0n)) throw invalid();
    return {graph, walSegments: segments[i], walLogicalBytes: sizes[i]};
  });
  return {version: page.version, graphs, nextCursor: page.nextCursor};
}

const checkpointIri = v => wireString(v) && /^[A-Za-z][A-Za-z0-9+.-]*:.+/u.test(v) &&
  Buffer.byteLength(v, 'utf8') <= IRI_LIMIT && !/%(?![0-9A-Fa-f]{2})/u.test(v) &&
  !/[\s\u0000-\u0020\u007F-\u009F<>"{}|^\x60\\]/u.test(v);

function checkpointParameters(options) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(k => !['mode','minWalSegments','graph','version'].includes(k))) {
    throw new TypeError('Expected checkpoint preview options');
  }
  const {mode = 'full', minWalSegments, graph, version} = options;
  if (mode !== 'full' && mode !== 'wal') throw new TypeError('Expected full or wal checkpoint mode');
  const floor = mode === 'wal' ? 2 : 1;
  const minimum = minWalSegments === undefined ? floor : minWalSegments;
  if (!Number.isInteger(minimum) || minimum < floor || minimum > 2147483647) {
    throw new RangeError('Invalid minimum WAL segment count');
  }
  if (graph !== undefined && graph !== 'DEFAULT' && !checkpointIri(graph)) {
    throw new TypeError('Expected DEFAULT or a raw named graph IRI');
  }
  if (version !== undefined && !catalogVersion(version)) throw new TypeError('Invalid catalog version');
  const params = new URLSearchParams({mode});
  if (minWalSegments !== undefined) params.set('min_wal_segments', String(minimum));
  if (graph !== undefined) params.set('graph', graph);
  if (version !== undefined) params.set('version', version);
  return {mode, minimum, graph, version, params};
}

function decodeCheckpointPlan(result, requested) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid checkpoint plan', 200);
  const wal = requested.mode === 'wal';
  const fields = ['scope','version','min_wal_segments','eligible_graphs','skipped_graphs',
                  ...(wal ? ['eligible_graph_limit','graph_limit_exceeded'] : [])];
  const u64 = v => typeof v === 'bigint' && v >= 0n && v <= 18446744073709551615n;
  if (!isRecord(result) || Object.keys(result).length !== fields.length || !fields.every(k => own(result, k)) ||
      result.scope !== (wal ? 'wal_compaction_plan' : 'checkpoint_plan') ||
      !catalogVersion(result.version) || (requested.version !== undefined && result.version !== requested.version) ||
      result.min_wal_segments !== BigInt(requested.minimum) || !u64(result.skipped_graphs) ||
      !Array.isArray(result.eligible_graphs)) throw invalid();
  const names = new Set();
  const expected = requested.graph === 'DEFAULT' ? null : requested.graph;
  const eligibleGraphs = result.eligible_graphs.map(entry => {
    if (!isRecord(entry) || Object.keys(entry).length !== 2 || !own(entry, 'graph') || !own(entry, 'wal_segments') ||
        (entry.graph !== null && !checkpointIri(entry.graph)) || names.has(entry.graph) ||
        !u64(entry.wal_segments) || entry.wal_segments < BigInt(requested.minimum) ||
        (requested.graph !== undefined && entry.graph !== expected)) throw invalid();
    names.add(entry.graph);
    return {graph: entry.graph, walSegments: entry.wal_segments};
  });
  if (requested.graph !== undefined && BigInt(eligibleGraphs.length) + result.skipped_graphs !== 1n) throw invalid();
  const plan = {version: result.version, mode: requested.mode, minWalSegments: requested.minimum,
                eligibleGraphs, skippedGraphs: result.skipped_graphs};
  if (wal) {
    if (typeof result.eligible_graph_limit !== 'bigint' || result.eligible_graph_limit < 1n ||
        result.eligible_graph_limit > 2147483647n ||
        typeof result.graph_limit_exceeded !== 'boolean' ||
        result.graph_limit_exceeded !== (BigInt(eligibleGraphs.length) > result.eligible_graph_limit)) throw invalid();
    return {...plan, eligibleGraphLimit: Number(result.eligible_graph_limit), graphLimitExceeded: result.graph_limit_exceeded};
  }
  return {...plan, eligibleGraphLimit: null, graphLimitExceeded: null};
}

function verificationParameters(options) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(k => !['graph','version','queryId','withTripleCount'].includes(k)) ||
      !own(options, 'version')) throw new TypeError('Expected exact catalog version and optional graph/queryId');
  const version = options.version;
  const graph = own(options, 'graph') ? options.graph : undefined;
  const queryId = own(options, 'queryId') ? options.queryId : undefined;
  const withTripleCount = own(options,'withTripleCount') ? options.withTripleCount : false;
  if (typeof withTripleCount !== 'boolean' || (withTripleCount && graph === undefined)) throw new TypeError('withTripleCount requires a single graph and a boolean flag');
  if (!catalogVersion(version)) throw new TypeError('Invalid catalog version');
  if (graph !== undefined && graph !== 'DEFAULT' && !checkpointIri(graph)) throw new TypeError('Expected DEFAULT or raw named graph IRI');
  if (queryId !== undefined && !queryIdentifier(queryId)) throw new TypeError('Invalid query identifier');
  const params=new URLSearchParams({version});
  if (graph !== undefined) params.set('graph',graph);
  if (withTripleCount) params.set('with_triple_count','true');
  return {params,graph:graph === 'DEFAULT' ? null : graph,version,queryId,withTripleCount};
}

function decodeVerification(result, requested) {
  const invalid=()=>new TripleBitReadError('response_format','Invalid verification receipt',200);
  const fields=['status','scope','version',requested.graph === undefined ? 'graphs' : 'graph'];
  if (requested.withTripleCount) fields.push('triples');
  if (!isRecord(result) || Object.keys(result).length !== fields.length || !fields.every(key => own(result,key)) || result.status !== 'verified' || result.version !== requested.version) throw invalid();
  if (requested.graph === undefined) {
    if (result.scope !== 'dataset' || typeof result.graphs !== 'bigint' || result.graphs < 1n ||
        result.graphs > 18446744073709551615n) throw invalid();
    return Object.freeze({scope:'dataset',version:result.version,graphs:result.graphs});
  }
  if (result.scope !== 'single_graph' || !own(result,'graph') || result.graph !== requested.graph) throw invalid();
  if (requested.withTripleCount) {
    if (typeof result.triples !== 'bigint' || result.triples < 0n || result.triples > 18446744073709551615n) throw invalid();
    return Object.freeze({scope:'single_graph',version:result.version,graph:result.graph,triples:result.triples});
  }
  return Object.freeze({scope:'single_graph',version:result.version,graph:result.graph});
}

function graphInfoParameters(options) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(k => !['graph','version','queryId'].includes(k)) ||
      !own(options,'version')) throw new TypeError('Expected exact catalog version and optional graph/queryId');
  const version=options.version;
  const graph=own(options,'graph') ? options.graph : 'DEFAULT';
  const queryId=own(options,'queryId') ? options.queryId : undefined;
  if (!catalogVersion(version)) throw new TypeError('Invalid catalog version');
  if (graph !== 'DEFAULT' && !checkpointIri(graph)) throw new TypeError('Expected DEFAULT or raw named graph IRI');
  if (queryId !== undefined && !queryIdentifier(queryId)) throw new TypeError('Invalid query identifier');
  return {params:new URLSearchParams({graph,version}),graph:graph==='DEFAULT'?null:graph,version,queryId};
}

function decodeGraphInfo(result,requested) {
  const invalid=()=>new TripleBitReadError('response_format','Invalid graph info receipt',200);
  const fields=['scope','graph','version','triples','wal_segments'];
  const u64=n=>typeof n==='bigint' && n>=0n && n<=18446744073709551615n;
  if (!isRecord(result) || Object.keys(result).length !== fields.length || !fields.every(key=>own(result,key)) ||
      result.scope !== 'single_graph' || result.version !== requested.version || result.graph !== requested.graph ||
      !u64(result.triples) || !u64(result.wal_segments)) throw invalid();
  return Object.freeze({graph:result.graph,version:result.version,triples:result.triples,walSegments:result.wal_segments});
}

function membershipParameters(options) {
  if(!isRecord(options)||Reflect.ownKeys(options).some(k=>!['dataGraph','schemaGraph','version','queryId'].includes(k))||
     !['dataGraph','schemaGraph','version'].every(k=>own(options,k))) throw new TypeError('Expected two named graphs and exact version');
  const {dataGraph,schemaGraph,version,queryId}=options;
  if(!checkpointIri(dataGraph)||!checkpointIri(schemaGraph)||dataGraph===schemaGraph||
     Buffer.byteLength(dataGraph)>2046||Buffer.byteLength(schemaGraph)>2046||!catalogVersion(version)||
     (queryId!==undefined&&!queryIdentifier(queryId))) throw new TypeError('Invalid membership selectors');
  return {dataGraph,schemaGraph,version,queryId,params:new URLSearchParams({data:dataGraph,schema:schemaGraph,version})};
}

function decodeMembership(result,requested,profile=null) {
  const invalid=()=>new TripleBitReadError('response_format','Invalid subclass membership receipt',200);
  if(!isRecord(result)||Object.keys(result).length!==(profile!==null?5:4)||
     !['version','data_graph','schema_graph','pairs'].every(k=>own(result,k))||
     (profile!==null&&result.profile!==profile)||
     result.version!==requested.version||result.data_graph!=='<'+requested.dataGraph+'>'||
     result.schema_graph!=='<'+requested.schemaGraph+'>'||!Array.isArray(result.pairs)||result.pairs.length>10000) throw invalid();
  const iri=term=>typeof term==='string'&&/^<[A-Za-z][A-Za-z0-9+.-]*:[^<>\s\x00-\x20\x7f"{}|^\x60\\]*>$/u.test(term)&&!/[\ud800-\udfff]/u.test(term);
  const seen=new Set();
  const pairs=result.pairs.map(row=>{
    if(!isRecord(row)||Object.keys(row).length!==2||!own(row,'entity')||!own(row,'class')||!iri(row.entity)||!iri(row.class)) throw invalid();
    const key=JSON.stringify([row.entity,row.class]);
    if(seen.has(key)) throw invalid();
    seen.add(key);
    return Object.freeze({entity:row.entity,classIri:row.class});
  });
  return Object.freeze({version:requested.version,dataGraph:requested.dataGraph,schemaGraph:requested.schemaGraph,pairs:Object.freeze(pairs),
    ...(profile!==null?{profile}:{})});
}

function healthParameters(options) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(k => !['graph','version'].includes(k))) {
    throw new TypeError('Expected graph readiness options');
  }
  const {graph = 'DEFAULT', version} = options;
  if (graph !== 'DEFAULT' && !checkpointIri(graph)) throw new TypeError('Expected DEFAULT or a raw named graph IRI');
  if (version !== undefined && !catalogVersion(version)) throw new TypeError('Invalid catalog version');
  const params = new URLSearchParams({graph});
  if (version !== undefined) params.set('version', version);
  return {graph: graph === 'DEFAULT' ? null : graph, version, params};
}

function decodeGraphHealth({status, data}, requested) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid graph readiness response', status);
  const fields = ['status','scope','check','graph', ...(status === 200 ? ['version','wal_segments'] : ['reason'])];
  if (!isRecord(data) || Object.keys(data).length !== fields.length || !fields.every(k => own(data, k)) ||
      data.scope !== 'single_graph' || data.check !== 'metadata' || data.graph !== requested.graph) throw invalid();
  if (status === 200) {
    if (data.status !== 'ready' || !catalogVersion(data.version) ||
        (requested.version !== undefined && data.version !== requested.version) ||
        typeof data.wal_segments !== 'bigint' || data.wal_segments < 0n ||
        data.wal_segments > 18446744073709551615n) throw invalid();
    return {graph: data.graph, ready: true, version: data.version, walSegments: data.wal_segments};
  }
  if (status !== 503 || data.status !== 'not_ready' ||
      !['metadata_unavailable','probe_timeout','probe_busy','probe_failed'].includes(data.reason)) throw invalid();
  return {graph: data.graph, ready: false, reason: data.reason};
}

function shaclParameters(options) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(k => !['dataGraph','shapesGraph','version'].includes(k))) {
    throw new TypeError('Expected SHACL validation options');
  }
  const {dataGraph, shapesGraph, version} = options;
  if ((dataGraph !== 'DEFAULT' && !checkpointIri(dataGraph)) || !checkpointIri(shapesGraph) ||
      dataGraph === shapesGraph) throw new TypeError('Expected distinct data and named shapes graphs');
  if (version !== undefined && !catalogVersion(version)) throw new TypeError('Invalid catalog version');
  const params = new URLSearchParams({data: dataGraph, shapes: shapesGraph});
  if (version !== undefined) params.set('version', version);
  return {dataGraph: dataGraph === 'DEFAULT' ? null : dataGraph, shapesGraph, version, params};
}

function decodeShaclReport(data, requested) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid SHACL validation report', 200);
  const fields = ['conforms','version','data_graph','shapes_graph','results'];
  if (!isRecord(data) || Object.keys(data).length !== fields.length || !fields.every(k => own(data,k)) ||
      data.data_graph !== requested.dataGraph || data.shapes_graph !== requested.shapesGraph ||
      !catalogVersion(data.version) || (requested.version !== undefined && data.version !== requested.version) ||
      typeof data.conforms !== 'boolean' || !Array.isArray(data.results) || data.conforms !== !data.results.length) {
    throw invalid();
  }
  const common = ['shape','focus','path','constraint'];
  const valueExpected = ['pattern','minInclusive','maxInclusive','minExclusive','maxExclusive',
    'equals','disjoint','languageIn','in','nodeKind','datatype','class','or','and','xone','not','node'];
  const u64 = n => typeof n === 'bigint' && n >= 0n && n <= 18446744073709551615n;
  const findings = data.results.map(row => {
    if (!isRecord(row) || !common.every(k => own(row,k)) ||
        !['shape','focus','constraint'].every(k => typeof row[k] === 'string' && row[k]) ||
        (row.path !== null && typeof row.path !== 'string')) throw invalid();
    let required;
    switch (row.constraint) {
      case 'minCount': case 'maxCount': required = ['count','bound']; break;
      case 'qualifiedMinCount': case 'qualifiedMaxCount': required = ['count','bound','expected']; break;
      case 'minLength': case 'maxLength': required = ['value','length','bound']; break;
      case 'uniqueLang': required = ['language','count']; break;
      case 'hasValue': required = ['expected']; break;
      case 'closed': required = ['value']; break;
      case 'lessThan': case 'lessThanOrEquals': required = ['value','expected','comparison_value']; break;
      default:
        if (!valueExpected.includes(row.constraint)) throw invalid();
        required = ['value','expected'];
    }
    const allowed = [...common,...required,'inverse_predicate','messages','severity'];
    if (!required.every(k => own(row,k)) || Object.keys(row).some(k => !allowed.includes(k))) throw invalid();
    for (const k of [...required, ...(own(row,'inverse_predicate') ? ['inverse_predicate'] : [])]) {
      if (['count','bound','length'].includes(k)) {
        if (!u64(row[k]) && !(k === 'length' && row[k] === null)) throw invalid();
      } else if (typeof row[k] !== 'string') throw invalid();
    }
    if (['or','and','xone','not','node'].includes(row.constraint) && (!/^(?:<[^<>\s]+>|_:[^<>\s]+)$/u.test(row.expected) || /\s/u.test(row.expected))) throw invalid();
    if (['qualifiedMinCount','qualifiedMaxCount'].includes(row.constraint) &&
        (!/^(?:<[^<>\s]+>|_:[^<>\s]+)$/u.test(row.expected) || /\s/u.test(row.expected) ||
         !(row.constraint === 'qualifiedMinCount' ? row.count < row.bound : row.count > row.bound))) throw invalid();
    if (own(row, 'severity') && (typeof row.severity !== 'string' || !/^<[^<>\s]+>$/u.test(row.severity))) throw invalid();
    if (own(row, 'messages') && (!Array.isArray(row.messages) || !row.messages.length ||
        !row.messages.every(v => typeof v === 'string' && v.length) || new Set(row.messages).size !== row.messages.length)) throw invalid();
    return Object.freeze(Object.fromEntries(Object.entries(row).map(([k,v]) =>
      [k === 'inverse_predicate' ? 'inversePredicate' : k === 'comparison_value' ? 'comparisonValue' : k,
        k === 'messages' ? Object.freeze([...v]) : v])));
  });
  return Object.freeze({conforms: data.conforms, version: data.version, dataGraph: data.data_graph,
    shapesGraph: data.shapes_graph, results: Object.freeze(findings)});
}

function updatePreviewParameters(sparql, options) {
  if (!wireString(sparql) || !sparql.trim() || Buffer.byteLength(sparql,'utf8') > REPLY_LIMIT)
    throw new TypeError('Expected a nonempty update of at most 1 MiB');
  if (!isRecord(options) || Reflect.ownKeys(options).some(k=>!['version','dataGraph','shapesGraph'].includes(k)))
    throw new TypeError('Expected update preview options');
  const {version, dataGraph, shapesGraph} = options;
  if (!catalogVersion(version)) throw new TypeError('Invalid catalog version');
  if ((dataGraph === undefined) !== (shapesGraph === undefined) ||
      shapesGraph !== undefined && ((dataGraph !== 'DEFAULT' && !checkpointIri(dataGraph))
        || !checkpointIri(shapesGraph) || dataGraph === shapesGraph))
    throw new TypeError('Expected distinct data and named shapes graphs, or neither');
  const params = new URLSearchParams({version});
  if (shapesGraph !== undefined) {
    params.set('data',dataGraph); params.set('shapes',shapesGraph);
  }
  return {version, dataGraph:dataGraph === 'DEFAULT' ? null : dataGraph, shapesGraph, params};
}

function decodeUpdatePreview(data, requested) {
  const invalid = () => new TripleBitReadError('response_format','Invalid update preview response',200);
  if (!isRecord(data) || data.version !== requested.version) throw invalid();
  if (data.status === 'rejected') {
    const fields=['status','version','shacl_conforms','data_graph','shapes_graph','results'];
    if (requested.shapesGraph === undefined || Object.keys(data).length !== fields.length ||
        !fields.every(k=>own(data,k)) || data.shacl_conforms !== false || data.data_graph !== requested.dataGraph ||
        data.shapes_graph !== requested.shapesGraph) throw invalid();
    const report=decodeShaclReport({conforms:false,version:data.version,data_graph:data.data_graph,
      shapes_graph:data.shapes_graph,results:data.results},requested);
    return Object.freeze({status:'rejected',version:data.version,shaclConforms:false,report});
  }
  const checked = requested.shapesGraph !== undefined;
  const fields=['status','version','staged_inserted','staged_deleted','registered_graphs','removed_graphs',
    ...(checked?['shacl_conforms']:[])];
  const u64=n=>typeof n==='bigint'&&n>=0n&&n<=18446744073709551615n;
  if (data.status !== 'preview' || Object.keys(data).length !== fields.length || !fields.every(k=>own(data,k)) ||
      !u64(data.staged_inserted) || !u64(data.staged_deleted) || checked && data.shacl_conforms!==true) throw invalid();
  const graphs=terms=>{
    if(!Array.isArray(terms)||!terms.every(checkpointIri)||new Set(terms).size!==terms.length) throw invalid();
    return Object.freeze([...terms]);
  };
  const registeredGraphs=graphs(data.registered_graphs), removedGraphs=graphs(data.removed_graphs);
  const removed=new Set(removedGraphs);
  if(registeredGraphs.some(g=>removed.has(g))) throw invalid();
  return Object.freeze({status:'preview',version:data.version,stagedInserted:data.staged_inserted,
    stagedDeleted:data.staged_deleted,registeredGraphs,removedGraphs,shaclConforms:checked?true:null});
}

const explorationFields = ['graph', 'allGraphs', 'predicates', 'direction', 'maxHops', 'maxEdges', 'version'];

function explorationTerm(input, allowBlank = false) {
  if (!wireString(input) || input.length > IRI_LIMIT || Buffer.byteLength(input, 'utf8') > IRI_LIMIT) {
    throw new TypeError('Expected an RDF resource up to 2048 UTF-8 bytes');
  }
  if (allowBlank && input.startsWith('_:') && input.length > 2 &&
      !/[\s\u0000-\u0020\u007F-\u0085<>]/u.test(input.slice(2))) return input;
  const iri = input.startsWith('<') && input.endsWith('>') ? input.slice(1, -1) : input;
  if (!/^[A-Za-z][A-Za-z0-9+.-]*:/u.test(iri) || /[\s\u0000-\u0020\u007F-\u0085<>"{}|^\x60\\]/u.test(iri)) {
    throw new TypeError('Expected an absolute IRI or a blank node with its committed version');
  }
  return '<' + iri + '>';
}

function explorationParameters(endpoints, options, name) {
  if (!isRecord(options) || Reflect.ownKeys(options).some(key => !explorationFields.includes(key))) {
    throw new TypeError('Expected ' + name.toLowerCase() + ' options');
  }
  const get = (name, fallback) => {
    const value = own(options, name) ? options[name] : undefined;
    return value === undefined ? fallback : value;
  };
  const allGraphs = get('allGraphs', false);
  const selected = get('graph', null);
  if (typeof allGraphs !== 'boolean' || (allGraphs && selected !== null)) {
    throw new TypeError('Select a named graph or all graphs, not both');
  }
  const version = get('version');
  if (version !== undefined && !catalogVersion(version)) throw new TypeError('Invalid dataset version');
  const terms = Object.fromEntries(Object.entries(endpoints).map(([key, value]) =>
    [key, explorationTerm(value, version !== undefined)]));
  const graph = selected === null ? null : explorationTerm(selected);
  const direction = get('direction', 'out');
  const maxHops = get('maxHops', 8);
  const maxEdges = get('maxEdges', 200);
  if (!['out', 'in', 'both'].includes(direction)) throw new TypeError('Expected direction out, in or both');
  if (!Number.isInteger(maxHops) || maxHops < 1 || maxHops > 64 ||
      !Number.isInteger(maxEdges) || maxEdges < 1 || maxEdges > 1000) {
    throw new RangeError(name + ' needs 1–64 hops and 1–1000 examined edges');
  }
  const list = get('predicates', []);
  if (!Array.isArray(list)) throw new TypeError('Expected an array of predicate IRIs');
  const count = list.length;
  if (!Number.isInteger(count) || count < 0 || count > 8) throw new RangeError('Expected up to eight predicate IRIs');
  const predicates = new Set();
  for (let i = 0; i < count; i++) {
    if (!own(list, i)) throw new TypeError('Expected a predicate IRI at each index');
    const value = explorationTerm(list[i]);
    if (predicates.has(value)) throw new TypeError('Expected distinct predicate IRIs');
    predicates.add(value);
  }
  const params = new URLSearchParams({...terms, direction, max_hops: String(maxHops), max_edges: String(maxEdges)});
  if (graph !== null) params.set('graph', graph);
  else if (allGraphs) params.set('scope', 'all');
  if (version !== undefined) params.set('version', version);
  for (const predicate of predicates) params.append('predicate', predicate);
  const query = params.toString();
  if (query.length > 8192) throw new RangeError(name + ' parameters exceed 8192 bytes');
  return {query, ...terms, graph, allGraphs, direction, maxHops, maxEdges, version, predicates};
}

const originalResource = value => wireString(value) &&
  ((value.startsWith('<') && value.endsWith('>') && value.length > 2) ||
   (value.startsWith('_:') && value.length > 2));

function decodeNeighborhood(data, requested) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid neighborhood witness', 200);
  if (!isRecord(data)) throw invalid();
  const {root, version, examined_edges: examinedEdges, truncated, edges} = data;
  if (root !== requested.node || !catalogVersion(version) ||
      (requested.version !== undefined && version !== requested.version) ||
      !Number.isInteger(examinedEdges) || examinedEdges < 0 || examinedEdges > requested.maxEdges ||
      typeof truncated !== 'boolean' || (truncated && examinedEdges !== requested.maxEdges) ||
      !Array.isArray(edges) || edges.length > examinedEdges) throw invalid();

  const visited = new Map([[root, 0]]);
  let lastHop = 0;
  const witnesses = edges.map(row => {
    if (!isRecord(row)) throw invalid();
    const {graph, subject, predicate, object, neighbor, direction, hop} = row;
    if ((graph !== null && (!originalResource(graph) || !graph.startsWith('<'))) ||
        (!requested.allGraphs && graph !== requested.graph) ||
        !originalResource(subject) || !originalResource(predicate) || !predicate.startsWith('<') ||
        !wireString(object) || !object || !wireString(neighbor) || !neighbor ||
        (requested.predicates.size && !requested.predicates.has(predicate)) ||
        !['out', 'in'].includes(direction) || (requested.direction !== 'both' && direction !== requested.direction) ||
        !Number.isInteger(hop) || hop < Math.max(1, lastHop) || hop > requested.maxHops) throw invalid();
    const parent = direction === 'out' ? subject : object;
    const child = direction === 'out' ? object : subject;
    if (!originalResource(parent) || child !== neighbor || visited.has(child) || visited.get(parent) !== hop - 1) {
      throw invalid();
    }
    visited.set(child, hop);
    lastHop = hop;
    return {graph, subject, predicate, object, neighbor, direction, hop};
  });
  return {root, version, examinedEdges, truncated, edges: witnesses};
}

function pathResource(value, allowBlank = true) {
  if (!originalResource(value)) return false;
  if (value.startsWith('_:')) return allowBlank && !/[\s\u0000-\u0020\u007F-\u0085<>]/u.test(value.slice(2));
  const iri = value.slice(1, -1);
  return /^[A-Za-z][A-Za-z0-9+.-]*:/u.test(iri) && !/[\s\u0000-\u0020\u007F-\u0085<>"{}|^\x60\\]/u.test(iri);
}

function decodeShortestPath(data, requested) {
  const invalid = () => new TripleBitReadError('response_format', 'Invalid shortest path witness', 200);
  if (!isRecord(data)) throw invalid();
  const {status, version, examined_edges: examinedEdges, edges} = data;
  const {source, target, maxHops, maxEdges} = requested;
  const same = source === target;
  if (!['found', 'unreachable', 'hop_limit', 'edge_limit'].includes(status) ||
      !catalogVersion(version) || (requested.version !== undefined && version !== requested.version) ||
      !Number.isInteger(examinedEdges) || examinedEdges < 0 || examinedEdges > maxEdges ||
      !Array.isArray(edges) || edges.length > Math.min(maxHops, examinedEdges)) throw invalid();
  if (status !== 'found') {
    if (edges.length || (same && status !== 'unreachable') ||
        (status === 'edge_limit' && examinedEdges !== maxEdges) ||
        (status === 'hop_limit' && examinedEdges < maxHops)) throw invalid();
    return {source, target, status, version, examinedEdges, edges: []};
  }
  if (same !== (edges.length === 0)) throw invalid();
  let current = source;
  const visited = new Set([source]);
  const witnesses = edges.map(row => {
    if (!isRecord(row)) throw invalid();
    const {graph, subject, predicate, object, neighbor, direction} = row;
    if ((graph !== null && !pathResource(graph, false)) || (!requested.allGraphs && graph !== requested.graph) ||
        !pathResource(subject) || !pathResource(predicate, false) || !pathResource(object) ||
        (requested.predicates.size && !requested.predicates.has(predicate)) ||
        !['out', 'in'].includes(direction) || (requested.direction !== 'both' && direction !== requested.direction)) {
      throw invalid();
    }
    const from = direction === 'out' ? subject : object;
    const to = direction === 'out' ? object : subject;
    if (from !== current || to !== neighbor || visited.has(to)) throw invalid();
    current = to;
    visited.add(to);
    return {graph, subject, predicate, object, neighbor, direction};
  });
  if (current !== target) throw invalid();
  return {source, target, status, version, examinedEdges, edges: witnesses};
}

export class TripleBitReader {
  #address;

  constructor(options = {}) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs'].includes(key)))
      throw new TypeError('Expected local HTTP reader options');
    const {port = 7878, timeoutMs = 10000} = options;
    this.#address = localAddress(port, timeoutMs);
  }

  async select(sparql, dataset, queryOptions) {
    return decodeSelect(await query({...this.#address, path: '/v1/sparql', media: RESULTS, dataset, queryOptions}, sparql));
  }

  async ask(sparql, dataset, queryOptions) {
    return decodeAsk(await query({...this.#address, path: '/v1/sparql', media: RESULTS, dataset, queryOptions}, sparql));
  }

  async graph(sparql, dataset, queryOptions) {
    if (arguments.length > 3) throw new TypeError('Expected a query and optional dataset and query ID options');
    return query({...this.#address, path: '/v1/sparql', media: NTRIPLES, dataset, queryOptions}, sparql);
  }

  async explain(sparql) {
    if (arguments.length !== 1) throw new TypeError('Expected only the SPARQL query');
    return requestExplain(this.#address, undefined, sparql);
  }

  async getGraph(iri = null, options = {}) {
    const {selector, version} = graphReadParameters(iri, options);
    const headers = {'Accept': NTRIPLES};
    if (version !== undefined) headers['X-TripleBit-Expect-Version'] = version;
    return requestRead({...this.#address, path: '/v1/data?' + selector,
      media: NTRIPLES, headers, method: 'GET', graphVersion: version});
  }

  async listGraphs(options = {}) {
    const catalog = catalogParameters(options);
    const result = await requestRead({...this.#address, path: '/v1/graphs?' + catalog.params,
      media: JSON_MEDIA, headers: {'Accept': JSON_MEDIA}, method: 'GET', jsonKind: 'catalog'});
    return decodeCatalog(result, catalog);
  }

  async neighborhood(node, options = {}) {
    const scope = explorationParameters({node}, options, 'Neighborhood');
    const data = await requestRead({...this.#address, path: '/v1/neighborhood?' + scope.query,
      media: JSON_MEDIA, headers: {'Accept': JSON_MEDIA}, method: 'GET', jsonKind: 'neighborhood'});
    return decodeNeighborhood(data, scope);
  }

  async shortestPath(source, target, options = {}) {
    const scope = explorationParameters({source, target}, options, 'Shortest path');
    const data = await requestRead({...this.#address, path: '/v1/shortest-path?' + scope.query,
      media: JSON_MEDIA, headers: {'Accept': JSON_MEDIA}, method: 'GET', jsonKind: 'shortestPath'});
    return decodeShortestPath(data, scope);
  }

  async retrieveKeyword(options) {
    return this.#retrieve(options, true);
  }

  async retrieve(options) {
    return this.#retrieve(options, false);
  }

  async #retrieve(options, keywordOnly) {
    const query = evidenceRequest(options, keywordOnly);
    const body = JSON.stringify(query);
    const size = Buffer.byteLength(body, 'utf8');
    if (size > 128 * 1024) throw new RangeError('Evidence request exceeds 128 KiB');
    const headers = {'Accept': JSON_MEDIA, 'Content-Type': `${JSON_MEDIA}; charset=utf-8`,
                     'Content-Length': size};
    const result = await requestRead({...this.#address, path: '/v1/retrieve', media: JSON_MEDIA, headers}, body);
    return decodeEvidence(result, query, keywordOnly);
  }
}


const RANK_LIMITS = Object.freeze({maxHops:[3,8,'max_hops'],maxNodes:[512,1024,'max_nodes'],
  maxEdges:[1000,1000,'max_edges'],iterations:[20,32,'iterations'],topK:[20,32,'top_k']});
const RANK_STATUSES = new Set(['complete','unknown_seed','node_limit','edge_limit','term_limit','label_limit','workspace_limit']);
const RANK_IRI_WHITESPACE = /[\u0000-\u0020\u007F-\u009F\u00A0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000<>"{}|^\x60]/u;
const utf8Compare = (a,b) => Buffer.compare(Buffer.from(a,'utf8'),Buffer.from(b,'utf8'));

function rankIri(value) {
  if (!wireString(value)) throw new TypeError('Expected rank IRI');
  const raw = value.startsWith('<') && value.endsWith('>') ? value.slice(1,-1) : value;
  const term = '<'+raw+'>';
  if (!/^[A-Za-z][A-Za-z0-9+.-]*:.+/u.test(raw) || RANK_IRI_WHITESPACE.test(raw) ||
      raw.includes('\\') || /%(?![0-9A-Fa-f]{2})/u.test(raw) || Buffer.byteLength(term)>2048)
    throw new TypeError('Expected an absolute rank IRI up to 2048 UTF-8 bytes');
  return term;
}
function rankTerm(value) {
  if (!wireString(value) || !value.startsWith('<') || !value.endsWith('>') ||
      value.length<3 || Buffer.byteLength(value)>4096) return false;
  const raw=value.slice(1,-1);
  for (let i=0;i<raw.length;) {
    if (raw[i]==='\\') {
      const escape=/^\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})/u.exec(raw.slice(i));
      if (!escape) return false;
      const cp=parseInt(escape[0].slice(2),16);
      if (cp>0x10ffff || (cp>=0xd800 && cp<=0xdfff)) return false;
      i+=escape[0].length;
    } else {
      const cp=raw.codePointAt(i), c=String.fromCodePoint(cp);
      if(RANK_IRI_WHITESPACE.test(c)) return false;
      i+=c.length;
    }
  }
  return true;
}
function rankParameters(seed, options) {
  const keys=['predicates','graph','version','queryId',...Object.keys(RANK_LIMITS)];
  if (!isRecord(options) || Reflect.ownKeys(options).some(k=>!keys.includes(k)))
    throw new TypeError('Expected personalized rank options');
  seed=rankIri(seed);
  const {graph=null,version,queryId}=options;
  const selectedGraph=graph===null?null:rankIri(graph);
  if (!Array.isArray(options.predicates)||options.predicates.length<1||options.predicates.length>8)
    throw new TypeError('Expected one to eight distinct rank predicate IRIs');
  const predicates=Array.from(options.predicates,rankIri).sort(utf8Compare);
  if(new Set(predicates).size!==predicates.length) throw new TypeError('Duplicate rank predicate');
  if(version!==undefined&&!catalogVersion(version)) throw new TypeError('Invalid catalog version');
  if(queryId!==undefined&&(!queryIdentifier(queryId)||/[^A-Za-z0-9_-]/u.test(queryId)))
    throw new TypeError('Invalid query identifier');
  const bounds={};
  const pairs=[['seed',seed]];
  if(selectedGraph!==null) pairs.push(['graph',selectedGraph]);
  for(const p of predicates) pairs.push(['predicate',p]);
  for(const [key,[fallback,max,wire]] of Object.entries(RANK_LIMITS)) {
    const n=options[key]===undefined?fallback:options[key];
    if(!Number.isInteger(n)||n<1||n>max) throw new RangeError('Invalid '+key+' rank bound');
    bounds[key]=n; pairs.push([wire,String(n)]);
  }
  if(version!==undefined) pairs.push(['version',version]);
  // Python urlencode / quote_plus spelling, including ASCII ~.
  const encode=v=>encodeURIComponent(v).replace(/[!'()*]/gu,c=>'%'+c.charCodeAt(0).toString(16).toUpperCase()).replace(/%20/gu,'+');
  const query=pairs.map(([k,v])=>encode(k)+'='+encode(v)).join('&');
  if(Buffer.byteLength(query)>8192) throw new RangeError('Rank parameters exceed 8192 bytes');
  return {seed,graph:selectedGraph,predicates,version,queryId,query,...bounds};
}
function decodeRank(data, req) {
  const invalid=()=>new TripleBitReadError('response_format','Invalid personalized rank response',200);
  const fields=['status','seed','graph','predicates','max_hops','max_nodes','max_edges','top_k','requested_iterations',
    'damping','examined_edges','transition_edges','discovered_nodes','expanded_nodes','iterations','total_mass','ranks','version'];
  const exact=(obj,keys)=>isRecord(obj)&&Object.keys(obj).length===keys.length&&keys.every(k=>own(obj,k));
  if(!exact(data,fields)) throw invalid();
  // Retain exact JSON integer syntax, rather than accepting 1.0 or a
  // rounded fractional counter merely because JavaScript has one Number type.
  const counter=n=>typeof n==='bigint'&&n<=10000n ? Number(n) : NaN;
  const numeric=n=>typeof n==='bigint' ? Number(n) : n;
  data={...data};
  for(const key of ['max_hops','max_nodes','max_edges','top_k','requested_iterations',
    'examined_edges','transition_edges','discovered_nodes','expanded_nodes','iterations']) data[key]=counter(data[key]);
  data.total_mass=numeric(data.total_mass);
  if(Array.isArray(data.ranks)) data.ranks=data.ranks.map(row=>exact(row,['iri','hop','score'])?
      {...row,hop:counter(row.hop),score:numeric(row.score)}:row);
  if(!exact(data,fields)||!RANK_STATUSES.has(data.status)||!catalogVersion(data.version)||
     (req.version!==undefined&&data.version!==req.version)||data.seed!==req.seed||data.graph!==req.graph||
     !Array.isArray(data.predicates)||data.predicates.length!==req.predicates.length||
     data.predicates.some((p,i)=>p!==req.predicates[i])||
     data.max_hops!==req.maxHops||data.max_nodes!==req.maxNodes||data.max_edges!==req.maxEdges||
     data.top_k!==req.topK||data.requested_iterations!==req.iterations||data.damping!==0.85) throw invalid();
  const {status,version,examined_edges:examinedEdges,transition_edges:transitionEdges,
    discovered_nodes:discoveredNodes,expanded_nodes:expandedNodes,iterations,total_mass:totalMass,ranks}=data;
  const bounded=(n,max)=>Number.isInteger(n)&&n>=0&&n<=max;
  const finite=n=>typeof n==='number'&&Number.isFinite(n);
  const tolerance=1e-9;
  if(!bounded(examinedEdges,req.maxEdges)||!bounded(transitionEdges,examinedEdges)||
     !bounded(discoveredNodes,req.maxNodes)||!bounded(expandedNodes,discoveredNodes)||
     !bounded(iterations,req.iterations)||!finite(totalMass)||!Array.isArray(ranks)) throw invalid();
  let result=[];
  if(status!=='complete') {
    if(ranks.length||iterations!==0||totalMass!==0||
       (status==='unknown_seed'&&(examinedEdges||transitionEdges||discoveredNodes||expandedNodes))||
       (status==='edge_limit'&&examinedEdges!==req.maxEdges)||(status==='node_limit'&&discoveredNodes!==req.maxNodes)) throw invalid();
  } else {
    if(iterations!==req.iterations||expandedNodes<1||transitionEdges<discoveredNodes-1||
       Math.abs(totalMass-1)>tolerance||ranks.length!==Math.min(req.topK,discoveredNodes)) throw invalid();
    const seen=new Set(); let previous=null,mass=0,interior=0;
    result=ranks.map(row=>{
      if(!exact(row,['iri','hop','score'])||!rankTerm(row.iri)||seen.has(row.iri)||
         !bounded(row.hop,req.maxHops)||((row.hop===0)!==(row.iri===req.seed))||
         !finite(row.score)||row.score<0||row.score>1+tolerance||
         (previous&&(row.score>previous.score||(row.score===previous.score&&
            utf8Compare(row.iri.slice(1,-1),previous.iri.slice(1,-1))<0)))) throw invalid();
      previous=row;seen.add(row.iri);mass+=row.score;interior+=Number(row.hop<req.maxHops);
      return Object.freeze({iri:row.iri,hop:row.hop,score:row.score});
    });
    if(mass>totalMass+tolerance||(result.length===discoveredNodes&&
       (!seen.has(req.seed)||Math.abs(mass-totalMass)>tolerance||interior!==expandedNodes))) throw invalid();
  }
  return Object.freeze({status,seed:req.seed,graph:req.graph,predicates:Object.freeze(req.predicates.slice()),version,
    maxHops:req.maxHops,maxNodes:req.maxNodes,maxEdges:req.maxEdges,topK:req.topK,requestedIterations:req.iterations,
    damping:0.85,examinedEdges,transitionEdges,discoveredNodes,expandedNodes,iterations,totalMass,ranks:Object.freeze(result)});
}

// A broad (v1/v2) credential authorizes the configured database, not a sole
// graph. Keep this separate from the anonymous and graph-bound readers,
// and never expose arbitrary routes or mutation operations.
export class TripleBitAuthenticatedReader {
  #address;
  #token;

  constructor(options) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key))) {
      throw new TypeError('Expected local authenticated reader options');
    }
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/u.test(token)) {
      throw new TypeError('Expected a 43-character base64url read token');
    }
    this.#token = token;
  }

  async select(sparql, dataset, queryOptions) {
    if (arguments.length > 3) throw new TypeError('Expected a query and optional dataset and query ID options');
    return this.#decode(decodeSelect, await this.#query(RESULTS, sparql, dataset, queryOptions));
  }

  async ask(sparql, dataset, queryOptions) {
    if (arguments.length > 3) throw new TypeError('Expected a query and optional dataset and query ID options');
    return this.#decode(decodeAsk, await this.#query(RESULTS, sparql, dataset, queryOptions));
  }

  async graph(sparql, dataset, queryOptions) {
    if (arguments.length > 3) throw new TypeError('Expected a query and optional dataset and query ID options');
    return this.#query(NTRIPLES, sparql, dataset, queryOptions);
  }

  /** Version-pinned SELECT over the physical default graph. */
  async exportDefaultQueryTsv(sparql, options) {
    if (arguments.length !== 2) throw new TypeError('Expected a query and bulk export options');
    return requestVerifiedBulkTsv(this.#address,this.#token,sparql,null,options,
      TripleBitReadError,decodeCreationProblem);
  }

  /** Version-pinned SELECT over one exact named graph treated as default. */
  async exportNamedQueryTsv(rawGraphIri, sparql, options) {
    if (arguments.length !== 3 || typeof rawGraphIri !== 'string')
      throw new TypeError('Expected a named graph IRI, query and bulk export options');
    return requestVerifiedBulkTsv(this.#address,this.#token,sparql,rawGraphIri,options,
      TripleBitReadError,decodeCreationProblem);
  }

  async explain(sparql) {
    if (arguments.length !== 1) throw new TypeError('Expected only the SPARQL query');
    return requestExplain(this.#address, this.#token, sparql);
  }

  async getGraph(iri = null, options = {}) {
    if (arguments.length > 2) throw new TypeError('Expected a graph and optional version');
    const {selector, version} = graphReadParameters(iri, options);
    return requestFixedReadDocument(this.#address, this.#token, {
      path: '/v1/data?' + selector, method: 'GET', mediaType: NTRIPLES,
      name: 'Graph download', problems: AUTH_GRAPH_DOWNLOAD_PROBLEMS, graphVersion: version,
    });
  }

  async listGraphs(options = {}) {
    if (arguments.length > 1) throw new TypeError('Expected graph catalog options');
    const catalog = catalogParameters(options);
    const text = await requestFixedReadDocument(this.#address, this.#token, {
      path: '/v1/graphs?' + catalog.params, method: 'GET', mediaType: JSON_MEDIA,
      name: 'Graph catalog', problems: AUTH_GRAPH_CATALOG_PROBLEMS, nonempty: true,
    });
    try {
      const result = parseDistinctJson(text);
      if (!isRecord(result) || Object.keys(result).length !== 3 ||
          !['version', 'graphs', 'next_offset'].every(key => own(result, key))) throw new Error('Invalid graph catalog');
      return decodeCatalog(result, catalog);
    } catch {
      throw new TripleBitReadError('response_format', 'Invalid graph catalog page', 200);
    }
  }

  async neighborhood(node, options = {}) {
    if (arguments.length > 2) throw new TypeError('Expected a node and traversal options');
    const scope = explorationParameters({node}, options, 'Neighborhood');
    return decodeNeighborhood(await this.#explore('/v1/neighborhood', scope, 'Neighborhood'), scope);
  }

  async shortestPath(source, target, options = {}) {
    if (arguments.length > 3) throw new TypeError('Expected two nodes and traversal options');
    const scope = explorationParameters({source, target}, options, 'Shortest path');
    return decodeShortestPath(await this.#explore('/v1/shortest-path', scope, 'Shortest path'), scope);
  }

  async personalizedRank(seed, options) {
    if (arguments.length !== 2) throw new TypeError('Expected a seed and rank options');
    const scope = rankParameters(seed, options);
    const text = await requestFixedReadDocument(this.#address, this.#token, {
      path: '/v1/personalized-rank?' + scope.query, method: 'GET', mediaType: JSON_MEDIA,
      name: 'Personalized rank', problems: AUTH_RANK_PROBLEMS, nonempty: true,
      queryId: scope.queryId, rankFraming: true,
    });
    let parsed;
    try { parsed = parseDistinctJson(text,true); }
    catch { throw new TripleBitReadError('response_format', 'Invalid personalized rank JSON', 200); }
    return decodeRank(parsed, scope);
  }

  async #explore(path, scope, name) {
    const text = await requestFixedReadDocument(this.#address, this.#token, {
      path: path + '?' + scope.query, method: 'GET', mediaType: JSON_MEDIA,
      name, problems: AUTH_TRAVERSAL_PROBLEMS, nonempty: true,
    });
    try { return parseDistinctJson(text); }
    catch { throw new TripleBitReadError('response_format', 'Invalid ' + name.toLowerCase() + ' JSON', 200); }
  }

  #decode(decode, result) {
    try { return decode(result); }
    catch { throw new TripleBitReadError('response_format', 'Invalid SPARQL Results JSON', 200); }
  }

  #query(media, sparql, dataset, queryOptions) {
    return query({...this.#address, path: '/v1/sparql', media, token: this.#token, dataset, queryOptions}, sparql);
  }
}

// A separate operator-only surface; does not enable credentials on the
// anonymous reader or add write/maintenance execution methods.
export class TripleBitOperator {
  #address;
  #token;

  constructor(options = {}) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key)))
      throw new TypeError('Expected local operator options');
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token)) {
      throw new TypeError('Expected a 43-character base64url operator token');
    }
    this.#token = token;
  }

  async explain(sparql) {
    if (arguments.length !== 1) throw new TypeError('Expected only the SPARQL query');
    return requestExplain(this.#address, this.#token, sparql);
  }

  async activeReceipts(options = {}) {
    if (!isRecord(options) || !Reflect.ownKeys(options).every(k => ['limit','after','version'].includes(k))) {
      throw new TypeError('Invalid active receipt page options');
    }
    const {limit=50,after,version}=options;
    if (!Number.isInteger(limit) || limit<1 || limit>100 ||
        (version!==undefined && !catalogVersion(version)) ||
        (after!==undefined && (typeof after!=='string' || after.length!==32 || !/^[0-9a-f]{32}$/u.test(after) || version===undefined))) {
      throw new TypeError('Invalid active receipt page options');
    }
    const params=new URLSearchParams({limit:String(limit)});
    if(after!==undefined) params.set('after',after);
    if(version!==undefined) params.set('version',version);
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    const result=await requestRead({...this.#address,path:'/v1/maintenance/active-receipts?'+params,
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'activeReceipts'});
    return decodeActiveReceipts(result,limit,after,version);
  }

  async verifyDataset(options) {
    const requested=verificationParameters(options);
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    if (requested.queryId !== undefined) headers['X-TripleBit-Query-ID']=requested.queryId;
    const result=await requestRead({...this.#address,path:'/v1/maintenance/verify?'+requested.params,
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'verification'});
    return decodeVerification(result,requested);
  }

  async receiptPreflight(options) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(k => !['version','queryId'].includes(k)) ||
        !own(options,'version') || !catalogVersion(options.version)) throw new TypeError('Expected exact catalog version');
    const {version} = options;
    const queryId = own(options,'queryId') ? options.queryId : undefined;
    if (queryId !== undefined && !queryIdentifier(queryId)) throw new TypeError('Invalid query identifier');
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    if (queryId !== undefined) headers['X-TripleBit-Query-ID']=queryId;
    const result=await requestRead({...this.#address,path:'/v1/maintenance/receipt-preflight?'+new URLSearchParams({version}),
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'receiptPreflight'});
    return decodeReceiptPreflight(result,version);
  }

  async receiptSegmentStatus(options) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(k => !['version','queryId'].includes(k)) ||
        !own(options,'version') || !catalogVersion(options.version)) throw new TypeError('Expected exact catalog version');
    const {version} = options;
    const queryId = own(options,'queryId') ? options.queryId : undefined;
    if (queryId !== undefined && !queryIdentifier(queryId)) throw new TypeError('Invalid query identifier');
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    if (queryId !== undefined) headers['X-TripleBit-Query-ID']=queryId;
    const result=await requestRead({...this.#address,path:'/v1/maintenance/receipt-segment-status?'+new URLSearchParams({version}),
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'receiptSegmentStatus'});
    return decodeReceiptSegmentStatus(result,version);
  }

  async graphInfo(options) {
    const requested=graphInfoParameters(options);
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    if (requested.queryId !== undefined) headers['X-TripleBit-Query-ID']=requested.queryId;
    const result=await requestRead({...this.#address,path:'/v1/maintenance/info?'+requested.params,
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'graphInfo'});
    return decodeGraphInfo(result,requested);
  }

  async subclassMembership(options) {
    return this.#membership(options,"subclass-membership",null);
  }

  async domainRangeMembership(options) {
    return this.#membership(options,"domain-range-membership","domain_range_subclass");
  }

  async subpropertyMembership(options) {
    return this.#membership(options,"subproperty-membership","subproperty_domain_range_subclass");
  }

  async equivalentClassMembership(options) {
    return this.#membership(options,"equivalent-class-membership","equivalent_class_subclass");
  }

  async #membership(options,route,profile) {
    const requested=membershipParameters(options);
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    if(requested.queryId!==undefined) headers['X-TripleBit-Query-ID']=requested.queryId;
    const result=await requestRead({...this.#address,path:'/v1/maintenance/'+route+'?'+requested.params,
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'subclassMembership'});
    return decodeMembership(result,requested,profile);
  }

  async datasetReadiness() {
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    return decodeDatasetReadiness(await requestRead({...this.#address,path:'/v1/ready',
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'datasetReady'}));
  }

  async listQueries() {
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    const result=await requestRead({...this.#address,path:'/v1/queries',
      media:JSON_MEDIA,headers,method:'GET',jsonKind:'activeQueries'});
    return decodeActiveQueries(result);
  }

  async cancelQuery(id) {
    if (!queryIdentifier(id)) throw new TypeError('Expected 1–64 ASCII query identifier characters');
    const headers={'Accept':JSON_MEDIA,'Cache-Control':'no-cache',Authorization:'Bearer '+this.#token};
    await requestRead({...this.#address,path:'/v1/queries/'+id,
      media:JSON_MEDIA,headers,method:'DELETE',jsonKind:'queryCancel'});
  }

  async walInventory(options = {}) {
    const catalog = catalogParameters(options);
    const headers = {'Accept': JSON_MEDIA, Authorization: 'Bearer ' + this.#token};
    const result = await requestRead({...this.#address, path: '/v1/maintenance/wal?' + catalog.params,
      media: JSON_MEDIA, headers, method: 'GET', jsonKind: 'wal'});
    return decodeWalInventory(result, catalog);
  }

  async graphHealth(options = {}) {
    const probe = healthParameters(options);
    const headers = {'Accept': JSON_MEDIA, Authorization: 'Bearer ' + this.#token};
    const result = await requestRead({...this.#address, path: '/v1/maintenance/health?' + probe.params,
      media: JSON_MEDIA, headers, method: 'GET', jsonKind: 'health'});
    return decodeGraphHealth(result, probe);
  }

  async validateShacl(options) {
    const validation = shaclParameters(options);
    const headers = {'Accept': JSON_MEDIA, Authorization: 'Bearer ' + this.#token};
    const result = await requestRead({...this.#address, path: '/v1/maintenance/validate?' + validation.params,
      media: JSON_MEDIA, headers, method: 'GET', jsonKind: 'shacl'});
    return decodeShaclReport(result, validation);
  }

  async previewUpdate(sparql, options) {
    const preview = updatePreviewParameters(sparql, options);
    const headers = {'Accept': JSON_MEDIA, Authorization: 'Bearer ' + this.#token,
      'Content-Type': 'application/sparql-update; charset=utf-8', 'Content-Length': Buffer.byteLength(sparql,'utf8')};
    const result = await requestRead({...this.#address,path:'/v1/maintenance/update-preview?'+preview.params,
      media:JSON_MEDIA,headers,method:'POST',jsonKind:'preview'},sparql);
    return decodeUpdatePreview(result,preview);
  }

  async checkpointPlan(options = {}) {
    const plan = checkpointParameters(options);
    const headers = {'Accept': JSON_MEDIA, Authorization: 'Bearer ' + this.#token};
    const result = await requestRead({...this.#address, path: '/v1/maintenance/checkpoint?' + plan.params,
      media: JSON_MEDIA, headers, method: 'GET', jsonKind: 'checkpoint'});
    return decodeCheckpointPlan(result, plan);
  }
}

// A dedicated capacity monitor. It neither submits writes nor exposes
// individual receipts; server-side receipt_monitor authorization applies.
export class TripleBitReceiptMonitor {
  #address;
  #token;

  constructor(options = {}) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key)))
      throw new TypeError('Expected local receipt client options');
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token)) {
      throw new TypeError('Expected a 43-character base64url receipt monitor token');
    }
    this.#token = token;
  }

  async writeReceiptUsage() {
    const headers = {'Accept': JSON_MEDIA, 'Cache-Control': 'no-cache', Authorization: 'Bearer ' + this.#token};
    const result = await requestRead({...this.#address, path: '/v1/write-receipts',
      media: JSON_MEDIA, headers, method: 'GET', jsonKind: 'receiptUsage'});
    return decodeReceiptUsage(result);
  }
}

// Broad write authorization is required by the service for individual
// receipt lookup, but this client only reads. A quota-only monitor token
// intentionally cannot inspect records.
export class TripleBitReceiptReader {
  #address;
  #token;

  constructor(options = {}) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key)))
      throw new TypeError('Expected local receipt client options');
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token)) {
      throw new TypeError('Expected a 43-character base64url write token');
    }
    this.#token = token;
  }

  async writeReceipt(requestId) {
    if (typeof requestId !== 'string' || !/^[0-9a-f]{32}$/u.test(requestId)) {
      throw new TypeError('Expected a lowercase 32-hex write request ID');
    }
    const headers = {'Accept': JSON_MEDIA, 'Cache-Control': 'no-cache', Authorization: 'Bearer ' + this.#token};
    const result = await requestRead({...this.#address, path: '/v1/write-receipts/' + requestId,
      media: JSON_MEDIA, headers, method: 'GET', jsonKind: 'receiptLookup'});
    return decodeWriteReceipt(result, requestId);
  }
}

export class TripleBitGraphReader {
  #address;
  #token;

  constructor(options = {}) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key)))
      throw new TypeError('Expected local authenticated graph reader options');
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token)) {
      throw new TypeError('Expected a 43-character base64url graph query token');
    }
    this.#token = token;
  }

  async ask(sparql, dataset) {
    const result = await this.#query(RESULTS, sparql, dataset);
    if (!this.#address.tls) return decodeAsk(result);
    try { return decodeAsk(result); }
    catch { throw new TripleBitReadError('response_format', 'Invalid bound graph ASK result', 200); }
  }

  // The v4 protocol returns SPARQL TSV for SELECT. Keep escaped RDF terms
  // and empty cells intact rather than guessing a conversion to JSON.
  async selectTsv(sparql, dataset) {
    return this.#query(TSV, sparql, dataset);
  }

  #query(media, sparql, dataset) {
    if (dataset !== undefined) throw new TypeError('The credential fixes the graph; do not pass a dataset');
    // Preserve the existing HTTP reader's behavior. The verified TLS path
    // must not fall through query()'s generic HTTP-only requestRead().
    if (this.#address.tls) {
      if (typeof sparql !== 'string' || !sparql.isWellFormed())
        throw new TypeError('Expected a valid UTF-8 SPARQL query string');
      const size = Buffer.byteLength(sparql, 'utf8');
      if (size === 0 || size > QUERY_LIMIT) throw new RangeError('Query must be 1–65536 UTF-8 bytes');
      return requestFixedReadDocument(this.#address, this.#token, {
        path: '/v1/query-graph', method: 'POST', mediaType: media, name: 'Bound graph query',
        problems: BOUND_QUERY_PROBLEMS, body: Buffer.from(sparql, 'utf8'), nonempty: true,
        boundGraphFraming: true,
      }).then(text => {
        if (media === TSV) return text;
        try { return parseDistinctJson(text); }
        catch { throw new TripleBitReadError('response_format', 'Invalid bound graph ASK JSON', 200); }
      });
    }
    // The service, not the client, chooses the token's sole graph view.
    return query({...this.#address, path: '/v1/query-graph', media, token: this.#token}, sparql);
  }
}

// The version-3 export credential authorizes exactly one fixed graph, not
// the Graph Store Protocol, SPARQL, the catalog or other graph scopes.
const BOUND_EXPORT_PROBLEMS = new Map([
  [401, new Set(['unauthenticated'])],
  [403, new Set(['forbidden', 'host', 'origin'])],
  [404, new Set(['not_found'])],
  [413, new Set(['result_too_large'])],
  [503, new Set(['busy', 'graph_unavailable', 'audit_unavailable'])],
  [504, new Set(['timeout'])],
]);

const BOUND_QUERY_PROBLEMS = new Map([
  [400, new Set(['scoped_query', 'encoding', 'truncated'])],
  [401, new Set(['unauthenticated'])],
  [403, new Set(['forbidden', 'host', 'origin'])],
  [404, new Set(['not_found'])],
  [411, new Set(['length_required'])],
  [413, new Set(['request_too_large', 'result_too_large'])],
  [415, new Set(['content_type'])],
  [503, new Set(['busy', 'graph_unavailable', 'audit_unavailable'])],
  [504, new Set(['timeout'])],
]);

const EXPLAIN_PROBLEMS = new Map([
  [400, new Set(['invalid_sparql', 'encoding', 'truncated', 'protocol_parameters', 'request_target'])],
  [401, new Set(['unauthenticated'])],
  [403, new Set(['forbidden', 'host', 'origin'])],
  [404, new Set(['not_found'])],
  [411, new Set(['length_required'])],
  [413, new Set(['request_too_large', 'result_too_large'])],
  [415, new Set(['content_type'])],
  [422, new Set(['memory_budget'])],
  [500, new Set(['engine_error'])],
  [503, new Set(['busy', 'audit_unavailable'])],
  [504, new Set(['timeout'])],
]);

// These additional problems are emitted by the SPARQL protocol and the
// managed native query path, not by EXPLAIN. Unknown status/code pairs never
// leak a peer-controlled message or masquerade as a structured cancellation.
const GRAPH_QUERY_PROBLEMS = new Map(EXPLAIN_PROBLEMS);
GRAPH_QUERY_PROBLEMS.set(400, new Set([
  ...EXPLAIN_PROBLEMS.get(400), 'dataset_parameters', 'unsupported_dataset',
  'unregistered_dataset_graph', 'query_id', 'query_form',
]));
GRAPH_QUERY_PROBLEMS.set(406, new Set(['not_acceptable']));
GRAPH_QUERY_PROBLEMS.set(409, new Set(['query_cancelled', 'duplicate_query', 'stale_dataset']));

const AUTH_GRAPH_DOWNLOAD_PROBLEMS = new Map([
  [400, new Set(['graph_target', 'graph_version', 'request_target'])],
  [401, new Set(['unauthenticated'])],
  [403, new Set(['forbidden', 'host', 'origin'])],
  [404, new Set(['not_found', 'graph_not_found'])],
  [406, new Set(['not_acceptable'])],
  [409, new Set(['stale_dataset'])],
  [413, new Set(['result_too_large'])],
  [422, new Set(['memory_budget'])],
  [500, new Set(['engine_error'])],
  [503, new Set(['busy', 'graph_unavailable', 'audit_unavailable'])],
  [504, new Set(['timeout'])],
]);

const AUTH_GRAPH_CATALOG_PROBLEMS = new Map(AUTH_GRAPH_DOWNLOAD_PROBLEMS);
AUTH_GRAPH_CATALOG_PROBLEMS.set(400, new Set(['graph_catalog_parameters', 'request_target']));

const AUTH_TRAVERSAL_PROBLEMS = new Map(AUTH_GRAPH_DOWNLOAD_PROBLEMS);
AUTH_TRAVERSAL_PROBLEMS.set(400, new Set(['exploration_parameters', 'query_id']));
const AUTH_RANK_PROBLEMS = new Map(AUTH_GRAPH_DOWNLOAD_PROBLEMS);
AUTH_RANK_PROBLEMS.set(400,new Set(['rank_parameters','query_id']));
AUTH_RANK_PROBLEMS.set(409,new Set(['stale_dataset','query_cancelled','duplicate_query']));
AUTH_RANK_PROBLEMS.set(503,new Set(['busy','audit_unavailable']));
AUTH_RANK_PROBLEMS.delete(406);

function requestExplain(address, token, sparql) {
  if (typeof sparql !== 'string' || !sparql.isWellFormed()) throw new TypeError('Expected valid UTF-8 SPARQL query');
  const size = Buffer.byteLength(sparql, 'utf8');
  if (size < 1 || size > REPLY_LIMIT) throw new RangeError('EXPLAIN query must be 1–1048576 UTF-8 bytes');
  return requestFixedReadDocument(address, token, {
    path: '/v1/explain', method: 'POST', mediaType: 'text/plain', name: 'Query plan', problems: EXPLAIN_PROBLEMS,
    body: Buffer.from(sparql, 'utf8'), nonempty: true,
  });
}

function requestFixedReadDocument({port, timeoutMs, tls = false, ca}, token, {path, method, mediaType, name, problems,
                                                          body, nonempty = false, contentType = QUERY_MEDIA, queryId, graphVersion, rankFraming = false, boundGraphFraming = false}) {
  return new Promise((resolve, reject) => {
    // Direct numeric loopback with a private agent, even when the caller
    // enables Node's environment proxy support. No redirect or socket reuse.
    const agent = localTransportAgent(tls, ca);
    const signal = AbortSignal.timeout(timeoutMs);
    let settled = false, status = null;
    const finish = (error, value) => {
      if (settled) return;
      settled = true;
      agent.destroy();
      if (error) reject(error); else resolve(value);
    };
    const fail = (code, message) => finish(new TripleBitReadError(code, message, status));
    const format = () => fail('response_format', 'Invalid ' + name.toLowerCase() + ' response');
    const transport = () => signal.aborted ? fail('timeout', name + ' deadline exceeded') :
      fail('transport', name + ' connection failed');
    const headers = {Accept: mediaType, Connection: 'close', 'Cache-Control': 'no-cache'};
    if (token !== undefined) headers.Authorization = 'Bearer ' + token;
    if (body !== undefined) {
      headers['Content-Type'] = contentType;
      headers['Content-Length'] = body.length;
    }
    if (queryId !== undefined) headers['X-TripleBit-Query-ID'] = queryId;
    if (graphVersion !== undefined) headers['X-TripleBit-Expect-Version'] = graphVersion;
    const req = (tls ? httpsRequest : request)({hostname: '127.0.0.1', port, path, method, agent, signal, headers}, res => {
      status = res.statusCode ?? null;
      const fields = res.headersDistinct;
      const only = k => fields[k]?.length === 1 ? fields[k][0] : undefined;
      res.on('error', transport);
      res.on('close', () => { if (!res.complete) transport(); });
      if (only('x-triplebit-api-version') !== '1')
        return fail('version_mismatch', 'Expected TripleBit HTTP API v1');
      if (status !== 200 && !problems.has(status))
        return fail('http_status', 'Unexpected HTTP status ' + status);
      if (fields.location || fields['transfer-encoding'] || fields['content-encoding']) return format();
      if (status === 200 && graphVersion !== undefined && only('x-triplebit-dataset-version') !== graphVersion) return format();
      const length = only('content-length'), media = only('content-type');
      const expectedMedia = status === 200 ? mediaType : JSON_MEDIA;
      if (!length || !/^[0-9]{1,10}$/u.test(length) ||
          media?.split(';', 1)[0].trim().toLowerCase() !== expectedMedia) return format();
      const declared = Number(length);
      if (rankFraming && (media !== JSON_MEDIA || length !== String(declared) ||
          (only('cache-control') !== 'no-store' && !(status === 503 && !fields['cache-control'])))) return format();
      if (boundGraphFraming && ((media !== expectedMedia && media !== expectedMedia + '; charset=utf-8') ||
          length !== String(declared) ||
          (only('cache-control') !== 'no-store' && !(status === 503 && !fields['cache-control'])))) return format();
      if (status === 200 && nonempty && declared === 0) return format();
      const bound = status === 200 ? REPLY_LIMIT : 8192;
      if (declared > bound) return fail('response_too_large',
        status === 200 ? name + ' exceeds 1 MiB' : name + ' problem exceeds 8 KiB');
      let received = 0;
      const parts = [];
      res.on('data', chunk => {
        received += chunk.length;
        if (received > declared) format();
        else parts.push(chunk);
      });
      res.on('end', () => {
        if (settled) return;
        if (!res.complete || received !== declared) return format();
        try {
          const bytes = Buffer.concat(parts);
          if (status === 200)
            return finish(null, new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes));
          const problem = decodeCreationProblem(bytes);
          // Only a known status/code pair escapes. Never expose the peer's
          // message (it could contain graph identifiers or a credential).
          if (own(problem, 'write_outcome')) return format();
          if ((rankFraming || boundGraphFraming) && only('cache-control') !== 'no-store' && problem.code !== 'busy') return format();
          if (problems.get(status).has(problem.code))
            return fail(problem.code, name + ' failed: ' + problem.code);
          return fail('http_status', 'Unexpected HTTP status ' + status);
        } catch { return format(); }
      });
    });
    req.on('error', transport);
    req.on('close', () => { if (!settled) transport(); });
    req.on('upgrade', (res, socket) => {
      status = res.statusCode ?? null;
      socket.destroy();
      fail('http_status', 'Unexpected HTTP status ' + status);
    });
    req.end(body);
  });
}

export class TripleBitGraphExporter {
  #address;
  #token;

  constructor(options) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key)))
      throw new TypeError('Expected local graph exporter options');
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token))
      throw new TypeError('Expected a 43-character base64url graph export token');
    this.#token = token;
  }

  async exportBoundGraph() {
    if (arguments.length !== 0) throw new TypeError('The credential fixes the graph; no selector is permitted');
    return requestFixedReadDocument(this.#address, this.#token, {
      path: '/v1/export-graph', method: 'GET', mediaType: 'text/turtle',
      name: 'Bound graph export', problems: BOUND_EXPORT_PROBLEMS,
      boundGraphFraming: this.#address.tls,
    });
  }
}

// Graph creation is an explicitly separate, non-idempotent write API. The
// reader classes above retain exactly their read-only method sets.
const GRAPH_CREATE_LIMIT = 1024 * 1024;
const GRAPH_APPEND_LIMIT = 64 * 1024;
const GRAPH_APPEND_REJECTIONS = new Set([
  '400:invalid_ground_batch', '400:encoding', '400:truncated',
  '401:unauthenticated', '403:forbidden', '403:host', '403:origin',
  '404:not_found', '411:length_required', '413:request_too_large',
  '415:content_type', '503:busy', '503:audit_unavailable', '504:timeout',
]);
// Recorded append uses a stricter proof contract than the unrecorded route.
const RECORDED_APPEND_PRE_DISPATCH = new Set([
  '400:write_request_id', '400:write_catalog_version', '401:unauthenticated',
  '403:forbidden', '403:host', '403:origin', '404:not_found', '503:audit_unavailable',
]);
const RECORDED_APPEND_REFUSALS = new Set([
  '400:invalid_ground_batch', '400:encoding', '400:truncated',
  '400:write_request_id', '400:write_catalog_version', '404:graph_unavailable',
  '409:write_request_conflict', '409:stale_write_catalog', '411:length_required',
  '413:request_too_large', '415:content_type', '503:busy', '503:storage_probe_unavailable',
  '504:timeout', '504:write_admission_timeout', '507:storage_reserve', '507:receipt_capacity',
]);
const GRAPH_CREATE_MEDIA = new Set([NTRIPLES, 'text/turtle', 'application/rdf+xml', 'application/ld+json']);
const GENERATED_GRAPH_IRI = /^urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u;
const GRAPH_CREATE_REJECTIONS = new Set([
  '400:invalid_rdf', '400:encoding', '400:truncated', '400:invalid_sparql',
  '400:graph_target', '400:graph_version', '401:unauthenticated',
  '403:forbidden', '403:read_only', '403:host', '403:origin', '404:not_found',
  '411:length_required', '413:request_too_large', '415:content_type', '415:rdf_dependency',
  '503:busy', '503:audit_unavailable', '504:write_admission_timeout',
]);

export class TripleBitWriteError extends Error {
  constructor(code, message, status, writeOutcome = 'not_committed') {
    super(message);
    this.name = 'TripleBitWriteError';
    this.code = code;
    this.status = status;
    this.writeOutcome = writeOutcome;
  }
}

export class GraphCreationOutcomeUnknown extends TripleBitWriteError {
  constructor(status = null, causeCode = 'transport_error') {
    super('graph_creation_outcome_unknown',
      'Graph creation result unknown; inspect the graph catalog, do not automatically resubmit',
      status, 'unknown');
    this.name = 'GraphCreationOutcomeUnknown';
    this.causeCode = causeCode;
  }
}

export class GraphAppendOutcomeUnknown extends TripleBitWriteError {
  constructor(status = null, causeCode = 'transport_error') {
    super('graph_append_outcome_unknown',
      'Graph append result unknown; inspect the bound graph, do not automatically resubmit',
      status, 'unknown');
    this.name = 'GraphAppendOutcomeUnknown';
    this.causeCode = causeCode;
  }
}

export class GraphAppendRejected extends TripleBitWriteError {
  constructor(code, status) {
    super(code, 'Graph append rejected by the service', status);
    this.name = 'GraphAppendRejected';
  }
}

export class RecordedGraphAppendOutcomeUnknown extends TripleBitWriteError {
  constructor(requestId, expectedVersion, status = null, causeCode = 'transport_error') {
    super('recorded_append_outcome_unknown',
      'Recorded append outcome unknown; retry only the original ID, RDF and version', status, 'unknown');
    this.name = 'RecordedGraphAppendOutcomeUnknown';
    this.requestId = requestId;
    this.expectedVersion = expectedVersion;
    this.causeCode = causeCode;
  }
}

export class RecordedGraphAppendRejected extends TripleBitWriteError {
  constructor(requestId, expectedVersion, status, code) {
    super(code, 'Recorded append attempt rejected by the service', status);
    this.name = 'RecordedGraphAppendRejected';
    this.requestId = requestId;
    this.expectedVersion = expectedVersion;
  }
}

function decodeRecordedAppendReceipt(bytes, {requestId, expectedVersion}) {
  const data = parseOperatorJson(new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes));
  const receipt = decodeWriteReceipt({status: 200, data}, requestId);
  if (receipt.previousVersion !== expectedVersion || receipt.deleted !== 0n ||
      receipt.inserted > BigInt(GRAPH_APPEND_LIMIT)) throw new Error('Invalid recorded append receipt');
  return receipt;
}

// Do not parse the count as a JS Number: uint64 values can lose precision.
// A single member only, with exact JSON integer syntax and no duplicate keys.
function decodeAppendCount(bytes) {
  const input = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
  const match = /^[ \t\r\n]*\{[ \t\r\n]*("(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4}))*")[ \t\r\n]*:[ \t\r\n]*(0|[1-9][0-9]{0,19})[ \t\r\n]*\}[ \t\r\n]*(?![\s\S])/u.exec(input);
  if (!match || JSON.parse(match[1]) !== 'inserted') throw new Error('invalid insertion count');
  const count = BigInt(match[2]);
  if (count > 18446744073709551615n) throw new Error('invalid insertion count');
  return count;
}

// The v1 problem envelope is a small flat JSON object of string fields
// (and an optional null outcome). Decode each JSON string, detect duplicate
// keys even when escaped differently, and reject all other shapes. Never
// decide an operation is uncommitted using JSON.parse's last-key-wins rule.
function decodeCreationProblem(bytes) {
  const input = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
  let cursor = 0;
  const fail = () => { throw new Error('invalid problem envelope'); };
  const whitespace = () => {
    while (cursor < input.length && ' \t\r\n'.includes(input[cursor])) cursor++;
  };
  const take = expected => {
    whitespace();
    if (input[cursor++] !== expected) fail();
  };
  const string = () => {
    whitespace();
    const regex = /"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4}))*"/y;
    regex.lastIndex = cursor;
    const match = regex.exec(input);
    if (!match) fail();
    cursor = regex.lastIndex;
    const value = JSON.parse(match[0]);
    if (!value.isWellFormed()) fail();
    return value;
  };
  const fields = Object.create(null);
  take('{');
  whitespace();
  if (input[cursor] === '}') fail();
  for (;;) {
    const key = string();
    if (!['code', 'message', 'write_outcome'].includes(key) || own(fields, key)) fail();
    take(':');
    whitespace();
    if (key === 'write_outcome' && input.startsWith('null', cursor)) {
      fields[key] = null;
      cursor += 4;
    } else {
      fields[key] = string();
    }
    whitespace();
    if (input[cursor] === '}') {
      cursor++;
      break;
    }
    take(',');
  }
  whitespace();
  if (cursor !== input.length || !own(fields, 'code') || !own(fields, 'message')) fail();
  return fields;
}

function requestGraphCreation({port, timeoutMs, tls = false, ca}, token, contentType, body, append = false, recorded) {
  return new Promise((resolve, reject) => {
    // No inherited agent, process proxy, redirect handler or retry.
    const agent = localTransportAgent(tls, ca);
    const signal = AbortSignal.timeout(timeoutMs);
    let status = null;
    let settled = false;
    const finish = (error, result) => {
      if (settled) return;
      settled = true;
      agent.destroy();
      if (error) reject(error);
      else resolve(result);
    };
    const unknown = cause => recorded ? new RecordedGraphAppendOutcomeUnknown(
      recorded.requestId, recorded.expectedVersion, status, cause) : append ?
      new GraphAppendOutcomeUnknown(status, cause) : new GraphCreationOutcomeUnknown(status, cause);
    const connectionError = () => unknown(signal.aborted ? 'timeout' : 'transport_error');
    const headers = {'Content-Type': contentType, 'Content-Length': body.length, 'Connection': 'close'};
    if (token !== undefined) headers.Authorization = 'Bearer ' + token;
    if (recorded) {
      headers['X-TripleBit-Write-ID'] = recorded.requestId;
      headers['X-TripleBit-Write-Expect-Version'] = recorded.expectedVersion;
    }
    const path = recorded ? '/v1/recorded-append-graph' : append ? '/v1/append-graph' : '/v1/data';
    let req;
    try { req = (tls ? httpsRequest : request)({hostname: '127.0.0.1', port, path, method: 'POST',
      agent, signal, headers}, res => {
      status = res.statusCode ?? null;
      const fields = res.headersDistinct;
      const one = key => fields[key]?.length === 1 ? fields[key][0] : undefined;
      const refuse = cause => finish(unknown(cause));
      res.on('error', () => finish(connectionError()));
      res.on('close', () => { if (!res.complete) finish(connectionError()); });
      if (one('x-triplebit-api-version') !== '1') return refuse('version_mismatch');
      if (status >= 300 && status < 400) return refuse('redirect_refused');
      if (fields['transfer-encoding'] || fields['content-encoding']) return refuse('response_format');
      const length = one('content-length');
      const location = one('location');
      let expected;
      if (!append && status === 201) {
        if (length !== '0' || location?.length !== 45 || !GENERATED_GRAPH_IRI.test(location)) return refuse('response_format');
        expected = 0;
      } else if (status < 400 && !(append && status === 200)) {
        return refuse('unexpected_status');
      } else {
        const media = one('content-type');
        if (fields.location || !length || !/^[0-9]{1,10}$/u.test(length)
            || Number(length) > 8192 || media?.split(';', 1)[0].trim().toLowerCase() !== JSON_MEDIA) {
          return refuse('response_format');
        }
        expected = Number(length);
      }

      let received = 0;
      const parts = [];
      res.on('data', chunk => {
        received += chunk.length;
        if (received > expected) refuse('response_format');
        else parts.push(chunk);
      });
      res.on('end', () => {
        if (settled) return;
        if (!res.complete || received !== expected) return refuse('response_format');
        if (!append && status === 201) return finish(null, location);
        if (append && status === 200) {
          try {
            return finish(null, recorded ? decodeRecordedAppendReceipt(Buffer.concat(parts), recorded) :
              decodeAppendCount(Buffer.concat(parts)));
          }
          catch { return refuse('response_format'); }
        }
        let problem;
        try {
          problem = decodeCreationProblem(Buffer.concat(parts));
        } catch {
          return refuse('response_format');
        }
        if (recorded) {
          const key = status + ':' + problem.code;
          if ((RECORDED_APPEND_REFUSALS.has(key) && problem.write_outcome === 'not_committed') ||
              (RECORDED_APPEND_PRE_DISPATCH.has(key) &&
                (problem.write_outcome == null || problem.write_outcome === 'not_committed'))) {
            return finish(new RecordedGraphAppendRejected(
              recorded.requestId, recorded.expectedVersion, status, problem.code));
          }
          if ((status === 503 || status === 504) && problem.code === 'recorded_append_outcome_unknown')
            return refuse('recorded_append_outcome_unknown');
          return refuse(status >= 500 ? 'server_error' : 'unconfirmed_rejection');
        }
        if (append) {
          if (GRAPH_APPEND_REJECTIONS.has(status + ':' + problem.code)
              && (problem.write_outcome == null || problem.write_outcome === 'not_committed')) {
            return finish(new GraphAppendRejected(problem.code, status));
          }
          if (status === 503 && problem.code === 'append_outcome_unknown') return refuse('append_outcome_unknown');
          return refuse(status >= 500 ? 'server_error' : 'unconfirmed_rejection');
        }
        if ((GRAPH_CREATE_REJECTIONS.has(status + ':' + problem.code)
              && (problem.write_outcome == null || problem.write_outcome === 'not_committed'))
            || (status === 409 && ['graph_exists', 'conflict'].includes(problem.code)
                && problem.write_outcome === 'not_committed')) {
          return finish(new TripleBitWriteError(problem.code, 'Graph creation rejected by the service', status));
        }
        return refuse(status >= 500 ? 'server_error' : 'unconfirmed_rejection');
      });
    }); } catch { finish(connectionError()); return; }
    req.on('error', () => finish(connectionError()));
    req.on('close', () => { if (!settled) finish(connectionError()); });
    req.on('upgrade', (res, socket) => {
      status = res.statusCode ?? null;
      socket.destroy();
      finish(unknown('unexpected_status'));
    });
    try { req.end(body); } catch { req.destroy(); finish(connectionError()); }
  });
}

export class TripleBitGraphWriter {
  #address;
  #token;

  constructor(options = {}) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key))) {
      throw new TypeError('Expected local graph writer options');
    }
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (token !== undefined && (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token))) {
      throw new TypeError('Expected a 43-character base64url write token');
    }
    this.#token = token;
  }

  async createGraph(rdf, options = {}) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => key !== 'contentType')) {
      throw new TypeError('Expected graph creation options');
    }
    const {contentType = NTRIPLES} = options;
    if (!GRAPH_CREATE_MEDIA.has(contentType)) throw new TypeError('Unsupported graph creation content type');
    let body;
    if (typeof rdf === 'string') {
      if (rdf.length > GRAPH_CREATE_LIMIT || Buffer.byteLength(rdf, 'utf8') > GRAPH_CREATE_LIMIT) {
        throw new RangeError('Graph creation document exceeds 1 MiB');
      }
      if (!rdf.isWellFormed()) throw new TypeError('Expected valid UTF-8 RDF');
      body = Buffer.from(rdf, 'utf8');
    } else if (rdf instanceof Uint8Array) {
      if (rdf.byteLength > GRAPH_CREATE_LIMIT) throw new RangeError('Graph creation document exceeds 1 MiB');
      body = Buffer.from(rdf);
      try {
        new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(body);
      } catch {
        throw new TypeError('Expected valid UTF-8 RDF');
      }
    } else {
      throw new TypeError('Expected an RDF string or Uint8Array');
    }
    return requestGraphCreation(this.#address, this.#token, contentType, body);
  }
}

// Separate append-only writer: no caller-selected graph or broader operations.
export class TripleBitBoundGraphWriter {
  #address;
  #token;

  constructor(options) {
    if (!isRecord(options) || Reflect.ownKeys(options).some(key => !['port', 'timeoutMs', 'token', 'tls', 'ca'].includes(key))) {
      throw new TypeError('Expected local bound graph writer options');
    }
    const {port = 7878, timeoutMs = 10000, token, tls = false, ca} = options;
    this.#address = verifiedLocalAddress(port, timeoutMs, token, tls, ca);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token)) {
      throw new TypeError('Expected a 43-character base64url append token');
    }
    this.#token = token;
  }

  async appendBoundGraph(rdf) {
    if (arguments.length !== 1) throw new TypeError('Expected only the RDF document');
    return requestGraphCreation(this.#address, this.#token, NTRIPLES, this.#appendBody(rdf), true);
  }

  async appendBoundGraphRecordedAt(rdf, options) {
    if (arguments.length !== 2 || !isRecord(options) ||
        Reflect.ownKeys(options).some(k => !['requestId', 'expectedVersion'].includes(k))) {
      throw new TypeError('Expected RDF and original recorded append options');
    }
    const {requestId, expectedVersion} = options;
    if (typeof requestId !== 'string' || requestId.length !== 32 || !/^[0-9a-f]{32}$/u.test(requestId))
      throw new TypeError('Expected a lowercase 32-hex write request ID');
    if (!catalogVersion(expectedVersion)) throw new TypeError('Expected the original dataset catalog version');
    const body = this.#appendBody(rdf);
    if (body.length === 0) throw new RangeError('Recorded append requires 1..65536 UTF-8 bytes');
    return requestGraphCreation(this.#address, this.#token, NTRIPLES, body, true, {requestId, expectedVersion});
  }

  #appendBody(rdf) {
    let body;
    if (typeof rdf === 'string') {
      if (rdf.length > GRAPH_APPEND_LIMIT || Buffer.byteLength(rdf, 'utf8') > GRAPH_APPEND_LIMIT) {
        throw new RangeError('Graph append document exceeds 64 KiB');
      }
      if (!rdf.isWellFormed()) throw new TypeError('Expected valid UTF-8 RDF');
      body = Buffer.from(rdf, 'utf8');
    } else if (rdf instanceof Uint8Array) {
      if (rdf.byteLength > GRAPH_APPEND_LIMIT) throw new RangeError('Graph append document exceeds 64 KiB');
      body = Buffer.from(rdf);
      try { new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(body); }
      catch { throw new TypeError('Expected valid UTF-8 RDF'); }
    } else {
      throw new TypeError('Expected an RDF string or Uint8Array');
    }
    return body;
  }
}

// Recorded SPARQL writes are explicitly single-attempt. A rejection speaks
// only to this attempt, never to an earlier lost response for the same ID.
const RECORDED_REJECTIONS = new Set([
  '400:invalid_sparql', '400:encoding', '400:truncated',
  '400:write_receipts_disabled', '400:write_request_id', '400:fenced_write_target',
  '400:write_catalog_version', '400:unsupported_dataset',
  '401:unauthenticated', '403:forbidden', '403:read_only', '403:host', '403:origin',
  '404:not_found', '411:length_required', '413:request_too_large', '415:content_type',
  '422:memory_budget', '503:busy', '504:write_admission_timeout', '507:write_receipt_capacity',
  '409:write_request_mismatch',
]);
const RECORDED_PROOF_REJECTIONS = new Set(['conflict','stale_write_catalog','fenced_receipts_required']);
const GUARDED_WRITE_REJECTIONS = new Set([
  '400:write_request_id','400:write_catalog_version','400:guarded_write_target',
  '400:guarded_write_parameters','400:shacl_parameters','400:encoding',
  '400:invalid_sparql','400:truncated','401:unauthenticated',
  '403:forbidden','403:host','403:origin','403:read_only','404:not_found',
  '411:length_required','413:request_too_large','415:content_type',
  '503:busy','503:audit_unavailable','504:timeout','504:write_admission_timeout',
]);

function decodeGuardedWrite(bytes,id,guarded) {
  const data=parseOperatorJson(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes));
  if(!isRecord(data)||data.request_id!==id) throw new Error('Invalid guarded write result');
  if(data.status==='rejected') {
    const fields=['status','request_id','version','data_graph','shapes_graph','shacl_conforms','results'];
    if(Object.keys(data).length!==fields.length||!fields.every(k=>own(data,k))||
      data.version!==guarded.version||data.data_graph!==guarded.dataGraph||
      data.shapes_graph!==guarded.shapesGraph||data.shacl_conforms!==false) throw new Error('Invalid guarded rejection');
    const report=decodeShaclReport({conforms:false,version:data.version,data_graph:data.data_graph,
      shapes_graph:data.shapes_graph,results:data.results},guarded);
    return Object.freeze({status:'rejected',requestId:id,version:data.version,shaclConforms:false,report});
  }
  const receipt=decodeWriteReceipt({status:200,data},id);
  if(receipt.previousVersion!==guarded.version) throw new Error('Unexpected guarded receipt version');
  return Object.freeze({status:'committed',...receipt});
}


export class RecordedWriteOutcomeUnknown extends TripleBitWriteError {
  constructor(requestId, status = null, causeCode = 'transport_error') {
    super('write_outcome_unknown',
      'Recorded write outcome unknown; retain the original ID, body and version, do not automatically retry',
      status, 'unknown');
    this.name = 'RecordedWriteOutcomeUnknown';
    this.requestId = requestId;
    this.causeCode = causeCode;
  }
}

export class RecordedWriteRejected extends TripleBitWriteError {
  constructor(requestId, code, status) {
    super(code, 'Recorded write attempt rejected by the service', status);
    this.name = 'RecordedWriteRejected';
    this.requestId = requestId;
  }
}

function requestRecordedWrite({port, timeoutMs, tls = false, ca}, token, id, expectedVersion, body, guarded) {
  return new Promise((resolve,reject) => {
    const agent = localTransportAgent(tls, ca);
    const signal = AbortSignal.timeout(timeoutMs);
    let status=null, settled=false;
    const finish=(error,result)=>{
      if(settled) return;
      settled=true;
      agent.destroy();
      if(error) reject(error); else resolve(result);
    };
    const unknown=cause=>new RecordedWriteOutcomeUnknown(id,status,cause);
    const connectionError=()=>unknown(signal.aborted?'timeout':'transport_error');
    const headers={'Content-Type':'application/sparql-update','Content-Length':body.length,
      'Connection':'close','X-TripleBit-Write-ID':id};
    if(token!==undefined) headers.Authorization='Bearer '+token;
    if(expectedVersion!==undefined) headers['X-TripleBit-Write-Expect-Version']=expectedVersion;
    if(guarded) headers.Accept=JSON_MEDIA;
    const path=guarded?'/v1/guarded-recorded-sparql?'+guarded.params:
      expectedVersion===undefined?'/v1/sparql':'/v1/recorded-sparql';
    let req;
    try { req=(tls ? httpsRequest : request)({hostname:'127.0.0.1',port,path,method:'POST',agent,signal,headers},res=>{
      status=res.statusCode??null;
      const fields=res.headersDistinct;
      const one=key=>fields[key]?.length===1?fields[key][0]:undefined;
      const refuse=cause=>finish(unknown(cause));
      res.on('error',()=>finish(connectionError()));
      res.on('close',()=>{if(!res.complete) finish(connectionError());});
      if(one('x-triplebit-api-version')!=='1') return refuse('version_mismatch');
      if(status>=300&&status<400) return refuse('redirect_refused');
      if(fields['transfer-encoding']||fields['content-encoding']||fields.location) return refuse('response_format');
      const length=one('content-length');
      let expected;
      if(!guarded&&status===204) {
        // The service emits a bodyless HTTP 204 without Content-Length.
        if(fields['content-length']&&length!=='0') return refuse('response_format');
        expected=0;
      } else if(guarded&&status===200||status>=400) {
        const media=one('content-type');
        const maximum=guarded&&status===200?8*1024*1024:4096;
        if(!length||!/^[0-9]{1,10}$/u.test(length)||Number(length)>maximum||
            media?.split(';',1)[0].trim().toLowerCase()!==JSON_MEDIA) return refuse('response_format');
        expected=Number(length);
      } else return refuse('unexpected_status');
      let received=0;const parts=[];
      res.on('data',chunk=>{
        received+=chunk.length;
        if(received>expected) refuse('response_format'); else parts.push(chunk);
      });
      res.on('end',()=>{
        if(settled) return;
        if(!res.complete||received!==expected) return refuse('response_format');
        if(!guarded&&status===204) return finish();
        if(guarded&&status===200) {
          try{return finish(null,decodeGuardedWrite(Buffer.concat(parts),id,guarded));}
          catch{return refuse('response_format');}
        }
        let problem;
        try{problem=decodeCreationProblem(Buffer.concat(parts));}catch{return refuse('response_format');}
        const explicitlyNotCommitted=problem.write_outcome==='not_committed';
        if(guarded) {
          if((GUARDED_WRITE_REJECTIONS.has(status+':'+problem.code)&&
              (problem.write_outcome==null||explicitlyNotCommitted))||
              (explicitlyNotCommitted&&((status===409&&problem.code==='stale_write_catalog')||
                  (status===507&&problem.code==='storage_reserve')||(status===503&&problem.code==='storage_probe_unavailable'))))
            return finish(new RecordedWriteRejected(id,problem.code,status));
          return refuse(['guarded_write_timeout','guarded_write_unknown'].includes(problem.code)?problem.code:'unconfirmed_rejection');
        }
        if((RECORDED_REJECTIONS.has(status+':'+problem.code)&&
            (problem.write_outcome==null||explicitlyNotCommitted))||
            (status===409&&RECORDED_PROOF_REJECTIONS.has(problem.code)&&explicitlyNotCommitted)||
            (explicitlyNotCommitted&&((status===507&&problem.code==='storage_reserve')||
                                      (status===503&&problem.code==='storage_probe_unavailable')))) {
          return finish(new RecordedWriteRejected(id,problem.code,status));
        }
        return refuse(status>=500?'server_error':'unconfirmed_rejection');
      });
    }); } catch { finish(connectionError()); return; }
    req.on('error',()=>finish(connectionError()));
    req.on('close',()=>{if(!settled)finish(connectionError());});
    req.on('upgrade',(res,socket)=>{status=res.statusCode??null;socket.destroy();finish(unknown('unexpected_status'));});
    try { req.end(body); } catch { req.destroy(); finish(connectionError()); }
  });
}

export class TripleBitRecordedWriter {
  #address;
  #token;
  constructor(options={}) {
    if(!isRecord(options)||Reflect.ownKeys(options).some(k=>!['port','timeoutMs','token','tls','ca'].includes(k))) {
      throw new TypeError('Expected local recorded writer options');
    }
    const {port=7878,timeoutMs=10000,token,tls=false,ca}=options;
    this.#address=verifiedLocalAddress(port,timeoutMs,token,tls,ca);
    if(token!==undefined&&(typeof token!=='string'||token.length!==43||/[^A-Za-z0-9_-]/.test(token))) {
      throw new TypeError('Expected a 43-character base64url write token');
    }
    this.#token=token;
  }

  async updateRecorded(sparql,options) {
    return this.#submit(sparql,options,false);
  }

  async updateRecordedAt(sparql,options) {
    return this.#submit(sparql,options,true);
  }

  async updateRecordedValidatedAt(sparql,options) {
    const keys=['requestId','expectedVersion','dataGraph','shapesGraph'];
    if(!isRecord(options)||Reflect.ownKeys(options).some(k=>!keys.includes(k))||!keys.every(k=>own(options,k)))
      throw new TypeError('Expected exact guarded recorded-write options');
    if(this.#token===undefined) throw new TypeError('Guarded recorded write requires a write credential');
    const {requestId:id,expectedVersion:version,dataGraph,shapesGraph}=options;
    if(typeof id!=='string'||!/^[0-9a-f]{32}$/u.test(id)) throw new TypeError('Expected a lowercase 32-hex write request ID');
    if(!catalogVersion(version)) throw new TypeError('Expected the original dataset catalog version');
    if((dataGraph!=='DEFAULT'&&!checkpointIri(dataGraph))||!checkpointIri(shapesGraph)||dataGraph===shapesGraph)
      throw new TypeError('Expected distinct data and named shapes graphs');
    if(!wireString(sparql)||!sparql.trim()||Buffer.byteLength(sparql,'utf8')>GRAPH_CREATE_LIMIT)
      throw new TypeError('Expected a nonempty update of at most 1 MiB');
    const guarded={version,dataGraph:dataGraph==='DEFAULT'?null:dataGraph,shapesGraph,
      params:new URLSearchParams({data:dataGraph,shapes:shapesGraph})};
    return requestRecordedWrite(this.#address,this.#token,id,version,Buffer.from(sparql,'utf8'),guarded);
  }

  #submit(sparql,options,fenced) {
    const keys=fenced?['requestId','expectedVersion']:['requestId'];
    if(!isRecord(options)||Reflect.ownKeys(options).some(k=>!keys.includes(k))||
        !keys.every(k=>own(options,k))) throw new TypeError('Expected exact recorded-write options');
    const id=options.requestId;
    if(typeof id!=='string'||!/^[0-9a-f]{32}$/u.test(id)) throw new TypeError('Expected a lowercase 32-hex write request ID');
    const version=fenced?options.expectedVersion:undefined;
    if(fenced&&!catalogVersion(version)) throw new TypeError('Expected the original dataset catalog version');
    if(typeof sparql!=='string'||!sparql.isWellFormed()) throw new TypeError('Expected valid UTF-8 SPARQL Update');
    if(sparql.length===0||sparql.length>GRAPH_CREATE_LIMIT||Buffer.byteLength(sparql,'utf8')>GRAPH_CREATE_LIMIT) {
      throw new RangeError('Recorded update must be 1–1048576 UTF-8 bytes');
    }
    return requestRecordedWrite(this.#address,this.#token,id,version,Buffer.from(sparql,'utf8'));
  }
}

// Explicit immutable multi-request write staging. A staging session is
// volatile metadata, never a native read/write transaction or receipt proof.
const STAGED_ROUTE = '/v1/transactions';
const STAGED_MAX_FRAGMENTS = 32;
const STAGED_CHUNK_BYTES = 64 * 1024;
const STAGED_SCRIPT_BYTES = 1024 * 1024;
const STAGED_REPLY_LIMIT = 8192;
const STAGED_EXPIRY_MS = 300000;
const stagedPlans = new WeakMap();
const stagedHandleKey = Symbol('private staged handle');

function canonicalStagedVersion(value) {
  if (typeof value !== 'string') return false;
  const match = /^(0|[1-9][0-9]{0,19})-(0|[1-9][0-9]{0,19})$/u.exec(value);
  if (!match || match[0] !== value) return false;
  const high = BigInt(match[1]), low = BigInt(match[2]), limit = 1n << 64n;
  return (high !== 0n || low !== 0n) && high < limit && low < limit;
}

export class StagedUpdatePlan {
  constructor(requestId, expectedVersion, fragments) {
    if (typeof requestId !== 'string' || requestId.length !== 32 || !/^[0-9a-f]{32}$/u.test(requestId))
      throw new TypeError('Expected a lowercase 32-hex transaction ID');
    if (!canonicalStagedVersion(expectedVersion))
      throw new TypeError('Expected the original canonical catalog version');
    if (!Array.isArray(fragments)) throw new TypeError('Expected 1..32 UTF-8 update fragments');
    const count=fragments.length;
    if(!Number.isInteger(count)||count<1||count>STAGED_MAX_FRAGMENTS)
      throw new TypeError('Expected 1..32 UTF-8 update fragments');
    const digest = createHash('sha256'), bytes = [], prefixes = [{bytes:0,hash:digest.copy().digest('hex')}];
    let byteCount = 0;
    // Index only the original bounded array length, not a caller-supplied
    // iterator which could yield additional fragments.
    for (let index=0;index<count;index++) {
      const fragment=fragments[index];
      let copy;
      if (typeof fragment === 'string' && fragment.length >= 1 && fragment.length <= STAGED_CHUNK_BYTES &&
          fragment.isWellFormed() && Buffer.byteLength(fragment,'utf8') <= STAGED_CHUNK_BYTES) {
        copy = Buffer.from(fragment,'utf8');
      } else if (fragment instanceof Uint8Array && fragment.byteLength >= 1 && fragment.byteLength <= STAGED_CHUNK_BYTES) {
        copy = Buffer.from(fragment);
        try { new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(copy); }
        catch { throw new TypeError('Each fragment must be 1..65536 valid UTF-8 bytes'); }
      } else throw new TypeError('Each fragment must be 1..65536 valid UTF-8 bytes');
      byteCount += copy.length;
      if (byteCount > STAGED_SCRIPT_BYTES) throw new RangeError('Complete transaction script exceeds 1 MiB');
      digest.update(copy);
      bytes.push(copy);
      prefixes.push({bytes:byteCount,hash:digest.copy().digest('hex')});
    }
    Object.defineProperties(this,{
      requestId:{value:requestId,enumerable:true},
      expectedVersion:{value:expectedVersion,enumerable:true},
      scriptSha256:{value:digest.digest('hex'),enumerable:true},
      byteCount:{value:byteCount,enumerable:true},
      fragmentCount:{value:bytes.length,enumerable:true},
    });
    stagedPlans.set(this,{bytes,prefixes});
    Object.freeze(this);
  }

  // A caller can persist these bytes, but changes to the returned copies
  // cannot affect the originally pinned script or its prefix hashes.
  get fragments() {
    const plan = stagedPlans.get(this);
    if (!plan) throw new TypeError('Expected a StagedUpdatePlan');
    return Object.freeze(plan.bytes.map(fragment=>new Uint8Array(fragment)));
  }
}

class StagedTransactionError extends Error {
  constructor(plan, phase, status, code, message, writeOutcome, sequence = null) {
    super(message);
    this.name = this.constructor.name;
    this.status = status;
    this.code = code;
    this.requestId = plan.requestId;
    this.expectedVersion = plan.expectedVersion;
    this.scriptSha256 = plan.scriptSha256;
    this.phase = phase;
    this.sequence = sequence;
    this.writeOutcome = writeOutcome;
  }
}

export class StagedTransactionRejected extends StagedTransactionError {
  constructor(plan, phase, status, code, sequence = null) {
    super(plan,phase,status,code,'Staged transaction request refused',
      phase === 'commit' ? 'not_committed' : null,sequence);
  }
}
export class StagedTransactionStateUnknown extends StagedTransactionError {
  constructor(plan, phase, status = null, causeCode = 'transport_error', sequence = null) {
    super(plan,phase,status,'transaction_state_unknown',
      'Staging state unknown; preserve the exact plan and inspect or repeat that action',null,sequence);
    this.causeCode = causeCode;
  }
}
export class StagedTransactionOutcomeUnknown extends StagedTransactionError {
  constructor(plan, status = null, causeCode = 'transport_error') {
    super(plan,'commit',status,'transaction_outcome_unknown',
      'Transaction outcome unknown; explicitly replay only the original ID, version and exact fragments','unknown');
    this.causeCode = causeCode;
  }
}

const STAGED_PRE_DISPATCH = new Set([
  '400:transaction_parameters','400:transaction_sequence','400:encoding','400:truncated',
  '400:write_request_id','401:unauthenticated','403:forbidden','403:host','403:origin','403:read_only',
  '404:not_found','409:transaction_conflict','409:transaction_manifest',
  '411:length_required','413:request_too_large','413:transaction_capacity','415:content_type',
  '503:transaction_capacity','503:audit_unavailable','503:busy','504:timeout',
]);
const STAGED_NATIVE_REFUSALS = new Set([
  '400:invalid_sparql','409:write_request_mismatch','409:stale_write_catalog','409:conflict',
  '409:fenced_receipts_required','409:graph_exists','503:storage_probe_unavailable',
  '504:write_admission_timeout','507:storage_reserve','507:write_receipt_capacity',
]);
const STAGED_FIELDS = ['request_id','expected_version','operations','script_sha256','bytes','state','ever_submitted','expires_in_ms'];

function exactStagedFields(value, fields) {
  return isRecord(value) && Object.keys(value).length === fields.length && fields.every(key=>own(value,key));
}

function stagedManifest(plan, value, phase, status, sequence) {
  if (!exactStagedFields(value,phase === 'begin' ? [...STAGED_FIELDS,'token'] : STAGED_FIELDS)) throw invalidResponse();
  const {request_id,expected_version,operations,script_sha256,bytes,state,ever_submitted,expires_in_ms} = value;
  // parseOperatorJson preserved exact unsigned integer syntax and rejects
  // decimal/exponent spelling for manifest counters, as well as duplicates.
  if (request_id !== plan.requestId || expected_version !== plan.expectedVersion ||
      typeof operations !== 'bigint' || operations < 0n || operations > BigInt(plan.fragmentCount) ||
      typeof bytes !== 'bigint' || typeof script_sha256 !== 'string' ||
      !['staging','frozen','committing'].includes(state) || typeof ever_submitted !== 'boolean' ||
      typeof expires_in_ms !== 'bigint' || expires_in_ms < 0n || expires_in_ms > BigInt(STAGED_EXPIRY_MS)) throw invalidResponse();
  const count = Number(operations), prefix = stagedPlans.get(plan).prefixes[count];
  if (bytes !== BigInt(prefix.bytes) || script_sha256 !== prefix.hash ||
      state === 'staging' && ever_submitted ||
      (state === 'frozen' || state === 'committing') && count !== plan.fragmentCount ||
      phase === 'begin' && status === 201 && (count !== 0 || state !== 'staging') ||
      phase === 'append' && count <= sequence) throw invalidResponse();
  const token = phase === 'begin' ? value.token : undefined;
  if (phase === 'begin' && (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/u.test(token)))
    throw invalidResponse();
  return {token,snapshot:Object.freeze({requestId:request_id,expectedVersion:expected_version,operations:count,
    scriptSha256:script_sha256,bytes:Number(bytes),state,everSubmitted:ever_submitted,expiresInMs:Number(expires_in_ms)})};
}

function stagedExchange(address, bearer, session, plan, phase, uncertain, sequence = null) {
  return new Promise((resolve,reject)=>{
    const {port,timeoutMs,tls,ca} = address;
    const agent=localTransportAgent(tls,ca);
    const signal=AbortSignal.timeout(timeoutMs);
    let settled=false, status=null;
    const finish=(error,result)=>{
      if(settled) return;
      settled=true;
      agent.destroy();
      if(error) reject(error); else resolve(result);
    };
    const unknown=cause=>phase==='commit'
      ? new StagedTransactionOutcomeUnknown(plan,status,cause)
      : new StagedTransactionStateUnknown(plan,phase,status,cause,sequence);
    const transport=()=>finish(unknown(signal.aborted?'timeout':'transport_error'));
    const refuse=cause=>finish(unknown(cause));
    const headers={Authorization:'Bearer '+bearer,Accept:JSON_MEDIA,Connection:'close','Cache-Control':'no-cache'};
    let method='POST', path=STAGED_ROUTE, body;
    if(phase==='begin') {
      headers['Content-Type']=JSON_MEDIA;
      body=Buffer.from(JSON.stringify({request_id:plan.requestId,expected_version:plan.expectedVersion}),'ascii');
    } else {
      path+='/'+plan.requestId;
      headers['X-TripleBit-Transaction-Token']=session;
      if(phase==='append') {
        path+='/operations';
        headers['X-TripleBit-Transaction-Sequence']=String(sequence);
        headers['Content-Type']='application/sparql-update';
        body=stagedPlans.get(plan).bytes[sequence];
      } else if(phase==='commit') {
        path+='/commit';
        headers['Content-Type']=JSON_MEDIA;
        body=Buffer.from(JSON.stringify({operations:plan.fragmentCount,script_sha256:plan.scriptSha256}),'ascii');
      } else method=phase==='status'?'GET':'DELETE';
    }
    if(body!==undefined)headers['Content-Length']=body.length;
    const expected=phase==='begin'?[200,201]:phase==='commit'||phase==='rollback'?[204]:[200];
    let req;
    try { req=(tls?httpsRequest:request)({hostname:'127.0.0.1',port,path,method,agent,signal,headers},res=>{
      status=res.statusCode??null;
      const fields=res.headersDistinct;
      const one=key=>fields[key]?.length===1?fields[key][0]:undefined;
      res.on('error',transport);
      res.on('close',()=>{if(!res.complete)transport();});
      if(one('x-triplebit-api-version')!=='1')return refuse('version_mismatch');
      if(status>=300&&status<400)return refuse('redirect_refused');
      if(fields['transfer-encoding']||fields['content-encoding']||fields.location)return refuse('response_format');
      const length=one('content-length'), noStore=one('cache-control')==='no-store';
      let size;
      if(status===204&&expected.includes(status)) {
        if(!noStore||(fields['content-length']&&length!=='0')||fields['content-type'])return refuse('response_format');
        size=0;
      } else {
        if(!expected.includes(status)&&status<400)return refuse('unexpected_status');
        if(length===undefined||!/^(0|[1-9][0-9]{0,9})$/u.test(length)||Number(length)<1||
            Number(length)>STAGED_REPLY_LIMIT||one('content-type')!==JSON_MEDIA)return refuse('response_format');
        size=Number(length);
      }
      let received=0; const parts=[];
      res.on('data',chunk=>{
        received+=chunk.length;
        if(received>size)return refuse('response_format');
        parts.push(chunk);
      });
      res.on('end',()=>{
        if(settled)return;
        if(!res.complete||received!==size)return refuse('response_format');
        if(status===204&&expected.includes(status))return finish();
        try {
          const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(Buffer.concat(parts));
          const value=parseOperatorJson(text);
          if(!noStore&&!(status===503&&!fields['cache-control']&&one('retry-after')==='1'&&
              exactStagedFields(value,['code','message'])&&value.code==='busy'&&value.message==='service queue is full'))
            return refuse('response_format');
          if(status>=400) {
            if(!(exactStagedFields(value,['code','message'])||exactStagedFields(value,['code','message','write_outcome']))||
                typeof value.code!=='string'||typeof value.message!=='string'||
                own(value,'write_outcome')&&!['not_committed','unknown'].includes(value.write_outcome))
              return refuse('response_format');
            const key=status+':'+value.code, outcome=value.write_outcome;
            let known=(STAGED_PRE_DISPATCH.has(key)&&(outcome===undefined||outcome==='not_committed'))||
              (phase==='commit'&&STAGED_NATIVE_REFUSALS.has(key)&&outcome==='not_committed');
            if(key==='503:busy'&&one('retry-after')!=='1')known=false;
            if(known) {
              if(phase==='commit'&&(uncertain||key==='503:busy'&&value.message==='transaction commit already in flight'))
                return refuse(value.code);
              return finish(new StagedTransactionRejected(plan,phase,status,value.code,sequence));
            }
            return refuse(key==='503:transaction_outcome_unknown'?'transaction_outcome_unknown':
              STAGED_NATIVE_REFUSALS.has(key)&&outcome==='unknown'?value.code:'unconfirmed_rejection');
          }
          const result=stagedManifest(plan,value,phase,status,sequence);
          if(phase==='begin'&&result.token===bearer)return refuse('response_format');
          return finish(null,result);
        } catch { return refuse('response_format'); }
      });
    }); } catch { transport(); return; }
    req.on('error',transport);
    req.on('close',()=>{if(!settled)transport();});
    req.on('upgrade',(res,socket)=>{status=res.statusCode??null;socket.destroy();refuse('unexpected_status');});
    try { req.end(body); } catch { req.destroy(); transport(); }
  });
}

export class StagedTransaction {
  #address;
  #bearer;
  #session;
  #plan;
  #uncertain;
  #acknowledged=false;
  #pending=false;

  constructor(key,address,bearer,plan,token,snapshot,reconcile) {
    if(key!==stagedHandleKey)throw new TypeError('Begin a staged transaction using TripleBitStagedWriter');
    this.#address=address;
    this.#bearer=bearer;
    this.#session=token;
    this.#plan=plan;
    this.#uncertain=reconcile;
    this.#observe(snapshot);
    Object.freeze(this);
  }

  get plan() { return this.#plan; }

  #observe(snapshot) {
    if(!this.#acknowledged&&(snapshot.everSubmitted||snapshot.state==='committing'))this.#uncertain=true;
  }

  async #perform(phase,sequence=null) {
    if(this.#pending)throw new TypeError('Staged transaction actions must be sequential');
    this.#pending=true;
    try {
      const result=await stagedExchange(this.#address,this.#bearer,this.#session,this.#plan,phase,this.#uncertain,sequence);
      if(phase==='commit') {
        this.#uncertain=false;
        this.#acknowledged=true; // never used as proof to skip future requests
      } else if(result) {
        this.#observe(result.snapshot);
        return result.snapshot;
      }
    } catch(error) {
      if(phase==='commit'&&error instanceof StagedTransactionOutcomeUnknown)this.#uncertain=true;
      throw error;
    } finally { this.#pending=false; }
  }

  async append(sequence) {
    if(!Number.isInteger(sequence)||sequence<0||sequence>=this.#plan.fragmentCount)
      throw new TypeError('Operation sequence must index the pinned plan');
    return this.#perform('append',sequence);
  }
  async status() { return this.#perform('status'); }
  async commit() { return this.#perform('commit'); }
  async rollback() {
    if(this.#uncertain)throw new StagedTransactionOutcomeUnknown(this.#plan,null,'reconciliation_required');
    return this.#perform('rollback');
  }
}

export class TripleBitStagedWriter {
  #address;
  #bearer;

  constructor(options) {
    if(!isRecord(options)||Reflect.ownKeys(options).some(key=>!['port','timeoutMs','token','tls','ca'].includes(key)))
      throw new TypeError('Expected authenticated local staged writer options');
    const {port=7878,timeoutMs=10000,token,tls=false,ca}=options;
    if(typeof token!=='string'||token.length!==43||/[^A-Za-z0-9_-]/u.test(token))
      throw new TypeError('Expected a 43-character base64url write token');
    this.#address=Object.freeze(verifiedLocalAddress(port,timeoutMs,token,tls,ca));
    this.#bearer=token;
  }

  async beginStagedTransaction(plan,options={}) {
    if(!stagedPlans.has(plan))throw new TypeError('Expected a StagedUpdatePlan');
    if(!isRecord(options)||Reflect.ownKeys(options).some(key=>key!=='reconcile')||
        (own(options,'reconcile')&&typeof options.reconcile!=='boolean'))
      throw new TypeError('Expected a boolean reconcile option');
    const reconcile=options.reconcile??false;
    const result=await stagedExchange(this.#address,this.#bearer,null,plan,'begin',reconcile);
    return new StagedTransaction(stagedHandleKey,this.#address,this.#bearer,plan,result.token,result.snapshot,reconcile);
  }
}
