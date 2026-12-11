import {Agent, request} from 'node:http';

const RESULTS = 'application/sparql-results+json';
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

export class TripleBitReader {
  #port;
  #timeoutMs;

  constructor({port = 7878, timeoutMs = 10000} = {}) {
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new RangeError('Invalid TCP port');
    if (!Number.isInteger(timeoutMs) || timeoutMs < 100 || timeoutMs > 60000) {
      throw new RangeError('timeoutMs must be 100–60000');
    }
    this.#port = port;
    this.#timeoutMs = timeoutMs;
  }

  async select(sparql) {
    return decodeSelect(await this.#query(sparql));
  }

  async ask(sparql) {
    const data = await this.#query(sparql);
    if (!isRecord(data) || !isRecord(data.head) ||
        typeof data.boolean !== 'boolean' || own(data, 'results')) throw invalidResponse();
    return data.boolean;
  }

  #query(sparql) {
    if (typeof sparql !== 'string') throw new TypeError('Expected a SPARQL query string');
    const size = Buffer.byteLength(sparql, 'utf8');
    if (size === 0 || size > QUERY_LIMIT) throw new RangeError('Query must be 1–65536 UTF-8 bytes');

    return new Promise((resolve, reject) => {
      // Do not inherit a process-wide proxy or reuse its sockets. node:http
      // exposes redirects as responses and never follows them automatically.
      const agent = new Agent({keepAlive: false});
      const signal = AbortSignal.timeout(this.#timeoutMs);
      const connectionError = () => signal.aborted
        ? new TripleBitReadError('timeout', 'Query deadline exceeded')
        : new TripleBitReadError('transport', 'Query connection failed');
      const req = request({
        hostname: '127.0.0.1', port: this.#port, path: '/v1/sparql',
        method: 'POST', agent, signal,
        headers: {'Accept': RESULTS, 'Content-Type': 'application/sparql-query; charset=utf-8',
                  'Content-Length': size}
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
        if (res.headers['content-type']?.split(';', 1)[0].trim().toLowerCase() !== RESULTS) {
          return rejectResponse('response_format', 'Expected SPARQL Results JSON');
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
            const text = new TextDecoder('utf-8', {fatal: true}).decode(Buffer.concat(parts));
            resolve(JSON.parse(text));
          } catch {
            reject(invalidResponse());
          }
        });
      });
      req.on('error', () => reject(connectionError()));
      req.on('close', () => agent.destroy());
      req.end(sparql, 'utf8');
    });
  }
}
