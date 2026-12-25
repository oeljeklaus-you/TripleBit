import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitAuthenticatedReader, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [mode,portText,trapPort,version]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_READ, invalid=process.env.TB_SYNTHETIC_INVALID;
const iri='https://example.invalid/café?q=a+b&keep=%2B#片';
const rdf='<urn:e> <urn:label> "encoded 轴Ω" .\n';
const page={version:'1-2',graphs:[null,'urn:a'],next_offset:2};
const first={version:'1-2',graphs:[null,'urn:a'],nextCursor:{version:'1-2',offset:2}};
const issue=(code,status)=>e=>e instanceof TripleBitReadError &&
  (code===undefined||e.code===code)&&(status===undefined||e.status===status)&&
  !e.message.includes(token)&&!e.message.includes('private-peer-message');

if(mode==='fake'){
  let reply;
  const visits=[];
  const server=createServer((req,res)=>{
    const chunks=[];
    req.on('data',c=>chunks.push(c));
    req.on('end',()=>{
      visits.push([req.method,req.url,req.headers,Buffer.concat(chunks)]);
      if(reply.drop)return req.socket.destroy();
      if(reply.slow)return;
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 '+reply.status+' Test','Connection: close',...reply.headers,'',''
      ].join('\r\n')),reply.body]));
    });
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const config={port:server.address().port,token};
  const reader=new TripleBitAuthenticatedReader(config);
  async function run(method,args,expectedPath,raw,result,{status=200,headers,drop=false,slow=false,client=reader}={}){
    const body=typeof raw==='string'||raw instanceof Uint8Array?Buffer.from(raw):Buffer.from(JSON.stringify(raw));
    const media=method==='getGraph'?'application/n-triples':'application/json';
    const pinned=method==='getGraph'?args[1]?.version:undefined;
    reply={status,headers:headers??['X-TripleBit-API-Version: 1','Content-Type: '+(status===200?media:'application/json'),
      'Content-Length: '+body.length,...(pinned&&status===200?['X-TripleBit-Dataset-Version: '+pinned]:[])],body,drop,slow};
    const count=visits.length,p=client[method](...args);
    if(typeof result==='function')await assert.rejects(p,result);else assert.deepEqual(await p,result);
    assert.equal(visits.length,count+1);
    const [verb,path,h,bodySent]=visits.at(-1);
    assert.equal(verb,'GET');
    assert.equal(path,expectedPath);
    assert.equal(h.authorization,'Bearer '+token);
    assert.equal(h.accept,media);
    assert.equal(h['x-triplebit-expect-version'],pinned);
    assert.equal(h['x-triplebit-write-id'],undefined);
    assert.equal(bodySent.length,0);
  }
  try{
    await run('listGraphs',[{limit:2}],'/v1/graphs?limit=2',page,first);
    const continuation={version:'1-2',graphs:[iri],next_offset:null};
    const cursor={limit:2,cursor:first.nextCursor};
    const route='/v1/graphs?limit=2&version=1-2&offset=2';
    await run('listGraphs',[cursor],route,continuation,{version:'1-2',graphs:[iri],nextCursor:null});
    await run('listGraphs',[cursor],route,{...continuation,version:'9-9'},issue('response_format',200));
    await run('listGraphs',[cursor],route,{...continuation,next_offset:4},issue('response_format',200));
    for(const bad of [{...page,graphs:['urn:a','urn:b']},{...page,graphs:[null,null]},
      {...page,next_offset:3},{...page,extra:true}, {...page,graphs:[null,'relative']},
      '{"version":"1-2","ver\\u0073ion":"3-4","graphs":[null,"urn:a"],"next_offset":2}',
      '{"version":"1-2","graphs":[null,"urn:a"],"next_offset":9007199254740993}'])
      await run('listGraphs',[{limit:2}],'/v1/graphs?limit=2',bad,issue('response_format',200));
    const graphPath='/v1/data?'+new URLSearchParams({graph:iri});
    const pin=[iri,{version:'1-2'}];
    const good=['X-TripleBit-API-Version: 1','Content-Type: application/n-triples','Content-Length: '+Buffer.byteLength(rdf)];
    await run('getGraph',[], '/v1/data?default',rdf,rdf);
    await run('getGraph',pin,graphPath,rdf,rdf);
    await run('getGraph',pin,graphPath,'','');
    await run('getGraph',pin,graphPath,rdf,issue('response_format',200),{headers:good});
    await run('getGraph',pin,graphPath,rdf,issue('response_format',200),{headers:[...good,'X-TripleBit-Dataset-Version: 3-4']});
    await run('getGraph',pin,graphPath,rdf,issue('response_format',200),{headers:[...good,
      'X-TripleBit-Dataset-Version: 1-2','X-TripleBit-Dataset-Version: 1-2']});
    await run('getGraph',pin,graphPath,new Uint8Array([0xff]),issue('response_format',200));
    await run('getGraph',pin,graphPath,rdf,issue('response_too_large',200),{headers:[...good.slice(0,2),
      'X-TripleBit-Dataset-Version: 1-2','Content-Length: 1048577']});
    for(const [status,code] of [[401,'unauthenticated'],[403,'forbidden'],[404,'graph_not_found'],[409,'stale_dataset'],[413,'result_too_large']])
      await run('getGraph',pin,graphPath,{code,message:'private-peer-message '+token},issue(code,status),{status});
    for(const [status,code] of [[401,'unauthenticated'],[403,'forbidden'],[409,'stale_dataset']])
      await run('listGraphs',[cursor],route,{code,message:'private-peer-message '+token},issue(code,status),{status});
    await run('listGraphs',[cursor],route,{code:'unknown',message:token},issue('http_status',409),{status:409});
    await run('listGraphs',[cursor],route,'',issue('http_status',307),{status:307,headers:[
      'X-TripleBit-API-Version: 1','Content-Length: 0','Location: http://127.0.0.1:'+trapPort+'/trap']});
    await run('getGraph',pin,graphPath,'',issue(),{drop:true});
    await run('getGraph',pin,graphPath,'',issue('timeout'),{slow:true,client:new TripleBitAuthenticatedReader({...config,timeoutMs:500})});
    const count=visits.length;
    for(const invalidGraph of ['',123,'relative','<urn:a>','urn:a\n','urn:a\ud800','urn:'+ '轴'.repeat(700)])
      await assert.rejects(reader.getGraph(invalidGraph),TypeError);
    for(const opts of [null,{version:0},{version:'1-2\n'},{version:'1-2',url:'http://bad'}])
      await assert.rejects(reader.getGraph(iri,opts),TypeError);
    for(const opts of [null,{limit:0},{limit:101},{cursor:{version:'1-2'}},{cursor:{offset:0,version:'1-2'}},
      {cursor:{offset:Number.MAX_SAFE_INTEGER+1,version:'1-2'}},{cursor:{offset:1,version:'1-2\n'}}])
      await assert.rejects(reader.listGraphs(opts),e=>e instanceof TypeError||e instanceof RangeError);
    await assert.rejects(reader.getGraph(iri,{},'extra'),TypeError);
    await assert.rejects(reader.listGraphs({},'extra'),TypeError);
    assert.equal(visits.length,count);
  }finally{
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
  console.log('Node authenticated catalog: strict pagination/framing, exact version header, no fallback');
}else if(mode==='live'){
  const reader=new TripleBitAuthenticatedReader({port:Number(portText),token});
  const bad=new TripleBitAuthenticatedReader({port:Number(portText),token:invalid});
  const first=await reader.listGraphs({limit:1});
  assert.deepEqual(first.graphs,[null]);
  assert.equal(first.nextCursor.version,first.version);
  assert.equal(first.nextCursor.offset,1);
  const all=[...first.graphs];let cursor=first.nextCursor;
  while(cursor){
    const page=await reader.listGraphs({limit:1,cursor});
    assert.equal(page.version,first.version);
    all.push(...page.graphs);cursor=page.nextCursor;
  }
  assert.deepEqual(new Set(all),new Set([null,iri,'urn:a','urn:empty']));
  assert.equal(await reader.getGraph(iri),rdf);
  const results={version:first.version,graphs:all,default:await reader.getGraph(null,{version:first.version}),
    encoded:await reader.getGraph(iri,{version:first.version}),empty:await reader.getGraph('urn:empty',{version:first.version})};
  assert.equal(results.default,'<urn:default> <urn:label> "secret-default" .\n');
  assert.equal(results.encoded,rdf);
  assert.equal(results.empty,'');
  await assert.rejects(reader.getGraph('urn:missing',{version:first.version}),issue('graph_not_found',404));
  await assert.rejects(bad.getGraph(iri),issue('unauthenticated',401));
  await assert.rejects(bad.listGraphs(),issue('unauthenticated',401));
  console.log(JSON.stringify(results));
}else if(mode==='stale'){
  const reader=new TripleBitAuthenticatedReader({port:Number(portText),token});
  await assert.rejects(reader.listGraphs({limit:1,cursor:{version,offset:1}}),issue('stale_dataset',409));
  await assert.rejects(reader.getGraph(iri,{version}),issue('stale_dataset',409));
  await assert.rejects(reader.getGraph(null,{version}),issue('stale_dataset',409));
  const fresh=await reader.listGraphs();
  assert.notEqual(fresh.version,version);
  assert(fresh.graphs.includes('urn:new'));
  assert.equal(await reader.getGraph(iri,{version:fresh.version}),'<urn:e> <urn:label> "new value" .\n');
  console.log('Native changed catalog rejected old page cursor and graph pin; exact new version read');
}else throw Error('Unknown mode');
