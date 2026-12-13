"""Verify a graph-scoped subclass membership recipe with a pinned external oracle."""
import argparse
from collections import Counter
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
SUBCLASS = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
DOMAIN = "<http://www.w3.org/2000/01/rdf-schema#domain>"
DATA_GRAPH, SCHEMA_GRAPH, OTHER_GRAPH = ("<urn:slice:data>", "<urn:slice:schema>", "<urn:slice:decoy>")


def iri(name):
    return "<urn:tb-rdfs:" + name + ">"


def triple(s, p, o):
    return f"{s} {p} {o} ."


def invoke(command, payload=None):
    result = subprocess.run(command, input=payload, capture_output=True, timeout=30, check=False)
    if result.returncode:
        raise RuntimeError(f"{Path(command[0]).name} exited {result.returncode}: {result.stderr[:2500]!r}")
    return result.stdout


def native(binary, *args, payload=None):
    return invoke([binary, *args], payload)


def group(graph, triples):
    return f"GRAPH {graph} {{\n" + "\n".join(triples) + "\n}"


def sealed_read(binary, catalog, query, options=()):
    out = native(binary, "dataset-query", catalog, "-", "--format", "tsv", *options, payload=query)
    header, *lines = out.decode("utf-8").splitlines()
    if header != "?entity\t?class":
        raise AssertionError(f"unexpected result header: {header!r}")
    return Counter(tuple(line.split("\t")) for line in lines)


@contextmanager
def loopback_version(binary, catalog, version):
    sys.path.insert(0, str(ROOT / "python"))
    from triplebit_http.server import Endpoint

    with Endpoint(binary, catalog, dataset=True, dataset_disk_reads=True, memory_mib=1,
                  fixed_catalog_version=version, workers=1, queue_size=1, timeout_ms=5000) as endpoint:
        if endpoint.server_address[0] != "127.0.0.1":
            raise RuntimeError("expected numeric loopback")
        service = Thread(target=endpoint.serve_forever, kwargs={"poll_interval": .02})
        service.start()
        try:
            yield endpoint.server_port
        finally:
            endpoint.shutdown()
            service.join()


def remote_read(port, query):
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("POST", "/v1/sparql", query, {
            "Content-Type": "application/sparql-query",
            "Accept": "application/sparql-results+json",
        })
        res = conn.getresponse()
        raw = res.read(16385)
        if len(raw) > 16384 or res.getheader("X-TripleBit-API-Version") != "1":
            raise AssertionError("unexpected protocol framing")
        body = json.loads(raw)
        if res.status == 409 and body.get("code") == "stale_dataset":
            return None
        if res.status != 200 or body["head"]["vars"] != ["entity", "class"]:
            raise AssertionError(f"unexpected query response: HTTP {res.status} {body!r}")
        rows = Counter()
        for row in body["results"]["bindings"]:
            if set(row) != {"entity", "class"} or any(r.get("type") != "uri" for r in row.values()):
                raise AssertionError(f"expected two bound IRI values: {row!r}")
            rows[(f"<{row['entity']['value']}>", f"<{row['class']['value']}>")] += 1
        return rows
    finally:
        conn.close()


def jena_membership(riot, root, schema, data):
    schema_file, data_file = root / "schema.nt", root / "data.nt"
    schema_file.write_text("\n".join(schema) + "\n", encoding="utf-8")
    data_file.write_text("\n".join(data) + "\n", encoding="utf-8")
    raw = invoke([riot, "--rdfs=" + str(schema_file), "--output=NT", data_file])
    # All fixture terms are ground IRIs and the oracle emits N-Triples.
    parse = re.compile(r"^(<[^\s>]+>)\s+(<[^\s>]+>)\s+(<[^\s>]+>)\s+\.$")
    rows = set()
    for line in raw.decode("utf-8").splitlines():
        m = parse.fullmatch(line)
        if m is None:
            raise AssertionError(f"unexpected oracle statement: {line!r}")
        subject, predicate, obj = m.groups()
        if predicate == TYPE:
            rows.add((subject, obj))
    # Compare RDF set membership; the TripleBit output separately must have
    # exactly one emitted row per pair even if several proofs reach it.
    return Counter(rows)


def expected(*rows):
    return Counter((iri(a), iri(b)) for a, b in rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("triplebit", type=Path)
    cli.add_argument("--riot", type=Path, required=True, help="local Apache Jena 5.4.0 RIOT executable")
    args = cli.parse_args()
    binary, riot = (p.resolve(strict=True) for p in (args.triplebit, args.riot))
    version = invoke([riot, "--version"]).decode("utf-8")
    if not re.search(r"(?m)^Apache Jena RIOT version 5\.4\.0$", version):
        raise RuntimeError(f"expected Apache Jena 5.4.0: {version!r}")

    query = (HERE / "type-membership.rq").read_bytes()
    schema = [
        triple(iri(a), SUBCLASS, iri(b))
        for a, b in [("Leaf", "Left"), ("Leaf", "Right"), ("Left", "Root"), ("Right", "Root"),
                     ("CycleA", "CycleB"), ("CycleB", "CycleA"), ("Root", "Top")]
    ]
    facts = [
        triple(iri(a), TYPE, iri(b))
        for a, b in [("a", "Leaf"), ("a", "Left"), ("b", "CycleB"), ("c", "Unlisted")]
    ]
    domain_data = triple(iri("d"), iri("part"), iri("value"))
    domain_rule = triple(iri("part"), DOMAIN, iri("OutOfProfile"))
    leak = triple(iri("Leaf"), SUBCLASS, iri("Hidden"))
    decoy_fact = triple(iri("decoy"), TYPE, iri("Leaf"))
    v1_expected = expected(("a", "Leaf"), ("a", "Left"), ("a", "Right"), ("a", "Root"), ("a", "Top"),
                           ("b", "CycleA"), ("b", "CycleB"), ("c", "Unlisted"))
    final_link = triple(iri("Leaf"), SUBCLASS, iri("Newest"))
    v2_expected = expected(("a", "Leaf"), ("a", "Left"), ("a", "Newest"),
                           ("b", "CycleA"), ("b", "CycleB"), ("c", "Unlisted"))

    with TemporaryDirectory(prefix="triplebit-rdfs-type-") as temp:
        root = Path(temp)
        catalog = root / "catalog"
        native(binary, "dataset-create", catalog)

        def update(insert, delete=""):
            request = ("DELETE DATA {\n" + delete + "\n};\n" if delete else "")
            request += "INSERT DATA {\n" + insert + "\n}"
            native(binary, "dataset-update", catalog, "-", payload=request.encode())

        def pin():
            return json.loads(native(binary, "dataset-verify", catalog, "--with-version"))["version"]

        def compare(want, vocabulary):
            before = pin()
            original = native(binary, "dataset-export", catalog, "nquads")
            reads = (sealed_read(binary, catalog, query),
                     sealed_read(binary, catalog, query, ("--graph-memory-mib", "1")),
                     jena_membership(riot, root, vocabulary, facts))
            if any(result != want for result in reads):
                raise AssertionError((want, reads))
            if pin() != before or native(binary, "dataset-export", catalog, "nquads") != original:
                raise AssertionError("the read recipe changed the catalog version or asserted RDF")

        update(group(DATA_GRAPH, facts + [domain_data]) + group(SCHEMA_GRAPH, schema + [domain_rule])
               + group(OTHER_GRAPH, [leak, decoy_fact]))
        compare(v1_expected, schema)
        broad = jena_membership(riot, root, schema + [domain_rule], facts + [domain_data])
        if broad != v1_expected + expected(("d", "OutOfProfile")):
            raise AssertionError(f"domain control did not exercise a broader oracle result: {broad!r}")

        before = pin()
        with loopback_version(binary, catalog, before) as port:
            if remote_read(port, query) != v1_expected:
                raise AssertionError("pinned HTTP membership differs")
            update(group(SCHEMA_GRAPH, [final_link]), group(SCHEMA_GRAPH, schema[1:2] + schema[2:4]))
            after = pin()
            if before == after or remote_read(port, query) is not None:
                raise AssertionError("old pinned reader did not reject the changed catalog")

        compare(v2_expected, [schema[0], *schema[4:], final_link])
        with loopback_version(binary, catalog, after) as port:
            if remote_read(port, query) != v2_expected:
                raise AssertionError("new pinned reader returned stale memberships")

    print("Scoped type membership matched Jena and exact bags (8 -> 6), with no graph leakage, "
          "domain inference, stale serving or mutation by the read recipe.")


if __name__ == "__main__":
    main()
