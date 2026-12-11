import {Agent, request} from 'node:http';

const RESULTS = 'application/sparql-results+json';
const TSV = 'text/tab-separated-values';
const QUERY_LIMIT = 64 * 1024;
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

function decodeAsk(data) {
  if (!isRecord(data) || !isRecord(data.head) ||
      typeof data.boolean !== 'boolean' || own(data, 'results')) throw invalidResponse();
  return data.boolean;
}

function query({port, timeoutMs, path, media, token}, sparql) {
  if (typeof sparql !== 'string') throw new TypeError('Expected a SPARQL query string');
  const size = Buffer.byteLength(sparql, 'utf8');
  if (size === 0 || size > QUERY_LIMIT) throw new RangeError('Query must be 1–65536 UTF-8 bytes');

  const headers = {'Accept': media, 'Content-Type': 'application/sparql-query; charset=utf-8',
                   'Content-Length': size};
  if (token !== undefined) headers.Authorization = 'Bearer ' + token;

  return new Promise((resolve, reject) => {
    // Do not inherit a process-wide proxy or reuse its sockets. node:http
    // exposes redirects as responses and never follows them automatically.
    const agent = new Agent({keepAlive: false});
    const signal = AbortSignal.timeout(timeoutMs);
    const connectionError = () => signal.aborted
      ? new TripleBitReadError('timeout', 'Query deadline exceeded')
      : new TripleBitReadError('transport', 'Query connection failed');
    const req = request({
      hostname: '127.0.0.1', port, path, method: 'POST', agent, signal, headers
    }, res => {
      res.on('error', () => reject(connectionError()));
      const rejectResponse = (code, message) => {
        reject(new TripleBitReadError(code, message, res.statusCode));
        res.destroy();
      };
      if (res.statusCode !== 200) return rejectResponse('http_status', `Unexpected HTTP status ${res.statusCode}`);
      if (res.headers['x-triplebit-api-version'] !== '1') {
        return rejectResponse('version_mismatch', 'Expected TripleBit HTTP API v1');
      }
      if (res.headers['content-type']?.split(';', 1)[0].trim().toLowerCase() !== media) {
        return rejectResponse('response_format', media === RESULTS
          ? 'Expected SPARQL Results JSON' : 'Expected SPARQL Results TSV');
      }
      if (Number(res.headers['content-length']) > REPLY_LIMIT) {
        return rejectResponse('response_too_large', 'Response exceeds 1 MiB');
      }
      let received = 0;
      const parts = [];
      res.on('data', chunk => {
        received += chunk.length;
        if (received > REPLY_LIMIT) rejectResponse('response_too_large', 'Response exceeds 1 MiB');
        else parts.push(chunk);
      });
      res.on('close', () => {
        if (!res.complete) reject(connectionError());
      });
      res.on('end', () => {
        try {
          const text = new TextDecoder('utf-8', {fatal: true, ignoreBOM: media === TSV}).decode(Buffer.concat(parts));
          resolve(media === RESULTS ? JSON.parse(text) : text);
        } catch {
          reject(media === RESULTS ? invalidResponse()
            : new TripleBitReadError('response_format', 'Invalid UTF-8 in SPARQL Results TSV'));
        }
      });
    });
    req.on('error', () => reject(connectionError()));
    req.on('close', () => agent.destroy());
    req.end(sparql, 'utf8');
  });
}

export class TripleBitReader {
  #address;

  constructor({port = 7878, timeoutMs = 10000} = {}) {
    this.#address = localAddress(port, timeoutMs);
  }

  async select(sparql) {
    return decodeSelect(await query({...this.#address, path: '/v1/sparql', media: RESULTS}, sparql));
  }

  async ask(sparql) {
    return decodeAsk(await query({...this.#address, path: '/v1/sparql', media: RESULTS}, sparql));
  }
}

export class TripleBitGraphReader {
  #address;
  #token;

  constructor({port = 7878, timeoutMs = 10000, token} = {}) {
    this.#address = localAddress(port, timeoutMs);
    if (typeof token !== 'string' || token.length !== 43 || /[^A-Za-z0-9_-]/.test(token)) {
      throw new TypeError('Expected a 43-character base64url graph query token');
    }
    this.#token = token;
  }

  async ask(sparql) {
    return decodeAsk(await this.#query(RESULTS, sparql));
  }

  // The v4 protocol returns SPARQL TSV for SELECT. Keep escaped RDF terms
  // and empty cells intact rather than guessing a conversion to JSON.
  async selectTsv(sparql) {
    return this.#query(TSV, sparql);
  }

  #query(media, sparql) {
    // The service, not the client, chooses the token's sole graph view.
    return query({...this.#address, path: '/v1/query-graph', media, token: this.#token}, sparql);
  }
}
