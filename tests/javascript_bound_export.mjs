import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {createServer as createTlsServer} from 'node:https';
import {readFileSync} from 'node:fs';
import {inspect} from 'node:util';
import {TripleBitGraphExporter, TripleBitReadError, TripleBitGraphReader, TripleBitReader,
  TripleBitBoundGraphWriter, TripleBitGraphWriter} from '../sdk/javascript/client.mjs';

const [mode, portText, trapPort, caPath, keyPath] = process.argv.slice(2);
const tls=caPath!==undefined;
const tlsOptions=tls?{tls:true,...(caPath==='-'?{}:{ca:readFileSync(caPath,'utf8')})}:{};
const token = process.env.TB_SYNTHETIC_EXPORT_ALPHA;
const turtle = '<urn:a> <urn:p> "Ω" .\n';
const errorIs = (code, status) => err => err instanceof TripleBitReadError &&
  (code === undefined || err.code === code) && (status === undefined || err.status === status) &&
  !inspect(err).includes(token) && !inspect(err).includes(turtle);
if (mode === 'fake') {
  const seen = [];
  let response;
  const handler = (req,res) => {
    const chunks = [];
    req.on('data',chunk=>chunks.push(chunk));
    req.on('end',()=>{
      seen.push([req.method,req.url,req.headers.authorization,req.headers.accept,Buffer.concat(chunks).length]);
      if(response.drop) return req.socket.destroy();
      if(response.slow) return;
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 '+response.status+' Test','Connection: close',...response.headers,'',''
      ].join('\r\n')),response.body]));
    });
  };
  const server=tls?createTlsServer({cert:readFileSync(caPath),key:readFileSync(keyPath)},handler):createServer(handler);
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const config={port:server.address().port,token,...tlsOptions};
  const client=new TripleBitGraphExporter(config);
  const run=async (data, expected, {status=200,headers,drop=false,slow=false,exporter=client,cache=true}={})=>{
    const body=typeof data==='string'||data instanceof Uint8Array?Buffer.from(data):Buffer.from(JSON.stringify(data));
    response={status,headers:headers??['X-TripleBit-API-Version: 1',
      'Content-Type: '+(status===200?'text/turtle; charset=utf-8':'application/json'),
      'Content-Length: '+body.length],body,drop,slow};
    if(tls && cache) response.headers=[...response.headers,'Cache-Control: no-store'];
    const before=seen.length;
    const promise=exporter.exportBoundGraph();
    if(typeof expected==='function') await assert.rejects(promise,expected);
    else assert.equal(await promise,expected);
    assert.equal(seen.length,before+1);
    assert.deepEqual(seen.at(-1),['GET','/v1/export-graph','Bearer '+token,'text/turtle',0]);
  };
  try {
    await run(turtle,turtle);
    await run('','');
    await run('\ufeff'+turtle,'\ufeff'+turtle);
    await run('x'.repeat(1024*1024),'x'.repeat(1024*1024));
    await run(new Uint8Array([255]),errorIs('response_format',200));
    const headers=['X-TripleBit-API-Version: 1','Content-Type: text/turtle','Content-Length: '+Buffer.byteLength(turtle)];
    for(const extra of ['Content-Encoding: gzip','Location: urn:elsewhere','Content-Type: text/turtle'])
      await run(turtle,errorIs('response_format',200),{headers:[...headers,extra]});
    await run(turtle,errorIs('version_mismatch',200),{headers:[...headers,'X-TripleBit-API-Version: 1']});
    await run(turtle,errorIs('version_mismatch',200),{headers:headers.slice(1)});
    await run(turtle,errorIs('response_format',200),{headers:headers.filter(h=>!h.startsWith('Content-Length'))});
    await run(turtle,errorIs('response_format',200),{headers:headers.map(h=>h.replace('text/turtle','application/json'))});
    await run(turtle,errorIs('response_too_large',200),{headers:[...headers.slice(0,2),'Content-Length: 1048577']});
    await run(turtle,errorIs(),{headers:[...headers.slice(0,2),'Content-Length: 100']});
    await run('',errorIs('http_status',307),{status:307,
      headers:['X-TripleBit-API-Version: 1','Content-Length: 0','Location: http://127.0.0.1:'+trapPort+'/sink']});
    await run('',errorIs('http_status',204),{status:204});
    await run('',errorIs(),{drop:true});
    await run('',errorIs('timeout'),{slow:true,exporter:new TripleBitGraphExporter({...config,timeoutMs:1000})});
    for(const [status,code] of [[401,'unauthenticated'],[403,'forbidden'],[403,'host'],[403,'origin'],
      [404,'not_found'],[413,'result_too_large'],[503,'graph_unavailable'],[503,'busy'],
      [503,'audit_unavailable'],[504,'timeout']])
      await run({code,message:token+turtle},errorIs(code,status),{status});
    await run({code:'wrong',message:token},errorIs('http_status',503),{status:503});
    await run('{"code":"graph_unavailable","co\\u0064e":"busy","message":"x"}',
      errorIs('response_format',503),{status:503});
    await run({code:'graph_unavailable',message:token,extra:1},errorIs('response_format',503),{status:503});
    await run({code:'graph_unavailable',message:token,write_outcome:'unknown'},errorIs('response_format',503),{status:503});
    if(tls){
      await run(turtle,errorIs('response_format',200),{cache:false});
      await run(turtle,errorIs('response_format',200),{headers:[...headers,'Cache-Control: no-store']});
      await run(turtle,errorIs('response_format',200),{headers:headers.map(h=>h.replace('text/turtle','text/turtle; charset=latin1'))});
      await run({code:'busy',message:token},errorIs('busy',503),{status:503,cache:false});
      await run({code:'graph_unavailable',message:token},errorIs('response_format',503),{status:503,cache:false});
      assert.throws(()=>new TripleBitGraphExporter({...config,rejectUnauthorized:false}),TypeError);
      assert.throws(()=>new TripleBitGraphExporter({...config,tls:false}),TypeError);
      assert(!inspect(client).includes(token));
    }
    await run('x'.repeat(8193),errorIs('response_too_large',503),{status:503});
    const prior=seen.length;
    for(const invalid of [{port:config.port},{...config,token:'bad'},{...config,graph:'urn:b'},{...config,host:'example.com'}])
      assert.throws(()=>new TripleBitGraphExporter(invalid),TypeError);
    await assert.rejects(client.exportBoundGraph('urn:b'),TypeError);
    await assert.rejects(client.exportBoundGraph({graph:'urn:b'}),TypeError);
    assert.equal(seen.length,prior);
    for(const klass of [TripleBitReader,TripleBitGraphReader,TripleBitBoundGraphWriter,TripleBitGraphWriter])
      assert.equal(klass.prototype.exportBoundGraph,undefined);
    for(const name of ['getGraph','listGraphs','select','ask','update','createGraph','appendBoundGraph'])
      assert.equal(TripleBitGraphExporter.prototype[name],undefined);
  } finally {
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
  console.log('Node graph exporter: malformed framing, typed sanitized denials and fixed GET contract passed');
} else if(mode==='live') {
  const port=Number(portText);
  const make=key=>new TripleBitGraphExporter({port,...tlsOptions,token:process.env['TB_SYNTHETIC_EXPORT_'+key.toUpperCase()]});
  const a=await make('alpha').exportBoundGraph(), b=await make('beta').exportBoundGraph();
  assert(a.includes('alpha-allowed')&&!a.includes('beta-denied')&&!a.includes('default-denied'));
  assert(b.includes('beta-denied')&&!b.includes('alpha-allowed')&&!b.includes('default-denied'));
  assert.equal(await make('empty').exportBoundGraph(),'');
  for(const [key,status,code] of [['missing',503,'graph_unavailable'],['large',413,'result_too_large'],['invalid',401,'unauthenticated']])
    await assert.rejects(make(key).exportBoundGraph(),errorIs(code,status));
  console.log(JSON.stringify({alpha:a,beta:b}));
} else if(mode==='wrong'||mode==='untrusted'){
  await assert.rejects(new TripleBitGraphExporter({port:Number(portText),token,...tlsOptions}).exportBoundGraph(),errorIs('transport',null));
} else if(mode==='role-deny'||mode==='broad-deny'){
  await assert.rejects(new TripleBitGraphExporter({port:Number(portText),token,...tlsOptions}).exportBoundGraph(),
    mode==='role-deny'?errorIs('forbidden',403):errorIs('not_found',404));
} else throw new Error('Unknown mode');
