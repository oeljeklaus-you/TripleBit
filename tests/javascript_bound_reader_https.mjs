import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createServer} from 'node:https';
import {inspect} from 'node:util';
import {TripleBitGraphReader,TripleBitReadError} from '../sdk/javascript/client.mjs';

const [mode,portText,caPath,keyPath,trapPort]=process.argv.slice(2);
const token=process.env.TB_BOUND_READ;
const options={port:Number(portText),token,timeoutMs:5000,
  ...(mode==='plain'?{}:{tls:true,...(caPath==='-'?{}:{ca:readFileSync(caPath,'utf8')})})};
const read=extra=>new TripleBitGraphReader({...options,...extra});
const isError=(code,status)=>e=>e instanceof TripleBitReadError&&e.code===code&&e.status===status&&
  !inspect(e).includes(token)&&!inspect(e).includes('private-peer-message');
const safeFailure=e=>e instanceof TripleBitReadError&&['transport','timeout','response_format'].includes(e.code)&&
  !inspect(e).includes(token);
const select='SELECT ?s ?label ?missing WHERE { ?s <urn:label> ?label OPTIONAL { ?s <urn:missing> ?missing } } ORDER BY ?s';
const ask='ASK { <urn:part> <urn:label> ?o }';
const tsv='?s\t?label\t?missing\n<urn:part>\t"révision 中文"@fr\t\n';
if(mode==='plain'){
  const graph=read();
  console.log(JSON.stringify({data:await graph.selectTsv(select),ask:await graph.ask(ask)}));
}else if(mode==='live'){
  const graph=read();
  assert.equal(typeof graph.graph,'undefined');assert.equal(typeof graph.update,'undefined');
  assert.equal(typeof graph.listGraphs,'undefined');assert.equal(typeof graph.personalizedRank,'undefined');
  assert(!inspect(graph).includes(token));
  const data=await graph.selectTsv(select);
  assert.equal(data,tsv);
  assert.equal(await graph.selectTsv('SELECT ?s WHERE { ?s <urn:missing> ?o }'),'?s\n');
  assert.equal(await graph.ask(ask),true);
  assert.equal(await graph.ask('ASK { <urn:private> <urn:label> ?o }'),false);
  assert.equal(await graph.ask('ASK { GRAPH <urn:alpha> { ?s ?p ?o } }'),false);
  await assert.rejects(graph.ask('ASK FROM <urn:beta> { ?s ?p ?o }'),isError('scoped_query',400));
  await assert.rejects(graph.ask('INSERT DATA { <urn:bad> <urn:p> <urn:o> }'),isError('scoped_query',400));
  await assert.rejects(graph.ask(select),isError('response_format',200));
  await assert.rejects(graph.selectTsv(ask),isError('response_format',200));
  await assert.rejects(read({token:process.env.TB_BOUND_INVALID}).ask(ask),isError('unauthenticated',401));
  console.log(JSON.stringify({data,ask:await graph.ask(ask)}));
}else if(mode==='scope-deny'){
  await assert.rejects(read().ask(ask),isError('forbidden',403));
}else if(mode==='broad-deny'){
  await assert.rejects(read().ask(ask),isError('not_found',404));
}else if(mode==='wrong'||mode==='untrusted'){
  await assert.rejects(read().ask(ask),isError('transport',null));
}else if(mode==='wire'){
  let reply; const visits=[];
  const peer=createServer({cert:readFileSync(caPath),key:readFileSync(keyPath)},(req,res)=>{
    const chunks=[];req.on('data',v=>chunks.push(v));req.on('end',()=>{
      visits.push({method:req.method,path:req.url,auth:req.headers.authorization,
        accept:req.headers.accept,type:req.headers['content-type'],body:Buffer.concat(chunks).toString('utf8')});
      if(reply===null){req.socket.destroy();return;}
      if(reply==='hang')return;
      req.socket.end(reply);
    });
  });
  await new Promise(resolve=>peer.listen(0,'127.0.0.1',resolve));
  const fixed=read({port:peer.address().port});
  const ASK='application/sparql-results+json', TSV='text/tab-separated-values';
  function wire(status,body,media,extra=[],omit=[]){
    const bytes=Buffer.isBuffer(body)?body:Buffer.from(body);
    const headers=['X-TripleBit-API-Version: 1','Cache-Control: no-store','Connection: close',
      'Content-Type: '+media,'Content-Length: '+bytes.length];
    return Buffer.concat([Buffer.from(['HTTP/1.1 '+status+' Test',
      ...headers.filter(h=>!omit.some(k=>h.startsWith(k+':'))),...extra,'',''].join('\r\n')),bytes]);
  }
  async function run(spec,method,expected,{graph=fixed,query=method==='ask'?ask:select}={}){
    reply=spec;const count=visits.length;
    if(typeof expected==='function')await assert.rejects(graph[method](query),expected);
    else assert.equal(await graph[method](query),expected);
    assert.equal(visits.length,count+1);
    assert.deepEqual(visits.at(-1),{method:'POST',path:'/v1/query-graph',auth:'Bearer '+token,
      accept:method==='ask'?ASK:TSV,type:'application/sparql-query; charset=utf-8',body:query});
  }
  try{
    const good='{"head":{},"boolean":true}';
    await run(wire(200,good,ASK+'; charset=utf-8'),'ask',true);
    await run(wire(200,tsv,TSV+'; charset=utf-8'),'selectTsv',tsv);
    for(const bad of ['{"head":{},"boolean":false,"boolean":true}','{"head":{},"boolean":1}',
      '{"head":{},"results":{},"boolean":true}','{"head":{','null'])
      await run(wire(200,bad,ASK),'ask',isError('response_format',200));
    for(const response of [
      wire(200,good,ASK,[],['Cache-Control']),
      wire(200,good,ASK,['Cache-Control: no-store']),
      wire(200,good,ASK,['Content-Type: '+ASK]),
      wire(200,good,ASK,['Content-Encoding: gzip']),
      wire(200,good,ASK+'; charset=iso-8859-1'),
      wire(200,good,TSV),wire(200,good,ASK,['Transfer-Encoding: chunked'],['Content-Length']),
      wire(200,good,ASK,['Content-Length: 1048577'],['Content-Length']),
      wire(200,Buffer.from([0xff]),ASK),
    ])await run(response,'ask',e=>e instanceof TripleBitReadError&&['response_format','response_too_large'].includes(e.code));
    await run(wire(200,tsv,ASK),'selectTsv',isError('response_format',200));
    await run(wire(200,'',TSV),'selectTsv',isError('response_format',200));
    for(const [status,code] of [[400,'scoped_query'],[401,'unauthenticated'],[403,'forbidden'],
                               [404,'not_found'],[413,'result_too_large'],[503,'graph_unavailable'],[504,'timeout']])
      await run(wire(status,JSON.stringify({code,message:'private-peer-message '+token}),'application/json'),'ask',isError(code,status));
    await run(wire(503,'{"code":"busy","message":"queue full"}','application/json',[],['Cache-Control']),
      'ask',isError('busy',503));
    await run(wire(503,'{"code":"graph_unavailable","message":"bad"}','application/json',[],['Cache-Control']),
      'ask',isError('response_format',503));
    await run(wire(307,'','application/json',['Location: http://127.0.0.1:'+trapPort+'/credential-trap']),
      'ask',isError('http_status',307));
    await run(null,'ask',safeFailure);
    await run('hang','ask',e=>e instanceof TripleBitReadError&&e.code==='timeout',
      {graph:read({port:peer.address().port,timeoutMs:200})});
    const count=visits.length;
    for(const bad of ['', 'x'.repeat(65537), '\ud800', 5])
      await assert.rejects(fixed.ask(bad),e=>e instanceof TypeError||e instanceof RangeError);
    await assert.rejects(fixed.ask(ask,{defaultGraphUris:['urn:other']}),TypeError);
    for(const bad of [{tls:false,ca:'pem'},{host:'external.invalid'},{rejectUnauthorized:false},
                      {tls:true,token:undefined},{ca:15}])assert.throws(()=>read({...bad}),TypeError);
    assert.equal(visits.length,count);
  }finally{peer.closeAllConnections();await new Promise(resolve=>peer.close(resolve));}
  console.log('Node v4 verified HTTPS: exact one-shot wire, strict ASK/TSV framing, refusal, timeout, no redirect');
}
