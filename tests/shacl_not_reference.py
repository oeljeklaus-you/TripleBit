"""Exact SHACL 1.0 leaf negation with independent expected RDF findings."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, project, validate, RULES, term
from shacl_or_reference import rdf_list, RDF, RDFS, STRING
from shacl_and_xone_reference import report_pair
from shacl_w3c_fixtures import compare_jena


def fixture():
    shapes = f"""
      <urn:stringLeaf> sh:datatype {STRING} .
      <urn:blockedLeaf> sh:class <urn:Blocked> .
      <urn:bothLeaf> sh:class <urn:Blocked>, <urn:Restricted>; sh:nodeKind sh:IRI .
      <urn:iriLeaf> sh:nodeKind sh:IRI .
      <urn:disabledLeaf> sh:datatype {STRING}; sh:deactivated true .
      <urn:notClass> sh:targetNode <urn:focus>, <urn:missing>; sh:path <urn:p>;
          sh:not <urn:blockedLeaf>; sh:message "Blocked value" .
      <urn:notBoth> sh:targetNode <urn:focus>; sh:path <urn:p>; sh:not <urn:bothLeaf> .
      <urn:notString> sh:targetNode <urn:focus>; sh:path <urn:p>;
          sh:not <urn:stringLeaf>; sh:or <urn:orList> .
      <urn:notDisabled> sh:targetNode <urn:focus>; sh:path <urn:p>; sh:not <urn:disabledLeaf> .
      <urn:inactive> sh:targetNode <urn:focus>; sh:path <urn:p>; sh:not <urn:stringLeaf>; sh:deactivated true .
      <urn:direct> sh:targetNode <urn:blocked>, <urn:unblocked>, "text", {term('3','integer')};
          sh:not <urn:iriLeaf> .
      {rdf_list('urn:orList', ['<urn:stringLeaf>', '<urn:iriLeaf>'])}
    """
    data = f"""
      <urn:focus> <urn:p> "text", {term('3','integer')}, <urn:blocked>,
          <urn:restricted>, <urn:subclass>, <urn:unblocked> .
      <urn:blocked> a <urn:Blocked> .
      <urn:restricted> a <urn:Blocked>, <urn:Restricted> .
      <urn:subclass> a <urn:Sub>, <urn:Restricted> .
      <urn:Sub> <{RDFS}subClassOf> <urn:Blocked> .
    """
    text, integer = '"text"', term('3','integer')
    blocked, restricted, subclass, unblocked = [f'<urn:{x}>' for x in ('blocked','restricted','subclass','unblocked')]
    expected = [
        *[('<urn:notClass>', '<urn:focus>', '<urn:p>', 'not', v) for v in (blocked,restricted,subclass)],
        *[('<urn:notBoth>', '<urn:focus>', '<urn:p>', 'not', v) for v in (restricted,subclass)],
        ('<urn:notString>', '<urn:focus>', '<urn:p>', 'not', text),
        ('<urn:notString>', '<urn:focus>', '<urn:p>', 'or', integer),
        *[('<urn:notDisabled>', '<urn:focus>', '<urn:p>', 'not', v)
          for v in (text, integer, blocked, restricted, subclass, unblocked)],
        *[('<urn:direct>', v, None, 'not', v) for v in (blocked, unblocked)],
    ]
    return shapes, data, sorted(expected)


def shacl_not(binary, db, jena_home=None):
    shapes, data, expected = fixture()
    call(binary, db, 'dataset-create')
    stale = json.loads(call(binary, db, 'dataset-list', '--json').stdout)['version']
    call(binary, db, 'dataset-update', '-', body=f"""
      INSERT DATA {{
        {data}
        GRAPH <urn:archive> {{ <urn:unblocked> a <urn:Blocked>, <urn:Restricted> . <urn:ok> a <urn:Blocked> . }}
        GRAPH {RULES} {{ {shapes} }}
        GRAPH <urn:blankData> {{ <urn:s> <urn:p> _:v . }}
        GRAPH <urn:blankRules> {{
          <urn:blank> sh:targetNode <urn:s>; sh:path <urn:p>;
             sh:not [ sh:nodeKind sh:BlankNode ] .
        }}
        GRAPH <urn:live> {{ <urn:s> <urn:p> <urn:good> . <urn:good> a <urn:Other> . }}
        GRAPH <urn:liveRules> {{
          <urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; sh:not <urn:n> .
          <urn:n> sh:class <urn:Blocked> .
        }}
      }}
    """)
    report = validate(binary, db, 'DEFAULT', 3)
    assert project(report) == expected, (project(report), expected)
    heads = {'<urn:notClass>': '<urn:blockedLeaf>', '<urn:notBoth>': '<urn:bothLeaf>',
             '<urn:notString>': '<urn:stringLeaf>', '<urn:notDisabled>': '<urn:disabledLeaf>',
             '<urn:direct>': '<urn:iriLeaf>'}
    for row in report['results']:
        assert row['expected'] == ('<urn:orList>' if row['constraint'] == 'or' else heads[row['shape']]), row
        assert row.get('messages', []) == (['"Blocked value"'] if row['shape'] == '<urn:notClass>' else []), row
    if jena_home:
        with TemporaryDirectory() as tmp:
            sp, dp = Path(tmp)/'not-shapes.ttl', Path(tmp)/'not-data.ttl'
            sp.write_text('@prefix sh: <http://www.w3.org/ns/shacl#> .\n' + shapes)
            dp.write_text(data)
            compare_jena(jena_home, sp, dp, (False, expected))

    blank = report_pair(binary, db, '<urn:blankData>', '<urn:blankRules>', 3)
    value = call(binary, db, 'dataset-query', '-', '--graph', '<urn:blankData>',
                 body='SELECT ?v { <urn:s> <urn:p> ?v }').stdout.strip()
    shape = call(binary, db, 'dataset-query', '-', '--graph', '<urn:blankRules>',
                 body='SELECT ?leaf { <urn:blank> sh:not ?leaf }').stdout.strip()
    assert value.startswith('_:') and shape.startswith('_:')
    assert blank['results'] == [{'shape':'<urn:blank>','focus':'<urn:s>','path':'<urn:p>',
                                 'constraint':'not','value':value,'expected':shape}]

    assert report_pair(binary, db, '<urn:live>', '<urn:liveRules>', 0)['results'] == []
    head = (db/'HEAD').read_bytes()
    before = call(binary, db, 'dataset-export', 'nquads').stdout
    rejected = call(binary, db, 'dataset-update', '-', '--validate', '<urn:live>', '<urn:liveRules>', code=3,
                    body='INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:bad> . <urn:bad> a <urn:Blocked> } '
                         'GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not rejected.stdout
    assert json.loads(rejected.stderr)['results'] == [{'shape':'<urn:r>','focus':'<urn:s>','path':'<urn:p>',
                                                       'constraint':'not','value':'<urn:bad>','expected':'<urn:n>'}]
    assert (db/'HEAD').read_bytes() == head and call(binary, db, 'dataset-export', 'nquads').stdout == before
    pin = call(binary, db, 'dataset-validate', '<urn:live>', '<urn:liveRules>', '--expect-version', stale, code=4)
    assert not pin.stdout
    call(binary, db, 'dataset-update', '-', '--validate', '<urn:live>', '<urn:liveRules>',
         body='INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:ok> } }')
    # ok is Blocked only in the archive, not the selected live data.
    assert (db/'HEAD').read_bytes() != head and report_pair(binary, db, '<urn:live>', '<urn:liveRules>', 0)['results'] == []

    rule = '<urn:r> sh:targetNode <urn:s>; sh:not <urn:n> .'
    leaf = f'<urn:n> sh:datatype {STRING} .'
    invalid = [
        '<urn:r> sh:targetNode <urn:s>; sh:not "literal" .',
        rule,
        rule + '<urn:n> a sh:NodeShape .',
        rule + leaf + ' <urn:r> sh:not <urn:m> . <urn:m> sh:nodeKind sh:IRI .',
        rule + leaf + ' <urn:n> sh:targetNode <urn:s> .',
        rule + leaf + ' <urn:n> sh:path <urn:p> .',
        rule + leaf + ' <urn:n> a sh:PropertyShape .',
        rule + leaf + ' <urn:n> sh:minLength 1 .',
        rule + leaf + ' <urn:n> sh:minLength 1; sh:deactivated true .',
        rule + leaf + ' <urn:r> sh:deactivated true . <urn:n> sh:hasValue <urn:x> .',
        rule + leaf + ' <urn:n> sh:not <urn:n> .',
        rule + leaf + ' <urn:n> sh:not <urn:m> . <urn:m> sh:nodeKind sh:IRI .',
        rule + leaf + ' <urn:n> sh:message "hidden" .',
        rule + leaf + f' <urn:n> sh:and <urn:list> . <urn:m> sh:nodeKind sh:IRI . <urn:o> sh:nodeKind sh:Literal . {rdf_list("urn:list",["<urn:m>","<urn:o>"])}',
        rule + f'<urn:n> <{RDF}first> <urn:m>; <{RDF}rest> <{RDF}nil> . <urn:m> sh:nodeKind sh:IRI .',
        '<urn:r> sh:targetNode <urn:s>; sh:not <urn:r>; sh:nodeKind sh:IRI .',
    ]
    call(binary, db, 'dataset-update', '-', body='CREATE GRAPH <urn:badRules>')
    for i, profile in enumerate(invalid):
        call(binary, db, 'dataset-update', '-', body='CLEAR GRAPH <urn:badRules>; '+
             f'INSERT DATA {{ GRAPH <urn:badRules> {{ {profile} }} }}')
        denied = call(binary, db, 'dataset-validate', '<urn:live>', '<urn:badRules>', code=1)
        assert not denied.stdout and 'unsupported or invalid SHACL shapes' in denied.stderr, (i, denied.stderr)
    head = (db/'HEAD').read_bytes()
    denied = call(binary, db, 'dataset-update', '-', '--validate', '<urn:live>', '<urn:badRules>', code=1,
                  body='INSERT DATA { GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not denied.stdout and (db/'HEAD').read_bytes() == head

    # 64*4*64KiB = 16MiB. A valid string matches datatype but cannot
    # match the IRI kind, or either class. NOT already logically succeeds
    # after the failed kind; later class checks still consume their budget.
    long = '"'+'x'*65534+'"'; longer = '"'+'x'*65535+'"'
    assert len(long) == 65536 and len(longer) == 65537
    nodes = ' '.join(f'<urn:b:{i}>' for i in range(63))+' <urn:zz>'
    call(binary, db, 'dataset-update', '-', body=f'''
      INSERT DATA {{ GRAPH <urn:notBudget> {{
        <urn:budgetRule> sh:targetSubjectsOf <urn:p>; sh:path <urn:p>; sh:not <urn:multiLeaf> .
        <urn:multiLeaf> sh:datatype {STRING}; sh:nodeKind sh:IRI; sh:class <urn:A>, <urn:B> .
      }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?s <urn:p> {long} }} }} WHERE {{ VALUES ?s {{ {nodes} }} }}
    ''')
    head = (db/'HEAD').read_bytes()
    assert report_pair(binary, db, '<urn:budget>', '<urn:notBudget>', 0)['results'] == []
    over = call(binary, db, 'dataset-update', '-', '--validate', '<urn:budget>', '<urn:notBudget>', code=1,
                body=f'DELETE DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:p> {long} }} }}; '
                     f'INSERT DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:p> {longer} }} '
                     'GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not over.stdout and 'numeric checks exceed the supported byte budget' in over.stderr
    assert (db/'HEAD').read_bytes() == head
    print(f'SHACL sh:not: {len(expected)} exact outer findings, {len(invalid)} invalid profiles, graph scope, guard and full leaf budget')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--jena-home', type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        shacl_not(args.binary.resolve(), Path(tmp)/'not', args.jena_home)
