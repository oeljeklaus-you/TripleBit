"""Exact SHACL 1.0 bounded qualified sibling exclusion and budget oracle."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, RULES
from shacl_or_reference import STRING
from shacl_and_xone_reference import report_pair
from shacl_w3c_fixtures import compare_jena


def fixture():
    # Parent shapes need not target the current focus. Sibling sets are
    # derived from the exact shapes graph, across all parents of Q.
    shapes = f"""
      <urn:A> sh:class <urn:ClassA> .
      <urn:B> sh:class <urn:ClassB> .
      <urn:C> sh:class <urn:ClassC> .
      <urn:D> sh:class <urn:ClassD> .
      <urn:Disabled> sh:datatype {STRING}; sh:deactivated true .
      <urn:q> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
          sh:qualifiedMinCount 2; sh:qualifiedValueShapesDisjoint true; sh:message "Exclusive A" .
      <urn:sameA> sh:path <urn:p>; sh:qualifiedValueShape <urn:A>; sh:qualifiedMinCount 0 .
      <urn:b> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:B>;
          sh:qualifiedMaxCount 0; sh:qualifiedValueShapesDisjoint true .
      <urn:bDup> sh:path <urn:p>; sh:qualifiedValueShape <urn:B>; sh:qualifiedMinCount 0 .
      <urn:c> sh:path <urn:p>; sh:qualifiedValueShape <urn:C>; sh:qualifiedMinCount 0; sh:deactivated true .
      <urn:parent1> sh:property <urn:q>, <urn:sameA>, <urn:b> .
      <urn:parent2> sh:property <urn:q>, <urn:c>, <urn:bDup>; sh:deactivated true .
      <urn:unrelatedA> sh:path <urn:p>; sh:qualifiedValueShape <urn:A>; sh:qualifiedMinCount 0 .
      <urn:unrelatedD> sh:path <urn:p>; sh:qualifiedValueShape <urn:D>; sh:qualifiedMinCount 0 .
      <urn:unrelatedParent> sh:property <urn:unrelatedA>, <urn:unrelatedD> .
      <urn:direct> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
          sh:qualifiedMaxCount 2; sh:qualifiedValueShapesDisjoint true .
      <urn:inactive> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
          sh:qualifiedMaxCount 0; sh:qualifiedValueShapesDisjoint true; sh:deactivated true .
      <urn:qDisabledSibling> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
          sh:qualifiedMinCount 1; sh:qualifiedValueShapesDisjoint true .
      <urn:disabledSibling> sh:path <urn:p>; sh:qualifiedValueShape <urn:Disabled>; sh:qualifiedMinCount 0 .
      <urn:disabledParent> sh:property <urn:qDisabledSibling>, <urn:disabledSibling> .
      <urn:qDisabledOwn> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:Disabled>;
          sh:qualifiedMaxCount 2; sh:qualifiedValueShapesDisjoint true .
      <urn:siblingForDisabled> sh:path <urn:p>; sh:qualifiedValueShape <urn:B>; sh:qualifiedMinCount 0 .
      <urn:otherParent> sh:property <urn:qDisabledOwn>, <urn:siblingForDisabled> .
      <urn:inverseQ> sh:targetNode <urn:inv>; sh:path [ sh:inversePath <urn:edge> ];
          sh:qualifiedValueShape <urn:A>; sh:qualifiedMinCount 2; sh:qualifiedValueShapesDisjoint true .
      <urn:inverseSibling> sh:path <urn:p>; sh:qualifiedValueShape <urn:B>; sh:qualifiedMinCount 0 .
      <urn:inverseParent> sh:property <urn:inverseQ>, <urn:inverseSibling> .
      <urn:plain> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
          sh:qualifiedMaxCount 2; sh:qualifiedValueShapesDisjoint false .
      <urn:plainParent> sh:property <urn:plain>, <urn:unrelatedD> .
    """
    data = """
      <urn:f> <urn:p> <urn:aonly>, <urn:ab>, <urn:ac>, <urn:bonly>, <urn:none> .
      <urn:aonly> a <urn:ClassA>, <urn:ClassD> .
      <urn:ab> a <urn:ClassA>, <urn:ClassB> .
      <urn:ac> a <urn:ClassA>, <urn:ClassC> .
      <urn:bonly> a <urn:ClassB> .
      <urn:aonly> <urn:edge> <urn:inv> .
      <urn:ab> <urn:edge> <urn:inv> .
      <urn:bonly> <urn:edge> <urn:inv> .
    """
    # Independent oracle: A-only (one), count B-only under B own (one),
    # direct/false count three As, disabled sibling excludes everything,
    # disabled own matches all five except two Bs. Inverse A-only one.
    expected = sorted([
        ('<urn:q>', '<urn:f>', '<urn:p>', 'qualifiedMinCount', 1, 2, '<urn:A>'),
        ('<urn:b>', '<urn:f>', '<urn:p>', 'qualifiedMaxCount', 1, 0, '<urn:B>'),
        ('<urn:direct>', '<urn:f>', '<urn:p>', 'qualifiedMaxCount', 3, 2, '<urn:A>'),
        ('<urn:plain>', '<urn:f>', '<urn:p>', 'qualifiedMaxCount', 3, 2, '<urn:A>'),
        ('<urn:qDisabledSibling>', '<urn:f>', '<urn:p>', 'qualifiedMinCount', 0, 1, '<urn:A>'),
        ('<urn:qDisabledOwn>', '<urn:f>', '<urn:p>', 'qualifiedMaxCount', 3, 2, '<urn:Disabled>'),
        ('<urn:inverseQ>', '<urn:inv>', '_:inverse', 'qualifiedMinCount', 1, 2, '<urn:A>'),
    ])
    return shapes,data,expected


def roster(n, split=False, duplicate=False):
    """One qualification plus n distinct sibling leaf resources."""
    leaves='\n'.join(f'<urn:s{i}> sh:class <urn:Unused{i}> .' for i in range(n))
    props='\n'.join(f'<urn:p{i}> sh:path <urn:p>; sh:qualifiedValueShape <urn:s{i}>; sh:qualifiedMinCount 0 .' for i in range(n))
    all_props=[f'<urn:p{i}>' for i in range(n)]
    if duplicate:
        # Multiple properties referencing the exact same resource must
        # not consume several sibling slots.
        props+='\n'+'\n'.join(f'<urn:dup{i}> sh:path <urn:p>; sh:qualifiedValueShape <urn:s0>; sh:qualifiedMinCount 0 .'
                               for i in range(9))
        all_props.extend(f'<urn:dup{i}>' for i in range(9))
    if split:
        parents=(f'<urn:parent1> sh:property <urn:q>, {", ".join(all_props[:5])} .\n'
                 f'<urn:parent2> sh:property <urn:q>, {", ".join(all_props[5:])} .')
    else:
        parents=f'<urn:parent> sh:property <urn:q>, {", ".join(all_props)} .'
    return f"""
      <urn:A> sh:class <urn:ClassA> .
      <urn:q> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
           sh:qualifiedMinCount 1; sh:qualifiedValueShapesDisjoint true .
      {leaves}
      {props}
      {parents}
    """


def shacl_qualified_disjoint(binary,db,jena_home=None):
    shapes,data,expected=fixture()
    call(binary,db,'dataset-create')
    stale=json.loads(call(binary,db,'dataset-list','--json').stdout)['version']
    call(binary,db,'dataset-update','-',body=f"""
      INSERT DATA {{
        {data}
        GRAPH {RULES} {{ {shapes} }}
        GRAPH <urn:archive> {{ <urn:aonly> a <urn:ClassB>, <urn:ClassC> . <urn:good> a <urn:ClassB> . }}
        GRAPH <urn:capRules> {{ {roster(8,duplicate=True)} }}
        GRAPH <urn:live> {{ <urn:f> <urn:p> <urn:good> . <urn:good> a <urn:ClassA> . }}
        GRAPH <urn:liveRules> {{
          <urn:A> sh:class <urn:ClassA> .
          <urn:B> sh:class <urn:ClassB> .
          <urn:q> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
              sh:qualifiedMinCount 1; sh:qualifiedMaxCount 1; sh:qualifiedValueShapesDisjoint true .
          <urn:s> sh:path <urn:p>; sh:qualifiedValueShape <urn:B>; sh:qualifiedMinCount 0 .
          <urn:parent> sh:property <urn:q>, <urn:s> .
        }}
      }}
    """)
    def verify_native(rules):
        report=report_pair(binary,db,'DEFAULT',rules,3)
        inverse=call(binary,db,'dataset-query','-','--graph',rules,
                     body='SELECT ?p { <urn:inverseQ> sh:path ?p }').stdout.strip()
        assert inverse.startswith('_:')
        actual=[]
        for r in report['results']:
            is_inverse=r['shape']=='<urn:inverseQ>'
            if is_inverse:
                assert r['path']==inverse and r['inverse_predicate']=='<urn:edge>'
            assert 'value' not in r and 'length' not in r and 'comparison_value' not in r
            assert r.get('messages',[])==(['"Exclusive A"'] if r['shape']=='<urn:q>' else [])
            actual.append((r['shape'],r['focus'],'_:inverse' if is_inverse else r['path'],r['constraint'],
                           r['count'],r['bound'],r['expected']))
        assert sorted(actual)==expected,(actual,expected)
    verify_native(RULES)
    if jena_home:
        # Jena 5.4.0's untyped full fixture previously threw a null
        # sibling Shape NPE; adding only explicit NodeShape type to C
        # (referenced solely through a disabled sibling property/parent)
        # makes the same valid shape discoverable by the reference.
        # W3C §2.1 already defines original C via its constraint/reference.
        # Keep the untyped full native fixture and independently validate
        # the equivalent explicitly typed variant with both native readers.
        typed = shapes + "\n<urn:C> a sh:NodeShape .\n"
        call(binary,db,'dataset-update','-',body=f'INSERT DATA {{ GRAPH <urn:typedRules> {{ {typed} }} }}')
        verify_native('<urn:typedRules>')
        with TemporaryDirectory() as tmp:
            sp,dp=Path(tmp)/'disjoint-shapes.ttl',Path(tmp)/'disjoint-data.ttl'
            sp.write_text('@prefix sh: <http://www.w3.org/ns/shacl#> .\n'+typed);dp.write_text(data)
            want=sorted((shape,focus,path,kind,None) for shape,focus,path,kind,_,_,_ in expected)
            def normalize(rows):
                out=[]
                for shape,focus,path,kind,value in rows:
                    if shape=='<urn:inverseQ>':
                        assert path.startswith('_:')
                        path='_:inverse'
                    out.append((shape,focus,path,kind,value))
                return sorted(out)
            compare_jena(jena_home,sp,dp,(False,want),normalize=normalize)
    # Exactly eight distinct siblings and nine additional property
    # references to one same sibling resource still conform.
    assert report_pair(binary,db,'DEFAULT','<urn:capRules>',0)['results']==[]

    call(binary,db,'dataset-update','-',body='CREATE GRAPH <urn:badRules>')
    # Nine distinct others in one parent and union across two parents
    # (each individually under the cap) must both fail closed.
    for i,profile in enumerate((roster(9),roster(9,split=True))):
        call(binary,db,'dataset-update','-',body='CLEAR GRAPH <urn:badRules>; '+
             f'INSERT DATA {{ GRAPH <urn:badRules> {{ {profile} }} }}')
        fail=call(binary,db,'dataset-validate','DEFAULT','<urn:badRules>',code=1)
        assert not fail.stdout and 'eight distinct leaf limit' in fail.stderr,(i,fail.stderr)
    head=(db/'HEAD').read_bytes()
    bad=call(binary,db,'dataset-update','-','--validate','DEFAULT','<urn:badRules>',code=1,
             body='INSERT DATA { GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not bad.stdout and (db/'HEAD').read_bytes()==head
    # Malformed/nested sibling cannot be accepted just because parent
    # or sibling property is disabled; previous leaf profile still applies.
    invalid=roster(1)+' <urn:s0> sh:not <urn:A> . <urn:p0> sh:deactivated true . <urn:parent> sh:deactivated true .'
    call(binary,db,'dataset-update','-',body='CLEAR GRAPH <urn:badRules>; '+
         f'INSERT DATA {{ GRAPH <urn:badRules> {{ {invalid} }} }}')
    r=call(binary,db,'dataset-validate','DEFAULT','<urn:badRules>',code=1)
    assert not r.stdout and 'unsupported or invalid SHACL shapes' in r.stderr

    assert report_pair(binary,db,'<urn:live>','<urn:liveRules>',0)['results']==[]
    head=(db/'HEAD').read_bytes();before=call(binary,db,'dataset-export','nquads').stdout
    reject=call(binary,db,'dataset-update','-','--validate','<urn:live>','<urn:liveRules>',code=3,
                body='INSERT DATA { GRAPH <urn:live> { <urn:good> a <urn:ClassB> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not reject.stdout and json.loads(reject.stderr)['results']==[
        {'shape':'<urn:q>','focus':'<urn:f>','path':'<urn:p>','constraint':'qualifiedMinCount',
         'count':0,'bound':1,'expected':'<urn:A>'}]
    assert (db/'HEAD').read_bytes()==head and call(binary,db,'dataset-export','nquads').stdout==before
    assert not call(binary,db,'dataset-validate','<urn:live>','<urn:liveRules>','--expect-version',stale,code=4).stdout
    call(binary,db,'dataset-update','-','--validate','<urn:live>','<urn:liveRules>',
         body='INSERT DATA { GRAPH <urn:live> { <urn:f> <urn:p> <urn:overlap> . <urn:overlap> a <urn:ClassA>, <urn:ClassB> } }')
    assert (db/'HEAD').read_bytes()!=head and report_pair(binary,db,'<urn:live>','<urn:liveRules>',0)['results']==[]

    # 64*4*64KiB = 16MiB. Own IRI leaf false, first sibling string
    # true, last sibling two class checks false. Both conditions that
    # already determine exclusion may not skip later shared work.
    long='"'+'x'*65534+'"';longer='"'+'x'*65535+'"'
    nodes=' '.join(f'<urn:b:{i}>' for i in range(63))+' <urn:zz>'
    call(binary,db,'dataset-update','-',body=f'''
      INSERT DATA {{ GRAPH <urn:budgetRules> {{
        <urn:own> sh:nodeKind sh:IRI .
        <urn:aFirst> sh:datatype {STRING} .
        <urn:zLast> sh:class <urn:X>, <urn:Y> .
        <urn:q> sh:targetSubjectsOf <urn:p>; sh:path <urn:p>; sh:qualifiedValueShape <urn:own>;
            sh:qualifiedMinCount 0; sh:qualifiedMaxCount 0; sh:qualifiedValueShapesDisjoint true .
        <urn:s1> sh:path <urn:p>; sh:qualifiedValueShape <urn:aFirst>; sh:qualifiedMinCount 0 .
        <urn:s2> sh:path <urn:p>; sh:qualifiedValueShape <urn:zLast>; sh:qualifiedMinCount 0 .
        <urn:parent> sh:property <urn:q>, <urn:s1>, <urn:s2> .
      }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?s <urn:p> {long} }} }} WHERE {{ VALUES ?s {{ {nodes} }} }}
    ''')
    assert len(long)==65536 and len(longer)==65537
    head=(db/'HEAD').read_bytes()
    assert report_pair(binary,db,'<urn:budget>','<urn:budgetRules>',0)['results']==[]
    over=call(binary,db,'dataset-update','-','--validate','<urn:budget>','<urn:budgetRules>',code=1,
              body=f'DELETE DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:p> {long} }} }}; '
                   f'INSERT DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:p> {longer} }} GRAPH <urn:extra> {{ <urn:x> <urn:p> <urn:y> }} }}')
    assert not over.stdout and 'numeric checks exceed the supported byte budget' in over.stderr
    assert (db/'HEAD').read_bytes()==head
    print(f'SHACL qualified disjoint: {len(expected)} exact count findings, eight-sibling cap, union/dedup, guards and full sibling budget')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary',type=Path)
    parser.add_argument('--jena-home',type=Path)
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        shacl_qualified_disjoint(args.binary.resolve(),Path(tmp)/'disjoint',args.jena_home)
