"""Prepare exact-size RDF citation graphs and verify three engines against SQL joins."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

from lubm import check, jena_result, run, triplebit_result

SOURCE = "https://snap.stanford.edu/data/cit-Patents.txt.gz"
CITES = "<urn:snap:patent:cites>"
SCALES = (1_000_000, 10_000_000)


def patent(node):
    return f"<urn:snap:patent:{node}>"


def prepare(source, directory, scale):
    # Keep the first N unique edges in source order. Use a disk index to
    # deduplicate and independently evaluate joins without loading 10M rows in RAM.
    with TemporaryDirectory(dir=directory) as scratch:
        db = sqlite3.connect(Path(scratch) / "edges.db")
        try:
            db.execute("CREATE TABLE edges(s INTEGER, o INTEGER, PRIMARY KEY(s,o)) WITHOUT ROWID")
            count = 0
            digest = hashlib.sha256()
            with gzip.open(source, "rb") as lines, (directory / "graph.nt").open("xb") as nt:
                for line in lines:
                    if not line.strip() or line.startswith(b"#"):
                        continue
                    s, o = map(int, line.split())
                    if not db.execute("INSERT OR IGNORE INTO edges VALUES (?,?)", (s, o)).rowcount:
                        continue
                    record = f"{patent(s)} {CITES} {patent(o)} .\n".encode()
                    nt.write(record)
                    digest.update(record)
                    count += 1
                    if count == scale:
                        break
            if count != scale:
                raise ValueError(f"only {count} unique edges, need {scale}")
            # Prefer a later patent with two citations and a genuine three-hop path.
            anchor = db.execute("""
                SELECT a.s FROM edges a CROSS JOIN edges b CROSS JOIN edges c
                WHERE b.s=a.o AND c.s=b.o AND EXISTS (
                    SELECT 1 FROM edges alt WHERE alt.s=a.s AND alt.o<>a.o
                ) ORDER BY a.s DESC LIMIT 1
            """).fetchone()
            if anchor is None:
                raise ValueError("input has no suitable star and three-hop anchor")
            s = anchor[0]
            first = f"{patent(s)} {CITES}"
            queries = {
                "point": (f"{first} ?o", "SELECT o FROM edges WHERE s=?"),
                "star": (f"{first} ?o . {first} ?other FILTER (?o != ?other)",
                         "SELECT a.o FROM edges a JOIN edges b ON a.s=b.s WHERE a.s=? AND a.o<>b.o"),
                "three-hop": (f"{first} ?a . ?a {CITES} ?b . ?b {CITES} ?o",
                              "SELECT c.o FROM edges a JOIN edges b ON a.o=b.s JOIN edges c ON b.o=c.s WHERE a.s=?"),
            }
            cases = {}
            for name, (pattern, sql) in queries.items():
                rows = Counter(patent(o) for o, in db.execute(sql, (s,)))
                if not rows:
                    raise ValueError(f"empty {name} workload")
                cases[name] = {"query": f"SELECT ?o WHERE {{ {pattern} }}", "bag": dict(sorted(rows.items()))}
            return {"source": SOURCE, "scale": count, "nt_sha256": digest.hexdigest(),
                    "anchor": s, "cases": cases}
        finally:
            db.close()


def verify(directory, manifest, cli, jena):
    from pyoxigraph import Store, RdfFormat

    data = directory / "graph.nt"
    tb = directory / "snapshot.tb"
    tdb = directory / "tdb2"
    tdb.mkdir()
    subprocess.run([cli, "build", data, tb], check=True)
    subprocess.run([jena / "tdb2.tdbloader", "--loc", tdb, data], check=True)
    ox = Store(str(directory / "oxigraph"))
    ox.bulk_load(path=data, format=RdfFormat.N_TRIPLES)
    count_query = directory / "count.rq"
    count_query.write_text("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }", encoding="utf-8")
    tb_count = run(cli, "verify", tb).stdout
    jena_count = json.loads(run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", count_query,
                                "--results=JSON").stdout)["results"]["bindings"][0]["n"]["value"]
    counts = {"oxigraph": len(ox), "jena": int(jena_count), "triplebit": int(tb_count.split()[1])}
    if any(n != manifest["scale"] for n in counts.values()):
        raise ValueError(f"imported triple count differs: {counts}")
    evidence = {"counts": counts, "queries": {}}
    for name, case in manifest["cases"].items():
        rq = directory / f"{name}.rq"
        rq.write_text(case["query"], encoding="utf-8")
        want = Counter({(k,): n for k, n in case["bag"].items()})
        bags = {
            "triplebit": triplebit_result(run(cli, "query", tb, rq).stdout, False),
            "jena": jena_result(run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", rq, "--results=JSON").stdout, False),
            "oxigraph": Counter((str(row["o"]),) for row in ox.query(case["query"])),
        }
        for engine, bag in bags.items():
            check(f"{engine} {name}", bag, want)
        evidence["queries"][name] = {engine: dict(sorted((r[0], n) for r, n in bag.items())) for engine, bag in bags.items()}
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("directory", type=Path, help="new output directory")
    parser.add_argument("scale", type=int, choices=SCALES)
    parser.add_argument("cli", type=Path)
    parser.add_argument("jena_bin", type=Path)
    args = parser.parse_args()
    args.directory.mkdir()
    manifest = prepare(args.archive, args.directory, args.scale)
    with args.archive.open("rb") as archive:
        manifest["archive_sha256"] = hashlib.file_digest(archive, "sha256").hexdigest()
    (args.directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    evidence = verify(args.directory, manifest, args.cli.resolve(), args.jena_bin.resolve())
    (args.directory / "correctness.json").write_text(json.dumps(evidence, indent=2) + "\n")
