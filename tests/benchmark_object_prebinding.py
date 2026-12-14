#!/usr/bin/env python3
"""Compare exact-IRI object prebinding on the same disk checkpoint and query."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import re
from tempfile import TemporaryDirectory

from benchmark_disk import measure
from benchmark_predicate_binding import checked, scan_stats, summarize


def fixture(path, subjects):
    expected = {"hot": Counter(), "rare": Counter()}
    triples = 0
    with path.open("w", encoding="utf-8", newline="\n") as out:
        for i in range(subjects):
            subject = f"<urn:record:{i}>"
            tag = f"<urn:tag:{i % 11}>"
            chosen = i % 8 == 0
            group = "chosen" if chosen else "other"
            out.write(f"{subject} <urn:group> <urn:{group}> .\n{subject} <urn:tag> {tag} .\n")
            triples += 2
            for k in range(10):
                out.write(f"{subject} <urn:link> <urn:decoy:{(i + k * 17) % (subjects * 2)}> .\n")
                triples += 1
            for name, matches in (("hot", i % 2 == 0), ("rare", i % 67 == 0)):
                if matches:
                    out.write(f"{subject} <urn:link> <urn:{name}> .\n")
                    triples += 1
                    if chosen:
                        expected[name][(tag[1:-1], f"urn:{name}")] += 1
    return expected, triples


def rdf_bag(raw):
    doc = json.loads(raw)
    assert doc["head"]["vars"] == ["tag", "target"]
    bag = Counter()
    for row in doc["results"]["bindings"]:
        assert set(row) == {"tag", "target"} and all(t["type"] == "uri" for t in row.values())
        bag[(row["tag"]["value"], row["target"]["value"])] += 1
    return bag


def run(binaries, jena, root, subjects, count, reverse):
    db, tdb, source = root / "managed", root / "jena", root / "fixture.nt"
    first = binaries["before"]
    expected, triples = fixture(source, subjects)
    checked(first, "dataset-create", db)
    checked(first, "dataset-update", db, "-", data=b"INSERT DATA {\n" + source.read_bytes() + b"}\n")
    checked(first, "dataset-checkpoint", db, "--memory-mib", "8")
    checked(jena / "tdb2.tdbloader", "--loc", tdb, source)
    receipt = checked(first, "dataset-verify", db, "--with-version")
    cases = {}
    case_order = ("hot", "rare") if reverse else ("rare", "hot")
    for role in case_order:
        query = root / f"{role}.rq"
        query.write_text("SELECT ?tag ?target WHERE { ?s <urn:group> <urn:chosen> . "
                         "?s <urn:tag> ?tag . ?s <urn:link> ?target . "
                         f"FILTER(sameTerm(?target, <urn:{role}>)) }}\n", encoding="utf-8")
        oracle = checked(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query, "--results=JSON")
        assert rdf_bag(oracle) == expected[role]
        assert rdf_bag(checked(first, "dataset-query", db, query, "--format", "json")) == expected[role]
        want_tsv = Counter({f"<{tag}>\t<{target}>": n for (tag, target), n in expected[role].items()})
        samples = {k: [] for k in binaries}
        output = root / "answer.tsv"
        for i in range(count + 4):
            order = ("after", "before") if (i + reverse) % 2 else ("before", "after")
            for name in order:
                cmd = [binaries[name], "dataset-profile", db, query, "--graph-memory-mib", "1",
                       "--timeout-ms", "15000"]
                wall_s, rss, blocks, _, _, query_ns = measure(list(map(str, cmd)), output)
                assert query_ns > 0 and Counter(output.read_text().splitlines()) == want_tsv
                raw = output.with_suffix(".stderr").read_text()
                stamp = re.search(r"\bfilter_index_bindings=(\d+)\b", raw)
                assert stamp and int(stamp[1]) == (name == "after"), (role, name, raw)
                if i >= 4:
                    samples[name].append(dict(query_ns=query_ns, wall_ns=round(wall_s * 1e9),
                                              rss_mib=rss, cache_block_reads=blocks, **scan_stats(raw)))
        cases[role] = dict(rows=sum(expected[role].values()), query=query.read_text(), results={
            name: dict(samples=values, **summarize(values)) for name, values in samples.items()})
    for cli in binaries.values():
        assert checked(cli, "dataset-verify", db, "--with-version") == receipt
    return dict(subjects=subjects, triples=triples, fixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--jena-bin", type=Path, required=True)
    parser.add_argument("--subjects", type=int, nargs="+", default=[2048, 8192])
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--work-dir", type=Path, default=Path.cwd())
    args = parser.parse_args()
    if any(not 512 <= n <= 65536 for n in args.subjects) or not 1 <= args.samples <= 100:
        parser.error("use 512–65536 subjects and 1–100 samples")
    binaries = {k: getattr(args, k).resolve(strict=True) for k in ("before", "after")}
    jena = args.jena_bin.resolve(strict=True)
    runs = []
    with TemporaryDirectory(dir=args.work_dir, prefix="triplebit-object-prebinding-") as tmp:
        sizes = tuple(reversed(args.subjects)) if args.reverse else args.subjects
        for n in sizes:
            with TemporaryDirectory(dir=tmp) as scope:
                runs.append(run(binaries, jena, Path(scope), n, args.samples, args.reverse))
    print(json.dumps(dict(platform=platform.platform(), warmup_pairs=4, memory_mib=1,
                          first_pair="after-first" if args.reverse else "before-first", binaries={
                              k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in binaries.items()},
                          runs=runs), indent=2))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    main()
