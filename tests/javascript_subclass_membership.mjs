import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {TripleBitOperator,TripleBitReadError} from '../sdk/javascript/client.mjs';
const [port,version,stale]=process.argv.slice(2);
const token=process.env.TB_SYNTHETIC_OPERATOR;
const c=new TripleBitOperator({port:Number(port),token});
const options={dataGraph:'urn:data',schemaGraph:'urn:schema',version};
const code=(value,status)=>e=>e instanceof TripleBitReadError&&e.code===value&&e.status===status;
const actual=await c.subclassMembership({...options,queryId:'node-membership'});
assert.deepEqual(actual,{...options,pairs:[{entity:'<urn:x>',classIri:'<urn:Leaf>'},{entity:'<urn:x>',classIri:'<urn:Root>'}]});
assert(Object.isFrozen(actual)&&Object.isFrozen(actual.pairs)&&Object.isFrozen(actual.pairs[0]));
const domain=await c.domainRangeMembership({...options,queryId:'node-domain-range'});
assert.deepEqual(domain,{...options,profile:'domain_range_subclass',pairs:[...actual.pairs,{entity:'<urn:y>',classIri:'<urn:Root>'}]});
const inherited=await c.subpropertyMembership({...options,queryId:'node-subproperty'});
assert.deepEqual(inherited,{...options,profile:'subproperty_domain_range_subclass',pairs:[...domain.pairs,
  {entity:'<urn:z>',classIri:'<urn:Leaf>'},{entity:'<urn:z>',classIri:'<urn:Root>'},{entity:'<urn:z2>',classIri:'<urn:Root>'}]});
assert(Object.isFrozen(inherited)&&Object.isFrozen(inherited.pairs)&&Object.isFrozen(inherited.pairs[0]));
const equivalent=await c.equivalentClassMembership({...options,queryId:'node-equivalent'});
assert.deepEqual(equivalent,{...options,profile:'equivalent_class_subclass',pairs:['Alias','Leaf','Root','Top'].map(cls=>({entity:'<urn:x>',classIri:'<urn:'+cls+'>'}))});
assert(Object.isFrozen(equivalent)&&Object.isFrozen(equivalent.pairs)&&Object.isFrozen(equivalent.pairs[0]));
await assert.rejects(c.equivalentClassMembership({...options,version:stale}),code('stale_dataset',409));
await assert.rejects(c.equivalentClassMembership({...options,schemaGraph:'urn:absent'}),code('graph_not_found',404));
for(const role of ['READ','WRITE']) await assert.rejects(new TripleBitOperator({port:Number(port),token:process.env['TB_SYNTHETIC_'+role]}).equivalentClassMembership(options),code('forbidden',403));

await assert.rejects(c.subpropertyMembership({...options,version:stale}),code('stale_dataset',409));
await assert.rejects(c.subpropertyMembership({...options,schemaGraph:'urn:absent'}),code('graph_not_found',404));
for(const role of ['READ','WRITE']) await assert.rejects(new TripleBitOperator({port:Number(port),token:process.env['TB_SYNTHETIC_'+role]}).subpropertyMembership(options),code('forbidden',403));
await assert.rejects(c.domainRangeMembership({...options,version:stale}),code('stale_dataset',409));

await assert.rejects(c.subclassMembership({...options,version:stale}),code('stale_dataset',409));
await assert.rejects(c.subclassMembership({...options,schemaGraph:'urn:absent'}),code('graph_not_found',404));
for(const role of ['READ','WRITE']) await assert.rejects(new TripleBitOperator({port:Number(port),token:process.env['TB_SYNTHETIC_'+role]}).subclassMembership(options),code('forbidden',403));
const good='{"version":"1-2","data_graph":"<urn:data>","schema_graph":"<urn:schema>","pairs":[{"entity":"<urn:x>","class":"<urn:A>"}]}';
let body=good,status=200,calls=0;
const fixture=createServer((req,res)=>{
 calls++;assert(['/v1/maintenance/subclass-membership?data=urn%3Adata&schema=urn%3Aschema&version=1-2','/v1/maintenance/domain-range-membership?data=urn%3Adata&schema=urn%3Aschema&version=1-2','/v1/maintenance/subproperty-membership?data=urn%3Adata&schema=urn%3Aschema&version=1-2','/v1/maintenance/equivalent-class-membership?data=urn%3Adata&schema=urn%3Aschema&version=1-2'].includes(req.url));
 assert.equal(req.headers.authorization,'Bearer '+token);assert.equal(req.headers['x-triplebit-query-id'],'fixture-A');
 res.writeHead(status,{'Content-Type':'application/json','X-TripleBit-API-Version':'1',Location:'/redirect'});res.end(body);
});
await new Promise(r=>fixture.listen(0,'127.0.0.1',r));
try {
 const f=new TripleBitOperator({port:fixture.address().port,token});
 const p={...options,version:'1-2',queryId:'fixture-A'};
 const get=()=>f.subclassMembership(p);
 assert.equal((await get()).pairs.length,1);
 for(const bad of [{...p,schemaGraph:p.dataGraph},{...p,version:'bad'},{...p,queryId:'bad/id'},{...p,dataGraph:'relative'}])
   await assert.rejects(f.subclassMembership(bad),TypeError);
 assert.equal(calls,1);
 await assert.rejects(f.domainRangeMembership(p),code('response_format',200));
 const broader=good.slice(0,-1)+',"profile":"domain_range_subclass"}';body=broader;
 assert.equal((await f.domainRangeMembership(p)).profile,'domain_range_subclass');
 await assert.rejects(get(),code('response_format',200));
 await assert.rejects(f.subpropertyMembership(p),code('response_format',200));
 body=broader.replace('domain_range_subclass','subproperty_domain_range_subclass');
 assert.equal((await f.subpropertyMembership(p)).profile,'subproperty_domain_range_subclass');
 await assert.rejects(f.equivalentClassMembership(p),code('response_format',200));
 body=broader.replace('domain_range_subclass','equivalent_class_subclass');
 assert.equal((await f.equivalentClassMembership(p)).profile,'equivalent_class_subclass');
 await assert.rejects(f.subpropertyMembership(p),code('response_format',200));
 await assert.rejects(f.equivalentClassMembership({...p,version:'bad'}),TypeError);

 await assert.rejects(f.domainRangeMembership(p),code('response_format',200));
 await assert.rejects(get(),code('response_format',200));
 body=good;await assert.rejects(f.subpropertyMembership(p),code('response_format',200));
 body=broader.replace('domain_range_subclass','full_rdfs');
 await assert.rejects(f.domainRangeMembership(p),code('response_format',200));
 for(const bad of [good.replace('<urn:x>','_:x'),good.replace('1-2','1-3'),good.replace('"pairs":','"pairs":[],"pairs":'),
   good.replace('}]}','},{"entity":"<urn:x>","class":"<urn:A>"}]}'),good+'{}']) {
    body=bad;await assert.rejects(get(),code('response_format',200));
 }
 for(const [s,k] of [[400,'invalid_subclass_schema'],[403,'forbidden'],[404,'graph_not_found'],[409,'stale_dataset'],[409,'query_cancelled'],[413,'result_too_large'],[422,'memory_budget'],[503,'busy'],[504,'timeout']]) {
   status=s;body=JSON.stringify({code:k,message:'private diagnostic'});await assert.rejects(get(),e=>code(k,s)(e)&&!e.message.includes('private diagnostic'));
 }
 status=200;body=good+' '.repeat(1024*1024);await assert.rejects(get(),code('response_too_large',200));
} finally {await new Promise(r=>fixture.close(r));}
console.log('Node subclass membership: real pinned scope and strict receipt');
