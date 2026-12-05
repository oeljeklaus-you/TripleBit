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
PREFIX = re.compile(r"^@prefix ([\w-]+):\s*<([^>]+)>\s*\.\s*$", re.M)
TERM = r'(?:<[^>]+>|[\w-]+:[\w-]+|"(?:[^"\\]|\\.)*"(?:\^\^[\w-]+:[\w-]+)?)'
FIELDS = re.compile(rf"sh:(focusNode|resultPath|sourceShape|sourceConstraintComponent|value)\s+({TERM})")


def source(directory, name):
    data = (directory / name).read_bytes()
    blob_id = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    assert blob_id == FIXTURES[name], (name, blob_id)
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
        rules.append((terms["sourceShape"], terms["focusNode"], terms["resultPath"], constraint, terms.get("value")))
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
        assert actual == expected(manifest, prefixes), (actual, expected(manifest, prefixes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("fixtures", type=Path, help="W3C data-shapes-test-suite/tests/core/property")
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
        run(args.binary, prefixes, data, shapes, manifest)

    prefixes, manifest = source(d, "datatype-ill-formed.ttl")
    more, data = source(d, "datatype-ill-formed-data.ttl")
    shape_prefixes, shapes = source(d, "datatype-ill-formed-shapes.ttl")
    run(args.binary, prefixes | more | shape_prefixes, data, shapes, manifest)
    print("Four pinned W3C SHACL cases agree on conformance, focus, source shape, path, kind and value")


if __name__ == "__main__":
    main()
