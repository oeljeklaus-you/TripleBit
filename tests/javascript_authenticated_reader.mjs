import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitAuthenticatedReader,TripleBitReader,TripleBitReadError,
        TripleBitOperator,TripleBitGraphReader} from '../sdk/javascript/client.mjs';

const [mode,portText,trapPort]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_READ, operatorToken=process.env.TB_SYNTHETIC_OPERATOR;
const invalid=process.env.TB_SYNTHETIC_INVALID, scoped=process.env.TB_SYNTHETIC_SCOPED;
const port=Number(portText);
const issue=(code,status)=>e=>e instanceof TripleBitReadError &&
  (code===undefined||e.code===code)&&(status===undefined||e.status===status)&&
  !e.message.includes('private-peer-message')&&!e.message.includes(token);
const scope={defaultGraphUris:['urn:alpha','https://example.invalid/café?q=a+b&keep=%2B#片'],
             namedGraphUris:['urn:beta']};
const ask='ASK { ?s <urn:label> ?o }';
const select='SELECT ?s ?label ?missing WHERE { ?s <urn:label> ?label OPTIONAL { ?s <urn:missing> ?missing }} ORDER BY ?s';
const construct='CONSTRUCT { ?s <urn:copy> ?o } WHERE { ?s <urn:label> ?o }';
const boolean='{"head":{},"boolean":true}';
const table={head:{vars:['s','label','missing']},results:{bindings:[
  {s:{type:'uri',value:'urn:a'},label:{type:'literal',value:'轴Ω','xml:lang':'zh'}}
]}};
const graph='<urn:a> <urn:copy> "轴Ω"@zh .\n';
const resultsMedia='application/sparql-results+json';

if(mode==='fake') {
  let response;
  const visits=[];
  const server=createServer((req,res)=>{
    const chunks=[];
    req.on('data',c=>chunks.push(c));
    req.on('end',()=>{
      visits.push([req.method,req.url,req.headers,Buffer.concat(chunks)]);
      if(response.drop) return req.socket.destroy();
      if(response.slow) return;
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 '+response.status+' Test','Connection: close',...response.headers,'',''
      ].join('\r\n')),response.body]));
    });
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const config={port:server.address().port,token};
  const reader=new TripleBitAuthenticatedReader(config);
  async function run(method,query,raw,result,{status=200,dataset,options,headers,drop=false,slow=false,
                                             client=reader}={}) {
    const media={select:resultsMedia,ask:resultsMedia,graph:'application/n-triples',explain:'text/plain'}[method];
    const body=typeof raw==='string'||raw instanceof Uint8Array?Buffer.from(raw):Buffer.from(JSON.stringify(raw));
    response={status,headers:headers??['X-TripleBit-API-Version: 1',
      'Content-Type: '+(status===200?media:'application/json'),'Content-Length: '+body.length],body,drop,slow};
    const count=visits.length;
    const pending=method==='explain'?client.explain(query):client[method](query,dataset,options);
    if(typeof result==='function') await assert.rejects(pending,result); else assert.deepEqual(await pending,result);
    assert.equal(visits.length,count+1);
    const [verb,route,h,payload]=visits.at(-1);
    assert.equal(verb,'POST');
    assert.equal(route,method==='explain'?'/v1/explain':'/v1/sparql');
    assert.equal(h.authorization,'Bearer '+token);
    assert.equal(h['x-triplebit-query-id'],options?.queryId);
    assert.equal(h['x-triplebit-write-id'],undefined);
    assert.equal(h.accept,media);
    assert.equal(h['content-type'],dataset===undefined?'application/sparql-query; charset=utf-8':
      'application/x-www-form-urlencoded; charset=utf-8');
    if(dataset===undefined)assert.deepEqual(payload,Buffer.from(query));
    else assert.deepEqual([...new URLSearchParams(payload.toString())],[
      ...dataset.defaultGraphUris.map(iri=>['default-graph-uri',iri]),
      ...dataset.namedGraphUris.map(iri=>['named-graph-uri',iri]),['query',query]
    ]);
  }
  try {
    await run('ask',ask,boolean,true);
    await run('select',select,table,{variables:table.head.vars,bindings:table.results.bindings},
      {dataset:scope,options:{queryId:'auth-query-1'}});
    await run('graph',construct,graph,graph,{dataset:scope,options:{queryId:'auth-query-2'}});
    await run('graph',construct,'','');
    await run('explain',select,'query_executed=false\n','query_executed=false\n');
    for(const raw of ['{"head":{},"boolean":true,"boole\\u0061n":false}',
      '{"head":{"vars":["s","s"]},"results":{"bindings":[]}}','{"head":{},"boolean":"true"}',
      '{"head":{},"boolean":true,"results":{}}','not JSON','',new Uint8Array([0xff])])
      await run('ask',ask,raw,issue('response_format',200));
    await run('select',select,'{"head":{"vars":["s"]},"results":{"bindings":[{"s":{"type":"uri","value":"urn:a","v\\u0061lue":"urn:b"}}]}}',
      issue('response_format',200));
    for(const [status,code] of [[400,'invalid_sparql'],[400,'unregistered_dataset_graph'],[401,'unauthenticated'],
      [403,'forbidden'],[406,'not_acceptable'],[409,'duplicate_query'],[409,'query_cancelled'],
      [413,'result_too_large'],[503,'busy'],[504,'timeout']])
      await run('ask',ask,{code,message:'private-peer-message '+token},issue(code,status),{status});
    const baseHeaders=['X-TripleBit-API-Version: 1','Content-Type: '+resultsMedia];
    await run('ask',ask,boolean,issue('response_too_large',200),{headers:[...baseHeaders,'Content-Length: 1048577']});
    await run('ask',ask,boolean,issue('response_format',200),{headers:baseHeaders});
    await run('ask',ask,boolean,issue('response_format',200),{headers:[...baseHeaders,
      'Content-Length: '+Buffer.byteLength(boolean),'Content-Type: '+resultsMedia]});
    await run('ask',ask,boolean,issue('version_mismatch',200),{headers:[...baseHeaders,
      'Content-Length: '+Buffer.byteLength(boolean),'X-TripleBit-API-Version: 1']});
    await run('ask',ask,boolean,issue(),{headers:[...baseHeaders,'Content-Length: 100']});
    await run('ask',ask,'',issue('http_status',307),{status:307,headers:[
      'X-TripleBit-API-Version: 1','Content-Length: 0','Location: http://127.0.0.1:'+trapPort+'/trap']});
    await run('ask',ask,'',issue(),{drop:true});
    await run('ask',ask,'',issue('timeout'),{slow:true,client:new TripleBitAuthenticatedReader({...config,timeoutMs:500})});
    const count=visits.length;
    for(const opts of [undefined,null,{port,token:''},{port,token:token+'\n'},{port,token,host:'external.invalid'},{port,token,baseUrl:'https://external.invalid'}])
      assert.throws(()=>new TripleBitAuthenticatedReader(opts),TypeError);
    for(const q of ['',null,'\ud800','轴'.repeat(22000)])
      await assert.rejects(reader.ask(q),e=>e instanceof TypeError||e instanceof RangeError);
    for(const d of [{},{defaultGraphUris:[]},{namedGraphUris:['relative']},{namedGraphUris:['urn:x\n']},{defaultGraphUris:['urn:alpha'],other:true}])
      await assert.rejects(reader.select(select,d),e=>e instanceof TypeError||e instanceof RangeError);
    for(const opts of [null,{},{queryId:'x/y'},{queryId:'a'.repeat(65)},{queryId:'x',extra:1}])
      await assert.rejects(reader.graph(construct,undefined,opts),TypeError);
    await assert.rejects(reader.ask(ask,scope,{queryId:'x'},'extra'),TypeError);
    await assert.rejects(reader.explain(select,scope),TypeError);
    assert.equal(visits.length,count);
    for(const m of ['update','updateRecorded','createGraph','appendBoundGraph','cancelQuery','listQueries','request','exportBoundGraph'])
      assert.equal(reader[m],undefined);
  }finally{
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
  console.log('Node authenticated reader: strict bearer confinement, exact query/form and bounded decoded results');
}else if(mode==='live'){
  const reader=new TripleBitAuthenticatedReader({port,token});
  const bad=new TripleBitAuthenticatedReader({port,token:invalid});
  const anonymous=new TripleBitReader({port});
  const alpha={defaultGraphUris:['urn:alpha']};
  const query='SELECT ?s ?label ?missing WHERE { ?s <urn:label> ?label OPTIONAL { ?s <urn:missing> ?missing }} ORDER BY ?s';
  assert.equal(await reader.ask(ask),true);
  assert.equal(await reader.ask('ASK { <urn:a> <urn:label> ?o }'),false);
  assert.equal(await reader.ask('ASK { <urn:a> <urn:label> ?o }',alpha,{queryId:'auth-id-A'}),true);
  const rows=await reader.select(query,scope,{queryId:'auth-id-B'});
  assert.deepEqual(rows,{variables:['s','label','missing'],bindings:[
    {s:{type:'uri',value:'urn:a'},label:{type:'literal',value:'alpha-secret 轴Ω','xml:lang':'zh'}},
    {s:{type:'uri',value:'urn:e'},label:{type:'literal',value:'encoded'}}
  ]});
  const copied=await reader.graph('CONSTRUCT { ?s <urn:copy> ?o } FROM <urn:beta> WHERE { ?s <urn:label> ?o }',
    alpha,{queryId:'auth-id-C'});
  assert.equal(copied,'<urn:a> <urn:copy> "alpha-secret 轴Ω"@zh .\n');
  const plan=await reader.explain(query);
  assert(plan.includes('query_executed=false'));
  assert.equal(await reader.graph('DESCRIBE <urn:b>',{defaultGraphUris:['urn:beta']}),
    '<urn:b> <urn:label> "beta-secret" .\n');
  await assert.rejects(reader.graph('INSERT DATA { <urn:unexpected> <urn:p> <urn:o> }'),issue('invalid_sparql',400));
  await assert.rejects(reader.select('ASK {}'),issue('response_format'));
  await assert.rejects(reader.ask(ask,{defaultGraphUris:['urn:missing']}),issue('unregistered_dataset_graph',400));
  for(const f of [r=>r.ask(ask),r=>r.select(query),r=>r.graph(construct),r=>r.explain(query)])
    await assert.rejects(f(bad),issue('unauthenticated',401));
  await assert.rejects(anonymous.ask(ask),issue('http_status',401));
  console.log(JSON.stringify({rows,copied,plan}));
}else if(mode==='scoped'){
  const reader=new TripleBitAuthenticatedReader({port,token:scoped});
  for(const f of [r=>r.ask(ask),r=>r.select(select),r=>r.graph(construct),r=>r.explain(select),r=>r.getGraph(),r=>r.listGraphs()])
    await assert.rejects(f(reader),issue('forbidden',403));
  const fixed=new TripleBitGraphReader({port,token:scoped});
  assert.equal(await fixed.ask(ask),true);
  assert.equal(await fixed.ask('ASK { <urn:b> <urn:label> ?o }'),false);
  console.log('Scoped credential cannot access broad reader routes');
}else if(mode==='cancel'){
  const reader=new TripleBitAuthenticatedReader({port,token,timeoutMs:20000});
  const operator=new TripleBitOperator({port,token:operatorToken});
  const slow='SELECT ?s ?t ?u WHERE { ?s <urn:p> ?x . ?t <urn:p> ?y . ?u <urn:p> ?z }';
  const pending=reader.select(slow,undefined,{queryId:'node-auth-long'});
  const cancelled=assert.rejects(pending,issue('query_cancelled',409));
  for(let i=0;;i++){
    if((await operator.listQueries()).some(q=>q.id==='node-auth-long'&&q.state==='running'))break;
    assert(i<500);await new Promise(resolve=>setTimeout(resolve,10));
  }
  await assert.rejects(reader.ask('ASK {}',undefined,{queryId:'node-auth-long'}),issue('duplicate_query',409));
  await operator.cancelQuery('node-auth-long');
  await cancelled;
  assert.equal(await reader.ask('ASK {}',undefined,{queryId:'node-auth-long'}),true);
  assert.deepEqual(await operator.listQueries(),[]);
  console.log('Authenticated SELECT cancellation and duplicate ID checked against native service');
}else throw Error('Unknown mode');
