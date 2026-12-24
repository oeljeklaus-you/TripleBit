#!/usr/bin/env python3
"""Synthetic, disposable shipment traceability demo for a local TripleBit CLI."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

PREFIX = "PREFIX ex: <urn:demo:> PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
DATA_GRAPHS = """
  GRAPH ex:orders {
    ex:line1 ex:order ex:PO-1001 ; ex:factory ex:Factory-A ; ex:orderedQty 100 .
    ex:line2 ex:order ex:PO-1002 ; ex:factory ex:Factory-B ; ex:orderedQty 80 .
    ex:line3 ex:order ex:PO-1003 ; ex:factory ex:Factory-A ; ex:orderedQty 50 .
  }
  GRAPH ex:shipping {
    ex:batch1 ex:line ex:line1 ; ex:container ex:Container-7 ; ex:loadedQty 60 ; ex:source ex:CI-001 .
    ex:batch2 ex:line ex:line2 ; ex:container ex:Container-7 ; ex:loadedQty 80 ; ex:source ex:CI-002 .
    ex:batch3 ex:line ex:line1 ; ex:container ex:Container-8 ; ex:loadedQty 40 ; ex:source ex:CI-003 .
    ex:batch4 ex:line ex:line3 ; ex:container ex:Container-8 ; ex:loadedQty 50 ; ex:source ex:CI-004 .
    ex:Container-7 ex:status ex:Delayed .
    ex:Container-8 ex:status ex:Departed .
  }
"""
RULES_GRAPH = """
  GRAPH ex:rules {
    ex:batchShape sh:targetSubjectsOf ex:loadedQty ;
      sh:property ex:quantityRule, ex:sourceRule .
    ex:quantityRule sh:path ex:loadedQty ; sh:minCount 1 ; sh:maxCount 1 ;
      sh:datatype xsd:integer ; sh:minInclusive 1 .
    ex:sourceRule sh:path ex:source ; sh:minCount 1 ; sh:nodeKind sh:IRI ;
      sh:message "Shipment evidence is required"@en, "必须提供发货凭证"@zh .
  }
"""
DETAIL = PREFIX + """
SELECT ?po ?factory ?batch ?qty ?source WHERE {
  GRAPH ex:orders { ?line ex:order ?po ; ex:factory ?factory }
  GRAPH ex:shipping {
    ?batch ex:line ?line ; ex:container ?container ; ex:loadedQty ?qty ; ex:source ?source .
    ?container ex:status ex:Delayed .
  }
} ORDER BY ?po ?batch
"""
TOTAL = PREFIX + """
SELECT (SUM(?qty) AS ?affected) (COUNT(DISTINCT ?po) AS ?orders) WHERE {
  GRAPH ex:orders { ?line ex:order ?po }
  GRAPH ex:shipping {
    ?batch ex:line ?line ; ex:container ?container ; ex:loadedQty ?qty .
    ?container ex:status ex:Delayed .
  }
}
"""
BAD = PREFIX + """
DELETE DATA { GRAPH ex:shipping { ex:batch1 ex:source ex:CI-001 } };
INSERT DATA { GRAPH ex:orders { ex:line1 ex:note "must not publish" } }
"""
REVIEW_NOTE = PREFIX + """
INSERT DATA { GRAPH ex:orders { ex:line3 ex:note "Unrelated operator review recorded" } }
"""
REPAIR = PREFIX + """
DELETE DATA { GRAPH ex:shipping { ex:Container-7 ex:status ex:Delayed } };
INSERT DATA { GRAPH ex:shipping { ex:Container-7 ex:status ex:Departed } }
"""


def demonstrate(binary, folder, query_only=False):
    db, backup, restored = (folder / name for name in ("demo-db", "demo-backup", "demo-restored"))

    def run(*args, data=None, code=0, output="stdout"):
        result = subprocess.run([str(binary), *map(str, args)], input=data, text=True,
                                encoding="utf-8", capture_output=True, timeout=60)
        if result.returncode != code:
            raise RuntimeError(f"{args[0]} returned {result.returncode}, expected {code}: {result.stderr}")
        return getattr(result, output)

    def query(sql, dataset=db):
        return json.loads(run("dataset-query", dataset, "-", "--format", "json",
                              "--graph-memory-mib", "1", data=sql))["results"]["bindings"]

    def values(rows):
        return [{k: v["value"] for k, v in row.items()} for row in rows]

    def version():
        return json.loads(run("dataset-list", db, "--json"))["version"]

    run("dataset-create", db)
    seed = PREFIX + "INSERT DATA {\n" + DATA_GRAPHS + ("" if query_only else RULES_GRAPH) + "}\n"
    run("dataset-update", db, "-", data=seed)
    seed_version = version()
    validation = ("dataset-validate", db, "<urn:demo:shipping>", "<urn:demo:rules>")
    if not query_only:
        assert json.loads(run(*validation))["conforms"]
    expected = [
        {"po": "urn:demo:PO-1001", "factory": "urn:demo:Factory-A", "batch": "urn:demo:batch1",
         "qty": "60", "source": "urn:demo:CI-001"},
        {"po": "urn:demo:PO-1002", "factory": "urn:demo:Factory-B", "batch": "urn:demo:batch2",
         "qty": "80", "source": "urn:demo:CI-002"},
    ]
    detail = values(query(DETAIL))
    assert detail == expected, detail
    total = values(query(TOTAL))
    assert total == [{"affected": "140", "orders": "2"}], total
    print("Delayed-container impact: 140 loaded pieces, 2 customer orders")
    for row in detail:
        print("  " + " | ".join(row[k].removeprefix("urn:demo:") for k in ("po", "factory", "batch", "qty", "source")))

    if query_only:
        assert version() == seed_version
        run("dataset-verify", db)
        print("Read-only trace verified: catalog version unchanged after seed")
        return

    def fingerprint():
        # This fixture is tiny. Compare every committed file and name,
        # as well as the separately exported RDF and catalog token.
        return {path.relative_to(db): path.read_bytes()
                for path in db.rglob("*") if path.is_file()}

    # The evidence deletion and unrelated order annotation are one atomic
    # guarded CLI transaction; neither may become visible after rejection.
    initial_version = version()
    initial_rdf = run("dataset-export", db, "nquads")
    guard = ("dataset-update", db, "-", "--validate", "<urn:demo:shipping>", "<urn:demo:rules>")
    initial_files = fingerprint()
    pinned = (*guard, "--expect-version", initial_version)
    preview_rejection = json.loads(run(*pinned, "--dry-run", data=BAD, code=3, output="stderr"))
    rejected = json.loads(run(*pinned, data=BAD, code=3, output="stderr"))
    assert preview_rejection == rejected, (preview_rejection, rejected)
    assert rejected["conforms"] is False and len(rejected["results"]) == 1, rejected
    violation = rejected["results"][0]
    assert violation["shape"] == "<urn:demo:sourceRule>" and violation["focus"] == "<urn:demo:batch1>", violation
    assert violation["constraint"] == "minCount" and violation["count"] == 0 and violation["bound"] == 1
    assert violation["messages"] == ['"Shipment evidence is required"@en', '"必须提供发货凭证"@zh']
    assert version() == initial_version and fingerprint() == initial_files
    assert sorted(run("dataset-export", db, "nquads").splitlines()) == sorted(initial_rdf.splitlines())
    print("Rejected evidence deletion (both graphs unchanged): " + " / ".join(violation["messages"]))

    # Review a valid repair. It is not a commit or a receipt.
    def preview(token):
        result = json.loads(run(*guard, "--expect-version", token, "--dry-run", data=REPAIR))
        assert result == {"status": "preview", "version": token,
                          "staged_inserted": 1, "staged_deleted": 1,
                          "registered_graphs": [], "removed_graphs": [],
                          "shacl_conforms": True}, result
        return result

    preview(initial_version)
    assert version() == initial_version and fingerprint() == initial_files
    assert values(query(DETAIL)) == expected
    print("Reviewed repair: would delete 1 and insert 1 triple; nothing committed")

    # A different operator commits while the reviewed catalog is open.
    # The original repair must be refused, even though the changed graph is unrelated.
    run("dataset-update", db, "-", "--expect-version", initial_version, data=REVIEW_NOTE)
    review_version = version()
    assert review_version != initial_version
    review_files = fingerprint()
    review_rdf = run("dataset-export", db, "nquads")
    run(*pinned, data=REPAIR, code=4, output="stderr")
    run(*pinned, "--dry-run", data=REPAIR, code=4, output="stderr")
    assert version() == review_version and fingerprint() == review_files
    assert run("dataset-export", db, "nquads") == review_rdf
    assert values(query(DETAIL)) == expected
    print("Stale review refused after an unrelated commit; no repair published")

    # Explicitly re-review the new version and apply that same guarded request.
    preview(review_version)
    assert fingerprint() == review_files and version() == review_version
    # The fixed ID belongs only to this fresh disposable synthetic dataset.
    repair_id = "b" * 32
    receipt_lookup = ("dataset-write-receipt", db, repair_id)
    assert json.loads(run(*receipt_lookup))["status"] == "not_observed"
    recorded_guard = (*guard, "--expect-version", review_version, "--request-id", repair_id)
    receipt = json.loads(run(*recorded_guard, data=REPAIR))
    assert receipt == {"status": "committed", "request_id": repair_id, "previous_version": review_version,
                       "committed_version": version(), "inserted": 1, "deleted": 1}
    assert version() != review_version and json.loads(run(*validation))["conforms"]
    committed_files = fingerprint()
    assert json.loads(run(*receipt_lookup)) == receipt
    assert json.loads(run(*recorded_guard, data=REPAIR)) == receipt and fingerprint() == committed_files
    print("Recorded repair: original request safely returns the same durable receipt")
    final_quads = set(run("dataset-export", db, "nquads").splitlines())
    assert final_quads - set(review_rdf.splitlines()) == {
        "<urn:demo:Container-7> <urn:demo:status> <urn:demo:Departed> <urn:demo:shipping> ."}
    assert set(review_rdf.splitlines()) - final_quads == {
        "<urn:demo:Container-7> <urn:demo:status> <urn:demo:Delayed> <urn:demo:shipping> ."}
    assert query(DETAIL) == []
    print("Status corrected: no delayed-container rows remain")

    # Storage checks and a separate-target restore; no use of live data.
    run("dataset-verify", db)
    run("dataset-backup", db, backup)
    run("dataset-backup-verify", backup)
    run("dataset-restore", backup, restored)
    run("dataset-verify", restored)
    assert sorted(run("dataset-export", restored, "nquads").splitlines()) == sorted(
        run("dataset-export", db, "nquads").splitlines())
    assert query(DETAIL, restored) == []
    assert json.loads(run("dataset-write-receipt", restored, repair_id)) == receipt
    print("Backup and separate restore verified: exact RDF, query results and recorded receipt")


def main():
    if not __debug__:
        raise RuntimeError("Run without Python -O so the exact validation checks remain active")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to a TripleBit binary")
    parser.add_argument("--query-only", action="store_true",
                        help="Seed synthetic data and run only the read-only trace queries (v0.13.0 compatible)")
    args = parser.parse_args()
    binary = args.binary.resolve()
    with tempfile.TemporaryDirectory(prefix="triplebit-supply-chain-") as work:
        demonstrate(binary, Path(work), query_only=args.query_only)


if __name__ == "__main__":
    main()
