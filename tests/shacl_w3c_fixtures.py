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
TARGET_FIXTURES = {
    "targetSubjectsOf-001.ttl": "9069f17b009f70ba570109b0cec49f01587a2c80",
    "targetSubjectsOf-002.ttl": "e4adacdc27dcedc5d7f95be4ed4b2a77d1f3cac8",
    "targetObjectsOf-001.ttl": "09eeea6550e38654a449def0373d7dd0c7847373",
}
PREFIX = re.compile(r"^@prefix ([\w-]+):\s*<([^>]+)>\s*\.\s*$", re.M)
TERM = r'(?:<[^>]+>|[\w-]+:[\w-]+|"(?:[^"\\]|\\.)*"(?:\^\^[\w-]+:[\w-]+)?)'
FIELDS = re.compile(rf"sh:(focusNode|resultPath|sourceShape|sourceConstraintComponent|value)\s+({TERM})")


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
             for kind in ('Class', 'Datatype', 'MinCount', 'MaxCount')}
    for result in root.get('result', ()):
        r = subjects[result]
        shape, = r['sourceShape']
        focus, = r['focusNode']
        path, = r.get('resultPath', [None])
        kind, = r['sourceConstraintComponent']
        constraint = names[kind]
        # Value is a required comparison field for the selected type
        # cases, not a required field on cardinality report results.
        value, = r['value'] if constraint in {'class', 'datatype'} else [None]
        results.append((shape, focus, path, constraint, value))
    return (status.startswith('"true"'), sorted(results))


def source(directory, name):
    data = (directory / name).read_bytes()
    blob_id = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    assert blob_id == (FIXTURES | TARGET_FIXTURES)[name], (name, blob_id)
    text = data.decode().replace("\r\n", "\n")
    return dict(PREFIX.findall(text)), PREFIX.sub("", text).strip()


def expanded(term, prefixes):
    if term.startswith("<"):
        return term
    if term.startswith('"'):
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
                      "MinCountConstraintComponent>": "minCount", "MaxCountConstraintComponent>": "maxCount"}[kind]
        rules.append((terms["sourceShape"], terms["focusNode"], terms.get("resultPath"), constraint, terms.get("value")))
    assert rules
    return sorted(rules)


def run(binary, prefixes, data, shapes, manifest):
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
    assert (report["conforms"], actual) == want, (actual, want)
    return want


def compare_jena(jena_home, shapes, data, want):
    source = Path(__file__).with_name("ShaclReference.java")
    run = subprocess.run(["java", "--class-path", str(jena_home / "lib" / "*"),
                          source, shapes, data], capture_output=True, text=True, timeout=45)
    assert run.returncode == 0, (run.returncode, run.stderr)
    actual = project_jena_report(run.stdout)
    assert actual == want, (data.name, actual, want)
    print(f"{data.name}: Apache Jena agrees on conformance and {len(actual[1])} violations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("fixtures", type=Path, help="W3C data-shapes-test-suite/tests/core/property")
    parser.add_argument("--jena-home", type=Path, help="Extracted Apache Jena distribution")
    parser.add_argument("--targets", type=Path, help="Also run pinned tests/core/targets from the same revision")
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


if __name__ == "__main__":
    main()
