import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitReader, TripleBitOperator, TripleBitReadError, TripleBitGraphReader,
  TripleBitGraphExporter, TripleBitReceiptReader, TripleBitBoundGraphWriter}
  from '../sdk/javascript/client.mjs';

const [mode, portText, authPortText] = process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_EXPLAIN_TOKEN;
const source='SELECT ?o WHERE { <urn:a> <urn:label> ?o }';
const plan='query_executed=false\nstrategy=Ω\n';
const issue=(code,status)=>error=>error instanceof TripleBitReadError &&
  (code===undefined||error.code===code) && (status===undefined||error.status===status) &&
  !error.message.includes(token) && !error.message.includes(source);

if(mode==='fake') {
  let response;
  const seen=[];
  const server=createServer((req,res)=>{
    const chunks=[];
    req.on('data',part=>chunks.push(part));
    req.on('end',()=>{
      seen.push([req.method,req.url,req.headers.authorization,req.headers.accept,req.headers['content-type'],Buffer.concat(chunks)]);
      if(response.drop) return req.socket.destroy();
      if(response.slow) return;
      req.socket.end(Buffer.concat([Buffer.from([
        'HTTP/1.1 '+response.status+' Test','Connection: close',...response.headers,'',''
      ].join('\r\n')),response.body]));
    });
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const config={port:server.address().port};
  const reader=new TripleBitReader(config), operator=new TripleBitOperator({...config,token});
  const run=async(raw,result,{status=200,headers,drop=false,slow=false,client=reader,authenticated=false}={})=>{
    const body=typeof raw==='string'||raw instanceof Uint8Array?Buffer.from(raw):Buffer.from(JSON.stringify(raw));
    response={status,headers:headers??['X-TripleBit-API-Version: 1',
      'Content-Type: '+(status===200?'text/plain; charset=utf-8':'application/json'),
      'Content-Length: '+body.length],body,drop,slow};
    const before=seen.length,p=client.explain(source);
    if(typeof result==='function') await assert.rejects(p,result); else assert.equal(await p,result);
    assert.equal(seen.length,before+1);
    assert.deepEqual(seen.at(-1),['POST','/v1/explain',authenticated?'Bearer '+token:undefined,
      'text/plain','application/sparql-query; charset=utf-8',Buffer.from(source)]);
  };
  try {
    await run(plan,plan);
    await run(plan,plan,{client:operator,authenticated:true});
    await run('x'.repeat(1048576),'x'.repeat(1048576));
    await run('\ufeff'+plan,'\ufeff'+plan);
    await run('',issue('response_format',200));
    await run(new Uint8Array([255]),issue('response_format',200));
    const good=['X-TripleBit-API-Version: 1','Content-Type: text/plain','Content-Length: '+Buffer.byteLength(plan)];
    for(const extra of ['Content-Encoding: gzip','Location: urn:x','Content-Type: text/plain'])
      await run(plan,issue('response_format',200),{headers:[...good,extra]});
    await run(plan,issue('version_mismatch',200),{headers:[...good,'X-TripleBit-API-Version: 1']});
    await run(plan,issue('version_mismatch',200),{headers:good.slice(1)});
    await run(plan,issue('response_format',200),{headers:good.slice(0,2)});
    await run(plan,issue('response_format',200),{headers:good.map(h=>h.replace('text/plain','text/turtle'))});
    await run(plan,issue('response_too_large',200),{headers:[...good.slice(0,2),'Content-Length: 1048577']});
    await run(plan,issue(),{headers:[...good.slice(0,2),'Content-Length: 100']});
    await run('',issue('http_status',307),{status:307,headers:[
      'X-TripleBit-API-Version: 1','Content-Length: 0','Location: http://127.0.0.1:'+authPortText+'/trap']});
    await run('',issue('http_status',204),{status:204});
    await run('',issue(),{drop:true});
    await run('',issue('timeout'),{slow:true,client:new TripleBitReader({...config,timeoutMs:1000})});
    for(const [status,code] of [[400,'invalid_sparql'],[400,'encoding'],[401,'unauthenticated'],
      [403,'forbidden'],[404,'not_found'],[411,'length_required'],[413,'request_too_large'],
      [413,'result_too_large'],[415,'content_type'],[422,'memory_budget'],[500,'engine_error'],
      [503,'busy'],[503,'audit_unavailable'],[504,'timeout']]) {
      await run({code,message:token+source},issue(code,status),{status,client:operator,authenticated:true});
    }
    await run({code:'wrong',message:token},issue('http_status',503),{status:503});
    await run('{"code":"invalid_sparql","co\\u0064e":"encoding","message":"x"}',issue('response_format',400),{status:400});
    await run({code:'invalid_sparql',message:token,extra:1},issue('response_format',400),{status:400});
    await run({code:'invalid_sparql',message:token,write_outcome:'unknown'},issue('response_format',400),{status:400});
    await run('x'.repeat(8193),issue('response_too_large',400),{status:400});
    const before=seen.length;
    for(const invalid of ['',null,new Uint8Array(), '\ud800', '轴'.repeat(350000)]) {
      await assert.rejects(reader.explain(invalid),err=>err instanceof RangeError||err instanceof TypeError);
      await assert.rejects(operator.explain(invalid),err=>err instanceof RangeError||err instanceof TypeError);
    }
    await assert.rejects(reader.explain(source,{graph:'urn:other'}),TypeError);
    assert.equal(seen.length,before);
    for(const cls of [TripleBitGraphReader,TripleBitGraphExporter,TripleBitReceiptReader,TripleBitBoundGraphWriter])
      assert.equal(cls.prototype.explain,undefined);
  } finally {
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
  console.log('Node query plan strict framing, sanitized failures and fixed single POST passed');
} else if(mode==='live') {
  const reader=new TripleBitReader({port:Number(portText)});
  const operator=new TripleBitOperator({port:Number(authPortText),token});
  const estimated=await reader.explain(source);
  assert(estimated.includes('query_executed=false')&&estimated.includes('<urn:label>'));
  assert(!estimated.includes('never-return-query-value'));
  assert.equal(await operator.explain(source),estimated);
  await assert.rejects(reader.explain('INSERT DATA { <urn:x> <urn:p> <urn:y> }'),issue('invalid_sparql',400));
  await assert.rejects(operator.explain('SELECT nonsense'),issue('invalid_sparql',400));
  await assert.rejects(new TripleBitReader({port:Number(authPortText)}).explain(source),issue('unauthenticated',401));
  console.log(JSON.stringify({plan:estimated}));
} else throw new Error('Unknown mode');
