"""Negotiate v1 query result media types and encode RDF bindings as SPARQL Results JSON."""
import json
import re


TSV = "text/tab-separated-values"
JSON_RESULTS = "application/sparql-results+json"
_ESCAPES = {"t": "\t", "b": "\b", "n": "\n", "r": "\r", "f": "\f",
            '"': '"', "'": "'", "\\": "\\"}
_ESCAPE = re.compile(r"""\\(?:u[\da-fA-F]{4}|U[\da-fA-F]{8}|[tbnrf"'\\])""")


def preferred_type(accept, default, offers=None):
    offers = tuple(offers) if offers is not None else ((TSV, JSON_RESULTS) if default == TSV else (default,))
    if not accept:
        return default
    ranges = []
    for item in accept.split(","):
        name, *params = (part.strip().lower() for part in item.split(";"))
        quality = 1.0
        for param in params:
            key, _, value = param.partition("=")
            if key.strip() == "q":
                value = value.strip()
                quality = float(value) if re.fullmatch(r"(?:0(?:\.\d{0,3})?|1(?:\.0{0,3})?)", value) else 0
                break
            if key.strip() != "charset" or value.strip().strip('"') != "utf-8":
                quality = 0
                break
        ranges.append((name, quality))

    def score(offer):
        major = offer.partition("/")[0] + "/*"
        specificity, quality = max(((2 if name == offer else 1 if name == major else 0, q)
                                    for name, q in ranges if name in (offer, major, "*/*")), default=(-1, 0))
        return quality, specificity

    choice = max(offers, key=score)
    return choice if score(choice)[0] > 0 else None


def unescape(value):
    def character(match):
        code = match[0][1:]
        return chr(int(code[1:], 16)) if code[0] in "uU" else _ESCAPES[code]
    return _ESCAPE.sub(character, value)


def binding(term):
    if term.startswith("<") and term.endswith(">"):
        return {"type": "uri", "value": unescape(term[1:-1])}
    if term.startswith("_:"):
        return {"type": "bnode", "value": term[2:]}
    if not term.startswith('"'):
        raise ValueError("invalid engine literal")
    # The engine emits canonical N-Triples spelling. Skip escaped characters
    # while locating the lexical delimiter; an IRI datatype may contain '@'.
    i = 1
    while i < len(term) and term[i] != '"':
        i += 2 if term[i] == "\\" else 1
    if i >= len(term):
        raise ValueError("unterminated engine literal")
    value = {"type": "literal", "value": unescape(term[1:i])}
    suffix = term[i+1:]
    if suffix.startswith("@"):
        value["xml:lang"] = suffix[1:]
    elif suffix.startswith("^^<") and suffix.endswith(">"):
        value["datatype"] = unescape(suffix[3:-1])
    elif suffix:
        raise ValueError("invalid engine literal suffix")
    return value


def encode_bindings(source, target, limit):
    def write(data):
        if target.tell() + len(data) > limit:
            raise OverflowError("encoded result exceeds response limit")
        target.write(data)

    def encode(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    header = source.readline().decode().removesuffix("\n")
    names = [v.removeprefix("?") for v in header.split("\t")] if header else []
    write(b'{"head":{"vars":' + encode(names) + b'},"results":{"bindings":[')
    for index, line in enumerate(source):
        if index:
            write(b",")
        cells = line.decode().removesuffix("\n").split("\t") if names else []
        if len(cells) != len(names):
            raise ValueError("wrong binding count")
        write(encode({name: binding(term) for name, term in zip(names, cells) if term}))
    write(b"]}}")
