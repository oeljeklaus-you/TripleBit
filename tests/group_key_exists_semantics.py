"""Independent native and optional Jena oracle for direct GROUP BY EXISTS."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run

NS = "http://www.w3.org/2001/XMLSchema#"
PREFIX = "PREFIX ex: <urn:> "
DEFAULT = '''<urn:t1> <urn:note> "x" .
<urn:t2> <urn:note> "y" .
<urn:o1> <urn:step1> <urn:ds> .
<urn:ds> <urn:step2> <urn:dc> .
<urn:dc> <urn:step3> <urn:done> .
_:same <urn:blank> <urn:x> .
_:same <urn:flag> <urn:yes> .
'''
NAMED = {
    "ship": '''<urn:o1> <urn:step1> <urn:s1> .
<urn:o1> <urn:step1> <urn:s2> .
<urn:s1> <urn:step2> <urn:c> .
<urn:s2> <urn:step2> <urn:c> .
<urn:c> <urn:step3> <urn:done> .
_:same <urn:flag> <urn:yes> .
''',
    "other": '''<urn:o2> <urn:step1> <urn:os> .
<urn:os> <urn:step2> <urn:oc> .
<urn:oc> <urn:step3> <urn:done> .
''',
    "empty": "",
}
VALUES = "VALUES (?order ?tag) { (ex:o1 ex:t1) (ex:o1 ex:t1) (ex:o2 ex:t2) (UNDEF ex:t3) }"
WHERE = VALUES + " OPTIONAL { ?tag ex:note ?note }"
HOPS = "?order ex:step1 ?s . ?s ex:step2 ?c . ?c ex:step3 ex:done"
W = "EXISTS { GRAPH ex:ship { " + HOPS + " } }"
SELECT = "SELECT ?sent (COUNT(*) AS ?n) (COUNT(?order) AS ?bound) (COUNT(DISTINCT *) AS ?unique) (COUNT(?note) AS ?notes)"
COLUMNS = ("sent", "n", "bound", "unique", "notes")


def term(x):
    if isinstance(x, bool):
        return f'"{str(x).lower()}"^^<{NS}boolean>'
    if isinstance(x, int):
        return f'"{x}"^^<{NS}integer>'
    return x


def rows(*items):
    return [tuple(term(c) for c in r) for r in items]


def pair(witness, *, selection=SELECT, where=WHERE, group="", order="?sent"):
    prefix = selection + " { " + where
    return (prefix + " } GROUP BY " + group + " (" + witness + " AS ?sent) ORDER BY " + order,
            prefix + " BIND(" + witness + " AS ?sent) } GROUP BY " + group + " ?sent ORDER BY " + order)


CASES = (
    ("named-duplicates-undef", pair(W), rows((False,1,1,1,1),(True,3,2,2,2)), COLUMNS),
    ("anti", pair("NOT " + W), rows((False,3,2,2,2),(True,1,1,1,1)), COLUMNS),
    ("default", pair("EXISTS { " + HOPS + " }"), rows((False,1,1,1,1),(True,3,2,2,2)), COLUMNS),
    ("other", pair("EXISTS { GRAPH ex:other { " + HOPS + " } }"), rows((False,2,2,1,2),(True,2,1,2,1)), COLUMNS),
    ("empty-graph", pair("EXISTS { GRAPH ex:empty { " + HOPS + " } }"), rows((False,4,3,3,3)), COLUMNS),
    ("no-input", pair(W, where=WHERE + " FILTER(false)"), [], COLUMNS),
    ("additional-variable-key", pair(W, selection="SELECT ?tag ?sent (COUNT(*) AS ?n)", group="?tag", order="?tag"),
     rows(("<urn:t1>",True,2),("<urn:t2>",False,1),("<urn:t3>",True,1)), ("tag","sent","n")),
    ("blank-default", pair("EXISTS { ?b ex:flag ex:yes }", selection="SELECT ?sent (COUNT(*) AS ?n)", where="?b ex:blank ex:x"),
     rows((True,1)), ("sent","n")),
    ("blank-cross", pair("EXISTS { GRAPH ex:ship { ?b ex:flag ex:yes } }", selection="SELECT ?sent (COUNT(*) AS ?n)", where="?b ex:blank ex:x"),
     rows((False,1)), ("sent","n")),
)


def ref_rows(raw, columns):
    obj = json.loads(raw)
    assert tuple(obj["head"]["vars"]) == columns
    result = []
    for row in obj["results"]["bindings"]:
        assert set(row) <= set(columns)
        values = []
        for name in columns:
            value = row.get(name)
            if value is None:
                values.append("")
            elif value["type"] == "uri":
                values.append("<" + value["value"] + ">")
            else:
                assert value["type"] in ("literal", "typed-literal")
                if value["datatype"] == NS + "boolean":
                    assert value["value"] in ("true","false")
                    values.append(term(value["value"] == "true"))
                else:
                    assert value["datatype"] == NS + "integer"
                    assert str(int(value["value"])) == value["value"]
                    values.append(term(int(value["value"])))
        result.append(tuple(values))
    return result


def qualify(cli, jena):
    with TemporaryDirectory(prefix="triplebit-group-key-exists-") as temp:
        w = Path(temp)
        source = w/"default.nt"
        db = w/"default.tb"
        source.write_text(DEFAULT)
        run(cli, "build", source, db)
        args = []
        for name, data in NAMED.items():
            src = w/(name + ".nt")
            dest = w/(name + ".tb")
            src.write_text(data)
            run(cli, "build", src, dest)
            args += ["--named-graph", f"<urn:{name}>", dest]
        if jena:
            trig = w/"graph.trig"
            trig.write_text("{ " + DEFAULT.replace("_:same","_:default_same") + " }\n" +
                "\n".join(f"<urn:{name}> {{ " + data.replace("_:same","_:" + name + "_same") + " }"
                          for name, data in NAMED.items()))
            tdb = w/"tdb"
            tdb.mkdir()
            print(run(jena/"riot", "--version").stdout.strip(), flush=True)
            run(jena/"tdb2.tdbloader", "--loc", tdb, trig)
        for label, pair_text, expected, columns in CASES:
            for kind, query in zip(("direct","bind"), pair_text):
                q = w/"query.rq"
                q.write_text(PREFIX + query)
                for mode in ((), ("--memory-mib","1")):
                    raw = run(cli, "query", db, q, *args, *mode).stdout
                    actual = [tuple(line.split("\t")) for line in raw.splitlines()]
                    assert actual == expected, (label, kind, mode, actual, expected)
                if jena:
                    actual = ref_rows(run(jena/"tdb2.tdbquery", "--loc", tdb, "--query", q, "--results=JSON").stdout, columns)
                    assert actual == expected, (label, kind, "Jena", actual, expected)
                print(f"{label}/{kind}: exact native eager/disk" + (" and Jena" if jena else ""), flush=True)
        print(f"{len(CASES)*2} exact direct/BIND cases per native reader" + (" and Jena" if jena else ""), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("triplebit", type=Path)
    ap.add_argument("--jena-bin", type=Path)
    a = ap.parse_args()
    qualify(a.triplebit.resolve(), a.jena_bin.resolve() if a.jena_bin else None)


if __name__ == "__main__":
    main()
