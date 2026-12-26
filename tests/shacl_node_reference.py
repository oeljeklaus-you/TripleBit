"""Independent exact SHACL 1.0 one-level sh:node conformance oracle."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, RULES, term
from shacl_or_reference import STRING
from shacl_and_xone_reference import report_pair
from shacl_w3c_fixtures import compare_jena


def fixture():
    # Reusable address constraint: a failing reference is one outer result,
    # even when both its own term test and multiple children fail.
    shapes = f"""
      <urn:Address> a sh:NodeShape; sh:nodeKind sh:BlankNodeOrIRI;
          sh:property <urn:zip>, <urn:country>, <urn:optional>, <urn:disabledChild> .
      <urn:zip> a sh:PropertyShape; sh:path <urn:zipCode>; sh:minCount 1; sh:maxCount 1; sh:datatype {STRING} .
      <urn:country> sh:path <urn:country>; sh:minCount 1; sh:class <urn:Country> .
      <urn:optional> sh:path <urn:hint>; sh:nodeKind sh:IRI .
      <urn:disabledChild> sh:path <urn:notNeeded>; sh:minCount 1; sh:deactivated true .
      <urn:rule> sh:targetNode <urn:f>, <urn:missing>; sh:path <urn:address>; sh:node <urn:Address>;
          sh:message "Invalid address"; sh:severity sh:Warning .
      <urn:second> sh:targetNode <urn:other>; sh:path <urn:address>; sh:node <urn:Address> .
      <urn:direct> sh:targetNode <urn:empty>, <urn:good>; sh:node <urn:Address> .
      <urn:inactive> sh:targetNode <urn:f>; sh:path <urn:address>; sh:node <urn:Address>; sh:deactivated true .
      <urn:Disabled> a sh:NodeShape; sh:property <urn:zip>; sh:deactivated true .
      <urn:disabled> sh:targetNode <urn:f>; sh:path <urn:address>; sh:node <urn:Disabled> .
      <urn:Leaf> a sh:NodeShape; sh:nodeKind sh:IRI .
      <urn:leaf> sh:targetNode <urn:f>; sh:path <urn:address>; sh:node <urn:Leaf> .
      <urn:Distinct> a sh:NodeShape; sh:property <urn:distinctProp> .
      <urn:distinctProp> sh:path <urn:number>; sh:minCount 2; sh:maxCount 2 .
      <urn:distinctRule> sh:targetNode <urn:oneNum>, <urn:twoNum>; sh:node <urn:Distinct> .
      <urn:Incoming> a sh:NodeShape; sh:property <urn:incomingProp> .
      <urn:incomingProp> sh:path [ sh:inversePath <urn:link> ]; sh:minCount 1; sh:nodeKind sh:IRI .
      <urn:inverseRule> sh:targetNode "reached", "absent"; sh:node <urn:Incoming> .
      <urn:inverseOuter> sh:targetNode <urn:join>; sh:path [ sh:inversePath <urn:linked> ]; sh:node <urn:Address> .
    """
    data = f"""
      <urn:f> <urn:address> <urn:good>, <urn:empty>, <urn:bad>, "invalid" .
      <urn:other> <urn:address> <urn:bad> .
      <urn:good> <urn:zipCode> "123"; <urn:country> <urn:c> .
      <urn:c> a <urn:SubCountry> .
      <urn:SubCountry> <http://www.w3.org/2000/01/rdf-schema#subClassOf> <urn:Country> .
      <urn:bad> <urn:zipCode> "one", "two", {term('9','integer')}; <urn:hint> "not an IRI" .
      <urn:oneNum> <urn:number> "1" .
      <urn:twoNum> <urn:number> "1", "2" .
      <urn:sender> <urn:link> "reached" .
      <urn:good> <urn:linked> <urn:join> .
      <urn:bad> <urn:linked> <urn:join> .
    """
    expected = sorted([
        *[('<urn:rule>', '<urn:f>', '<urn:address>', 'node', value)
          for value in ('<urn:empty>', '<urn:bad>', '"invalid"')],
        ('<urn:second>', '<urn:other>', '<urn:address>', 'node', '<urn:bad>'),
        ('<urn:direct>', '<urn:empty>', None, 'node', '<urn:empty>'),
        ('<urn:leaf>', '<urn:f>', '<urn:address>', 'node', '"invalid"'),
        ('<urn:distinctRule>', '<urn:oneNum>', None, 'node', '<urn:oneNum>'),
        ('<urn:inverseRule>', '"absent"', None, 'node', '"absent"'),
        ('<urn:inverseOuter>', '<urn:join>', '_:inverse', 'node', '<urn:bad>'),
    ])
    return shapes, data, expected


def invalid_profiles():
    outer='<urn:r> sh:targetNode <urn:s>; sh:node <urn:n> . '
    leaf='<urn:n> sh:nodeKind sh:IRI . '
    child='<urn:n> sh:property <urn:p> . '
    prop='<urn:p> sh:path <urn:field>; sh:minCount 1 . '
    return [
        outer, outer+'<urn:n> a sh:NodeShape .', outer+'<urn:n> sh:path <urn:p>; sh:minCount 1 .',
        outer+leaf+'<urn:n> sh:targetNode <urn:s> .',
        outer+leaf+'<urn:n> sh:node <urn:r>; sh:deactivated true .',
        outer+'<urn:n> sh:node <urn:n>; sh:deactivated true .',
        outer+child, outer+child+'<urn:p> sh:nodeKind sh:IRI .',
        outer+child+prop+'<urn:p> sh:property <urn:p> .',
        outer+child+prop+'<urn:p> sh:node <urn:n>; sh:deactivated true .',
        outer+child+prop+'<urn:p> sh:targetNode <urn:s> .',
        outer+child+prop+'<urn:p> sh:message "hidden" .',
        outer+child+prop+'<urn:p> sh:pattern "x" .',
        outer+child+prop+'<urn:p> sh:qualifiedValueShape <urn:l>; sh:qualifiedMinCount 0 . <urn:l> sh:nodeKind sh:IRI .',
        outer+child+'<urn:p> sh:path [ sh:zeroOrMorePath <urn:field> ]; sh:minCount 1 .',
        outer+child+'<urn:p> sh:path <urn:field> .',
        outer+leaf+'<urn:r> sh:path [ sh:zeroOrOnePath <urn:field> ] .',
        outer+leaf+'<urn:r> sh:node <urn:x> . <urn:x> sh:nodeKind sh:IRI .',
        '<urn:r> sh:targetNode <urn:s>; sh:node "literal" .',
        outer+leaf+'<urn:n> sh:closed false .',
        outer+leaf+'<urn:n> sh:severity sh:Warning .',
        outer+leaf+'<urn:n> sh:property <urn:p0>, <urn:p1>, <urn:p2>, <urn:p3>, <urn:p4> . '+
          '\n'.join(f'<urn:p{i}> sh:path <urn:field>; sh:minCount 0 .' for i in range(5)),
        outer+leaf+'<urn:r> sh:not <urn:r>; sh:deactivated true .',
        '<urn:r> sh:targetNode <urn:s>; sh:not <urn:n> . <urn:n> sh:node <urn:l>; sh:nodeKind sh:IRI . <urn:l> sh:nodeKind sh:IRI .',
        '<urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount 1 . <urn:n> sh:node <urn:l>; sh:nodeKind sh:IRI . <urn:l> sh:nodeKind sh:IRI .',
    ]


def shacl_node(binary, db, jena_home=None):
    shapes,data,expected=fixture()
    call(binary,db,'dataset-create')
    stale=json.loads(call(binary,db,'dataset-list','--json').stdout)['version']
    call(binary,db,'dataset-update','-',body=f"""
      INSERT DATA {{
        {data}
        GRAPH {RULES} {{ {shapes} }}
        GRAPH <urn:archive> {{ <urn:empty> <urn:zipCode> "x"; <urn:country> <urn:c> . <urn:c> a <urn:Country> }}
        GRAPH <urn:blankData> {{ <urn:s> <urn:address> _:v . }}
        GRAPH <urn:blankRules> {{ <urn:b> sh:targetNode <urn:s>; sh:path <urn:address>;
          sh:node [ sh:property [ sh:path <urn:zipCode>; sh:minCount 1 ] ] . }}
        GRAPH <urn:live> {{ <urn:s> <urn:address> <urn:valid> . <urn:valid> <urn:zipCode> "x" . }}
        GRAPH <urn:liveRules> {{ <urn:r> sh:targetNode <urn:s>; sh:path <urn:address>; sh:node <urn:n> .
          <urn:n> sh:property <urn:p> . <urn:p> sh:path <urn:zipCode>; sh:datatype {STRING}; sh:minCount 1; sh:maxCount 1 . }}
        GRAPH <urn:lexicalData> {{ <urn:s> <urn:number> {term('01','integer')}, {term('1','integer')} . }}
        GRAPH <urn:lexicalRules> {{ <urn:r> sh:targetNode <urn:s>; sh:node <urn:n> .
          <urn:n> sh:property <urn:p> . <urn:p> sh:path <urn:number>; sh:minCount 2; sh:maxCount 2 . }}
      }}""")
    report=report_pair(binary,db,'DEFAULT',RULES,3)
    inverse=call(binary,db,'dataset-query','-','--graph',RULES,body='SELECT ?p { <urn:inverseOuter> sh:path ?p }').stdout.strip()
    assert inverse.startswith('_:')
    actual=[]
    heads={'<urn:leaf>':'<urn:Leaf>','<urn:distinctRule>':'<urn:Distinct>','<urn:inverseRule>':'<urn:Incoming>'}
    for row in report['results']:
        annotated=row['shape']=='<urn:rule>'
        assert row['expected']==heads.get(row['shape'],'<urn:Address>'),row
        assert row.get('messages')==(['"Invalid address"'] if annotated else None),row
        assert row.get('severity')==('<http://www.w3.org/ns/shacl#Warning>' if annotated else None),row
        assert not any(field in row for field in ('count','bound','length','comparison_value')),row
        if row['shape']=='<urn:inverseOuter>':
            assert row['path']==inverse and row['inverse_predicate']=='<urn:linked>',row
        actual.append((row['shape'],row['focus'],'_:inverse' if row['shape']=='<urn:inverseOuter>' else row['path'],
                       row['constraint'],row['value']))
    assert sorted(actual)==expected,(actual,expected)
    if jena_home:
        with TemporaryDirectory() as tmp:
            sp,dp=Path(tmp)/'node-shapes.ttl',Path(tmp)/'node-data.ttl'
            sp.write_text('@prefix sh: <http://www.w3.org/ns/shacl#> .\n'+shapes);dp.write_text(data)
            def normalize(rows):
                out=[]
                for shape,focus,path,kind,value in rows:
                    if shape=='<urn:inverseOuter>':
                        assert path.startswith('_:')
                        path='_:inverse'
                    out.append((shape,focus,path,kind,value))
                return sorted(out)
            compare_jena(jena_home,sp,dp,(False,expected),normalize=normalize)
    # Blanks are scoped independently by graph; compare actual RDF identifiers.
    blank=report_pair(binary,db,'<urn:blankData>','<urn:blankRules>',3)
    value=call(binary,db,'dataset-query','-','--graph','<urn:blankData>',body='SELECT ?v { <urn:s> <urn:address> ?v }').stdout.strip()
    ref=call(binary,db,'dataset-query','-','--graph','<urn:blankRules>',body='SELECT ?v { <urn:b> sh:node ?v }').stdout.strip()
    assert value.startswith('_:') and ref.startswith('_:')
    assert blank['results']==[{'shape':'<urn:b>','focus':'<urn:s>','path':'<urn:address>',
                              'constraint':'node','value':value,'expected':ref}]
    assert report_pair(binary,db,'<urn:lexicalData>','<urn:lexicalRules>',0)['results']==[]
    assert report_pair(binary,db,'<urn:live>','<urn:liveRules>',0)['results']==[]
    head=(db/'HEAD').read_bytes();before=call(binary,db,'dataset-export','nquads').stdout
    bad=call(binary,db,'dataset-update','-','--validate','<urn:live>','<urn:liveRules>',code=3,
             body='INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:address> <urn:bad> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not bad.stdout and json.loads(bad.stderr)['results']==[
        {'shape':'<urn:r>','focus':'<urn:s>','path':'<urn:address>','constraint':'node','value':'<urn:bad>','expected':'<urn:n>'}]
    assert (db/'HEAD').read_bytes()==head and call(binary,db,'dataset-export','nquads').stdout==before
    assert not call(binary,db,'dataset-validate','<urn:live>','<urn:liveRules>','--expect-version',stale,code=4).stdout
    call(binary,db,'dataset-update','-','--validate','<urn:live>','<urn:liveRules>',
         body='INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:address> <urn:new> . <urn:new> <urn:zipCode> "y" } }')
    assert report_pair(binary,db,'<urn:live>','<urn:liveRules>',0)['results']==[]
    call(binary,db,'dataset-update','-',body='CREATE GRAPH <urn:badRules>')
    invalid=invalid_profiles()
    for index,profile in enumerate(invalid):
        call(binary,db,'dataset-update','-',body='CLEAR GRAPH <urn:badRules>; INSERT DATA { GRAPH <urn:badRules> { '+profile+' } }')
        result=call(binary,db,'dataset-validate','DEFAULT','<urn:badRules>',code=1)
        assert not result.stdout and 'unsupported or invalid SHACL shapes' in result.stderr,(index,result.stderr)

    # Even when own test and first child already fail, the last pure count
    # child must consume 64KiB per edge, plus each bounded invocation.
    # 255 invocations fit; adding a 256th exceeds shared 16MiB.
    long='"'+'x'*65534+'"'
    focuses=' '.join(f'<urn:focus:{i:03}>' for i in range(255))
    call(binary,db,'dataset-update','-',body=f"""
      INSERT DATA {{ GRAPH <urn:budgetRules> {{
        <urn:r> sh:targetSubjectsOf <urn:address>; sh:path <urn:address>; sh:node <urn:n> .
        <urn:n> sh:nodeKind sh:Literal; sh:property <urn:aFirst>, <urn:zLast> .
        <urn:aFirst> sh:path <urn:missing>; sh:minCount 1 .
        <urn:zLast> sh:path <urn:payload>; sh:maxCount 1 .
      }} GRAPH <urn:budget> {{ <urn:shared> <urn:payload> {long} }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?f <urn:address> <urn:shared> }} }} WHERE {{ VALUES ?f {{ {focuses} }} }}
    """)
    bounded=report_pair(binary,db,'<urn:budget>','<urn:budgetRules>',3)
    assert len(bounded['results'])==255 and all(r['constraint']=='node' for r in bounded['results'])
    head=(db/'HEAD').read_bytes()
    fail=call(binary,db,'dataset-update','-','--validate','<urn:budget>','<urn:budgetRules>',code=1,
              body='INSERT DATA { GRAPH <urn:budget> { <urn:focus:255> <urn:address> <urn:shared> } }')
    assert not fail.stdout and 'byte budget' in fail.stderr and (db/'HEAD').read_bytes()==head
    print(f'SHACL node: {len(expected)} exact outer findings, {len(invalid)} refusals, scoped blanks, cardinality, guards and late shared budget')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary',type=Path);parser.add_argument('--jena-home',type=Path)
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        shacl_node(args.binary.resolve(),Path(tmp)/'node',args.jena_home)
