import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,readdir,lstat,writeFile,unlink} from 'node:fs/promises';
import {createServer} from 'node:net';
import {createServer as tlsServer} from 'node:tls';
import {once} from 'node:events';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';
import {inspect} from 'node:util';
import {TripleBitAuthenticatedReader,TripleBitReader,TripleBitGraphReader,
  TripleBitGraphExporter,TripleBitReceiptMonitor,TripleBitReadError} from '../sdk/javascript/client.mjs';

const [mode,portText,caPath,keyPath,pinArg,expectedPath,trapPort]=process.argv.slice(2);
const token=process.env.TB_BULK_TOKEN;
const GRAPH='urn:report:%2F+&name#北京', selector='graph=urn%3Areport%3A%252F%2B%26name%23%E5%8C%97%E4%BA%AC';
const QUERY='SELECT ?s ?v ?missing WHERE { ?s <urn:p> ?v . OPTIONAL { ?s <urn:missing> ?missing } VALUES ?copy { 1 1 } } ORDER BY ?s ?v';
const LARGE_QUERY='SELECT ?value { ?subject <urn:p1> ?mid . ?mid <urn:p2> ?hub . ?hub <urn:payload> ?value }';
const PIN='123-456', MEDIA='text/tab-separated-values; charset=utf-8';
const DATA=Buffer.from('?s\t?v\n<urn:Ω>\t"01"^^<http://www.w3.org/2001/XMLSchema#integer>\n<urn:Ω>\t\n');
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const failure=(code,status=null)=>error=>error instanceof TripleBitReadError && error.code===code &&
  (status===null || error.status===status) && !inspect(error).includes(token) &&
  !inspect(error).includes('private-peer-message') && !inspect(error).includes(tmpdir());
const safe=error=>error instanceof TripleBitReadError && !inspect(error).includes(token) &&
  !inspect(error).includes('private-peer-message') && !inspect(error).includes(tmpdir());
const spoolNames=()=>readdir(tmpdir()).then(paths=>paths.filter(name=>name.startsWith('triplebit-bulk-')));
async function noSpool(){assert.deepEqual(await spoolNames(),[]);}
async function privateSpool(expectedBytes) {
  const names=await spoolNames(); assert.equal(names.length,1);
  const path=join(tmpdir(),names[0]), directory=await lstat(path), file=await lstat(join(path,'result.tsv'));
  assert(directory.isDirectory()); assert.equal(directory.mode&0o7777,0o700); assert.equal(directory.uid,process.getuid());
  assert(file.isFile()); assert.equal(file.mode&0o7777,0o600); assert.equal(file.uid,process.getuid());
  if(expectedBytes!==undefined) assert.equal(file.size,expectedBytes);
}
function header(length,digest=sha(DATA)) {
  return ['HTTP/1.1 200 OK','X-TripleBit-API-Version: 1','Content-Type: '+MEDIA,
    'Content-Length: '+length,'X-TripleBit-Dataset-Version: '+PIN,'X-TripleBit-Result-SHA256: '+digest,
    'Cache-Control: no-store','Connection: close'].join('\r\n')+'\r\n';
}
function frame(data=DATA, headers=header(data.length,sha(data))) {
  return Buffer.concat([Buffer.from(headers+'\r\n','ascii'),data]);
}
async function exact(result,data,version=PIN) {
  assert.equal(result.datasetVersion,version); assert.equal(result.byteCount,data.length); assert.equal(result.sha256,sha(data));
  assert(Object.isFrozen(result)); assert.equal(result.path,undefined); await privateSpool(data.length);
  const stream=result.openStream(); assert.throws(()=>result.openStream(),failure('result_closed'));
  let cursor=0; const digest=createHash('sha256');
  for await(const part of stream){
    assert(part instanceof Uint8Array); assert(part.length>0&&part.length<=65536);
    assert.deepEqual(part,data.subarray(cursor,cursor+part.length));
    cursor+=part.length; digest.update(part);
  }
  assert.equal(cursor,data.length);assert.equal(digest.digest('hex'),result.sha256);
  await result.close();await result.close();assert.throws(()=>result.openStream(),failure('result_closed'));await noSpool();
}

async function wire(tls) {
  const ca=tls?await readFile(caPath,'utf8'):undefined;
  let current=null, visits=[], connections=0, peerErrors=[], sockets=new Set();
  const handler=socket=>{
    connections++; sockets.add(socket);socket.on('close',()=>sockets.delete(socket));
    socket.on('error',()=>{}); let pending=Buffer.alloc(0), parsed=false;
    socket.on('data',chunk=>{
      if(parsed){peerErrors.push('unexpected additional request data');socket.destroy();return;}
      pending=Buffer.concat([pending,chunk]);
      const split=pending.indexOf('\r\n\r\n');if(split<0){if(pending.length>16384)socket.destroy();return;}
      const text=pending.subarray(0,split).toString('ascii'), length=/\r\nContent-Length: ([0-9]+)\r\n/u.exec(text);
      if(!length){peerErrors.push('request length');socket.destroy();return;}
      // Authorization is last, so Content-Length always has a following CRLF.
      const size=Number(length[1]);if(pending.length<split+4+size)return;
      if(pending.length!==split+4+size){peerErrors.push('request framing');socket.destroy();return;}
      parsed=true;visits.push({text,body:pending.subarray(split+4).toString('utf8')});
      const reply=current;
      if(reply===null){socket.destroy();return;}
      if(Buffer.isBuffer(reply)){socket.end(reply);return;}
      Promise.resolve(reply(socket)).catch(()=>{peerErrors.push('peer callback');socket.destroy();});
    });
  };
  const peer=tls?tlsServer({cert:ca,key:await readFile(keyPath)},handler):createServer(handler);
  peer.on('tlsClientError',()=>{});peer.listen(0,'127.0.0.1');await once(peer,'listening');
  const reader=extra=>new TripleBitAuthenticatedReader({port:peer.address().port,token,timeoutMs:3000,
    ...(tls?{tls:true,ca}:{}),...extra});
  const checkVisit=(before,named=false,id)=> {
    assert.equal(visits.length,before+1);const {text,body}=visits.at(-1);
    assert(text.startsWith('POST /v1/export-query?'+(named?selector:'default')+' HTTP/1.1\r\n'));
    assert(text.includes('\r\nAuthorization: Bearer '+token));
    assert(text.includes('\r\nAccept: text/tab-separated-values\r\n'));
    assert(text.includes('\r\nContent-Type: application/sparql-query\r\n'));
    assert(text.includes('\r\nX-TripleBit-Expect-Version: '+PIN+'\r\n'));
    if(id!==undefined)assert(text.includes('\r\nX-TripleBit-Query-ID: '+id+'\r\n'));
    else assert(!text.includes('X-TripleBit-Query-ID'));
    assert.equal(body,QUERY);
  };
  const run=async(reply,expected,{named=false,id,timeoutMs=3000}={})=>{
    current=reply;const before=visits.length;
    const options={version:PIN,...(id===undefined?{}:{queryId:id})};
    const client=reader({timeoutMs});
    const call=named?client.exportNamedQueryTsv(GRAPH,QUERY,options):client.exportDefaultQueryTsv(QUERY,options);
    if(typeof expected==='function'){await assert.rejects(call,expected);await noSpool();}
    else {const result=await call;try{await exact(result,expected);}finally{await result.close();}}
    checkVisit(before,named,id);
  };
  try{
    await noSpool();
    // Split header delimiter, UTF-8 code point, and TSV rows at distinct writes.
    await run(async socket=>{
      const h=Buffer.from(header(DATA.length)+'\r\n','ascii');socket.write(h.subarray(0,h.length-2));
      await delay(5);socket.write(h.subarray(h.length-2));
      const at=DATA.indexOf(Buffer.from('Ω'));socket.write(DATA.subarray(0,at+1));
      await delay(5);socket.write(DATA.subarray(at+1,DATA.length-1));
      await delay(5);socket.end(DATA.subarray(DATA.length-1));
    },DATA,{named:true,id:'read_1'});
    if(!tls) {
      const large=Buffer.from('?v\n'+('"'+ 'x'.repeat(1024)+'"\n').repeat(16400));
      assert(large.length>16*1024*1024);
      await run(frame(large),large,{timeoutMs:15000});
    }
    const h=header(DATA.length), badHeaders=[
      h.replace('123-456','123-457'),h.replace(sha(DATA),'0'.repeat(64)),
      h.replace('Content-Length: '+DATA.length,'Content-Length: 67108865'),
      h.replace('Content-Length: '+DATA.length,'Content-Length: 0'),
      h.replace('Content-Length: '+DATA.length,'Content-Length: 0'+DATA.length),
      h.replace('Content-Length: '+DATA.length,'Content-Length: '+(DATA.length+1)),
      h.replace('Content-Length: '+DATA.length,'Content-Length: '+(DATA.length-1)),
      h+'Content-Length: '+DATA.length+'\r\n',h+'Transfer-Encoding: chunked\r\n',
      h+'Content-Encoding: identity\r\n',h+'Content-Range: bytes 0-1/2\r\n',
      h+'X-TripleBit-Dataset-Version: '+PIN+'\r\n',h+'X-TripleBit-Result-SHA256: '+sha(DATA)+'\r\n',
      h+'X-TripleBit-API-Version: 1\r\n',h+'Cache-Control: no-store\r\n',
      h.replace('Cache-Control: no-store\r\n',''),h.replace('charset=utf-8','charset=ascii'),
      h.replace('X-TripleBit-API-Version: 1','X-TripleBit-API-Version: 2'),
      h.replace('HTTP/1.1 200 OK','HTTP/1.1 200 OK\n'),
      h.replace('Content-Length: '+DATA.length+'\r\n',''),
      h.replace('X-TripleBit-API-Version: 1\r\n',''),
      h.replace('X-TripleBit-Dataset-Version: '+PIN+'\r\n',''),
      h.replace('X-TripleBit-Result-SHA256: '+sha(DATA)+'\r\n',''),
      h.replace('X-TripleBit-Result-SHA256: '+sha(DATA),'X-TripleBit-Result-SHA256: '+sha(DATA).toUpperCase()),
      h.replace('Content-Type: '+MEDIA+'\r\n',''),
      h+'X-Extra: '+'a'.repeat(16384)+'\r\n',
      h.replace('HTTP/1.1 200 OK','HTTP/1.1 307 Redirect')+'Location: http://127.0.0.1:'+trapPort+'/trap\r\n',
    ];
    for(const invalid of badHeaders)await run(frame(DATA,invalid),safe);
    for(const invalid of [Buffer.from([0xc0,0xaf]),Buffer.from('v\n<urn:s>\n'),Buffer.from('?v\t?v\n'),
      Buffer.from('?v\t?w\n<urn:s>\n'),Buffer.from('?v\n<urn:s>'),Buffer.from('?v\n<urn:s>\r\n')])
      await run(frame(invalid),failure('response_format',200));
    // Same-buffer garbage, valid second response and a later extra write.
    await run(Buffer.concat([frame(),Buffer.from('junk')]),failure('response_format',200));
    await run(Buffer.concat([frame(),frame()]),failure('response_format',200));
    await run(async socket=>{socket.write(frame());await delay(10);socket.end('x');},failure('response_format',200));
    await run(Buffer.concat([Buffer.from('HTTP/1.1 100 Continue\r\n\r\n'),frame()]),safe);
    await run(frame(DATA.subarray(0,3),h),failure('response_format',200));
    // A complete declared frame without service EOF is not a verified result.
    await run(socket=>socket.write(frame()),failure('timeout',200),{timeoutMs:tls?1000:500});
    await run(socket=>socket.write(frame(DATA.subarray(0,1),h)),failure('timeout',200),{timeoutMs:tls?1000:500});
    const problem=Buffer.from(JSON.stringify({code:'stale_dataset',message:'private-peer-message '+token}));
    const errorHeader='HTTP/1.1 409 Conflict\r\nX-TripleBit-API-Version: 1\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nContent-Length: '+problem.length+'\r\n';
    await run(frame(problem,errorHeader),failure('stale_dataset',409));
    await run(frame(problem,errorHeader.replace('Content-Length: '+problem.length,'Content-Length: 8193')),failure('response_too_large',409));
    const invalid=Buffer.from('{"code":"stale_dataset","code":"stale_dataset","message":"x"}');
    await run(frame(invalid,errorHeader.replace('Content-Length: '+problem.length,'Content-Length: '+invalid.length)),failure('response_format',409));
    const busy=Buffer.from('{"code":"busy","message":"service queue is full"}');
    const busyHeader='HTTP/1.1 503 Busy\r\nX-TripleBit-API-Version: 1\r\nContent-Type: application/json\r\nRetry-After: 1\r\nContent-Length: '+busy.length+'\r\n';
    await run(frame(busy,busyHeader),failure('busy',503));
    await run(frame(busy,busyHeader.replace('Retry-After: 1\r\n','')),failure('response_format',503));
    const unknown=Buffer.from('{"code":"private-peer-message","message":"x"}');
    await run(frame(unknown,errorHeader.replace('Content-Length: '+problem.length,'Content-Length: '+unknown.length)),failure('response_format',409));
    const before=visits.length, beforeConnections=connections;
    for(const graph of ['', 'relative','urn:','urn:x%2','urn:x\u0086','urn:x\u009f','urn: x','urn:\ud800','urn:'+'x'.repeat(2048)])
      await assert.rejects(reader().exportNamedQueryTsv(graph,QUERY,{version:PIN}),TypeError);
    for(const query of ['', '\ud800','京'.repeat(22000)])await assert.rejects(reader().exportDefaultQueryTsv(query,{version:PIN}),TypeError);
    for(const opts of [{},{version:1},{version:PIN+'\n'},{version:PIN,queryId:'bad\n'},
      {version:PIN,queryId:'bad\r'},{version:PIN,signal:{}},{version:PIN,path:'/tmp/not-allowed'}])
      await assert.rejects(reader().exportDefaultQueryTsv(QUERY,opts),TypeError);
    const pre=new AbortController();pre.abort('private-peer-message '+token);
    await assert.rejects(reader().exportDefaultQueryTsv(QUERY,{version:PIN,signal:pre.signal}),failure('cancelled'));
    assert.equal(visits.length,before);assert.equal(connections,beforeConnections);

    // Wait until staged data is actually present, then abort while the peer is
    // still holding the connection; no promise result or spool may escape.
    current=socket=>socket.write(frame(DATA.subarray(0,1),h));
    const ctr=new AbortController(), n=visits.length;
    const pending=reader({timeoutMs:5000}).exportDefaultQueryTsv(QUERY,{version:PIN,signal:ctr.signal});
    let completed=false;pending.then(()=>{completed=true;},()=>{completed=true;});
    const until=Date.now()+2000;
    const staged=async()=>{
      const names=await spoolNames();
      if(names.length!==1)return false;
      try{return (await lstat(join(tmpdir(),names[0],'result.tsv'))).size===1;}
      catch(error){if(error.code==='ENOENT')return false;throw error;}
    };
    while(!(await staged()) && Date.now()<until)await delay(5);
    try {assert.equal(completed,false);assert(await staged());}
    finally {ctr.abort('private-peer-message '+token);}
    await assert.rejects(pending,failure('cancelled',200));await noSpool();checkVisit(n);

    // Holding the returned reader open cannot leave a file after explicit close.
    current=frame();const result=await reader().exportDefaultQueryTsv(QUERY,{version:PIN});
    const iter=result.openStream()[Symbol.asyncIterator]();const next=iter.next();
    const blocked=assert.rejects(next,failure('result_closed'));await result.close();await blocked;await noSpool();

    // Cleanup errors must be sanitized and retryable, not silently destroy
    // additional data in a directory or expose the private file name.
    current=frame();const retry=await reader().exportDefaultQueryTsv(QUERY,{version:PIN});
    const [ownedDir]=await spoolNames(), marker=join(tmpdir(),ownedDir,'private-peer-message-marker');
    await writeFile(marker,'synthetic',{mode:0o600,flag:'wx'});
    try{await assert.rejects(retry.close(),failure('export_storage'));assert.throws(()=>retry.openStream(),failure('result_closed'));}
    finally{await unlink(marker);await retry.close();}
    await noSpool();

    // Fail closed on a missing temp root, including path redaction.
    if(!tls){
      const old=process.env.TMPDIR, root=tmpdir();process.env.TMPDIR=join(root,'private-peer-message-missing');
      try{current=frame();await assert.rejects(reader().exportDefaultQueryTsv(QUERY,{version:PIN}),
        error=>failure('export_storage',200)(error)&&!inspect(error).includes(root));}
      finally{if(old===undefined)delete process.env.TMPDIR;else process.env.TMPDIR=old;}
      await noSpool();
    }
    assert.deepEqual(peerErrors,[]);assert.equal(connections,visits.length);
    console.log('Node bulk raw wire '+(tls?'TLS':'HTTP')+': '+visits.length+' single dispatches, exact bytes, malformed framing, abort, permissions and cleanup PASS');
  } finally {for(const sock of sockets)sock.destroy();await new Promise(resolve=>peer.close(resolve));}
}

if(mode==='wire'||mode==='wire-tls'){
  await wire(mode==='wire-tls');
}else{
  const tls=caPath!=='-'||mode==='untrusted';
  const ca=caPath==='-'?undefined:await readFile(caPath,'utf8');
  const reader=new TripleBitAuthenticatedReader({port:Number(portText),token,timeoutMs:35000,
    ...(tls?{tls:true,...(ca===undefined?{}:{ca})}:{})});
  const version=pinArg;
  if(mode==='wrong'||mode==='untrusted'){
    await assert.rejects(reader.exportNamedQueryTsv(GRAPH,QUERY,{version}),failure('transport'));await noSpool();
  }else if(mode==='forbidden'||mode==='stale_dataset'){
    await assert.rejects(reader.exportNamedQueryTsv(GRAPH,QUERY,{version}),failure(mode,mode==='forbidden'?403:409));await noSpool();
  }else if(mode==='large'){
    const result=await reader.exportNamedQueryTsv('urn:bulk:report',LARGE_QUERY,{version,queryId:'node-bulk-large'});
    try {
      const expectedBytes=37008007, expectedRows=48000, expectedSha='c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed';
      assert.equal(result.datasetVersion,version); assert.equal(result.byteCount,expectedBytes); assert.equal(result.sha256,expectedSha);
      await privateSpool(expectedBytes);
      const head=Buffer.from('?value\n'), row=Buffer.from('"'+ 'x'.repeat(768)+'"\n');
      let position=0;const digest=createHash('sha256');
      for await(const bytes of result.openStream()){
        digest.update(bytes); assert(bytes.length<=65536);
        for(let i=0;i<bytes.length;i++,position++)
          assert.equal(bytes[i],position<head.length?head[position]:row[(position-head.length)%row.length]);
      }
      assert.equal(position,expectedBytes);assert.equal((position-head.length)/row.length,expectedRows);
      assert.equal(digest.digest('hex'),expectedSha);
      console.log('Node real managed exact bulk rows='+expectedRows+' bytes='+position+' sha256='+expectedSha);
    }finally{await result.close();}
    await noSpool();
  }else{
    for(const [graph,filename] of [[null,'default'],[GRAPH,'named']]){
      const data=await readFile(join(expectedPath,filename+'.tsv'));
      const result=graph===null?await reader.exportDefaultQueryTsv(QUERY,{version,queryId:'node-default'}):
        await reader.exportNamedQueryTsv(graph,QUERY,{version,queryId:'node-named'});
      try{await exact(result,data,version);}finally{await result.close();}
    }
    for(const client of [new TripleBitReader(),new TripleBitGraphReader({token}),new TripleBitGraphExporter({token}),new TripleBitReceiptMonitor({token})])
      assert.equal(typeof client.exportDefaultQueryTsv,'undefined');
  }
}
