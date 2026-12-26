"""Bounded SHACL 1.0 leaf AND/XONE, independent typed finding oracle."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, project, validate, RULES
from shacl_or_reference import rdf_list, RDF, RDFS, STRING
from shacl_w3c_fixtures import compare_jena


def fixture():
    # Four leaves test every truth count 0..4 and graph-local subclass
    # membership. The independent expected sets below do not call native
    # truth evaluation or the shared leaf matcher.
    leaves = ['<urn:iri>', '<urn:a>', '<urn:b>', '<urn:c>']
    shapes = f"""
      <urn:iri> sh:nodeKind sh:IRI .
      <urn:a> sh:class <urn:A> .
      <urn:b> sh:class <urn:B> .
      <urn:c> sh:class <urn:C> .
      <urn:literal> sh:datatype {STRING} .
      <urn:conj> sh:class <urn:A>, <urn:B>; sh:nodeKind sh:IRI .
      <urn:disabled> sh:datatype {STRING}; sh:deactivated true .
      <urn:all> sh:targetNode <urn:focus>, <urn:missing>; sh:path <urn:p>;
          sh:or <urn:list>; sh:and <urn:list>; sh:xone <urn:list>;
          sh:message "Logical finding" .
      <urn:reverse> sh:targetNode <urn:focus>; sh:path <urn:p>;
          sh:and <urn:rev>; sh:xone <urn:rev> .
      <urn:conjunction> sh:targetNode <urn:focus>; sh:path <urn:p>;
          sh:xone <urn:conjList> .
      <urn:direct> sh:targetNode <urn:one>, <urn:two>, "none";
          sh:and <urn:list>; sh:xone <urn:list> .
      <urn:deactivation> sh:targetNode <urn:focus>; sh:path <urn:p>;
          sh:and <urn:disabledList>; sh:xone <urn:disabledList> .
      <urn:inactive> sh:targetNode <urn:focus>; sh:path <urn:p>;
          sh:and <urn:list>; sh:xone <urn:list>; sh:deactivated true .
      {rdf_list('urn:list', leaves)}
      {rdf_list('urn:rev', leaves[::-1])}
      {rdf_list('urn:conjList', ['<urn:literal>', '<urn:conj>'])}
      {rdf_list('urn:disabledList', ['<urn:disabled>', '<urn:iri>'])}
    """
    data = f"""
      <urn:focus> <urn:p> "none", <urn:one>, <urn:two>, <urn:three>, <urn:four> .
      <urn:two> a <urn:A> .
      <urn:three> a <urn:A>, <urn:B> .
      <urn:four> a <urn:SubA>, <urn:B>, <urn:C> .
      <urn:SubA> <{RDFS}subClassOf> <urn:A> .
    """
    none, one, two, three, four = '"none"', '<urn:one>', '<urn:two>', '<urn:three>', '<urn:four>'
    expected = []
    def findings(shape, kind, values):
        expected.extend((f'<urn:{shape}>', '<urn:focus>', '<urn:p>', kind, v) for v in values)
    findings('all', 'or', [none])
    findings('all', 'and', [none, one, two, three])
    findings('all', 'xone', [none, two, three, four])
    findings('reverse', 'and', [none, one, two, three])
    findings('reverse', 'xone', [none, two, three, four])
    findings('conjunction', 'xone', [one, two])
    findings('deactivation', 'and', [none])
    findings('deactivation', 'xone', [one, two, three, four])
    expected.extend(('<urn:direct>', v, None, 'and', v) for v in [none, one, two])
    expected.extend(('<urn:direct>', v, None, 'xone', v) for v in [none, two])
    return shapes, data, sorted(expected)


def report_pair(binary, db, data, shapes, code):
    eager = json.loads(call(binary, db, 'dataset-validate', data, shapes, code=code).stdout)
    disk = json.loads(call(binary, db, 'dataset-validate', data, shapes,
                           '--graph-memory-mib', '8', code=code).stdout)
    assert eager == disk and eager['conforms'] == (code == 0)
    return eager


def shacl_and_xone(binary, db, jena_home=None):
    shapes, data, expected = fixture()
    call(binary, db, 'dataset-create')
    stale = json.loads(call(binary, db, 'dataset-list', '--json').stdout)['version']
    call(binary, db, 'dataset-update', '-', body=f"""
      INSERT DATA {{
        {data}
        GRAPH <urn:archive> {{ <urn:one> a <urn:A>, <urn:B>, <urn:C> . <urn:bad> a <urn:A> . }}
        GRAPH {RULES} {{ {shapes} }}
        GRAPH <urn:blankData> {{ <urn:s> <urn:p> _:v . }}
        GRAPH <urn:blankRules> {{
          <urn:blank> sh:targetNode <urn:s>; sh:path <urn:p>;
             sh:and ([ sh:nodeKind sh:BlankNode ] [ sh:nodeKind sh:IRI ]);
             sh:xone ([ sh:nodeKind sh:BlankNode ] [ sh:nodeKind sh:BlankNodeOrIRI ]) .
        }}
        GRAPH <urn:live> {{ <urn:s> <urn:p> <urn:good> . <urn:good> a <urn:A> . }}
        GRAPH <urn:liveRules> {{
          <urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; sh:and <urn:andList>; sh:xone <urn:xoneList> .
          <urn:a> sh:class <urn:A> . <urn:b> sh:class <urn:B> . <urn:iri> sh:nodeKind sh:IRI .
          {rdf_list('urn:andList', ['<urn:iri>', '<urn:a>'])}
          {rdf_list('urn:xoneList', ['<urn:a>', '<urn:b>'])}
        }}
      }}
    """)
    report = validate(binary, db, 'DEFAULT', 3)
    assert project(report) == expected, (project(report), expected)
    heads = {'<urn:all>': '<urn:list>', '<urn:reverse>': '<urn:rev>', '<urn:conjunction>': '<urn:conjList>',
             '<urn:direct>': '<urn:list>', '<urn:deactivation>': '<urn:disabledList>'}
    for row in report['results']:
        assert row['expected'] == heads[row['shape']], row
        assert row.get('messages', []) == (['"Logical finding"'] if row['shape'] == '<urn:all>' else []), row
    if jena_home:
        with TemporaryDirectory() as tmp:
            shape_file, data_file = Path(tmp) / 'logical-shapes.ttl', Path(tmp) / 'logical-data.ttl'
            shape_file.write_text('@prefix sh: <http://www.w3.org/ns/shacl#> .\n' + shapes)
            data_file.write_text(data)
            compare_jena(jena_home, shape_file, data_file, (False, expected))

    blank = report_pair(binary, db, '<urn:blankData>', '<urn:blankRules>', 3)
    value = call(binary, db, 'dataset-query', '-', '--graph', '<urn:blankData>',
                 body='SELECT ?v { <urn:s> <urn:p> ?v }').stdout.strip()
    assert value.startswith('_:')
    assert len(blank['results']) == 2
    for row, kind in zip(blank['results'], ('and', 'xone')):
        head = call(binary, db, 'dataset-query', '-', '--graph', '<urn:blankRules>',
                    body=f'SELECT ?head {{ <urn:blank> sh:{kind} ?head }}').stdout.strip()
        assert head.startswith('_:')
        assert row == {'shape': '<urn:blank>', 'focus': '<urn:s>', 'path': '<urn:p>',
                       'constraint': kind, 'value': value, 'expected': head}, row

    assert report_pair(binary, db, '<urn:live>', '<urn:liveRules>', 0)['results'] == []
    head = (db/'HEAD').read_bytes()
    before = call(binary, db, 'dataset-export', 'nquads').stdout
    for mark, rows in [
        ('<urn:bad>', [('and', '<urn:andList>'), ('xone', '<urn:xoneList>')]),
        ('<urn:good>', [('xone', '<urn:xoneList>')]),
    ]:
        invalid = (f'<urn:s> <urn:p> {mark} .' if mark == '<urn:bad>' else f'{mark} a <urn:B> .')
        result = call(binary, db, 'dataset-update', '-', '--validate', '<urn:live>', '<urn:liveRules>', code=3,
                      body=f'INSERT DATA {{ GRAPH <urn:live> {{ {invalid} }} GRAPH <urn:extra> {{ <urn:x> <urn:p> <urn:y> }} }}')
        assert not result.stdout
        actual = json.loads(result.stderr)['results']
        assert [(r['constraint'], r['expected']) for r in actual] == rows, actual
        assert all(r['shape'] == '<urn:r>' and r['value'] == mark for r in actual)
        assert (db/'HEAD').read_bytes() == head
        assert call(binary, db, 'dataset-export', 'nquads').stdout == before
    pin = call(binary, db, 'dataset-validate', '<urn:live>', '<urn:liveRules>', '--expect-version', stale, code=4)
    assert not pin.stdout
    call(binary, db, 'dataset-update', '-', '--validate', '<urn:live>', '<urn:liveRules>',
         body='INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:ok> . <urn:ok> a <urn:A> } }')
    assert (db/'HEAD').read_bytes() != head and report_pair(binary, db, '<urn:live>', '<urn:liveRules>', 0)['results'] == []

    common = f'<urn:a> sh:datatype {STRING} . <urn:b> sh:nodeKind sh:IRI .'
    good_list = rdf_list('urn:list', ['<urn:a>', '<urn:b>'])
    invalid_count = 0
    call(binary, db, 'dataset-update', '-', body='CREATE GRAPH <urn:badRules>')
    for kind in ('and', 'xone'):
        rule = f'<urn:badRule> sh:targetNode <urn:s>; sh:{kind} <urn:list> .'
        invalid = [
            common + rdf_list('urn:list', ['<urn:a>']),
            common + rdf_list('urn:list', ['<urn:a>', '<urn:a>']),
            common + rdf_list('urn:list', ['<urn:a>', '<urn:missing>']),
            common + rdf_list('urn:list', ['<urn:a>', '"literal"']),
            common + f'<urn:list> <{RDF}first> <urn:a>; <{RDF}rest> <urn:list> .',
            common + f'<urn:list> <{RDF}first> <urn:a> .',
            common + good_list + ' <urn:b> sh:targetNode <urn:s> .',
            common + good_list + ' <urn:b> sh:path <urn:p> .',
            common + good_list + ' <urn:b> sh:hasValue <urn:v> .',
            common + good_list + ' <urn:b> sh:minLength 1; sh:deactivated true .',
            common + good_list + f' <urn:b> sh:{kind} <urn:list> .',
            common + good_list + ' <urn:b> sh:or <urn:list> .',
            common + good_list + ' <urn:badRule> sh:deactivated true . <urn:b> sh:minLength 1 .',
            common + good_list + f' <urn:badRule> sh:{kind} <urn:other> .',
            common + '<urn:c> sh:class <urn:C> . <urn:d> sh:class <urn:D> . <urn:e> sh:class <urn:E> .' +
                rdf_list('urn:list', ['<urn:a>', '<urn:b>', '<urn:c>', '<urn:d>', '<urn:e>']),
        ]
        profiles = [rule + rest for rest in invalid] + [f'<urn:badRule> sh:targetNode <urn:s>; sh:{kind} <{RDF}nil> .']
        for i, profile in enumerate(profiles):
            call(binary, db, 'dataset-update', '-', body='CLEAR GRAPH <urn:badRules>; ' +
                 f'INSERT DATA {{ GRAPH <urn:badRules> {{ {profile} }} }}')
            result = call(binary, db, 'dataset-validate', '<urn:live>', '<urn:badRules>', code=1)
            assert not result.stdout and 'unsupported or invalid SHACL shapes' in result.stderr, (kind,i,result.stderr)
            invalid_count += 1
    head = (db/'HEAD').read_bytes()
    denied = call(binary, db, 'dataset-update', '-', '--validate', '<urn:live>', '<urn:badRules>', code=1,
                  body='INSERT DATA { GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
    assert not denied.stdout and (db/'HEAD').read_bytes() == head

    # At 32*8*64KiB the shared lexical budget is exactly 16MiB.
    # For AND the very first leaf is false; for XONE two later
    # leaves match and the fourth still must execute. Neither can
    # return a nonconforming report if a later check overflows.
    long = '"' + 'x'*65534 + '"'; longer = '"' + 'x'*65535 + '"'
    nodes = ' '.join(f'<urn:b:{i}>' for i in range(31)) + ' <urn:zz>'
    assert len(long) == 65536 and len(longer) == 65537
    defs = f'''
      <urn:i> sh:nodeKind sh:IRI; sh:class <urn:A> .
      <urn:s> sh:datatype {STRING}; sh:nodeKind sh:Literal .
      <urn:l> sh:nodeKind sh:Literal; sh:datatype {STRING} .
      <urn:c> sh:class <urn:C>; sh:nodeKind sh:IRI .
      {rdf_list('urn:budgetList', ['<urn:i>','<urn:s>','<urn:l>','<urn:c>'])}
    '''
    call(binary, db, 'dataset-update', '-', body=f'''
      INSERT DATA {{ GRAPH <urn:andBudget> {{
        <urn:budgetRule> sh:targetSubjectsOf <urn:budget>; sh:path <urn:budget>; sh:and <urn:budgetList> . {defs}
      }} GRAPH <urn:xoneBudget> {{
        <urn:budgetRule> sh:targetSubjectsOf <urn:budget>; sh:path <urn:budget>; sh:xone <urn:budgetList> . {defs}
      }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?s <urn:budget> {long} }} }} WHERE {{ VALUES ?s {{ {nodes} }} }}
    ''')
    head = (db/'HEAD').read_bytes()
    for kind in ('and','xone'):
        rule_graph = f'<urn:{kind}Budget>'
        ok = report_pair(binary, db, '<urn:budget>', rule_graph, 3)
        assert len(ok['results']) == 32 and all(r['constraint'] == kind and r['value'] == long for r in ok['results'])
        over = call(binary, db, 'dataset-update', '-', '--validate', '<urn:budget>', rule_graph, code=1,
                    body=f'DELETE DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:budget> {long} }} }}; '
                         f'INSERT DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:budget> {longer} }} '
                         'GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }')
        assert not over.stdout and 'numeric checks exceed the supported byte budget' in over.stderr
        assert (db/'HEAD').read_bytes() == head
    print(f'SHACL sh:and/sh:xone: {len(expected)} exact logical findings, {invalid_count} invalid profiles, guard, graph scope and shared budget')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--jena-home', type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        shacl_and_xone(args.binary.resolve(), Path(tmp)/'logical', args.jena_home)
