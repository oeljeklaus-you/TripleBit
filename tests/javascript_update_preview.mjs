import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [port, version, stale, iri, state] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_OPERATOR;
const readToken = process.env.TB_SYNTHETIC_READ;
const operator = new TripleBitOperator({port:Number(port),token});
const errorCode=(code,status)=>e=>e instanceof TripleBitReadError&&e.code===code&&e.status===status;
const add='INSERT DATA { GRAPH <urn:preview> { <urn:extra> <urn:p> <urn:o> } }';
const scope={version,dataGraph:'DEFAULT',shapesGraph:'urn:rules'};
if(state==='timeout'){
  await assert.rejects(operator.previewUpdate(add,{version}),errorCode('timeout',504));
}else{
  const expected={status:'preview',version,stagedInserted:1n,stagedDeleted:0n,
    registeredGraphs:['urn:preview'],removedGraphs:[],shaclConforms:null};
  const plain=await operator.previewUpdate(add,{version});
  assert.deepEqual(plain,expected);
  assert.ok(Object.isFrozen(plain)&&Object.isFrozen(plain.registeredGraphs));
  assert.deepEqual(await operator.previewUpdate(add,{...scope,dataGraph:iri}),{...expected,shaclConforms:true});
  const rejected=await operator.previewUpdate(add,scope);
  assert.deepEqual(rejected,{status:'rejected',version,shaclConforms:false,report:{
    conforms:false,version,dataGraph:null,shapesGraph:'urn:rules',results:[
      {shape:'<urn:property>',focus:'<urn:focus>',path:'<urn:required>',constraint:'minCount',count:0n,bound:1n}]}});
  assert.ok(Object.isFrozen(rejected.report.results));
  await assert.rejects(operator.previewUpdate(add,{version:stale}),errorCode('stale_dataset',409));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:readToken}).previewUpdate(add,{version}),errorCode('forbidden',403));
  for(const invalid of [{version:'bad'}, {version,dataGraph:'DEFAULT'}, {version,shapesGraph:'urn:rules'},
    {version,dataGraph:'urn:rules',shapesGraph:'urn:rules'}, {version,unknown:true}])
    await assert.rejects(operator.previewUpdate(add,invalid),TypeError);

  const good='{"status":"preview","version":"1-2","staged_inserted":18446744073709551615,"staged_deleted":0,"registered_graphs":["urn:g"],"removed_graphs":[],"shacl_conforms":true}';
  const no='{"status":"rejected","version":"1-2","shacl_conforms":false,"data_graph":null,"shapes_graph":"urn:rules","results":[{"shape":"<urn:s>","focus":"<urn:f>","path":null,"constraint":"minCount","count":0,"bound":1}]}';
  let response=good,status=200;
  const fixture=createServer((req,res)=>{
    assert.equal(req.method,'POST');
    assert.equal(req.url,'/v1/maintenance/update-preview?version=1-2&data=DEFAULT&shapes=urn%3Arules');
    assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers['content-type'],'application/sparql-update; charset=utf-8');
    let chunks=[];req.on('data',chunk=>chunks.push(chunk));req.on('end',()=>{
      assert.equal(Buffer.concat(chunks).toString(),add);
      res.writeHead(status,{'Content-Type':'application/json','X-TripleBit-API-Version':'1'});res.end(response);
    });
  });
  await new Promise(resolve=>fixture.listen(0,'127.0.0.1',resolve));
  try{
    const client=new TripleBitOperator({port:fixture.address().port,token});
    const probe=()=>client.previewUpdate(add,{...scope,version:'1-2'});
    assert.equal((await probe()).stagedInserted,18446744073709551615n);
    response=no;assert.equal((await probe()).report.results[0].count,0n);
    for(const malformed of [good.replace('18446744073709551615','18446744073709551616'),
       good.replace('"staged_deleted":0','"staged_deleted":true'),
       good.replace('"staged_deleted":0','"staged_deleted":0,"staged_deleted":0'),
       good.replace('"removed_graphs":[]','"removed_graphs":["urn:g"]'),
       good.replace('"version":"1-2"','"version":"2-3"'),
       no.replace('"shapes_graph":"urn:rules"','"shapes_graph":"urn:bad"'),
       no.replace('"data_graph":null','"data_graph":"urn:other"'),
       no.replace('"shacl_conforms":false','"shacl_conforms":true'),
       no.replace('"status":"rejected"','"status":"rejected","staged_inserted":0')]){
      response=malformed;await assert.rejects(probe(),errorCode('response_format',200));
    }
    for(const [http,code] of [[400,'invalid_sparql'],[409,'stale_dataset'],[413,'request_too_large'],[422,'memory_budget'],[504,'timeout']]){
      status=http;response=JSON.stringify({code,message:token});
      await assert.rejects(probe(),e=>errorCode(code,http)(e)&&!e.message.includes(token));
    }
  }finally{await new Promise(resolve=>fixture.close(resolve));}
}
console.log('Node operator preview: typed success/rejection, exact scope, deadlines, refusal errors and uint64');
