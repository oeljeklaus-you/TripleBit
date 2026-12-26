"""Scoped SHACL 1.0 qualified cardinality; exact native count and reference tuples."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, RULES, term
from shacl_or_reference import RDF, RDFS, STRING
from shacl_and_xone_reference import report_pair
from shacl_w3c_fixtures import compare_jena


def fixture():
    shapes = f"""
      <urn:approvedLeaf> sh:class <urn:Approved>; sh:nodeKind sh:IRI .
      <urn:classLeaf> sh:class <urn:Approved> .
      <urn:otherLeaf> sh:class <urn:Other> .
      <urn:intLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#integer> .
      <urn:disabledLeaf> sh:datatype {STRING}; sh:deactivated true .
      <urn:q> sh:targetNode <urn:missing>, <urn:one>, <urn:two>, <urn:three>; sh:path <urn:p>;
           sh:minCount 1; sh:maxCount 3; sh:qualifiedValueShape <urn:approvedLeaf>;
           sh:qualifiedMinCount 2; sh:qualifiedMaxCount 2; sh:qualifiedValueShapesDisjoint false;
           sh:message "Qualified range" .
      <urn:qzero> sh:targetNode <urn:one>; sh:path <urn:p>; sh:qualifiedValueShape <urn:otherLeaf>; sh:qualifiedMaxCount 0 .
      <urn:qempty> sh:targetNode <urn:missing>; sh:path <urn:p>; sh:qualifiedValueShape <urn:otherLeaf>;
           sh:qualifiedMinCount 0; sh:qualifiedMaxCount 0 .
      <urn:qdisabledLeaf> sh:targetNode <urn:one>; sh:path <urn:p>;
           sh:qualifiedValueShape <urn:disabledLeaf>; sh:qualifiedMaxCount 1 .
      <urn:inactive> sh:targetNode <urn:missing>; sh:path <urn:p>;
           sh:qualifiedValueShape <urn:classLeaf>; sh:qualifiedMinCount 1; sh:deactivated true .
      <urn:parent> sh:targetNode <urn:one>; sh:property <urn:siblingA>, <urn:siblingB> .
      <urn:siblingA> sh:path <urn:p>; sh:qualifiedValueShape <urn:approvedLeaf>; sh:qualifiedMinCount 1 .
      <urn:siblingB> sh:path <urn:p>; sh:qualifiedValueShape <urn:classLeaf>;
           sh:qualifiedMinCount 1; sh:qualifiedValueShapesDisjoint false .
      <urn:inverse> sh:targetNode <urn:inv>; sh:path [ sh:inversePath <urn:edge> ];
           sh:qualifiedValueShape <urn:approvedLeaf>; sh:qualifiedMinCount 3 .
      <urn:lexical> sh:targetNode <urn:lex>; sh:path <urn:p>;
           sh:qualifiedValueShape <urn:intLeaf>; sh:qualifiedMaxCount 1 .
      <urn:same> sh:targetNode <urn:same>; sh:path <urn:p>;
           sh:qualifiedValueShape [ sh:datatype {STRING} ]; sh:qualifiedMaxCount 1 .
    """
    data = f"""
      <urn:one> <urn:p> <urn:a>, <urn:other>, <urn:a> .
      <urn:two> <urn:p> <urn:a>, <urn:b>, <urn:other> .
      <urn:three> <urn:p> <urn:a>, <urn:b>, <urn:c>, <urn:other> .
      <urn:a> a <urn:Approved> .
      <urn:b> a <urn:Sub> .
      <urn:Sub> <{RDFS}subClassOf> <urn:Approved> .
      <urn:c> a <urn:Approved> .
      <urn:other> a <urn:Other> .
      <urn:a> <urn:edge> <urn:inv> .
      <urn:b> <urn:edge> <urn:inv> .
      <urn:other> <urn:edge> <urn:inv> .
      <urn:lex> <urn:p> {term('01','integer')}, {term('1','integer')}, {term('1','integer')} .
      <urn:same> <urn:p> "abc", "abc"^^{STRING} .
    """
    # Explicit oracle independent of native: count distinct RDF nodes
    # conforming to the referenced leaf, not total values or numeric equality.
    # Inverse path blank label is checked separately, then normalized for
    # cross-engine identity. Ordinary counts do not have expected resource.
    expected = [
        ('<urn:q>', '<urn:missing>', '<urn:p>', 'minCount', 0, 1, None),
        ('<urn:q>', '<urn:missing>', '<urn:p>', 'qualifiedMinCount', 0, 2, '<urn:approvedLeaf>'),
        ('<urn:q>', '<urn:one>', '<urn:p>', 'qualifiedMinCount', 1, 2, '<urn:approvedLeaf>'),
        ('<urn:q>', '<urn:three>', '<urn:p>', 'maxCount', 4, 3, None),
        ('<urn:q>', '<urn:three>', '<urn:p>', 'qualifiedMaxCount', 3, 2, '<urn:approvedLeaf>'),
        ('<urn:qzero>', '<urn:one>', '<urn:p>', 'qualifiedMaxCount', 1, 0, '<urn:otherLeaf>'),
        ('<urn:qdisabledLeaf>', '<urn:one>', '<urn:p>', 'qualifiedMaxCount', 2, 1, '<urn:disabledLeaf>'),
        ('<urn:inverse>', '<urn:inv>', '_:inverse', 'qualifiedMinCount', 2, 3, '<urn:approvedLeaf>'),
        ('<urn:lexical>', '<urn:lex>', '<urn:p>', 'qualifiedMaxCount', 2, 1, '<urn:intLeaf>'),
    ]
    return shapes,data,sorted(expected)


def shacl_qualified(binary, db, jena_home=None):
    shapes,data,expected = fixture()
    call(binary, db, 'dataset-create')
    stale = json.loads(call(binary, db, 'dataset-list', '--json').stdout)['version']
    call(binary, db, 'dataset-update', '-', body=f"""
      INSERT DATA {{
        {data}
        GRAPH {RULES} {{ {shapes} }}
        GRAPH <urn:archive> {{ <urn:other> a <urn:Approved> . <urn:ok> a <urn:Approved> . }}
        GRAPH <urn:blankData> {{ <urn:s> <urn:p> _:v . }}
        GRAPH <urn:blankRules> {{
          <urn:blank> sh:targetNode <urn:s>; sh:path <urn:p>;
             sh:qualifiedValueShape [ sh:nodeKind sh:BlankNode ]; sh:qualifiedMaxCount 0 .
        }}
        GRAPH <urn:wideRules> {{
          <urn:wide> sh:targetNode <urn:missing>; sh:path <urn:p>;
             sh:qualifiedValueShape [ sh:datatype {STRING} ]; sh:qualifiedMinCount 18446744073709551615 .
        }}
        GRAPH <urn:live> {{ <urn:s> <urn:p> <urn:good> . <urn:good> a <urn:Approved> . }}
        GRAPH <urn:liveRules> {{
          <urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; sh:qualifiedValueShape <urn:leaf>;
              sh:qualifiedMinCount 1; sh:qualifiedMaxCount 1 .
          <urn:leaf> sh:class <urn:Approved> .
        }}
      }}
    """)
    report = report_pair(binary, db, 'DEFAULT', RULES, 3)
    inverse = call(binary, db, 'dataset-query', '-', '--graph', RULES,
                   body='SELECT ?p { <urn:inverse> sh:path ?p }').stdout.strip()
    assert inverse.startswith('_:')
    actual=[]
    for row in report['results']:
        is_inverse = row['shape'] == '<urn:inverse>'
        if is_inverse:
            assert row['path'] == inverse and row['inverse_predicate'] == '<urn:edge>'
        assert 'value' not in row and 'comparison_value' not in row and 'length' not in row, row
        assert row.get('messages',[]) == (['"Qualified range"'] if row['shape']=='<urn:q>' else []), row
        actual.append((row['shape'],row['focus'],'_:inverse' if is_inverse else row['path'],row['constraint'],
                       row['count'],row['bound'],row.get('expected')))
    assert sorted(actual) == expected, (actual,expected)
    if jena_home:
        with TemporaryDirectory() as tmp:
            sp,dp = Path(tmp)/'qualified-shapes.ttl',Path(tmp)/'qualified-data.ttl'
            sp.write_text('@prefix sh: <http://www.w3.org/ns/shacl#> .\n'+shapes);dp.write_text(data)
            want = sorted((shape,focus,path,kind,None) for shape,focus,path,kind,_,_,_ in expected)
            def normalize(rows):
                out=[]
                for shape,focus,path,kind,value in rows:
                    if shape=='<urn:inverse>':
                        assert path.startswith('_:')
                        path='_:inverse'
                    out.append((shape,focus,path,kind,value))
                return sorted(out)
            compare_jena(jena_home,sp,dp,(False,want),normalize=normalize)

    blank = report_pair(binary,db,'<urn:blankData>','<urn:blankRules>',3)
    leaf = call(binary,db,'dataset-query','-','--graph','<urn:blankRules>',
                body='SELECT ?leaf { <urn:blank> sh:qualifiedValueShape ?leaf }').stdout.strip()
    assert leaf.startswith('_:')
    assert blank['results'] == [{'shape':'<urn:blank>','focus':'<urn:s>','path':'<urn:p>',
                                 'constraint':'qualifiedMaxCount','count':1,'bound':0,'expected':leaf}]
    wide = report_pair(binary,db,'DEFAULT','<urn:wideRules>',3)
    leaf = call(binary,db,'dataset-query','-','--graph','<urn:wideRules>',
                body='SELECT ?leaf { <urn:wide> sh:qualifiedValueShape ?leaf }').stdout.strip()
    assert leaf.startswith('_:')
    assert wide['results'] == [{'shape':'<urn:wide>','focus':'<urn:missing>','path':'<urn:p>',
                                'constraint':'qualifiedMinCount','count':0,'bound':2**64-1,'expected':leaf}]

    assert report_pair(binary,db,'<urn:live>','<urn:liveRules>',0)['results'] == []
    head=(db/'HEAD').read_bytes()
    before=call(binary,db,'dataset-export','nquads').stdout
    for body,kind,count in (
        ('DELETE DATA { GRAPH <urn:live> { <urn:good> a <urn:Approved> } };','qualifiedMinCount',0),
        ('INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:bad> . <urn:bad> a <urn:Approved> } };','qualifiedMaxCount',2),
    ):
        bad=call(binary,db,'dataset-update','-','--validate','<urn:live>','<urn:liveRules>',code=3,
                 body=body+' INSERT DATA { GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
        assert not bad.stdout
        assert json.loads(bad.stderr)['results'] == [{'shape':'<urn:r>','focus':'<urn:s>','path':'<urn:p>',
                                                     'constraint':kind,'count':count,'bound':1,'expected':'<urn:leaf>'}]
        assert (db/'HEAD').read_bytes()==head and call(binary,db,'dataset-export','nquads').stdout==before
    assert not call(binary,db,'dataset-validate','<urn:live>','<urn:liveRules>','--expect-version',stale,code=4).stdout
    call(binary,db,'dataset-update','-','--validate','<urn:live>','<urn:liveRules>',
         body='INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:ok> } }')
    assert (db/'HEAD').read_bytes()!=head and report_pair(binary,db,'<urn:live>','<urn:liveRules>',0)['results']==[]

    leaf=f'<urn:n> sh:datatype {STRING} .'
    base='<urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; '
    rule=base+'sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount 1 .'
    invalid=[
        base+'sh:qualifiedValueShape "literal"; sh:qualifiedMinCount 1 .',
        rule,
        rule+' <urn:n> a sh:NodeShape .',
        base+'sh:qualifiedMinCount 1 .',
        base+'sh:qualifiedMaxCount 1 .',
        base+'sh:qualifiedValueShape <urn:n> . '+leaf,
        base+'sh:qualifiedValueShapesDisjoint false .',
        base+'sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount -1 . '+leaf,
        base+'sh:qualifiedValueShape <urn:n>; sh:qualifiedMaxCount 18446744073709551616 . '+leaf,
        base+'sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount 1.0 . '+leaf,
        rule+leaf+' <urn:r> sh:qualifiedMinCount 2 .',
        rule+leaf+' <urn:r> sh:qualifiedValueShape <urn:m> . <urn:m> sh:nodeKind sh:IRI .',
        base+'sh:qualifiedValueShapesDisjoint true; sh:qualifiedMinCount 1 .',
        rule+leaf+' <urn:r> sh:qualifiedValueShapesDisjoint "false" .',
        rule+leaf+' <urn:r> sh:qualifiedValueShapesDisjoint false, true .',
        rule+leaf+' <urn:r> sh:qualifiedValueShapesDisjoint false, "0"^^<http://www.w3.org/2001/XMLSchema#boolean> .',
        '<urn:r> sh:targetNode <urn:s>; sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount 1 . '+leaf,
        '<urn:r> sh:targetNode <urn:s>; sh:path (<urn:p> <urn:q>); sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount 1 . '+leaf,
        '<urn:r> sh:targetNode <urn:s>; sh:path [ sh:zeroOrMorePath <urn:p> ]; sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount 1 . '+leaf,
        rule+leaf+' <urn:n> sh:targetNode <urn:s> .',
        rule+leaf+' <urn:n> sh:path <urn:q> .',
        rule+leaf+' <urn:n> sh:minLength 1 .',
        rule+leaf+' <urn:n> sh:not <urn:m> . <urn:m> sh:nodeKind sh:IRI .',
        rule+leaf+' <urn:n> sh:qualifiedValueShape <urn:m>; sh:qualifiedMinCount 1 . <urn:m> sh:nodeKind sh:IRI .',
        base+'sh:qualifiedValueShape <urn:r>; sh:qualifiedMinCount 1 .',
        rule+leaf+' <urn:r> sh:deactivated true . <urn:n> sh:minLength 1 .',
        '<urn:r> sh:targetNode <urn:s>; sh:path (<urn:p> <urn:q>); sh:qualifiedValueShape <urn:n>; sh:qualifiedMinCount 1; sh:deactivated true; sh:qualifiedValueShapesDisjoint true . '+leaf,
    ]
    call(binary,db,'dataset-update','-',body='CREATE GRAPH <urn:badRules>')
    for i,profile in enumerate(invalid):
        call(binary,db,'dataset-update','-',body='CLEAR GRAPH <urn:badRules>; '+f'INSERT DATA {{ GRAPH <urn:badRules> {{ {profile} }} }}')
        r=call(binary,db,'dataset-validate','<urn:live>','<urn:badRules>',code=1)
        assert not r.stdout and 'unsupported or invalid SHACL shapes' in r.stderr,(i,r.stderr)
    head=(db/'HEAD').read_bytes()
    refused=call(binary,db,'dataset-update','-','--validate','<urn:live>','<urn:badRules>',code=1,
                 body='INSERT DATA { GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not refused.stdout and (db/'HEAD').read_bytes()==head

    # Both q bounds use one leaf evaluation per value; 64*4*64KiB=16MiB.
    # Leaf fails on IRI kind before class checks, yet all work must count.
    long='"'+'x'*65534+'"'; longer='"'+'x'*65535+'"'
    assert len(long)==65536 and len(longer)==65537
    nodes=' '.join(f'<urn:b:{i}>' for i in range(63))+' <urn:zz>'
    call(binary,db,'dataset-update','-',body=f'''
      INSERT DATA {{ GRAPH <urn:qualifiedBudget> {{
        <urn:qBudget> sh:targetSubjectsOf <urn:p>; sh:path <urn:p>;
            sh:qualifiedValueShape <urn:multiLeaf>; sh:qualifiedMinCount 0; sh:qualifiedMaxCount 0 .
        <urn:multiLeaf> sh:datatype {STRING}; sh:nodeKind sh:IRI; sh:class <urn:A>, <urn:B> .
      }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?s <urn:p> {long} }} }} WHERE {{ VALUES ?s {{ {nodes} }} }}
    ''')
    head=(db/'HEAD').read_bytes()
    assert report_pair(binary,db,'<urn:budget>','<urn:qualifiedBudget>',0)['results']==[]
    over=call(binary,db,'dataset-update','-','--validate','<urn:budget>','<urn:qualifiedBudget>',code=1,
              body=f'DELETE DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:p> {long} }} }}; '
                   f'INSERT DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:p> {longer} }} GRAPH <urn:extra> {{ <urn:x> <urn:p> <urn:y> }} }}')
    assert not over.stdout and 'numeric checks exceed the supported byte budget' in over.stderr
    assert (db/'HEAD').read_bytes()==head
    print(f'SHACL qualified cardinality: {len(expected)} exact findings, {len(invalid)} malformed profiles, graph scope, guard and shared leaf budget')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary',type=Path)
    parser.add_argument('--jena-home',type=Path)
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        shacl_qualified(args.binary.resolve(),Path(tmp)/'qualified',args.jena_home)
