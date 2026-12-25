"""Exact regression for response-local JSON binding assembly/cache.

Run with PYTHONPATH=python python3 tests/json_bindings_encoder.py.
The reference is the production encoder before this change, including
its limit accounting and error order. No user data or server needed.
"""
import io
import json
import random
import tracemalloc

from triplebit_http.results import _header, _rows, _write_limited, binding, encode_bindings

LIMIT = 16 * 1024 * 1024


def reference(source, target, limit):
    def write(data):
        _write_limited(target, data, limit)

    def encode(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    names = _header(source)
    write(b'{"head":{"vars":' + encode(names) + b'},"results":{"bindings":[')
    for index, cells in enumerate(_rows(source, len(names))):
        if index:
            write(b",")
        write(encode({name: binding(term) for name, term in zip(names, cells) if term}))
    write(b"]}}")


def invoke(encoder, source, limit, initial=b""):
    output = io.BytesIO()
    output.write(initial)
    try:
        encoder(io.BytesIO(source), output, limit)
    except Exception as exc:
        return type(exc), str(exc), output.getvalue()
    return None, "", output.getvalue()


def same(source, limit=LIMIT, initial=b""):
    a = invoke(reference, source, limit, initial)
    b = invoke(encode_bindings, source, limit, initial)
    assert a == b, (source[:100], limit, a[0:2], b[0:2])
    return a


terms = [
    "", "<urn:r:s>", r"<urn:unicode:\u0041\U0001F600>", "<urn:中é😀>",
    "_:blank", "_:☃", '""', '"普通文字 é😀"', r'"line\t\b\n\r\f\"\'\\end"',
    r'"\u0000\U0001F600\u2028\u2029"', '"语言"@zh-Hans',
    '"not-an-int"^^<http://www.w3.org/2001/XMLSchema#integer>',
    '"001"^^<http://www.w3.org/2001/XMLSchema#integer>',
    '"false"^^<http://www.w3.org/2001/XMLSchema#boolean>',
    r'"tip"^^<urn:datatype:foo@bar\u0041>', r'"unknown\q"',
    '"'+("长"*257)+'"', '"'+("x"*2000)+'"',
    '"'+(r"\u0000"*42)+'"', # short lexical input; escape-expanding output
    r'"\uD800"',  # same UnicodeEncodeError behavior for a surrogate
]
valid = terms[:-1]
rnd = random.Random(20261225)


def rows(names, cells):
    return ("\t".join(names) + "\n" +
            "".join("\t".join(row) + "\n" for row in cells)).encode("utf8")


for term in terms:
    same(rows(("?x",), [(term,)]))
same(rows(("?x", "?y"), [(terms[-1], "not-a-term")]))
for names, values in (
    ((), [(), ()]), (("?x", "?x"), [("", terms[1]), (terms[1], ""),
                                   (terms[1], terms[2])]),
    (("?x", "?中", '?quoted"key'), [tuple(valid[i] for i in (1, 8, 0)),
                                   tuple(valid[i] for i in (0, 3, 9))]),
    (("?", "?x"), [("", terms[8])]),
):
    payload = rows(names, values)
    same(payload)
    exact = same(payload)[2]
    for cap in range(max(0, len(exact)-5), len(exact)+3):
        same(payload, cap)
        same(payload, cap+2, b"prefix:")

# Empty/header-only/malformed counts and lexical suffix validation.
for raw in (b"", b"\n", b"?a\t?b\n", b"?a\t?b\n<urn:x>\n",
            b"?a\n<urn:x>\t<urn:y>\n", b"?a\nnot-a-term\n",
            b'?a\n"unterminated\n', b'?a\n"x"junk\n',
            b"?a\n\xff\n", b"?a\n<urn:x>\nnot-a-term\n"):
    for cap in (0, 45, 64, LIMIT):
        same(raw, cap)

# Multiple columns, repeating terms, unbounds and rare long lexicals.
random_payload = rows(("?x", "?y", "?z"),
                      [tuple(rnd.choice(valid) for _ in range(3)) for _ in range(300)])
same(random_payload)
# Saturate all possible cache slots with distinct, short literals, interleave
# common terms; ensure exact once full, not replacing values or lexical forms.
unique = rows(("?uri", "?v", "?common"),
              [(f"<urn:subject:{i}>", f'"unique-{i}"^^<urn:datatype>',
                valid[12+(i%3)]) for i in range(5000)])
same(unique)
same(unique, len(same(unique)[2])-1)


class Generated:
    def __init__(self, n):
        self.n = n

    def readline(self):
        return b"?x\t?v\n"

    def __iter__(self):
        for i in range(self.n):
            yield f'<urn:x:{i}>\t"unique-{i}-{"x"*180}"^^<urn:datatype>\n'.encode()


class CountingSink:
    def __init__(self):
        self.n = 0

    def tell(self):
        return self.n

    def write(self, data):
        self.n += len(data)


def peak(n):
    tracemalloc.start()
    try:
        output = CountingSink()
        encode_bindings(Generated(n), output, LIMIT)
        return tracemalloc.get_traced_memory()[1], output.n
    finally:
        tracemalloc.stop()


# Output is not retained; distinct short lexical churn should plateau.
small, small_bytes = peak(2048)
large, large_bytes = peak(8192)
assert large_bytes > 3 * small_bytes
assert large < small + 128 * 1024, (small, large)
assert large < 2 * 1024 * 1024, large
print(f"exact JSON bytes/errors/limits/cache churn; cache peak {small}->{large} bytes")
