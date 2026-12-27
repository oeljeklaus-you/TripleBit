// Dedicated one-shot wire and private staging for version-pinned bulk TSV.
// No changes to the ordinary HTTP client's parser, caps, or credentials.
import {createHash} from 'node:crypto';
import {connect as connectTcp} from 'node:net';
import {connect as connectTls, checkServerIdentity} from 'node:tls';
import {mkdtemp, lstat, open, unlink, rmdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

const MEDIA = 'text/tab-separated-values';
const CHUNK = 64 * 1024;
const MAX_HEADERS = 16 * 1024;
const MAX_RESULT = 64 * 1024 * 1024;
const MAX_ERROR = 8 * 1024;
const MAX_QUERY = 64 * 1024;
const FIELD = /^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/u;
const OWN = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
const PROBLEMS = new Map([
  [400, new Set(['invalid_sparql','encoding','truncated','graph_target','export_parameters','dataset_version','query_id'])],
  [401, new Set(['unauthenticated'])],
  [403, new Set(['forbidden','host','origin'])],
  [404, new Set(['not_found','graph_not_found'])],
  [406, new Set(['accept'])],
  [409, new Set(['stale_dataset','duplicate_query','query_cancelled'])],
  [411, new Set(['length_required'])],
  [413, new Set(['request_too_large','result_too_large'])],
  [415, new Set(['content_type'])],
  [422, new Set(['memory_budget'])],
  [500, new Set(['engine_error'])],
  [503, new Set(['busy','audit_unavailable'])],
  [504, new Set(['timeout'])],
  [507, new Set(['export_storage'])],
]);

function parameters(sparql, graph, options) {
  if (typeof sparql !== 'string' || !sparql.isWellFormed() || !sparql.length ||
      sparql.length > MAX_QUERY || Buffer.byteLength(sparql, 'utf8') > MAX_QUERY)
    throw new TypeError('Expected a 1–65536-byte UTF-8 bulk SELECT query');
  if (options === null || typeof options !== 'object' || Array.isArray(options) ||
      Reflect.ownKeys(options).some(k => !['version','queryId','signal'].includes(k)) || !OWN(options,'version'))
    throw new TypeError('Expected an exact catalog version and optional query ID and abort signal');
  const {version, queryId, signal} = options;
  if (typeof version !== 'string' || !/^[0-9]{1,20}-[0-9]{1,20}$/u.test(version) || /[^0-9-]/u.test(version))
    throw new TypeError('Invalid bulk export catalog version');
  if (queryId !== undefined && (typeof queryId !== 'string' || queryId.length < 1 ||
      queryId.length > 64 || /[^A-Za-z0-9_-]/u.test(queryId)))
    throw new TypeError('Invalid bulk export query identifier');
  if (signal !== undefined && !(signal instanceof AbortSignal))
    throw new TypeError('Expected an AbortSignal');
  let selector = 'default';
  if (graph !== null) {
    if (typeof graph !== 'string' || !graph.isWellFormed() || graph.length > 2048 ||
        Buffer.byteLength(graph,'utf8') > 2048 || !/^[A-Za-z][A-Za-z0-9+.-]*:.+$/su.test(graph) ||
        /%(?![0-9A-Fa-f]{2})/u.test(graph) || /[\p{White_Space}\u0000-\u0020\u007f-\u009f<>"{}|^`\\]/u.test(graph))
      throw new TypeError('Expected one exact raw named graph IRI');
    selector = new URLSearchParams({graph}).toString();
    if (selector.length > 6144) throw new TypeError('Named graph selector exceeds wire limit');
  }
  return {version, queryId, signal, selector, body: Buffer.from(sparql,'utf8')};
}

// All asynchronous file operations are awaited before cleanup. Never remove
// paths supplied by a caller or scan directories outside this owned spool.
async function cleanup(spool) {
  if (!spool) return;
  let failed = false;
  if (spool.handle !== null) {
    try { await spool.handle.close(); spool.handle = null; } catch { failed = true; }
  }
  if (spool.created) {
    try { await unlink(spool.file); spool.created = false; }
    catch (error) { if (error?.code === 'ENOENT') spool.created = false; else failed = true; }
  }
  if (!spool.removed) {
    try { await rmdir(spool.directory); spool.removed = true; }
    catch (error) { if (error?.code === 'ENOENT') spool.removed = true; else failed = true; }
  }
  if (failed) throw new Error('Private bulk spool cleanup failed');
}

function verifiedResult(spool, version, byteCount, sha256, ReadError) {
  let opened = false, closing = false, pendingRead = null, closePromise = null;
  const unavailable = () => new ReadError('result_closed','Bulk result is closed or already opened');
  const openStream = () => {
    if (closing || opened) throw unavailable();
    opened = true;
    return (async function* () {
      let position = 0;
      while (position < byteCount) {
        if (closing || spool.handle === null) throw unavailable();
        const buffer = Buffer.allocUnsafe(Math.min(CHUNK, byteCount-position));
        let bytesRead;
        try {
          pendingRead = spool.handle.read(buffer,0,buffer.length,position);
          ({bytesRead} = await pendingRead);
        } catch { throw new ReadError('export_storage','Verified bulk result unavailable'); }
        finally { pendingRead = null; }
        if (closing) throw unavailable();
        if (bytesRead < 1 || bytesRead > buffer.length)
          throw new ReadError('export_storage','Verified bulk result unavailable');
        position += bytesRead;
        yield buffer.subarray(0,bytesRead);
      }
    })();
  };
  const close = () => {
    closing = true;
    if (!closePromise) {
      closePromise = (async () => {
        if (pendingRead !== null) await pendingRead.catch(() => {});
        try { await cleanup(spool); }
        catch { throw new ReadError('export_storage','Private bulk result cleanup failed'); }
      })();
      // A failed cleanup may be retried explicitly, never reopen the stream.
      closePromise.catch(() => { closePromise = null; });
    }
    return closePromise;
  };
  return Object.freeze({datasetVersion:version,byteCount,sha256,openStream,close});
}

function awaitReady(socket, event) {
  return new Promise((resolve,reject) => {
    const remove = () => {
      socket.off(event,success); socket.off('error',failure); socket.off('close',failure);
    };
    const success = () => { remove(); resolve(); };
    const failure = () => { remove(); reject(new Error('Connection unavailable')); };
    socket.once(event,success);
    socket.once('error',failure);
    socket.once('close',failure);
  });
}

function parseHeaders(bytes, setStatus, format) {
  const lines = bytes.toString('latin1').slice(0,-4).split('\r\n');
  const first = lines.shift();
  const match = /^HTTP\/1[.][01] ([1-5][0-9]{2})(?: [ -~]*)?$/u.exec(first);
  if (!match || /[^ -~]/u.test(first)) throw format();
  const status = Number(match[1]); setStatus(status);
  const fields = new Map();
  for (const line of lines) {
    const colon = line.indexOf(':');
    if (colon <= 0 || !FIELD.test(line.slice(0,colon)) ||
        /[\u0000-\u0008\u000a-\u001f\u007f]/u.test(line)) throw format();
    const key = line.slice(0,colon).toLowerCase(), value = line.slice(colon+1).replace(/^[ \t]+|[ \t]+$/gu,'');
    const values = fields.get(key);
    if (values) values.push(value); else fields.set(key,[value]);
  }
  return {status, fields, only: k => fields.get(k)?.length === 1 ? fields.get(k)[0] : undefined};
}

function tsvFraming(format) {
  // Strict UTF-8 and row framing only; never decode RDF lexical values.
  const decoder = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
  let header = '', columns = -1, tabs = 0, nonempty = false, newline = false;
  function feed(text) {
    for (const char of text) {
      if (char === '\r' || char === '\0') throw format();
      newline = char === '\n';
      if (columns < 0) {
        if (!newline) {
          header += char;
          if (header.length > MAX_QUERY) throw format();
        } else {
          const variables = header === '' ? [] : header.split('\t'), names = new Set();
          for (const name of variables) {
            if (!name.startsWith('?') || name.length === 1 || names.has(name) ||
                /[\p{White_Space}\u0000-\u0020\u007f-\u009f]/u.test(name)) throw format();
            names.add(name);
          }
          columns = variables.length;
          header = '';
        }
      } else if (newline) {
        if (columns === 0 ? nonempty : tabs !== columns-1) throw format();
        tabs = 0; nonempty = false;
      } else {
        nonempty = true;
        if (char === '\t' && ++tabs >= columns) throw format();
      }
    }
  }
  return {
    chunk(bytes) { let text; try { text=decoder.decode(bytes,{stream:true}); } catch { throw format(); } feed(text); },
    finish() { let text; try { text=decoder.decode(); } catch { throw format(); } feed(text);
      if (columns < 0 || !newline) throw format(); },
  };
}

export async function requestVerifiedBulkTsv(address,token,sparql,graph,options,ReadError,decodeProblem) {
  const {version,queryId,signal,selector,body} = parameters(sparql,graph,options);
  const {port,timeoutMs,tls=false,ca}=address;
  // The existing authenticated reader fixes all of these; validate the local
  // boundary again so this internal entry point cannot select arbitrary hosts.
  if (!Number.isInteger(port) || port<1 || port>65535 || !Number.isInteger(timeoutMs) ||
      timeoutMs<100 || timeoutMs>60000 || typeof token!=='string' || token.length!==43 ||
      /[^A-Za-z0-9_-]/u.test(token) || typeof tls!=='boolean' ||
      (ca!==undefined && (!tls || typeof ca!=='string' || !ca.length || Buffer.byteLength(ca,'utf8')>1024*1024)))
    throw new TypeError('Expected authenticated numeric-loopback bulk export');
  if (typeof process.getuid !== 'function')
    throw new ReadError('export_storage','Bulk export requires enforceable owner-only POSIX permissions');
  const stop = process.hrtime.bigint()+BigInt(timeoutMs)*1000000n;
  let status=null, socket=null, socketFailed=false, timerExpired=false, spool=null, phase='transport';
  const error = (code,message) => new ReadError(code,message,status);
  const format = () => error('response_format','Invalid bulk TSV response');
  const deadline = () => {
    if (signal?.aborted) throw error('cancelled','Bulk export cancelled');
    if (timerExpired || process.hrtime.bigint()>=stop) throw error('timeout','Bulk export deadline exceeded');
  };
  const cancel = () => socket?.destroy();
  if (signal?.aborted) deadline();
  const timer=setTimeout(()=>{timerExpired=true; cancel();},timeoutMs);
  signal?.addEventListener('abort',cancel,{once:true});
  try {
    deadline();
    // Raw framing is dedicated to this opt-in route: unlike a general HTTP
    // parser it can't silently consume/discard bytes beyond Content-Length.
    // The service closes every response; require EOF within the same deadline.
    const socketOptions={host:'127.0.0.1',port,family:4};
    socket=tls?connectTls({...socketOptions,rejectUnauthorized:true,
      checkServerIdentity:(_host,certificate)=>checkServerIdentity('127.0.0.1',certificate),
      minVersion:'TLSv1.2',...(ca===undefined?{}:{ca})}):connectTcp(socketOptions);
    socket.on('error',()=>{socketFailed=true;}); // do not expose error details
    await awaitReady(socket,tls?'secureConnect':'connect');
    deadline();
    if (tls && !socket.authorized) throw error('transport','Bulk TLS authentication failed');
    const request='POST /v1/export-query?'+selector+' HTTP/1.1\r\nHost: 127.0.0.1:'+port+
      '\r\nAccept: '+MEDIA+'\r\nContent-Type: application/sparql-query\r\nContent-Length: '+body.length+
      '\r\nX-TripleBit-Expect-Version: '+version+(queryId===undefined?'':'\r\nX-TripleBit-Query-ID: '+queryId)+
      '\r\nCache-Control: no-cache\r\nConnection: close\r\nAuthorization: Bearer '+token+'\r\n\r\n';
    await new Promise((resolve,reject)=>socket.write(Buffer.concat([Buffer.from(request,'ascii'),body]),
      failure=>failure?reject(new Error('Socket write failed')):resolve()));
    deadline();

    const headerBytes=Buffer.alloc(MAX_HEADERS);
    let used=0, parsed=null, declared=0, received=0, digest=null, hash=null, problemBytes=null;
    for await (const chunk of socket) {
      deadline();
      let offset=0;
      if (parsed===null) {
        while (offset<chunk.length) {
          if (used===MAX_HEADERS) throw format();
          headerBytes[used++]=chunk[offset++];
          if (used>=4 && headerBytes[used-4]===13 && headerBytes[used-3]===10 &&
              headerBytes[used-2]===13 && headerBytes[used-1]===10) {
            parsed=parseHeaders(headerBytes.subarray(0,used),value=>{status=value;},format);
            break;
          }
        }
        if (parsed===null) continue;
        const {fields,only}=parsed;
        if (only('x-triplebit-api-version')!=='1') throw error('version_mismatch','Expected TripleBit HTTP API v1');
        if (status>=300 && status<400) throw error('redirect_refused','Bulk export redirect refused');
        if (status!==200 && !PROBLEMS.has(status)) throw error('http_status','Unexpected bulk export HTTP status');
        if (['transfer-encoding','content-encoding','location','content-range','trailer'].some(k=>fields.has(k))) throw format();
        const length=only('content-length');
        if (!length || !/^[1-9][0-9]{0,9}$/u.test(length) || /[^0-9]/u.test(length)) throw format();
        declared=Number(length);
        if (declared>(status===200?MAX_RESULT:MAX_ERROR)) throw error('response_too_large','Bulk response exceeds byte limit');
        if (status===200) {
          digest=only('x-triplebit-result-sha256');
          if (only('x-triplebit-dataset-version')!==version) throw error('version_mismatch','Bulk export catalog version mismatch');
          if (only('cache-control')!=='no-store' || only('content-type')!==MEDIA+'; charset=utf-8' ||
              typeof digest!=='string' || digest.length!==64 || /[^0-9a-f]/u.test(digest)) throw format();
          phase='storage';
          const directory=await mkdtemp(join(tmpdir(),'triplebit-bulk-'));
          spool={directory,file:join(directory,'result.tsv'),handle:null,created:false,removed:false};
          deadline();
          const dirInfo=await lstat(directory); deadline();
          if (!dirInfo.isDirectory() || dirInfo.uid!==process.getuid() || (dirInfo.mode&0o7777)!==0o700)
            throw error('export_storage','Bulk export requires owner-only temporary storage');
          spool.handle=await open(spool.file,'wx+',0o600); spool.created=true; deadline();
          const fileInfo=await spool.handle.stat(); deadline();
          if (!fileInfo.isFile() || fileInfo.uid!==process.getuid() || (fileInfo.mode&0o7777)!==0o600)
            throw error('export_storage','Bulk export requires owner-only temporary storage');
          hash=createHash('sha256'); phase='transport';
        } else {
          if (only('content-type')!=='application/json' || fields.has('x-triplebit-dataset-version') ||
              fields.has('x-triplebit-result-sha256')) throw format();
          if (only('cache-control')!=='no-store' &&
              !(status===503 && !fields.has('cache-control') && only('retry-after')==='1')) throw format();
          problemBytes=Buffer.alloc(declared);
        }
      }
      // Reject a second response or any other bytes beyond the single frame.
      if (chunk.length-offset>declared-received) throw format();
      while (offset<chunk.length) {
        deadline();
        const count=Math.min(CHUNK,chunk.length-offset), bytes=chunk.subarray(offset,offset+count);
        if (status===200) {
          phase='storage';
          let written=0;
          while (written<count) {
            deadline();
            const {bytesWritten}=await spool.handle.write(bytes,written,count-written,received+written);
            if (bytesWritten<1 || bytesWritten>count-written) throw error('export_storage','Incomplete private bulk write');
            written+=bytesWritten; deadline();
          }
          hash.update(bytes); phase='transport';
        } else bytes.copy(problemBytes,received);
        received+=count; offset+=count;
      }
    }
    deadline();
    if (socketFailed || !socket.readableEnded || parsed===null || received!==declared) throw format();
    if (status!==200) {
      let problem;
      try { problem=decodeProblem(problemBytes); } catch { throw format(); }
      if (OWN(problem,'write_outcome') || !PROBLEMS.get(status).has(problem.code))
        throw format();
      if (problem.code==='busy' && parsed.only('retry-after')!=='1') throw format();
      if (parsed.only('cache-control')!=='no-store' &&
          !(status===503 && problem.code==='busy' && problem.message==='service queue is full')) throw format();
      throw error(problem.code,'Bulk export refused: '+problem.code);
    }
    if (hash.digest('hex')!==digest) throw error('digest_mismatch','Bulk export digest mismatch');
    phase='storage';
    const finalInfo=await spool.handle.stat(); deadline();
    if (finalInfo.size!==declared) throw error('export_storage','Private bulk spool length mismatch');
    // Independently verify the exact staged bytes before exposing the same
    // file description, with bounded memory and the original deadline.
    const stagedHash=createHash('sha256'), framing=tsvFraming(format), buffer=Buffer.allocUnsafe(CHUNK);
    for (let position=0; position<declared;) {
      deadline();
      const limit=Math.min(buffer.length,declared-position);
      const {bytesRead}=await spool.handle.read(buffer,0,limit,position);
      deadline();
      if (bytesRead<1 || bytesRead>limit) throw error('export_storage','Incomplete private bulk spool');
      const bytes=buffer.subarray(0,bytesRead); stagedHash.update(bytes); framing.chunk(bytes);
      position+=bytesRead;
    }
    framing.finish();
    if (stagedHash.digest('hex')!==digest) throw error('digest_mismatch','Bulk spool digest mismatch');
    // The result owns the same open file description used for verified bytes.
    const result=verifiedResult(spool,version,declared,digest,ReadError);
    deadline();
    spool=null;
    return result;
  } catch (failure) {
    socket?.destroy();
    let rejected;
    try { deadline(); }
    catch (stopError) { rejected=stopError; }
    if (!rejected) rejected=failure instanceof ReadError?failure:
      phase==='storage'?error('export_storage','Private bulk spool unavailable'):error('transport','Bulk export connection failed');
    try { await cleanup(spool); }
    catch { rejected=error(rejected.code,rejected.message+'; private spool cleanup failed'); }
    throw rejected;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort',cancel);
    socket?.destroy();
  }
}
