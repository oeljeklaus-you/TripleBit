import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {createServer as createTlsServer} from 'node:https';
import {readFileSync} from 'node:fs';
import {inspect} from 'node:util';
import {TripleBitAuthenticatedReader,TripleBitReader,TripleBitReadError,TripleBitOperator} from '../sdk/javascript/client.mjs';
const [mode,portText,version,caPath,keyPath,trapPort]=process.argv.slice(2), port=Number(portText);
const tls=caPath!==undefined;
const address={port,timeoutMs:6000,...(tls?{tls:true,...(caPath==='-'?{}:{ca:readFileSync(caPath,'utf8')})}:{})};
const token=process.env.TB_RANK_READ;
const options={predicates:['urn:q','urn:p'],maxHops:1,iterations:1};
const request=(reader,extra={})=>reader.personalizedRank('urn:A',{...options,...extra});
const issue=(code,status)=>e=>e instanceof TripleBitReadError&&e.status===status&&e.code===code&&!inspect(e).includes(token);
const reader=new TripleBitAuthenticatedReader({...address,token});
assert.equal(typeof TripleBitReader.prototype.personalizedRank,'undefined');
if(mode==='live'){
  const actual=await request(reader), named=await request(reader,{graph:'urn:named',version:actual.version});
  assert.equal(actual.status,'complete'); assert.equal(actual.version,version);
  assert.deepEqual(actual.ranks.map(n=>n.iri),['<urn:B>','<urn:A>','<urn:C>']);
  actual.ranks.forEach((n,i)=>assert.ok(Math.abs(n.score-[.425,.3625,.2125][i])<1e-12));
  assert.ok(Object.isFrozen(actual)&&Object.isFrozen(actual.ranks)&&Object.isFrozen(actual.ranks[0]));
  assert.deepEqual(await request(reader,{version}),actual);
  assert.equal(named.graph,'<urn:named>');
  for(const [extra,status] of [[{maxEdges:4},'edge_limit'],[{maxNodes:2},'node_limit']]){
    const capped=await request(reader,extra);
    assert.equal(capped.status,status);assert.deepEqual(capped.ranks,[]);assert.equal(capped.totalMass,0);
  }
  for(const key of ['WRITE','RECEIPT_MONITOR','INVALID']){
    const denied=new TripleBitAuthenticatedReader({...address,token:process.env['TB_RANK_'+key]});
    await assert.rejects(request(denied),issue(key==='INVALID'?'unauthenticated':'forbidden',key==='INVALID'?401:403));
  }
  const op=new TripleBitAuthenticatedReader({...address,token:process.env.TB_RANK_OPERATOR});
  assert.deepEqual(await request(op),actual);
  console.log(JSON.stringify({actual,named}));
}else if(mode==='scoped'){
  await assert.rejects(request(new TripleBitAuthenticatedReader({...address,token:process.env.TB_RANK_SCOPED})),issue('forbidden',403));
}else if(mode==='disabled'){
  await assert.rejects(request(reader),issue('not_found',404));
}else if(mode==='stale'){
  await assert.rejects(request(reader,{version}),issue('stale_dataset',409));
  const fresh=await request(reader); assert.notEqual(fresh.version,version);assert.equal(fresh.discoveredNodes,4);
}else if(mode==='untrusted'||mode==='wrong'){
  await assert.rejects(request(reader),issue('transport',null));
  assert(!inspect(reader).includes(token));
}else if(mode==='control'){
  const operator=new TripleBitOperator({...address,token:process.env.TB_RANK_OPERATOR});
  const pending=request(reader,{queryId:'rank-tls-live'}).then(
    ()=>{throw new Error('blocked native rank unexpectedly completed');},
    error=>error);
  const deadline=Date.now()+3000;
  while(!(await operator.listQueries()).some(q=>q.id==='rank-tls-live'&&q.state==='running')){
    assert(Date.now()<deadline,'native rank process never entered running');
    await new Promise(resolve=>setTimeout(resolve,20));
  }
  await assert.rejects(request(reader,{queryId:'rank-tls-live'}),issue('duplicate_query',409));
  await operator.cancelQuery('rank-tls-live');
  assert(issue('query_cancelled',409)(await pending));
  assert.deepEqual(await operator.listQueries(),[]);
}else if(mode==='fake'){
  let reply, seen=[];
  const handler=(req,res)=>{
    req.on('end',()=>{
      seen.push([req.method,req.url,req.headers.authorization,req.headers['x-triplebit-query-id']]);
      if(reply===null){req.socket.destroy();return;}
      req.socket.end(Buffer.concat([Buffer.from(['HTTP/1.1 '+reply.status+' Test','Connection: close',...reply.headers,'',''].join('\r\n')),reply.body]));
    });req.resume();
  };
  const server=tls?createTlsServer({cert:readFileSync(caPath),key:readFileSync(keyPath)},handler):createServer(handler);
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const local=new TripleBitAuthenticatedReader({...address,port:server.address().port,token});
  const valid={status:'complete',seed:'<urn:A>',graph:null,predicates:['<urn:p>','<urn:q>'],
    max_hops:1,max_nodes:512,max_edges:1000,top_k:20,requested_iterations:1,damping:.85,
    examined_edges:5,transition_edges:4,discovered_nodes:3,expanded_nodes:1,iterations:1,total_mass:1,
    ranks:[{iri:'<urn:B>',hop:1,score:.425},{iri:'<urn:A>',hop:0,score:.3625},{iri:'<urn:C>',hop:1,score:.2125}],version:'1-2'};
  async function run(raw,error,{status=200,headers,extra={version:'1-2',queryId:'rank-test'}}={}){
    const body=Buffer.from(typeof raw==='string'?raw:JSON.stringify(raw));
    reply={status,headers:headers??['X-TripleBit-API-Version: 1','Content-Type: application/json','Content-Length: '+body.length,'Cache-Control: no-store'],body};
    const before=seen.length;
    if(error)await assert.rejects(request(local,extra),error);else assert.equal((await request(local,extra)).status,'complete');
    assert.equal(seen.length,before+1);
    const [verb,path,auth,id]=seen.at(-1),parsed=new URL(path,'http://127.0.0.1');
    assert.equal(verb,'GET');assert.equal(auth,'Bearer '+token);assert.equal(id,extra.queryId);
    assert.equal(parsed.pathname,'/v1/personalized-rank');assert.deepEqual(parsed.searchParams.getAll('predicate'),['<urn:p>','<urn:q>']);
    assert.equal(parsed.searchParams.get('version'),'1-2');
  }
  try{
    await run(valid);
    for(const bad of [{...valid,version:'2-3'},{...valid,graph:'<urn:outside>'},{...valid,status:'edge_limit'},
      {...valid,ranks:[valid.ranks[0],valid.ranks[0],valid.ranks[2]]},{...valid,ranks:valid.ranks.slice().reverse()},
      {...valid,total_mass:.5},{...valid,expanded_nodes:2},{...valid,ranks:[{iri:'<bad\\escape>',hop:1,score:.425},...valid.ranks.slice(1)]},
      JSON.stringify(valid).replace('"max_hops":1','"max_hops":1.0'),JSON.stringify(valid).replace('"version":"1-2"','"version":"1-2","ver\\u0073ion":"2-3"')])
      await run(bad,issue('response_format',200));
    const body=JSON.stringify(valid);
    await run(body,issue('response_format',200),{headers:['X-TripleBit-API-Version: 1','Content-Type: application/json','Content-Length: '+Buffer.byteLength(body)]});
    for(const [status,code] of [[400,'rank_parameters'],[401,'unauthenticated'],[403,'forbidden'],[409,'stale_dataset'],
                              [409,'duplicate_query'],[409,'query_cancelled'],[503,'busy'],[504,'timeout']])
      await run({code,message:token},issue(code,status),{status});
    const before=seen.length;
    for(const bad of [{predicates:[]},{predicates:['urn:p','<urn:p>']},{maxNodes:1025},{maxEdges:1001},
      {iterations:33},{topK:33},{maxHops:9},{allGraphs:true},{graph:'DEFAULT'},{version:'1-2\n'},{queryId:'abc\n'},
      {predicates:Array.from({length:8},(_,i)=>'urn:'+i+'x'.repeat(1800))}])
      await assert.rejects(request(local,bad),e=>e instanceof TypeError||e instanceof RangeError);
    assert.equal(seen.length,before);
    if(tls){
      await run('',issue('http_status',307),{status:307,headers:['X-TripleBit-API-Version: 1','Content-Length: 0',
        'Location: http://127.0.0.1:'+trapPort+'/rank-token-trap']});
      const visits=seen.length;
      reply=null;
      await assert.rejects(request(local),issue('transport',null));
      assert.equal(seen.length,visits+1); // no retry after TLS lost reply
    }
  }finally{server.closeAllConnections(); await new Promise(resolve=>server.close(resolve));}
  console.log('Node rank: strict fake-peer framing, scope/version, refusal and parameter guards');
}
