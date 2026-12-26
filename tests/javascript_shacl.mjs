import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator, TripleBitReadError} from '../sdk/javascript/client.mjs';

const [port, version, stale, iri, state] = process.argv.slice(2);
const token = process.env.TB_SYNTHETIC_OPERATOR;
const readToken = process.env.TB_SYNTHETIC_READ;
const operator = new TripleBitOperator({port: Number(port), token});
const errorCode = (value, status) => error =>
  error instanceof TripleBitReadError && error.code === value && error.status === status;
const rules = 'urn:rules';
const options = {dataGraph:'DEFAULT',shapesGraph:rules,version};
if (state === 'timeout') {
  await assert.rejects(operator.validateShacl(options), errorCode('timeout',504));
} else {
  const expected = {conforms:false,version,dataGraph:null,shapesGraph:rules,results:[
    {shape:'<urn:property>',focus:'<urn:focus>',path:'<urn:required>',constraint:'minCount',count:0n,bound:1n}]};
  assert.deepEqual(await operator.validateShacl(options), expected);
  const withMessages = await operator.validateShacl({...options, shapesGraph:'urn:messages'});
  assert.deepEqual(withMessages.results[0].messages, ['"Required"@en','"必填"@zh']);
  assert.ok(Object.isFrozen(withMessages.results[0].messages));
  assert.equal(withMessages.results[0].severity, "<http://www.w3.org/ns/shacl#Warning>");
  assert.deepEqual(await operator.validateShacl({dataGraph:iri,shapesGraph:rules}),
    {conforms:true,version,dataGraph:iri,shapesGraph:rules,results:[]});
  const choiceRules = 'urn:disjunction';
  assert.deepEqual(await operator.validateShacl({...options, shapesGraph:choiceRules}),
    {conforms:false,version,dataGraph:null,shapesGraph:choiceRules,results:[
      {shape:'<urn:choiceRule>',focus:'<urn:focus>',path:'<urn:choice>',constraint:'or',
       value:'"7"^^<http://www.w3.org/2001/XMLSchema#integer>',expected:'<urn:choiceList>'}]});
  assert.deepEqual(await operator.validateShacl({dataGraph:iri,shapesGraph:choiceRules,version}),
    {conforms:true,version,dataGraph:iri,shapesGraph:choiceRules,results:[]});
  const logical = 'urn:logical';
  assert.deepEqual(await operator.validateShacl({...options,shapesGraph:logical}),
    {conforms:false,version,dataGraph:null,shapesGraph:logical,results:[
      {shape:'<urn:choiceRule>',focus:'<urn:focus>',path:'<urn:choice>',constraint:'and',
       value:'"7"^^<http://www.w3.org/2001/XMLSchema#integer>',expected:'<urn:choiceList>'}]});
  assert.deepEqual(await operator.validateShacl({dataGraph:iri,shapesGraph:logical,version}),
    {conforms:false,version,dataGraph:iri,shapesGraph:logical,results:[
      {shape:'<urn:choiceRule>',focus:'<urn:focus>',path:'<urn:choice>',constraint:'xone',
       value:'"yes"',expected:'<urn:choiceList>'}]});
  await assert.rejects(operator.validateShacl({...options,shapesGraph:logical,version:stale}),errorCode('stale_dataset',409));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:readToken}).validateShacl({...options,shapesGraph:logical}),errorCode('forbidden',403));
  const negation = 'urn:negation';
  assert.deepEqual(await operator.validateShacl({...options,shapesGraph:negation}),
    {conforms:true,version,dataGraph:null,shapesGraph:negation,results:[]});
  assert.deepEqual(await operator.validateShacl({dataGraph:iri,shapesGraph:negation,version}),
    {conforms:false,version,dataGraph:iri,shapesGraph:negation,results:[
      {shape:'<urn:choiceRule>',focus:'<urn:focus>',path:'<urn:choice>',constraint:'not',
       value:'"yes"',expected:'<urn:stringLeaf>'}]});
  await assert.rejects(operator.validateShacl({...options,shapesGraph:negation,version:stale}),errorCode('stale_dataset',409));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:readToken}).validateShacl({...options,shapesGraph:negation}),errorCode('forbidden',403));
  const nested = 'urn:nodeRules';
  assert.deepEqual(await operator.validateShacl({...options,shapesGraph:nested}),
    {conforms:false,version,dataGraph:null,shapesGraph:nested,results:[
      {shape:'<urn:nodeRule>',focus:'<urn:focus>',path:'<urn:choice>',constraint:'node',
       value:'"7"^^<http://www.w3.org/2001/XMLSchema#integer>',expected:'<urn:nested>'}]});
  assert.deepEqual(await operator.validateShacl({dataGraph:iri,shapesGraph:nested,version}),
    {conforms:true,version,dataGraph:iri,shapesGraph:nested,results:[]});
  await assert.rejects(operator.validateShacl({...options,shapesGraph:nested,version:stale}),errorCode('stale_dataset',409));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:readToken}).validateShacl({...options,shapesGraph:nested}),errorCode('forbidden',403));
  const qualified = 'urn:qualified';
  const qMin = {shape:'<urn:choiceRule>',focus:'<urn:focus>',path:'<urn:choice>',
                constraint:'qualifiedMinCount',count:0n,bound:1n,expected:'<urn:stringLeaf>'};
  assert.deepEqual(await operator.validateShacl({...options,shapesGraph:qualified}),
    {conforms:false,version,dataGraph:null,shapesGraph:qualified,results:[qMin]});
  assert.deepEqual(await operator.validateShacl({dataGraph:iri,shapesGraph:qualified,version}),
    {conforms:true,version,dataGraph:iri,shapesGraph:qualified,results:[]});
  assert.deepEqual(await operator.validateShacl({dataGraph:'urn:qualifiedMany',shapesGraph:qualified,version}),
    {conforms:false,version,dataGraph:'urn:qualifiedMany',shapesGraph:qualified,results:[
      {...qMin,constraint:'qualifiedMaxCount',count:2n}]});
  await assert.rejects(operator.validateShacl({...options,shapesGraph:qualified,version:stale}),errorCode('stale_dataset',409));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:readToken}).validateShacl({...options,shapesGraph:qualified}),errorCode('forbidden',403));
  const qualifiedDisjoint='urn:qualifiedDisjoint';
  assert.deepEqual(await operator.validateShacl({...options,shapesGraph:qualifiedDisjoint}),
    {conforms:true,version,dataGraph:null,shapesGraph:qualifiedDisjoint,results:[]});
  assert.deepEqual(await operator.validateShacl({dataGraph:iri,shapesGraph:qualifiedDisjoint,version}),
    {conforms:false,version,dataGraph:iri,shapesGraph:qualifiedDisjoint,results:[{...qMin,expected:'<urn:literalLeaf>'}]});
  await assert.rejects(operator.validateShacl({...options,shapesGraph:qualifiedDisjoint,version:stale}),errorCode('stale_dataset',409));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:readToken}).validateShacl({...options,shapesGraph:qualifiedDisjoint}),errorCode('forbidden',403));
  await assert.rejects(operator.validateShacl({...options,version:stale}),errorCode('stale_dataset',409));
  await assert.rejects(operator.validateShacl({...options,dataGraph:'urn:missing'}),errorCode('graph_not_found',404));
  await assert.rejects(operator.validateShacl({...options,shapesGraph:'urn:invalid'}),errorCode('invalid_shacl',400));
  await assert.rejects(new TripleBitOperator({port:Number(port),token:readToken}).validateShacl(options),errorCode('forbidden',403));
  for (const invalid of [{...options,dataGraph:null},{...options,dataGraph:'relative'},
      {...options,dataGraph:rules},{...options,shapesGraph:'DEFAULT'},{...options,shapesGraph:'urn:x%zz'},
      {...options,version:'bad'},{...options,unknown:true},{}]) {
    await assert.rejects(operator.validateShacl(invalid),TypeError);
  }

  const correct = '{"conforms":false,"version":"1-2","data_graph":null,"shapes_graph":"urn:rules","results":[{"shape":"<urn:s>","focus":"<urn:f>","path":null,"constraint":"minCount","count":0,"bound":18446744073709551615}]}';
  let response = correct, status = 200, media = 'application/json', api = '1', oversize = false;
  const fixture = createServer((req,res) => {
    assert.equal(req.method,'GET');
    assert.equal(req.url,'/v1/maintenance/validate?data=DEFAULT&shapes=urn%3Arules&version=1-2');
    assert.equal(req.headers.authorization,'Bearer ' + token);
    res.writeHead(status, {'Content-Type':media,'X-TripleBit-API-Version':api,
      ...(oversize ? {'Content-Length':8*1024*1024+1} : {})});
    res.end(response);
  });
  await new Promise(resolve => fixture.listen(0,'127.0.0.1',resolve));
  try {
    const client = new TripleBitOperator({port:fixture.address().port,token});
    const probe = () => client.validateShacl({...options,version:'1-2'});
    const report = await probe();
    assert.equal(report.results[0].bound,18446744073709551615n);
    assert.ok(Object.isFrozen(report) && Object.isFrozen(report.results) && Object.isFrozen(report.results[0]));
    for (const malformed of [correct.replace('false','true'),correct.replace('false','0'),
      correct.replace('18446744073709551615','18446744073709551616'),
      correct.replace('"count":0','"count":-1'),correct.replace('"count":0','"count":true'),
      correct.replace('"count":0','"count":0.0'),correct.replace('"count":0','"count":0,"c\\u006funt":0'),
      correct.replace('"count":0','"unexpected":0'),correct.replace('minCount','unknown'),
      correct.replace('"count":0','"count":0,"messages":[]'),
      correct.replace('"count":0','"count":0,"severity":null'),
      correct.replace('"count":0','"count":0,"severity":"warning"'),
      correct.replace('"count":0','"count":0,"messages":"x"'),
      correct.replace('"count":0','"count":0,"messages":[1]'),
      correct.replace('"count":0','"count":0,"messages":["x","x"]'),
      correct.replace('"version":"1-2"','"version":"2-3"'),
      correct.replace('"data_graph":null','"data_graph":"urn:other"'),
      correct.replace('"shapes_graph":"urn:rules"','"shapes_graph":"urn:other"')]) {
      response = malformed;
      await assert.rejects(probe(),errorCode('response_format',200));
    }
    for (const constraint of ['or','and','xone','not','node']) {
      const logicalDoc = {conforms:false,version:'1-2',data_graph:null,shapes_graph:rules,results:[
        {shape:'<urn:s>',focus:'<urn:f>',path:null,constraint,value:'<urn:v>',expected:'_:list'}]};
      response = JSON.stringify(logicalDoc);
      assert.equal((await probe()).results[0].expected,'_:list');
      for (const badExpected of ['"literal"','relative',null,'_:','_:list\n']) {
        response = JSON.stringify({...logicalDoc,results:[{...logicalDoc.results[0],expected:badExpected}]});
        await assert.rejects(probe(),errorCode('response_format',200));
      }
      response = JSON.stringify({...logicalDoc,results:[{shape:'<urn:s>',focus:'<urn:f>',path:null,constraint,value:'<urn:v>'}]});
      await assert.rejects(probe(),errorCode('response_format',200));
      if (constraint === 'node') {
        response=JSON.stringify({...logicalDoc,results:[{...logicalDoc.results[0],count:1}]});
        await assert.rejects(probe(),errorCode('response_format',200));
        const {value,...missing}=logicalDoc.results[0];
        response=JSON.stringify({...logicalDoc,results:[missing]});
        await assert.rejects(probe(),errorCode('response_format',200));
      }
    }
    for (const [kind, count, bound] of [['qualifiedMinCount','0','18446744073709551615'],
                                         ['qualifiedMaxCount','18446744073709551615','0']]) {
      const doc = `{"conforms":false,"version":"1-2","data_graph":null,"shapes_graph":"urn:rules","results":[{"shape":"<urn:s>","focus":"<urn:f>","path":"<urn:p>","constraint":"${kind}","count":${count},"bound":${bound},"expected":"_:leaf"}]}`;
      response=doc;
      const row=(await probe()).results[0];
      assert.equal(row.count,BigInt(count)); assert.equal(row.bound,BigInt(bound)); assert.equal(row.expected,'_:leaf');
      for (const bad of [doc.replace('"count":'+count,'"count":'+bound),doc.replace('"count":'+count,'"count":true'),
                        doc.replace('"bound":'+bound,'"bound":18446744073709551616'),
                        doc.replace('"expected":"_:leaf"','"expected":null'),doc.replace('_:leaf','relative'),
                        doc.replace('"expected":"_:leaf"','"expected":"_:leaf","value":"<urn:v>"'),
                        doc.replace(',"expected":"_:leaf"','')]) {
        response=bad; await assert.rejects(probe(),errorCode('response_format',200));
      }
    }
    response = correct; oversize = true;
    await assert.rejects(probe(),errorCode('response_too_large',200));
    oversize = false;
    for (const [httpStatus, problem] of [[400,'invalid_shacl'],[401,'unauthenticated'],[403,'forbidden'],
      [404,'graph_not_found'],[409,'stale_dataset'],[413,'result_too_large'],[422,'validation_budget'],
      [422,'memory_budget'],[500,'engine_error'],[503,'busy'],[504,'timeout']]) {
      status = httpStatus; response = JSON.stringify({code:problem,message:token});
      await assert.rejects(probe(),e => errorCode(problem,httpStatus)(e) && !e.message.includes(token));
    }
    status=409; response=JSON.stringify({code:token});
    await assert.rejects(probe(),errorCode('http_status',409));
    status=200; response=correct; api='2';
    await assert.rejects(probe(),errorCode('version_mismatch',200));
    api='1'; media='text/html';
    await assert.rejects(probe(),errorCode('response_format',200));
  } finally {
    await new Promise(resolve=>fixture.close(resolve));
  }
}
console.log('Node operator SHACL validation: exact scope, nonconformance, typed errors and bounded reports');
