"""Compare RDF graphs and read result-set graphs produced by W3C manifest conversions."""

from collections import defaultdict
import json
import re


# N-Triples terms emitted by RIOT, with an optional IRI as the N-Quads graph.
QUAD = re.compile(r'(?P<s><[^>]*>|_:\S+)\s+(?P<p><[^>]*>)\s+'
                  r'(?P<o><[^>]*>|_:\S+|"(?:[^"\\]|\\.)*"(?:\^\^<[^>]*>|@[\w-]+)?)'
                  r'(?:\s+(?P<g><[^>]*>))?\s*\.\s*')


def quad(line):
    match = QUAD.fullmatch(line)
    if not match:
        raise ValueError(f"invalid converted RDF statement: {line}")
    return match.groups()


def graph_rows(lines):
    rows = set()
    for line in lines:
        if not line.endswith(" ."):
            raise ValueError(f"invalid N-Triples line: {line}")
        subject, predicate, obj = line[:-2].split(maxsplit=2)
        rows.add((subject, predicate, obj))
    return rows


def equivalent_graphs(left, right):
    if left == right:
        return True
    if len(left) != len(right):
        return False
    # Fixed terms prune most candidates before trying a dataset-wide bijection.
    def ground(row):
        return all(not term.startswith("_:") for term in row)
    if {r for r in left if ground(r)} != {r for r in right if ground(r)}:
        return False
    left = [r for r in left if not ground(r)]
    right = [r for r in right if not ground(r)]
    candidates = []
    for row in left:
        options = [other for other in right if all(
            (b.startswith("_:") if a.startswith("_:") else a == b) for a, b in zip(row, other))]
        if not options:
            return False
        candidates.append((row, options))
    candidates.sort(key=lambda entry: len(entry[1]))

    def extend(index, mapping, used):
        if index == len(candidates):
            return True
        row, options = candidates[index]
        for other in options:
            assigned = dict(mapping)
            targets = set(used)
            for a, b in zip(row, other):
                if not a.startswith("_:"):
                    continue
                if a in assigned:
                    if assigned[a] != b:
                        break
                elif b in targets:
                    break
                else:
                    assigned[a] = b
                    targets.add(b)
            else:
                if extend(index + 1, assigned, targets):
                    return True
        return False

    return extend(0, {}, set())


def equivalent_blank_bindings(left, right):
    # A row node per occurrence preserves duplicates. Row and value blanks use
    # disjoint namespaces so only a consistent renaming can match both bags.
    def as_graph(rows):
        result = set()
        for n, row in enumerate(rows):
            subject = f"_:row{n}"
            result.add((subject, "type", "binding"))
            for i, value in enumerate(row):
                obj = "_:value" + value[2:] if isinstance(value, str) and value.startswith("_:") else repr(value)
                result.add((subject, str(i), obj))
        return result
    return equivalent_graphs(as_graph(left), as_graph(right))


def result_set(graph, columns):
    ns = "http://www.w3.org/2001/sw/DataAccess/tests/result-set#"
    properties = defaultdict(list)
    for s, p, o in graph:
        properties[s, p].append(o)
    root, = [s for s, p, o in graph if p == "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
             and o == f"<{ns}ResultSet>"]
    def values(s, attribute):
        return properties[s, f"<{ns}{attribute}>"]
    if sorted(json.loads(x) for x in values(root, "resultVariable")) != sorted(columns):
        raise ValueError("SPARQL result-set graph has different projected variables")
    rows = []
    for solution in values(root, "solution"):
        row = {}
        for binding in values(solution, "binding"):
            key, = values(binding, "variable")
            value, = values(binding, "value")
            row[json.loads(key)] = value
        rows.append(tuple(row.get(c, "") for c in columns))
    return rows
