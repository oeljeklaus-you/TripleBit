"""Tiny synthetic same-shipment pair / OPTIONAL regression (no business data).

Fixed SQLite witness model independently verifies typed SPARQL bags. No
benchmark, external dependencies beyond the repository's HTTP test environment,
production endpoint, arbitrary input, or user/customer records.
"""
import argparse
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from business_workload_model import entity, iri, p, term_uri, typed_bag, SHIPPING, NS
from http_service import serving

LINES = (1, 2, 3, 4, 5, 6)
OTHER = NS + "alternateShipping"
# line 1: exact; line 2: CI and container on different shipments;
# line 3: two exact witnesses; line 4: no shipment; line 5: missing
# container locally, same shipment ID's container in another named graph;
# line 6: unrelated complete shipment.
SHIPMENTS = (
    (10, 1, 1, 1), (20, 2, 1, 2), (21, 2, 2, 1),
    (30, 3, 1, 1), (31, 3, 1, 1), (50, 5, 1, None),
    (60, 6, 2, 2),
)
CI, CONTAINER = entity("ci", 1), entity("container", 1)
LINE_PATTERN = f"?line {p('ofOrder')} {entity('order', 1)} ."
CI_PATTERN = f"?shipment {p('forLine')} ?line ; {p('invoice')} {CI} ."
CONTAINER_PATTERN = f"?shipment {p('forLine')} ?line ; {p('container')} {CONTAINER} ."
PAIR_PATTERN = f"?shipment {p('forLine')} ?line ; {p('invoice')} {CI} ; {p('container')} {CONTAINER} ."


def graph(pattern):
    return f"GRAPH {iri(SHIPPING)} {{ {pattern} }}"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def decoded(payload):
    # These fixed cases project only URI or genuinely absent bindings. Avoid
    # pulling Linux-only benchmark dependencies into a portable CI control.
    data = json.loads(payload)
    columns = data["head"]["vars"]
    require(isinstance(columns, list) and columns and all(isinstance(c, str) for c in columns)
            and len(columns) == len(set(columns)), "invalid SELECT projection")
    bindings = data["results"]["bindings"]
    require(isinstance(bindings, list), "invalid bindings envelope")
    def binding(row, column):
        if column not in row:
            return None
        value = row[column]
        require(isinstance(value, dict) and set(value) == {"type", "value"}
                and value["type"] == "uri" and isinstance(value["value"], str),
                ("expected URI or omitted binding", column, value))
        return "uri", value["value"]
    rows = []
    for row in bindings:
        require(isinstance(row, dict) and set(row) <= set(columns), "unexpected binding")
        rows.append(tuple(binding(row, column) for column in columns))
    return typed_bag(columns, rows)


def signature(value):
    columns, bag, ordered = value
    rows = sorted((json.dumps(row, ensure_ascii=True, separators=(",", ":")), n)
                  for row, n in bag.items())
    return sha256(json.dumps((columns, rows, ordered), ensure_ascii=True,
                             separators=(",", ":")).encode()).hexdigest()


def oracle(db, columns, sql, kinds):
    return typed_bag(columns, (tuple(term_uri(kind, v) for kind, v in zip(kinds, row))
                               for row in db.execute(sql)))


def fixture(db):
    db.executescript("""
        CREATE TABLE line(id INTEGER PRIMARY KEY);
        CREATE TABLE shipment(id INTEGER PRIMARY KEY, line INTEGER NOT NULL,
                              ci INTEGER NOT NULL, container INTEGER);
        CREATE TABLE alternate(shipment INTEGER PRIMARY KEY, container INTEGER NOT NULL);
    """)
    db.executemany("INSERT INTO line VALUES (?)", ((v,) for v in LINES))
    db.executemany("INSERT INTO shipment VALUES (?,?,?,?)", SHIPMENTS)
    db.execute("INSERT INTO alternate VALUES (50,1)")
    default = [f"{entity('line', line)} {p('ofOrder')} {entity('order', 1)} ." for line, in db.execute("SELECT id FROM line ORDER BY id")]
    shipping = []
    for shipment, line, ci, container in db.execute("SELECT * FROM shipment ORDER BY id"):
        subject = entity("shipment", shipment)
        shipping += [f"{subject} {p('forLine')} {entity('line', line)} .",
                     f"{subject} {p('invoice')} {entity('ci', ci)} ."]
        if container is not None:
            shipping.append(f"{subject} {p('container')} {entity('container', container)} .")
    alternate = [f"{entity('shipment', s)} {p('container')} {entity('container', c)} ."
                 for s, c in db.execute("SELECT * FROM alternate ORDER BY shipment")]
    return "INSERT DATA { " + " ".join(default) + f" GRAPH {iri(SHIPPING)} {{ " + " ".join(shipping) + f" }} GRAPH {iri(OTHER)} {{ " + " ".join(alternate) + " } }"


def cases(db):
    # Independent SQL joins and correlated subqueries rather than comparing
    # TripleBit against itself. Hard-coded bag checks establish fixture intent.
    def case(name, columns, pattern, sql, kinds, expected_ids):
        truth = oracle(db, columns, sql, kinds)
        explicit = typed_bag(columns, (tuple(term_uri(k, v) for k, v in zip(kinds, row))
                                      for row in expected_ids))
        require(truth == explicit, (name, truth, explicit))
        return name, "SELECT " + " ".join("?" + c for c in columns) + f" WHERE {{ {LINE_PATTERN} {pattern} }}", truth

    sh = ("line", "shipment")
    yield case("ci_only", sh, graph(CI_PATTERN),
               "SELECT line,id FROM shipment WHERE ci=1", sh, [(1,10),(2,20),(3,30),(3,31),(5,50)])
    yield case("container_only", sh, graph(CONTAINER_PATTERN),
               "SELECT line,id FROM shipment WHERE container=1", sh, [(1,10),(2,21),(3,30),(3,31)])
    yield case("same_shipment_pair", sh, graph(PAIR_PATTERN),
               "SELECT line,id FROM shipment WHERE ci=1 AND container=1", sh, [(1,10),(3,30),(3,31)])
    # Separate witnesses intentionally produce a false positive for a business
    # pair constraint. This is a valid different SPARQL query, not an engine bug.
    split = graph(CI_PATTERN + " " + CONTAINER_PATTERN.replace("?shipment", "?other"))
    yield case("separate_witness_control", ("line",), split,
               "SELECT a.line FROM shipment a JOIN shipment b ON a.line=b.line WHERE a.ci=1 AND b.container=1",
               ("line",), [(1,),(2,)]+[(3,)]*4)
    yield case("pair_optional", sh, "OPTIONAL { " + graph(PAIR_PATTERN) + " }",
               "SELECT l.id,s.id FROM line l LEFT JOIN shipment s ON l.id=s.line AND s.ci=1 AND s.container=1",
               sh, [(1,10),(2,None),(3,30),(3,31),(4,None),(5,None),(6,None)])
    cols=("line","shipment","ci","container")
    yield case("all_shipments_optional", cols, "OPTIONAL { " +
               graph(f"?shipment {p('forLine')} ?line ; {p('invoice')} ?ci OPTIONAL {{ ?shipment {p('container')} ?container }}") + " }",
               "SELECT l.id,s.id,s.ci,s.container FROM line l LEFT JOIN shipment s ON l.id=s.line",
               cols, [(1,10,1,1),(2,20,1,2),(2,21,2,1),(3,30,1,1),(3,31,1,1),(4,None,None,None),(5,50,1,None),(6,60,2,2)])
    # Correlated existential filter is a semi-join: two matching shipment
    # witnesses must not multiply the output line.
    yield case("pair_exists", ("line",), "FILTER EXISTS { " + graph(PAIR_PATTERN) + " }",
               "SELECT l.id FROM line l WHERE EXISTS (SELECT 1 FROM shipment s WHERE s.line=l.id AND s.ci=1 AND s.container=1)",
               ("line",), [(1,),(3,)])
    yield case("pair_projected_bag", ("line",), graph(PAIR_PATTERN),
               "SELECT line FROM shipment WHERE ci=1 AND container=1", ("line",), [(1,),(3,),(3,)])


def cli(binary,*args,body=None):
    result=subprocess.run([str(binary),*map(str,args)],input=body,capture_output=True,timeout=30,check=False)
    require(result.returncode==0,(args[0],result.returncode,result.stderr.decode(errors="replace")))
    return result.stdout


def http_query(url, query):
    address=urlsplit(url)
    require(address.scheme=="http" and address.hostname=="127.0.0.1", "numeric loopback required")
    connection=HTTPConnection(address.hostname,address.port,timeout=15)
    try:
        connection.request("POST","/v1/sparql",body=query.encode(),headers={
            "Content-Type":"application/sparql-query","Accept":"application/sparql-results+json"})
        response=connection.getresponse()
        body=response.read(65537)
        require(response.status==200 and len(body)<=65536,
                (response.status, body[:1000]))
        require(response.getheader("Content-Type","").split(";")[0]=="application/sparql-results+json",
                response.getheader("Content-Type"))
        return body
    finally:
        connection.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary",type=Path)
    args=parser.parse_args()
    binary=args.binary.resolve(strict=True)
    with TemporaryDirectory(prefix="tb-shipment-pair-") as tmp, closing(sqlite3.connect(":memory:")) as model:
        db=Path(tmp)/"catalog"
        data=fixture(model).encode()
        fixed=list(cases(model))
        cli(binary,"dataset-create",db)
        cli(binary,"dataset-update",db,"-",body=data)
        before=cli(binary,"dataset-list",db,"--json")
        print(json.dumps(dict(kind="fixture",native_sha256=sha256(binary.read_bytes()).hexdigest(),
                              data_sha256=sha256(data).hexdigest(),lines=len(LINES),
                              shipments=len(SHIPMENTS),case_count=len(fixed))),flush=True)
        for name, query, truth in fixed:
            for mode,options in (("native_eager",()),("native_disk",("--graph-memory-mib","8"))):
                actual=decoded(cli(binary,"dataset-query",db,"-","--format","json",*options,body=query.encode()))
                require(actual==truth,(name,mode,actual,truth))
                print(json.dumps(dict(kind="exact",mode=mode,case=name,rows=sum(truth[1].values()),result_sha256=signature(truth))),flush=True)
        for label,opts in (("http_disk",{}),("http_scoped_reuse",dict(dataset_scope_default_reads=True,dataset_reuse_default_reads=True))):
            with serving(binary,db,False,dataset=True,dataset_disk_reads=True,workers=1,queue_size=2,timeout_ms=10000,**opts) as url:
                for name, query, truth in fixed:
                    actual=decoded(http_query(url,query))
                    require(actual==truth,(name,label,actual,truth))
                    print(json.dumps(dict(kind="exact",mode=label,case=name,rows=sum(truth[1].values()),result_sha256=signature(truth))),flush=True)
        require(cli(binary,"dataset-list",db,"--json")==before,"read-only catalog changed")
        print(json.dumps(dict(kind="complete",assertions=len(fixed)*4,read_only_catalog_unchanged=True)),flush=True)


if __name__=="__main__":
    main()
