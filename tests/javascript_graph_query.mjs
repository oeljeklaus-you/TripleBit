import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {
  TripleBitReader, TripleBitReadError, TripleBitGraphReader, TripleBitGraphExporter,
  TripleBitReceiptReader, TripleBitBoundGraphWriter, TripleBitOperator
} from '../sdk/javascript/client.mjs';

const [mode, portText, otherPortText] = process.argv.slice(2);
const construct = 'CONSTRUCT { ?s <urn:copy> ?o } WHERE { ?s <urn:label> ?o }';
const encoded = 'https://example.invalid/café?q=a+b&keep=%2B#片';
const direct = 'CONSTRUCT { <urn:a> <urn:p> "Ω" } WHERE {}';
const document = '<urn:a> <urn:p> "Ω" .\n';
const queryId = 'graph-fixture-A';
const scope = {defaultGraphUris:['urn:alpha',encoded],namedGraphUris:['urn:beta']};
const issue = (code,status) => e => e instanceof TripleBitReadError && (code===undefined||e.code===code) &&
  (status===undefined||e.status===status) && !e.message.includes('private-peer-message') && !e.message.includes(direct);

if (mode==='fake') {
  let response;
  const seen=[];
  const server=createServer((req,res)=>{
    const chunks=[];
    req.on('data',part=>chunks.push(part));
    req.on('end',()=>{
      seen.push([req.method,req.url,req.headers.accept,req.headers['content-type'],
        req.headers['x-triplebit-query-id'],req.headers.authorization,req.headers['x-triplebit-write-id'],Buffer.concat(chunks)]);
      if(response.drop) return req.socket.destroy();
      if(response.slow) return;
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 '+response.status+' Test','Connection: close',...response.headers,'',''
      ].join('\r\n')),response.body]));
    });
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const config={port:server.address().port};
  const reader=new TripleBitReader(config);
  const run=async(raw,result,{status=200,headers,drop=false,slow=false,
    client=reader,query=direct,dataset,options}={})=>{
    const body=typeof raw==='string'||raw instanceof Uint8Array?Buffer.from(raw):Buffer.from(JSON.stringify(raw));
    response={status,headers:headers??['X-TripleBit-API-Version: 1',
      'Content-Type: '+(status===200?'application/n-triples; charset=utf-8':'application/json'),
      'Content-Length: '+body.length],body,drop,slow};
    const before=seen.length,p=client.graph(query,dataset,options);
    if(typeof result==='function') await assert.rejects(p,result); else assert.equal(await p,result);
    assert.equal(seen.length,before+1);
    const actual=seen.at(-1);
    assert.deepEqual(actual.slice(0,7),['POST','/v1/sparql','application/n-triples',
      dataset===undefined?'application/sparql-query; charset=utf-8':'application/x-www-form-urlencoded; charset=utf-8',
      options?.queryId,undefined,undefined]);
    if(dataset===undefined) assert.deepEqual(actual[7],Buffer.from(query));
    else {
      const params=new URLSearchParams(actual[7].toString('utf8'));
      assert.deepEqual([...params],[
        ...(dataset.defaultGraphUris??[]).map(iri=>['default-graph-uri',iri]),
        ...(dataset.namedGraphUris??[]).map(iri=>['named-graph-uri',iri]),
        ['query',query]
      ]);
    }
  };
  try {
    await run(document,document);
    await run(document,document,{dataset:scope,options:{queryId}});
    await run('', '', {options:{queryId}});
    await run('\ufeff'+document,'\ufeff'+document);
    const exact='#'+'x'.repeat(1048574)+'\n';
    await run(exact,exact);
    await run(new Uint8Array([255]),issue('response_format',200));
    const good=['X-TripleBit-API-Version: 1','Content-Type: application/n-triples','Content-Length: '+Buffer.byteLength(document)];
    for(const extra of ['Content-Encoding: gzip','Location: urn:x','Content-Type: application/n-triples'])
      await run(document,issue('response_format',200),{headers:[...good,extra]});
    await run(document,issue('version_mismatch',200),{headers:[...good,'X-TripleBit-API-Version: 1']});
    await run(document,issue('version_mismatch',200),{headers:good.slice(1)});
    await run(document,issue('response_format',200),{headers:good.slice(0,2)});
    await run(document,issue('response_format',200),{headers:good.map(h=>h.replace('application/n-triples','application/sparql-results+json'))});
    await run(document,issue('response_too_large',200),{headers:[...good.slice(0,2),'Content-Length: 1048577']});
    await run(document,issue(),{headers:[...good.slice(0,2),'Content-Length: 100']});
    await run('',issue('http_status',307),{status:307,headers:[
      'X-TripleBit-API-Version: 1','Content-Length: 0','Location: http://127.0.0.1:'+otherPortText+'/trap']});
    await run('',issue('http_status',204),{status:204});
    await run('',issue(),{drop:true});
    await run('',issue('timeout'),{slow:true,client:new TripleBitReader({...config,timeoutMs:1000})});
    for(const [status,code] of [[400,'invalid_sparql'],[400,'unregistered_dataset_graph'],
      [400,'unsupported_dataset'],[400,'query_id'],[400,'query_form'],[406,'not_acceptable'],
      [409,'duplicate_query'],[409,'query_cancelled'],[409,'stale_dataset'],[422,'memory_budget'],
      [413,'result_too_large'],[503,'busy'],[504,'timeout'],[401,'unauthenticated'],[403,'forbidden']])
      await run({code,message:'private-peer-message'+direct},issue(code,status),{status,options:{queryId}});
    await run({code:'unknown',message:'private-peer-message'},issue('http_status',409),{status:409});
    await run('{"code":"duplicate_query","co\\u0064e":"query_cancelled","message":"x"}',
      issue('response_format',409),{status:409});
    await run({code:'query_cancelled',message:'x',extra:1},issue('response_format',409),{status:409});
    await run({code:'query_cancelled',message:'x',write_outcome:'unknown'},issue('response_format',409),{status:409});
    await run('x'.repeat(8193),issue('response_too_large',400),{status:400});
    const before=seen.length;
    for(const q of ['',null,new Uint8Array(), '\ud800', '轴'.repeat(22000)])
      await assert.rejects(reader.graph(q),e=>e instanceof TypeError||e instanceof RangeError);
    for(const d of [{},{defaultGraphUris:[]},{defaultGraphUris:['relative']},
      {defaultGraphUris:['urn:foo\n']},{namedGraphUris:['<urn:foo>']},
      {defaultGraphUris:Array(17).fill('urn:a')},{defaultGraphUris:['urn:alpha'],extra:'urn:b'}])
      await assert.rejects(reader.graph(direct,d),e=>e instanceof TypeError||e instanceof RangeError);
    for(const opts of [null,{},{queryId:'x/y'},{queryId:'x'.repeat(65)},{queryId:'valid',other:true}])
      await assert.rejects(reader.graph(direct,undefined,opts),TypeError);
    await assert.rejects(reader.graph(direct,scope,{queryId},'ignored'),TypeError);
    assert.equal(seen.length,before);
    for(const cls of [TripleBitGraphReader,TripleBitGraphExporter,TripleBitReceiptReader,TripleBitBoundGraphWriter])
      assert.equal(cls.prototype.graph,undefined);
  } finally {
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
  console.log('Node graph query: strict read-only single POST, exact scoped selectors and typed wire errors passed');
} else if(mode==='live') {
  const reader=new TripleBitReader({port:Number(portText)});
  const data={};
  data.default=await reader.graph(construct);
  data.alpha=await reader.graph(construct,{defaultGraphUris:['urn:alpha']},{queryId:'alpha-only'});
  data.override=await reader.graph('CONSTRUCT { ?s <urn:copy> ?o } FROM <urn:beta> WHERE { ?s <urn:label> ?o }',
    {defaultGraphUris:['urn:alpha']});
  data.selected=await reader.graph(construct,scope,{queryId:'scoped-view'});
  data.named=await reader.graph('CONSTRUCT { ?s <urn:copy> ?o } WHERE { GRAPH ?g { ?s <urn:label> ?o } }',
    {namedGraphUris:['urn:beta']});
  data.describe=await reader.graph('DESCRIBE <urn:b>',{defaultGraphUris:['urn:beta']});
  data.empty=await reader.graph('CONSTRUCT { ?s <urn:p> ?o } WHERE { ?s <urn:missing> ?o }');
  assert.deepEqual(data,{
    default:'<urn:d> <urn:copy> "default-denied" .\n',
    alpha:'<urn:a> <urn:copy> "alpha-allowed Ω" .\n',
    override:'<urn:a> <urn:copy> "alpha-allowed Ω" .\n',
    selected:'<urn:a> <urn:copy> "alpha-allowed Ω" .\n<urn:e> <urn:copy> "encoded-graph" .\n',
    named:'<urn:b> <urn:copy> "beta-denied 轴" .\n',
    describe:'<urn:b> <urn:label> "beta-denied 轴" .\n',
    empty:'',
  });
  await assert.rejects(reader.graph('ASK {}'),issue('not_acceptable',406));
  await assert.rejects(reader.graph('SELECT * WHERE {}'),issue('not_acceptable',406));
  await assert.rejects(reader.graph('INSERT DATA { <urn:new> <urn:p> <urn:o> }'),issue('invalid_sparql',400));
  await assert.rejects(reader.graph(construct,{defaultGraphUris:['urn:missing']}),issue('unregistered_dataset_graph',400));
  console.log(JSON.stringify(data));
} else if(mode==='cancel') {
  const port=Number(portText), reader=new TripleBitReader({port,timeoutMs:20000}),
    operator=new TripleBitOperator({port,token:'a'.repeat(43)});
  const slow='CONSTRUCT { <urn:r> <urn:p> <urn:o> } WHERE { ?s <urn:p> ?x . ?t <urn:p> ?y . ?u <urn:p> ?z }';
  const running=reader.graph(slow,undefined,{queryId:'node-graph-long'});
  const cancelled=assert.rejects(running,issue('query_cancelled',409));
  for(let tries=0;;tries++){
    if((await operator.listQueries()).some(q=>q.id==='node-graph-long'&&q.state==='running'))break;
    assert(tries<1000); await new Promise(r=>setTimeout(r,10));
  }
  await assert.rejects(reader.graph('CONSTRUCT { <urn:r> <urn:p> <urn:o> } WHERE {}',
    undefined,{queryId:'node-graph-long'}),issue('duplicate_query',409));
  await operator.cancelQuery('node-graph-long');
  await cancelled;
  assert.equal(await reader.graph('CONSTRUCT { <urn:r> <urn:p> <urn:o> } WHERE {}',
    undefined,{queryId:'node-graph-long'}),'<urn:r> <urn:p> <urn:o> .\n');
  assert.deepEqual(await operator.listQueries(),[]);
  console.log('Node graph query: actual registered in-flight query cancelled, duplicate ID rejected and ID reused');
} else throw new Error('Unknown mode');
