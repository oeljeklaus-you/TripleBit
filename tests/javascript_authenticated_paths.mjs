import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitAuthenticatedReader,TripleBitGraphReader,TripleBitReadError} from '../sdk/javascript/client.mjs';

const [mode,url,iri,version,blank,trapPort]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_READ, invalid=process.env.TB_SYNTHETIC_INVALID, scoped=process.env.TB_SYNTHETIC_SCOPED;
const port=Number(new URL(url).port);
const options={graph:iri,predicates:['urn:step']};
const issue=(code,status)=>e=>e instanceof TripleBitReadError&&e.status===status&&e.code===code&&
  !e.message.includes('private-peer-message')&&!e.message.includes(token);
if(mode==='live'){
  const reader=new TripleBitAuthenticatedReader({port,token});
  const route=await reader.shortestPath('urn:start','urn:goal',options);
  assert.equal(route.version,version);
  assert.equal(route.status,'found');
  assert.deepEqual(route.edges,[
    {graph:'<'+iri+'>',subject:'<urn:start>',predicate:'<urn:step>',object:blank,neighbor:blank,direction:'out'},
    {graph:'<'+iri+'>',subject:blank,predicate:'<urn:step>',object:'<urn:goal>',neighbor:'<urn:goal>',direction:'out'}
  ]);
  const neighborhood=await reader.neighborhood('urn:start',{...options,version});
  assert.equal(neighborhood.version,version);
  assert.deepEqual(neighborhood.edges,route.edges.map((edge,i)=>({...edge,hop:i+1})));
  assert.deepEqual((await reader.shortestPath(blank,'urn:goal',{...options,version})).edges,route.edges.slice(1));
  const reversed=await reader.shortestPath('urn:goal','urn:start',{...options,direction:'in',version});
  assert.equal(reversed.status,'found');
  assert.equal(reversed.edges[1].neighbor,'<urn:start>');
  const crossing=await reader.shortestPath('urn:start','urn:hook',{allGraphs:true,predicates:['urn:step'],direction:'both'});
  assert.deepEqual(crossing.edges.map(edge=>[edge.graph,edge.direction]),[['<'+iri+'>','out'],['<urn:other>','in']]);
  assert.equal((await reader.shortestPath('urn:start','urn:hook',options)).status,'unreachable');
  assert.equal((await reader.shortestPath('urn:start','urn:goal',{...options,maxHops:1})).status,'hop_limit');
  assert.equal((await reader.shortestPath('urn:start','urn:goal',{...options,maxEdges:1})).status,'edge_limit');
  await assert.rejects(reader.shortestPath('urn:start','urn:goal',{graph:'urn:missing'}),issue('graph_not_found',404));
  const bad=new TripleBitAuthenticatedReader({port,token:invalid});
  await assert.rejects(bad.shortestPath('urn:start','urn:goal',options),issue('unauthenticated',401));
  await assert.rejects(bad.neighborhood('urn:start',options),issue('unauthenticated',401));
  console.log(JSON.stringify({route,neighborhood}));
}else if(mode==='stale'){
  const reader=new TripleBitAuthenticatedReader({port,token});
  await assert.rejects(reader.shortestPath(blank,'urn:goal',{...options,version}),issue('stale_dataset',409));
  await assert.rejects(reader.neighborhood(blank,{...options,version}),issue('stale_dataset',409));
  const fresh=await reader.shortestPath('urn:start','urn:goal',options);
  assert.notEqual(fresh.version,version);assert.equal(fresh.status,'found');
}else if(mode==='scoped'){
  const reader=new TripleBitAuthenticatedReader({port,token:scoped});
  await assert.rejects(reader.shortestPath('urn:start','urn:goal',options),issue('forbidden',403));
  await assert.rejects(reader.neighborhood('urn:start',options),issue('forbidden',403));
  assert.equal(await new TripleBitGraphReader({port,token:scoped}).ask('ASK { <urn:start> <urn:step> ?o }'),true);
}else if(mode==='fake'){
  let reply;
  const seen=[];
  const server=createServer((req,res)=>{
    req.on('end',()=>{
      seen.push([req.method,req.url,req.headers.authorization]);
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 '+reply.status+' Test','Connection: close',...reply.headers,'',''
      ].join('\r\n')),reply.body]));
    });
    req.resume();
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const reader=new TripleBitAuthenticatedReader({port:server.address().port,token});
  const edge={graph:'<'+iri+'>',subject:'<urn:start>',predicate:'<urn:step>',object:'<urn:goal>',
    neighbor:'<urn:goal>',direction:'out'};
  const found={version:'1-2',examined_edges:1,status:'found',edges:[edge]};
  const nearby={version:'1-2',examined_edges:1,root:'<urn:start>',truncated:false,edges:[{...edge,hop:1}]};
  async function run(method,raw,result,{status=200,headers,opts={...options,version:'1-2'}}={}){
    const body=typeof raw==='string'?Buffer.from(raw):Buffer.from(JSON.stringify(raw));
    reply={status,headers:headers??['X-TripleBit-API-Version: 1','Content-Type: application/json','Content-Length: '+body.length],body};
    const before=seen.length;
    const call=method==='shortestPath'?reader.shortestPath('urn:start','urn:goal',opts):reader.neighborhood('urn:start',opts);
    if(typeof result==='function')await assert.rejects(call,result);else assert.deepEqual(await call,result);
    assert.equal(seen.length,before+1);
    const [verb,path,bearer]=seen.at(-1),parsed=new URL(path,'http://127.0.0.1');
    assert.equal(bearer,'Bearer '+token);assert.equal(verb,'GET');
    assert.equal(parsed.pathname,method==='shortestPath'?'/v1/shortest-path':'/v1/neighborhood');
    assert.equal(parsed.searchParams.get('graph'),'<'+iri+'>');
    assert.equal(parsed.searchParams.get('version'),'1-2');
    assert.equal(parsed.searchParams.get('predicate'),'<urn:step>');
  }
  try{
    await run('shortestPath',found,{source:'<urn:start>',target:'<urn:goal>',status:'found',version:'1-2',examinedEdges:1,edges:[edge]});
    await run('neighborhood',nearby,{root:'<urn:start>',version:'1-2',examinedEdges:1,truncated:false,edges:[{...edge,hop:1}]});
    for(const [method,valid] of [['shortestPath',found],['neighborhood',nearby]]){
      await run(method,{...valid,version:'3-4'},issue('response_format',200));
      await run(method,{...valid,edges:[{...valid.edges[0],graph:'<urn:outside>'}]},issue('response_format',200));
      await run(method,{...valid,edges:[{...valid.edges[0],predicate:'<urn:wrong>'}]},issue('response_format',200));
      await run(method,JSON.stringify(valid).replace('"version":"1-2"','"version":"1-2","ver\\u0073ion":"3-4"'),issue('response_format',200));
      for(const [status,code] of [[400,'exploration_parameters'],[401,'unauthenticated'],[403,'forbidden'],[404,'graph_not_found'],[409,'stale_dataset'],[503,'busy']])
        await run(method,{code,message:'private-peer-message '+token},issue(code,status),{status});
      await run(method,'',issue('http_status',307),{status:307,headers:['X-TripleBit-API-Version: 1','Content-Length: 0',
        'Location: http://127.0.0.1:'+trapPort+'/secret']});
    }
    const before=seen.length;
    for(const bad of [{graph:iri,allGraphs:true},{version:'1-2\n'},{maxHops:65},{predicates:['urn:p','urn:p']},{token:'not-an-option'}])
      await assert.rejects(reader.shortestPath('urn:start','urn:goal',bad),e=>e instanceof TypeError||e instanceof RangeError);
    await assert.rejects(reader.shortestPath('_:old','urn:goal'),TypeError);
    await assert.rejects(reader.neighborhood('_:old'),TypeError);
    assert.equal(seen.length,before);
  }finally{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
  console.log('Authenticated Node traversal: exact typed witnesses, stale/auth refusal and no redirect');
}else throw Error('Unknown mode');
