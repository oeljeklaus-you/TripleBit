"""Run pinned W3C manifest cases within our explicit data/shapes graph scope."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


FIXTURES = {
    "class-001.ttl": "2b97bf823d10564f5d0ff042e269a47785b569d6",
    "minCount-001.ttl": "680f9c4b871ea5e21909b009085feadc6dbd2ccc",
    "maxCount-001.ttl": "52653dec96b92029345b45b61141d39737f0c579",
    "datatype-ill-formed.ttl": "08611e4989629ef246a73b1a56793969fa18c353",
    "datatype-ill-formed-data.ttl": "e5338afa8b6c130eff455926064f74d1dbee9fc1",
    "datatype-ill-formed-shapes.ttl": "20366326465026a2cd9bf683e600fe42e1a4e679",
}
REQUIRED_FIXTURE = {"hasValue-001.ttl": "ffaa0ebbf2717a8e1a23d360bcad4321dabe57b5"}
LENGTH_FIXTURES = {
    "minLength-001.ttl": "06f286e2eeb37532f5cec662c58e5a0bb1ff32a1",
    "maxLength-001.ttl": "b6d4b48ff425b1aef5d4861d26a6273b413bd4c9",
}
NUMERIC_FIXTURES = {
    "minExclusive-001.ttl": "8c99b43b636e692dcf96f4ff102305c08408f9e0",
    "maxInclusive-001.ttl": "2c5077f0749ad0495391bdd698c67547c53c2448",
    "maxExclusive-001.ttl": "47566a8fa148b4cf40a4434c6732607b073f7ff7",
}
PAIR_PROPERTY_FIXTURES = {
    "equals-001.ttl": "64024cd40d61fccf67d08af5be85cefcbf10389c",
    "disjoint-001.ttl": "8bfc6852d2b8e38281f38a81b1534adc56daa4dc",
}
PAIR_NODE_FIXTURES = {
    "equals-001.ttl": "8f23966b8d57f58f4c58eda7f591b8b4a4290853",
    "disjoint-001.ttl": "d98158ad9e58a131bba83b4fc772094aa9b8237d",
}
CLOSED_FIXTURES = {
    "closed-001.ttl": "6bae9de8c946836328a18dd2cf2d2c004a7ab2e3",
    "closed-002.ttl": "d72eebb49ceb768061f8242a6b7e05863fa17ca9",
}
PATTERN_FIXTURES = {
    "pattern-001.ttl": "2c63ad801062da79a12df0b38a2afe8ab00f7737",
    "pattern-002.ttl": "498c2a3a140d2fa34bf5f4e5d7183708c0eccfa8",
}
LANGUAGE_FIXTURES = {
    "languageIn-001.ttl": "00e9d98b8dce65bc33cdd95bc00e07e303cc13b5",
    "uniqueLang-001.ttl": "ffec0ff0f0a055c63846847a1eb0c3895dbd4a1c",
}
IN_FIXTURE = {"in-001.ttl": "cfd37cfb7e60fcf70ae14f28b6ed44312da05381"}
NODE_KIND_FIXTURE = {"nodeKind-001.ttl": "d40515d0ee082c75b8f448315cebaf555ea63f6f"}
TARGET_FIXTURES = {
    "targetSubjectsOf-001.ttl": "9069f17b009f70ba570109b0cec49f01587a2c80",
    "targetSubjectsOf-002.ttl": "e4adacdc27dcedc5d7f95be4ed4b2a77d1f3cac8",
    "targetObjectsOf-001.ttl": "09eeea6550e38654a449def0373d7dd0c7847373",
}
PREFIX = re.compile(r"^@prefix ([\w-]+):\s*<([^>]+)>\s*\.\s*$", re.M)
TERM = r'(?:<[^>]+>|_:[\w-]+|[\w-]+:[\w-]+|"(?:[^"\\]|\\.)*"(?:\^\^[\w-]+:[\w-]+|@[a-zA-Z0-9-]+)?)'
FIELDS = re.compile(rf"sh:(focusNode|resultPath|sourceShape|sourceConstraintComponent|value)\s+({TERM}|[+-]?[0-9]+)(?=\s|[;.]|$)")


SH = 'http://www.w3.org/ns/shacl#'
XSD = 'http://www.w3.org/2001/XMLSchema#'
TERM = r'(?:<[^>]+>|_:[^\s]+|"(?:[^"\\]|\\.)*"(?:\^\^<[^>]+>|@[a-zA-Z0-9-]+)?)'
PROPERTIES = 'conforms|result|sourceShape|focusNode|resultPath|sourceConstraintComponent|value'
REPORT_FIELD = re.compile(rf'^({TERM})\s+<{re.escape(SH)}({PROPERTIES})>\s+({TERM})\s+\.', re.M)


def project_jena_report(nt):
    subjects = {}
    for subject, predicate, term in REPORT_FIELD.findall(nt):
        if term.startswith('"'):
            term = term.removesuffix(f'^^<{XSD}string>')
        subjects.setdefault(subject, {}).setdefault(predicate, []).append(term)
    root, = [fields for fields in subjects.values() if 'conforms' in fields]
    status, = root['conforms']
    assert status in {f'"true"^^<{XSD}boolean>', f'"false"^^<{XSD}boolean>'}
    results = []
    names = {f'<{SH}{kind}ConstraintComponent>': kind[0].lower() + kind[1:]
             for kind in ('Class', 'Datatype', 'MinCount', 'MaxCount', 'NodeKind', 'In',
                          'HasValue', 'MinLength', 'MaxLength', 'LanguageIn', 'UniqueLang', 'Pattern', 'Closed',
                          'MinInclusive', 'MaxInclusive', 'MinExclusive', 'MaxExclusive', 'Equals', 'Disjoint', 'Or', 'And', 'Xone', 'Not', 'Node', 'QualifiedMinCount', 'QualifiedMaxCount')}
    for result in root.get('result', ()):
        r = subjects[result]
        shape, = r['sourceShape']
        focus, = r['focusNode']
        path, = r.get('resultPath', [None])
        kind, = r['sourceConstraintComponent']
        constraint = names[kind]
        # UniqueLang emits one result per tag. Jena attaches a representative
        # value; the manifest does not require that field or pick a representative.
        has_value = constraint in {'class', 'datatype', 'nodeKind', 'in', 'minLength', 'maxLength',
                                   'languageIn', 'pattern', 'closed', 'minInclusive', 'maxInclusive',
                                   'minExclusive', 'maxExclusive', 'equals', 'disjoint', 'or', 'and', 'xone', 'not', 'node'}
        value, = r['value'] if has_value else [None]
        if value and value.startswith('"') and '@' in value[value.rfind('"') + 1:]:
            i = value.rfind('"') + 1
            value = value[:i] + value[i:].lower()
        results.append((shape, focus, path, constraint, value))
    return (status.startswith('"true"'), sorted(results))


def source(directory, name, *, fixture_hashes=None):
    data = (directory / name).read_bytes()
    blob_id = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    hashes = FIXTURES | TARGET_FIXTURES | NODE_KIND_FIXTURE | IN_FIXTURE | REQUIRED_FIXTURE | LENGTH_FIXTURES | LANGUAGE_FIXTURES | PATTERN_FIXTURES | CLOSED_FIXTURES | NUMERIC_FIXTURES
    assert blob_id == (hashes if fixture_hashes is None else fixture_hashes)[name], (name, blob_id)
    text = data.decode().replace("\r\n", "\n")
    return dict(PREFIX.findall(text)), PREFIX.sub("", text).strip()


def expanded(term, prefixes):
    if re.fullmatch(r"[+-]?[0-9]+", term):
        return f'"{term}"^^<{XSD}integer>'
    if term.startswith(("<", "_:")):
        return term
    if term.startswith('"'):
        end = term.rfind('"') + 1
        if term[end:].startswith('@'):
            return term[:end] + term[end:].lower()
        if "^^" not in term:
            return term
        value, datatype = term.rsplit("^^", 1)
        return value + "^^" + expanded(datatype, prefixes)
    prefix, name = term.split(":", 1)
    return f"<{prefixes[prefix]}{name}>"


def expected(manifest, prefixes):
    assert re.search(r'sh:conforms\s+"false"\^\^xsd:boolean', manifest)
    rules = []
    for result in re.findall(r"sh:result\s*\[(.*?)\]", manifest, re.S):
        terms = {key: expanded(term, prefixes) for key, term in FIELDS.findall(result)}
        kind = terms["sourceConstraintComponent"].split("#")[-1]
        constraint = {"ClassConstraintComponent>": "class", "DatatypeConstraintComponent>": "datatype",
                      "NodeKindConstraintComponent>": "nodeKind", "InConstraintComponent>": "in",
                      "HasValueConstraintComponent>": "hasValue",
                      "MinLengthConstraintComponent>": "minLength", "MaxLengthConstraintComponent>": "maxLength",
                      "PatternConstraintComponent>": "pattern", "ClosedConstraintComponent>": "closed",
                      "MinInclusiveConstraintComponent>": "minInclusive", "MaxInclusiveConstraintComponent>": "maxInclusive",
                      "MinExclusiveConstraintComponent>": "minExclusive", "MaxExclusiveConstraintComponent>": "maxExclusive",
                      "EqualsConstraintComponent>": "equals", "DisjointConstraintComponent>": "disjoint",
                      "OrConstraintComponent>": "or", "AndConstraintComponent>": "and",
                      "XoneConstraintComponent>": "xone", "NotConstraintComponent>": "not",
                      "NodeConstraintComponent>": "node",
                      "QualifiedMinCountConstraintComponent>": "qualifiedMinCount",
                      "QualifiedMaxCountConstraintComponent>": "qualifiedMaxCount",
                      "LanguageInConstraintComponent>": "languageIn", "UniqueLangConstraintComponent>": "uniqueLang",
                      "MinCountConstraintComponent>": "minCount", "MaxCountConstraintComponent>": "maxCount"}[kind]
        rules.append((terms["sourceShape"], terms["focusNode"], terms.get("resultPath"), constraint, terms.get("value")))
    assert rules
    return sorted(rules)


def blank_kind_fixture_rows(rows):
    # This pinned fixture has only one blank graph value per focus.
    # Its identifier differs across engines; keep every result and compare its kind.
    return sorted((shape, focus, path, kind, "_:value" if value and value.startswith("_:") else value)
                  for shape, focus, path, kind, value in rows)


def run(binary, prefixes, data, shapes, manifest, *, normalize=lambda rows: rows):
    definitions = " ".join(f"PREFIX {name}: <{iri}>" for name, iri in prefixes.items())
    with TemporaryDirectory() as work:
        db = Path(work) / "fixture"
        subprocess.run([binary, "dataset-create", db], check=True, timeout=30)
        subprocess.run([binary, "dataset-update", db, "-"], text=True, check=True, timeout=30,
                       input=f"{definitions} INSERT DATA {{ {data} GRAPH <urn:w3c:shapes> {{ {shapes} }} }}")
        result = subprocess.run([binary, "dataset-validate", db, "DEFAULT", "<urn:w3c:shapes>"],
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == 3, (result.returncode, result.stderr)
        report = json.loads(result.stdout)
        assert not report["conforms"]
        actual = sorted((r["shape"], r["focus"], r["path"], r["constraint"], r.get("value")) for r in report["results"])
        want = (False, expected(manifest, prefixes))
    actual = normalize(actual)
    want = (want[0], normalize(want[1]))
    assert (report["conforms"], actual) == want, (actual, want)
    return want


def compare_jena(jena_home, shapes, data, want, *, normalize=lambda rows: rows):
    source = Path(__file__).with_name("ShaclReference.java")
    run = subprocess.run(["java", "--class-path", str(jena_home / "lib" / "*"),
                          source, shapes, data], capture_output=True, text=True, timeout=45)
    assert run.returncode == 0, (run.returncode, run.stderr)
    status, rows = project_jena_report(run.stdout)
    actual = (status, normalize(rows))
    assert actual == want, (data.name, actual, want)
    print(f"{data.name}: Apache Jena agrees on conformance and {len(actual[1])} violations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("fixtures", type=Path, help="W3C data-shapes-test-suite/tests/core/property")
    parser.add_argument("--jena-home", type=Path, help="Extracted Apache Jena distribution")
    parser.add_argument("--targets", type=Path, help="Also run pinned tests/core/targets from the same revision")
    parser.add_argument("--node-kinds", action="store_true", help="Also run pinned property/nodeKind-001.ttl")
    parser.add_argument("--allowlists", action="store_true", help="Also run pinned property/in-001.ttl")
    parser.add_argument("--required-values", action="store_true", help="Also run pinned property/hasValue-001.ttl")
    parser.add_argument("--string-lengths", action="store_true", help="Also run the pinned property string-length cases")
    parser.add_argument("--languages", action="store_true", help="Also run the pinned property language cases")
    parser.add_argument("--patterns", action="store_true", help="Also run the pinned property regex cases")
    parser.add_argument("--closed-shapes", type=Path, help="Also run pinned closed shapes in tests/core/node")
    parser.add_argument("--numeric-ranges", action="store_true", help="Also run pinned numeric limit cases")
    parser.add_argument("--property-pairs", type=Path, help="Also run pinned equals/disjoint at node and property scope")
    args = parser.parse_args()
    d = args.fixtures
    for fixture, shape in (("class-001.ttl", "TestShape"),
                           ("minCount-001.ttl", "PersonShape"),
                           ("maxCount-001.ttl", "PersonShape")):
        prefixes, text = source(d, fixture)
        data, manifest = text.split("\n<>\n", 1)
        # The original uses one graph for both sides. Copy just the
        # two rule nodes to the shapes graph; retain the original data.
        blocks = re.split(r"\n\.\n", data)
        shapes = "\n".join(block.strip() + "\n." for block in blocks
                           if block.strip().startswith((f"ex:{shape}\n", f"ex:{shape}-")))
        assert shapes.count("sh:path") == 1 and shapes.count("sh:property") == 1
        want = run(args.binary, prefixes, data, shapes, manifest)
        if args.jena_home:
            compare_jena(args.jena_home, d / fixture, d / fixture, want)

    prefixes, manifest = source(d, "datatype-ill-formed.ttl")
    more, data = source(d, "datatype-ill-formed-data.ttl")
    shape_prefixes, shapes = source(d, "datatype-ill-formed-shapes.ttl")
    want = run(args.binary, prefixes | more | shape_prefixes, data, shapes, manifest)
    if args.jena_home:
        compare_jena(args.jena_home, d / "datatype-ill-formed-shapes.ttl", d / "datatype-ill-formed-data.ttl", want)
    print("Four pinned W3C SHACL cases agree on conformance, focus, source shape, path, kind and value")
    if args.targets:
        for fixture in TARGET_FIXTURES:
            prefixes, text = source(args.targets, fixture)
            data, manifest = text.split("\n<>\n", 1)
            shapes = "\n".join(block.strip() + "\n." for block in re.split(r"\n\.\n", data)
                               if block.strip().startswith(("ex:TestShape\n", "ex:TestShape-")))
            assert "sh:targetSubjectsOf" in shapes or "sh:targetObjectsOf" in shapes
            want = run(args.binary, prefixes, data, shapes, manifest)
            if args.jena_home:
                compare_jena(args.jena_home, args.targets / fixture, args.targets / fixture, want)
        print("Three pinned W3C SHACL relationship-target cases match the expected reports")

    if args.node_kinds:
        fixture, = NODE_KIND_FIXTURE
        prefixes, text = source(d, fixture)
        data, rest = text.split("\n<>\n", 1)
        manifest, tail = rest.split("  mf:status sht:approved ;\n.\n", 1)
        data += "\n" + tail
        ids = dict(re.findall(r"(?m)^(_:[\w-]+)\n  sh:path ex:myProperty ;\n  sh:nodeKind sh:([A-Za-z]+) ;", tail))
        assert len(ids) == len(set(ids.values())) == 6
        # Give anonymous rule nodes stable names in both engines and the
        # expected report; the anonymous data values remain blank.
        pattern = re.compile(r"_:[\w-]+")

        def stable_ids(text):
            return pattern.sub(lambda m: f"ex:Rule{ids[m[0]]}" if m[0] in ids else m[0], text)

        data, manifest = stable_ids(data), stable_ids(manifest)
        for block in re.split(r"\n\.\n", data):
            assert len(set(pattern.findall(block))) <= 1
        shapes = "\n".join(block.strip() + "\n." for block in re.split(r"\n\.\n", data)
                           if block.strip().startswith(("ex:ShapeWith", "ex:Rule")))
        assert shapes.count("sh:nodeKind") == 6 and shapes.count("sh:property") == 6
        want = run(args.binary, prefixes, data, shapes, manifest, normalize=blank_kind_fixture_rows)
        if args.jena_home:
            definitions = "".join(f"@prefix {name}: <{iri}> .\n" for name, iri in prefixes.items())
            with TemporaryDirectory() as work:
                shape_file, data_file = (Path(work) / name for name in ("shapes.ttl", fixture))
                shape_file.write_text(definitions + shapes)
                data_file.write_text(definitions + data)
                compare_jena(args.jena_home, shape_file, data_file, want, normalize=blank_kind_fixture_rows)
        print("Pinned W3C property node-kind case matches the expected report")


    if args.allowlists:
        fixture, = IN_FIXTURE
        prefixes, text = source(d, fixture)
        data, manifest = text.split("\n<>\n", 1)
        shapes = "\n".join(block.strip() + "\n." for block in re.split(r"\n\.\n", data)
                           if block.strip().startswith(("ex:ShapeClass\n", "ex:ShapeClass-property\n")))
        assert shapes.count("rdf:type rdfs:Class ;") == 1 and shapes.count("sh:in (") == 1
        # Jena uses the original implicit class target. TripleBit uses the
        # equivalent explicit target because implicit class targets are outside
        # the standalone profile.
        shapes = shapes.replace("rdf:type rdfs:Class ;", "sh:targetClass ex:ShapeClass ;")
        want = run(args.binary, prefixes, data, shapes, manifest)
        if args.jena_home:
            compare_jena(args.jena_home, d / fixture, d / fixture, want)
        print("Pinned W3C property allowlist case matches the expected report")

    if args.required_values:
        fixture, = REQUIRED_FIXTURE
        prefixes, text = source(d, fixture)
        data, manifest = text.split("\n<>\n", 1)
        shapes = "\n".join(block.strip() + "\n." for block in re.split(r"\n\.\n", data)
                           if block.strip().startswith(("ex:PersonShape\n", "ex:PersonShape-gender\n")))
        assert shapes.count("sh:hasValue") == 1 and shapes.count("sh:targetClass") == 1
        want = run(args.binary, prefixes, data, shapes, manifest)
        if args.jena_home:
            compare_jena(args.jena_home, d / fixture, d / fixture, want)
        print("Pinned W3C property required-value case matches the expected report")

    if args.string_lengths:
        for fixture in LENGTH_FIXTURES:
            prefixes, text = source(d, fixture)
            data, manifest = text.split("\n<>\n", 1)
            shapes = "\n".join(block.strip() + "\n." for block in re.split(r"\n\.\n", data)
                               if block.strip().startswith(("ex:TestShape\n", "ex:TestShape-testProperty\n")))
            assert shapes.count("rdf:type rdfs:Class ;") == 1
            assert shapes.count(f"sh:{fixture.split('-')[0]}") == 1
            # Represent W3C's implicit class target explicitly in the
            # separately scoped shapes graph, as with the allowlist case.
            shapes = shapes.replace("rdf:type rdfs:Class ;", "sh:targetClass ex:TestShape ;")
            want = run(args.binary, prefixes, data, shapes, manifest)
            if args.jena_home:
                compare_jena(args.jena_home, d / fixture, d / fixture, want)
        print("Two pinned W3C SHACL string-length cases match the expected reports")


    if args.languages:
        for fixture, shape in (("languageIn-001.ttl", "NewZealandLanguagesShape"),
                               ("uniqueLang-001.ttl", "TestShape")):
            prefixes, text = source(d, fixture)
            data, manifest = text.split("\n<>\n", 1)
            shapes = "\n".join(block.strip().removesuffix("\n.") + "\n." for block in re.split(r"\n\.\n", data)
                               if block.strip().startswith((f"ex:{shape}\n", f"ex:{shape}-")))
            assert shapes.count(f"sh:{fixture.split('-')[0]}") == 1
            shapes = shapes.replace("rdf:type rdfs:Class ;", f"sh:targetClass ex:{shape} ;")
            want = run(args.binary, prefixes, data, shapes, manifest)
            if args.jena_home:
                compare_jena(args.jena_home, d / fixture, d / fixture, want)
        print("Two pinned W3C SHACL language cases match the expected reports")


    if args.patterns:
        for fixture in PATTERN_FIXTURES:
            prefixes, text = source(d, fixture)
            data, manifest = text.split("\n<>\n", 1)
            shapes = "\n".join(block.strip().removesuffix("\n.") + "\n." for block in re.split(r"\n\.\n", data)
                               if block.strip().startswith(("ex:TestShape\n", "ex:TestShape-property\n")))
            assert shapes.count("sh:pattern") == 1 and shapes.count("rdf:type rdfs:Class ;") == 1
            shapes = shapes.replace("rdf:type rdfs:Class ;", "sh:targetClass ex:TestShape ;")
            want = run(args.binary, prefixes, data, shapes, manifest)
            if args.jena_home:
                compare_jena(args.jena_home, d / fixture, d / fixture, want)
        print("Two pinned W3C SHACL pattern cases match the expected reports")


    if args.closed_shapes:
        for fixture in CLOSED_FIXTURES:
            prefixes, text = source(args.closed_shapes, fixture)
            data, manifest = text.split("\n<>\n", 1)
            shapes, = (block.strip().removesuffix("\n.") + "\n." for block in re.split(r"\n\.\n", data)
                       if block.strip().startswith("ex:MyShape\n"))
            want = run(args.binary, prefixes, data, shapes, manifest)
            if args.jena_home:
                compare_jena(args.jena_home, args.closed_shapes / fixture, args.closed_shapes / fixture, want)
        print("Two pinned W3C SHACL closed-shape cases match the expected reports")


    if args.numeric_ranges:
        for fixture in NUMERIC_FIXTURES:
            prefixes, text = source(d, fixture)
            data, manifest = text.split("\n<>\n", 1)
            shapes = "\n".join(block.strip().removesuffix("\n.") + "\n." for block in re.split(r"\n\.\n", data)
                               if block.strip().startswith(("ex:TestShape\n", "ex:TestShape-")))
            # This profile uses explicit targets. In minExclusive-001 the
            # same node is an rdfs:Class and a SHACL shape in the original.
            assert shapes.count("rdf:type rdfs:Class ;") == (1 if fixture == "minExclusive-001.ttl" else 0)
            shapes = shapes.replace("rdf:type rdfs:Class ;", "sh:targetClass ex:TestShape ;")
            want = run(args.binary, prefixes, data, shapes, manifest)
            if args.jena_home:
                compare_jena(args.jena_home, d / fixture, d / fixture, want)
        print("Three pinned W3C SHACL numeric bound cases match the expected reports")


    if args.property_pairs:
        for directory, fixtures in ((d, PAIR_PROPERTY_FIXTURES), (args.property_pairs, PAIR_NODE_FIXTURES)):
            for fixture in fixtures:
                prefixes, text = source(directory, fixture, fixture_hashes=fixtures)
                data, manifest = text.split("\n<>\n", 1)
                shapes = "\n".join(block.strip().removesuffix("\n.") + "\n."
                                   for block in re.split(r"\n\.\n", data)
                                   if block.strip().startswith(("ex:TestShape\n", "ex:TestShape-")))
                want = run(args.binary, prefixes, data, shapes, manifest)
                if args.jena_home:
                    compare_jena(args.jena_home, directory / fixture, directory / fixture, want)
        print("Four pinned W3C SHACL property-pair cases match the expected reports")


if __name__ == "__main__":
    main()
