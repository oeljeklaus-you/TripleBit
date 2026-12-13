#!/usr/bin/env python3
"""Verify and measure four asserted-data queries on official UBA 1.7 output."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from zipfile import ZipFile

from lubm import check, jena_result
from lubm_scale import digest, measure, run


ONTOLOGY = "http://www.lehigh.edu/~zhp2/2004/0401/univ-bench.owl"
ARCHIVE = "3d44f468e36b7f3cd532f0f5693a019d020877846397b1fa657367cbd53f380a"
QUERY_SOURCE = "c34fd26ecb6fb9f0a2f185d73b72505ef0abf25705d831e6eed3c896557cd104"
ANSWERS = {
    1: "26553acd6823bb5f7a651bdeb24bc066267127e3fcb69e792ba047ad23f3fd70",
    2: "41fb3ddd8dc9909832482fbe80cfa5bb856b496ae647a65bc77557b154d66d91",
    3: "d1474429ced93b3a0de1241421e92fcee4f9a42d8b24f7c60da30e9f06761cd6",
    14: "948b7f38991735db3c29f5f11d736dcb93c331847edc8e41c0f9dcedf5528773",
}
# Owl documents from the unmodified archive, converted with RIOT 5.4.0
# and sorted/deduplicated by byte. No ontology graph, enrichment, or entailment.
DATA = {
    1: (15, 100573, "5d74593d9685d05240a14dd59e54ca3fa62c48159cd9992e5c93b29abaf64269"),
    2: (34, 230129, "d6a474e4c7ebbd88c5b704b73c240fad0e118b90655f1820b8c7f4eca85268b4"),
}
COLUMNS = {1: ["X"], 2: ["X", "Y", "Z"], 3: ["X"], 14: ["X"]}


def require(path, expected):
    if digest(path) != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")
    return path


def references(inputs):
    source = require(inputs / "queries-sparql.txt", QUERY_SOURCE).read_text(encoding="utf-8")
    blocks = re.findall(r"^# Query(\d+)\s*\n(.*?)(?=^# Query\d+\s*\n|\Z)", source, re.M | re.S)
    queries, rows = {}, {}
    for label, body in blocks:
        number = int(label)
        if number not in ANSWERS:
            continue
        query = "\n".join(line.strip() for line in body.splitlines()
                          if line.strip() and not line.startswith("#")) + "\n"
        if number in (1, 3):  # Two unbracketed IRIs in the published text.
            query, edits = re.subn(r"(?m)^(http://[^}\s]+)(?=\})", r"<\1>", query)
            if edits != 1:
                raise ValueError(f"unexpected IRI syntax in Q{number}")
        if number == 2:  # SPARQL's SELECT projection has no comma separators.
            query, edits = re.subn(r"(?m)^SELECT \?X, \?Y, \?Z$", "SELECT ?X ?Y ?Z", query)
            if edits != 1:
                raise ValueError("unexpected Q2 projection")
        queries[number] = query
        answer = require(inputs / f"answers_query{number}.txt", ANSWERS[number])
        header, *results = answer.read_text(encoding="utf-8").splitlines()
        if header == "NO ANSWERS." and not results:
            rows[number] = Counter()
        else:
            if header.split() != COLUMNS[number]:
                raise ValueError(f"unexpected Q{number} reference columns")
            if any(len(line.split()) != len(COLUMNS[number]) for line in results):
                raise ValueError(f"unexpected Q{number} reference row")
            rows[number] = Counter(tuple(f"<{uri}>" for uri in line.split()) for line in results)
    if set(queries) != set(ANSWERS):
        raise ValueError("missing benchmark queries")
    return queries, rows


def generate(work, classes, jena, number):
    work.mkdir()
    subprocess.run(
        ["java", "-Xmx128m", "-cp", classes, "edu.lehigh.swat.bench.uba.Generator",
         "-univ", str(number), "-index", "0", "-seed", "0", "-onto", ONTOLOGY],
        cwd=work, capture_output=True, check=True, timeout=60)
    # The original classes put a literal backslash before each filename.
    # POSIX treats those files as siblings of work; handle that without patching Java.
    for source in work.parent.glob(work.name + "\\University*.owl"):
        source.rename(work / source.name.split("\\", 1)[1])
    documents = sorted(work.glob("University*.owl"))
    document_count, triples, expected_sha = DATA[number]
    if len(documents) != document_count:
        raise ValueError(f"unexpected UBA file count at scale {number}: {len(documents)}")
    # Each document's relative owl:Ontology subject needs its own stable base.
    # Work on separate copies; otherwise parsing bakes temporary paths into RDF.
    normalized_dir = work / "with-base"
    normalized_dir.mkdir()
    portable = []
    for document in documents:
        xml = document.read_bytes()
        if (not re.fullmatch(r"University\d+_\d+\.owl", document.name)
                or xml.count(b"<rdf:RDF\n") != 1 or b"xml:base=" in xml):
            raise ValueError("unexpected generated document header")
        base = f'<rdf:RDF xml:base="https://example.invalid/lubm-uba/{document.name}"\n'
        target = normalized_dir / document.name
        target.write_bytes(xml.replace(b"<rdf:RDF\n", base.encode("ascii"), 1))
        portable.append(target)

    raw, data = work / "raw.nt", work / "data.nt"
    with raw.open("wb") as out:
        subprocess.run([jena / "riot", "--syntax=RDFXML", "--output=NTRIPLES", *portable],
                       stdout=out, stderr=subprocess.PIPE, check=True, timeout=120)
    with data.open("wb") as out:
        subprocess.run(["sort", "-u", raw], stdout=out, check=True, timeout=60,
                       env={**os.environ, "LC_ALL": "C"})
    with data.open("rb") as stream:
        if sum(1 for _ in stream) != triples:
            raise ValueError(f"unexpected triple count at scale {number}")
    return require(data, expected_sha)


def compare(work, inputs, jena, cli, driver, budget, samples, scales):
    queries, references_u1 = references(inputs)
    jena_version = run(jena / "riot", "--version")
    if not re.search(r"\b5\.4\.0\b", jena_version):
        raise ValueError("expected Apache Jena RIOT 5.4.0")
    with ZipFile(require(inputs / "uba1.7.zip", ARCHIVE)) as archive:
        # Read only bytecode from the pinned archive, not arbitrary archive paths.
        classes = work / "generator"
        for name in archive.namelist():
            if re.fullmatch(r"classes/edu/lehigh/swat/bench/uba/[\w$]+\.class", name):
                target = classes / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as inp, target.open("wb") as out:
                    shutil.copyfileobj(inp, out)
    reports = []
    for scale in scales:
        base = work / f"u{scale}"
        data = generate(base, classes / "classes", jena, scale)
        triples = DATA[scale][1]
        snapshot, tdb = base / "data.tb", base / "jena"
        started = perf_counter_ns()
        run(cli, "build", data, snapshot)
        build_ns = perf_counter_ns() - started
        before = digest(snapshot)
        run(jena / "tdb2.tdbloader", "--loc", tdb, data)
        query_files, oracle = {}, {}
        for q, source in queries.items():
            query = base / f"q{q}.rq"
            query.write_text(source, encoding="utf-8")
            query_files[q] = query
            result = run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query, "--results=JSON")
            if json.loads(result)["head"]["vars"] != COLUMNS[q]:
                raise ValueError(f"unexpected Q{q} result columns")
            oracle[q] = jena_result(result, False)
            if scale == 1:
                check(f"LUBM(1,0) Q{q} vs published answers", oracle[q], references_u1[q])

        batches = []
        for order in (("eager", "disk"), ("disk", "eager")):
            batches.append({"order": order, "queries": [
                {"id": q, "measurements": [
                    measure(driver, snapshot, query, mode, budget, samples, oracle[q], triples)
                    for mode in order]} for q, query in query_files.items()]})
            if digest(snapshot) != before:
                raise ValueError("read-only measurements modified the snapshot")
        reports.append({"universities": scale, "triples": triples, "input_bytes": data.stat().st_size,
                        "input_sha256": digest(data), "snapshot_bytes": snapshot.stat().st_size,
                        "snapshot_sha256": before, "build_ns": build_ns, "runs": batches})
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("driver", type=Path, help="existing CMake lubm_scale target")
    parser.add_argument("--inputs", type=Path, required=True, help="directory holding pinned official inputs")
    parser.add_argument("--jena-bin", type=Path, required=True)
    parser.add_argument("--universities", type=int, choices=(1, 2), nargs="+", default=[1, 2])
    parser.add_argument("--disk-mib", type=int, default=1)
    parser.add_argument("--samples", type=int, default=20)
    args = parser.parse_args()
    if not (1 <= args.disk_mib <= 1024 and 1 <= args.samples <= 40):
        parser.error("disk workspace must be 1–1024 MiB; samples must be 1–40 per order")
    if len(set(args.universities)) != len(args.universities):
        parser.error("university scales may not repeat")
    with TemporaryDirectory(prefix="triplebit-lubm-uba-") as temp:
        report = compare(Path(temp), args.inputs.resolve(), args.jena_bin.resolve(),
                         args.triplebit.resolve(), args.driver.resolve(), args.disk_mib,
                         args.samples, args.universities)
    print(json.dumps({"dataset": "official UBA 1.7; index 0, seed 0, asserted RDF only",
                      "oracle": "Jena TDB2 5.4.0 on identical N-Triples; official answers at scale 1",
                      "disk_workspace_mib": args.disk_mib, "scales": report}, indent=2))


if __name__ == "__main__":
    main()
