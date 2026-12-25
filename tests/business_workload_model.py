"""Fictional deterministic RDF supply-chain-shaped workload and SQL oracle.

Never consumes business, customer, WPAC or other user data. Generation uses
fixed SHA-256-derived values; RDF serialization and independent relational
query evaluation share only typed fixture rows, not query implementation.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

NS = "urn:tb:workload:"
XSD = "http://www.w3.org/2001/XMLSchema#"
RDF_LANG = "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString"
CATALOG, SHIPPING, AUDIT = (NS + x for x in ("catalog", "shipping", "audit"))
GRAPH_NAMES = (None, CATALOG, SHIPPING, AUDIT)
SKU_COUNT = 4096
SUPPLIER_COUNT = 128
SEED = b"triplebit-fictional-business-workload-v1\x00"
QUERY_CLASSES = ("trace", "shipping", "range", "group", "audit")
# Fixed schedule, deliberately not chosen based on latency.
PATTERN = ("trace", "shipping", "trace", "range", "trace", "group", "shipping", "trace", "range", "audit",
           "trace", "shipping", "group", "trace", "range", "trace", "shipping", "trace", "group", "audit")


def h(tag, i):
    return int.from_bytes(sha256(SEED + tag.encode("ascii") + b":" + str(i).encode("ascii")).digest()[:8], "big")


def ident(kind, value):
    return f"{NS}{kind}:{value:08d}"


def iri(value):
    return f"<{value}>"


def p(name):
    return iri(NS + name)


def entity(kind, value):
    return iri(ident(kind, value))


def num(value):
    return f'"{value}"^^<{XSD}integer>'


def literal(value, language=None):
    return json.dumps(value, ensure_ascii=False) + ("@" + language if language else "")


def term_uri(kind, value):
    return ("uri", ident(kind, value)) if value is not None else None


def term_int(value):
    return ("literal", str(value), XSD + "integer", "") if value is not None else None


def term_lang(value, language):
    return ("literal", value, RDF_LANG, language)


def typed_bag(columns, rows, ordered=False):
    rows = list(rows)
    return tuple(columns), Counter(rows), tuple(rows) if ordered else None


def row_text(subject, predicate, object, graph=None):
    return f"{subject} {p(predicate)} {object}" + (" " + iri(graph) if graph else "") + " .\n"


class Model:
    def __init__(self, work, orders):
        assert orders in (128, 4096)
        self.work, self.orders = Path(work), orders
        self.path = self.work / "oracle.sqlite"
        self.db = sqlite3.connect(self.path)
        self.db.executescript("""
        CREATE TABLE order_row(id INTEGER PRIMARY KEY, customer INTEGER NOT NULL, day INTEGER NOT NULL);
        CREATE TABLE sku(id INTEGER PRIMARY KEY, supplier INTEGER NOT NULL, category INTEGER NOT NULL);
        CREATE TABLE label(sku INTEGER NOT NULL, text TEXT NOT NULL, lang TEXT NOT NULL, PRIMARY KEY(sku,lang));
        CREATE TABLE supplier(id INTEGER PRIMARY KEY, region INTEGER NOT NULL);
        CREATE TABLE line(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, sku INTEGER NOT NULL,
          supplier INTEGER NOT NULL, qty INTEGER NOT NULL, due INTEGER NOT NULL, dest INTEGER NOT NULL);
        CREATE INDEX line_order ON line(order_id);
        CREATE INDEX line_supplier ON line(supplier);
        CREATE TABLE shipment(id INTEGER PRIMARY KEY, line INTEGER NOT NULL, qty INTEGER NOT NULL, day INTEGER NOT NULL);
        CREATE INDEX shipment_line ON shipment(line);
        CREATE TABLE audit(id INTEGER PRIMARY KEY, line INTEGER NOT NULL);
        """)
        suppliers = [(s, h("region", s) % 8) for s in range(SUPPLIER_COUNT)]
        self.db.executemany("INSERT INTO supplier VALUES (?,?)", suppliers)
        skus = [(s, s % 4 if s < 64 else h("supplier", s) % SUPPLIER_COUNT, h("category", s) % 16)
                for s in range(SKU_COUNT)]
        self.db.executemany("INSERT INTO sku VALUES (?,?,?)", skus)
        labels = [(s, f"component {s:04d}", "en") for s in range(SKU_COUNT)]
        labels += [(s, f"部件 {s:04d}", "zh") for s in range(SKU_COUNT) if s % 10 == 0]
        self.db.executemany("INSERT INTO label VALUES (?,?,?)", labels)
        orders_rows, lines, shipments = [], [], []
        for order in range(orders):
            day = h("order-day", order) % 330
            orders_rows.append((order, h("customer", order) % 256, day))
            for _ in range(1 + order % 7):
                i = len(lines)
                sku = h("hot-sku", i) % 64 if h("sku-skew", i) % 10 < 4 else h("sku", i) % SKU_COUNT
                supplier = skus[sku][1]
                qty, due, dest = 1 + h("quantity", i) % 150, day + 1 + h("lead-days", i) % 35, h("destination", i) % 12
                lines.append((i, order, sku, supplier, qty, due, dest))
                if h("shipment-present", i) % 3 != 0:
                    shipped = 1 + h("shipment-qty", i) % qty
                    ship_day = day + h("shipment-day", i) % 45
                    if shipped >= 2 and h("shipment-split", i) % 5 == 0:
                        first = 1 + h("shipment-part", i) % (shipped - 1)
                        shipments.extend(((i * 2, i, first, ship_day), (i * 2 + 1, i, shipped - first, ship_day + 1)))
                    else:
                        shipments.append((i * 2, i, shipped, ship_day))
        self.db.executemany("INSERT INTO order_row VALUES (?,?,?)", orders_rows)
        self.db.executemany("INSERT INTO line VALUES (?,?,?,?,?,?,?)", lines)
        self.db.executemany("INSERT INTO shipment VALUES (?,?,?,?)", shipments)
        self.db.commit()
        self.line_count = len(lines)
        self.stats = dict(orders=orders, lines=len(lines), skus=len(skus), suppliers=len(suppliers), labels=len(labels),
                          shipments=len(shipments), top64_sku_lines=sum(r[2] < 64 for r in lines),
                          top4_supplier_lines=sum(r[3] < 4 for r in lines),
                          line_shipment_count=dict(self.db.execute("SELECT n,COUNT(*) FROM (SELECT l.id,COUNT(s.id) n FROM line l LEFT JOIN shipment s ON l.id=s.line GROUP BY l.id) GROUP BY n")))

    def terms(self):
        """Serialize typed rows into RDF; no SPARQL query/result dependence."""
        for o, customer, day in self.db.execute("SELECT * FROM order_row ORDER BY id"):
            yield None, entity("order", o), "customer", entity("customer", customer)
            yield None, entity("order", o), "orderDay", num(day)
        for i, order, sku, supplier, qty, due, dest in self.db.execute("SELECT * FROM line ORDER BY id"):
            line = entity("line", i)
            for key, value in (("ofOrder", entity("order", order)), ("sku", entity("sku", sku)),
                               ("assignedSupplier", entity("supplier", supplier)), ("quantity", num(qty)),
                               ("dueDay", num(due)), ("destination", entity("destination", dest))):
                yield None, line, key, value
        for sku, supplier, cat in self.db.execute("SELECT * FROM sku ORDER BY id"):
            yield CATALOG, entity("sku", sku), "supplier", entity("supplier", supplier)
            yield CATALOG, entity("sku", sku), "category", entity("category", cat)
        for sku, value, lang in self.db.execute("SELECT * FROM label ORDER BY sku,lang"):
            yield CATALOG, entity("sku", sku), "label", literal(value, lang)
        for supplier, region in self.db.execute("SELECT * FROM supplier ORDER BY id"):
            yield CATALOG, entity("supplier", supplier), "region", entity("region", region)
        for shipment, line, qty, day in self.db.execute("SELECT * FROM shipment ORDER BY id"):
            s = entity("shipment", shipment)
            yield SHIPPING, s, "forLine", entity("line", line)
            yield SHIPPING, s, "shippedQuantity", num(qty)
            yield SHIPPING, s, "shipDay", num(day)
        for event, line in self.db.execute("SELECT * FROM audit ORDER BY id"):
            yield from self.event_terms(event, line)

    def event_line(self, event):
        return h("event-line", event) % self.line_count

    @staticmethod
    def event_terms(event, line):
        yield None, entity("line", line), "auditEvent", entity("event", event)
        yield AUDIT, entity("event", event), "forLine", entity("line", line)
        yield AUDIT, entity("event", event), "sequence", num(event)
        yield AUDIT, entity("event", event), "kind", literal("checkpoint")

    def update(self, event):
        parts = list(self.event_terms(event, self.event_line(event)))
        default = "".join(row_text(s, p_, o) for g, s, p_, o in parts if g is None)
        audit = "".join(row_text(s, p_, o) for g, s, p_, o in parts if g == AUDIT)
        return f"INSERT DATA {{ {default} GRAPH <{AUDIT}> {{ {audit} }} }}"

    def seed(self):
        paths = {g: self.work / f"graph-{idx}.nt" for idx, g in enumerate(GRAPH_NAMES)}
        files = {g: path.open("x", encoding="utf-8", newline="\n") for g, path in paths.items()}
        source = self.work / "seed.nq"
        counts = {g: 0 for g in GRAPH_NAMES}
        try:
            with source.open("x", encoding="utf-8", newline="\n") as nq:
                for g, s, pred, obj in self.terms():
                    counts[g] += 1
                    files[g].write(row_text(s, pred, obj))
                    nq.write(row_text(s, pred, obj, g))
        finally:
            for f in files.values(): f.close()
        return paths, source, counts

    def snapshot(self, accepted):
        self.db.executemany("INSERT INTO audit VALUES (?,?)", ((i, self.event_line(i)) for i in range(accepted)))
        self.db.commit()
        path = self.work / "expected-final.nq"
        with path.open("x", encoding="utf-8", newline="\n") as file:
            for g, s, pred, obj in self.terms():
                file.write(row_text(s, pred, obj, g))
        return path

    def parameters(self, reader, n):
        i = reader * 1_000_000 + n
        shape = PATTERN[(n + reader * 3) % len(PATTERN)]
        # Vary parameter frequency before timing, including 10% missing keys,
        # 40% hot anchors and remaining full-range keys.
        choice = h("parameter-kind", i) % 10
        if shape in ("trace", "shipping"):
            anchor = self.orders + 1 if choice == 0 else h("hot-order", i) % 16 if choice < 5 else h("order", i) % self.orders
        else:
            anchor = SUPPLIER_COUNT + 1 if choice == 0 else h("hot-supplier", i) % 4 if choice < 5 else h("query-supplier", i) % SUPPLIER_COUNT
        low = h("range-day", i) % 300
        return shape, anchor, low

    def query(self, shape, anchor, low):
        if shape == "trace":
            return f"SELECT ?line ?sku ?supplier ?region ?label WHERE {{ ?line {p('ofOrder')} {entity('order',anchor)} ; {p('sku')} ?sku . GRAPH <{CATALOG}> {{ ?sku {p('supplier')} ?supplier ; {p('label')} ?label . ?supplier {p('region')} ?region }} }}"
        if shape == "shipping":
            return f"SELECT ?line ?sku ?qty ?shipment ?sent WHERE {{ ?line {p('ofOrder')} {entity('order',anchor)} ; {p('sku')} ?sku ; {p('quantity')} ?qty . OPTIONAL {{ GRAPH <{SHIPPING}> {{ ?shipment {p('forLine')} ?line ; {p('shippedQuantity')} ?sent }} }} }}"
        if shape == "range":
            return f"SELECT ?line ?qty ?due WHERE {{ ?line {p('assignedSupplier')} {entity('supplier',anchor)} ; {p('quantity')} ?qty ; {p('dueDay')} ?due . FILTER (?qty >= 20 && ?qty < 100 && ?due >= {low} && ?due < {low+60}) }} ORDER BY ?due ?line LIMIT 40"
        if shape == "group":
            return f"SELECT ?dest (COUNT(?line) AS ?n) (SUM(?qty) AS ?total) WHERE {{ ?line {p('assignedSupplier')} {entity('supplier',anchor)} ; {p('destination')} ?dest ; {p('quantity')} ?qty . FILTER (?qty >= 25 && ?qty < 75) }} GROUP BY ?dest ORDER BY DESC(?total) ?dest"
        assert shape == "audit"
        return f"SELECT ?event ?left ?right WHERE {{ {{ ?left {p('auditEvent')} ?event }} UNION {{ GRAPH <{AUDIT}> {{ ?event {p('forLine')} ?right }} }} }}"

    def sql(self, connection, shape, anchor, low):
        """Independently expressed SQL with explicit RDF term mapping."""
        if shape == "trace":
            values = connection.execute("SELECT l.id,l.sku,s.id,s.region,b.text,b.lang FROM line l JOIN sku k ON l.sku=k.id JOIN supplier s ON k.supplier=s.id JOIN label b ON b.sku=k.id WHERE l.order_id=?", (anchor,))
            return typed_bag(("line","sku","supplier","region","label"), ((term_uri("line",i),term_uri("sku",k),term_uri("supplier",s),term_uri("region",r),term_lang(t,lang)) for i,k,s,r,t,lang in values))
        if shape == "shipping":
            values = connection.execute("SELECT l.id,l.sku,l.qty,s.id,s.qty FROM line l LEFT JOIN shipment s ON s.line=l.id WHERE l.order_id=?", (anchor,))
            return typed_bag(("line","sku","qty","shipment","sent"), ((term_uri("line",i),term_uri("sku",k),term_int(q),term_uri("shipment",s),term_int(v)) for i,k,q,s,v in values))
        if shape == "range":
            values = connection.execute("SELECT id,qty,due FROM line WHERE supplier=? AND qty>=20 AND qty<100 AND due>=? AND due<? ORDER BY due,id LIMIT 40", (anchor,low,low+60))
            return typed_bag(("line","qty","due"), ((term_uri("line",i),term_int(q),term_int(d)) for i,q,d in values), True)
        assert shape == "group"
        values = connection.execute("SELECT dest,COUNT(id),SUM(qty) FROM line WHERE supplier=? AND qty>=25 AND qty<75 GROUP BY dest ORDER BY SUM(qty) DESC,dest", (anchor,))
        return typed_bag(("dest","n","total"), ((term_uri("destination",d),term_int(n),term_int(t)) for d,n,t in values), True)

    def audit_truth(self, n):
        return typed_bag(("event","left","right"), ((term_uri("event",i),term_uri("line",self.event_line(i)) if left else None,None if left else term_uri("line",self.event_line(i))) for i in range(n) for left in (True,False)))
