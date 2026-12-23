"""Paired constant-named-graph HTTP reads against one frozen managed catalog."""
import argparse
from contextlib import ExitStack
import hashlib
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from http_service import serving

TARGET = "<urn:benchmark:target>"
QUERIES = {
    "point": (f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ <urn:start> <urn:p> ?v }} }}",
              b"?v\n<urn:point>\n"),
    "three_hop": (f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ <urn:start> <urn:next> ?a ."
                  " ?a <urn:next> ?b . ?b <urn:next> ?v } }", b"?v\n<urn:end>\n"),
}


SECOND = "<urn:benchmark:second>"
JOIN_QUERIES = {
    "two_named_join": (f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:next> ?x }} "
                       f"GRAPH {SECOND} {{ ?x <urn:q> ?v }} }}", b"?v\n<urn:end>\n<urn:end>\n"),
    "default_named_join": (f"SELECT ?v WHERE {{ <urn:root> <urn:root-edge> ?s . "
                           f"GRAPH {TARGET} {{ ?s <urn:next> ?x }} "
                           f"GRAPH {SECOND} {{ ?x <urn:q> ?v }} }}", b"?v\n<urn:end>\n"),
}


VALUES_QUERIES = {
    "outer_values": (
        f"SELECT ?v WHERE {{ VALUES ?s {{ <urn:start> <urn:start> UNDEF }} "
        f"GRAPH {TARGET} {{ ?s <urn:p> ?v }} }}",
        b"?v\n" + b"<urn:point>\n" * 3),
    "inner_values": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ VALUES ?s {{ <urn:start> <urn:start> UNDEF }} "
        f"?s <urn:p> ?v }} }}",
        b"?v\n" + b"<urn:point>\n" * 3),
    "trailing_values": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:p> ?v }} }} "
        "VALUES ?s { <urn:start> <urn:start> UNDEF }",
        b"?v\n" + b"<urn:point>\n" * 3),
    "values_two_named_join": (
        f"SELECT ?v WHERE {{ VALUES ?s {{ <urn:start> <urn:start> }} "
        f"GRAPH {TARGET} {{ ?s <urn:next> ?x }} GRAPH {SECOND} {{ ?x <urn:q> ?v }} }}",
        b"?v\n" + b"<urn:end>\n" * 2),
}



SAMETERM_QUERIES = {
    "outer_sameterm": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:p> ?v }} "
        "FILTER(sameTerm(?s, <urn:start>)) }", b"?v\n<urn:point>\n"),
    "inner_sameterm": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:p> ?v "
        "FILTER(sameTerm(<urn:start>, ?s)) } }", b"?v\n<urn:point>\n"),
    "joined_sameterm": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:next> ?x }} "
        f"GRAPH {SECOND} {{ ?x <urn:q> ?v }} FILTER(sameTerm(?s, <urn:start>)) }}",
        b"?v\n<urn:end>\n"),
    "values_sameterm": (
        f"SELECT ?v WHERE {{ VALUES ?s {{ <urn:start> <urn:start> UNDEF }} "
        f"GRAPH {TARGET} {{ ?s <urn:p> ?v FILTER(sameTerm(?s, <urn:start>)) }} }}",
        b"?v\n" + b"<urn:point>\n" * 3),
}



OPTIONAL_QUERIES = {
    "default_optional": (
        "SELECT ?s ?v WHERE { ?s <urn:opt-item> <urn:o> OPTIONAL { ?s <urn:opt-value> ?v } }",
        b"?s\t?v\n<urn:opt-a>\t<urn:value>\n<urn:opt-b>\t\n"),
    "graph_local_optional": (
        f"SELECT ?s ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:opt-item> <urn:o> "
        "OPTIONAL { ?s <urn:opt-value> ?v } } }",
        b"?s\t?v\n<urn:opt-a>\t<urn:value>\n<urn:opt-b>\t\n"),
    "cross_named_optional": (
        f"SELECT ?s ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:opt-item> <urn:o> }} "
        f"OPTIONAL {{ GRAPH {SECOND} {{ ?s <urn:opt-value> ?v }} }} }}",
        b"?s\t?v\n<urn:opt-a>\t<urn:other>\n<urn:opt-b>\t\n"),
    "default_named_optional": (
        f"SELECT ?s ?v WHERE {{ ?s <urn:opt-item> <urn:o> "
        f"OPTIONAL {{ GRAPH {SECOND} {{ ?s <urn:opt-value> ?v }} }} }}",
        b"?s\t?v\n<urn:opt-a>\t<urn:other>\n<urn:opt-b>\t\n"),
}



PATH_QUERIES = {
    "default_sequence": (
        "SELECT ?v WHERE { <urn:start> <urn:next>/<urn:next>/<urn:next> ?v }",
        b"?v\n<urn:end>\n"),
    "named_closure": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ <urn:start> <urn:next>+ ?v }} }}",
        b"?v\n<urn:a>\n<urn:b>\n<urn:end>\n"),
    "cross_named_closure": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ <urn:start> <urn:next>+ ?x }} "
        f"GRAPH {SECOND} {{ ?x <urn:q> ?v }} }}",
        b"?v\n<urn:end>\n<urn:end>\n"),
    "default_named_closure": (
        f"SELECT ?v WHERE {{ <urn:start> <urn:next>+ ?x . GRAPH {SECOND} {{ ?x <urn:q> ?v }} }}",
        b"?v\n<urn:end>\n<urn:end>\n"),
}


UNION_QUERIES = {
    "default_union": (
        "SELECT ?v WHERE { { <urn:start> <urn:p> ?v } UNION { <urn:start> <urn:next> ?v } }",
        b"?v\n<urn:point>\n<urn:a>\n"),
    "local_named_union": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ {{ <urn:start> <urn:p> ?v }} UNION {{ <urn:start> <urn:next> ?v }} }} }}",
        b"?v\n<urn:point>\n<urn:a>\n"),
    "cross_named_union": (
        f"SELECT ?v WHERE {{ {{ GRAPH {TARGET} {{ <urn:start> <urn:p> ?v }} }} UNION "
        f"{{ GRAPH {SECOND} {{ <urn:a> <urn:q> ?v }} }} UNION {{ GRAPH {SECOND} {{ <urn:b> <urn:q> ?v }} }} }}",
        b"?v\n<urn:point>\n<urn:end>\n<urn:end>\n"),
    "default_named_union": (
        f"SELECT ?v ?w WHERE {{ {{ <urn:start> <urn:p> ?v }} UNION {{ GRAPH {SECOND} {{ <urn:a> <urn:q> ?w }} }} }}",
        b"?v\t?w\n<urn:point>\t\n\t<urn:end>\n"),
}


COMPARISON_QUERIES = {
    "default_numeric": (
        "SELECT ?s WHERE { ?s <urn:qty> ?v FILTER(?v > 10) }",
        b"?s\n<urn:cmp-b>\n<urn:cmp-c>\n"),
    "named_date": (
        f'SELECT ?s WHERE {{ GRAPH {TARGET} {{ ?s <urn:due> ?v FILTER(?v < "2027-01-01"^^<http://www.w3.org/2001/XMLSchema#date>) }} }}',
        b"?s\n<urn:cmp-a>\n"),
    "cross_named_numeric": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} "
        f"GRAPH {SECOND} {{ ?s <urn:label> ?v }} FILTER(?qty >= 20.5) }}",
        b"?v\n<urn:one>\n<urn:two>\n<urn:two>\n"),
    "default_named_numeric": (
        f"SELECT ?v WHERE {{ ?s <urn:qty> ?qty . GRAPH {SECOND} {{ ?s <urn:label> ?v }} FILTER(?qty > 10) }}",
        b"?v\n<urn:one>\n<urn:two>\n<urn:two>\n"),
}


ORDERED_QUERIES = {
    "default_quantity_page": (
        "SELECT ?s WHERE { ?s <urn:qty> ?v FILTER(?v > 10) } ORDER BY DESC(?v) ?s LIMIT 1 OFFSET 1",
        b"?s\n<urn:cmp-b>\n"),
    "named_quantity_order": (
        f"SELECT ?s WHERE {{ GRAPH {TARGET} {{ ?s <urn:qty> ?v FILTER(?v > 10) }} }} ORDER BY DESC(?v) ?s",
        b"?s\n<urn:cmp-c>\n<urn:cmp-b>\n"),
    "cross_named_order": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} "
        f"GRAPH {SECOND} {{ ?s <urn:label> ?v }} }} ORDER BY DESC(?qty) ?v",
        b"?v\n<urn:two>\n<urn:one>\n<urn:two>\n"),
    "default_named_page": (
        f"SELECT ?v WHERE {{ ?s <urn:qty> ?qty . GRAPH {SECOND} {{ ?s <urn:label> ?v }} }} "
        "ORDER BY ?qty ?v LIMIT 2 OFFSET 1",
        b"?v\n<urn:two>\n<urn:two>\n"),
}


MULTI_FILTER_QUERIES = {
    "default_range": (
        "SELECT ?s WHERE { ?s <urn:qty> ?v FILTER(?v > 10 && ?v < 99) } ORDER BY ?s",
        b"?s\n<urn:cmp-b>\n<urn:cmp-c>\n"),
    "named_quantity_date": (
        f'SELECT ?s WHERE {{ GRAPH {TARGET} {{ ?s <urn:qty> ?v . ?s <urn:due> ?d '
        'FILTER(?v > 10) FILTER(?d < "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date>) } } ORDER BY ?s',
        b"?s\n<urn:cmp-c>\n"),
    "cross_named_filter": (
        f"SELECT ?v WHERE {{ GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} "
        f"GRAPH {SECOND} {{ ?s <urn:label> ?v }} FILTER(?qty > 10 && ?v != <urn:one>) }} ORDER BY ?v",
        b"?v\n<urn:two>\n<urn:two>\n"),
    "mixed_filter_page": (
        f"SELECT ?v WHERE {{ ?s <urn:qty> ?qty . GRAPH {SECOND} {{ ?s <urn:label> ?v }} "
        "FILTER(?qty > 10) FILTER(?v != <urn:one>) } ORDER BY ?qty ?v LIMIT 1 OFFSET 1",
        b"?v\n<urn:two>\n"),
}


def integer(n):
    return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>'


FILTERED_COUNT_QUERIES = {
    "default_range_count": (
        "SELECT (COUNT(*) AS ?n) { ?s <urn:qty> ?v FILTER(?v > 10 && ?v < 99) }",
        f"?n\n{integer(2)}\n".encode("ascii")),
    "named_date_count": (
        f'SELECT (COUNT(DISTINCT ?s) AS ?n) {{ GRAPH {TARGET} {{ ?s <urn:qty> ?v . ?s <urn:due> ?d '
        'FILTER(?v > 10) FILTER(?d < "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date>) } }',
        f"?n\n{integer(1)}\n".encode("ascii")),
    "cross_named_distinct_count": (
        f"SELECT (COUNT(DISTINCT ?v) AS ?n) {{ GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} "
        f"GRAPH {SECOND} {{ ?s <urn:label> ?v }} FILTER(?qty > 10 && ?v != <urn:one>) }}",
        f"?n\n{integer(1)}\n".encode("ascii")),
    "mixed_grouped_count": (
        f"SELECT ?v (COUNT(DISTINCT ?s) AS ?n) {{ ?s <urn:qty> ?qty . GRAPH {SECOND} {{ ?s <urn:label> ?v }} "
        "FILTER(?qty > 10 && ?qty < 99) } GROUP BY ?v ORDER BY DESC(?n) ?v LIMIT 1",
        f"?v\t?n\n<urn:two>\t{integer(2)}\n".encode("ascii")),
}


def decimal(n):
    return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#decimal>'


VARIABLE_AGGREGATE_QUERIES = {
    "default_filtered_sum": (
        "SELECT (SUM(?v) AS ?n) { ?s <urn:qty> ?v FILTER(?v > 10 && ?v < 99) }",
        f"?n\n{decimal('50.5')}\n".encode("ascii")),
    "named_filtered_avg": (
        f"SELECT (AVG(?v) AS ?n) {{ GRAPH {TARGET} {{ ?s <urn:qty> ?v FILTER(?v > 10 && ?v < 99) }} }}",
        f"?n\n{decimal('25.25')}\n".encode("ascii")),
    "named_min_max": (
        f"SELECT (MIN(?v) AS ?min) (MAX(?v) AS ?max) {{ GRAPH {TARGET} {{ ?s <urn:qty> ?v FILTER(?v > 0 && ?v < 99) }} }}",
        f"?min\t?max\n{integer(10)}\t{integer(30)}\n".encode("ascii")),
    "cross_grouped_sum": (
        f"SELECT ?v (SUM(?qty) AS ?n) {{ GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} "
        f"GRAPH {SECOND} {{ ?s <urn:label> ?v }} FILTER(?qty > 10 && ?qty < 99) }}"
        " GROUP BY ?v ORDER BY DESC(?n) ?v LIMIT 1",
        f"?v\t?n\n<urn:two>\t{decimal('50.5')}\n".encode("ascii")),
}


BOOLEAN_FILTER_QUERIES = {
    "default_or": (
        "SELECT ?s { ?s <urn:qty> ?v FILTER(?v = 10 || ?v = 30) } ORDER BY ?s",
        b"?s\n<urn:cmp-a>\n<urn:cmp-c>\n"),
    "named_negation": (
        f"SELECT ?s {{ GRAPH {TARGET} {{ ?s <urn:qty> ?v FILTER(!(?v > 10)) }} }} ORDER BY ?s",
        b"?s\n<urn:cmp-a>\n"),
    "cross_graph_disjunction": (
        f"SELECT ?v {{ GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} GRAPH {SECOND} {{ ?s <urn:label> ?v }} "
        "FILTER(?qty > 25 || ?v = <urn:one>) } ORDER BY ?v",
        b"?v\n<urn:one>\n<urn:two>\n"),
    "default_boolean_count": (
        "SELECT (COUNT(*) AS ?n) { ?s <urn:qty> ?v FILTER(?v < 20 || ?v > 20) }",
        f"?n\n{integer(3)}\n".encode("ascii")),
}


VALUES_AGGREGATE_QUERIES = {
    "default_inline_sum": (
        "SELECT (SUM(?v) AS ?n) { VALUES ?s { <urn:cmp-a> <urn:cmp-a> <urn:cmp-b> } ?s <urn:qty> ?v }",
        f"?n\n{decimal('40.5')}\n".encode("ascii")),
    "named_inline_count": (
        f"SELECT (COUNT(*) AS ?n) {{ GRAPH {TARGET} {{ VALUES ?s {{ <urn:cmp-c> <urn:cmp-c> UNDEF }} ?s <urn:qty> ?v }} }}",
        f"?n\n{integer(6)}\n".encode("ascii")),
    "cross_named_values_sum": (
        f"SELECT (SUM(?qty) AS ?n) {{ VALUES ?v {{ <urn:two> }} GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} "
        f"GRAPH {SECOND} {{ ?s <urn:label> ?v }} }}",
        f"?n\n{decimal('50.5')}\n".encode("ascii")),
    "default_distinct_count": (
        "SELECT (COUNT(DISTINCT ?s) AS ?n) { VALUES ?s { <urn:cmp-a> <urn:cmp-a> UNDEF } ?s <urn:qty> ?v }",
        f"?n\n{integer(4)}\n".encode("ascii")),
}


FILTER_VALUES_QUERIES = {
    "default_filtered_values_sum": (
        "SELECT (SUM(?v) AS ?n) { VALUES ?s { <urn:cmp-a> <urn:cmp-a> <urn:cmp-b> } ?s <urn:qty> ?v FILTER(?v > 10) }",
        f"?n\n{decimal('20.5')}\n".encode("ascii")),
    "named_filtered_values_count": (
        f"SELECT (COUNT(*) AS ?n) {{ GRAPH {TARGET} {{ VALUES ?s {{ <urn:cmp-c> <urn:cmp-c> UNDEF }} ?s <urn:qty> ?v FILTER(?v > 10) }} }}",
        f"?n\n{integer(4)}\n".encode("ascii")),
    "cross_filtered_values_sum": (
        f"SELECT (SUM(?qty) AS ?n) {{ VALUES ?v {{ <urn:two> }} GRAPH {TARGET} {{ ?s <urn:qty> ?qty }} "
        f"GRAPH {SECOND} {{ ?s <urn:label> ?v }} FILTER(?qty > 25) }}",
        f"?n\n{integer(30)}\n".encode("ascii")),
    "default_filtered_values_distinct": (
        "SELECT (COUNT(DISTINCT ?s) AS ?n) { VALUES ?s { <urn:cmp-a> <urn:cmp-a> UNDEF } ?s <urn:qty> ?v FILTER(?v > 10) }",
        f"?n\n{integer(2)}\n".encode("ascii")),
}


BOUND_COMPARISON_QUERIES = {
    "default_short_qty": (
        "SELECT (COUNT(*) AS ?n) { ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) }",
        f"?n\n{integer(1)}\n".encode("ascii")),
    "named_short_qty": (
        f"SELECT (SUM(?q) AS ?n) {{ GRAPH {TARGET} {{ ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) }} }}",
        f"?n\n{integer(10)}\n".encode("ascii")),
    "cross_short_qty": (
        f"SELECT (COUNT(*) AS ?n) {{ GRAPH {TARGET} {{ ?s <urn:ordered> ?q }} GRAPH {SECOND} {{ ?s <urn:delivered> ?d }} FILTER(?d < ?q) }}",
        f"?n\n{integer(1)}\n".encode("ascii")),
    "named_late_date": (
        f"SELECT (COUNT(*) AS ?n) {{ GRAPH {TARGET} {{ ?s <urn:due-date> ?due . ?s <urn:actual-date> ?actual FILTER(?actual > ?due) }} }}",
        f"?n\n{integer(1)}\n".encode("ascii")),
}


COUNT_QUERIES = {
    "named_join_count": (
        f"SELECT (COUNT(*) AS ?n) WHERE {{ GRAPH {TARGET} {{ ?s <urn:next> ?x }} "
        f"GRAPH {SECOND} {{ ?x <urn:q> ?v }} }}",
        f"?n\n{integer(3)}\n".encode("ascii")),
    "grouped_distinct_count": (
        f"SELECT ?v (COUNT(DISTINCT ?s) AS ?n) WHERE {{ GRAPH {TARGET} {{ ?s <urn:next> ?x }} "
        f"GRAPH {SECOND} {{ ?x <urn:q> ?v }} }} GROUP BY ?v ORDER BY DESC(?n) ?v LIMIT 2",
        f"?v\t?n\n<urn:end>\t{integer(2)}\n<urn:other>\t{integer(1)}\n".encode("ascii")),
}


def measure(binary, db, unrelated, iterations, reverse, joins=False, counts=False, values=False, sameterm=False, optional=False, paths=False, noise_size=16, unions=False, comparisons=False, ordered=False, multi_filters=False, filtered_counts=False, variable_aggregates=False, boolean_filters=False, values_aggregates=False, filter_values=False, bound_comparisons=False):
    def cli(*args, data=None):
        subprocess.run([binary, *args], input=data, check=True, capture_output=True, timeout=60)

    cli("dataset-create", db)
    data = (f"GRAPH {TARGET} {{ <urn:start> <urn:p> <urn:point> ."
            " <urn:start> <urn:next> <urn:a> . <urn:a> <urn:next> <urn:b> ."
            " <urn:b> <urn:next> <urn:end> . }")
    queries = BOUND_COMPARISON_QUERIES if bound_comparisons else FILTER_VALUES_QUERIES if filter_values else VALUES_AGGREGATE_QUERIES if values_aggregates else BOOLEAN_FILTER_QUERIES if boolean_filters else VARIABLE_AGGREGATE_QUERIES if variable_aggregates else FILTERED_COUNT_QUERIES if filtered_counts else MULTI_FILTER_QUERIES if multi_filters else ORDERED_QUERIES if ordered else COMPARISON_QUERIES if comparisons else UNION_QUERIES if unions else PATH_QUERIES if paths else OPTIONAL_QUERIES if optional else SAMETERM_QUERIES if sameterm else VALUES_QUERIES if values else COUNT_QUERIES if counts else JOIN_QUERIES if joins else QUERIES
    if joins or counts or values or sameterm or optional or paths or unions or comparisons or ordered or multi_filters or filtered_counts or variable_aggregates or boolean_filters or values_aggregates or filter_values or bound_comparisons:
        data += (" <urn:root> <urn:root-edge> <urn:start> . "
                 f"GRAPH {SECOND} {{ <urn:a> <urn:q> <urn:end> . <urn:b> <urn:q> <urn:end> . }}")
    if counts:
        data += f" GRAPH {SECOND} {{ <urn:end> <urn:q> <urn:other> }}"
    if optional:
        items = "<urn:opt-a> <urn:opt-item> <urn:o>; <urn:opt-value> <urn:value> . <urn:opt-b> <urn:opt-item> <urn:o> ."
        data += f" {items} GRAPH {TARGET} {{ {items} }} GRAPH {SECOND} {{ <urn:opt-a> <urn:opt-value> <urn:other> . }}"
    if comparisons or ordered or multi_filters or filtered_counts or variable_aggregates or boolean_filters or values_aggregates or filter_values or bound_comparisons:
        values = ('<urn:cmp-a> <urn:qty> 10; <urn:due> "2026-12-31"^^<http://www.w3.org/2001/XMLSchema#date> . '
                  '<urn:cmp-b> <urn:qty> 20.5; <urn:due> "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date> . '
                  '<urn:cmp-c> <urn:qty> 30; <urn:due> "2027-01-01"^^<http://www.w3.org/2001/XMLSchema#date> . '
                  '<urn:cmp-d> <urn:qty> "40" .')
        data += f" {values} GRAPH {TARGET} {{ {values} }} GRAPH {SECOND} {{ <urn:cmp-b> <urn:label> <urn:one>, <urn:two> . <urn:cmp-c> <urn:label> <urn:two> . }}"
    if bound_comparisons:
        orders = "<urn:cmp-a> <urn:ordered> 10 . <urn:cmp-b> <urn:ordered> 20.5 . <urn:cmp-c> <urn:ordered> 30 . <urn:cmp-d> <urn:ordered> 40 ."
        delivered = '<urn:cmp-a> <urn:delivered> 5.0 . <urn:cmp-b> <urn:delivered> 20.5 . <urn:cmp-c> <urn:delivered> 35 . <urn:cmp-d> <urn:delivered> "bad" .'
        dates = '<urn:cmp-a> <urn:due-date> "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date>; <urn:actual-date> "2027-01-03"^^<http://www.w3.org/2001/XMLSchema#date> . <urn:cmp-b> <urn:due-date> "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date>; <urn:actual-date> "2027-01-01"^^<http://www.w3.org/2001/XMLSchema#date> .'
        data += f" {orders} {delivered} {dates} GRAPH {TARGET} {{ {orders} {delivered} {dates} }} GRAPH {SECOND} {{ {delivered} }}"
    if unions:
        data += " <urn:start> <urn:p> <urn:point>; <urn:next> <urn:a> . "
    if paths:
        data += " <urn:start> <urn:next> <urn:a> . <urn:a> <urn:next> <urn:b> . <urn:b> <urn:next> <urn:end> . "
    data += "".join(f"GRAPH <urn:benchmark:noise:{i}> {{ " +
                    " ".join(f"<urn:noise:{i}:{j}> <urn:p> <urn:other> ." for j in range(noise_size)) + " }"
                    for i in range(unrelated))
    cli("dataset-update", db, "-", data=("INSERT DATA {" + data + "}").encode("ascii"))
    head = (db / "HEAD").read_bytes()
    modes = ("scoped", "standard") if reverse else ("standard", "scoped")
    samples = {mode: {key: [] for key in queries} for mode in modes}

    def query(connection, sparql, expected):
        start = perf_counter_ns()
        connection.request("POST", "/v1/sparql", sparql.encode("ascii"), {
            "Content-Type": "application/sparql-query", "Accept": "text/tab-separated-values"})
        response = connection.getresponse()
        body = response.read()
        if optional or paths or unions or comparisons:
            elapsed = perf_counter_ns() - start
            # No ORDER BY is admitted in this slice. Compare exact TSV headers
            # and row multisets (including empty unbound cells).
            actual_lines, expected_lines = body.splitlines(), expected.splitlines()
            assert response.status == 200 and actual_lines[:1] == expected_lines[:1] and \
                sorted(actual_lines[1:]) == sorted(expected_lines[1:]), (response.status, body)
        else:
            assert (response.status, body) == (200, expected), (response.status, body)
        return elapsed if optional or paths or unions or comparisons else perf_counter_ns() - start

    with ExitStack() as stack:
        connections = {}
        for mode in modes:
            url = urlsplit(stack.enter_context(serving(binary, db, False, dataset=True,
                                dataset_disk_reads=True, workers=1, dataset_scope_named_reads=mode == "scoped",
                                dataset_scope_default_reads=(optional or paths or unions or comparisons or ordered or multi_filters or filtered_counts or variable_aggregates or boolean_filters or values_aggregates or filter_values or bound_comparisons) and mode == "scoped")))
            conn = HTTPConnection(url.hostname, url.port, timeout=20)
            stack.callback(conn.close)
            connections[mode] = conn
        for i in range(iterations + 20):
            pair = modes[::-1] if i % 2 else modes
            for key, (text, expected) in queries.items():
                for mode in pair:
                    elapsed = query(connections[mode], text, expected)
                    if i >= 20:
                        samples[mode][key].append(elapsed)
    assert (db / "HEAD").read_bytes() == head
    def latency(values):
        ordered = sorted(values)
        return {f"p{p}_ms": round(ordered[math.ceil(len(ordered) * p / 100) - 1] / 1e6, 3)
                for p in (50, 95)}
    return {"named_graphs": unrelated + (2 if joins or counts or values or sameterm or optional or paths or unions or comparisons or ordered or multi_filters or filtered_counts or variable_aggregates or boolean_filters or values_aggregates or filter_values or bound_comparisons else 1), "unrelated_triples": unrelated * noise_size,
            "samples_per_shape_and_mode": iterations, "first_mode": modes[0],
            "head_sha256": hashlib.sha256(head).hexdigest(),
            "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
            "latency": {mode: {shape: latency(values) for shape, values in shapes.items()}
                        for mode, shapes in samples.items()}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--unrelated", type=int, default=128)
    p.add_argument("--iterations", type=int, default=120)
    p.add_argument("--noise-size", type=int, default=16, help="triples per irrelevant graph")
    p.add_argument("--reverse", action="store_true")
    profile = p.add_mutually_exclusive_group()
    profile.add_argument("--joins", action="store_true", help="measure two named graphs and default-plus-named JOINs")
    profile.add_argument("--counts", action="store_true", help="measure cross-graph COUNT and grouped DISTINCT COUNT")
    profile.add_argument("--values", action="store_true", help="measure inline/trailing and joined VALUES bindings")
    profile.add_argument("--sameterm", action="store_true", help="measure restricted named RDF identity filters")
    profile.add_argument("--optional", action="store_true", help="measure flat local and cross-graph OPTIONAL")
    profile.add_argument("--paths", action="store_true", help="measure local and joined property paths")
    profile.add_argument("--unions", action="store_true", help="measure flat local and cross-graph UNION")
    profile.add_argument("--comparisons", action="store_true", help="measure scalar numeric and date comparisons")
    profile.add_argument("--ordered", action="store_true", help="measure exact variable ORDER BY and pagination")
    profile.add_argument("--multi-filters", action="store_true", help="measure conjunctions of scalar comparisons")
    profile.add_argument("--filtered-counts", action="store_true", help="measure COUNT over bounded compound scalar filters")
    profile.add_argument("--variable-aggregates", action="store_true", help="measure variable SUM, AVG, MIN and MAX over restricted groups")
    profile.add_argument("--boolean-filters", action="store_true", help="measure bounded OR and NOT over scalar comparisons")
    profile.add_argument("--values-aggregates", action="store_true", help="measure filter-free variable aggregates with VALUES")
    profile.add_argument("--filter-values", action="store_true", help="measure bounded scalar filters combined with VALUES and variable aggregates")
    profile.add_argument("--bound-comparisons", action="store_true", help="measure mandatory variable-to-variable comparisons for quantities and dates")
    a = p.parse_args()
    if not (0 <= a.unrelated <= 512 and 100 <= a.iterations <= 1000 and
            1 <= a.noise_size <= 1024 and a.unrelated * a.noise_size <= 131072):
        p.error("use 0..512 unrelated graphs, 1..1024 triples per graph (at most 131072 total), and 100..1000 samples")
    with TemporaryDirectory(prefix="triplebit-named-disk-scope-") as d:
        print(json.dumps(measure(a.binary.resolve(), Path(d) / "dataset", a.unrelated, a.iterations, a.reverse, a.joins, a.counts, a.values, a.sameterm, a.optional, a.paths, a.noise_size, a.unions, a.comparisons, a.ordered, a.multi_filters, a.filtered_counts, a.variable_aggregates, a.boolean_filters, a.values_aggregates, a.filter_values, a.bound_comparisons),
                         sort_keys=True))
