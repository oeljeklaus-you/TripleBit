"""Optional independent Jena TDB2 reference for the same scoped path fixture.

The normative oracle is the typed bag in sequence_zero_length_domain.py,
grounded in W3C SPARQL 1.1 sections 18.2.2.4 and 18.4. If the independent
implementation differs, report the full actual result and return failure
unless an explicitly documented exact divergence is later qualified.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from sequence_zero_length_domain import CASES, bag, normalize

DATA = """<urn:a> <urn:p> <urn:b> .
<urn:x> <urn:p> <urn:y> <urn:g> .
<urn:abs> <urn:p> <urn:b> <urn:other> .
"""


def main(jena):
    def run(*args):
        return subprocess.run([str(x) for x in args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, timeout=60).stdout

    with tempfile.TemporaryDirectory(prefix="tb-path-domain-jena-") as tmp:
        w = Path(tmp)
        data = w / "fixture.nq"
        data.write_text(DATA, encoding="utf-8")
        query = w / "query.rq"
        dataset = w / "dataset"
        print(run(jena / "riot", "--version").strip(), flush=True)
        run(jena / "tdb2.tdbloader", "--loc", dataset, data)
        total, differences = 0, []
        for label, combined, expanded, expected in CASES:
            variants = [(label, combined)]
            if expanded:
                variants.append((label + " expanded", expanded))
            want = expected if isinstance(expected, bool) else bag(expected)
            for title, text in variants:
                total += 1
                query.write_text(text, encoding="utf-8")
                raw = run(jena / "tdb2.tdbquery", "--loc", dataset,
                          "--query", query, "--results=JSON")
                result = normalize(json.loads(raw))
                if result != want:
                    differences.append(title)
                    print(json.dumps({"case": title, "query": text, "expected": want,
                                      "jena": result}, ensure_ascii=False), flush=True)
                else:
                    print(title + ": exact", flush=True)
        print(f"Jena {total-len(differences)}/{total} exact; differences {differences!r}", flush=True)
        if differences:
            raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--jena-home", required=True, type=Path)
    a = p.parse_args()
    main(a.jena_home.resolve() / "bin")
