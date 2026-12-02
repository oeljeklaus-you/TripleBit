"""Negotiate v1 result media types and encode SELECT bindings."""
import csv
import json
import re
from xml.sax.saxutils import escape


TSV = "text/tab-separated-values"
CSV = "text/csv"
JSON_RESULTS = "application/sparql-results+json"
XML_RESULTS = "application/sparql-results+xml"
_XML_INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_XML_START = b'<?xml version="1.0" encoding="UTF-8"?><sparql xmlns="http://www.w3.org/2005/sparql-results#">'


class UnrepresentableXml(ValueError):
    pass

_ESCAPES = {"t": "\t", "b": "\b", "n": "\n", "r": "\r", "f": "\f",
            '"': '"', "'": "'", "\\": "\\"}
_ESCAPE = re.compile(r"""\\(?:u[\da-fA-F]{4}|U[\da-fA-F]{8}|[tbnrf"'\\])""")


def preferred_type(accept, default, offers=None):
    if offers is not None:
        offers = tuple(offers)
    elif default == TSV:
        offers = (TSV, JSON_RESULTS, CSV, XML_RESULTS)
    elif default == JSON_RESULTS:
        offers = (JSON_RESULTS, XML_RESULTS)
    else:
        offers = (default,)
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
            value = value.strip().strip('"')
            if key.strip() == "charset" and value == "utf-8":
                continue
            if name == CSV and key.strip() == "header" and value == "present":
                continue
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


def _header(source):
    header = source.readline().decode("utf-8").removesuffix("\n")
    return [v.removeprefix("?") for v in header.split("\t")] if header else []


def _rows(source, columns):
    for line in source:
        text = line.decode("utf-8").removesuffix("\n")
        cells = text.split("\t") if columns else ([] if not text else [text])
        if len(cells) != columns:
            raise ValueError("wrong binding count")
        yield cells


def _write_limited(target, data, limit):
    if target.tell() + len(data) > limit:
        raise OverflowError("encoded result exceeds response limit")
    target.write(data)


def encode_bindings(source, target, limit):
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


def encode_csv(source, target, limit):
    # csv.writer only needs a write() method. Use UTF-8 byte accounting and
    # a row at a time instead of building another complete results table.
    class Sink:
        def write(self, row):
            _write_limited(target, row.encode("utf-8"), limit)

    def cell(term):
        if not term or term.startswith("_:"):
            return term
        return binding(term)["value"]

    names = _header(source)
    writer = csv.writer(Sink(), lineterminator="\r\n")
    writer.writerow(names)
    for cells in _rows(source, len(names)):
        writer.writerow(cell(term) for term in cells)


def _xml(value, attribute=False):
    if _XML_INVALID.search(value):
        raise UnrepresentableXml("RDF result contains a character not representable in XML 1.0")
    entities = {"\r": "&#13;"}
    if attribute:
        entities.update({'"': "&quot;", "\n": "&#10;", "\t": "&#9;"})
    return escape(value, entities)


def encode_xml(source, target, limit, *, boolean=False):
    def write(data):
        _write_limited(target, data.encode("utf-8"), limit)

    _write_limited(target, _XML_START, limit)
    if boolean:
        result = json.load(source)["boolean"]
        write("<head/><boolean>" + ("true" if result else "false") + "</boolean></sparql>")
        return

    names = _header(source)
    write("<head>")
    for name in names:
        write('<variable name="' + _xml(name, attribute=True) + '"/>')
    write("</head><results>")
    for cells in _rows(source, len(names)):
        write("<result>")
        for name, term in zip(names, cells):
            if not term:
                continue
            rdf = binding(term)
            tag = rdf["type"]
            attrs = ""
            for key in ("xml:lang", "datatype"):
                if key in rdf:
                    attrs += ' ' + key + '="' + _xml(rdf[key], attribute=True) + '"'
            write('<binding name="' + _xml(name, attribute=True) + '"><' + tag + attrs + '>' +
                  _xml(rdf["value"]) + '</' + tag + '></binding>')
        write("</result>")
    write("</results></sparql>")
