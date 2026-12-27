"""Exercise the installed HTTP endpoint and public v1 client over loopback."""
import argparse
import fcntl
from contextlib import contextmanager, redirect_stderr
from email.message import Message
from io import BytesIO, StringIO
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import hashlib
import os
import secrets
import subprocess
import sys
import tempfile
import time
from threading import Event, Lock, Thread
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode, urlsplit
from urllib.error import HTTPError
from unittest.mock import patch
import json


@contextmanager
def serving(binary, database, updates, endpoint=None, **options):
    from triplebit_http.server import Endpoint
    with (endpoint or Endpoint)(binary, database, updates=updates, memory_mib=1, **options) as service:
        thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield f"http://127.0.0.1:{service.server_port}"
        finally:
            service.shutdown()
            thread.join()


def expect_error(call, status, code):
    from triplebit_http import ServiceError
    try:
        call()
    except ServiceError as error:
        assert (error.status, error.code) == (status, code), (error.status, error.code)
    else:
        raise AssertionError("missing SDK error")


def with_busy_retry(call, pause=time.sleep):
    """Retry only the service's explicit refusal before execution."""
    from triplebit_http import ServiceError
    for retry in range(4):
        try:
            return call(), retry
        except ServiceError as error:
            if (error.status, error.code) != (503, "busy") or retry == 3:
                raise
            pause(1)


def request_body_framing_case(extra_headers, length_headers, body):
    # BaseHTTPRequestHandler uses this exact stdlib header parser. Preserve
    # field order/duplicates rather than normalizing them through a dict.
    from http.client import parse_headers
    from types import SimpleNamespace
    from triplebit_http.server import Handler, Problem

    wire = BytesIO(extra_headers + length_headers + b"\r\n" + body)
    parsed = parse_headers(wire)
    read_calls, timeouts, dispatched = [], [], []

    class RecordedBody:
        def read1(self, size):
            read_calls.append(size)
            return wire.read1(size)

    connection = SimpleNamespace(gettimeout=lambda: 5, settimeout=timeouts.append)
    handler = SimpleNamespace(headers=parsed, rfile=RecordedBody(), connection=connection,
                              server=SimpleNamespace(timeout_ms=1000))
    header_end = wire.tell()
    try:
        result = Handler.read_body(handler)
    except Problem as error:
        return (error.status, error.code, str(error), error.write_outcome,
                read_calls, timeouts, dispatched, wire.tell() - header_end,
                parsed.get_all("Transfer-Encoding"))
    # Stand-in for the caller's dispatch point. A rejected frame cannot
    # reach it. This fixture deliberately starts no server/native engine.
    dispatched.append(result)
    return (200, result, read_calls, timeouts, dispatched,
            wire.tell() - header_end, parsed.get_all("Transfer-Encoding"))


def check_request_body_framing():
    body = b"INSERT DATA { <urn:fixture> <urn:p> <urn:o> }"
    declared = f"Content-Length: {len(body)}\r\n".encode("ascii")
    for header in (
        b"Transfer-Encoding:\r\n",
        b"Transfer-Encoding: \t\r\n",
        b"Transfer-Encoding: chunked\r\n",
        b"Transfer-Encoding: identity\r\n",
        b"Transfer-Encoding:\r\nTransfer-Encoding: chunked\r\n",
        b"Transfer-Encoding: chunked\r\nTransfer-Encoding:\r\n",
        b"tRaNsFeR-EnCoDiNg:\r\n",
        b"Transfer-Encoding:\r\nTransfer-Encoding:\r\n",
    ):
        result = request_body_framing_case(header, declared, body)
        assert result[:8] == (411, "length_required", "a single Content-Length is required",
                              None, [], [], [], 0), (header, result)
        assert result[8] is not None
    for lengths in (b"", declared * 2):
        result = request_body_framing_case(b"", lengths, body)
        assert result == (411, "length_required", "a single Content-Length is required",
                          None, [], [], [], 0, None), result
    for valid in (body, b""):
        result = request_body_framing_case(b"", f"Content-Length: {len(valid)}\r\n".encode("ascii"), valid)
        assert result[:2] == (200, valid)
        assert result[2] == ([len(valid)] if valid else [])
        assert result[3][-1] == 5 and result[4:] == ([valid], len(valid), None), result


def check_numeric_loopback(binary, root):
    from triplebit_http.server import Endpoint

    with patch("socket.getfqdn", side_effect=AssertionError("loopback must not depend on reverse DNS")):
        with Endpoint(binary, root) as service:
            assert service.server_name == "127.0.0.1"
            assert service.server_port == service.server_address[1] and service.server_port != 0


def check_busy_retry_policy():
    from triplebit_http import ServiceError
    waits = []
    busy = ServiceError(503, "busy", "queue full")

    def series(*results):
        it = iter(results)

        def step():
            result = next(it)
            if isinstance(result, Exception):
                raise result
            return result

        return step

    assert with_busy_retry(series(busy, busy, True), waits.append) == (True, 2)
    assert waits == [1, 1]
    for failures, expected_waits in (
        ((busy,) * 4, 3),
        ((ServiceError(503, "engine_unavailable", "other 503"),), 0),
        ((ServiceError(409, "conflict", "write may need new input"),), 0),
        ((TimeoutError(),), 0),
    ):
        waits.clear()
        try:
            with_busy_retry(series(*failures), waits.append)
        except Exception as error:
            assert error is failures[-1] and waits == [1] * expected_waits
        else:
            raise AssertionError("non-retryable or exhausted failure was swallowed")


def exercise(binary, directory):
    from triplebit_http import Client, Table
    db = directory / "graph.tb"
    subprocess.run([binary, "build", "-", db], input=b'<urn:a> <urn:p> "hello" .\n', check=True)
    with serving(binary, db, False) as url:
        client = Client(url)
        assert client.query("ASK { ?s ?p ?o }") is True
        expect_error(lambda: client.update("CLEAR DEFAULT"), 403, "read_only")
    with serving(binary, db, True) as url:
        client = Client(url)
        assert client.query("SELECT ?s ?x { ?s <urn:p> ?o OPTIONAL { ?s <urn:missing> ?x } }") == Table(
            ("s", "x"), (("<urn:a>", None),))
        assert client.query("SELECT ?s { ?s <urn:missing> ?o }") == Table(("s",), ())
        assert client.query("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }") == '<urn:a> <urn:p> "hello" .\n'
        client.update('INSERT DATA { <urn:b> <urn:p> "北京"@zh }')
        assert client.query('ASK { <urn:b> <urn:p> "北京"@zh }')
        expect_error(lambda: client.query("SELECT {"), 400, "invalid_sparql")
        expect_error(lambda: client.update("INSERT DATA {"), 400, "invalid_sparql")
        assert client.query("ASK { <urn:missing> ?p ?o }") is False
        request = Request(url + "/v1/sparql", data=b"ASK {}", headers={"Content-Type": "text/plain"})
        try:
            urlopen(request)
        except HTTPError as exc:
            with exc:
                assert exc.code == 415 and json.load(exc)["code"] == "content_type"
        else:
            raise AssertionError("wrong media type accepted")
    with serving(binary, db, False) as url:
        assert Client(url).query('ASK { <urn:b> <urn:p> "北京"@zh }')
    return db


def concurrent_clients(binary, directory):
    from triplebit_http import Client
    from triplebit_http.server import Endpoint

    db = directory / "parallel.tb"
    subprocess.run([binary, "build", "-", db], input=b"<a> <p> <b> .", check=True)
    writer_entered, reader_entered, release = Event(), Event(), Event()

    class HeldEndpoint(Endpoint):
        def _execute(self, update, body, output, control):
            if body.startswith(b"# held"):
                (writer_entered if update else reader_entered).set()
                assert release.wait(10), "request was never released"
            return super()._execute(update, body, output, control)

    with serving(binary, db, True, HeldEndpoint, workers=2, queue_size=0) as url:
        client = Client(url)
        with ThreadPoolExecutor(max_workers=2) as callers:
            writer = callers.submit(client.update, "# held\nINSERT DATA { <c> <p> <d> }")
            reader = callers.submit(client.query, "# held\nASK { <a> <p> <b> }")
            try:
                assert writer_entered.wait(5) and reader_entered.wait(5), "HTTP requests did not overlap"
                expect_error(lambda: client.query("ASK {}"), 503, "busy")
            finally:
                release.set()
            writer.result(timeout=10)
            assert reader.result(timeout=10)
        assert client.query("ASK { <c> <p> <d> }")
        with urlopen(url + "/v1/metrics") as response:
            assert b"triplebit_rejected_connections_total 1\n" in response.read()

    with serving(binary, db, True, workers=4, queue_size=16) as url:
        client = Client(url)
        with ThreadPoolExecutor(max_workers=8) as callers:
            list(callers.map(lambda i: client.update(f"INSERT DATA {{ <writer{i}> <done> <yes> }}"), range(16)))
        assert len(client.query("SELECT ?s { ?s <done> <yes> }").rows) == 16


def resident_engine(binary, directory):
    from unittest.mock import patch
    from triplebit_http import Client
    db = directory / "resident.tb"
    rows = "".join(f"<s{i}> <p> <o> .\n" for i in range(2000))
    subprocess.run([binary, "build", "-", db], input=rows.encode(), check=True)
    workers = []
    popen = subprocess.Popen

    def track(argv, *args, **kwargs):
        child = popen(argv, *args, **kwargs)
        if argv[1] == "protocol-worker":
            workers.append(child)
        return child

    with patch("subprocess.Popen", side_effect=track):
        # The normal visibility/recovery probes are not a 10ms performance
        # SLA on shared CI hosts. The Cartesian query below still exercises
        # a real, bounded timeout on the very same resident worker.
        with serving(binary, db, True, workers=1, timeout_ms=100) as url:
            client = Client(url)
            def visible():
                return client.query("ASK { <external> <p> <o> }")
            assert not visible()
            subprocess.run([binary, "insert", db, "-"], input=b"<external> <p> <o> .", check=True)
            assert visible()
            subprocess.run([binary, "checkpoint", db], check=True)
            assert visible()
            expect_error(lambda: client.query("SELECT ?s ?t { ?s <p> ?a . ?t <p> ?b }"), 504, "timeout")
            assert visible()
            client.update("DELETE DATA { <external> <p> <o> }")
            assert not visible()
            assert len(workers) == 1
            workers[0].kill()
            workers[0].wait(timeout=5)
            assert not visible() and len(workers) == 2
        assert all(worker.poll() is not None for worker in workers)


def client_cancellation(binary, directory):
    from unittest.mock import patch
    from triplebit_http import Client
    from triplebit_http.server import CancellableRead
    import time

    db = directory / "cancel.tb"
    rows = "".join(f"<s{i}> <p> <o> .\n" for i in range(2000))
    subprocess.run([binary, "build", "-", db], input=rows.encode(), check=True)
    attached = Event()
    original_attach = CancellableRead.attach

    def observe(control, child):
        original_attach(control, child)
        attached.set()

    with patch.object(CancellableRead, "attach", observe):
        with serving(binary, db, True, workers=1, queue_size=1) as url:
            client = Client(url)
            expect_error(lambda: client.cancel("unknown"), 404, "unknown_query")
            with urlopen(url + "/v1/queries", timeout=5) as response:
                assert response.headers.get("Cache-Control") == "no-store"
                assert json.load(response) == {"queries": []}
            try:
                urlopen(Request(url + "/v1/queries", headers={"Origin": "https://example.invalid"}), timeout=5)
            except HTTPError as error:
                with error:
                    assert error.code == 403 and json.load(error)["code"] == "origin"
            else:
                raise AssertionError("external origin could list queries")

            slow = "SELECT (COUNT(*) AS ?n) { ?s <p> ?x . ?t <p> ?y . ?u <p> ?z }"
            with ThreadPoolExecutor(max_workers=2) as calls:
                long = calls.submit(client.query, slow, query_id="long")
                assert attached.wait(5)
                pending = calls.submit(client.query, "ASK {}", query_id="pending")
                deadline = time.monotonic() + 5
                while True:
                    queries = client.list_queries()
                    if len(queries) == 2:
                        break
                    assert time.monotonic() < deadline
                    time.sleep(0.01)
                assert [(q.id, q.state) for q in queries] == [("long", "running"), ("pending", "queued")]
                assert all(q.elapsed_ms >= 0 for q in queries)
                client.cancel("pending")
                client.cancel("long")
                for future in (long, pending):
                    expect_error(lambda: future.result(timeout=5), 409, "query_cancelled")
            expect_error(lambda: client.cancel("long"), 404, "unknown_query")
            assert not client.list_queries()
            attached.clear()
            with ThreadPoolExecutor(max_workers=1) as calls:
                # Direct GET without a caller-supplied ID still appears and can be cancelled.
                def anonymous():
                    with urlopen(url + "/v1/sparql?" + urlencode({"query": slow}), timeout=10) as response:
                        return json.load(response)
                active = calls.submit(anonymous)
                assert attached.wait(5)
                auto, = client.list_queries()
                assert len(auto.id) == 32 and auto.state == "running"
                client.cancel(auto.id)
                try:
                    active.result(timeout=5)
                except HTTPError as error:
                    with error:
                        assert error.code == 409 and json.load(error)["code"] == "query_cancelled"
                else:
                    raise AssertionError("anonymous query completed despite cancellation")
            assert not client.list_queries()
            client.update("INSERT DATA { <survived> <p> <o> }")
            assert client.query("ASK { <survived> <p> <o> }", query_id="long")


def result_formats(binary, directory):
    import csv
    from io import BytesIO, StringIO
    from xml.etree import ElementTree
    from triplebit_http.results import UnrepresentableXml, encode_csv, encode_xml

    test_row = ('?x\n' + r'"< \" \r \n é"' + '\n').encode()
    target = BytesIO()
    encode_csv(BytesIO(test_row), target, 1024)
    encoded = target.getvalue()
    assert encoded == 'x\r\n"< "" \r \n é"\r\n'.encode()
    try:
        encode_csv(BytesIO(test_row), BytesIO(), len(encoded) - 1)
    except OverflowError:
        pass
    else:
        raise AssertionError("CSV serialization exceeds its output limit")

    xml_source = ('?x\n' + r'"a<&\"\r\n"' + '\n').encode()
    xml_target = BytesIO()
    encode_xml(BytesIO(xml_source), xml_target, 2048)
    assert ElementTree.fromstring(xml_target.getvalue()).find(".//{*}literal").text == 'a<&"\r\n'
    try:
        encode_xml(BytesIO(xml_source), BytesIO(), len(xml_target.getvalue()) - 1)
    except OverflowError:
        pass
    else:
        raise AssertionError("XML serialization exceeds its output limit")
    unrepresentable = ('?x\n' + r'"a\u0001"' + '\n').encode()
    try:
        encode_xml(BytesIO(unrepresentable), BytesIO(), 2048)
    except UnrepresentableXml:
        pass
    else:
        raise AssertionError("forbidden XML 1.0 character emitted")

    db = directory / "formats.tb"
    data = (r'<urn:a> <urn:label> "café\n\t\u5317"@fr . ' +
            r'_:blank <urn:label> "4"^^<http://www.w3.org/2001/XMLSchema#integer> .')
    subprocess.run([binary, "build", "-", db], input=data.encode(), check=True)
    with serving(binary, db, False) as url:
        def ask(query, accept):
            request = Request(url + "/v1/sparql", data=query.encode(),
                              headers={"Content-Type": "application/sparql-query", "Accept": accept})
            with urlopen(request) as response:
                return response.headers.get_content_type(), response.read()
        media = "application/sparql-results+json"
        query = "SELECT ?s ?label ?unbound { ?s <urn:label> ?label OPTIONAL { ?s <urn:unknown> ?unbound } } ORDER BY ?s"
        content_type, body = ask(query, media + ", text/*;q=0.2")
        result = json.loads(body)
        assert content_type == media and result["head"]["vars"] == ["s", "label", "unbound"]
        rows = sorted(result["results"]["bindings"], key=lambda row: row["s"]["type"])
        assert len(rows) == 2 and rows[0]["s"]["type"] == "bnode" and rows[0]["s"]["value"]
        assert rows[0]["label"] == {"type": "literal", "value": "4", "datatype": "http://www.w3.org/2001/XMLSchema#integer"}
        assert rows[1] == {"s": {"type": "uri", "value": "urn:a"},
                           "label": {"type": "literal", "value": "café\n\t北", "xml:lang": "fr"}}
        assert all("unbound" not in row for row in rows)
        for opt, accept, payload in (("json", media, body), ("tsv", "text/tab-separated-values",
                                                           ask(query, "text/tab-separated-values")[1])):
            for memory in ([], ["--memory-mib", "1"]):
                cmd = [binary, "query", str(db), "-", "--format", opt, *memory]
                cli = subprocess.run(cmd, input=query.encode(), check=True, capture_output=True)
                assert cli.stdout == payload, (cmd, accept, cli.stdout, payload)
        for query_ask in ("ASK {}", "ASK { ?s <urn:missing> ?o }"):
            cli = subprocess.run([binary, "query", str(db), "-", "--format", "json"],
                                 input=query_ask.encode(), check=True, capture_output=True)
            assert cli.stdout == ask(query_ask, media)[1]
        assert ask(query, media + ";q=0, */*;q=1")[0] == "text/tab-separated-values"
        assert json.loads(ask("SELECT ?s { ?s <urn:absent> ?x }", media)[1])["results"] == {"bindings": []}
        csv_media = "text/csv"
        selected, body = ask(query, "text/csv;header=present;charset=utf-8;q=1, " + media + ";q=0.5")
        assert selected == csv_media and body.endswith(b"\r\n")
        for opts in ([], ["--memory-mib", "1"]):
            command = [binary, "query", str(db), "-", "--format", "csv", *opts]
            disk = subprocess.run(command, input=query.encode(), check=True, capture_output=True)
            assert disk.stdout == body, (command, disk.stdout, body)
        records = list(csv.reader(StringIO(body.decode("utf-8"), newline="")))
        assert records[0] == ["s", "label", "unbound"]
        blank, iri = sorted(records[1:])
        assert blank[0].startswith("_:") and blank[1:] == ["4", ""]
        assert iri == ["urn:a", "café\n\t北", ""]
        assert ask(query, csv_media + ";q=0, text/*;q=1")[0] == "text/tab-separated-values"
        assert ask("SELECT ?s { ?s <urn:absent> ?x }", csv_media)[1] == b"s\r\n"
        xml_media = "application/sparql-results+xml"
        selected, body = ask(query, xml_media + ";q=0.9, " + media + ";q=0.3")
        ns = {"r": "http://www.w3.org/2005/sparql-results#"}
        xml = ElementTree.fromstring(body)
        assert selected == xml_media and xml.tag == "{" + ns["r"] + "}sparql"
        for opts in ([], ["--memory-mib", "1"]):
            command = [binary, "query", str(db), "-", "--format", "xml", *opts]
            cli = subprocess.run(command, input=query.encode(), check=True, capture_output=True)
            assert cli.stdout == body, (command, cli.stdout, body)
        assert [node.attrib["name"] for node in xml.findall("r:head/r:variable", ns)] == ["s", "label", "unbound"]
        xml_rows = [{entry.attrib["name"]: entry[0] for entry in node}
                    for node in xml.findall("r:results/r:result", ns)]
        assert len(xml_rows) == 2 and all("unbound" not in row for row in xml_rows)
        bnode, uri = sorted(xml_rows, key=lambda row: row["s"].tag)
        assert bnode["s"].tag.endswith("}bnode") and bnode["s"].text
        assert bnode["label"].attrib == {"datatype": "http://www.w3.org/2001/XMLSchema#integer"}
        assert bnode["label"].text == "4"
        assert uri["s"].text == "urn:a" and uri["label"].text == "café\n\t北"
        assert uri["label"].attrib == {"{http://www.w3.org/XML/1998/namespace}lang": "fr"}
        assert ask(query, xml_media + ";q=0, */*;q=1")[0] == "text/tab-separated-values"
        for q, expected in (("ASK {}", "true"), ("ASK { ?s <urn:missing> ?o }", "false")):
            fmt, payload = ask(q, xml_media)
            result = ElementTree.fromstring(payload)
            assert fmt == xml_media and result.find("r:boolean", ns).text == expected
            assert not result.findall("r:head/r:variable", ns)
            cli = subprocess.run([binary, "query", str(db), "-", "--format", "xml"],
                                 input=q.encode(), check=True, capture_output=True)
            assert cli.stdout == payload
        empty = ElementTree.fromstring(ask("SELECT ?s { ?s <urn:absent> ?x }", xml_media)[1])
        assert empty.find("r:results", ns) is not None and not empty.findall("r:results/r:result", ns)
        try:
            ask("ASK {}", csv_media)
        except HTTPError as exc:
            with exc:
                assert exc.code == 406 and json.load(exc)["code"] == "not_acceptable"
        else:
            raise AssertionError("ASK returned an unsupported CSV result")
        try:
            ask("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }", media)
        except HTTPError as exc:
            with exc:
                assert exc.code == 406 and json.load(exc)["code"] == "not_acceptable"
        else:
            raise AssertionError("unavailable graph result format accepted")


def sparql_protocol_forms(binary, directory):
    from triplebit_http import Client
    db = directory / "protocol-form.tb"
    subprocess.run([binary, "build", "-", db], input=b"<urn:a> <urn:p> <urn:b> .", check=True)

    def form(url, name, operation):
        body = urlencode({name: operation, "infer": "false"}).encode()
        request = Request(url + "/v1/sparql", data=body,
                          headers={"Content-Type": "application/x-www-form-urlencoded",
                                   "Accept": "application/sparql-results+json"})
        return urlopen(request)

    with serving(binary, db, True) as url:
        target = url + "/v1/sparql?" + urlencode({"query": "SELECT ?s WHERE { ?s <urn:p> <urn:b> }",
                                                   "infer": "false"})
        with urlopen(Request(target, headers={"Accept": "application/sparql-results+json"})) as response:
            assert json.load(response)["results"]["bindings"] == [{"s": {"type": "uri", "value": "urn:a"}}]
        with form(url, "query", "SELECT ?s WHERE { ?s <urn:p> <urn:b> }") as response:
            result = json.load(response)
            assert result["results"]["bindings"] == [{"s": {"type": "uri", "value": "urn:a"}}]
        with form(url, "update", "INSERT DATA { <urn:c> <urn:p> <urn:d> }") as response:
            assert response.status == 204
        assert Client(url).query("ASK { <urn:c> <urn:p> <urn:d> }")
        body = urlencode({"query": "ASK {}", "update": "CLEAR ALL"}).encode()
        try:
            urlopen(Request(url + "/v1/sparql", data=body,
                            headers={"Content-Type": "application/x-www-form-urlencoded"}))
        except HTTPError as error:
            with error:
                assert error.code == 400 and json.load(error)["code"] == "protocol_parameters"
        else:
            raise AssertionError("ambiguous SPARQL protocol form was accepted")

        def reject(suffix, status, code, data=None, media=None):
            headers = {"Content-Type": media} if media else {}
            try:
                urlopen(Request(url + "/v1/sparql" + suffix, data=data, headers=headers), timeout=5)
            except HTTPError as error:
                with error:
                    assert error.code == status and json.load(error)["code"] == code, (suffix, code)
            else:
                raise AssertionError((suffix, "invalid request accepted"))

        reject("?query=ASK+%7B%7D&query=ASK+%7B%7D", 400, "protocol_parameters")
        reject("?query=ASK+%7B%7D&update=CLEAR+ALL", 400, "protocol_parameters")
        reject("?update=CLEAR+ALL", 400, "protocol_parameters")
        reject("?query=%ZZ", 400, "protocol_parameters")
        reject("?query=%FF", 400, "encoding")
        reject("?query=ASK+%7B%7D&default-graph-uri=urn%3Ag", 400, "unsupported_dataset")
        reject("?named-graph-uri=urn%3Ag", 400, "unsupported_dataset", b"ASK {}", "application/sparql-query")
        reject("?default-graph-uri=urn%3Ag", 400, "unsupported_dataset", b"query=ASK+%7B%7D",
               "application/x-www-form-urlencoded")
        reject("", 400, "unsupported_dataset", b"update=CLEAR+ALL&using-graph-uri=urn%3Ag",
               "application/x-www-form-urlencoded")
        reject("?using-named-graph-uri=urn%3Ag", 400, "unsupported_dataset",
               b"CLEAR ALL", "application/sparql-update")
        reject("", 400, "encoding", b"query=%FF", "application/x-www-form-urlencoded")
        reject("", 400, "encoding", b"ASK {}", "application/sparql-query; charset=iso-8859-1")
        assert Client(url).query("ASK { <urn:c> <urn:p> <urn:d> }")


def sparql_service_base(binary, directory):
    from triplebit_http import Client, Table
    from triplebit_http.server import Endpoint, MAX_REQUEST_BYTES
    db = directory / "service-base"
    subprocess.run([binary, "dataset-create", db], check=True)
    base = "https://graph.example.test/catalog/v1/"
    seed = f"""INSERT DATA {{
      <{base}start> <{base}p> <{base}end> .
      GRAPH <urn:scoped> {{ <{base}scoped> <{base}p> <{base}end> }}
    }}"""
    subprocess.run([binary, "dataset-update", db, "-"], input=seed, text=True, check=True)
    for bad in ("", "relative", "ftp://example.test/", "https:///empty", "https://u:p@example.test/",
                "http://example.test:65536/", "https://example.test/#fragment", "https://example.test/%ZZ",
                "https://example.test/>\nINSERT DATA {}", "https://example.test/" + "a" * 2048):
        try:
            with Endpoint(binary, db, dataset=True, service_base=bad):
                raise AssertionError("an invalid service base started a listener")
        except ValueError as error:
            assert "SPARQL service base must be an absolute HTTP(S) IRI" in str(error)

    relative = "ASK { <start> <p> <end> }"
    with serving(binary, db, False, dataset=True) as url:
        assert Client(url).query(relative) is False
        assert Client(url).query(f"BASE <{base}>\n" + relative) is True

    for disk in (False, True):
        with serving(binary, db, False, dataset=True, dataset_disk_reads=disk, service_base=base) as url:
            client = Client(url)
            assert client.query(relative) is True
            assert client.query('SELECT (IRI("../item") AS ?iri) {}') == Table(
                ("iri",), (("<https://graph.example.test/catalog/item>",),))
            assert client.query("BASE <https://other.example.test/>\n" + relative) is False
            assert client.query("ASK { <scoped> <p> <end> }", default_graph_uris=["urn:scoped"]) is True
            query_string = urlencode({"query": relative})
            req = Request(url + "/v1/sparql?" + query_string, headers={
                "X-Forwarded-Host": "unrelated.example.test", "X-Forwarded-Proto": "http",
            })
            with urlopen(req, timeout=10) as response:
                assert json.load(response)["boolean"] is True
            scoped = Request(url + "/v1/sparql?default-graph-uri=urn%3Ascoped",
                             data=urlencode({"query": "ASK { <scoped> <p> <end> }"}).encode(),
                             headers={"Content-Type": "application/x-www-form-urlencoded"})
            with urlopen(scoped, timeout=10) as response:
                assert json.load(response)["boolean"] is True
            explain = Request(url + "/v1/explain", data=relative.encode(),
                              headers={"Content-Type": "application/sparql-query"})
            with urlopen(explain, timeout=10) as response:
                assert b"query_executed=false" in response.read()
            at_limit = relative.ljust(MAX_REQUEST_BYTES)
            expect_error(lambda: client.query(at_limit), 413, "request_too_large")
            expect_error(lambda: client.update("INSERT DATA { <bad> <p> <bad> }"), 403, "read_only")
            assert client.query(relative) is True

    with serving(binary, db, True, dataset=True, service_base=base) as url:
        client = Client(url)
        client.update("INSERT DATA { <mark> <p> <end> }; INSERT DATA { <mark2> <p> <end> }")
        assert client.query(f"ASK {{ <{base}mark> <{base}p> <{base}end> . "
                            f"<{base}mark2> <{base}p> <{base}end> }}") is True
        form = Request(url + "/v1/sparql", data=urlencode({
            "update": "BASE <../override/> INSERT DATA { <mark> <urn:p> <other> }",
        }).encode(), headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urlopen(form, timeout=10) as response:
            assert response.status == 204
        alternate = "https://graph.example.test/catalog/override/"
        assert client.query(f"ASK {{ <{alternate}mark> <urn:p> <{alternate}other> }}") is True
        assert client.query("ASK { <mark> <urn:p> <other> }") is False
    print("Configured SPARQL base resolves queries and updates without using the request host")


def sparql_protocol_datasets(binary, directory):
    from triplebit_http import Client, Table
    from triplebit_http.server import Endpoint
    db = directory / "protocol-dataset"
    subprocess.run([binary, "dataset-create", db], check=True)
    subprocess.run([binary, "dataset-update", db, "-"], check=True, input=b"""
        CREATE GRAPH <urn:empty>;
        INSERT DATA {
          <urn:default> <urn:p> <urn:o> .
          GRAPH <urn:one> {
            <urn:a> <urn:p> <urn:o> . <urn:shared> <urn:p> <urn:o>
          }
          GRAPH <urn:two> {
            <urn:b> <urn:p> <urn:o> . <urn:shared> <urn:p> <urn:o>
          }
          GRAPH <https://example.test/local> { <urn:local> <urn:p> <urn:o> }
          GRAPH <urn:encoded%2Fname> { <urn:encoded> <urn:p> <urn:o> }
        }
    """)
    # These are independent documents using the same source label, not a
    # single update with one blank node shared across graph patterns.
    with serving(binary, db, True, dataset=True) as url:
        for graph, triples in (("urn:blank:left", b'_:b <urn:name> "Ada" .\n'),
                               ("urn:blank:right", b'_:b <urn:code> "42" .\n')):
            url_path = url + "/v1/data?" + urlencode({"graph": graph})
            req = Request(url_path, data=triples, method="PUT",
                          headers={"Content-Type": "application/n-triples"})
            with urlopen(req, timeout=10) as response:
                assert response.status == 201
    default = "default-graph-uri"
    named = "named-graph-uri"
    form = "application/x-www-form-urlencoded"
    query_media = "application/sparql-query"
    update_media = "application/sparql-update"
    select = "SELECT ?s WHERE { ?s <urn:p> <urn:o> } ORDER BY ?s"
    names = "SELECT ?g WHERE { GRAPH ?g {} } ORDER BY ?g"

    def run(url, query, selectors=(), mode="get", error=None, *, content=None, in_url=(),
            accept="application/sparql-results+json"):
        api = url + "/v1/sparql"
        headers = {"Accept": accept}
        data = None
        if mode == "get":
            api += "?" + urlencode([("query", query), *selectors])
        elif mode == "form":
            if in_url:
                api += "?" + urlencode(in_url)
            data = urlencode([(content or "query", query), *selectors]).encode()
            headers["Content-Type"] = form
        elif mode == "direct":
            if selectors:
                api += "?" + urlencode(selectors)
            data = query.encode()
            headers["Content-Type"] = content or query_media
        for retry in range(4):
            try:
                with urlopen(Request(api, data=data, headers=headers), timeout=10) as response:
                    assert error is None, error
                    return response.read() if accept == "application/n-triples" else json.load(response)
            except HTTPError as exc:
                with exc:
                    detail = json.load(exc)
                    actual = (exc.code, detail.get("code"))
                # The one-worker fixture can transiently receive the explicit
                # pre-execution connection admission refusal while the previous
                # handler exits. Never retry a valid write or change its verdict.
                if actual == (503, "busy") and retry < 3 and (content not in ("update", update_media) or error is not None):
                    time.sleep(0.1)
                    continue
                assert actual == error, (exc.code, detail, error)
                return

    def values(result, variable):
        return [binding[variable]["value"] for binding in result["results"]["bindings"]]

    for disk in (False, True):
        # One reader process is reused across scopes, ordinary queries and errors.
        with serving(binary, db, True, dataset=True, dataset_disk_reads=disk, workers=1) as url:
            for mode in ("get", "form", "direct"):
                assert values(run(url, select, [(default, "urn:one"), (default, "urn:two"),
                                                (default, "urn:one")], mode), "s") == [
                    "urn:a", "urn:b", "urn:shared"]
                assert values(run(url, names, [(named, "urn:two"), (named, "urn:two"),
                                               (named, "urn:empty")], mode), "g") == ["urn:empty", "urn:two"]
            assert values(run(url, select, [(named, "urn:two")]), "s") == []
            assert values(run(url, names, [(default, "urn:two")]), "g") == []
            assert values(run(url, select, [(default, "urn:empty")]), "s") == []
            assert values(run(url, select, [(default, "https://example.test/local")]), "s") == ["urn:local"]
            assert values(run(url, select, [(default, "urn:encoded%2Fname")]), "s") == ["urn:encoded"]
            mixed = ("ASK { <urn:a> <urn:p> <urn:o> . GRAPH <urn:two> { <urn:b> <urn:p> <urn:o> } }")
            assert run(url, mixed, [(default, "urn:one"), (named, "urn:two")])["boolean"] is True
            conflicting = ("ASK FROM <urn:missing> FROM NAMED <urn:one> "
                           "{ <urn:a> <urn:p> <urn:o> . GRAPH <urn:two> { <urn:b> <urn:p> <urn:o> } }")
            assert run(url, conflicting, [(default, "urn:one"), (named, "urn:two")])["boolean"] is True
            hidden = "ASK FROM <urn:one> FROM NAMED <urn:two> { GRAPH <urn:two> {} }"
            assert run(url, hidden, [(default, "urn:one")])["boolean"] is False
            blank_sources = [(default, "urn:blank:left"), (default, "urn:blank:right")]
            merged = run(url, "SELECT DISTINCT ?s { ?s ?p ?o }", blank_sources)
            blanks = [row["s"] for row in merged["results"]["bindings"]]
            assert len(blanks) == 2 and all(term["type"] == "bnode" for term in blanks)
            assert len({term["value"] for term in blanks}) == 2
            joined = run(url, 'ASK { ?s <urn:name> "Ada" ; <urn:code> "42" }', blank_sources)
            assert joined["boolean"] is False
            construct = "CONSTRUCT { ?s <urn:p> <urn:o> } WHERE { ?s <urn:p> <urn:o> }"
            asserting = run(url, construct, [(default, "urn:one")], accept="application/n-triples")
            assert set(asserting.splitlines()) == {
                b"<urn:a> <urn:p> <urn:o> .", b"<urn:shared> <urn:p> <urn:o> ."}
            assert run(url, "DESCRIBE <urn:b>", [(default, "urn:two")],
                       accept="application/n-triples") == b"<urn:b> <urn:p> <urn:o> .\n"
            for bad in ("", "<urn:one>", "relative", "urn:one\n", "urn:" + "a" * 2049):
                run(url, select, [(default, bad)], error=(400, "dataset_parameters"))
            run(url, select, [(named, "urn:two")] * 17, error=(400, "dataset_parameters"))
            run(url, select, [(named, "https://example.test/unregistered")],
                error=(400, "unregistered_dataset_graph"))
            run(url, select, [(default, "urn:two"), (default, "urn:missing")],
                error=(400, "unregistered_dataset_graph"))
            run(url, " " * (1024 * 1024), [(default, "urn:one")], "direct", (413, "request_too_large"))
            assert values(run(url, select, mode="form",
                              in_url=[(default, "urn:one"), (default, "urn:two"), (default, "urn:one")]), "s") == [
                "urn:a", "urn:b", "urn:shared"]
            assert run(url, conflicting, mode="form",
                       in_url=[(default, "urn:one"), (named, "urn:two")])["boolean"] is True
            assert values(run(url, select, mode="form", in_url=[(default, "urn:encoded%2Fname")]), "s") == [
                "urn:encoded"]
            run(url, select, [(default, "urn:two")], "form", (400, "protocol_parameters"),
                in_url=[(default, "urn:one")])
            run(url, select, mode="form", in_url=[(default, "relative")],
                error=(400, "dataset_parameters"))
            run(url, select, mode="form", in_url=[(default, "urn:one")] * 17,
                error=(400, "dataset_parameters"))
            run(url, select, mode="form", in_url=[(default, "https://example.test/unregistered")],
                error=(400, "unregistered_dataset_graph"))
            run(url, select, mode="form", in_url=[("query", "ASK {}"), (default, "urn:one")],
                error=(400, "protocol_parameters"))
            before = json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"]
            run(url, "CLEAR ALL", mode="form", content="update", in_url=[(default, "urn:one")],
                error=(400, "unsupported_dataset"))
            run(url, "CLEAR ALL", [(named, "urn:one")], "direct", (400, "unsupported_dataset"),
                content=update_media)
            run(url, "CLEAR ALL", [(default, "urn:one")], "form", (400, "unsupported_dataset"),
                content="update")
            assert json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"] == before
            run(url, "SELECT {", [(default, "urn:one")], error=(400, "invalid_sparql"))
            assert values(run(url, select), "s") == ["urn:default"]
            assert values(run(url, names), "g") == [
                "https://example.test/local", "urn:blank:left", "urn:blank:right",
                "urn:empty", "urn:encoded%2Fname", "urn:one", "urn:two"]
            # Ordinary writes still work and do not change the selection policy.
            client = Client(url)
            table = client.query(select, default_graph_uris=["urn:one", "urn:two", "urn:one"])
            assert table == Table(("s",), (("<urn:a>",), ("<urn:b>",), ("<urn:shared>",)))
            assert client.query(conflicting, default_graph_uris=["urn:one"],
                                named_graph_uris=["urn:two"], query_id="scoped") is True
            assert client.query(hidden, default_graph_uris=["urn:one"]) is False
            assert client.query(select, default_graph_uris=["urn:encoded%2Fname"]).rows == (
                ("<urn:encoded>",),)
            assert client.query("DESCRIBE <urn:b>", default_graph_uris=["urn:two"]) == (
                "<urn:b> <urn:p> <urn:o> .\n")
            expect_error(lambda: client.query(select, named_graph_uris=["urn:missing"]),
                         400, "unregistered_dataset_graph")
            for argument, error in (("urn:one", TypeError), ([None], TypeError),
                                    (["urn:one"] * 17, ValueError)):
                try:
                    client.query(select, default_graph_uris=argument)
                except error:
                    pass
                else:
                    raise AssertionError("invalid SDK argument was accepted")
            assert client.query(select, named_graph_uris=(), default_graph_uris=[]).rows == (
                ("<urn:default>",),)
            client.update("INSERT DATA { <urn:writer> <urn:changed> <urn:yes> }")
            assert client.query("ASK { <urn:writer> <urn:changed> <urn:yes> }") is True
    with serving(binary, db, False, dataset=True) as url:
        assert run(url, "ASK { <urn:b> <urn:p> <urn:o> }", [(default, "urn:two")])["boolean"] is True

    running, release = Event(), Event()

    class HeldScopedQuery(Endpoint):
        def _execute(self, update, body, output, control, *, scoped=False):
            if scoped:
                running.set()
                assert release.wait(5), "test did not release the scoped read"
            return super()._execute(update, body, output, control, scoped=scoped)

    with serving(binary, db, False, HeldScopedQuery, dataset=True, workers=1, queue_size=1) as url:
        client = Client(url)
        with ThreadPoolExecutor(max_workers=1) as calls:
            pending = calls.submit(client.query, "ASK {}", query_id="scoped_cancel",
                                   default_graph_uris=["urn:one"])
            try:
                assert running.wait(5), "scoped query did not reach the worker"
                assert [(q.id, q.state) for q in client.list_queries()] == [("scoped_cancel", "running")]
                client.cancel("scoped_cancel")
            finally:
                release.set()
            expect_error(lambda: pending.result(timeout=5), 409, "query_cancelled")
        assert not client.list_queries()
        assert client.query("ASK {}", query_id="scoped_cancel") is True
    print("SPARQL protocol dataset selection passed in eager and disk reads")
    print("Protocol RDF merge preserves blank nodes from independent documents")
    print("Python SDK scoped queries and cancellation passed")


def sparql_protocol_update_datasets(binary, directory):
    from triplebit_http import Client
    db = directory / "protocol-update-dataset"
    subprocess.run([binary, "dataset-create", db], check=True)
    seed = b"""INSERT DATA {
      <urn:default> <urn:p> <urn:o> .
      GRAPH <urn:one> { <urn:one> <urn:p> <urn:o> . <urn:shared> <urn:p> <urn:o> }
      GRAPH <urn:two> { <urn:two> <urn:p> <urn:o> . <urn:shared> <urn:p> <urn:o> }
      GRAPH <urn:hidden> { <urn:hidden> <urn:p> <urn:o> }
    }"""
    subprocess.run([binary, "dataset-update", db, "-"], input=seed, check=True)
    default = "using-graph-uri"
    named = "using-named-graph-uri"

    def update(url, sparql, selectors, *, form=False, in_url=(), expected=None):
        headers = {"Content-Type": ("application/x-www-form-urlencoded" if form else "application/sparql-update")}
        url += "/v1/sparql"
        if form:
            body = urlencode([("update", sparql), *selectors]).encode()
            if in_url:
                url += "?" + urlencode(in_url)
        else:
            body = sparql.encode()
            url += "?" + urlencode(selectors)
        try:
            with urlopen(Request(url, data=body, headers=headers), timeout=10) as response:
                assert expected is None and response.status == 204 and response.read() == b"", expected
        except HTTPError as error:
            with error:
                assert (error.code, json.load(error)["code"]) == expected

    def version():
        return json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"]

    update_default = """INSERT { GRAPH <urn:write> { ?s <urn:matched> <urn:o> } }
        WHERE { ?s <urn:p> <urn:o> }"""
    before = version()
    with serving(binary, db, False, dataset=True) as url:
        update(url, update_default, [(default, "urn:one")], expected=(403, "read_only"))
        update(url, update_default, [(default, "urn:one")], form=True, expected=(403, "read_only"))
    assert version() == before

    with serving(binary, db, True, dataset=True) as url:
        client = Client(url)
        update(url, update_default, [(default, "urn:one"), (default, "urn:two"), (default, "urn:one")])
        found = client.query("SELECT ?s { GRAPH <urn:write> { ?s <urn:matched> <urn:o> } } ORDER BY ?s")
        assert found.rows == (("<urn:one>",), ("<urn:shared>",), ("<urn:two>",))
        ordered = """INSERT DATA { GRAPH <urn:created> { <urn:staged> <urn:p> <urn:o> } };
            INSERT { GRAPH <urn:write> { ?s <urn:stagedMatch> ?g } }
            WHERE { GRAPH ?g { ?s <urn:p> <urn:o> } }"""
        update(url, ordered, [(named, "urn:created"), (named, "urn:two")], form=True)
        matches = client.query("SELECT ?s ?g { GRAPH <urn:write> { ?s <urn:stagedMatch> ?g } } ORDER BY ?s")
        assert matches.rows == (("<urn:shared>", "<urn:two>"), ("<urn:staged>", "<urn:created>"),
                                ("<urn:two>", "<urn:two>"))
        before = version()
        stages_one = "INSERT DATA { GRAPH <urn:rollback> { <urn:x> <urn:p> <urn:o> } }; "
        for clause in ("WITH <urn:one> ", ""):
            text = stages_one + f"{clause}INSERT {{ ?s <urn:x> <urn:o> }} "
            text += ("USING NAMED <urn:one> " if not clause else "") + "WHERE { ?s <urn:p> <urn:o> }"
            update(url, text, [(named, "urn:two")], expected=(400, "dataset_conflict"))
        update(url, stages_one + update_default, [(default, "https://example.test/unregistered")],
               expected=(400, "unregistered_dataset_graph"))
        update(url, update_default, [(default, "urn:one")] * 17, expected=(400, "dataset_parameters"))
        update(url, update_default, [(default, "relative")], expected=(400, "dataset_parameters"))
        update(url, update_default, [(default, "urn:one")], form=True, in_url=[(named, "urn:two")],
               expected=(400, "unsupported_dataset"))
        update(url, update_default, [("default-graph-uri", "urn:one")], expected=(400, "unsupported_dataset"))
        assert version() == before and client.query("ASK { GRAPH <urn:rollback> {} }") is False
        assert client.query("ASK { GRAPH <urn:one> { <urn:one> <urn:p> <urn:o> } }") is True
    print("SPARQL protocol update scopes WHERE to local graphs and preserves atomic rollback")


def scoped_protocol_opens_selected_sources(binary, directory, reuse=False):
    """Remove unrelated fixture files to prove which graph payloads a read opens."""
    from triplebit_http import Client, Table
    db = directory / ("scoped-source-cache" if reuse else "scoped-source-isolation")

    def cli(*args, input=None):
        subprocess.run([binary, *args], input=input, check=True, stdout=subprocess.DEVNULL)

    def create_graph(name):
        before = set(db.glob("graph-*.tb"))
        cli("dataset-update", db, "-", input=f"CREATE GRAPH <{name}>".encode())
        new, = set(db.glob("graph-*.tb")) - before
        return new

    @contextmanager
    def withhold(*paths):
        moved = []
        try:
            for path in paths:
                held = path.with_suffix(".held")
                path.rename(held)
                moved.append((path, held))
            yield
        finally:
            for path, held in reversed(moved):
                held.rename(path)

    cli("dataset-create", db)
    default_payload, = db.glob("graph-*.tb")
    selected_payload = create_graph("urn:selected")
    create_graph("urn:second")
    unrelated_payload = create_graph("urn:noise")
    before = set(db.glob("delta-*.txn"))
    cli("dataset-update", db, "-", input=b"""
        INSERT DATA { GRAPH <urn:noise> { <urn:unrelated> <urn:p> <urn:o> } }
    """)
    unrelated_wal, = set(db.glob("delta-*.txn")) - before
    cli("dataset-update", db, "-", input=b"""
        INSERT DATA {
            <urn:ordinary-default> <urn:p> <urn:o> .
            <urn:match-1> <urn:link> <urn:match>; <urn:tag> <urn:duplicate> .
            <urn:match-2> <urn:link> <urn:match>; <urn:tag> <urn:duplicate> .
            <urn:miss> <urn:link> <urn:other>; <urn:tag> <urn:nonmatch> .
            GRAPH <urn:selected> {
                <urn:a> <urn:p> <urn:o> . <urn:shared> <urn:p> <urn:o> .
                <urn:selected-row> <urn:link> <urn:match>; <urn:tag> <urn:named-answer> .
            }
            GRAPH <urn:second> { <urn:b> <urn:p> <urn:o> . <urn:shared> <urn:p> <urn:o> }
            GRAPH <urn:noise> { <urn:noise-row> <urn:link> <urn:match>; <urn:tag> <urn:noise-answer> . }
        }
    """)
    head = (db / "HEAD").read_bytes()
    select = "SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY ?s"
    explicit = dict(default_graph_uris=["urn:selected", "urn:second"], named_graph_uris=["urn:selected"])
    expected = Table(("s",), (("<urn:a>",), ("<urn:b>",), ("<urn:shared>",)))
    for disk in (False, True):
        with serving(binary, db, False, dataset=True, dataset_disk_reads=disk) as reader:
            client = Client(reader)
            assert client.query(select, **explicit) == expected
            assert client.query(select).rows == (("<urn:ordinary-default>",),)
            with withhold(default_payload, unrelated_payload, unrelated_wal):
                assert client.query(select, **explicit) == expected
                assert client.query("""
                    ASK FROM <urn:bad> FROM NAMED <urn:noise> {
                        <urn:b> <urn:p> <urn:o> . GRAPH <urn:selected> { <urn:a> <urn:p> <urn:o> }
                    }
                """, **explicit)
                assert not client.query("ASK { GRAPH <urn:second> {} }", **explicit)
                assert not client.query("ASK { ?s ?p ?o }", named_graph_uris=["urn:selected"])
                expect_error(lambda: client.query(select), 500, "engine_error")
                with withhold(selected_payload):
                    # Registration of all requested names precedes graph acquisition.
                    expect_error(lambda: client.query(select, default_graph_uris=["urn:selected", "urn:unknown"]),
                                 400, "unregistered_dataset_graph")
                    expect_error(lambda: client.query(select, **explicit), 500, "engine_error")
            assert client.query(select, **explicit) == expected
    assert (db / "HEAD").read_bytes() == head
    print("Explicit protocol dataset opens only the selected graphs in eager and disk modes")

    from triplebit_http.server import Endpoint
    for options in (dict(dataset=False, dataset_disk_reads=True),
                    dict(dataset=True, dataset_disk_reads=False)):
        try:
            with Endpoint(binary, db, dataset_scope_default_reads=True, **options):
                raise AssertionError("invalid fast-path mode started")
        except ValueError as error:
            assert "default graph read scoping requires managed disk reads" in str(error)

    point = "SELECT ?s { ?s <urn:p> <urn:o> }"
    query_filter = ("SELECT ?tag { ?s <urn:link> ?target . ?s <urn:tag> ?tag . "
                    "FILTER(sameTerm(?target, <urn:match>)) }")
    filter_ask = "ASK { ?s <urn:link> ?target FILTER(sameTerm(<urn:match>, ?target)) }"
    missing = query_filter.replace("<urn:match>", "<urn:missing>")
    fallback_filters = (
        query_filter.replace("<urn:match>", "?tag"),
        query_filter.replace("<urn:match>", '"match"'),
        query_filter.replace("sameTerm(?target", "sameTerm(?missing"),
        query_filter.replace("sameTerm(?target, <urn:match>)", "sameTerm(?target, <urn:match>) && BOUND(?tag)"),
        query_filter.replace("?s <urn:tag> ?tag .", "OPTIONAL { ?s <urn:tag> ?tag }"),
        query_filter.replace("?s <urn:tag> ?tag .", "?s <urn:tag>/<urn:tag> ?tag ."),
        query_filter.replace("SELECT ?tag", "SELECT (STR(?tag) AS ?text)"),
    )
    default_table = Table(("tag",), (("<urn:duplicate>",), ("<urn:duplicate>",)))
    named_table = Table(("tag",), (("<urn:named-answer>",),))
    selected = {"default_graph_uris": ["urn:selected"]}
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as reader:
        ordinary = Client(reader)
        assert ordinary.query(query_filter) == default_table
        assert ordinary.query(filter_ask) is True and ordinary.query(missing).rows == ()
        with withhold(unrelated_payload, unrelated_wal):
            expect_error(lambda: ordinary.query(query_filter), 500, "engine_error")
    named = "ASK { GRAPH <urn:noise> { <urn:unrelated> <urn:p> <urn:o> } }"
    nested = "ASK { FILTER EXISTS { GRAPH <urn:noise> { <urn:unrelated> <urn:p> <urn:o> } } }"
    from_graph = "ASK FROM <urn:noise> { <urn:unrelated> <urn:p> <urn:o> }"
    inline_values = ("SELECT ?s { VALUES ?s { <urn:ordinary-default> <urn:ordinary-default> UNDEF "
                     "<urn:unrelated> } ?s <urn:p> <urn:o> }")
    trailing_values = (point + " VALUES ?s { <urn:ordinary-default> <urn:ordinary-default> UNDEF <urn:unrelated> }")
    values_named = ("ASK { VALUES ?s { <urn:unrelated> } "
                    "GRAPH <urn:noise> { ?s <urn:p> <urn:o> } }")
    original_values = Table(("s",), (("<urn:ordinary-default>",),) * 3)
    count = "SELECT (COUNT(*) AS ?n) { ?s <urn:tag> ?tag }"
    count_var = count.replace("COUNT(*)", "COUNT(?tag)")
    count_distinct = count.replace("COUNT(*)", "COUNT(DISTINCT ?tag)")
    count_distinct_star = count.replace("COUNT(*)", "COUNT(DISTINCT *)")
    count_unbound = count.replace("COUNT(*)", "COUNT(?missing)")
    count_empty = count.replace("<urn:tag>", "<urn:absent>")
    grouped_count = ("SELECT ?tag (COUNT(DISTINCT ?s) AS ?n) { ?s <urn:link> ?target . "
                     "?s <urn:tag> ?tag } GROUP BY ?tag ORDER BY DESC(?n) ?tag LIMIT 2")
    count_values = count.replace("?s <urn:tag> ?tag", "VALUES ?s { <urn:match-1> <urn:match-1> UNDEF } ?s <urn:tag> ?tag")
    count_trailing = count + " VALUES ?s { <urn:match-1> }"
    count_filtered_values = count_values.replace("?s <urn:tag> ?tag", "?s <urn:tag> ?tag FILTER(sameTerm(?tag,<urn:duplicate>))")
    counts = (count, count_var, count_distinct, count_distinct_star, count_unbound, count_empty, grouped_count, count_values, count_trailing, count_filtered_values)
    count_fallback = (
        count.replace("COUNT(*)", "SUM(?tag + 1)"),
        count_values.replace("?s <urn:tag> ?tag", "?s <urn:tag> ?tag FILTER(sameTerm(?tag,?s))"),
        count.replace("?s <urn:tag> ?tag", "?s <urn:tag> ?tag FILTER EXISTS { GRAPH <urn:noise> { ?a ?b ?c } }"),
        count.replace("?s <urn:tag> ?tag", "OPTIONAL { ?s <urn:tag> ?tag }"),
        count.replace("?s <urn:tag> ?tag", "?s <urn:tag>/<urn:tag> ?tag"),
        grouped_count.replace("ORDER BY DESC(?n) ?tag", "ORDER BY STR(?tag)"),
        grouped_count.replace("GROUP BY ?tag", "GROUP BY ?tag HAVING(COUNT(*) > 0)"),
    )
    def integer(n):
        return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>'
    expected_counts = {q: Table(("n",), ((integer(n),),)) for q,n in (
        (count,3), (count_var,3), (count_distinct,2), (count_distinct_star,3),
        (count_unbound,0), (count_empty,0))}
    expected_counts[grouped_count] = Table(("tag","n"), (
        ("<urn:duplicate>",integer(2)), ("<urn:nonmatch>",integer(1))))
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as reader:
        ordinary = Client(reader)
        expected_counts[count_values] = ordinary.query(count_values)
        expected_counts[count_trailing] = ordinary.query(count_trailing)
        expected_counts[count_filtered_values] = ordinary.query(count_filtered_values)
        assert expected_counts[count_filtered_values].rows == ((integer(4),),)
        assert expected_counts[count_values].rows == ((integer(5),),)
        assert all(ordinary.query(q) == expected_counts[q] for q in counts)
        for q in count_fallback:
            assert isinstance(ordinary.query(q), Table)
        with withhold(unrelated_payload, unrelated_wal):
            expect_error(lambda: ordinary.query(count), 500, "engine_error")
    with serving(binary, db, True, dataset=True, dataset_disk_reads=True,
                 dataset_scope_default_reads=True, dataset_reuse_default_reads=reuse, workers=2) as url:
        client = Client(url)
        assert client.query(point).rows == (("<urn:ordinary-default>",),)
        assert client.query(named) and client.query(nested) and client.query(from_graph)
        assert client.query(select, **explicit) == expected
        assert client.query(query_filter) == default_table
        assert client.query(filter_ask) is True and client.query(missing).rows == ()
        assert client.query(query_filter, **selected) == named_table
        assert all(client.query(q) == original_values for q in (inline_values, trailing_values))
        assert client.query(values_named)
        assert all(client.query(q) == expected_counts[q] for q in counts)
        for query in (*fallback_filters, *count_fallback):
            assert isinstance(client.query(query), Table)
        with urlopen(url + "/v1/ready", timeout=5) as ready:
            assert json.load(ready)["status"] == "ready"
        with withhold(unrelated_payload, unrelated_wal):
            try:
                with urlopen(url + "/v1/ready", timeout=5):
                    raise AssertionError("scoped reads must not weaken readiness")
            except HTTPError as error:
                with error:
                    assert error.code == 503 and json.load(error)["reason"] == "metadata_unavailable"
            assert client.query(point).rows == (("<urn:ordinary-default>",),)
            assert client.query("ASK { <urn:ordinary-default> <urn:p> <urn:o> }")
            assert not client.query("ASK { <urn:unrelated> <urn:p> <urn:o> }")
            assert client.query(select, **explicit) == expected
            assert client.query(query_filter) == default_table
            assert client.query(filter_ask) is True and client.query(missing).rows == ()
            assert client.query(query_filter, **selected) == named_table
            assert all(client.query(q) == original_values for q in (inline_values, trailing_values))
            assert all(client.query(q) == expected_counts[q] for q in counts)
            assert client.query(select).rows == (("<urn:ordinary-default>",),)
            for fallback in (named, nested, from_graph, select.replace("ORDER BY ?s", "ORDER BY STR(?s)"),
                             values_named, *fallback_filters, *count_fallback):
                expect_error(lambda: client.query(fallback), 500, "engine_error")
        with withhold(default_payload):
            expect_error(lambda: client.query(point), 500, "engine_error")
            expect_error(lambda: client.query(query_filter), 500, "engine_error")
            expect_error(lambda: client.query(count), 500, "engine_error")
        assert (db / "HEAD").read_bytes() == head
        client.update("INSERT DATA { <urn:fresh-default> <urn:p> <urn:o>; "
                      "<urn:link> <urn:match>; <urn:tag> <urn:duplicate> }")
        assert client.query("ASK { <urn:fresh-default> <urn:p> <urn:o> }")
        assert client.query(query_filter).rows == (("<urn:duplicate>",),) * 3
        assert client.query(count).rows == ((integer(4),),)
        assert client.query(grouped_count).rows == (("<urn:duplicate>",integer(3)), ("<urn:nonmatch>",integer(1)))
        assert client.query(named)
    fixed = json.loads(subprocess.check_output(
        [binary, "dataset-list", db, "--json", "--limit", "1"], timeout=5))["version"]
    fixed_options = dict(dataset=True, dataset_disk_reads=True, fixed_catalog_version=fixed,
                         fixed_catalog_readiness=True, dataset_scope_default_reads=True,
                         dataset_reuse_default_reads=reuse)
    with serving(binary, db, False, **fixed_options) as url:
        client = Client(url)
        assert sorted(client.query(point).rows) == [("<urn:fresh-default>",), ("<urn:ordinary-default>",)]
        assert client.query(query_filter).rows == (("<urn:duplicate>",),) * 3
        assert client.query(count).rows == ((integer(4),),)
        assert client.query(grouped_count).rows == (("<urn:duplicate>",integer(3)), ("<urn:nonmatch>",integer(1)))
        assert client.query(named) and client.query(values_named)
        got_values = [("<urn:fresh-default>",)] + [("<urn:ordinary-default>",)] * 3
        assert all(sorted(client.query(q).rows) == got_values for q in (inline_values, trailing_values))
        expect_error(lambda: client.query(select, **explicit), 400, "unsupported_dataset")
        with withhold(unrelated_payload, unrelated_wal):
            assert client.query(filter_ask)
            assert client.query(query_filter).rows == (("<urn:duplicate>",),) * 3
            assert client.query(count).rows == ((integer(4),),)
            assert client.query(grouped_count).rows == (("<urn:duplicate>",integer(3)), ("<urn:nonmatch>",integer(1)))
            assert all(sorted(client.query(q).rows) == got_values for q in (inline_values, trailing_values))
            expect_error(lambda: client.query(named), 500, "engine_error")
            expect_error(lambda: client.query(values_named), 500, "engine_error")
            readiness = client.dataset_readiness()
            assert not readiness.ready and readiness.reason == "metadata_unavailable"
        with withhold(default_payload):
            expect_error(lambda: client.query(filter_ask), 500, "engine_error")
        subprocess.run([binary, "dataset-update", db, "-"], check=True, input=b"""
            INSERT DATA { GRAPH <urn:noise> { <urn:new-noise> <urn:p> <urn:o> } }
        """, timeout=10)
        for query in (point, named, inline_values, trailing_values, count, grouped_count):
            expect_error(lambda: client.query(query), 409, "stale_dataset")
    print("Scoped default VALUES reads preserve duplicates, UNDEF and named-graph fallback")
    print("Fixed-catalog default-only reads preserve version rejection and whole-catalog readiness")
    print("Opt-in default disk reads skip unrelated graph payloads, preserve fallback and see later commits")
    print("Opt-in default disk sameTerm and COUNT preserve bags, scope, fallback and current commits")


def scoped_comparison_disk_reads(binary, directory, reuse=False):
    """Scalar value comparisons preserve numeric promotion, dates and type-error rows."""
    from collections import Counter
    from triplebit_http import Client, Table
    db=directory/("comparison-scope-cache" if reuse else "comparison-scope")
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=20)
    def graph(name):
        before=set(db.glob("graph-*.tb"))
        cli("dataset-update",db,"-",data=f"CREATE GRAPH <{name}>".encode())
        payload,=set(db.glob("graph-*.tb"))-before
        return payload
    @contextmanager
    def withhold(*paths):
        moved=[]
        try:
            for path in paths:
                held=path.with_suffix(".held")
                path.rename(held); moved.append((path,held))
            yield
        finally:
            for path,held in reversed(moved): held.rename(path)
    cli("dataset-create",db)
    default_payload,=db.glob("graph-*.tb")
    target, second, noise=(graph("urn:"+g) for g in ("target","second","noise"))
    graph("urn:empty")
    data=("""
       <urn:a> <urn:qty> 10; <urn:state> "ready"; <urn:due> "2026-12-31"^^<http://www.w3.org/2001/XMLSchema#date> .
       <urn:b> <urn:qty> 20.5; <urn:state> "waiting"; <urn:due> "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date> .
       <urn:c> <urn:qty> 30; <urn:state> "ready"; <urn:due> "2027-01-01"^^<http://www.w3.org/2001/XMLSchema#date> .
       <urn:d> <urn:qty> "40" .
       <urn:e> <urn:qty> <urn:forty> .
    """)
    cli("dataset-update",db,"-",data=("INSERT DATA { "+data+" GRAPH <urn:target> { "+data+
        " } GRAPH <urn:second> { <urn:b> <urn:label> <urn:one>, <urn:two> . <urn:c> <urn:label> <urn:two> . } "+
        " GRAPH <urn:noise> { <urn:noise> <urn:qty> 99 . } }").encode())
    head=(db/"HEAD").read_bytes()
    patterns={
        "?s <urn:qty> ?v FILTER(?v > 10)": ("b","c"),
        "?s <urn:qty> ?v FILTER(10.0 = ?v)": ("a",),
        "?s <urn:qty> ?v FILTER(?v <= 20.5)": ("a","b"),
        "?s <urn:qty> ?v FILTER(20.5 >= ?v)": ("a","b"),
        "?s <urn:qty> ?v FILTER(?v < 20.5)": ("a",),
        '?s <urn:state> ?v FILTER(?v != "waiting")': ("a","c"),
        '?s <urn:due> ?v FILTER(?v < "2027-01-01"^^<http://www.w3.org/2001/XMLSchema#date>)': ("a",),
    }
    expected={}
    for body, terms in patterns.items():
        for q in (f"SELECT ?s {{ {body} }}", f"SELECT ?s {{ GRAPH <urn:target> {{ {body} }} }}"):
            expected[q]=Table(("s",),tuple(("<urn:"+x+">",) for x in terms))
    default="SELECT ?s { ?s <urn:qty> ?v FILTER(?v > 10) }"
    outer="SELECT ?s { GRAPH <urn:target> { ?s <urn:qty> ?v } FILTER(?v > 10) }"
    cross=("SELECT ?v { GRAPH <urn:target> { ?s <urn:qty> ?qty } "
           "GRAPH <urn:second> { ?s <urn:label> ?v } FILTER(?qty > 10) }")
    mixed=("SELECT ?v { ?s <urn:qty> ?qty . GRAPH <urn:second> { ?s <urn:label> ?v } FILTER(?qty > 10) }")
    expected[outer]=expected[default]
    expected[cross]=expected[mixed]=Table(("v",),(("<urn:one>",),("<urn:two>",),("<urn:two>",)))
    # Each conjunct must have a mandatory triple binding in the group.
    def subjects(*names):
        return Table(("s",),tuple(("<urn:"+name+">",) for name in names))
    for body, wanted in (
        ("?s <urn:qty> ?v FILTER(?v > 10 && ?v < 99)", subjects("b","c")),
        ("?s <urn:qty> ?v FILTER(?v > 10 || ?v < 99)", subjects("a","b","c")),
        ("?s <urn:qty> ?v FILTER(?v > 10 || sameTerm(?v, <urn:forty>))", subjects("b","c","e")),
        ("?s <urn:qty> ?v FILTER(!(?v > 10))", subjects("a")),
        ("?s <urn:qty> ?v FILTER(!(?v > 10 || sameTerm(?v, <urn:forty>)))", subjects("a")),
        ("?s <urn:qty> ?v FILTER(?v > 10) FILTER(?v < 99)", subjects("b","c")),
        ('?s <urn:qty> ?v . ?s <urn:state> ?state FILTER(?v > 10 && ?state = "ready")', subjects("c")),
        ('?s <urn:qty> ?v . ?s <urn:due> ?due FILTER(?v > 10) FILTER(?due < "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date>)', subjects("c")),
        ("?s <urn:qty> ?v FILTER("+" && ".join(f"?v > {n}" for n in range(8))+")", subjects("a","b","c")),
    ):
        for q in (f"SELECT ?s {{ {body} }}",f"SELECT ?s {{ GRAPH <urn:target> {{ {body} }} }}"):
            expected[q]=wanted
    for q in (cross,mixed):
        expected[q.replace("FILTER(?qty > 10)", "FILTER(?qty > 10 && ?v != <urn:one>)")]=Table(("v",),(("<urn:two>",),)*2)
        expected[q.replace("FILTER(?qty > 10)", "FILTER(?qty > 25 || ?v = <urn:one>)")]=Table(("v",),(("<urn:one>",),("<urn:two>",)))
    expected[outer.replace("FILTER(?v > 10)","FILTER(?v > 10 && ?v < 99)")]=subjects("b","c")
    expected[outer.replace("FILTER(?v > 10)","FILTER(?v > 10 || ?v < 99)")]=subjects("a","b","c")


    def count(n):
        return Table(("n",), ((f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>',),))
    # COUNT operates over the filtered solution multiset, with exact
    # numeric errors, DISTINCT, unbound count arguments and grouping.
    for q,n in (
        (default.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)"),2),
        (default.replace("SELECT ?s","SELECT (COUNT(?missing) AS ?n)"),0),
        (outer.replace("SELECT ?s","SELECT (COUNT(DISTINCT ?s) AS ?n)"),2),
        (outer.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)").replace("?v > 10","?v > 10 || ?v < 99"),3),
        (outer.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)").replace("?v > 10","?v > 10 && ?v < 30"),1),
        (cross.replace("SELECT ?v","SELECT (COUNT(*) AS ?n)"),3),
        (cross.replace("SELECT ?v","SELECT (COUNT(DISTINCT ?v) AS ?n)"),2),
        (mixed.replace("SELECT ?v","SELECT (COUNT(*) AS ?n)").replace("FILTER(?qty > 10)","FILTER(?qty > 10 && ?v != <urn:one>)"),2),
        (outer.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)").replace("urn:target","urn:empty"),0),
        (outer.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)").replace("urn:target","urn:absent"),0),
    ):
        expected[q]=count(n)
    expected["SELECT ?s { VALUES ?s { <urn:b> <urn:b> UNDEF } ?s <urn:qty> ?v FILTER(?v > 10) }"]=subjects("b","b","b","c")
    expected["SELECT ?s { ?s <urn:qty> ?v FILTER(?v > 10) } VALUES ?s { <urn:b> }"]=subjects("b")
    expected["SELECT ?s { GRAPH <urn:target> { VALUES ?s { <urn:c> } ?s <urn:qty> ?v FILTER(?v > 10) } }"]=subjects("c")
    grouped=cross.replace("SELECT ?v","SELECT ?v (COUNT(DISTINCT ?s) AS ?n)")+" GROUP BY ?v ORDER BY DESC(?n) ?v LIMIT 1"
    expected[grouped]=Table(("v","n"),(("<urn:two>",count(2).rows[0][0]),))
    for g in ("empty","absent"):
        expected[outer.replace("urn:target","urn:"+g)]=Table(("s",),())
    ask=outer.replace("SELECT ?s","ASK")
    fallback=(
        outer.replace("GRAPH <urn:target>","GRAPH ?g"),
        outer.replace("FILTER(?v > 10)","FILTER(?missing > 10)"),
        outer.replace("FILTER(?v > 10)","FILTER(?v > ?not_bound)"),
        outer.replace("FILTER(?v > 10)","FILTER(?v + 1 > 10)"),
        outer.replace("FILTER(?v > 10)","FILTER(?v > 10 || ?missing < 99)"),
        outer.replace("FILTER(?v > 10)","FILTER(?v > 10 || EXISTS { GRAPH <urn:noise> { ?a ?b ?c } })"),
        outer.replace("FILTER(?v > 10)","FILTER("+" || ".join(f"?v > {n}" for n in range(9))+")"),
        outer.replace("FILTER(?v > 10)","FILTER(?v > 10 && ?missing < 99)"),
        outer.replace("FILTER(?v > 10)","FILTER(?v > 10 && BOUND(?v))"),
        outer.replace("FILTER(?v > 10)","FILTER("+" && ".join(f"?v > {n}" for n in range(9))+")"),
        outer.replace("FILTER(?v > 10)"," ".join(f"FILTER(?v > {n})" for n in range(9))),
        'SELECT ?s { ?s <urn:qty> ?qty . GRAPH <urn:target> { ?s <urn:state> ?state FILTER(?qty > 10 && ?state = "ready") } }',
        outer.replace("FILTER(?v > 10)","FILTER EXISTS { GRAPH <urn:noise> { ?a ?b ?c } }"),
        outer.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)").replace("?v > 10","?v > 10 || ?missing < 99"),
        outer.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)")+" HAVING(COUNT(*) > 0)",
        outer.replace("SELECT ?s","SELECT (SUM(?v + 1) AS ?n)"),
    )
    def check(client,q):
        got,want=client.query(q),expected[q]
        assert isinstance(got,Table) and got.columns==want.columns and Counter(got.rows)==Counter(want.rows),(q,got,want)
    with serving(binary,db,False,dataset=True,dataset_disk_reads=True) as url:
        client=Client(url)
        for q in expected: check(client,q)
        for q in fallback: assert isinstance(client.query(q),Table)
        assert client.query(ask) is True
        with withhold(noise): expect_error(lambda:client.query(cross),500,"engine_error")
    options=dict(dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,
                 dataset_scope_named_reads=True,dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse,workers=1)
    with serving(binary,db,False,**options) as url:
        client=Client(url)
        with withhold(noise):
            for q in expected: check(client,q)
            for q in fallback: expect_error(lambda:client.query(q),500,"engine_error")
            assert client.query(ask) is True and not client.dataset_readiness().ready
        with withhold(default_payload):
            check(client,cross); check(client,outer)
            expect_error(lambda:client.query(mixed),500,"engine_error")
        with withhold(target): expect_error(lambda:client.query(outer),500,"engine_error")
        with withhold(second): expect_error(lambda:client.query(cross),500,"engine_error")
        assert (db/"HEAD").read_bytes()==head
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:target> { <urn:new> <urn:qty> 50 } }")
        assert Counter(client.query(outer).rows)==Counter((("<urn:b>",),("<urn:c>",),("<urn:new>",)))
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,fixed_catalog_version=version,fixed_catalog_readiness=True,**options) as url:
        client=Client(url)
        with withhold(noise): check(client,mixed)
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new-noise> <urn:qty> 99 } }")
        for q in (cross,mixed,outer,ask,outer.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)")):
            expect_error(lambda:client.query(q),409,"stale_dataset")
    print("Scoped scalar comparisons preserve numeric, date, string and error semantics and version checks")


def scoped_bound_comparison_reads(binary, directory, reuse=False):
    from collections import Counter
    from triplebit_http import Client, Table
    db=directory/("bound-comparison-cache" if reuse else "bound-comparison")
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=20)
    def graph(name):
        before=set(db.glob("graph-*.tb"))
        cli("dataset-update",db,"-",data=f"CREATE GRAPH <urn:{name}>".encode())
        payload,=set(db.glob("graph-*.tb"))-before
        return payload
    cli("dataset-create",db)
    default,=db.glob("graph-*.tb")
    target,second,noise=(graph(g) for g in ("target","second","noise"))
    orders='<urn:a> <urn:ordered> 10 . <urn:b> <urn:ordered> 20.5 . <urn:c> <urn:ordered> 30 . <urn:d> <urn:ordered> 40 . <urn:e> <urn:ordered> 1 .'
    delivered='<urn:a> <urn:delivered> 5.0 . <urn:b> <urn:delivered> 20.5 . <urn:c> <urn:delivered> 35 . <urn:d> <urn:delivered> "bad" .'
    dates='<urn:a> <urn:due> "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date>; <urn:actual> "2027-01-03"^^<http://www.w3.org/2001/XMLSchema#date> . <urn:b> <urn:due> "2027-01-02"^^<http://www.w3.org/2001/XMLSchema#date>; <urn:actual> "2027-01-01"^^<http://www.w3.org/2001/XMLSchema#date> .'
    cli("dataset-update",db,"-",data=("INSERT DATA { "+orders+delivered+dates+
        " GRAPH <urn:target> { "+orders+delivered+dates+" } GRAPH <urn:second> { "+delivered+
        " } GRAPH <urn:noise> { <urn:noise> <urn:ordered> 100 } }").encode())
    head=(db/"HEAD").read_bytes()
    body="?s <urn:ordered> ?q . ?s <urn:delivered> ?d"
    condition="FILTER(?d < ?q)"
    simple=f"SELECT ?s {{ {body} {condition} }}"
    named=f"SELECT ?s {{ GRAPH <urn:target> {{ {body} {condition} }} }}"
    cross=f"SELECT ?s {{ GRAPH <urn:target> {{ ?s <urn:ordered> ?q }} GRAPH <urn:second> {{ ?s <urn:delivered> ?d }} {condition} }}"
    mixed=f"SELECT ?s {{ ?s <urn:ordered> ?q . GRAPH <urn:second> {{ ?s <urn:delivered> ?d }} {condition} }}"
    count=cross.replace("SELECT ?s","SELECT (COUNT(*) AS ?n)")
    grouped=cross.replace("SELECT ?s","SELECT ?s (SUM(?q) AS ?n)")+" GROUP BY ?s ORDER BY ?s"
    vals=simple.replace("{ ","{ VALUES ?s { <urn:a> <urn:a> UNDEF } ",1)
    date='SELECT ?s { GRAPH <urn:target> { ?s <urn:due> ?due . ?s <urn:actual> ?actual FILTER(?actual > ?due) } }'
    eight=simple.replace(condition,"FILTER("+" && ".join(["?d < ?q"]*8)+")")
    eq=simple.replace(condition,"FILTER(?d = ?q)")
    nine=simple.replace(condition,"FILTER("+" && ".join(["?d < ?q"]*9)+")")
    fallbacks=(nine,simple.replace(condition,"FILTER(?d < ?missing)"),
      simple.replace(condition,"FILTER(?d + 1 < ?q)"),
      simple.replace(condition,"FILTER(?d < ?q && BOUND(?s))"),
      simple.replace(condition,"VALUES ?other { 10 } FILTER(?d < ?other)"),
      cross.replace(" } FILTER(?d < ?q)"," FILTER(?d < ?q) }"),
      simple.replace("?s <urn:delivered> ?d","OPTIONAL { ?s <urn:delivered> ?d }"))
    queries=(simple,named,cross,mixed,count,grouped,vals,date,eight,eq)
    def withhold(path):
        @contextmanager
        def holder():
            held=path.with_suffix(".held");path.rename(held)
            try: yield
            finally: held.rename(path)
        return holder()
    options=dict(dataset=True,dataset_disk_reads=True)
    with serving(binary,db,False,**options) as url:
        c=Client(url); expected={q:c.query(q) for q in queries}
        for q in fallbacks: assert isinstance(c.query(q),Table)
    one=Table(("s",),(("<urn:a>",),))
    for q in (simple,named,cross,mixed,date,eight): assert expected[q]==one,(q,expected[q])
    assert expected[eq]==Table(("s",),(("<urn:b>",),))
    assert expected[vals]==Table(("s",),(("<urn:a>",),)*3)
    assert expected[count].rows==(('"1"^^<http://www.w3.org/2001/XMLSchema#integer>',),)
    options.update(dataset_scope_default_reads=True,dataset_scope_named_reads=True,
                   dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse)
    def check(c,q):
        got,want=c.query(q),expected[q]
        assert got.columns==want.columns and Counter(got.rows)==Counter(want.rows),(q,got,want)
    with serving(binary,db,False,**options) as url:
        c=Client(url)
        with withhold(noise):
            for q in queries: check(c,q)
            for q in fallbacks: expect_error(lambda:c.query(q),500,"engine_error")
        with withhold(default):
            for q in (named,cross,date,count,grouped): check(c,q)
            expect_error(lambda:c.query(simple),500,"engine_error")
        with withhold(target): expect_error(lambda:c.query(cross),500,"engine_error")
        with withhold(second): expect_error(lambda:c.query(cross),500,"engine_error")
    assert (db/"HEAD").read_bytes()==head
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,fixed_catalog_version=version,fixed_catalog_readiness=True,**options) as url:
        c=Client(url)
        with withhold(noise): check(c,cross)
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new> <urn:ordered> 1 } }")
        for q in queries: expect_error(lambda:c.query(q),409,"stale_dataset")
    print("Two-bound-variable comparisons preserve exact typed outcomes and graph scope",reuse)


def scoped_construct_reads(binary, directory, reuse=False):
    from triplebit_http import Client
    db=directory/("scoped-construct-cache" if reuse else "scoped-construct")
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=20)
    cli("dataset-create",db)
    default,=db.glob("graph-*.tb")
    def graph(name):
        seen=set(db.glob("graph-*.tb"))
        cli("dataset-update",db,"-",data=f"CREATE GRAPH <urn:{name}>".encode())
        payload,=set(db.glob("graph-*.tb"))-seen
        return payload
    target,other,noise=(graph(g) for g in ("target","other","noise"))
    cli("dataset-update",db,"-",data=b"""INSERT DATA {
        <urn:a> <urn:ordered> 10; <urn:delivered> 5 .
        <urn:b> <urn:ordered> 8; <urn:delivered> 8 .
        <urn:a> <urn:next> <urn:b> . <urn:b> <urn:next> <urn:c> .
        GRAPH <urn:target> { <urn:a> <urn:ordered> 10 . _:shared <urn:kind> <urn:thing> .
          <urn:a> <urn:next> <urn:b> . <urn:b> <urn:next> <urn:c> . }
        GRAPH <urn:other> { <urn:a> <urn:delivered> 5 . _:shared <urn:label> <urn:labelled> . }
        GRAPH <urn:noise> { <urn:noise> <urn:ordered> 99 }
    }""")
    before=(db/"HEAD").read_bytes()
    template="CONSTRUCT { ?s <urn:remaining> ?q }"
    simple=template+" WHERE { ?s <urn:ordered> ?q }"
    target_only=template+" WHERE { GRAPH <urn:target> { ?s <urn:ordered> ?q } }"
    cross=template+" WHERE { GRAPH <urn:target> { ?s <urn:ordered> ?q } GRAPH <urn:other> { ?s <urn:delivered> ?d } FILTER(?d < ?q) }"
    mixed=template+" WHERE { ?s <urn:ordered> ?q . GRAPH <urn:other> { ?s <urn:delivered> ?d } FILTER(?d < ?q) }"
    values= simple.replace("WHERE {","WHERE { VALUES ?s { <urn:a> <urn:a> UNDEF }",1)
    shared="CONSTRUCT { ?label <urn:kind> <urn:thing> } WHERE { GRAPH <urn:target> { ?x <urn:kind> <urn:thing> } GRAPH <urn:other> { ?x <urn:label> ?label } }"
    absent=target_only.replace("urn:target","urn:missing")
    blanks="CONSTRUCT { _:out <urn:value> ?q } WHERE { VALUES ?s { <urn:a> <urn:a> } ?s <urn:ordered> ?q }"
    union_blanks="CONSTRUCT { _:out <urn:value> ?q } WHERE { { GRAPH <urn:target> { ?s <urn:ordered> ?q } } UNION { GRAPH <urn:target> { ?s <urn:ordered> ?q } } }"
    # Every generated blank must remain distinct even for equal input solutions.
    def normalized(q,result):
        assert isinstance(result,str)
        lines=result.splitlines()
        if q in (blanks,union_blanks):
            subjects=[line.split(" ",1)[0] for line in lines]
            assert len(subjects)==2 and len(set(subjects))==2 and all(v.startswith("_:") for v in subjects)
            return sorted(line.split(" ",1)[1] for line in lines)
        return sorted(lines)
    optional="CONSTRUCT { ?s <urn:remaining> ?q; <urn:optional-delivered> ?d } WHERE { ?s <urn:ordered> ?q OPTIONAL { GRAPH <urn:other> { ?s <urn:delivered> ?d } } }"
    named_optional="CONSTRUCT { ?s <urn:remaining> ?q; <urn:optional-delivered> ?d } WHERE { GRAPH <urn:target> { ?s <urn:ordered> ?q OPTIONAL { ?s <urn:delivered> ?d } } }"
    union=template+" WHERE { { GRAPH <urn:target> { ?s <urn:ordered> ?q } } UNION { GRAPH <urn:target> { ?s <urn:ordered> ?q } } }"
    mixed_union=template+" WHERE { { ?s <urn:ordered> ?q } UNION { GRAPH <urn:target> { ?s <urn:ordered> ?q } } }"
    path="CONSTRUCT { ?s <urn:reachable> ?o } WHERE { GRAPH <urn:target> { ?s <urn:next>/<urn:next> ?o } }"
    default_path=path.replace("GRAPH <urn:target> { ?s <urn:next>/<urn:next> ?o }","?s <urn:next>/<urn:next> ?o")
    extended=(optional,named_optional,union,mixed_union,path,default_path,union_blanks)
    queries=(simple,target_only,cross,mixed,values,shared,absent,blanks)+extended
    # Preserve full read for expressions, graph variables, and DESCRIBE.
    fallback=(template+" WHERE { ?s <urn:ordered> ?q FILTER EXISTS { GRAPH <urn:noise> { ?n ?p ?v } } }",
              template+" WHERE { GRAPH ?g { ?s <urn:ordered> ?q } }",
              simple+" ORDER BY ?s", "DESCRIBE <urn:a>",
              optional.replace("GRAPH <urn:other>","GRAPH ?g"),
              mixed_union+" LIMIT 1",
              path+" ORDER BY ?s")
    @contextmanager
    def hidden(path):
        hold=path.with_suffix(".held");path.rename(hold)
        try:yield
        finally:hold.rename(path)
    opts=dict(dataset=True,dataset_disk_reads=True)
    with serving(binary,db,False,**opts) as url:
        c=Client(url);expected={q:normalized(q,c.query(q)) for q in queries}
        for q in fallback: assert isinstance(c.query(q),str)
    assert expected[target_only]==expected[cross]==expected[mixed]
    assert len(expected[target_only])==1 and len(expected[simple])==2 and expected[absent]==[]
    assert expected[shared]==["<urn:labelled> <urn:kind> <urn:thing> ."]
    assert expected[union]==expected[target_only]==expected[named_optional]
    assert expected[union_blanks]==expected[blanks]
    assert expected[mixed_union]==expected[simple]
    assert len(expected[optional])==3 and any("<urn:optional-delivered>" in t for t in expected[optional])
    assert expected[path]==expected[default_path]==["<urn:a> <urn:reachable> <urn:c> ."]
    opts.update(dataset_scope_default_reads=True,dataset_scope_named_reads=True,
                dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse)
    def check(c,q): assert normalized(q,c.query(q))==expected[q],q
    with serving(binary,db,False,**opts) as url:
        c=Client(url)
        with hidden(noise):
            for q in queries: check(c,q)
            for q in fallback: expect_error(lambda:c.query(q),500,"engine_error")
        with hidden(default):
            for q in (target_only,cross,shared,absent,named_optional,union,path,union_blanks): check(c,q)
            for q in (simple,optional,mixed_union,default_path): expect_error(lambda:c.query(q),500,"engine_error")
        with hidden(target):
            for q in (cross,named_optional,union,path,union_blanks): expect_error(lambda:c.query(q),500,"engine_error")
        with hidden(other):
            for q in (cross,optional): expect_error(lambda:c.query(q),500,"engine_error")
        # A subsequent commit is visible even with the optional replay cache.
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:target> { <urn:new> <urn:ordered> 3 } }")
        assert len(normalized(target_only,c.query(target_only)))==2
    assert (db/"HEAD").read_bytes()!=before
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,fixed_catalog_version=version,fixed_catalog_readiness=True,**opts) as url:
        c=Client(url)
        # Fixed-catalog protocol intentionally admits SELECT/ASK only.
        for q in extended: expect_error(lambda:c.query(q),400,"query_form")
    print("Scoped CONSTRUCT: exact graph sets, OPTIONAL/UNION/paths, template blanks and catalog isolation",reuse)


def scoped_variable_aggregate_reads(binary, directory, reuse=False):
    """Variable aggregates preserve exact terms, errors, graph scope and catalog fences."""
    from triplebit_http import Client, Table
    db=directory/("variable-aggregate-cache" if reuse else "variable-aggregate")
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=30)
    def graph(name):
        before=set(db.glob('graph-*.tb'))
        cli('dataset-update',db,'-',data=f'CREATE GRAPH <urn:{name}>'.encode())
        found,=set(db.glob('graph-*.tb'))-before
        return found
    cli('dataset-create',db)
    default,=db.glob('graph-*.tb')
    target, second, noise, empty=(graph(name) for name in ('target','second','noise','empty'))
    data='''<urn:a> <urn:qty> 10; <urn:mixed> 10; <urn:float> 1e16 .
    <urn:b> <urn:qty> 20; <urn:mixed> 20.5; <urn:float> 1e0 .
    <urn:c> <urn:qty> 20; <urn:mixed> "bad"; <urn:float> -1e16 .
    <urn:d> <urn:qty> 30; <urn:mixed> 30; <urn:float> 2e0 .
    <urn:e> <urn:tie> 1 . <urn:f> <urn:tie> 1.0 .'''
    cli('dataset-update',db,'-',data=('INSERT DATA { '+data+' GRAPH <urn:target> { '+data+
       '} GRAPH <urn:second> { <urn:a> <urn:label> <urn:x>, <urn:y> . <urn:b> <urn:label> <urn:y> . <urn:c> <urn:label> <urn:y> . } GRAPH <urn:noise> { <urn:n> <urn:qty> 1000 } }').encode())
    head=(db/'HEAD').read_bytes()
    @contextmanager
    def held(*paths):
        moved=[]
        try:
            for p in paths:
                h=p.with_suffix('.hold'); p.rename(h); moved.append((p,h))
            yield
        finally:
            for p,h in reversed(moved): h.rename(p)
    opts=dict(dataset=True,dataset_disk_reads=True,workers=1)
    variants={
       'default':'?s <urn:qty> ?v',
       'named':'GRAPH <urn:target> { ?s <urn:qty> ?v }',
       'filtered':'GRAPH <urn:target> { ?s <urn:qty> ?v FILTER(?v > 10 && ?v < 30) }',
       'mixed':'?s <urn:qty> ?v . GRAPH <urn:second> { ?s <urn:label> ?label }',
       'cross':'GRAPH <urn:target> { ?s <urn:qty> ?v } GRAPH <urn:second> { ?s <urn:label> ?label }',
       'bad_numeric':'GRAPH <urn:target> { ?s <urn:mixed> ?v }',
       'float_cancellation':'GRAPH <urn:target> { ?s <urn:float> ?v }',
       'tie':'GRAPH <urn:target> { ?s <urn:tie> ?v }',
       'unbound':'GRAPH <urn:target> { ?s <urn:qty> ?other }',
       'empty':'GRAPH <urn:empty> { ?s <urn:qty> ?v }',
       'absent':'GRAPH <urn:absent> { ?s <urn:qty> ?v }',
    }
    queries={key:f'SELECT (SUM(?v) AS ?sum) (AVG(?v) AS ?avg) (MIN(?v) AS ?min) (MAX(?v) AS ?max) (COUNT(?v) AS ?cnt) {{ {body} }}' for key,body in variants.items()}
    queries['distinct']='SELECT (SUM(DISTINCT ?v) AS ?n) (AVG(DISTINCT ?v) AS ?a) { '+variants['named']+' }'
    queries['grouped']='SELECT ?label (SUM(?v) AS ?n) { '+variants['cross']+' } GROUP BY ?label ORDER BY DESC(?n) ?label LIMIT 1'
    queries['values_default']='SELECT (SUM(?v) AS ?n) { VALUES ?s { <urn:b> <urn:b> UNDEF } '+variants['default']+' }'
    queries['values_named']='SELECT (COUNT(*) AS ?n) (SUM(?v) AS ?sum) { GRAPH <urn:target> { VALUES ?s { <urn:a> <urn:b> UNDEF } ?s <urn:qty> ?v } }'
    queries['values_trailing']='SELECT ?label (SUM(?v) AS ?n) { '+variants['cross']+' } GROUP BY ?label ORDER BY ?label VALUES ?label { <urn:y> <urn:y> UNDEF }'
    queries['values_cross']='SELECT (SUM(DISTINCT ?v) AS ?n) { VALUES ?label { <urn:y> } '+variants['cross']+' }'

    queries['filtered_values_default']='SELECT (SUM(?v) AS ?n) { VALUES ?s { <urn:b> <urn:b> UNDEF } ?s <urn:qty> ?v FILTER(?v > 10) }'
    queries['filtered_values_named']='SELECT (SUM(?v) AS ?n) { VALUES ?s { <urn:a> } '+variants['named']+' FILTER(?v > 0) }'
    queries['filtered_values_inner']='SELECT (COUNT(*) AS ?n) (SUM(?v) AS ?sum) { GRAPH <urn:target> { VALUES ?s { <urn:a> <urn:b> UNDEF } ?s <urn:qty> ?v FILTER(?v > 10) } }'
    queries['filtered_values_trailing']='SELECT ?label (SUM(?v) AS ?n) { '+variants['cross']+' FILTER(?v > 10) } GROUP BY ?label ORDER BY ?label VALUES ?label { <urn:y> <urn:y> UNDEF }'
    queries['filtered_values_mixed']='SELECT (SUM(?v) AS ?n) { VALUES ?label { <urn:y> } '+variants['mixed']+' FILTER(?v > 10) }'
    queries['filtered_values_trailing_aggregate']='SELECT (COUNT(*) AS ?n) { '+variants['filtered']+' } VALUES ?s { <urn:b> }'
    queries['filtered_values_type_error']='SELECT (SUM(?v) AS ?n) { VALUES ?s { <urn:c> UNDEF } GRAPH <urn:target> { ?s <urn:mixed> ?v FILTER(?v > 0) } }'

    fallback=[
      'SELECT (SUM(?v + 1) AS ?n) { '+variants['named']+' }',
      'SELECT (SAMPLE(?v) AS ?n) { '+variants['named']+' }',
      'SELECT (GROUP_CONCAT(?v) AS ?n) { '+variants['named']+' }',
      'SELECT (SUM(?v) AS ?n) { '+variants['named']+' FILTER EXISTS { GRAPH <urn:noise> { ?x ?y ?z } } }',
      'SELECT (SUM(?v) AS ?n) { '+variants['named']+' } HAVING(SUM(?v) > 1)',
      'SELECT (SUM(?v) AS ?n) { VALUES ?other { 1 } '+variants['named']+' FILTER(?other > 0) }',
      'SELECT (SUM(?v) AS ?n) { VALUES ?s { <urn:a> } '+variants['named']+' FILTER(EXISTS { GRAPH <urn:noise> { ?x ?y ?z } }) }',
    ]
    with serving(binary,db,False,**opts) as url:
        c=Client(url); expected={key:c.query(q) for key,q in queries.items()}
        for q in fallback: assert isinstance(c.query(q),Table)
        with held(noise): expect_error(lambda:c.query(queries['named']),500,'engine_error')
    def integer(n): return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>'
    assert expected['default'].rows[0][0]==integer(80) and expected['default'].rows[0][4]==integer(4)
    assert expected['cross'].rows[0][0]==integer(60) and expected['cross'].rows[0][4]==integer(4)
    assert expected['distinct'].rows[0][0]==integer(60)
    assert expected['grouped'].rows==(('<urn:y>',integer(50)),)
    assert expected['values_default'].rows==((integer(120),),)
    assert expected['values_named'].rows==((integer(6),integer(110)),)
    assert expected['values_cross'].rows==((integer(30),),)
    assert expected['filtered_values_default'].rows==((integer(110),),)
    assert expected['filtered_values_named'].rows==((integer(10),),)

    def check(c,key):
        got=c.query(queries[key]); assert got==expected[key],(key,got,expected[key])
    with serving(binary,db,False,**opts,dataset_scope_default_reads=True,dataset_scope_named_reads=True,
                 dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse) as url:
        c=Client(url)
        with held(noise):
            for key in queries: check(c,key)
            for q in fallback: expect_error(lambda:c.query(q),500,'engine_error')
            assert not c.dataset_readiness().ready
        with held(default):
            for key in ('named','filtered','cross','tie','distinct','grouped','empty','absent','values_named','values_trailing','values_cross','filtered_values_named','filtered_values_inner','filtered_values_trailing','filtered_values_type_error','filtered_values_trailing_aggregate'):
                check(c,key)
            expect_error(lambda:c.query(queries['default']),500,'engine_error')
        with held(target): expect_error(lambda:c.query(queries['named']),500,'engine_error')
        with held(second): expect_error(lambda:c.query(queries['cross']),500,'engine_error')
        assert (db/'HEAD').read_bytes()==head
        cli('dataset-update',db,'-',data=b'INSERT DATA { GRAPH <urn:target> { <urn:new> <urn:qty> 50 } }')
        assert c.query(queries['named']).rows[0][0]==integer(130)
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,**opts,dataset_scope_default_reads=True,dataset_scope_named_reads=True,
                 dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse,
                 fixed_catalog_version=version,fixed_catalog_readiness=True) as url:
        c=Client(url)
        with held(noise):
            assert c.query(queries['named']).rows[0][0]==integer(130)
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new-noise> <urn:qty> 100 } }")
        for key in ('default','named','cross','grouped','filtered_values_default','filtered_values_named','filtered_values_mixed'):
            expect_error(lambda:c.query(queries[key]),409,'stale_dataset')
    print("Variable aggregates preserve exact parity, exclusions and catalog fences",reuse)


def scoped_ordered_disk_reads(binary, directory, reuse=False):
    """Plain variable ORDER BY, exact rows and window; retain unsafe expression fallback."""
    from triplebit_http import Client, Table
    db = directory / ("ordered-scope-cache" if reuse else "ordered-scope")
    def cli(*args, data=None):
        return subprocess.check_output([binary, *args], input=data, timeout=20)
    def graph(name):
        before = set(db.glob("graph-*.tb"))
        cli("dataset-update", db, "-", data=f"CREATE GRAPH <urn:{name}>".encode())
        payload, = set(db.glob("graph-*.tb")) - before
        return payload
    @contextmanager
    def withhold(*paths):
        moved = []
        try:
            for path in paths:
                held = path.with_suffix(".held")
                path.rename(held)
                moved.append((path, held))
            yield
        finally:
            for path, held in reversed(moved):
                held.rename(path)
    cli("dataset-create", db)
    default_payload, = db.glob("graph-*.tb")
    target, second, noise = (graph(name) for name in ("target", "second", "noise"))
    data = """<urn:a> <urn:qty> 2 . <urn:b> <urn:qty> 10 .
              <urn:c> <urn:qty> 10 . <urn:d> <urn:qty> 20.5 .
              <urn:e> <urn:qty> "unknown" . <urn:f> <urn:qty> <urn:other> ."""
    cli("dataset-update", db, "-", data=("INSERT DATA { " + data +
        " GRAPH <urn:target> { " + data + " } GRAPH <urn:second> { " +
        "<urn:b> <urn:label> <urn:one>, <urn:two> . <urn:c> <urn:label> <urn:two> . } " +
        "GRAPH <urn:noise> { <urn:no> <urn:qty> 99 . } }").encode())
    head = (db / "HEAD").read_bytes()
    default = "SELECT ?s { ?s <urn:qty> ?v } ORDER BY DESC(?v) ?s LIMIT 3 OFFSET 1"
    named = "SELECT ?s { GRAPH <urn:target> { ?s <urn:qty> ?v } } ORDER BY DESC(?v) ?s LIMIT 3 OFFSET 1"
    cross = ("SELECT ?s ?label { GRAPH <urn:target> { ?s <urn:qty> ?v } "
             "GRAPH <urn:second> { ?s <urn:label> ?label } } ORDER BY ?v ?s ?label")
    mixed = cross.replace("GRAPH <urn:target> { ?s <urn:qty> ?v }", "?s <urn:qty> ?v .")
    duplicate = cross.replace("SELECT ?s ?label", "SELECT ?label")
    distinct = duplicate.replace("SELECT ?label", "SELECT DISTINCT ?label")
    filtered = named.replace("?s <urn:qty> ?v", "?s <urn:qty> ?v FILTER(?v > 2)")
    unbound = named.replace("ORDER BY DESC(?v) ?s", "ORDER BY ?missing ?s")
    values = named.replace("?s <urn:qty> ?v", "VALUES ?s { <urn:b> <urn:b> <urn:c> UNDEF } ?s <urn:qty> ?v")
    queries = (default, named, cross, mixed, duplicate, distinct, filtered, unbound, values)
    exists_order = named.replace("DESC(?v)", "DESC(EXISTS { GRAPH <urn:noise> { ?a ?b ?c } })")
    # Direct correlated ordering is now accepted for nonaggregate SELECT.
    # The witness lives in the unrelated graph; the conservative reader
    # must open it rather than silently treating the witness as absent.
    invalid = exists_order.replace("SELECT ?s", "SELECT (COUNT(?s) AS ?n)")
    fallbacks = (
        named.replace("DESC(?v)", "DESC(STR(?v))"),
        named.replace("GRAPH <urn:target>", "GRAPH ?g"),
        named.replace("SELECT ?s", "SELECT (STR(?s) AS ?label)"),
        named.replace("ORDER BY DESC(?v) ?s", "ORDER BY " + "?s " * 17),
    )
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        expected = {query: client.query(query) for query in queries}
        assert expected[cross] == Table(("s", "label"), (
            ("<urn:b>", "<urn:one>"), ("<urn:b>", "<urn:two>"), ("<urn:c>", "<urn:two>")))
        assert expected[duplicate].rows == (("<urn:one>",), ("<urn:two>",), ("<urn:two>",))
        assert expected[distinct].rows == (("<urn:one>",), ("<urn:two>",))
        assert expected[default] == expected[named]
        assert expected[filtered].rows == (("<urn:b>",), ("<urn:c>",))
        for query in fallbacks:
            assert isinstance(client.query(query), Table)
        assert client.query(exists_order) == Table(("s",), (("<urn:b>",), ("<urn:c>",), ("<urn:d>",)))
        expect_error(lambda: client.query(invalid), 400, "invalid_sparql")
        with withhold(noise):
            expect_error(lambda: client.query(named), 500, "engine_error")
            expect_error(lambda: client.query(exists_order), 500, "engine_error")
    opts = dict(dataset=True, dataset_disk_reads=True, dataset_scope_default_reads=True,
                dataset_scope_named_reads=True, dataset_reuse_default_reads=reuse,
                dataset_reuse_named_reads=reuse, workers=1)
    with serving(binary, db, False, **opts) as url:
        client = Client(url)
        with withhold(noise):
            for query in queries:
                assert client.query(query) == expected[query], query
            for query in fallbacks:
                expect_error(lambda: client.query(query), 500, "engine_error")
            expect_error(lambda: client.query(exists_order), 500, "engine_error")
            expect_error(lambda: client.query(invalid), 400, "invalid_sparql")
            assert not client.dataset_readiness().ready
        with withhold(default_payload):
            assert client.query(named) == expected[named]
            assert client.query(cross) == expected[cross]
            expect_error(lambda: client.query(default), 500, "engine_error")
            expect_error(lambda: client.query(mixed), 500, "engine_error")
        with withhold(target):
            expect_error(lambda: client.query(named), 500, "engine_error")
        with withhold(second):
            expect_error(lambda: client.query(cross), 500, "engine_error")
        assert (db/"HEAD").read_bytes() == head
    fixed = json.loads(cli("dataset-list", db, "--json", "--limit", "1"))["version"]
    with serving(binary, db, False, fixed_catalog_version=fixed, fixed_catalog_readiness=True, **opts) as url:
        client = Client(url)
        with withhold(noise):
            for query in queries:
                assert client.query(query) == expected[query], query
        cli("dataset-update", db, "-", data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new> <urn:qty> 100 } }")
        for query in (*queries, exists_order):
            expect_error(lambda: client.query(query), 409, "stale_dataset")
    print("Scoped variable ORDER BY preserves exact ordered bags, page slices, distinct, fallback and version fences")


def scoped_union_disk_reads(binary, directory, reuse=False):
    """Flat UNION preserves result bags, unbound cells and all required graph checks."""
    from collections import Counter
    from triplebit_http import Client, Table
    db = directory / ("union-scope-cache" if reuse else "union-scope")
    def cli(*args, data=None):
        return subprocess.check_output([binary, *args], input=data, timeout=20)
    def graph(name):
        before = set(db.glob("graph-*.tb"))
        cli("dataset-update", db, "-", data=f"CREATE GRAPH <{name}>".encode())
        payload, = set(db.glob("graph-*.tb")) - before
        return payload
    @contextmanager
    def withhold(*paths):
        moved = []
        try:
            for path in paths:
                held = path.with_suffix(".held")
                path.rename(held)
                moved.append((path, held))
            yield
        finally:
            for path, held in reversed(moved):
                held.rename(path)

    cli("dataset-create", db)
    default_payload, = db.glob("graph-*.tb")
    target, second, noise = (graph("urn:"+g) for g in ("target","second","noise"))
    graph("urn:empty")
    cli("dataset-update", db, "-", data=b"""
      INSERT DATA {
        <urn:a> <urn:p> <urn:same>; <urn:q> <urn:other>; <urn:join> <urn:marker> .
        GRAPH <urn:target> { <urn:a> <urn:p> <urn:same>, <urn:specific>; <urn:q> <urn:other> . _:shared <urn:kind> <urn:thing> . }
        GRAPH <urn:second> { <urn:a> <urn:p> <urn:same>; <urn:label> <urn:z> . _:shared <urn:label> <urn:blank-label> . }
        GRAPH <urn:noise> { <urn:a> <urn:p> <urn:unrelated> . }
      }""")
    head = (db / "HEAD").read_bytes()
    default = "SELECT ?v { { <urn:a> <urn:p> ?v } UNION { <urn:a> <urn:q> ?v } }"
    local = "SELECT ?v { GRAPH <urn:target> { { <urn:a> <urn:p> ?v } UNION { <urn:a> <urn:q> ?v } } }"
    cross = ("SELECT ?v { { GRAPH <urn:target> { <urn:a> <urn:p> ?v } } UNION "
             "{ GRAPH <urn:second> { <urn:a> <urn:p> ?v } } }")
    mixed = ("SELECT ?v { { <urn:a> <urn:p> ?v } UNION "
             "{ GRAPH <urn:second> { <urn:a> <urn:p> ?v } } }")
    joined = ("SELECT ?v { ?s <urn:join> <urn:marker> . "
              "{ GRAPH <urn:target> { ?s <urn:p> ?v } } UNION { GRAPH <urn:second> { ?s <urn:label> ?v } } }")
    blank_join = ("SELECT ?v { GRAPH <urn:target> { ?x <urn:kind> <urn:thing> } "
                  "{ GRAPH <urn:second> { ?x <urn:label> ?v } } UNION { GRAPH <urn:second> { ?x <urn:p> ?v } } }")
    unbound = ("SELECT ?v ?w { { GRAPH <urn:target> { <urn:a> <urn:p> ?v } } UNION "
               "{ GRAPH <urn:second> { <urn:a> <urn:label> ?w } } }")
    missing, empty, repeated = (cross.replace("urn:second", "urn:"+g) for g in ("absent","empty","target"))
    ask = cross.replace("SELECT ?v", "ASK")
    false_ask = ask.replace("urn:a", "urn:missing")
    rows = lambda *terms: tuple(("<urn:"+term+">",) for term in terms)
    expected = {q: Table(("v",), r) for q,r in (
        (default,rows("same","other")), (local,rows("same","specific","other")),
        (cross,rows("same","specific","same")), (mixed,rows("same","same")),
        (joined,rows("same","specific","z")), (blank_join,rows("blank-label")), (missing,rows("same","specific")),
        (empty,rows("same","specific")), (repeated,rows("same","specific","same","specific")))}
    expected[unbound] = Table(("v","w"),(("<urn:same>",None),("<urn:specific>",None),(None,"<urn:z>")))
    def check(client, query):
        got, want = client.query(query), expected[query]
        assert isinstance(got, Table) and got.columns == want.columns and Counter(got.rows) == Counter(want.rows), (query,got)
    fallback = (
        cross.replace("GRAPH <urn:second>", "GRAPH ?g"),
        cross.replace("<urn:a> <urn:p> ?v } } UNION", "<urn:a> <urn:p> ?v FILTER(BOUND(?v)) } } UNION",1),
        cross.replace("<urn:a> <urn:p> ?v } } UNION", "<urn:a> <urn:p>+ ?v } } UNION",1),
        cross.replace("<urn:a> <urn:p> ?v } } UNION", "<urn:a> <urn:p> ?v OPTIONAL { ?v <urn:p> ?w } } } UNION",1),
        cross + " ORDER BY ?v",
        cross + " LIMIT 1",
        cross + " OFFSET 1",
        cross.replace("SELECT ?v","SELECT DISTINCT ?v"),
        cross.replace("SELECT ?v", "SELECT (COUNT(*) AS ?n)"),
        "SELECT ?v { { { <urn:a> <urn:p> ?v } UNION { <urn:a> <urn:q> ?v } } UNION { <urn:a> <urn:p> ?v } }",
        "SELECT ?v { { <urn:a> <urn:p> ?v } UNION { <urn:a> <urn:q> ?v } { <urn:a> <urn:p> ?v } UNION { <urn:a> <urn:q> ?v } }",
        "SELECT ?v { " + " UNION ".join(["{ <urn:a> <urn:p> ?v }"]*17) + " }",
        "SELECT ?v { " + " ".join(f"GRAPH <urn:missing:{n}> {{ <urn:a> <urn:p> ?v }}" for n in range(17))
        + " { <urn:a> <urn:p> ?v } UNION { <urn:a> <urn:q> ?v } }",
    )
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        for q in expected: check(client,q)
        for q in fallback: assert isinstance(client.query(q),Table)
        assert client.query(ask) is True and client.query(false_ask) is False
        with withhold(noise):
            expect_error(lambda:client.query(cross),500,"engine_error")
    options = dict(dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,
                   dataset_scope_named_reads=True,dataset_reuse_default_reads=reuse,
                   dataset_reuse_named_reads=reuse,workers=1)
    with serving(binary,db,False,**options) as url:
        client=Client(url)
        with withhold(noise):
            for q in expected: check(client,q)
            for q in fallback: expect_error(lambda:client.query(q),500,"engine_error")
            assert client.query(ask) is True and client.query(false_ask) is False
            assert not client.dataset_readiness().ready
        with withhold(default_payload):
            check(client,cross); check(client,local)
            for q in (default,mixed,joined): expect_error(lambda:client.query(q),500,"engine_error")
        with withhold(second):
            check(client,local)
            # All explicitly referenced payloads must be validated, even if
            # the first branch alone would already satisfy ASK.
            expect_error(lambda:client.query(ask),500,"engine_error")
            expect_error(lambda:client.query(cross),500,"engine_error")
        with withhold(target):
            expect_error(lambda:client.query(local),500,"engine_error")
        assert (db/"HEAD").read_bytes()==head
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:target> { <urn:a> <urn:p> <urn:new> } }")
        assert Counter(client.query(local).rows)==Counter(rows("same","specific","other","new"))
    # Exercise each independently opt-in flag on unmodified query forms.
    for named in (True,False):
        if reuse: continue
        with serving(binary,db,False,dataset=True,dataset_disk_reads=True,
                     dataset_scope_named_reads=named,dataset_scope_default_reads=not named,workers=1) as url:
            client=Client(url)
            with withhold(noise):
                if named:
                    check(client,mixed)
                    expect_error(lambda:client.query(default),500,"engine_error")
                else:
                    check(client,default)
                    expect_error(lambda:client.query(mixed),500,"engine_error")
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,fixed_catalog_version=version,fixed_catalog_readiness=True,**options) as url:
        client=Client(url)
        with withhold(noise):
            check(client,mixed)
            assert not client.dataset_readiness().ready
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new-noise> <urn:p> <urn:o> } }")
        for q in (cross,mixed,local,ask): expect_error(lambda:client.query(q),409,"stale_dataset")
    print("Flat UNION scopes all required graphs while preserving bags, unbound rows, fallbacks and version pins")


def scoped_path_disk_reads(binary, directory, reuse=False):
    """Property paths are graph-local even when joining across graphs."""
    from collections import Counter
    from triplebit_http import Client, Table
    db = directory / ("path-scope-cache" if reuse else "path-scope")
    def cli(*args, data=None):
        return subprocess.check_output([binary, *args], input=data, timeout=20)
    def graph(name):
        before = set(db.glob("graph-*.tb"))
        cli("dataset-update", db, "-", data=f"CREATE GRAPH <{name}>".encode())
        payload, = set(db.glob("graph-*.tb")) - before
        return payload
    @contextmanager
    def withhold(*paths):
        moved = []
        try:
            for path in paths:
                held = path.with_suffix(".held")
                path.rename(held)
                moved.append((path, held))
            yield
        finally:
            for path, held in reversed(moved):
                held.rename(path)

    cli("dataset-create", db)
    default_payload, = db.glob("graph-*.tb")
    target = graph("urn:target")
    second = graph("urn:second")
    noise = graph("urn:noise")
    graph("urn:empty")
    cli("dataset-update", db, "-", data=b"""
      INSERT DATA {
        <urn:a> <urn:next> <urn:b>; <urn:alt> <urn:d> .
        <urn:b> <urn:next> <urn:c> . <urn:c> <urn:next> <urn:a> .
        GRAPH <urn:target> {
          <urn:a> <urn:next> <urn:b>; <urn:alt> <urn:d> .
          <urn:b> <urn:next> <urn:c> . <urn:c> <urn:next> <urn:a> .
        }
        GRAPH <urn:second> { <urn:c> <urn:label> <urn:one>, <urn:two> . }
        GRAPH <urn:noise> { <urn:c> <urn:next> <urn:unrelated> . }
      }""")
    head = (db / "HEAD").read_bytes()
    paths = (
        ("<urn:a> <urn:next>/<urn:next> ?v", ("<urn:c>",)),
        ("<urn:c> ^<urn:next> ?v", ("<urn:b>",)),
        ("<urn:a> (<urn:next>|<urn:alt>) ?v", ("<urn:b>","<urn:d>")),
        ("<urn:a> !(<urn:next>) ?v", ("<urn:d>",)),
        ("<urn:a> <urn:next>+ ?v", ("<urn:a>","<urn:b>","<urn:c>")),
        ("<urn:a> <urn:next>* ?v", ("<urn:a>","<urn:b>","<urn:c>")),
        ("<urn:d> <urn:next>* ?v", ("<urn:d>",)),
    )
    expected = {}
    for pattern, values in paths:
        for query in (f"SELECT ?v {{ {pattern} }}",
                      f"SELECT ?v {{ GRAPH <urn:target> {{ {pattern} }} }}"):
            expected[query] = Table(("v",), tuple((v,) for v in values))
    plus = "SELECT ?s ?v { GRAPH <urn:target> { ?s <urn:next>+ ?v } }"
    expected[plus] = Table(("s","v"), tuple((s,v) for s in ("<urn:a>","<urn:b>","<urn:c>")
                                          for v in ("<urn:a>","<urn:b>","<urn:c>")))
    cross = ("SELECT ?v { GRAPH <urn:target> { <urn:a> <urn:next>/<urn:next> ?s } "
             "GRAPH <urn:second> { ?s <urn:label> ?v } }")
    mixed = ("SELECT ?v { <urn:a> <urn:next>/<urn:next> ?s . GRAPH <urn:second> { ?s <urn:label> ?v } }")
    for q in (cross,mixed): expected[q] = Table(("v",), (("<urn:one>",),("<urn:two>",)))
    for name in ("absent","empty"):
        expected[f"SELECT ?v {{ GRAPH <urn:{name}> {{ <urn:a> <urn:next>+ ?v }} }}"] = Table(("v",),())
    ask = "ASK { GRAPH <urn:target> { <urn:a> <urn:next>+ <urn:c> } }"
    fallback = (
        "SELECT ?v { GRAPH ?g { <urn:a> <urn:next>+ ?v } }",
        "SELECT ?v { GRAPH <urn:target> { <urn:a> <urn:next>+ ?v FILTER(BOUND(?v)) } }",
        "SELECT ?v { GRAPH <urn:target> { <urn:a> <urn:next>+ ?v OPTIONAL { ?v <urn:alt> ?w } } }",
        "SELECT ?v { GRAPH <urn:target> { VALUES ?v { <urn:a> } <urn:a> <urn:next>+ ?v } }",
        "SELECT (COUNT(*) AS ?n) { GRAPH <urn:target> { <urn:a> <urn:next>+ ?v } }",
        "SELECT ?v { GRAPH <urn:target> { <urn:a> <urn:next>+ ?v } } ORDER BY ?v",
    )
    def check(client, query):
        got = client.query(query)
        want = expected[query]
        assert got.columns == want.columns and Counter(got.rows) == Counter(want.rows), (query,got)
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        for query in expected: check(client, query)
        for query in fallback: assert isinstance(client.query(query), Table)
        assert client.query(ask) is True
        with withhold(noise):
            expect_error(lambda: client.query(cross), 500, "engine_error")
    options = dict(dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,
                   dataset_scope_named_reads=True,dataset_reuse_default_reads=reuse,
                   dataset_reuse_named_reads=reuse,workers=1)
    with serving(binary, db, False, **options) as url:
        client = Client(url)
        with withhold(noise):
            for query in expected: check(client, query)
            assert client.query(ask) is True
            for query in fallback: expect_error(lambda: client.query(query), 500, "engine_error")
            assert not client.dataset_readiness().ready
        with withhold(default_payload):
            check(client,cross)
            expect_error(lambda: client.query(mixed),500,"engine_error")
        with withhold(second):
            expect_error(lambda: client.query(cross),500,"engine_error")
        with withhold(target):
            expect_error(lambda: client.query(ask),500,"engine_error")
        assert (db/"HEAD").read_bytes() == head
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:target> { <urn:c> <urn:next> <urn:new> } }")
        closure="SELECT ?v { GRAPH <urn:target> { <urn:a> <urn:next>+ ?v } }"
        assert Counter(client.query(closure).rows) == Counter((("<urn:a>",),("<urn:b>",),("<urn:c>",),("<urn:new>",)))
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,fixed_catalog_version=version,fixed_catalog_readiness=True,**options) as url:
        client=Client(url)
        with withhold(noise):
            check(client,cross)
            assert not client.dataset_readiness().ready
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new-noise> <urn:next> <urn:o> } }")
        for query in (cross,mixed,closure,ask):
            expect_error(lambda:client.query(query),409,"stale_dataset")
    print("Scoped property paths preserve cycle and zero-length semantics, graph joins, fallback and exact catalog pins")


def scoped_optional_disk_reads(binary, directory, reuse=False):
    """Constant-graph left joins preserve unbound rows and required payload checks."""
    from collections import Counter
    from triplebit_http import Client, Table
    db = directory / ("optional-scope-cache" if reuse else "optional-scope")
    def cli(*args, data=None):
        return subprocess.check_output([binary, *args], input=data, timeout=20)
    def graph(name):
        before = set(db.glob("graph-*.tb"))
        cli("dataset-update", db, "-", data=f"CREATE GRAPH <{name}>".encode())
        payload, = set(db.glob("graph-*.tb")) - before
        return payload
    @contextmanager
    def withhold(*paths):
        moved = []
        try:
            for path in paths:
                held = path.with_suffix(".held")
                path.rename(held)
                moved.append((path, held))
            yield
        finally:
            for path, held in reversed(moved):
                held.rename(path)

    cli("dataset-create", db)
    default_payload, = db.glob("graph-*.tb")
    target = graph("urn:target")
    second = graph("urn:second")
    noise = graph("urn:noise")
    graph("urn:empty")
    cli("dataset-update", db, "-", data=b"""
      INSERT DATA {
        <urn:a> <urn:p> <urn:o>; <urn:q> <urn:x>, <urn:y> .
        <urn:b> <urn:p> <urn:o>; <urn:q> <urn:z> .
        <urn:c> <urn:p> <urn:o> .
        GRAPH <urn:target> {
          <urn:a> <urn:p> <urn:o>; <urn:q> <urn:x>, <urn:y> .
          <urn:b> <urn:p> <urn:o> . <urn:c> <urn:p> <urn:o> .
        }
        GRAPH <urn:second> { <urn:a> <urn:q> <urn:x>, <urn:y> . <urn:c> <urn:q> <urn:z> . }
        GRAPH <urn:noise> { <urn:b> <urn:q> <urn:noise-value> . }
      }""")
    head = (db / "HEAD").read_bytes()
    default = "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q> ?v } }"
    local = "SELECT ?s ?v { GRAPH <urn:target> { ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q> ?v } } }"
    cross = ("SELECT ?s ?v { GRAPH <urn:target> { ?s <urn:p> <urn:o> } "
             "OPTIONAL { GRAPH <urn:second> { ?s <urn:q> ?v } } }")
    mixed = "SELECT ?s ?v { GRAPH <urn:target> { ?s <urn:p> <urn:o> } OPTIONAL { ?s <urn:q> ?v } }"
    default_named = "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { GRAPH <urn:second> { ?s <urn:q> ?v } } }"
    missing = cross.replace("urn:second", "urn:absent")
    empty = cross.replace("urn:second", "urn:empty")
    missing_mandatory = cross.replace("urn:target", "urn:absent")
    repeated = cross.replace("urn:second", "urn:target")
    queries = (default, local, cross, mixed, default_named, missing, empty, missing_mandatory, repeated)
    xy=(("<urn:a>","<urn:x>"),("<urn:a>","<urn:y>"))
    expect = {
        default: xy+(("<urn:b>","<urn:z>"),("<urn:c>",None)),
        local: xy+(("<urn:b>",None),("<urn:c>",None)),
        cross: xy+(("<urn:b>",None),("<urn:c>","<urn:z>")),
        mixed: xy+(("<urn:b>","<urn:z>"),("<urn:c>",None)),
        default_named: xy+(("<urn:b>",None),("<urn:c>","<urn:z>")),
        missing: (("<urn:a>",None),("<urn:b>",None),("<urn:c>",None)),
        empty: (("<urn:a>",None),("<urn:b>",None),("<urn:c>",None)),
        missing_mandatory: (),
        repeated: xy+(("<urn:b>",None),("<urn:c>",None)),
    }
    def check(client, query, rows=None):
        got = client.query(query)
        assert isinstance(got, Table) and got.columns == ("s","v")
        assert Counter(got.rows) == Counter(expect[query] if rows is None else rows), (query,got)

    fallback = (
        "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q> ?v OPTIONAL { ?s <urn:p> ?o } } }",
        "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q> ?v } OPTIONAL { ?s <urn:p> ?o } }",
        "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q> ?v FILTER EXISTS { GRAPH <urn:noise> { ?a ?b ?c } } } }",
        "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { GRAPH ?g { ?s <urn:q> ?v } } }",
        "SELECT ?s ?v { VALUES ?s { <urn:a> } ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q> ?v } }",
        "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q>/<urn:q> ?v } }",
        "SELECT (COUNT(*) AS ?n) { ?s <urn:p> <urn:o> OPTIONAL { ?s <urn:q> ?v } }",
        "SELECT ?s ?v { GRAPH <urn:target> { OPTIONAL { ?s <urn:q> ?v } } }",
        "SELECT ?s ?v { OPTIONAL { GRAPH <urn:target> { ?s <urn:q> ?v } } }",
        "SELECT ?s ?v { ?s <urn:p> <urn:o> OPTIONAL { GRAPH <urn:target> { ?s <urn:q> ?v OPTIONAL { ?s <urn:p> ?o } } } }",
    )
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        for query in queries: check(client, query)
        for query in fallback: assert isinstance(client.query(query), Table)
        with withhold(noise):
            expect_error(lambda: client.query(cross), 500, "engine_error")

    for default_scope, named_scope in ((True,False),(False,True)):
        with serving(binary, db, False, dataset=True, dataset_disk_reads=True,
                     dataset_scope_default_reads=default_scope, dataset_scope_named_reads=named_scope) as url:
            client=Client(url)
            with withhold(noise):
                check(client, default if default_scope else cross)
                expect_error(lambda: client.query(cross if default_scope else default), 500, "engine_error")
    ask = cross.replace("SELECT ?s ?v", "ASK")
    duplicate_projection = local.replace("SELECT ?s ?v", "SELECT ?v")
    options = dict(dataset=True, dataset_disk_reads=True, dataset_scope_default_reads=True,
                   dataset_scope_named_reads=True, dataset_reuse_default_reads=reuse,
                   dataset_reuse_named_reads=reuse, workers=1)
    with serving(binary, db, False, **options) as url:
        client = Client(url)
        for query in queries: check(client, query)
        with withhold(noise):
            for query in queries: check(client, query)
            assert client.query(ask) is True
            assert Counter(client.query(duplicate_projection).rows) == Counter(
                (("<urn:x>",),("<urn:y>",),(None,),(None,)))
            for query in fallback: expect_error(lambda: client.query(query), 500, "engine_error")
            assert not client.dataset_readiness().ready
        with withhold(default_payload):
            for query in (local, cross, missing, empty, repeated): check(client, query)
            for query in (default, mixed, default_named):
                expect_error(lambda: client.query(query), 500, "engine_error")
        with withhold(second):
            check(client, local)
            expect_error(lambda: client.query(cross), 500, "engine_error")
            expect_error(lambda: client.query(default_named), 500, "engine_error")
        with withhold(target):
            expect_error(lambda: client.query(cross), 500, "engine_error")
            check(client, default)
        assert (db / "HEAD").read_bytes() == head
        # A fresh catalog can add a previously missing optional relationship.
        cli("dataset-update", db, "-", data=b"INSERT DATA { GRAPH <urn:second> { <urn:b> <urn:q> <urn:z> } }")
        changed = xy+(("<urn:b>","<urn:z>"),("<urn:c>","<urn:z>"))
        check(client, cross, changed)
    version = json.loads(cli("dataset-list", db, "--json", "--limit", "1"))["version"]
    with serving(binary, db, False, fixed_catalog_version=version, fixed_catalog_readiness=True,
                 **options) as url:
        client = Client(url)
        with withhold(noise):
            check(client, cross, changed)
            assert not client.dataset_readiness().ready
        cli("dataset-update", db, "-", data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new> <urn:q> <urn:o> } }")
        for query in queries:
            expect_error(lambda: client.query(query), 409, "stale_dataset")
    print("Scoped flat OPTIONAL reads preserve duplicates, unbound, missing graphs, required payloads and catalog pins")


def scoped_exists_reads(binary,directory,reuse=False):
    from collections import Counter
    from triplebit_http import Client, Table
    db=directory/("scoped-exists-cache" if reuse else "scoped-exists")
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=30)
    cli("dataset-create",db)
    default,=db.glob("graph-*.tb")
    def graph(name):
        before=set(db.glob("graph-*.tb"))
        cli("dataset-update",db,"-",data=f"CREATE GRAPH <urn:{name}>".encode())
        path,=set(db.glob("graph-*.tb"))-before
        return path
    first,second,noise=(graph(q) for q in ("first","second","noise"))
    cli("dataset-update",db,"-",data=b"""INSERT DATA {
        <urn:a> <urn:p> <urn:o> . <urn:b> <urn:p> <urn:o> . <urn:a> <urn:q> <urn:x> .
        GRAPH <urn:first> { <urn:a> <urn:p> <urn:o> . <urn:b> <urn:p> <urn:o> . _:shared <urn:kind> <urn:y> . }
        GRAPH <urn:second> { <urn:a> <urn:q> <urn:x> . _:shared <urn:tag> <urn:z> . }
        GRAPH <urn:noise> { <urn:b> <urn:q> <urn:x> . }
    }""")
    local="SELECT ?s { ?s <urn:p> <urn:o> FILTER EXISTS { ?s <urn:q> <urn:x> } }"
    local_not=local.replace("FILTER EXISTS","FILTER NOT EXISTS")
    named="SELECT ?s { GRAPH <urn:first> { ?s <urn:p> <urn:o> } FILTER EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } }"
    named_not=named.replace("FILTER EXISTS","FILTER NOT EXISTS")
    mixed="SELECT ?s { ?s <urn:p> <urn:o> FILTER EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } }"
    mixed_second="SELECT ?s { GRAPH <urn:first> { ?s <urn:p> <urn:o> } FILTER NOT EXISTS { ?s <urn:q> <urn:x> } }"
    missing=named_not.replace("urn:second","urn:missing")
    two=named_not.replace("GRAPH <urn:second> { ?s <urn:q> <urn:x> }","GRAPH <urn:missing> { ?s <urn:q> <urn:x> } GRAPH <urn:second> { ?s <urn:q> <urn:x> }")
    ask=named.replace("SELECT ?s","ASK")
    construct=named_not.replace("SELECT ?s","CONSTRUCT { ?s <urn:missing-delivery> <urn:o> } WHERE")
    blank="ASK { GRAPH <urn:first> { ?b <urn:kind> <urn:y> } FILTER EXISTS { GRAPH <urn:second> { ?b <urn:tag> <urn:z> } } }"
    queries=(local,local_not,named,named_not,mixed,mixed_second,missing,two,ask,construct,blank)
    bind_named="SELECT ?s ?has { GRAPH <urn:first> { ?s <urn:p> <urn:o> } BIND(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } AS ?has) }"
    bind_default="SELECT ?s ?has { ?s <urn:p> <urn:o> BIND(NOT EXISTS { ?s <urn:q> <urn:x> } AS ?has) }"
    boolean_true='"true"^^<http://www.w3.org/2001/XMLSchema#boolean>'
    boolean_false='"false"^^<http://www.w3.org/2001/XMLSchema#boolean>'
    bind_truth=(("s","has"),Counter({("<urn:a>",boolean_true):1,("<urn:b>",boolean_false):1}))
    default_truth=(("s","has"),Counter({("<urn:a>",boolean_false):1,("<urn:b>",boolean_true):1}))
    select_named="SELECT ?s (EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } AS ?has) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } }"
    select_root="SELECT ?s (NOT EXISTS { ?s <urn:q> <urn:x> } AS ?has) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } }"
    order_named="SELECT ?s { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } ORDER BY DESC(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } }) DESC(?s)"
    order_root="SELECT ?s { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } ORDER BY DESC(EXISTS { ?s <urn:q> <urn:x> }) DESC(?s)"
    order_truth=(("<urn:a>",),("<urn:b>",))
    order_hidden=(("<urn:b>",),("<urn:a>",))
    having_named="SELECT ?s (COUNT(*) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s HAVING(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } })"
    having_root="SELECT ?s (COUNT(*) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s HAVING(EXISTS { ?s <urn:q> <urn:x> })"
    having_truth=(("s","n"),Counter({("<urn:a>",'"1"^^<http://www.w3.org/2001/XMLSchema#integer>'):1}))
    having_empty=(("s","n"),Counter())
    grouped_select_named="SELECT ?s (COUNT(*) AS ?n) (EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } AS ?has) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s"
    grouped_select_root="SELECT ?s (COUNT(*) AS ?n) (EXISTS { ?s <urn:q> <urn:x> } AS ?has) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s"
    one='"1"^^<http://www.w3.org/2001/XMLSchema#integer>'
    grouped_truth=(("s","n","has"),Counter({("<urn:a>",one,boolean_true):1,("<urn:b>",one,boolean_false):1}))
    grouped_hidden=(("s","n","has"),Counter({("<urn:a>",one,boolean_false):1,("<urn:b>",one,boolean_false):1}))
    grouped_order_named="SELECT ?s (COUNT(*) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s ORDER BY DESC(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } }) DESC(?s)"
    grouped_order_root="SELECT ?s (COUNT(*) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s ORDER BY DESC(EXISTS { ?s <urn:q> <urn:x> }) DESC(?s)"
    grouped_order_truth=(("<urn:a>",one),("<urn:b>",one))
    grouped_order_hidden=(("<urn:b>",one),("<urn:a>",one))
    aggregate_named="SELECT ?s (SUM(IF(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } },1,0)) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s ORDER BY ?s"
    aggregate_root="SELECT ?s (COUNT(IF(EXISTS { ?s <urn:q> <urn:x> },?s,?missing)) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY ?s ORDER BY ?s"
    zero='"0"^^<http://www.w3.org/2001/XMLSchema#integer>'
    aggregate_truth=(("<urn:a>",one),("<urn:b>",zero))
    aggregate_hidden=(("<urn:a>",zero),("<urn:b>",zero))
    aggregate_distinct=("SELECT ?s (SUM(DISTINCT IF(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } },1,0)) AS ?n) "
                        "(COUNT(DISTINCT IF(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } },?s,?missing)) AS ?c) "
                        "(COUNT(DISTINCT *) AS ?d) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } VALUES ?copy { 1 1 2 } } GROUP BY ?s ORDER BY ?s")
    two_int='"2"^^<http://www.w3.org/2001/XMLSchema#integer>'
    aggregate_distinct_truth=(("<urn:a>",one,one,two_int),("<urn:b>",zero,zero,two_int))
    aggregate_distinct_hidden=(("<urn:a>",zero,zero,two_int),("<urn:b>",zero,zero,two_int))
    group_key_named="SELECT ?has (COUNT(*) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY (EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } AS ?has) ORDER BY ?has"
    group_key_root="SELECT ?has (COUNT(*) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } } GROUP BY (EXISTS { ?s <urn:q> <urn:x> } AS ?has) ORDER BY ?has"
    group_key_bind="SELECT ?has (COUNT(*) AS ?n) { GRAPH <urn:first> { ?s <urn:p> <urn:o> } BIND(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } AS ?has) } GROUP BY ?has ORDER BY ?has"
    group_key_truth=((boolean_false,one),(boolean_true,one))
    group_key_hidden=((boolean_false,'"2"^^<http://www.w3.org/2001/XMLSchema#integer>'),)
    fallback=(named.replace("GRAPH <urn:second>","GRAPH ?g"),
              named.replace("?s <urn:q> <urn:x> }","?s <urn:q> <urn:x> FILTER(BOUND(?s)) }"),
              named+" ORDER BY ?s")
    @contextmanager
    def hidden(*paths):
        moved=[]
        try:
            for path in paths:
                hold=path.with_suffix(".held");path.rename(hold);moved.append((path,hold))
            yield
        finally:
            for path,hold in reversed(moved):hold.rename(path)
    def normal(value):
        if isinstance(value,Table):return value.columns,Counter(value.rows)
        if isinstance(value,str):return sorted(value.splitlines())
        return value
    before=(db/"HEAD").read_bytes();opts=dict(dataset=True,dataset_disk_reads=True,workers=1)
    with serving(binary,db,False,**opts) as url:
        c=Client(url);expected={q:normal(c.query(q)) for q in queries}
        for q in fallback:assert isinstance(c.query(q),Table)
        assert normal(c.query(bind_named))==bind_truth and normal(c.query(bind_default))==default_truth
        assert normal(c.query(select_named))==bind_truth and normal(c.query(select_root))==default_truth
        assert tuple(c.query(order_named).rows)==tuple(c.query(order_root).rows)==order_truth
        assert normal(c.query(having_named))==normal(c.query(having_root))==having_truth
        assert normal(c.query(grouped_select_named))==normal(c.query(grouped_select_root))==grouped_truth
        assert tuple(c.query(grouped_order_named).rows)==tuple(c.query(grouped_order_root).rows)==grouped_order_truth
        assert tuple(c.query(aggregate_named).rows)==tuple(c.query(aggregate_root).rows)==aggregate_truth
        assert tuple(c.query(aggregate_distinct).rows)==aggregate_distinct_truth
        assert tuple(c.query(group_key_named).rows)==tuple(c.query(group_key_root).rows)==tuple(c.query(group_key_bind).rows)==group_key_truth
    assert expected[local]==expected[named]==expected[mixed]==(("s",),Counter({("<urn:a>",):1}))
    assert expected[local_not]==expected[named_not]==expected[mixed_second]==(("s",),Counter({("<urn:b>",):1}))
    assert expected[missing]==expected[two]==(("s",),Counter({("<urn:a>",):1,("<urn:b>",):1}))
    assert expected[ask] is expected[blank] is True
    assert expected[construct]==["<urn:b> <urn:missing-delivery> <urn:o> ."]
    opts.update(dataset_scope_default_reads=True,dataset_scope_named_reads=True,
                dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse)
    def check(c,q):assert normal(c.query(q))==expected[q],q
    with serving(binary,db,False,**opts) as url:
        c=Client(url)
        assert normal(c.query(bind_named))==bind_truth and normal(c.query(bind_default))==default_truth
        assert normal(c.query(select_named))==bind_truth and normal(c.query(select_root))==default_truth
        assert tuple(c.query(order_named).rows)==tuple(c.query(order_root).rows)==order_truth
        assert normal(c.query(having_named))==normal(c.query(having_root))==having_truth
        assert normal(c.query(grouped_select_named))==normal(c.query(grouped_select_root))==grouped_truth
        assert tuple(c.query(grouped_order_named).rows)==tuple(c.query(grouped_order_root).rows)==grouped_order_truth
        assert tuple(c.query(aggregate_named).rows)==tuple(c.query(aggregate_root).rows)==aggregate_truth
        assert tuple(c.query(aggregate_distinct).rows)==aggregate_distinct_truth
        assert tuple(c.query(group_key_named).rows)==tuple(c.query(group_key_root).rows)==tuple(c.query(group_key_bind).rows)==group_key_truth
        with hidden(noise):
            for q in queries:check(c,q)
            # BIND graph expressions deliberately stay outside the existing
            # optimizer's conservative unpinned scope classifier.
            for q in (*fallback,bind_named,bind_default,select_named,select_root,order_named,order_root,having_named,having_root,grouped_select_named,grouped_select_root,grouped_order_named,grouped_order_root,aggregate_named,aggregate_root,aggregate_distinct,group_key_named,group_key_root,group_key_bind):expect_error(lambda:c.query(q),500,"engine_error")
            assert tuple(c.query(order_named,named_graph_uris=("urn:first","urn:second")).rows)==order_truth
            assert tuple(c.query(order_named,named_graph_uris=("urn:first",)).rows)==order_hidden
            assert tuple(c.query(order_root,default_graph_uris=("urn:second",),named_graph_uris=("urn:first",)).rows)==order_truth
            assert normal(c.query(having_named,named_graph_uris=("urn:first","urn:second")))==having_truth
            assert normal(c.query(having_named,named_graph_uris=("urn:first",)))==having_empty
            assert normal(c.query(having_root,default_graph_uris=("urn:second",),named_graph_uris=("urn:first",)))==having_truth
            assert normal(c.query(grouped_select_named,named_graph_uris=("urn:first","urn:second")))==grouped_truth
            assert normal(c.query(grouped_select_named,named_graph_uris=("urn:first",)))==grouped_hidden
            assert normal(c.query(grouped_select_root,default_graph_uris=("urn:second",),named_graph_uris=("urn:first",)))==grouped_truth
            assert tuple(c.query(grouped_order_named,named_graph_uris=("urn:first","urn:second")).rows)==grouped_order_truth
            assert tuple(c.query(grouped_order_named,named_graph_uris=("urn:first",)).rows)==grouped_order_hidden
            assert tuple(c.query(grouped_order_root,default_graph_uris=("urn:second",),named_graph_uris=("urn:first",)).rows)==grouped_order_truth
            assert tuple(c.query(aggregate_named,named_graph_uris=("urn:first","urn:second")).rows)==aggregate_truth
            assert tuple(c.query(aggregate_named,named_graph_uris=("urn:first",)).rows)==aggregate_hidden
            assert tuple(c.query(aggregate_root,default_graph_uris=("urn:second",),named_graph_uris=("urn:first",)).rows)==aggregate_truth
            assert tuple(c.query(aggregate_distinct,named_graph_uris=("urn:first","urn:second")).rows)==aggregate_distinct_truth
            assert tuple(c.query(aggregate_distinct,named_graph_uris=("urn:first",)).rows)==aggregate_distinct_hidden
            assert tuple(c.query(group_key_named,named_graph_uris=("urn:first","urn:second")).rows)==group_key_truth
            assert tuple(c.query(group_key_named,named_graph_uris=("urn:first",)).rows)==group_key_hidden
            assert tuple(c.query(group_key_root,default_graph_uris=("urn:second",),named_graph_uris=("urn:first",)).rows)==group_key_truth
            assert normal(c.query(bind_named,named_graph_uris=("urn:first","urn:second")))==bind_truth
            assert normal(c.query(select_named,named_graph_uris=("urn:first","urn:second")))==bind_truth
            assert normal(c.query(select_named,named_graph_uris=("urn:first",)))==(("s","has"),Counter({("<urn:a>",boolean_false):1,("<urn:b>",boolean_false):1}))
            # Explicit selection of first alone must not expose second.
            assert normal(c.query(bind_named,named_graph_uris=("urn:first",)))==(("s","has"),Counter({("<urn:a>",boolean_false):1,("<urn:b>",boolean_false):1}))
        with hidden(default,noise):
            for q in (named,named_not,missing,two,ask,construct,blank):check(c,q)
            for q in (local,local_not,mixed,mixed_second):expect_error(lambda:c.query(q),500,"engine_error")
        with hidden(second):
            for q in (named,named_not,mixed,two,ask,construct,blank):expect_error(lambda:c.query(q),500,"engine_error")
            check(c,missing);check(c,local)
        with hidden(first):
            for q in (named,named_not,missing,blank):expect_error(lambda:c.query(q),500,"engine_error")
            check(c,local);check(c,mixed)
    assert (db/"HEAD").read_bytes()==before
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,fixed_catalog_version=version,fixed_catalog_readiness=True,**opts) as url:
        c=Client(url)
        with hidden(noise):check(c,named);check(c,local)
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new> <urn:p> <urn:o> } }")
        for q in (named,local,ask,aggregate_distinct):expect_error(lambda:c.query(q),409,"stale_dataset")
    update="INSERT { ?s <urn:has-shipment> ?has } WHERE { GRAPH <urn:first> { ?s <urn:p> <urn:o> } BIND(EXISTS { GRAPH <urn:second> { ?s <urn:q> <urn:x> } } AS ?has) }"
    verify="SELECT ?s ?has { ?s <urn:has-shipment> ?has }"
    before_update=(db/"HEAD").read_bytes()
    with serving(binary,db,True,**opts) as url:
        c=Client(url)
        expect_error(lambda:c.update(update+"; INSERT DATA {"),400,"invalid_sparql")
        assert (db/"HEAD").read_bytes()==before_update and not c.query(verify).rows
        c.update(update)
        assert normal(c.query(verify))==bind_truth
    # A new native worker sees the atomic published flags, not prior staging.
    with serving(binary,db,False,**opts) as url:
        assert normal(Client(url).query(verify))==bind_truth
    print("Scoped existence expressions preserve correlated bindings, graph isolation, update rollback/reopen and version fences",reuse)


def scoped_textual_dataset_reads(binary, directory, reuse=False):
    from triplebit_http import Client, Table
    from collections import Counter
    db=directory/("textual-dataset-cache" if reuse else "textual-dataset")
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=30)
    cli("dataset-create",db)
    default,=db.glob("graph-*.tb")
    def graph(name):
        before=set(db.glob("graph-*.tb"))
        cli("dataset-update",db,"-",data=f"CREATE GRAPH <urn:{name}>".encode())
        path,=set(db.glob("graph-*.tb"))-before
        return path
    first,second,noise,empty=(graph(x) for x in ("first","second","noise","empty"))
    for i in range(17):graph(f"many:{i}")
    cli("dataset-update",db,"-",data=b"""INSERT DATA {
      <urn:physical> <urn:p> <urn:hidden> .
      GRAPH <urn:first> { <urn:a> <urn:p> <urn:o> . <urn:b> <urn:p> <urn:o> . _:shared <urn:x> <urn:y> . }
      GRAPH <urn:second> { <urn:a> <urn:p> <urn:o> . <urn:c> <urn:p> <urn:z> . _:shared <urn:k> <urn:v> . }
      GRAPH <urn:noise> { <urn:noise> <urn:p> <urn:hidden> . }
    }""")
    single="SELECT ?s FROM <urn:first> { ?s <urn:p> <urn:o> }"
    merged="SELECT ?s ?o FROM <urn:first> FROM <urn:second> { ?s <urn:p> ?o }"
    repeated="SELECT ?s FROM <urn:first> FROM <urn:first> { ?s <urn:p> <urn:o> }"
    graph_variable="SELECT ?g ?s FROM NAMED <urn:first> FROM NAMED <urn:second> { GRAPH ?g { ?s <urn:p> <urn:o> } }"
    empty_default="ASK FROM NAMED <urn:first> { ?s <urn:p> ?o }"
    unseen_named="ASK FROM NAMED <urn:first> { GRAPH <urn:noise> { ?s ?p ?o } }"
    exists="ASK FROM <urn:first> FROM NAMED <urn:second> { <urn:a> <urn:p> <urn:o> FILTER EXISTS { GRAPH <urn:second> { <urn:c> <urn:p> <urn:z> } } }"
    shared="ASK FROM <urn:first> FROM NAMED <urn:second> { ?b <urn:x> <urn:y> GRAPH <urn:second> { ?b <urn:k> <urn:v> } }"
    construct="CONSTRUCT { ?s <urn:r> ?o } FROM <urn:first> FROM <urn:second> WHERE { ?s <urn:p> ?o }"
    describe="DESCRIBE <urn:a> FROM <urn:first> FROM NAMED <urn:second>"
    empty_named="ASK FROM NAMED <urn:empty> { GRAPH <urn:empty> {} }"
    missing="ASK FROM <urn:missing> { ?s ?p ?o }"
    missing_named="ASK FROM NAMED <urn:missing> { GRAPH <urn:missing> {} }"
    fallback="ASK "+" ".join(f"FROM <urn:many:{i}>" for i in range(17))+" { ?s ?p ?o }"
    queries=(single,merged,repeated,graph_variable,empty_default,unseen_named,exists,shared,construct,describe,empty_named)
    @contextmanager
    def hidden(*paths):
        moved=[]
        try:
            for path in paths:
                hold=path.with_suffix(".held");path.rename(hold);moved.append((path,hold))
            yield
        finally:
            for path,hold in reversed(moved):hold.rename(path)
    def normal(value):
        if isinstance(value,Table):return value.columns,Counter(value.rows)
        if isinstance(value,str):return sorted(value.splitlines())
        return value
    before=(db/"HEAD").read_bytes()
    opts=dict(dataset=True,dataset_disk_reads=True,workers=1)
    with serving(binary,db,False,**opts) as url:
        c=Client(url);expected={q:normal(c.query(q)) for q in queries}
        for q in (missing,missing_named):expect_error(lambda:c.query(q),500,"engine_error")
        assert c.query(fallback) is False
    assert expected[single]==expected[repeated]
    assert len(expected[merged][1])==3 and sum(expected[merged][1].values())==3
    assert sum(expected[graph_variable][1].values())==3
    assert expected[empty_default] is expected[unseen_named] is False
    assert expected[exists] is expected[shared] is expected[empty_named] is True
    assert len(expected[construct])==3 and expected[describe]==["<urn:a> <urn:p> <urn:o> ."]
    opts.update(dataset_scope_named_reads=True,dataset_reuse_named_reads=reuse)
    def check(c,q): assert normal(c.query(q))==expected[q],q
    with serving(binary,db,False,**opts) as url:
        c=Client(url)
        with hidden(default,noise):
            for q in queries:check(c,q)
            for q in (missing,missing_named):expect_error(lambda:c.query(q),500,"engine_error")
            expect_error(lambda:c.query(fallback),500,"engine_error")
        with hidden(first):
            for q in (single,merged,repeated,graph_variable,exists,shared,construct,describe):expect_error(lambda:c.query(q),500,"engine_error")
        with hidden(second):
            for q in (merged,graph_variable,exists,shared,construct,describe):expect_error(lambda:c.query(q),500,"engine_error")
            check(c,single)
    assert (db/"HEAD").read_bytes()==before
    version=json.loads(cli("dataset-list",db,"--json","--limit","1"))["version"]
    with serving(binary,db,False,fixed_catalog_version=version,fixed_catalog_readiness=True,**opts) as url:
        c=Client(url)
        with hidden(noise):check(c,single);check(c,merged)
        cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:noise> { <urn:new> <urn:p> <urn:o> } }")
        for q in (single,merged,graph_variable,exists):expect_error(lambda:c.query(q),409,"stale_dataset")
        for q in (construct,describe):expect_error(lambda:c.query(q),400,"query_form")
    print("Textual dataset scope: exact FROM union and named views, blank identity, missing sources and catalog fences",reuse)


def scoped_constant_named_reads(binary, directory, reuse=False):
    """Eligible constant GRAPH reads open only their selected payload and pin."""
    from triplebit_http import Client, Table
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    db = directory / ("constant-named-cache" if reuse else "constant-named-scope")

    def cli(*args, input=None):
        return subprocess.check_output([binary, *args], input=input, timeout=20)

    def create(name):
        before = set(db.glob("graph-*.tb"))
        cli("dataset-update", db, "-", input=f"CREATE GRAPH <{name}>".encode())
        payload, = set(db.glob("graph-*.tb")) - before
        return payload

    @contextmanager
    def withhold(*paths):
        moved = []
        try:
            for path in paths:
                held = path.with_suffix(".held")
                path.rename(held)
                moved.append((path, held))
            yield
        finally:
            for path, held in reversed(moved):
                held.rename(path)

    cli("dataset-create", db)
    default_payload, = db.glob("graph-*.tb")
    target_payload = create("urn:target")
    second_payload = create("urn:second")
    noise_payload = create("urn:noise")
    create("urn:empty")
    cli("dataset-update", db, "-", input=b"""
      INSERT DATA { <urn:default> <urn:p> <urn:o> . <urn:default> <urn:key> <urn:a> . }
    """)
    previous_wal = set(db.glob("delta-*.txn"))
    cli("dataset-update", db, "-", input=b"INSERT DATA { GRAPH <urn:noise> { <urn:noise> <urn:p> <urn:o> } }")
    noise_wal, = set(db.glob("delta-*.txn")) - previous_wal
    previous_wal = set(db.glob("delta-*.txn"))
    cli("dataset-update", db, "-", input=b"""
      INSERT DATA { GRAPH <urn:target> {
        <urn:a> <urn:p> <urn:o> . <urn:b> <urn:p> <urn:o> .
        <urn:a> <urn:link> _:b . _:b <urn:value> "blank" .
      } }
    """)
    target_wal, = set(db.glob("delta-*.txn")) - previous_wal
    previous_wal = set(db.glob("delta-*.txn"))
    cli("dataset-update", db, "-", input=b"INSERT DATA { GRAPH <urn:second> { <urn:o> <urn:q> <urn:end> } }")
    second_wal, = set(db.glob("delta-*.txn")) - previous_wal
    cli("dataset-update", db, "-", input=b"""
      INSERT DATA { GRAPH <urn:target> { <urn:joint> <urn:link> _:shared }
                    GRAPH <urn:second> { _:shared <urn:second-value> "shared" } }
    """)
    head = (db / "HEAD").read_bytes()
    select = "SELECT ?o { GRAPH <urn:target> { ?s <urn:p> ?o } }"
    ask = "ASK { GRAPH <urn:target> { <urn:a> <urn:p> <urn:o> } }"
    blank = "SELECT ?b ?v { GRAPH <urn:target> { <urn:a> <urn:link> ?b . ?b <urn:value> ?v } }"
    empty = select.replace("urn:target", "urn:empty")
    missing = select.replace("urn:target", "urn:absent")
    empty_graph = "ASK { GRAPH <urn:empty> {} }"
    missing_graph = "ASK { GRAPH <urn:absent> {} }"
    joined = "SELECT ?end { GRAPH <urn:target> { ?s <urn:p> ?o } GRAPH <urn:second> { ?o <urn:q> ?end } }"
    default_join = "SELECT ?o { <urn:default> <urn:key> ?s . GRAPH <urn:target> { ?s <urn:p> ?o } }"
    repeated = "SELECT ?s { GRAPH <urn:target> { ?s <urn:p> ?o } GRAPH <urn:target> { ?s <urn:p> ?o } }"
    cross_blank = ('SELECT ?v { GRAPH <urn:target> { <urn:joint> <urn:link> ?b } '
                   'GRAPH <urn:second> { ?b <urn:second-value> ?v } }')
    missing_join = "ASK { GRAPH <urn:absent> { ?s <urn:p> ?o } GRAPH <urn:second> { ?o <urn:q> ?end } }"
    noise_join = "ASK { GRAPH <urn:target> { <urn:a> <urn:p> <urn:o> } GRAPH <urn:noise> { <urn:noise> <urn:p> <urn:o> } }"
    too_many = "ASK { " + " ".join(f"GRAPH <urn:absent:{i}> {{ ?s <urn:p> ?o }}" for i in range(17)) + " }"
    named_joins = (joined, repeated, cross_blank, missing_join)
    values_outer = "SELECT ?s { VALUES ?s { <urn:a> <urn:a> UNDEF } GRAPH <urn:target> { ?s <urn:p> <urn:o> } }"
    values_inner = "SELECT ?s { GRAPH <urn:target> { VALUES ?s { <urn:b> <urn:b> UNDEF } ?s <urn:p> <urn:o> } }"
    values_trailing = "SELECT ?s { GRAPH <urn:target> { ?s <urn:p> <urn:o> } } VALUES ?s { <urn:a> <urn:a> UNDEF }"
    values_join = "SELECT ?end { VALUES ?s { <urn:a> <urn:a> } GRAPH <urn:target> { ?s <urn:p> ?o } GRAPH <urn:second> { ?o <urn:q> ?end } }"
    values_ask = "ASK { VALUES ?s { <urn:a> } GRAPH <urn:target> { ?s <urn:p> <urn:o> } }"
    values_missing = values_outer.replace("urn:target", "urn:absent")
    values_empty = values_outer.replace("urn:target", "urn:empty")
    values_default = "SELECT ?o { VALUES ?s { <urn:a> <urn:a> } <urn:default> <urn:key> ?s . GRAPH <urn:target> { ?s <urn:p> ?o } }"
    named_values = (values_outer, values_inner, values_trailing, values_join, values_ask, values_missing, values_empty)
    filter_outer = "SELECT ?s { GRAPH <urn:target> { ?s <urn:p> <urn:o> } FILTER(sameTerm(?s, <urn:a>)) }"
    filter_inner = "SELECT ?s { GRAPH <urn:target> { ?s <urn:p> <urn:o> FILTER(sameTerm(<urn:b>, ?s)) } }"
    filter_join = ("SELECT ?end { GRAPH <urn:target> { ?s <urn:p> ?o } "
                   "GRAPH <urn:second> { ?o <urn:q> ?end } FILTER(sameTerm(?s, <urn:a>)) }")
    filter_values = ("SELECT ?s { VALUES ?s { <urn:a> <urn:a> UNDEF } "
                     "GRAPH <urn:target> { ?s <urn:p> <urn:o> FILTER(sameTerm(?s, <urn:a>)) } }")
    filter_empty = filter_outer.replace("urn:target", "urn:empty")
    filter_missing = filter_outer.replace("urn:target", "urn:absent")
    filter_default = ("SELECT ?o { <urn:default> <urn:key> ?s . "
                      "GRAPH <urn:target> { ?s <urn:p> ?o } FILTER(sameTerm(?s, <urn:a>)) }")
    named_filters = (filter_outer, filter_inner, filter_join, filter_values, filter_empty, filter_missing)
    count = "SELECT (COUNT(*) AS ?n) { GRAPH <urn:target> { ?s <urn:p> ?o } }"
    count_var = count.replace("COUNT(*)", "COUNT(?s)")
    count_distinct = count.replace("COUNT(*)", "COUNT(DISTINCT ?o)")
    count_distinct_star = count.replace("COUNT(*)", "COUNT(DISTINCT *)")
    count_join = joined.replace("SELECT ?end", "SELECT (COUNT(*) AS ?n)")
    count_default = default_join.replace("SELECT ?o", "SELECT (COUNT(*) AS ?n)")
    count_missing_join = missing_join.replace("ASK", "SELECT (COUNT(*) AS ?n)")
    count_empty = count.replace("urn:target", "urn:empty")
    count_missing = count.replace("urn:target", "urn:absent")
    grouped = ("SELECT ?o (COUNT(DISTINCT ?s) AS ?n) { GRAPH <urn:target> { ?s <urn:p> ?o } } "
               "GROUP BY ?o ORDER BY DESC(?n) ?o LIMIT 1")
    grouped_empty = grouped.replace("urn:target", "urn:empty")
    grouped_missing = grouped.replace("urn:target", "urn:absent")
    count_values_outer = "SELECT (COUNT(*) AS ?n) { VALUES ?s { <urn:a> } GRAPH <urn:target> { ?s <urn:p> ?o } }"
    count_filtered_values = "SELECT (COUNT(*) AS ?n) { VALUES ?s { <urn:a> } GRAPH <urn:target> { ?s <urn:p> ?o FILTER(sameTerm(?o,<urn:o>)) } }"
    counts = (count, count_var, count_distinct, count_distinct_star, count_join, count_missing_join,
              count_empty, count_missing, grouped, grouped_empty, grouped_missing, count_values_outer, count_filtered_values)
    def integer(n):
        return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>'
    fallback = (
        "SELECT ?g { GRAPH ?g { ?s <urn:p> <urn:o> } }",
        "ASK { GRAPH <urn:target> {} }",
        too_many,
        "ASK { GRAPH <urn:target> { <urn:a> <urn:p> <urn:o> } FILTER EXISTS { <urn:default> <urn:p> <urn:o> } }",
        "ASK { GRAPH <urn:target> { <urn:a> <urn:p> <urn:o> FILTER EXISTS { GRAPH <urn:noise> { <urn:noise> <urn:p> <urn:o> } } } }",
        "SELECT (SUM(?s + 1) AS ?n) { GRAPH <urn:target> { ?s <urn:p> <urn:o> } }",
        "SELECT (COUNT(IF(BOUND(?s), ?s, ?o)) AS ?n) "
        "{ GRAPH <urn:target> { ?s <urn:p> ?o } }",
        "SELECT (COUNT(*) + 1 AS ?n) { GRAPH <urn:target> { ?s <urn:p> ?o } }",
        "SELECT (COUNT(*) AS ?n) { GRAPH <urn:target> { ?s <urn:p> ?o } "
        "FILTER EXISTS { GRAPH <urn:noise> { ?x <urn:p> ?v } } }",
        count + " HAVING (COUNT(*) > 1)",
        count + " ORDER BY STR(?n)",
        count + " GROUP BY STR(?o)",
        "ASK { GRAPH <urn:target> { <urn:a> <urn:p>/<urn:p> ?x FILTER(BOUND(?x)) } }",
        "ASK { GRAPH <urn:target> { <urn:a> <urn:p> <urn:o> OPTIONAL { ?s <urn:p> ?o OPTIONAL { ?s <urn:q> ?x } } } }",
        "ASK { VALUES ?g { <urn:target> } GRAPH ?g { <urn:a> <urn:p> <urn:o> } }",
        "ASK { GRAPH <urn:target> { VALUES ?s { <urn:a> } } }",
        "SELECT (COUNT(*) AS ?n) { VALUES ?s { <urn:a> } GRAPH <urn:target> { ?s <urn:p> ?o FILTER(sameTerm(?o,?s)) } }",
        "ASK { GRAPH <urn:target> { ?s <urn:p> ?o } FILTER(sameTerm(?missing, <urn:a>)) }",
        'ASK { GRAPH <urn:target> { ?s <urn:p> ?o FILTER(sameTerm(?o, "literal")) } }',
        "ASK { GRAPH <urn:target> { ?s <urn:p> ?o } FILTER(sameTerm(?s, <urn:a>) && BOUND(?o)) }",
        "SELECT (COUNT(*) AS ?n) { GRAPH <urn:target> { ?s <urn:p> ?o FILTER(sameTerm(?s, <urn:a>) && BOUND(?o)) } }",
    )
    options = dict(dataset=True, dataset_disk_reads=True, workers=1)
    with serving(binary, db, False, **options) as url:
        standard = Client(url)
        base = {query: standard.query(query) for query in (select, ask, blank, empty, missing, empty_graph, missing_graph,
                   *named_joins, default_join, noise_join, *named_values, values_default, *named_filters, filter_default, *counts, count_default, *fallback)}
        assert base[select] == Table(("o",), (("<urn:o>",),) * 2)
        assert base[ask] is True and base[empty].rows == base[missing].rows == ()
        assert base[empty_graph] is True and base[missing_graph] is False
        assert len(base[blank].rows) == 1 and base[blank].rows[0][0].startswith("_:")
        assert base[joined] == Table(("end",), (("<urn:end>",),) * 2)
        assert base[default_join] == Table(("o",), (("<urn:o>",),))
        assert sorted(base[repeated].rows) == [("<urn:a>",), ("<urn:b>",)]
        assert base[cross_blank].rows == (('"shared"',),)
        assert base[missing_join] is False and base[noise_join] is True
        assert sorted(base[values_outer].rows) == [("<urn:a>",)] * 3 + [("<urn:b>",)]
        assert sorted(base[values_inner].rows) == [("<urn:a>",)] + [("<urn:b>",)] * 3
        assert sorted(base[values_trailing].rows) == sorted(base[values_outer].rows)
        assert base[values_join].rows == (("<urn:end>",),) * 2
        assert base[values_ask] is True and base[values_empty].rows == base[values_missing].rows == ()
        assert base[values_default].rows == (("<urn:o>",),) * 2
        assert base[filter_outer].rows == (("<urn:a>",),)
        assert base[filter_inner].rows == (("<urn:b>",),)
        assert base[filter_join].rows == (("<urn:end>",),)
        assert base[filter_values].rows == (("<urn:a>",),) * 3
        assert base[filter_empty].rows == base[filter_missing].rows == ()
        assert base[filter_default].rows == (("<urn:o>",),)
        for q, n in ((count, 2), (count_var, 2), (count_distinct, 1), (count_distinct_star, 2),
                     (count_join, 2), (count_default, 1), (count_empty, 0), (count_missing, 0),
                     (count_missing_join, 0), (count_filtered_values, 1)):
            assert base[q] == Table(("n",), ((integer(n),),)), (q, base[q])
        assert base[grouped] == Table(("o", "n"), (("<urn:o>", integer(2)),))
        assert base[grouped_empty].rows == base[grouped_missing].rows == ()
        with withhold(noise_payload):
            expect_error(lambda: standard.query(select), 500, "engine_error")

    for opts in (dict(dataset=False, dataset_disk_reads=True), dict(dataset=True, dataset_disk_reads=False)):
        try:
            with Endpoint(binary, db, dataset_scope_named_reads=True, **opts):
                raise AssertionError("invalid named scoping mode started")
        except ValueError as error:
            assert "named graph read scoping requires managed disk reads" in str(error)
    if reuse:
        try:
            with Endpoint(binary, db, dataset_reuse_named_reads=True, **options):
                raise AssertionError("named reuse started without scoping")
        except ValueError as error:
            assert "named read reuse requires" in str(error)
    restricted = AuthPolicy(3, ())
    try:
        with Endpoint(binary, db, dataset_scope_named_reads=True,
                      dataset=True, dataset_disk_reads=True, auth_policy=restricted):
            raise AssertionError("restricted named scoping mode started")
    except ValueError as error:
        assert "without graph-scoped credentials" in str(error)

    def same(left, right):
        if isinstance(left, Table):
            assert left.columns == right.columns and sorted(left.rows) == sorted(right.rows), (left, right)
        else:
            assert left == right, (left, right)

    with serving(binary, db, True, dataset_scope_named_reads=True, dataset_reuse_named_reads=reuse,
                 dataset_scope_default_reads=True, **options) as url:
        client = Client(url)
        for query, result in base.items():
            same(client.query(query), result)
        assert client.query(joined, named_graph_uris=["urn:target"]).rows == ()
        if reuse:
            same(client.query(select), base[select])
            same(client.query(select), base[select])
            # External catalog change that does not alter the selected graph.
            cli("dataset-update", db, "-", input=b"INSERT DATA { GRAPH <urn:noise> { <urn:unrelated> <urn:unrelated-p> <urn:o> } }")
            head = (db / "HEAD").read_bytes()
            same(client.query(select), base[select])
            with withhold(target_wal):
                expect_error(lambda: client.query(select), 500, "engine_error")
            same(client.query(select), base[select])
            original = target_wal.read_bytes()
            try:
                target_wal.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
                expect_error(lambda: client.query(select), 500, "engine_error")
            finally:
                target_wal.write_bytes(original)
            same(client.query(select), base[select])
        with withhold(noise_payload, noise_wal):
            for q in (*named_joins, default_join, *named_values, values_default, *named_filters, filter_default, *counts, count_default):
                same(client.query(q), base[q])
            expect_error(lambda: client.query(noise_join), 500, "engine_error")
        with withhold(default_payload, noise_payload, noise_wal):
            for q in (select, ask, blank, empty, missing, *named_joins, *named_values, *named_filters, *counts):
                same(client.query(q), base[q])
            assert client.query(ask, named_graph_uris=["urn:target"]) is True
            expect_error(lambda: client.query(ask, named_graph_uris=["urn:noise"]), 500, "engine_error")
            for q in fallback:
                expect_error(lambda: client.query(q), 500, "engine_error")
            expect_error(lambda: client.query("ASK { <urn:default> <urn:p> <urn:o> }"), 500, "engine_error")
            expect_error(lambda: client.query(default_join), 500, "engine_error")
            expect_error(lambda: client.query(values_default), 500, "engine_error")
            expect_error(lambda: client.query(filter_default), 500, "engine_error")
            expect_error(lambda: client.query(count_default), 500, "engine_error")
            try:
                with urlopen(url + "/v1/ready", timeout=5):
                    raise AssertionError("named-scoped reads must not weaken readiness")
            except HTTPError as error:
                with error:
                    assert error.code == 503 and json.load(error)["reason"] == "metadata_unavailable"
        for part in (target_payload, target_wal):
            with withhold(part):
                expect_error(lambda: client.query(select), 500, "engine_error")
                expect_error(lambda: client.query(joined), 500, "engine_error")
                expect_error(lambda: client.query(count), 500, "engine_error")
                expect_error(lambda: client.query(values_inner), 500, "engine_error")
                expect_error(lambda: client.query(filter_inner), 500, "engine_error")
                assert client.query(missing).rows == ()
        for part in (second_payload, second_wal):
            with withhold(part):
                expect_error(lambda: client.query(joined), 500, "engine_error")
                expect_error(lambda: client.query(missing_join), 500, "engine_error")
                expect_error(lambda: client.query(count_join), 500, "engine_error")
                expect_error(lambda: client.query(values_join), 500, "engine_error")
                expect_error(lambda: client.query(filter_join), 500, "engine_error")
                expect_error(lambda: client.query(count_missing_join), 500, "engine_error")
                same(client.query(select), base[select])
        assert (db / "HEAD").read_bytes() == head
        cli("dataset-update", db, "-", input=b"INSERT DATA { GRAPH <urn:target> { <urn:new> <urn:p> <urn:o> } }")
        assert client.query(select).rows == (("<urn:o>",),) * 3
        assert client.query(joined).rows == (("<urn:end>",),) * 3
        cli("dataset-update", db, "-", input=b"DROP GRAPH <urn:second>")
        assert client.query(joined).rows == ()
        cli("dataset-update", db, "-", input=b"INSERT DATA { GRAPH <urn:second> { <urn:o> <urn:q> <urn:end> } }")
        assert client.query(joined).rows == (("<urn:end>",),) * 3

    fixed = json.loads(cli("dataset-list", db, "--json"))["version"]
    with serving(binary, db, False, dataset_scope_named_reads=True, dataset_reuse_named_reads=reuse, fixed_catalog_version=fixed,
                 fixed_catalog_readiness=True, **options) as url:
        client = Client(url)
        assert client.query(select).rows == (("<urn:o>",),) * 3
        with withhold(noise_payload):
            assert client.query(ask)
            assert client.query(joined).rows == (("<urn:end>",),) * 3
            assert client.query(default_join).rows == (("<urn:o>",),)
            assert client.query(values_default).rows == (("<urn:o>",),) * 2
            assert client.query(values_ask) is True
            assert client.query(filter_inner).rows == (("<urn:b>",),)
            assert client.query(filter_default).rows == (("<urn:o>",),)
            assert client.query(missing).rows == ()
            assert client.query(count).rows == ((integer(3),),)
            expect_error(lambda: client.query("ASK { <urn:default> <urn:p> <urn:o> }"), 500, "engine_error")
            expect_error(lambda: client.query(fallback[0]), 500, "engine_error")
            assert not client.dataset_readiness().ready
        cli("dataset-update", db, "-", input=b"INSERT DATA { GRAPH <urn:noise> { <urn:new> <urn:p> <urn:o> } }")
        for q in (select, ask, missing, joined, default_join, values_ask, values_join, filter_outer, filter_join, count, grouped, fallback[0]):
            expect_error(lambda: client.query(q), 409, "stale_dataset")
    print("Constant named graph disk scoping preserves JOINs, bags, shared blanks, missing graphs, fallback, pin and readiness")


def managed_dataset(binary, directory):
    from triplebit_http import Client, Table
    dataset = directory / "dataset"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    request = """INSERT DATA {
      <urn:root> <urn:left> <urn:a> .
      GRAPH <urn:one> { <urn:a> <urn:p> <urn:b> }
      GRAPH <urn:two> { <urn:b> <urn:q> <urn:c> }
    }"""
    subprocess.run([binary, "dataset-update", dataset, "-"], input=request.encode(), check=True)
    with serving(binary, dataset, True, dataset=True) as url:
        client = Client(url)
        query = """SELECT ?end WHERE {
          <urn:root> <urn:left> ?a .
          GRAPH <urn:one> { ?a <urn:p> ?b }
          GRAPH <urn:two> { ?b <urn:q> ?end }
        }"""
        assert client.query(query) == Table(("end",), (("<urn:c>",),))
        client.update("CLEAR GRAPH <urn:two>; INSERT DATA { GRAPH <urn:two> { <urn:b> <urn:q> <urn:d> } }")
        assert client.query(query) == Table(("end",), (("<urn:d>",),))
    with serving(binary, dataset, False, dataset=True) as url:
        assert Client(url).query("ASK { GRAPH <urn:one> { <urn:a> <urn:p> <urn:b> } }")
        expect_error(lambda: Client(url).update("CLEAR ALL"), 403, "read_only")

    with serving(binary, dataset, True, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        assert client.query(query) == Table(("end",), (("<urn:d>",),))
        client.update("CLEAR GRAPH <urn:two>; INSERT DATA { GRAPH <urn:two> { <urn:b> <urn:q> <urn:e> } }")
        assert client.query(query) == Table(("end",), (("<urn:e>",),))
        subprocess.run([binary, "dataset-checkpoint", dataset], check=True)
        subprocess.run([binary, "dataset-vacuum", dataset], check=True)
        assert client.query(query) == Table(("end",), (("<urn:e>",),))


def standalone_writer_isolation(binary, directory):
    from triplebit_http import Client
    from triplebit_http.server import Endpoint, Handler

    db = directory / "standalone-writer-isolation.tb"
    subprocess.run([binary, "build", "-", db],
                   input=b"<urn:seed> <urn:marker> <urn:done> .", check=True)
    executing, admitted, release = Event(), Event(), Event()
    refused, finish_response = Event(), Event()

    class DelayedBusyResponse(Handler):
        def problem(self, err, **options):
            super().problem(err, **options)
            if err.code == "busy" and self.headers.get_content_type() == "application/x-www-form-urlencoded":
                refused.set()
                assert finish_response.wait(10), "refused form response was not released"

    class HeldWriter(Endpoint):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.RequestHandlerClass = DelayedBusyResponse


        def execute(self, update, body, output, query_id=None):
            if update and body.startswith(b"# queued"):
                admitted.set()
            return super().execute(update, body, output, query_id)

        def _execute(self, update, body, output, control):
            if update and body.startswith(b"# held"):
                executing.set()
                assert release.wait(10), "held update was never released"
            return super()._execute(update, body, output, control)

    def update(i):
        return f"INSERT DATA {{ <urn:edit:{i}> <urn:marker> <urn:done> }}"

    def snapshot(client):
        return {row[0] for row in client.query("SELECT ?s { ?s <urn:marker> <urn:done> }").rows}

    with serving(binary, db, True, HeldWriter, workers=2, queue_size=1) as url:
        client = Client(url, timeout=10)
        with ThreadPoolExecutor(max_workers=2) as callers:
            first = callers.submit(client.update, "# held\n" + update(0))
            try:
                assert executing.wait(4), "writer did not enter"
                second = callers.submit(client.update, "# queued\n" + update(1))
                assert admitted.wait(4), "second write did not reach the executor"
                for body, media in (
                    (update(2), "application/sparql-update"),
                    (urlencode({"update": update(3)}), "application/x-www-form-urlencoded"),
                ):
                    request = Request(url + "/v1/sparql", data=body.encode(), headers={"Content-Type": media})
                    try:
                        with urlopen(request, timeout=2):
                            raise AssertionError("write exceeded standalone admission limit")
                    except HTTPError as error:
                        with error:
                            assert (error.code, error.headers["Retry-After"], json.load(error)["code"]) == (
                                503, "1", "busy")
                assert refused.wait(4), "refused form response did not reach the socket"
                # Keep the refused form handler suspended after sending its
                # error. It must not consume the remaining read slot.
                # The two admitted writes must still be stalled.
                assert snapshot(Client(url, timeout=3)) == {"<urn:seed>"}
                assert not first.done() and not second.done()
            finally:
                finish_response.set()
                release.set()
            first.result(timeout=5)
            second.result(timeout=5)
        assert snapshot(client) == {"<urn:seed>", "<urn:edit:0>", "<urn:edit:1>"}
        with urlopen(url + "/v1/metrics", timeout=5) as response:
            assert b"triplebit_rejected_connections_total 2\n" in response.read()
        client.update(update(2))
    subprocess.run([binary, "checkpoint", db], check=True)
    subprocess.run([binary, "verify", db], check=True)
    with serving(binary, db, False) as url:
        assert snapshot(Client(url)) == {"<urn:seed>", "<urn:edit:0>", "<urn:edit:1>", "<urn:edit:2>"}
    print("Standalone HTTP keeps a reader slot while its write queue is full; only acknowledged edits reopen")



def managed_writer_isolation(binary, directory):
    from triplebit_http import Client
    from triplebit_http.server import Endpoint

    dataset = directory / "managed-writer-isolation"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"],
                   input=b"CREATE GRAPH <urn:other>", check=True)
    started, waiting, release = Event(), Event(), Event()

    class HeldWriter(Endpoint):
        def execute(self, update, body, output, query_id=None):
            if update and body.startswith(b"# queued"):
                waiting.set()
            return super().execute(update, body, output, query_id)

        def _execute(self, update, body, output, control):
            if update and body.startswith(b"# held"):
                started.set()
                assert release.wait(10), "writer was never released"
            return super()._execute(update, body, output, control)

    def update(i):
        return (f"INSERT DATA {{ <urn:edit:{i}> <urn:marker> <urn:done> . "
                f"GRAPH <urn:other> {{ <urn:edit:{i}> <urn:marker> <urn:done> }} }}")

    def snapshot(client):
        query = ("SELECT ?s ?a ?b { { ?s <urn:marker> ?a } UNION "
                 "{ GRAPH <urn:other> { ?s <urn:marker> ?b } } }")
        rows = client.query(query).rows
        default = {subject for subject, a, b in rows if a is not None}
        named = {subject for subject, a, b in rows if b is not None}
        assert len(rows) == len(default) + len(named) and default == named, rows
        return default

    with serving(binary, dataset, True, HeldWriter, dataset=True, workers=2, queue_size=1) as url:
        client = Client(url)
        with ThreadPoolExecutor(max_workers=2) as callers:
            first = callers.submit(client.update, "# held\n" + update(0))
            try:
                assert started.wait(5), "writer did not enter"
                second = callers.submit(client.update, "# queued\n" + update(1))
                assert waiting.wait(5), "second writer was not admitted"
                for target, body, media, method in (
                    ("/v1/sparql", update(2), "application/sparql-update", "POST"),
                    ("/v1/sparql", urlencode({"update": update(2)}), "application/x-www-form-urlencoded", "POST"),
                    ("/v1/data?graph=urn%3Aother", None, "text/plain", "DELETE"),
                ):
                    request = Request(url + target, data=body.encode() if body else None,
                                      headers={"Content-Type": media}, method=method)
                    try:
                        with urlopen(request, timeout=5):
                            raise AssertionError("a write exceeded the managed queue limit")
                    except HTTPError as error:
                        with error:
                            assert (error.code, error.headers["Retry-After"], json.load(error)["code"]) == (
                                503, "1", "busy")
                assert snapshot(client) == set(), "reader did not make progress while both writer slots were occupied"
                assert not first.done() and not second.done(), "neither paused writer should have completed"
            finally:
                release.set()
            first.result(timeout=5)
            second.result(timeout=5)
        assert snapshot(client) == {"<urn:edit:0>", "<urn:edit:1>"}
        with urlopen(url + "/v1/metrics", timeout=5) as response:
            assert b"triplebit_rejected_connections_total 3\n" in response.read()

    with serving(binary, dataset, True, dataset=True, workers=4, queue_size=2) as url:
        client = Client(url)
        gate = Event()

        def write_series(ids):
            assert gate.wait(5)
            retries = 0
            for i in ids:
                _, busy = with_busy_retry(lambda: client.update(update(i)))
                retries += busy
            return retries

        def read_series():
            assert gate.wait(5)
            previous = set()
            retries = 0
            for _ in range(24):
                latest, busy = with_busy_retry(lambda: snapshot(client))
                retries += busy
                assert previous <= latest, "a resident reader regressed to an older commit"
                previous = latest
            return retries

        with ThreadPoolExecutor(max_workers=4) as callers:
            jobs = [callers.submit(write_series, range(2, 42, 2)), callers.submit(write_series, range(3, 42, 2)),
                    callers.submit(read_series), callers.submit(read_series)]
            gate.set()
            retries = [job.result(timeout=30) for job in jobs]

    expected = {f"<urn:edit:{i}>" for i in range(42)}
    subprocess.run([binary, "dataset-verify", dataset], check=True)
    with serving(binary, dataset, False, dataset=True) as url:
        assert snapshot(Client(url)) == expected, "reopened service lost or duplicated a committed row"
    print(f"Managed HTTP writers are bounded; readers progress and reopen sees all atomic writes "
          f"(busy retries: {sum(retries[:2])} write, {sum(retries[2:])} read)")


def managed_exploration(binary, directory):
    from unittest.mock import patch
    from triplebit_http.server import Endpoint

    dataset = directory / "managed-exploration"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    default_payload, = dataset.glob("graph-*.tb")
    subprocess.run([binary, "dataset-update", dataset, "-"], check=True, input=b"""
        CREATE GRAPH <urn:empty>;
        INSERT DATA {
            <urn:a> <urn:label> "alpha"@en .
            GRAPH <urn:one> { <urn:a> <urn:p> _:x . }
            GRAPH <urn:two> { _:x <urn:p> <urn:goal> . <urn:goal> <urn:p> <urn:a> }
        }""")
    previous_payloads = set(dataset.glob("graph-*.tb"))
    subprocess.run([binary, "dataset-update", dataset, "-"], check=True,
                   input=b"CREATE GRAPH <urn:unrelated>")
    unrelated_payload, = set(dataset.glob("graph-*.tb")) - previous_payloads
    previous_wal = set(dataset.glob("delta-*.txn"))
    subprocess.run([binary, "dataset-update", dataset, "-"], check=True,
                   input=b"INSERT DATA { GRAPH <urn:unrelated> { <urn:x> <urn:p> <urn:y> } }")
    unrelated_wal, = set(dataset.glob("delta-*.txn")) - previous_wal

    class InspectableEndpoint(Endpoint):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.__class__.current = self

    def request(url, path, status=200, code=None, query="", **kwargs):
        try:
            res = urlopen(Request(url + path + ("?" + query if query else ""), **kwargs), timeout=4)
        except HTTPError as err:
            res = err
        with res:
            assert res.status == status, (path, query, res.status, res.read())
            result = json.load(res)
            if code:
                assert result["code"] == code and "edges" not in result, result
            if status == 200 or code in ("stale_dataset", "graph_not_found"):
                assert res.headers["Cache-Control"] == "no-store"
            return result

    def neighbors(url, node, **params):
        return request(url, "/v1/neighbors", query=urlencode({"node": node, **params}))

    def shortest(url, source, target, **params):
        return request(url, "/v1/shortest-path", query=urlencode({"source": source, "target": target, **params}))

    def neighborhood(url, node, **params):
        return request(url, "/v1/neighborhood", query=urlencode({"node": node, **params}))

    with serving(binary, dataset, False, endpoint=InspectableEndpoint, dataset=True, workers=1, queue_size=2) as url:
        page = urlopen(url + "/workbench")
        with page:
            assert page.headers.get_content_type() == "text/html"
            assert page.headers["Cache-Control"] == "no-store"
            assert "connect-src 'self'" in page.headers["Content-Security-Policy"]
            assert page.headers["X-Content-Type-Options"] == "nosniff"
            assert b'id="edge-table"' in page.read()
        for asset, media, marker in (("style.css", "text/css", b".fields"),
                                     ("explore.js", "text/javascript", b"stale_dataset")):
            with urlopen(url + "/workbench/" + asset) as res:
                assert res.headers.get_content_type() == media
                assert marker in res.read()
        request(url, "/workbench", 403, "origin", headers={"Origin": "http://not-local.invalid"})
        request(url, "/workbench/missing", 404, "not_found")
        plan_body = b"SELECT ?o WHERE { <urn:a> <urn:label> ?o }"
        media = {"Content-Type": "application/sparql-query"}
        with urlopen(Request(url + "/v1/explain", data=plan_body, headers=media), timeout=4) as plan:
            assert plan.headers.get_content_type() == "text/plain" and plan.headers["Cache-Control"] == "no-store"
            explanation = plan.read()
            assert b"query_executed=false" in explanation and b"strategy=" in explanation
            assert b"<urn:label>" in explanation and b"alpha" not in explanation
        with urlopen(Request(url + "/v1/sparql", data=plan_body, headers=media), timeout=4) as result:
            assert b"alpha" in result.read()
        initial_head = (dataset / "HEAD").read_bytes()
        request(url, "/v1/explain", 400, "invalid_sparql", data=b"INSERT DATA { <urn:x> <urn:p> <urn:y> }", headers=media)
        request(url, "/v1/explain", 400, "invalid_sparql", data=b"SELECT nonsense", headers=media)
        request(url, "/v1/explain", 400, "encoding", data=b"\xff", headers=media)
        request(url, "/v1/explain", 415, "content_type", data=plan_body, headers={"Content-Type": "application/sparql-update"})
        request(url, "/v1/explain", 403, "origin", data=plan_body, headers={**media, "Origin": "http://not-local.invalid"})
        request(url, "/v1/explain", 404, "not_found")
        assert (dataset / "HEAD").read_bytes() == initial_head

        default = neighbors(url, "urn:a")
        assert default["edges"] == [{"graph": None, "subject": "<urn:a>", "predicate": "<urn:label>",
                                    "object": '"alpha"@en', "neighbor": '"alpha"@en', "direction": "out"}]
        token = default["version"]
        assert neighbors(url, "<urn:a>", graph="urn:empty", version=token)["edges"] == []
        seed = neighbors(url, "<urn:a>", graph="urn:one", predicate="<urn:p>", version=token)
        blank = seed["edges"][0]["neighbor"]
        assert blank.startswith("_:") and seed["version"] == token
        reached = shortest(url, blank, "urn:goal", graph="urn:two", version=token)
        assert reached["status"] == "found" and reached["version"] == token
        assert reached["edges"][0]["subject"] == blank
        assert neighbors(url, "urn:x", graph="urn:unrelated", version=token)["edges"]

        # Leave the committed catalog untouched, but make unrelated files
        # unavailable. Only an accidentally opened graph could notice them.
        held_wal = unrelated_wal.with_suffix(".held")
        held_payload = unrelated_payload.with_suffix(".held")
        unrelated_wal.rename(held_wal)
        try:
            request(url, "/v1/neighbors", 500, "engine_error", "node=urn:x&graph=urn:unrelated")
            unrelated_payload.rename(held_payload)
            try:
                assert neighbors(url, "urn:a", version=token) == default
                assert neighbors(url, "<urn:a>", graph="urn:one", predicate="<urn:p>", version=token) == seed
                assert shortest(url, blank, "urn:goal", graph="urn:two", version=token) == reached
                request(url, "/v1/neighbors", 500, "engine_error", "node=urn:a&scope=all")
            finally:
                held_payload.rename(unrelated_payload)
        finally:
            held_wal.rename(unrelated_wal)
        held_default = default_payload.with_suffix(".held")
        default_payload.rename(held_default)
        try:
            assert shortest(url, blank, "urn:goal", graph="urn:two", version=token) == reached
            request(url, "/v1/neighbors", 500, "engine_error", "node=urn:a")
        finally:
            held_default.rename(default_payload)
        print("Versioned single-graph exploration skips unrelated payload and WAL")

        path = shortest(url, "urn:a", "urn:goal", scope="all", predicate="urn:p", direction="out", version=token)
        assert path["status"] == "found" and [e["graph"] for e in path["edges"]] == ["<urn:one>", "<urn:two>"]
        reverse = shortest(url, "urn:goal", "urn:a", scope="all", predicate="urn:p", direction="in")
        assert reverse["status"] == "found" and [e["graph"] for e in reverse["edges"]] == ["<urn:two>", "<urn:one>"]
        assert all(e["direction"] == "in" for e in reverse["edges"])
        assert shortest(url, "urn:a", "urn:goal")["status"] == "unreachable"
        discovery = neighborhood(url, "urn:a", scope="all", predicate="urn:p", max_hops=2, version=token)
        assert discovery["version"] == token and discovery["root"] == "<urn:a>"
        assert not discovery["truncated"] and discovery["examined_edges"] == 2
        assert [(edge["hop"], edge["neighbor"], edge["graph"]) for edge in discovery["edges"]] == [
            (1, blank, "<urn:one>"), (2, "<urn:goal>", "<urn:two>")]
        assert neighborhood(url, "urn:a", scope="all", predicate="urn:p", version=token) == {**discovery, "examined_edges": 3}
        hopped = neighborhood(url, blank, scope="all", predicate="urn:p", max_hops=2, version=token)
        assert [(e["hop"], e["neighbor"]) for e in hopped["edges"]] == [(1, "<urn:goal>"), (2, "<urn:a>")]
        from triplebit_http import Client, NeighborhoodEdge, NeighborhoodResult
        client = Client(url)
        first = client.neighborhood("urn:a", all_graphs=True, predicates=("<urn:p>", "urn:label"),
                                    max_hops=2, version=token, query_id="sdk-neighborhood")
        assert isinstance(first, NeighborhoodResult) and first.version == token and first.root == "<urn:a>"
        assert all(isinstance(edge, NeighborhoodEdge) for edge in first.edges)
        assert {e.neighbor: e.hop for e in first.edges} == {blank: 1, '"alpha"@en': 1, "<urn:goal>": 2}
        p_only = client.neighborhood("urn:a", graph="urn:one", predicates=("urn:p",), max_hops=2)
        assert [(edge.graph, edge.neighbor) for edge in p_only.edges] == [("<urn:one>", blank)]
        incoming = client.neighborhood("urn:goal", all_graphs=True, predicates=("urn:p",),
                                       direction="in", max_hops=2, version=token)
        assert [(e.neighbor, e.hop) for e in incoming.edges] == [(blank, 1), ("<urn:a>", 2)]
        next_read = client.neighborhood(blank, graph="urn:two", version=first.version, max_hops=1)
        assert next_read.edges[0].subject == blank and next_read.edges[0].neighbor == "<urn:goal>"
        assert client.neighborhood("urn:a", graph="urn:empty").edges == ()
        assert client.neighborhood("urn:a", all_graphs=True, max_edges=1).truncated
        clipped = neighborhood(url, "urn:a", scope="all", predicate="urn:p", max_hops=2, max_edges=1)
        assert clipped["truncated"] and clipped["examined_edges"] == len(clipped["edges"]) == 1
        assert neighborhood(url, "urn:a", graph="urn:empty")["edges"] == []
        for bad in ("max_hops=0", "max_hops=65", "max_hops=2&max_hops=3", "max_edges=1001"):
            request(url, "/v1/neighborhood", 400, "exploration_parameters", "node=urn:a&" + bad)
        request(url, "/v1/neighborhood", 400, "exploration_parameters", urlencode({"node": blank}))
        request(url, "/v1/neighborhood", 404, "graph_not_found", "node=urn:a&graph=urn:unknown")
        request(url, "/v1/neighborhood", 403, "origin", "node=urn:a", headers={"Origin": "http://not-local.invalid"})
        request(url, "/v1/neighborhood", 404, "not_found", "node=urn:a", method="POST")
        assert shortest(url, "urn:a", "urn:goal", scope="all", predicate="urn:p", max_hops=1)["status"] == "hop_limit"
        assert shortest(url, "urn:a", "urn:goal", scope="all", predicate="urn:p", max_edges=1)["status"] == "edge_limit"
        assert neighbors(url, "urn:a", scope="all", direction="both", max_edges=1)["truncated"] is True
        for query in ("node=urn:a&node=urn:b", "node=%FF", "node=urn:a&version=invalid", "node=urn:a&max_edges=1001",
                      "node=urn:a&scope=all&graph=urn:one", "node=urn:a&max_hops=2", "node=relative",
                      "node=urn:a&predicate=%", urlencode({"node": blank})):
            request(url, "/v1/neighbors", 400, "exploration_parameters", query)
        request(url, "/v1/neighbors", 404, "graph_not_found", "node=urn:a&graph=urn:unknown")
        request(url, "/v1/neighbors", 403, "origin", "node=urn:a", headers={"Origin": "http://not-local.invalid"})
        request(url, "/v1/neighbors", 404, "not_found", "node=urn:a", method="POST")
        with patch("triplebit_http.server.EXPLORATION_MAX_BYTES", 64):
            request(url, "/v1/neighbors", 413, "result_too_large", "node=urn:a")
            request(url, "/v1/neighborhood", 413, "result_too_large", "node=urn:a&scope=all")
        endpoint = InspectableEndpoint.current
        for _ in range(3):
            assert endpoint.admission.acquire(timeout=2)
        try:
            request(url, "/v1/neighbors", 503, "busy", "node=urn:a")
        finally:
            for _ in range(3):
                endpoint.admission.release()
        subprocess.run([binary, "dataset-update", dataset, "-"], check=True,
                       input=b"INSERT DATA { GRAPH <urn:unrelated> { <urn:x> <urn:p> <urn:new> } }")
        request(url, "/v1/neighbors", 409, "stale_dataset",
                urlencode({"node": "urn:a", "graph": "urn:one", "version": token}))
        params = urlencode({"source": blank, "target": "urn:goal", "scope": "all", "version": token})
        request(url, "/v1/shortest-path", 409, "stale_dataset", params)
        request(url, "/v1/neighborhood", 409, "stale_dataset",
                urlencode({"node": blank, "scope": "all", "version": token}))
        expect_error(lambda: client.neighborhood(blank, all_graphs=True, version=first.version),
                     409, "stale_dataset")
        print("Managed neighborhood HTTP enforces shared scan, output and version bounds")
        print("Python SDK returns versioned neighborhood witnesses and rejects stale continuation")
        after = neighbors(url, "urn:a")
        assert after["version"] != token
        # The catalog immediately before backup (not the already-stale
        # pre-update catalog) must also be rejected by the restored service.
        before_restore = urlencode({"node": "urn:a", "version": after["version"]})
        request(url, "/v1/neighbors", query=before_restore)

    backup, restored = directory / "explore-backup", directory / "explore-restored"
    subprocess.run([binary, "dataset-backup", dataset, backup], check=True)
    subprocess.run([binary, "dataset-restore", backup, restored], check=True)
    with serving(binary, restored, False, dataset=True, timeout_ms=50) as url:
        with (restored / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            request(url, "/v1/neighbors", 504, "timeout", "node=urn:a")
            request(url, "/v1/neighborhood", 504, "timeout", "node=urn:a")
            request(url, "/v1/explain", 504, "timeout", data=plan_body, headers=media)
    with serving(binary, restored, False, dataset=True) as url:
        request(url, "/v1/neighbors", 409, "stale_dataset", before_restore)
        assert neighbors(url, "urn:a")["edges"] == after["edges"]
    snapshot = directory / "no-http-exploration.tb"
    subprocess.run([binary, "build", "-", snapshot], check=True, input=b"<urn:a> <urn:p> <urn:b> .\n")
    with serving(binary, snapshot, False) as url:
        request(url, "/v1/neighbors", 404, "not_found", "node=urn:a")
        request(url, "/v1/neighborhood", 404, "not_found", "node=urn:a")
        request(url, "/workbench", 404, "not_found")
        request(url, "/v1/explain", 404, "not_found", data=plan_body, headers=media)
    print("Managed HTTP traversal preserves RDF edges, graph scope, limits and committed versions")


def managed_evidence(binary, directory):
    """Drive the real versioned CLI over HTTP with no client-controlled files."""
    from triplebit_http import Client, EvidenceEdge, EvidencePath, EvidenceResult, EvidenceSource
    from dataclasses import FrozenInstanceError
    from http.client import HTTPConnection
    from urllib.parse import urlsplit
    from triplebit_http.server import EVIDENCE_MAX_RESULT_BYTES, EVIDENCE_REQUEST_BYTES, Endpoint
    import shlex

    db = directory / "managed-evidence"
    subprocess.run([binary, "dataset-create", db], check=True)

    def update(text):
        subprocess.run([binary, "dataset-update", db, "-"], input=text.encode(), check=True)

    rdf_json = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON>"
    update(f'''PREFIX e: <urn:triplebit:evidence:>
      INSERT DATA {{
        GRAPH <urn:public> {{
          <urn:hit> <urn:label> "bearing" ; <urn:embedding> "[0.8,0.6]"^^{rdf_json} ;
             <urn:eligible> <urn:yes> ; <urn:related> <urn:edge> ;
             e:representation <urn:rep> ; e:start 1 ; e:end 3 .
          <urn:decoy> <urn:label> "bearing bearing" ; <urn:embedding> "[1,0]"^^{rdf_json} .
          <urn:rep> e:document <urn:doc> ; e:revision "one" ; e:content "😀泵轴旧" .
          <urn:edge> <urn:related> <urn:child>, <urn:hit> .
        }}
        GRAPH <urn:other> {{
          <urn:hit> <urn:label> "bearing" ; <urn:embedding> "[1,0]"^^{rdf_json} ;
             e:representation <urn:rep> ; e:start 1 ; e:end 3 .
          <urn:rep> e:document <urn:other-doc> ; e:revision "private" ; e:content "😀不应展示" .
        }}
      }}''')

    def indexes(graph, tag):
        text, vector = directory / f"{tag}.text", directory / f"{tag}.vector"
        scope = [] if graph == "-" else ["--graph", f"<{graph}>"]
        subprocess.run([binary, "dataset-text-index", db, text, *scope, "--predicate", "<urn:label>"],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run([binary, "dataset-vector-index", db, vector, "<urn:embedding>", *scope],
                       check=True, stdout=subprocess.DEVNULL)
        return (graph, text, vector)

    public = indexes("urn:public", "public-evidence")
    other = indexes("urn:other", "other-evidence")
    default = indexes("-", "default-evidence")
    filters = directory / "eligible-evidence.rq"
    filters.write_text("SELECT ?resource { ?resource <urn:eligible> <urn:yes> }")

    def ask(url, request, *, expected=(200, None), header=None, at="/v1/retrieve", media="application/json"):
        body = request if type(request) is bytes else json.dumps(request).encode()
        h = {"Content-Type": media}
        if header is not None:
            h["X-TripleBit-Query-ID"] = header
        try:
            response = urlopen(Request(url+at, data=body, headers=h), timeout=4)
        except HTTPError as error:
            response = error
        with response:
            assert response.status == expected[0], (response.status, response.read())
            assert response.headers.get("X-TripleBit-API-Version") == "1"
            assert response.headers.get("Cache-Control") == "no-store"
            payload = json.load(response)
            if expected[1]:
                assert payload["code"] == expected[1], payload
            return payload

    def reassemble(hit, target):
        witness, = [p for p in hit["paths"] if p["target"] == target]
        return [tuple(hit["edges"][i][name] for name in ("subject", "predicate", "object"))
                for i in witness["edge_indices"]]

    request = dict(graph="urn:public", text="bearing", vector=[1, 0], limit=1, candidates=1, vector_budget=1,
                   filter="eligible", expand="urn:related", edges=1)
    original_head = (db / "HEAD").read_bytes()
    with serving(binary, db, False, dataset=True) as url:
        ask(url, request, expected=(404, "not_found"))
    with serving(binary, db, False, dataset=True, evidence_indexes=[public],
                 evidence_filters=[("urn:public", "eligible", filters)]) as url:
        good = ask(url, request, header="lookup")
        hit, = good["hits"]
        assert good["graph"] == "<urn:public>" and hit["resource"] == "<urn:hit>"
        assert hit["source"] == {"state": "complete", "reason": None, "document": "<urn:doc>",
                                 "revision": "one", "representation": "<urn:rep>", "start": 1, "end": 3, "quote": "泵轴"}
        assert hit["edges"] == [{"subject": "<urn:hit>", "predicate": "<urn:related>", "object": "<urn:edge>", "depth": 1}]
        assert hit["paths"] == [{"target": "<urn:edge>", "edge_indices": [0]}]
        linked = ask(url, dict(request, depth=2, edges=4))["hits"][0]
        assert reassemble(linked, "<urn:child>") == [
            ("<urn:hit>", "<urn:related>", "<urn:edge>"),
            ("<urn:edge>", "<urn:related>", "<urn:child>")]
        assert {p["target"] for p in linked["paths"]} == {"<urn:edge>", "<urn:child>"}
        client = Client(url)
        typed = client.retrieve(graph="urn:public", text="bearing", vector=(1.0, 0.0), filter_name="eligible",
                                expand="urn:related", limit=1, candidates=1, depth=2, edges=4, query_id="sdk-evidence")
        assert isinstance(typed, EvidenceResult) and typed.graph == "<urn:public>" and typed.version == good["version"]
        top, = typed.hits
        assert top.resource == "<urn:hit>" and top.text_rank == top.vector_rank == 1
        assert top.source == EvidenceSource("complete", None, "<urn:doc>", "one", "<urn:rep>", 1, 3, "泵轴")
        path, = [p for p in top.paths if p.target == "<urn:child>"]
        assert isinstance(path, EvidencePath)
        assert path.edges == (EvidenceEdge("<urn:hit>", "<urn:related>", "<urn:edge>", 1),
                              EvidenceEdge("<urn:edge>", "<urn:related>", "<urn:child>", 2))
        assert path.edges == tuple(top.edges[i] for i in path.edge_indices)
        try:
            top.source.revision = "other"
        except FrozenInstanceError:
            pass
        else:
            raise AssertionError("evidence source is mutable")
        assert client.retrieve(graph="urn:public", text="doesnotoccur").hits == ()
        assert client.retrieve(graph="urn:public", vector=(1, 0), limit=1, candidates=1).hits[0].source.state == "missing"
        expect_error(lambda: client.retrieve(graph="urn:other", text="bearing"), 404, "evidence_graph")
        expect_error(lambda: client.retrieve(graph="urn:public", text="bearing", filter_name="unknown"), 400, "evidence_filter")

        # Failure to decode evidence is never presented as an empty result.
        class Malformed(Client):
            def _request(self, request, *, maximum=None):
                assert request.full_url.endswith("/v1/retrieve") and maximum == EVIDENCE_MAX_RESULT_BYTES
                return "application/json", json.dumps(self.bad)

        probe = Malformed(url)
        for invalid in ("scope", "edge-index", "span", "nonfinite"):
            probe.bad = json.loads(json.dumps(good))
            if invalid == "scope":
                probe.bad["graph"] = "<urn:other>"
            elif invalid == "edge-index":
                probe.bad["hits"][0]["paths"][0]["edge_indices"] = [1]
            elif invalid == "span":
                probe.bad["hits"][0]["source"]["end"] = 100
            else:
                probe.bad["hits"][0]["score"] = float("nan")
            expect_error(lambda: probe.retrieve(graph="urn:public", text="bearing"), 200, "response_format")
        assert ask(url, {"graph": "urn:public", "text": "doesnotoccur"})["hits"] == []
        missing = ask(url, dict(graph="urn:public", vector=[1, 0], limit=1, candidates=1))
        assert missing["hits"][0]["resource"] == "<urn:decoy>" and missing["hits"][0]["source"]["state"] == "missing"
        ask(url, dict(request, graph="urn:other"), expected=(404, "evidence_graph"))
        ask(url, dict(request, filter="unknown"), expected=(400, "evidence_filter"))
        for invalid in (dict(request, text_index="/tmp/access"), dict(request, filter="/tmp/access"),
                        dict(request, vector=[True, 0]), dict(request, vector=[1]), dict(request, edges=17),
                        dict(request, text="😀" * 2049), {"text": "bearing"}, b'{"graph":"urn:public","graph":"urn:other"}',
                        b'{"graph":"urn:public","vector":[Infinity,0]}', b'{"graph":"urn:public","text":"\ud800"}',
                        b'{"graph":"urn:public","vector":[' + b'9' * 10000 + b']}'):
            ask(url, invalid, expected=(400, "evidence_request"))
        ask(url, request, header="not valid", expected=(400, "query_id"))
        ask(url, request, at="/v1/retrieve?graph=urn:other", expected=(400, "evidence_request"))
        ask(url, request, media="text/plain", expected=(415, "content_type"))
        # A 413 must be sent from the headers alone. Sending the entire
        # refused body races the early close: macOS can reset the TCP
        # connection while urllib is still writing before it reads 413.
        address = urlsplit(url)
        conn = HTTPConnection(address.hostname, address.port, timeout=3)
        try:
            conn.putrequest("POST", "/v1/retrieve")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(EVIDENCE_REQUEST_BYTES + 1))
            conn.endheaders()
            with conn.getresponse() as response:
                assert response.status == 413
                assert json.load(response)["code"] == "request_too_large"
        finally:
            conn.close()
        expect_error(lambda: Client(url).update("CLEAR ALL"), 403, "read_only")
        assert not Client(url).list_queries()
        assert (db / "HEAD").read_bytes() == original_head

    with serving(binary, db, False, dataset=True, evidence_indexes=[public, other, default],
                 evidence_filters=[("urn:public", "eligible", filters)]) as url:
        private = ask(url, {"graph": "urn:other", "text": "bearing"})
        assert private["hits"][0]["source"]["revision"] == "private"
        default_result = ask(url, {"graph": None, "text": "bearing"})
        assert default_result == {"version": good["version"], "graph": None, "hits": []}
        assert Client(url).retrieve(graph=None, text="bearing").hits == ()
        named = Client(url).retrieve(graph="urn:other", text="bearing")
        assert named.hits[0].source.document == "<urn:other-doc>" and named.hits[0].source.revision == "private"
        ask(url, dict(request, graph="urn:other"), expected=(400, "evidence_filter"))

    # A real reader pin blocks the native process until cancelled or timed out.
    cfg = dict(dataset=True, evidence_indexes=[public], evidence_filters=[("urn:public", "eligible", filters)])
    with serving(binary, db, False, **cfg, workers=1, timeout_ms=1000) as url:
        client = Client(url, timeout=2)
        with (db / "READERS").open("rb") as pin, ThreadPoolExecutor(max_workers=1) as pool:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            running = pool.submit(ask, url, request, expected=(409, "query_cancelled"), header="controlled-evidence")
            deadline = time.monotonic() + 0.8
            while not any(q.id == "controlled-evidence" and q.state == "running" for q in client.list_queries()):
                assert time.monotonic() < deadline, "native evidence child was not admitted"
                time.sleep(0.005)
            ask(url, request, expected=(409, "duplicate_query"), header="controlled-evidence")
            client.cancel("controlled-evidence")
            running.result(timeout=2)
            ask(url, request, expected=(504, "timeout"))
        assert ask(url, request) == good and not client.list_queries()

    with serving(binary, db, False, **cfg, timeout_ms=350) as url:
        address = urlsplit(url)
        conn = HTTPConnection(address.hostname, address.port, timeout=2)
        try:
            conn.putrequest("POST", "/v1/retrieve")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", "100")
            conn.endheaders()
            conn.send(b"{")
            with conn.getresponse() as result:
                assert result.status == 504 and json.load(result)["code"] == "timeout"
        finally:
            conn.close()
        assert ask(url, request) == good

    limit_worker = directory / "evidence-infinite-response"
    limit_worker.write_text("#!/bin/sh\nexec "+shlex.quote(sys.executable)+" -c "+
                            shlex.quote(f"import sys; sys.stdout.buffer.write(b'x' * {2 * EVIDENCE_MAX_RESULT_BYTES})")+"\n")
    limit_worker.chmod(0o700)
    with serving(limit_worker, db, False, **cfg) as url:
        ask(url, request, expected=(413, "result_too_large"))

    update('''PREFIX e: <urn:triplebit:evidence:>
      DELETE DATA { GRAPH <urn:public> { <urn:hit> e:representation <urn:rep> } };
      INSERT DATA { GRAPH <urn:public> {
        <urn:hit> e:representation <urn:rep2> .
        <urn:rep2> e:document <urn:doc> ; e:revision "two" ; e:content "😺泵轴新" . } }''')
    with serving(binary, db, False, **cfg) as url:
        ask(url, request, expected=(409, "stale_evidence"))
        expect_error(lambda: Client(url).retrieve(graph="urn:public", text="bearing"), 409, "stale_evidence")
    new = indexes("urn:public", "public-evidence-next")
    with serving(binary, db, False, dataset=True, evidence_indexes=[new],
                 evidence_filters=[("urn:public", "eligible", filters)]) as url:
        newer = ask(url, request)
        assert newer["version"] != good["version"] and newer["hits"][0]["source"]["revision"] == "two"
        assert newer["hits"][0]["source"]["quote"] == good["hits"][0]["source"]["quote"]
        sdk = Client(url).retrieve(graph="urn:public", text="bearing", filter_name="eligible", limit=1)
        assert sdk.version == newer["version"] and sdk.hits[0].source.revision == "two"
        assert sdk.hits[0].source.quote == top.source.quote and top.source.revision == "one"
    standalone = directory / "standalone-no-evidence.tb"
    subprocess.run([binary, "build", "-", standalone], input=b"<urn:a> <urn:p> <urn:o> .", check=True,
                   stdout=subprocess.DEVNULL)
    try:
        Endpoint(binary, standalone, evidence_indexes=[public])
    except ValueError as exc:
        assert "managed dataset" in str(exc)
    else:
        raise AssertionError("standalone accepted evidence configuration")
    print("Managed evidence HTTP passed graph allowance, aliases, revisions, bounded output and cancellation")


def sdk_evidence_response_bound():
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from triplebit_http import Client

    class OversizedResponse(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("X-TripleBit-API-Version", "1")
            self.send_header("Content-Type", "application/json")
            data = b" " * (1024 * 1024 + 1)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 0), OversizedResponse) as server:
        thread = Thread(target=server.handle_request)
        thread.start()
        client = Client(f"http://127.0.0.1:{server.server_port}", timeout=3)
        try:
            expect_error(lambda: client.retrieve(graph=None, text="bearing"), 200, "response_too_large")
        finally:
            thread.join(timeout=3)
            assert not thread.is_alive()


def managed_write_admission_deadline(binary, directory):
    from triplebit_http import Client

    for bounded in (False, True):
        dataset = directory / f"managed-write-deadline-{bounded}"
        subprocess.run([binary, "dataset-create", dataset], check=True)
        subprocess.run([binary, "dataset-update", dataset, "-"],
                       input=b"INSERT DATA { <urn:seed> <urn:p> <urn:one> }", check=True)
        initial = (dataset / "HEAD").read_bytes()
        refused = "INSERT DATA { <urn:refused> <urn:p> <urn:one> }"
        accepted = "INSERT DATA { <urn:accepted> <urn:p> <urn:one> }"
        with serving(binary, dataset, True, dataset=True, workers=2, timeout_ms=60,
                     dataset_bounded_data_writes=bounded, dataset_disk_reads=True) as url:
            client = Client(url, timeout=4)
            for gate in ("READERS", "WRITERS"):
                with (dataset / gate).open("rb") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    expect_error(lambda: client.update(refused), 504, "write_admission_timeout")
                    assert (dataset / "HEAD").read_bytes() == initial
            client.update(accepted)
        image = subprocess.check_output([binary, "dataset-export", dataset, "nquads"], text=True)
        assert sorted(image.splitlines()) == [
            "<urn:accepted> <urn:p> <urn:one> .", "<urn:seed> <urn:p> <urn:one> ."
        ]
    print("Managed HTTP admission deadline rejects before mutation and subsequent writes recover")


def managed_coordinated_writes(binary, directory):
    from triplebit_http import Client

    for bounded in (False, True):
        dataset = directory / f"managed-write-coordination-{bounded}"
        subprocess.run([binary, "dataset-create", dataset], check=True)
        subprocess.run([binary, "dataset-update", dataset, "-"],
                       input=b"INSERT DATA { <urn:seed> <urn:p> <urn:one> }", check=True)
        options = dict(dataset=True, workers=1, dataset_disk_reads=True,
                       dataset_bounded_data_writes=bounded, dataset_coordinate_writes=True)
        init = (dataset / "HEAD").read_bytes()
        seed_query = "ASK { <urn:seed> <urn:p> <urn:one> }"
        # Keep a short deadline for the intentional admission refusal. This
        # phase probes protocol behavior, not the runner's fsync/queue speed.
        with serving(binary, dataset, True, timeout_ms=220, **options) as url:
            client = Client(url, timeout=4)
            assert client.query(seed_query) is True
            with (dataset / "HTTP-WRITER").open("ab") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                expect_error(lambda: client.update("INSERT DATA { <urn:refused> <urn:p> <urn:one> }"),
                             504, "write_admission_timeout")
                assert (dataset / "HEAD").read_bytes() == init
                assert client.query(seed_query) is True
        # The success phase checks coordination and durability, independent of
        # the deliberate 220 ms failure deadline. Prewarm both one-worker
        # services with reads so their native write configuration must survive
        # process reuse. Both original writes still have to succeed once.
        with (serving(binary, dataset, True, timeout_ms=2000, **options) as left,
              serving(binary, dataset, True, timeout_ms=2000, **options) as right):
            a, b = Client(left, timeout=4), Client(right, timeout=4)
            assert a.query(seed_query) is True
            assert b.query(seed_query) is True
            with ThreadPoolExecutor(max_workers=2) as pool:
                one = pool.submit(a.update, "INSERT DATA { <urn:left> <urn:p> <urn:one> }")
                two = pool.submit(b.update, "INSERT DATA { <urn:right> <urn:p> <urn:one> }")
                one.result(timeout=4)
                two.result(timeout=4)
        image = subprocess.check_output([binary, "dataset-export", dataset, "nquads"], text=True)
        assert sorted(image.splitlines()) == [
            "<urn:left> <urn:p> <urn:one> .", "<urn:right> <urn:p> <urn:one> .",
            "<urn:seed> <urn:p> <urn:one> .",
        ]
    print("Managed HTTP coordinated writes pass shared admission, reads and exact reopen")


def managed_read_deadline(binary, directory):
    from triplebit_http import Client

    dataset = directory / "managed-read-deadline"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"],
                   input=b"INSERT DATA { <urn:a> <urn:p> <urn:one> }", check=True)
    initial = (dataset / "HEAD").read_bytes()
    query = "ASK { <urn:a> <urn:p> <urn:one> }"
    for disk in (False, True):
        with serving(binary, dataset, False, dataset=True, workers=1, timeout_ms=40,
                     dataset_disk_reads=disk) as url:
            client = Client(url, timeout=2)
            assert client.query(query) is True
            # Hold exactly the exclusive lock vacuum uses. A missing deadline
            # here leaves the worker blocked while the HTTP client times out.
            with (dataset / "READERS").open("rb") as pin:
                fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
                for _ in range(3):
                    expect_error(lambda: client.query(query), 504, "timeout")
                assert (dataset / "HEAD").read_bytes() == initial
            assert client.query(query) is True
            subprocess.run([binary, "dataset-update", dataset, "-"],
                           input=f"INSERT DATA {{ <urn:a> <urn:p> <urn:mode:{disk}> }}".encode(), check=True)
            assert client.query(f"ASK {{ <urn:a> <urn:p> <urn:mode:{disk}> }}") is True
            initial = (dataset / "HEAD").read_bytes()
    print("Managed eager and disk HTTP deadlines cover the reader pin and preserve fresh reads")


def managed_checkpoint_plan_http(binary, directory):
    from triplebit_http import CheckpointCandidate, CheckpointPlan, Client
    from triplebit_http.auth import AuthPolicy

    base = directory / "checkpoint-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    stale = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    subprocess.run([binary, "dataset-update", base, "-"],
                   input=b"CREATE GRAPH <urn:hot>; INSERT DATA { <urn:s> <urn:p> <urn:o> . GRAPH <urn:hot> { <urn:a> <urn:p> <urn:o> } }",
                   check=True)
    subprocess.run([binary, "dataset-update", base, "-"],
                   input=b"INSERT DATA { GRAPH <urn:hot> { <urn:b> <urn:p> <urn:o> } }", check=True)
    subprocess.run([binary, "dataset-update", base, "-"],
                   input=b"INSERT DATA { GRAPH <urn:hot> { <urn:c> <urn:p> <urn:o> } }", check=True)
    version = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    head = (base / "HEAD").read_bytes()
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor")}
    auth = directory / "checkpoint-http-auth.json"
    auth.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    auth.chmod(0o600)
    route = "/v1/maintenance/checkpoint"

    def request(url, target=route, role="operator", method="GET", body=None):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            c.request(method, target, body, {} if role is None else {"Authorization": "Bearer " + tokens[role]})
            response = c.getresponse()
            return response.status, response.getheader("Cache-Control"), json.loads(response.read())
        finally:
            c.close()

    with serving(binary, base, False, dataset=True) as url:
        assert request(url, role=None)[0] == 404
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(auth), timeout_ms=500)
    with serving(binary, base, False, **opts) as url:
        assert request(url, role=None)[0] == 401
        for role in ("read", "write", "receipt_monitor"):
            assert request(url, role=role)[0] == 403
        assert request(url, method="POST")[0] == 404
        assert request(url, body=b"x")[0] == 400
        for query in ("mode=execute", "mode=wal&min_wal_segments=1", "mode=wal&mode=wal",
                      "graph=relative", "unknown=1", "version=bad", "min_wal_segments=2147483648"):
            assert request(url, route + "?" + query)[0] == 400
        assert request(url, route + "?version=" + stale)[0] == 409
        assert request(url, route + "?graph=urn%3Amissing")[0] == 404
        ok = {"scope": "wal_compaction_plan", "version": version, "min_wal_segments": 2,
              "eligible_graphs": [{"graph": "urn:hot", "wal_segments": 2}], "skipped_graphs": 1,
              "eligible_graph_limit": 32, "graph_limit_exceeded": False}
        got = request(url, route + "?mode=wal&version=" + version)
        assert got == (200, "no-store", ok), got
        client = Client(url, token=tokens["operator"])
        assert client.checkpoint_plan(mode="wal", version=version) == CheckpointPlan(
            version, "wal", 2, (CheckpointCandidate("urn:hot", 2),), 1, 32, False)
        assert client.checkpoint_plan(graph="DEFAULT") == CheckpointPlan(
            version, "full", 1, (CheckpointCandidate(None, 1),), 0)
        expect_error(lambda: client.checkpoint_plan(version=stale), 409, "stale_dataset")
        expect_error(Client(url, token=tokens["read"]).checkpoint_plan, 403, "forbidden")
        for invalid in ({"mode": "write"}, {"mode": "wal", "min_wal_segments": 1},
                        {"min_wal_segments": True}, {"graph": "relative"}, {"version": "bad"}):
            try:
                client.checkpoint_plan(**invalid)
            except ValueError:
                pass
            else:
                raise AssertionError("invalid checkpoint options accepted")
        for invalid in ({**ok, "scope": "checkpoint_plan"}, {**ok, "min_wal_segments": 3},
                        {**ok, "eligible_graphs": ok["eligible_graphs"] * 2},
                        {**ok, "graph_limit_exceeded": True}, {**ok, "skipped_graphs": True}):
            with patch.object(client, "_request", return_value=("application/json", json.dumps(invalid))):
                expect_error(lambda: client.checkpoint_plan(mode="wal"), 200, "response_format")
        assert request(url, route + "?graph=DEFAULT")[2] == {
            "scope": "checkpoint_plan", "version": version, "min_wal_segments": 1,
            "eligible_graphs": [{"graph": None, "wal_segments": 1}], "skipped_graphs": 0,
        }

        files = [*base.glob("graph-*.tb"), *base.glob("delta-*.txn")]
        assert files
        for file in files:
            file.rename(file.with_suffix(file.suffix + ".held"))
        try:
            before = sorted(p.name for p in base.iterdir())
            assert request(url, route + "?mode=wal") == (200, "no-store", ok)
            assert sorted(p.name for p in base.iterdir()) == before
        finally:
            for file in files:
                file.with_suffix(file.suffix + ".held").rename(file)
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert request(url, route + "?mode=wal")[::2] == (
                504, {"code": "timeout", "message": "checkpoint preview exceeded its time budget"},
            )
        assert request(url, route + "?mode=wal") == (200, "no-store", ok)
    with serving(binary, base, False, **opts, dataset_disk_reads=True, fixed_catalog_version=version) as url:
        assert request(url)[0] == 404
    assert (base / "HEAD").read_bytes() == head
    print("Operator HTTP checkpoint preview is read-only, versioned and bounded")


def managed_wal_inventory_http(binary, directory):
    from triplebit_http import Client, GraphCatalogCursor, GraphWalEntry, GraphWalPage
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    base = directory / "wal-inventory-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    subprocess.run([binary, "dataset-update", base, "-"],
                   input=b"CREATE GRAPH <urn:hot>; CREATE GRAPH <urn:empty>; INSERT DATA { <urn:s> <urn:p> <urn:o> }",
                   check=True)
    for node in ("a", "b"):
        subprocess.run([binary, "dataset-update", base, "-"],
                       input=f"INSERT DATA {{ GRAPH <urn:hot> {{ <urn:{node}> <urn:p> <urn:o> }} }}".encode(), check=True)
    cli = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json", "--with-wal-bytes"]))
    version = cli["version"]
    assert cli["graphs"] == [None, "urn:empty", "urn:hot"] and cli["wal_segments"] == [1, 0, 2], cli
    assert cli["wal_logical_bytes"][0] > 0 and cli["wal_logical_bytes"][1] == 0 and cli["wal_logical_bytes"][2] > 0
    assert sum(cli["wal_logical_bytes"]) == sum(f.stat().st_size for f in base.glob("delta-*.txn"))
    before = {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor", "graph_export")}
    auth = directory / "wal-inventory-auth.json"
    auth.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(tokens[role].encode()).hexdigest()}
        for role in ("operator", "read", "write", "receipt_monitor")]}))
    auth.chmod(0o600)
    route = "/v1/maintenance/wal"

    def request(url, target=route, role="operator", method="GET", body=None):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            c.request(method, target, body, {} if role is None else {"Authorization": "Bearer " + tokens[role]})
            response = c.getresponse()
            return response.status, response.getheader("Cache-Control"), json.loads(response.read())
        finally:
            c.close()

    with serving(binary, base, False, dataset=True) as url:
        assert request(url, role=None)[0] == 404
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(auth), timeout_ms=500)
    journal = directory / "wal-inventory-audit.jsonl"
    with AuthorizationAudit(journal, version=2) as audit, serving(
            binary, base, False, **opts, auth_audit=audit) as url:
        assert request(url, role=None)[0] == 401
        for role in ("read", "write", "receipt_monitor"):
            assert request(url, role=role)[0] == 403
        assert request(url, method="POST")[0] == 404
        assert request(url, body=b"x")[0] == 400
        for q in ("limit=0", "limit=101", "limit=1&limit=2", "offset=1",
                  "unknown=1", "version=bad", "offset=-1", "limit=%ZZ"):
            assert request(url, route + "?" + q)[0] == 400, q
        assert request(url) == (200, "no-store", cli)
        # The normal graph listing remains smaller and does not leak sizes.
        basic = request(url, "/v1/graphs", role="read")[2]
        assert basic == {k: cli[k] for k in ("version", "graphs", "next_offset")}
        client = Client(url, token=tokens["operator"])
        first = client.wal_inventory(limit=1)
        assert first == GraphWalPage(version, (GraphWalEntry(None, 1, cli["wal_logical_bytes"][0]),),
                                     GraphCatalogCursor(version, 1))
        second = client.wal_inventory(limit=2, cursor=first.next_cursor)
        assert second == GraphWalPage(version, (GraphWalEntry("urn:empty", 0, 0),
                                                GraphWalEntry("urn:hot", 2, cli["wal_logical_bytes"][2])), None)
        assert client.wal_inventory(cursor=GraphCatalogCursor(version, 3)) == GraphWalPage(version, (), None)
        expect_error(Client(url, token=tokens["read"]).wal_inventory, 403, "forbidden")
        for kwargs in ({"limit": True}, {"limit": 101}, {"cursor": 1}):
            try:
                client.wal_inventory(**kwargs)
            except (ValueError, TypeError):
                pass
            else:
                raise AssertionError("invalid WAL inventory options accepted")
        for invalid in ({**cli, "wal_segments": [1, 2]}, {**cli, "wal_logical_bytes": [0, False, 12]},
                        {**cli, "wal_segments": [1, -1, 2]}, {**cli, "graphs": [None, "urn:hot", "urn:hot"]},
                        {**cli, "version": "bad"}, {**cli, "next_offset": 1},
                        {**cli, "wal_logical_bytes": [1, 1, 1]}, {**cli, "graphs": ["urn:fake", "urn:empty", "urn:hot"]}):
            with patch.object(client, "_request", return_value=("application/json", json.dumps(invalid))):
                expect_error(client.wal_inventory, 200, "response_format")
        duplicated = json.dumps(cli)[:-1] + ', "version": ' + json.dumps(version) + '}'
        with patch.object(client, "_request", return_value=("application/json", duplicated)):
            expect_error(client.wal_inventory, 200, "response_format")
        with patch.object(client, "_request", return_value=("application/json", json.dumps(cli))):
            expect_error(lambda: client.wal_inventory(cursor=GraphCatalogCursor("1-1", 1)), 200, "response_format")
        # An unavailable WAL component is not misreported as zero bytes.
        missing = next(iter(base.glob("delta-*.txn")))
        held = missing.with_suffix(".held")
        missing.rename(held)
        try:
            assert request(url)[0] == 500
        finally:
            held.rename(missing)
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert request(url)[::2] == (504, {"code": "timeout", "message": "WAL inventory exceeded its time budget"})
        assert request(url) == (200, "no-store", cli)
        assert {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()} == before
        # Publish a new catalog between pages. Old continuation must fail.
        subprocess.run([binary, "dataset-update", base, "-"], input=b"INSERT DATA { <urn:new> <urn:p> <urn:o> }", check=True)
        expect_error(lambda: client.wal_inventory(cursor=first.next_cursor), 409, "stale_dataset")
        assert client.wal_inventory().version != version
    events = [json.loads(line) for line in journal.read_text().splitlines()]
    assert any(event["action"] == "operator" and event["decision"] == "allow" for event in events)
    assert any(event["action"] == "operator" and event["decision"] == "deny" for event in events)
    assert not any(name in journal.read_text() for name in ("urn:hot", "urn:empty", *tokens.values()))
    scoped_auth = directory / "wal-inventory-scoped.json"
    scoped_auth.write_text(json.dumps({"version": 3, "tokens": [{
        "role": "read", "principal_id": "scoped", "graph_iri": "urn:hot",
        "sha256": hashlib.sha256(tokens["graph_export"].encode()).hexdigest()}]}))
    scoped_auth.chmod(0o600)
    with serving(binary, base, False, dataset=True, auth_policy=AuthPolicy.load(scoped_auth)) as url:
        assert request(url, role="graph_export")[0] == 403
    latest = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    with serving(binary, base, False, **opts, dataset_disk_reads=True, fixed_catalog_version=latest) as url:
        assert request(url)[0] == 404
    print("Operator WAL inventory preserves graph sizes, versioned paging and access boundaries")


def managed_active_receipts_http(binary,directory):
    from triplebit_http import Client, ActiveReceiptPage
    from triplebit_http.auth import AuthPolicy
    base=directory/"active-receipts-http"
    subprocess.run([binary,"dataset-create",base],check=True)
    tokens={role:secrets.token_urlsafe(32) for role in ("operator","read","write","receipt_monitor")}
    config=directory/"active-receipts-auth.json"
    config.write_text(json.dumps({"version":2,"tokens":[
        {"role":role,"principal_id":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
        for role,token in tokens.items()]}))
    config.chmod(0o600)
    opts=dict(dataset=True,auth_policy=AuthPolicy.load(config),dataset_disk_reads=True)
    enabled=dict(dataset_coordinate_writes=True,dataset_write_receipts=True)
    route="/v1/maintenance/active-receipts"
    def request(url,path=route,role="operator",method="GET",body=None):
        conn=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=15)
        try:
            headers={} if role is None else {"Authorization":"Bearer "+tokens[role]}
            conn.request(method,path,body,headers)
            r=conn.getresponse()
            return r.status,r.getheader("Cache-Control"),json.loads(r.read())
        finally:
            conn.close()
    with serving(binary,base,True,**opts,**enabled) as url:
        op=Client(url,token=tokens["operator"]);writer=Client(url,token=tokens["write"])
        assert op.active_receipts().receipts==()
        ids=[f"{n:032x}" for n in (5,1,9,3,7)]
        for rid in ids:
            writer.update_recorded(f"INSERT DATA {{ <urn:id:{rid}> <urn:p> <urn:o> }}",request_id=rid)
        version=writer.write_receipt_usage().version
        before=(base/"HEAD").read_bytes()
        first=op.active_receipts(limit=2)
        assert isinstance(first,ActiveReceiptPage) and first.usage.version==version and first.usage.used==5
        assert [r.request_id for r in first.receipts]==sorted(ids)[:2] and first.next_after==sorted(ids)[1]
        raw=request(url,route+"?limit=2")
        direct=json.loads(subprocess.check_output([binary,"dataset-write-receipt-list",base,"--limit","2"]))
        assert raw==(200,"no-store",direct)
        second=op.active_receipts(limit=2,after=first.next_after,version=version)
        third=op.active_receipts(limit=2,after=second.next_after,version=version)
        assert [r.request_id for r in first.receipts+second.receipts+third.receipts]==sorted(ids)
        assert third.next_after is None and all(r.inserted==1 and r.deleted==0 for r in first.receipts+second.receipts+third.receipts)
        for receipt in first.receipts+second.receipts+third.receipts:
            assert receipt==writer.write_receipt(receipt.request_id)
        assert request(url,role=None)[:2]==(401,"no-store")
        for role in ("read","write","receipt_monitor"):
            assert request(url,role=role)[:2]==(403,"no-store")
        assert request(url,method="POST")[0]==404
        assert request(url,body=b"x")[0]==400
        for q in ("limit=0","limit=101","limit=2&limit=3","after="+"a"*32,"version=bad","bogus=1","after=bad&version="+version,"limit=%XX"):
            assert request(url,route+"?"+q)[0]==400,q
        assert (base/"HEAD").read_bytes()==before
        # The current catalog contains several obsolete leaf versions. Select the
        # referenced checksum from HEAD; do not choose an arbitrary old file.
        head=(base/"HEAD").read_bytes()
        pages=[path for path in base.glob("receipt-*.tbp") if path.stem.rsplit("-",1)[1].encode() in head]
        assert len(pages)==1
        saved=pages[0].read_bytes()
        try:
            pages[0].write_bytes(saved[:-1]+bytes([saved[-1]^1]))
            assert request(url)[:2]==(500,"no-store")
        finally:
            pages[0].write_bytes(saved)
        assert (base/"HEAD").read_bytes()==before
        writer.update_recorded("INSERT DATA { <urn:later> <urn:p> <urn:o> }",request_id="f"*32)
        expect_error(lambda:op.active_receipts(limit=2,after=first.next_after,version=version),409,"stale_dataset")
        assert request(url,route+"?version="+version)[:2]==(409,"no-store")
    with serving(binary,base,False,**opts) as url:
        assert request(url)[0]==404
    with serving(binary,base,False,**opts,fixed_catalog_version=json.loads(subprocess.check_output(
            [binary,"dataset-write-receipts",base]))["version"]) as url:
        assert request(url)[0]==404
    with serving(binary,base,False,dataset=True) as url:
        assert request(url,role=None)[0]==404
    config.write_text(json.dumps({"version":3,"tokens":[{"role":"read","principal_id":"scoped",
        "sha256":hashlib.sha256(tokens["read"].encode()).hexdigest(),"graph_iri":"urn:scope"}]}))
    config.chmod(0o600)
    with serving(binary,base,False,dataset=True,auth_policy=AuthPolicy.load(config)) as url:
        assert request(url,role="read")[:2]==(403,"no-store")
    print("Active receipt HTTP paging: real recorded commits, operator-only scope, exact version, disabled/fixed routes")

def active_receipts_python_sdk():
    from triplebit_http import Client, ServiceError
    client=Client("http://127.0.0.1:8080",token=secrets.token_urlsafe(32))
    version="1-2";key1="1"*32;key2="2"*32
    row=lambda key:dict(status="committed",request_id=key,previous_version="1-1",committed_version=version,inserted=1,deleted=0)
    good=dict(scope="active_receipts",receipt_usage=dict(version=version,used=2,limit=1024,remaining=1022),
        receipts=[row(key1)],next_after=key1)
    with patch.object(client,"_request",return_value=("application/json",json.dumps(good))) as send:
        page=client.active_receipts(limit=1)
        assert page.next_after==key1 and page.receipts[0].request_id==key1
        assert send.call_args.args[0].full_url.endswith("/v1/maintenance/active-receipts?limit=1")
        assert send.call_args.kwargs["local_receipt"] and send.call_args.kwargs["strict_document"]
    with patch.object(client,"_request",return_value=("application/json",json.dumps(dict(good,receipts=[row(key2)],next_after=None)))) as send:
        assert client.active_receipts(limit=1,after=key1,version=version).receipts[0].request_id==key2
        assert f"after={key1}" in send.call_args.args[0].full_url and "version=1-2" in send.call_args.args[0].full_url
    for bad in (dict(good,scope="archive"),dict(good,next_after=None),dict(good,next_after=key2),
                dict(good,receipt_usage=dict(good["receipt_usage"],remaining=0)),dict(good,receipts=[dict(row(key1),digest="secret")]),
                dict(good,receipts=[dict(row(key1),inserted=True)]),dict(good,receipts=[row(key2),row(key1)])):
        with patch.object(client,"_request",return_value=("application/json",json.dumps(bad))):
            expect_error(lambda:client.active_receipts(limit=1),200,"response_format")
    for args in ({"limit":True},{"limit":0},{"after":key1},{"after":"bad","version":version},{"version":"bad"}):
        with patch.object(client,"_request") as send:
            try:client.active_receipts(**args)
            except ValueError:pass
            else:raise AssertionError("accepted invalid receipt cursor")
            send.assert_not_called()
    with patch.object(client,"_request",side_effect=ServiceError(409,"stale_dataset","stale")):
        expect_error(lambda:client.active_receipts(limit=1,after=key1,version=version),409,"stale_dataset")
    print("Active receipt Python SDK: typed page, strict redaction/cursor/limits and stale propagation")


def managed_receipt_segment_status_http(binary,directory):
    from triplebit_http import Client, ReceiptSegmentStatus
    from triplebit_http.auth import AuthPolicy
    root=directory/"receipt-segment-status-http";root.mkdir()
    db,backup,candidate=(root/name for name in ("db","backup","candidate"))
    def cli(*args):return subprocess.check_output([binary,*map(str,args)],timeout=30)
    def obj(*args):return json.loads(cli(*args))
    tokens={role:secrets.token_urlsafe(32) for role in ("operator","read","write","receipt_monitor")}
    auth=root/"auth.json"
    auth.write_text(json.dumps({"version":2,"tokens":[
        {"role":role,"principal_id":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
        for role,token in tokens.items()]}))
    auth.chmod(0o600)
    opts=dict(dataset=True,auth_policy=AuthPolicy.load(auth))
    cli("dataset-create",db)
    initial=obj("dataset-write-receipts",db)["version"]
    cli("dataset-write-receipt-policy",db,"--require-fenced","--expect-version",initial)
    with serving(binary,db,True,**opts,dataset_coordinate_writes=True,dataset_write_receipts=True) as url:
        w=Client(url,token=tokens["write"])
        for i in (1,2):
            w.update_recorded_at(f"INSERT DATA {{ <urn:receipt:{i}> <urn:p> <urn:o> }}",
                request_id=f"{i:032x}",expected_version=w.write_receipt_usage().version)
    stale=obj("dataset-write-receipts",db)["version"]
    cli("dataset-backup",db,backup,"--expect-version",stale)
    archive=obj("dataset-backup-verify",backup,"--with-archive-id")["archive_id"]
    args=[db,backup,candidate,"--expect-version",stale,"--expect-archive-id",archive]
    segment=obj("dataset-write-receipt-segment-stage",*args)["segment_id"]
    obj("dataset-write-receipt-rotate",*args,"--expect-segment-id",segment)
    with serving(binary,db,True,**opts,dataset_coordinate_writes=True,dataset_write_receipts=True) as url:
        w=Client(url,token=tokens["write"])
        w.update_recorded_at("INSERT DATA { <urn:receipt:3> <urn:p> <urn:o> }",
            request_id=f"{3:032x}",expected_version=w.write_receipt_usage().version)
        version=w.write_receipt_usage().version
    route="/v1/maintenance/receipt-segment-status"
    def request(url,query=None,role="operator",body=None,method="GET"):
        conn=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=15)
        try:
            headers={} if role is None else {"Authorization":"Bearer "+tokens[role]}
            conn.request(method,route+"?"+(query if query is not None else "version="+version),body,headers)
            r=conn.getresponse();return r.status,r.getheader("Cache-Control"),json.loads(r.read())
        finally:conn.close()
    with serving(binary,db,False,**opts) as url:
        assert request(url)[0]==404
    if not sys.platform.startswith("linux"):return
    expected=ReceiptSegmentStatus(version,1,1024,1023,(segment,),1,64,63,2,4096)
    direct=obj("dataset-write-receipt-segment-status",db,"--expect-version",version,
               "--address-space-mib","256","--timeout-ms","5000")
    before={p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}
    with serving(binary,db,False,**opts,dataset_verify_address_space_mib=256) as url:
        c=Client(url,token=tokens["operator"])
        assert request(url)==(200,"no-store",direct)
        assert c.receipt_segment_status(version=version)==expected
        expect_error(lambda:c.receipt_segment_status(version=stale),409,"stale_dataset")
        for role in ("read","write","receipt_monitor"):
            assert request(url,role=role)[:2]==(403,"no-store")
        assert request(url,role=None)[:2]==(401,"no-store")
        assert request(url,method="POST")[0]==404 and request(url,body=b"x")[0]==400
        for q in ("","version=invalid","version="+version+"&version="+version,
                  "version="+version+"&graph=DEFAULT","version="+version+"&unknown=1"):
            assert request(url,q)[0]==400,q
        for malformed in (
            json.dumps({**direct,"segment_ids":[segment,segment]}),
            json.dumps({**direct,"cold_usage":{**direct["cold_usage"],"archived_receipts":4097}}),
            json.dumps({**direct,"cold_usage":{**direct["cold_usage"],"segments_remaining":64}}),
            json.dumps({**direct,"receipt_usage":{**direct["receipt_usage"],"used":True}}),
            json.dumps({**direct,"receipt_usage":{**direct["receipt_usage"],"version":stale}}),
            json.dumps({**direct,"path":"private"}),json.dumps(direct).replace('"used": 1','"used": 1, "used": 1'),
        ):
            with patch.object(c,"_request",return_value=("application/json",malformed)):
                expect_error(lambda:c.receipt_segment_status(version=version),200,"response_format")
        # Cold receipt corruption is not a zero-count report; no details escape.
        leaf=next(db.glob("cold-receipt-leaf-*"));saved=leaf.read_bytes()
        leaf.write_bytes(saved[:-1]+bytes([saved[-1]^1]))
        try:
            status,cache,problem=request(url)
            assert (status,cache,problem["code"])==(500,"no-store","verification_failed")
            assert str(db) not in json.dumps(problem)
        finally:leaf.write_bytes(saved)
        assert c.receipt_segment_status(version=version)==expected
        with (db/"READERS").open("rb") as pin:
            fcntl.flock(pin,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pending=pool.submit(c.receipt_segment_status,version=version,query_id="segment-status-locked")
                    deadline=time.monotonic()+5
                    while not any(q.id=="segment-status-locked" and q.state=="running" for q in c.list_queries()):
                        assert time.monotonic()<deadline
                        time.sleep(0.01)
                    expect_error(lambda:c.verify_dataset(version=version),503,"busy")
                    c.cancel("segment-status-locked")
                    expect_error(lambda:pending.result(timeout=5),409,"query_cancelled")
            finally:fcntl.flock(pin,fcntl.LOCK_UN)
        assert c.receipt_segment_status(version=version)==expected
    with serving(binary,db,False,dataset=True) as url:
        assert request(url,role=None)[0]==404
    with serving(binary,db,False,**opts,dataset_verify_address_space_mib=256,timeout_ms=200) as url:
        with (db/"READERS").open("rb") as pin:
            fcntl.flock(pin,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:assert request(url)[0]==504
            finally:fcntl.flock(pin,fcntl.LOCK_UN)
    assert {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}==before
    print("Receipt segment status: pinned active/cold capacity, corruption, cancellation and timeout; no data changes")

def managed_receipt_preflight_http(binary, directory):
    """Opt-in operator integrity inspection never grants or performs rotation."""
    from triplebit_http import Client, ReceiptPreflight, ServiceError
    from triplebit_http.auth import AuthPolicy
    base = directory / "receipt-preflight-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator","read","write","receipt_monitor")}
    config = directory / "receipt-preflight-auth.json"
    config.write_text(json.dumps({"version":2,"tokens":[
        {"role":role,"principal_id":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
        for role,token in tokens.items()]}))
    config.chmod(0o600)
    opts = dict(dataset=True,auth_policy=AuthPolicy.load(config))
    route = "/v1/maintenance/receipt-preflight"
    version0 = json.loads(subprocess.check_output([binary,"dataset-write-receipts",base]))["version"]
    with serving(binary,base,True,**opts,dataset_coordinate_writes=True,dataset_write_receipts=True) as url:
        client=Client(url,token=tokens["write"])
        for i in range(3):
            client.update_recorded(f"INSERT DATA {{ <urn:preflight:{i}> <urn:p> <urn:o> }}",request_id=f"{i+1:032x}")
        usage=client.write_receipt_usage()
        assert usage.used==3 and usage.version!=version0
    version=usage.version
    def request(url,path=None,role="operator",method="GET",body=None):
        conn=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=15)
        try:
            headers={} if role is None else {"Authorization":"Bearer "+tokens[role]}
            conn.request(method,path or route+"?"+urlencode({"version":version}),body,headers)
            r=conn.getresponse()
            return r.status,r.getheader("Cache-Control"),json.loads(r.read())
        finally:
            conn.close()
    with serving(binary,base,False,**opts) as url:
        assert request(url)[0]==404
    if not sys.platform.startswith("linux"):
        return
    before={p.name:p.read_bytes() for p in base.iterdir() if p.is_file()}
    direct=json.loads(subprocess.check_output([binary,"dataset-write-receipt-preflight",base,"--expect-version",version,
             "--timeout-ms","5000","--address-space-mib","256"]))
    assert direct["receipt_usage"]=={"version":version,"used":3,"limit":1024,"remaining":1021}
    assert direct["rotation_authorized"] is False and direct["verified_pages"]>0 and direct["permanent_reader_lock"] is True
    expected=ReceiptPreflight(version,3,1024,1021,direct["verified_pages"],direct["verified_inline"],True)
    with serving(binary,base,False,**opts,dataset_verify_address_space_mib=256) as url:
        assert request(url,role=None)[:2]==(401,"no-store")
        for role in ("read","write","receipt_monitor"):
            assert request(url,role=role)[:2]==(403,"no-store")
        assert request(url,method="POST")[0]==404
        assert request(url,body=b"x")[0]==400
        for q in ("","version=bad","version="+version+"&version="+version,
                  "version="+version+"&graph=DEFAULT","version="+version+"&unknown=1"):
            assert request(url,path=route+"?"+q)[0]==400
        assert request(url,path=route+"?version="+version0)[2]["code"]=="stale_dataset"
        def successful():
            return with_busy_retry(lambda:Client(url,token=tokens["operator"]).receipt_preflight(version=version))[0]
        assert successful()==expected
        client=Client(url,token=tokens["operator"])
        for malformed in (
            json.dumps({**direct,"rotation_authorized":True}),
            json.dumps({**direct,"verified_pages":True}),
            json.dumps({**direct,"receipt_usage":{**direct["receipt_usage"],"remaining":0}}),
            json.dumps({**direct,"receipt_usage":{**direct["receipt_usage"],"version":version0}}),
            json.dumps(direct).replace('"used": 3','"used": 3, "used": 3'),
        ):
            with patch.object(client,"_request",return_value=("application/json",malformed)):
                expect_error(lambda:client.receipt_preflight(version=version),200,"response_format")
        # Receipt-only inspection must not read/verify unrelated RDF payloads.
        graph=next(base.glob("graph-*.tb"))
        held=graph.with_suffix(".held")
        graph.rename(held)
        try: assert successful()==expected
        finally: held.rename(graph)
        # An active preflight occupies the same inspection slot as verification,
        # can be observed and cancelled by the operator, then releases that slot.
        with (base/"READERS").open("rb") as pin:
            fcntl.flock(pin,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending=pool.submit(client.receipt_preflight,version=version,query_id="receipt-preflight-active")
                deadline=time.monotonic()+5
                while not any(q.id=="receipt-preflight-active" and q.state=="running" for q in client.list_queries()):
                    assert time.monotonic()<deadline
                    time.sleep(0.01)
                expect_error(lambda:client.verify_dataset(version=version),503,"busy")
                client.cancel("receipt-preflight-active")
                expect_error(lambda:pending.result(timeout=5),409,"query_cancelled")
            fcntl.flock(pin,fcntl.LOCK_UN)
        assert successful()==expected
        # Each successful write publishes a new immutable page and may leave
        # unreferenced predecessors until vacuum. Directory enumeration order is
        # not catalog order; select the checksums pinned in HEAD, not glob()[0].
        head=(base/"HEAD").read_bytes()
        pages=list(base.glob("receipt-*.tbp"))
        live=[p for p in pages if p.stem.rsplit("-",1)[-1].encode("ascii") in head]
        stale=[p for p in pages if p not in live]
        assert len(live)==direct["verified_pages"] and stale,(live,stale,direct)
        def corrupt(page):
            original=page.read_bytes()
            page.write_bytes(original[:-1]+bytes([original[-1]^1]))
            return original
        # An obsolete immutable page must not affect the currently pinned receipt set.
        page=stale[0]
        original=corrupt(page)
        try: assert successful()==expected
        finally: page.write_bytes(original)
        # A referenced page must fail verification, on every filesystem.
        for page in live:
            original=corrupt(page)
            try:
                status,cache,problem=request(url)
                assert (status,cache,problem.get("code"))==(500,"no-store","verification_failed"),(status,cache,problem)
                assert str(base) not in json.dumps(problem)
            finally: page.write_bytes(original)
        assert successful()==expected
    with (base/"READERS").open("rb") as pin:
        fcntl.flock(pin,fcntl.LOCK_EX|fcntl.LOCK_NB)
        direct_timeout=subprocess.run([binary,"dataset-write-receipt-preflight",base,"--expect-version",version,
                 "--timeout-ms","25"],capture_output=True,timeout=5)
        assert direct_timeout.returncode==1 and not direct_timeout.stdout and b"receipt preflight timed out" in direct_timeout.stderr
        fcntl.flock(pin,fcntl.LOCK_UN)
    with serving(binary,base,False,**opts,dataset_verify_address_space_mib=256,timeout_ms=200) as url:
        with (base/"READERS").open("rb") as pin:
            fcntl.flock(pin,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                status,cache,problem=request(url)
                assert (status,cache,problem["code"])==(504,"no-store","timeout")
            finally: fcntl.flock(pin,fcntl.LOCK_UN)
    assert {p.name:p.read_bytes() for p in base.iterdir() if p.is_file()}==before
    print("Receipt preflight is operator-only, exact, bounded and read-only")


def managed_verification_http(binary, directory):
    from triplebit_http import Client, DatasetVerification, ServiceError
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint, Problem, decode_verification_receipt

    base = directory / "verification-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    stale = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    iri = "https://example.test/verify%2F+&name#北京"
    graph = f"<{iri}>"
    data = f"CREATE GRAPH {graph}; INSERT DATA {{ GRAPH {graph} {{ " + "".join(
        f"<urn:verify:s:{i}> <urn:verify:p> <urn:verify:o:{i}> .\n" for i in range(65536)
    ) + "} }"
    subprocess.run([binary, "dataset-update", base, "-"], input=data.encode(), check=True)
    subprocess.run([binary, "dataset-update", base, "-"],
                   input=f"INSERT DATA {{ GRAPH {graph} {{ <urn:wal> <urn:p> <urn:o> }} }}".encode(), check=True)
    wal, = base.glob("*.txn")
    version = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor")}
    config = directory / "verification-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    config.chmod(0o600)
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(config))
    route = "/v1/maintenance/verify"
    whole = route + "?" + urlencode({"version": version})
    target = route + "?" + urlencode({"graph": iri, "version": version})
    default = route + "?" + urlencode({"graph": "DEFAULT", "version": version})
    target_count = target + "&with_triple_count=true"
    default_count = default + "&with_triple_count=true"

    def request_once(url, path=target, role="operator", method="GET", body=None, ident=None):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=12)
        try:
            headers = {} if role is None else {"Authorization": "Bearer " + tokens[role]}
            if ident is not None:
                headers["X-TripleBit-Query-ID"] = ident
            c.request(method, path, body, headers)
            r = c.getresponse()
            return r.status, r.getheader("Cache-Control"), json.loads(r.read())
        finally:
            c.close()

    def request(*args, allow_busy=False, **kwargs):
        # A completed response can reach the client before the handler
        # releases its verifier/admission slots. Retry only explicit
        # pre-execution busy refusals; the deliberate concurrent probe below
        # must observe the original response without retrying.
        def attempt():
            result = request_once(*args, **kwargs)
            if not allow_busy and result[0] == 503 and result[2].get("code") == "busy":
                raise ServiceError(503, "busy", "verification admission busy")
            return result
        return with_busy_retry(attempt)[0]

    def verify(client, **kwargs):
        return with_busy_retry(lambda: client.verify_dataset(**kwargs))[0]

    with serving(binary, base, False, **opts) as url:
        assert request(url)[0] == 404
    if not sys.platform.startswith("linux"):
        try:
            Endpoint(binary, base, dataset_verify_address_space_mib=256, **opts)
        except ValueError as error:
            assert "requires Linux" in str(error)
        else:
            raise AssertionError("non-Linux verification enabled")
        return
    for invalid_options in ({"dataset": True}, {"dataset": False, "auth_policy": opts["auth_policy"]},
                            {"dataset": True, "dataset_disk_reads": True, "fixed_catalog_version": version,
                             "auth_policy": opts["auth_policy"]}):
        try:
            Endpoint(binary, base, dataset_verify_address_space_mib=256, **invalid_options)
        except ValueError:
            pass
        else:
            raise AssertionError("verification enabled outside authenticated unrestricted managed catalog")
    for budget in (0, True, 31, 4097):
        try:
            Endpoint(binary, base, dataset_verify_address_space_mib=budget, **opts)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid verification budget")

    before = {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}
    expected_whole = {"status": "verified", "scope": "dataset", "version": version, "graphs": 2}
    expected_graph = {"status": "verified", "scope": "single_graph", "version": version, "graph": iri}
    with serving(binary, base, False, dataset_verify_address_space_mib=256, **opts) as url:
        assert request(url, role=None)[0] == 401
        for role in ("read", "write", "receipt_monitor"):
            assert request(url, role=role)[0] == 403
        assert request(url, method="POST")[0] == 404
        assert request(url, body=b"x")[0] == 400
        assert request(url, ident="bad/id")[0] == 400
        assert request(url, ident="")[0] == 400
        for query in ("", "graph=DEFAULT", "version=bad", "version="+version+"&version="+version,
                      "version="+version+"&graph=relative", "version="+version+"&unknown=1"):
            assert request(url, route + "?" + query)[0] == 400, query
        for path in (whole + "&with_triple_count=true",target + "&with_triple_count=false",
                     target_count + "&with_triple_count=true",target + "&with_triple_count=",
                     "/v1/maintenance/receipt-preflight?version=" + version + "&with_triple_count=true",
                     "/v1/maintenance/receipt-segment-status?version=" + version + "&with_triple_count=true"):
            assert request(url,path)[0] == 400,path
        assert request(url, whole) == (200, "no-store", expected_whole)
        assert request(url, target) == (200, "no-store", expected_graph)
        assert request(url, default) == (200, "no-store", {**expected_graph, "graph": None})
        assert request(url, target_count) == (200,"no-store",{**expected_graph,"triples":65537})
        assert request(url, default_count) == (200,"no-store",{**expected_graph,"graph":None,"triples":0})
        assert request(url, target_count, role="read")[0] == 403
        assert request(url, route + "?" + urlencode({"version": stale}))[2]["code"] == "stale_dataset"
        assert request(url, route + "?" + urlencode({"version": version, "graph": "urn:missing"}))[2]["code"] == "graph_not_found"
        raw = wal.read_bytes()
        wal.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        try:
            for path in (whole, target, target_count):
                status, cache, problem = request(url, path)
                assert (status, cache, problem["code"]) == (500, "no-store", "verification_failed")
                assert str(base) not in json.dumps(problem)
            assert request(url, default_count) == (200,"no-store",{**expected_graph,"graph":None,"triples":0})
            assert request(url, route + "?" + urlencode({"version": stale, "graph": iri}))[0] == 409
        finally:
            wal.write_bytes(raw)
        # Hold the real reader gate, observe the active operator query, reject
        # a second verification, then cancel the exact identified first read.
        client = Client(url, token=tokens["operator"])
        assert verify(client, version=version) == DatasetVerification(version, "dataset", graphs=2)
        assert verify(client, version=version, graph=iri) == DatasetVerification(version, "single_graph", iri)
        assert verify(client, version=version, graph="DEFAULT") == DatasetVerification(version, "single_graph")
        assert verify(client, version=version, graph=iri, with_triple_count=True) == DatasetVerification(version,"single_graph",iri,triples=65537)
        assert verify(client, version=version, graph="DEFAULT", with_triple_count=True).triples == 0
        expect_error(lambda: Client(url, token=tokens["read"]).verify_dataset(version=version), 403, "forbidden")
        expect_error(lambda: verify(client, version=stale), 409, "stale_dataset")
        for bad in ({"version": "bad"}, {"version": version, "graph": "relative"},
                    {"version": version, "query_id": "invalid/id"},
                    {"version": version,"with_triple_count":True},
                    {"version": version,"graph":iri,"with_triple_count":1}):
            with patch.object(client, "_request", side_effect=AssertionError("invalid argument reached transport")):
                try:
                    client.verify_dataset(**bad)
                except ValueError:
                    pass
                else:
                    raise AssertionError("invalid verification argument accepted")
        with patch.object(client, "_request", return_value=("application/json", json.dumps({**expected_whole,"graphs":True}))):
            expect_error(lambda: client.verify_dataset(version=version), 200, "response_format")
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with ThreadPoolExecutor(max_workers=1) as work:
                pending = work.submit(verify, client, version=version, graph=iri, query_id="verify-active")
                deadline = time.monotonic() + 5
                while not any(q.id == "verify-active" and q.state == "running" for q in client.list_queries()):
                    assert time.monotonic() < deadline
                    time.sleep(0.01)
                busy = request(url, default, allow_busy=True)
                assert (busy[0], busy[2]["code"]) == (503, "busy")
                client.cancel("verify-active")
                expect_error(lambda: pending.result(timeout=5), 409, "query_cancelled")
        assert request(url, target) == (200, "no-store", expected_graph)
    # Bounded exact live-WAL verification now handles the original workload
    # at 64 MiB. Retain a genuine memory refusal using the lexical fallback,
    # not a stale assumption that this earlier graph must exhaust memory.
    with serving(binary, base, False, dataset_verify_address_space_mib=64, **opts) as url:
        assert request(url, whole) == (200, "no-store", expected_whole)
        assert request(url, target) == (200, "no-store", expected_graph)
    from live_wal_verify import replace_batches
    original_wal = wal.read_bytes()
    large = replace_batches(original_wal, [(1, '<urn:large> <urn:p> "' + "x"*(12*1024*1024) + '" .\n')])
    try:
        wal.write_bytes(large)
        with serving(binary, base, False, dataset_verify_address_space_mib=256, **opts) as url:
            assert request(url, target) == (200, "no-store", expected_graph)
        def check_small_budget():
            with serving(binary, base, False, dataset_verify_address_space_mib=32, **opts) as url:
                status, cache, problem = request(url, whole)
                if (status, cache, problem.get("code")) != (422, "no-store", "memory_budget"):
                    # Keep native diagnostics off the HTTP response, but
                    # preserve the exact failing synthetic CLI probe in CI.
                    native = subprocess.run([binary, "dataset-verify", base, "--expect-version", version,
                                             "--address-space-mib", "32", "--timeout-ms", "5000"],
                                            capture_output=True, text=True, timeout=10)
                    raise AssertionError((status, problem, native.returncode, native.stderr))
                assert request(url, default)[0] == 200
        check_small_budget()
        # A subprocess's default pthread stack can depend on inherited
        # RLIMIT_STACK. The same 32-MiB verification must not fail before
        # opening a tiny unaffected graph merely because that default is
        # larger than the cap. Raising it in this fixture affects only new
        # child processes and is immediately reverted.
        import resource
        previous_stack = resource.getrlimit(resource.RLIMIT_STACK)
        large_stack = 64 * 1024 * 1024
        if previous_stack[1] == resource.RLIM_INFINITY or previous_stack[1] >= large_stack:
            try:
                resource.setrlimit(resource.RLIMIT_STACK, (large_stack, previous_stack[1]))
                check_small_budget()
                with serving(binary, base, False, dataset_verify_address_space_mib=32,
                             timeout_ms=100, **opts) as url:
                    with (base / "READERS").open("rb") as pin:
                        fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        status, cache, problem = request(url, default)
                        assert (status, cache, problem["code"]) == (504, "no-store", "timeout")
            finally:
                resource.setrlimit(resource.RLIMIT_STACK, previous_stack)
    finally:
        wal.write_bytes(original_wal)
    with serving(binary, base, False, dataset_verify_address_space_mib=256, timeout_ms=100, **opts) as url:
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            status, cache, problem = request(url, target)
            assert (status, cache, problem["code"]) == (504, "no-store", "timeout")
    assert {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()} == before
    for malformed in (json.dumps({**expected_graph, "version": stale}), json.dumps(expected_whole),
                      '{"status":"verified","status":"verified","scope":"single_graph","version":"'+version+'","graph":null}'):
        try:
            decode_verification_receipt(malformed, iri, version)
        except Problem as error:
            assert error.status == 500 and error.code == "engine_error"
        else:
            raise AssertionError("malformed verification receipt accepted")
    with_count = {**expected_graph,"triples":2**64-1}
    assert decode_verification_receipt(json.dumps(with_count),iri,version,True)==with_count
    for value in (-1,2**64,True,1.0,"1"):
        try:decode_verification_receipt(json.dumps({**with_count,"triples":value}),iri,version,True)
        except Problem as error:assert error.code=="engine_error"
        else:raise AssertionError("invalid exact count accepted")
    for malformed in (json.dumps(expected_graph),json.dumps({**with_count,"extra":1})):
        try:decode_verification_receipt(malformed,iri,version,True)
        except Problem as error:assert error.code=="engine_error"
        else:raise AssertionError("missing or extra count receipt field accepted")
    print("Opt-in operator verification enforces process memory, deadline, scope, exact version and cancellable admission without writes")


def managed_graph_health_http(binary, directory):
    from triplebit_http import Client, GraphReadiness
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    base = directory / "graph-health-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    stale = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    iri = "https://example.test/health%2F+&name#北京"
    subprocess.run([binary, "dataset-update", base, "-"], input=f"CREATE GRAPH <{iri}>".encode(), check=True)
    subprocess.run([binary, "dataset-update", base, "-"],
                   input=f"INSERT DATA {{ GRAPH <{iri}> {{ <urn:a> <urn:p> <urn:o> }} }}".encode(), check=True)
    named_wal, = base.glob("delta-*.txn")
    subprocess.run([binary, "dataset-update", base, "-"], input=b"INSERT DATA { <urn:def> <urn:p> <urn:o> }", check=True)
    default_wal, = set(base.glob("delta-*.txn")) - {named_wal}
    version = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    before = {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor", "scoped")}
    config = directory / "graph-health-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(tokens[role].encode()).hexdigest()}
        for role in ("operator", "read", "write", "receipt_monitor")]}))
    config.chmod(0o600)
    route = "/v1/maintenance/health"
    target = route + "?" + urlencode({"graph": iri, "version": version})

    def request(url, path=target, role="operator", method="GET", body=None):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=6)
        try:
            c.request(method, path, body, {} if role is None else {"Authorization": "Bearer " + tokens[role]})
            r = c.getresponse()
            return r.status, r.getheader("Cache-Control"), json.loads(r.read())
        finally:
            c.close()

    with serving(binary, base, False, dataset=True) as url:
        assert request(url, role=None)[0] == 404
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(config))
    with serving(binary, base, False, **opts) as url:
        assert request(url, role=None)[0] == 401
        for role in ("read", "write", "receipt_monitor"):
            assert request(url, role=role)[0] == 403
        assert request(url, method="POST")[0] == 404
        assert request(url, body=b"x")[0] == 400
        for query in ("", "graph=relative", "graph=DEFAULT&graph=DEFAULT", "graph=DEFAULT&version=bad",
                      "graph=DEFAULT&unknown=1", "graph=urn%3Abad%ZZ"):
            assert request(url, route + "?" + query)[0] == 400, query
        expected = json.loads(subprocess.check_output(
            [binary, "dataset-health", base, "--graph", "<" + iri + ">", "--expect-version", version]))
        assert request(url) == (200, "no-store", expected)
        client = Client(url, token=tokens["operator"])
        assert client.graph_health(iri, version=version) == GraphReadiness(iri, True, version=version, wal_segments=1)
        assert client.graph_health() == GraphReadiness(None, True, version=version, wal_segments=1)
        assert client.graph_health("urn:missing") == GraphReadiness("urn:missing", False, reason="metadata_unavailable")
        expect_error(lambda: Client(url, token=tokens["read"]).graph_health(), 403, "forbidden")
        expect_error(lambda: client.graph_health(iri, version=stale), 409, "stale_dataset")
        # Failure in another graph must not affect the requested graph or
        # be mistaken for whole-dataset readiness.
        held = default_wal.with_suffix(".held")
        default_wal.rename(held)
        try:
            assert client.graph_health(iri, version=version).ready
            assert client.graph_health() == GraphReadiness(None, False, reason="metadata_unavailable")
            assert request(url, "/v1/ready")[0] == 503
            expect_error(lambda: client.graph_health(iri, version=stale), 409, "stale_dataset")
        finally:
            held.rename(default_wal)
        held = named_wal.with_suffix(".held")
        named_wal.rename(held)
        try:
            assert client.graph_health(iri) == GraphReadiness(iri, False, reason="metadata_unavailable")
            assert client.graph_health().ready
        finally:
            held.rename(named_wal)
        # Lock the metadata reader gate to exercise the scoped probe budget.
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert client.graph_health(iri) == GraphReadiness(iri, False, reason="probe_timeout")
        for malformed in ({**expected, "graph": None}, {**expected, "version": "1-1"},
                          {**expected, "wal_segments": True}, {**expected, "reason": "probe_failed"}):
            with patch.object(client, "_request", return_value=(200, "application/json", json.dumps(malformed))):
                expect_error(lambda: client.graph_health(iri, version=version), 200, "response_format")
        with patch.object(client, "_request", return_value=(503, "application/json",
                json.dumps({**expected, "status": "not_ready", "reason": "metadata_unavailable"}))):
            expect_error(lambda: client.graph_health(iri), 503, "response_format")
        assert request(url) == (200, "no-store", expected)
    # Scoped and fixed-catalog credentials must not bypass their own boundary.
    scoped = directory / "graph-health-scoped.json"
    scoped.write_text(json.dumps({"version": 3, "tokens": [{
        "role": "read", "principal_id": "scoped", "graph_iri": iri,
        "sha256": hashlib.sha256(tokens["scoped"].encode()).hexdigest()}]}))
    scoped.chmod(0o600)
    with serving(binary, base, False, dataset=True, auth_policy=AuthPolicy.load(scoped)) as url:
        assert request(url, role="scoped")[0] == 403
    with serving(binary, base, False, **opts, dataset_disk_reads=True, fixed_catalog_version=version) as url:
        assert request(url)[0] == 404
    # Simulate an occupied global readiness gate; no waiting or second probe.
    def busy_endpoint(*args, **kwargs):
        endpoint = Endpoint(*args, **kwargs)
        endpoint._readiness_lock.acquire()
        return endpoint
    with serving(binary, base, False, endpoint=busy_endpoint, **opts) as url:
        assert Client(url, token=tokens["operator"]).graph_health(iri) == GraphReadiness(iri, False, reason="probe_busy")
    assert {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()} == before
    print("Operator selected-graph health is versioned, independent, bounded and read-only")


def managed_graph_info_http(binary, directory):
    from triplebit_http import Client, GraphInfo, ServiceError
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    base = directory / "graph-info-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    stale = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    iri = "https://example.test/info%2F+&name#北京"
    subprocess.run([binary, "dataset-update", base, "-"], input=f"CREATE GRAPH <{iri}>; CREATE GRAPH <urn:empty>".encode(), check=True)
    subprocess.run([binary, "dataset-update", base, "-"], input=(
        f"INSERT DATA {{ GRAPH <{iri}> {{ <urn:a> <urn:p> <urn:o> . <urn:b> <urn:p> <urn:o> }} }}").encode(), check=True)
    named_wal, = base.glob("delta-*.txn")
    subprocess.run([binary, "dataset-update", base, "-"], input=(
        f"DELETE DATA {{ GRAPH <{iri}> {{ <urn:b> <urn:p> <urn:o> }} }}; "
        f"INSERT DATA {{ GRAPH <{iri}> {{ <urn:c> <urn:p> <urn:o> }} }}").encode(), check=True)
    subprocess.run([binary, "dataset-update", base, "-"], input=b"INSERT DATA { <urn:def> <urn:p> <urn:o> }", check=True)
    version = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    before = {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor", "scoped")}
    config = directory / "graph-info-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(tokens[role].encode()).hexdigest()}
        for role in ("operator", "read", "write", "receipt_monitor")]}))
    config.chmod(0o600)
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(config))
    route = "/v1/maintenance/info"
    def path(graph, pin=version):
        return route + "?" + urlencode({"graph": graph, "version": pin})

    def request(url, target=None, role="operator", method="GET", body=None, ident=None, allow_busy=False):
        def call():
            c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=12)
            try:
                headers = {} if role is None else {"Authorization": "Bearer " + tokens[role]}
                if ident is not None:
                    headers["X-TripleBit-Query-ID"] = ident
                c.request(method, target if target is not None else path(iri), body, headers)
                r = c.getresponse()
                response = r.status, r.getheader("Cache-Control"), json.loads(r.read())
                if not allow_busy and response[0] == 503 and response[2].get("code") == "busy":
                    raise ServiceError(503, "busy", "graph info admission busy")
                return response
            finally:
                c.close()
        return with_busy_retry(call)[0]

    def info(client, graph=iri, pin=version, **kw):
        return with_busy_retry(lambda: client.graph_info(graph, version=pin, **kw))[0]

    expected = {"scope": "single_graph", "version": version, "graph": iri, "triples": 2, "wal_segments": 2}
    with serving(binary, base, False, dataset=True) as url:
        assert request(url, role=None)[0] == 404
    with serving(binary, base, False, **opts) as url:
        assert request(url, role=None)[0] == 401
        for role in ("read", "write", "receipt_monitor"):
            assert request(url, role=role)[0] == 403
        assert request(url, method="POST")[0] == 404
        assert request(url, body=b"x")[0] == 400
        assert request(url, ident="bad/id")[0] == 400
        for query in ("", "graph=DEFAULT", "version="+version, "graph=DEFAULT&version=bad",
                      "graph=DEFAULT&graph=DEFAULT&version="+version, "graph=urn%3Abad%ZZ&version="+version):
            assert request(url, route+"?"+query)[0] == 400, query
        assert request(url) == (200, "no-store", expected)
        assert request(url, path("DEFAULT")) == (200, "no-store", {**expected, "graph": None, "triples": 1, "wal_segments": 1})
        assert request(url, path("urn:empty")) == (200, "no-store", {**expected, "graph": "urn:empty", "triples": 0, "wal_segments": 0})
        assert request(url, path("urn:missing"))[2]["code"] == "graph_not_found"
        assert request(url, path(iri, stale))[2]["code"] == "stale_dataset"
        client = Client(url, token=tokens["operator"])
        assert info(client) == GraphInfo(iri, version, 2, 2)
        assert info(client, "DEFAULT") == GraphInfo(None, version, 1, 1)
        assert info(client, "urn:empty") == GraphInfo("urn:empty", version, 0, 0)
        expect_error(lambda: Client(url, token=tokens["read"]).graph_info(iri, version=version), 403, "forbidden")
        for malformed in ({**expected, "triples": True}, {**expected, "wal_segments": -1},
                          {**expected, "version": stale}, {**expected, "graph": None},
                          {**expected, "triples": 2**64}, {**expected, "extra": 1}):
            with patch.object(client, "_request", return_value=("application/json", json.dumps(malformed))):
                expect_error(lambda: client.graph_info(iri, version=version), 200, "response_format")
        with patch.object(client, "_request", return_value=("application/json", json.dumps(expected)[:-1]+',"triples":2}')):
            expect_error(lambda: client.graph_info(iri, version=version), 200, "response_format")
        raw = named_wal.read_bytes()
        named_wal.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        try:
            status, cache, problem = request(url)
            assert (status, cache, problem["code"]) == (500, "no-store", "engine_error")
            assert str(base) not in json.dumps(problem)
            assert info(client, "DEFAULT") == GraphInfo(None, version, 1, 1)
            assert request(url, path(iri, stale))[0] == 409
        finally:
            named_wal.write_bytes(raw)
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with ThreadPoolExecutor(max_workers=1) as work:
                pending = work.submit(info, client, query_id="graph-info-active")
                deadline = time.monotonic() + 5
                while not any(q.id == "graph-info-active" and q.state == "running" for q in client.list_queries()):
                    assert time.monotonic() < deadline
                    time.sleep(0.01)
                busy = request(url, path("DEFAULT"), allow_busy=True)
                assert (busy[0], busy[2]["code"]) == (503, "busy")
                client.cancel("graph-info-active")
                expect_error(lambda: pending.result(timeout=5), 409, "query_cancelled")
        assert info(client) == GraphInfo(iri, version, 2, 2)
    with serving(binary, base, False, timeout_ms=150, **opts) as url:
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            status, cache, error = request(url)
            assert (status, cache, error["code"]) == (504, "no-store", "timeout")
    scoped = directory / "graph-info-scoped.json"
    scoped.write_text(json.dumps({"version": 3, "tokens": [{
        "role": "read", "principal_id": "scoped", "graph_iri": iri,
        "sha256": hashlib.sha256(tokens["scoped"].encode()).hexdigest()}]}))
    scoped.chmod(0o600)
    with serving(binary, base, False, dataset=True, auth_policy=AuthPolicy.load(scoped)) as url:
        assert request(url, role="scoped")[0] == 403
    with serving(binary, base, False, **opts, dataset_disk_reads=True, fixed_catalog_version=version) as url:
        assert request(url)[0] == 404
    assert {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()} == before
    print("Operator graph info counts post-WAL data with exact scope, version, bounded admission and no writes")


def managed_shacl_http(binary, directory):
    from triplebit_http import Client, ShaclReport, ShaclViolation
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.shacl import decode_shacl_report
    from triplebit_http.server import Endpoint

    base = directory / "shacl-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    stale = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    good = "https://example.test/graph%2F+&good#北京"
    shapes = "urn:rules"
    subprocess.run([binary, "dataset-update", base, "-"], input=f"""
        PREFIX sh: <http://www.w3.org/ns/shacl#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        INSERT DATA {{
          <urn:focus> <urn:other> <urn:value> ; a <urn:Order> .
          <urn:outerFocus> <urn:child> <urn:focus> .
          <urn:focus> <urn:measurement> "nan"^^<http://www.w3.org/2001/XMLSchema#float> ;
              <urn:stamp> "2026-12-25T00:00:00"^^<http://www.w3.org/2001/XMLSchema#dateTimeStamp> .
          <urn:focus> <urn:choice> "7"^^<http://www.w3.org/2001/XMLSchema#integer> .
          GRAPH <{good}> {{ <urn:focus> <urn:choice> "yes" . }}
          GRAPH <{good}> {{ <urn:focus> <urn:required> <urn:value> ; a <urn:Order> . <urn:outerFocus> <urn:child> <urn:focus> .
            <urn:focus> <urn:measurement> "1e999"^^<http://www.w3.org/2001/XMLSchema#float> ;
                <urn:stamp> "2026-12-25T00:00:00+14:00"^^<http://www.w3.org/2001/XMLSchema#dateTimeStamp> . }}
          GRAPH <urn:floating> {{
            <urn:measurementShape> sh:targetSubjectsOf <urn:measurement> ; sh:path <urn:measurement> ;
                sh:datatype <http://www.w3.org/2001/XMLSchema#float> .
          }}
          GRAPH <urn:timestamp> {{
            <urn:stampShape> sh:targetSubjectsOf <urn:stamp> ; sh:path <urn:stamp> ;
                sh:datatype <http://www.w3.org/2001/XMLSchema#dateTimeStamp> .
          }}
          GRAPH <{shapes}> {{
            <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:minCount 1 .
          }}
          GRAPH <urn:invalid> {{
            <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:hasValue [ ] .
          }}
          GRAPH <urn:disabled> {{
            <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:minCount 1 ; sh:deactivated true .
          }}
          GRAPH <urn:form> {{
            <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:minCount 1 ;
              sh:name "Required"@en ; sh:description "Explicit required value" ; sh:order 1 ; sh:defaultValue <urn:value> .
          }}
          GRAPH <urn:disjunction> {{
            <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:or <urn:choiceList> .
            <urn:choiceList> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:stringLeaf>;
                <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <urn:choiceRest> .
            <urn:choiceRest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:iriLeaf>;
                <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
            <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
            <urn:iriLeaf> sh:nodeKind sh:IRI .
          }}
          GRAPH <urn:logical> {{
            <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:and <urn:choiceList>; sh:xone <urn:choiceList> .
            <urn:choiceList> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:stringLeaf>;
                <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <urn:choiceRest> .
            <urn:choiceRest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:literalLeaf>;
                <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
            <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
            <urn:literalLeaf> sh:nodeKind sh:Literal .
          }}
          GRAPH <urn:negation> {{
            <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:not <urn:stringLeaf> .
            <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
          }}
          GRAPH <urn:qualifiedMany> {{ <urn:focus> <urn:choice> "a", "b" . }}
          GRAPH <urn:qualified> {{
            <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>;
              sh:qualifiedValueShape <urn:stringLeaf>; sh:qualifiedMinCount 1; sh:qualifiedMaxCount 1 .
            <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
          }}
          GRAPH <urn:qualifiedDisjoint> {{
            <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>;
              sh:qualifiedValueShape <urn:literalLeaf>; sh:qualifiedMinCount 1; sh:qualifiedValueShapesDisjoint true .
            <urn:sibling> sh:path <urn:choice>; sh:qualifiedValueShape <urn:stringLeaf>; sh:qualifiedMinCount 0 .
            <urn:parent> sh:property <urn:choiceRule>, <urn:sibling> .
            <urn:literalLeaf> sh:nodeKind sh:Literal .
            <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
          }}
          GRAPH <urn:nodeRules> {{
            <urn:nodeRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:node <urn:nested> .
            <urn:nested> sh:property <urn:fieldRule> .
            <urn:fieldRule> sh:path [ sh:inversePath <urn:nodeLink> ]; sh:minCount 1 .
          }}
          GRAPH <{good}> {{ <urn:owner> <urn:nodeLink> "yes" . }}
          GRAPH <urn:messages> {{
            <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:minCount 1 ;
                sh:message "Required"@en, "必填"@zh ; sh:severity sh:Warning .
          }}
          GRAPH <urn:implicit> {{
            <urn:Order> a rdfs:Class, sh:NodeShape ; sh:property <urn:property> .
            <urn:property> sh:path <urn:required> ; sh:minCount 1 .
          }}
          GRAPH <urn:nested> {{
            <urn:rootShape> sh:targetNode <urn:outerFocus> ; sh:property <urn:parentShape> .
            <urn:parentShape> sh:path <urn:child> ; sh:property <urn:property> .
            <urn:property> sh:path <urn:required> ; sh:minCount 1 .
          }}
          GRAPH <urn:invalid-disabled> {{
            <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:minCount 1 ; sh:deactivated true, false .
          }}
        }}""".encode(), check=True)
    version = json.loads(subprocess.check_output([binary, "dataset-list", base, "--json"]))["version"]
    before = {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor", "scoped")}
    config = directory / "shacl-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(tokens[role].encode()).hexdigest()}
        for role in ("operator", "read", "write", "receipt_monitor")]}))
    config.chmod(0o600)
    route = "/v1/maintenance/validate"

    def target(data="DEFAULT", rules=shapes, pin=version):
        return route + "?" + urlencode({"data": data, "shapes": rules, **({"version": pin} if pin else {})})

    def request(url, path=None, role="operator", method="GET", body=None):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=6)
        try:
            c.request(method, path or target(), body, {} if role is None else {"Authorization": "Bearer " + tokens[role]})
            r = c.getresponse()
            return r.status, r.getheader("Cache-Control"), json.loads(r.read())
        finally:
            c.close()

    def native(data, code):
        result = subprocess.run([binary, "dataset-validate", base, data, "<" + shapes + ">",
                                 "--expect-version", version, "--graph-memory-mib", "1"], capture_output=True)
        assert result.returncode == code, result.stderr
        return json.loads(result.stdout)

    failed, passed = native("DEFAULT", 3), native("<" + good + ">", 0)
    assert not failed["conforms"] and len(failed["results"]) == 1
    assert passed["conforms"] and not passed["results"]
    with serving(binary, base, False, dataset=True) as url:
        assert request(url, role=None)[:2] == (404, "no-store")
    # Normal successful validation launches a bounded native child. Allow
    # ordinary process startup on slow/shared CI hosts; the deliberately
    # blocked-reader deadline is tested separately at the original 350 ms.
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(config), timeout_ms=3000)
    with serving(binary, base, False, **opts) as url:
        assert request(url, role=None)[:2] == (401, "no-store")
        for role in ("read", "write", "receipt_monitor"):
            assert request(url, role=role)[:2] == (403, "no-store")
        assert request(url, method="POST")[0] == 404
        assert request(url, body=b"x")[:2] == (400, "no-store")
        for query in ("", "data=DEFAULT", "data=relative&shapes=urn:rules", "data=DEFAULT&shapes=DEFAULT",
                      "data=urn:rules&shapes=urn:rules", "data=DEFAULT&shapes=urn:rules&version=bad",
                      "data=DEFAULT&shapes=urn:rules&data=DEFAULT", "data=DEFAULT&shapes=urn%ZZ"):
            assert request(url, route + "?" + query)[:2] == (400, "no-store"), query
        assert request(url) == (200, "no-store", failed)
        assert request(url, target(rules="urn:disabled")) == (200, "no-store", {
            **failed, "shapes_graph": "urn:disabled", "conforms": True, "results": []})
        assert request(url, target(rules="urn:invalid-disabled"))[:2] == (400, "no-store")
        assert request(url, target(rules="urn:form")) == (200, "no-store", {**failed, "shapes_graph": "urn:form"})
        assert request(url, target(good)) == (200, "no-store", passed)
        assert request(url, target(good, pin=None)) == (200, "no-store", passed)
        client = Client(url, token=tokens["operator"])
        expected = ShaclViolation("<urn:property>", "<urn:focus>", "<urn:required>", "minCount", count=0, bound=1)
        assert client.validate_shacl("DEFAULT", shapes, version=version) == ShaclReport(False, version, None, shapes, (expected,))
        assert request(url, target(rules="urn:implicit")) == (200, "no-store", {**failed, "shapes_graph": "urn:implicit"})
        assert client.validate_shacl("DEFAULT", "urn:implicit", version=version) == ShaclReport(
            False, version, None, "urn:implicit", (expected,))
        assert client.validate_shacl(good, "urn:implicit", version=version) == ShaclReport(
            True, version, good, "urn:implicit", ())
        assert request(url, target(rules="urn:nested")) == (200, "no-store", {**failed, "shapes_graph": "urn:nested"})
        assert client.validate_shacl("DEFAULT", "urn:nested", version=version) == ShaclReport(
            False, version, None, "urn:nested", (expected,))
        assert client.validate_shacl(good, "urn:nested", version=version) == ShaclReport(
            True, version, good, "urn:nested", ())
        messages = ('"Required"@en', '"必填"@zh')
        assert request(url, target(rules="urn:messages")) == (200, "no-store", {
            **failed, "shapes_graph": "urn:messages", "results": [dict(failed["results"][0], messages=list(messages), severity="<http://www.w3.org/ns/shacl#Warning>")]})
        from dataclasses import replace
        assert client.validate_shacl("DEFAULT", "urn:messages", version=version) == ShaclReport(
            False, version, None, "urn:messages", (replace(expected, messages=messages, severity="<http://www.w3.org/ns/shacl#Warning>"),))
        assert client.validate_shacl(good, shapes) == ShaclReport(True, version, good, shapes, ())
        floating = ShaclViolation("<urn:measurementShape>", "<urn:focus>", "<urn:measurement>", "datatype",
                                  value='"nan"^^<http://www.w3.org/2001/XMLSchema#float>',
                                  expected="<http://www.w3.org/2001/XMLSchema#float>")
        assert client.validate_shacl("DEFAULT", "urn:floating", version=version) == ShaclReport(
            False, version, None, "urn:floating", (floating,))
        assert client.validate_shacl(good, "urn:floating", version=version) == ShaclReport(
            True, version, good, "urn:floating", ())
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:floating", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:floating", version=version), 403, "forbidden")
        timestamp = ShaclViolation("<urn:stampShape>", "<urn:focus>", "<urn:stamp>", "datatype",
                                   value='"2026-12-25T00:00:00"^^<http://www.w3.org/2001/XMLSchema#dateTimeStamp>',
                                   expected="<http://www.w3.org/2001/XMLSchema#dateTimeStamp>")
        assert client.validate_shacl("DEFAULT", "urn:timestamp", version=version) == ShaclReport(
            False, version, None, "urn:timestamp", (timestamp,))
        assert client.validate_shacl(good, "urn:timestamp", version=version) == ShaclReport(
            True, version, good, "urn:timestamp", ())
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:timestamp", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:timestamp", version=version), 403, "forbidden")
        choice = ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "or",
                                value='"7"^^<http://www.w3.org/2001/XMLSchema#integer>', expected="<urn:choiceList>")
        assert client.validate_shacl("DEFAULT", "urn:disjunction", version=version) == ShaclReport(
            False, version, None, "urn:disjunction", (choice,))
        assert client.validate_shacl(good, "urn:disjunction", version=version) == ShaclReport(
            True, version, good, "urn:disjunction", ())
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:disjunction", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:disjunction", version=version), 403, "forbidden")
        conjunction = replace(choice, constraint="and")
        exclusive = replace(choice, constraint="xone", value='"yes"')
        assert client.validate_shacl("DEFAULT", "urn:logical", version=version) == ShaclReport(
            False, version, None, "urn:logical", (conjunction,))
        assert client.validate_shacl(good, "urn:logical", version=version) == ShaclReport(
            False, version, good, "urn:logical", (exclusive,))
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:logical", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:logical", version=version), 403, "forbidden")
        negated = replace(choice, constraint="not", value='"yes"', expected="<urn:stringLeaf>")
        assert client.validate_shacl("DEFAULT", "urn:negation", version=version) == ShaclReport(
            True, version, None, "urn:negation", ())
        assert client.validate_shacl(good, "urn:negation", version=version) == ShaclReport(
            False, version, good, "urn:negation", (negated,))
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:negation", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:negation", version=version), 403, "forbidden")
        nested = ShaclViolation("<urn:nodeRule>", "<urn:focus>", "<urn:choice>", "node",
                                value='"7"^^<http://www.w3.org/2001/XMLSchema#integer>', expected="<urn:nested>")
        assert client.validate_shacl("DEFAULT", "urn:nodeRules", version=version) == ShaclReport(
            False, version, None, "urn:nodeRules", (nested,))
        assert client.validate_shacl(good, "urn:nodeRules", version=version) == ShaclReport(
            True, version, good, "urn:nodeRules", ())
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:nodeRules", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:nodeRules", version=version), 403, "forbidden")
        q_min = ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "qualifiedMinCount",
                               count=0, bound=1, expected="<urn:stringLeaf>")
        q_max = replace(q_min, constraint="qualifiedMaxCount", count=2)
        assert client.validate_shacl("DEFAULT", "urn:qualified", version=version) == ShaclReport(
            False, version, None, "urn:qualified", (q_min,))
        assert client.validate_shacl(good, "urn:qualified", version=version) == ShaclReport(
            True, version, good, "urn:qualified", ())
        assert client.validate_shacl("urn:qualifiedMany", "urn:qualified", version=version) == ShaclReport(
            False, version, "urn:qualifiedMany", "urn:qualified", (q_max,))
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:qualified", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:qualified", version=version), 403, "forbidden")
        exclusive_count = replace(q_min, expected="<urn:literalLeaf>")
        assert client.validate_shacl("DEFAULT", "urn:qualifiedDisjoint", version=version) == ShaclReport(
            True, version, None, "urn:qualifiedDisjoint", ())
        assert client.validate_shacl(good, "urn:qualifiedDisjoint", version=version) == ShaclReport(
            False, version, good, "urn:qualifiedDisjoint", (exclusive_count,))
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:qualifiedDisjoint", version=stale), 409, "stale_dataset")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl(
            "DEFAULT", "urn:qualifiedDisjoint", version=version), 403, "forbidden")
        expect_error(lambda: client.validate_shacl("DEFAULT", shapes, version=stale), 409, "stale_dataset")
        expect_error(lambda: client.validate_shacl("urn:missing", shapes), 404, "graph_not_found")
        expect_error(lambda: client.validate_shacl("DEFAULT", "urn:invalid"), 400, "invalid_shacl")
        expect_error(lambda: Client(url, token=tokens["read"]).validate_shacl("DEFAULT", shapes), 403, "forbidden")
        malformed = [
            {**failed, "conforms": True}, {**failed, "conforms": 0}, {**failed, "version": stale},
            {**failed, "data_graph": good}, {**failed, "shapes_graph": good},
            {**failed, "results": [dict(failed["results"][0], count=True)]},
            {**failed, "results": [dict(failed["results"][0], bound=-1)]},
            {**failed, "results": [dict(failed["results"][0], unexpected="x")]},
            {**failed, "results": [dict(failed["results"][0], messages=[])]},
            {**failed, "results": [dict(failed["results"][0], severity=None)]},
            {**failed, "results": [dict(failed["results"][0], severity="not-an-iri")]},
            {**failed, "results": [dict(failed["results"][0], messages="x")]},
            {**failed, "results": [dict(failed["results"][0], messages=[1])]},
            {**failed, "results": [dict(failed["results"][0], messages=["x", "x"])]},
            {**failed, "results": [dict(failed["results"][0], constraint="unknown")]},
            {**failed, "results": [{}]}, {**failed, "results": "missing"},
        ]
        for kind in ("or", "and", "xone", "not", "node"):
            finding = {"shape": "<urn:r>", "focus": "<urn:f>", "path": None,
                       "constraint": kind, "value": "<urn:v>", "expected": "_:list"}
            doc = {**failed, "results": [finding]}
            assert decode_shacl_report(json.dumps(doc), data_graph=None,
                                       shapes_graph=shapes, version=version).results[0].expected == "_:list"
            for bad_head in ('"not-a-list"', "relative", None, "_:", "_:list\n"):
                malformed.append({**doc, "results": [{**finding, "expected": bad_head}]})
            malformed.append({**doc, "results": [{k: v for k, v in finding.items() if k != "expected"}]})
            if kind == "node":
                malformed.append({**doc, "results": [{**finding, "count": 1}]})
                malformed.append({**doc, "results": [{k: v for k, v in finding.items() if k != "value"}]})
        for kind, count, bound in (("qualifiedMinCount", 0, 2**64-1), ("qualifiedMaxCount", 2**64-1, 0)):
            row = {"shape":"<urn:r>","focus":"<urn:f>","path":"<urn:p>","constraint":kind,
                   "expected":"_:leaf","count":count,"bound":bound}
            doc = {**failed,"results":[row]}
            decoded = decode_shacl_report(json.dumps(doc), data_graph=None,
                                          shapes_graph=shapes, version=version).results[0]
            assert decoded.expected == "_:leaf" and decoded.count == count and decoded.bound == bound
            for invalid in (dict(row,count=bound), dict(row,count=True), dict(row,count=-1),
                            dict(row,bound=2**64), dict(row,expected='"literal"'), dict(row,expected=None),
                            dict(row,value="<urn:unexpected>"), {k:v for k,v in row.items() if k!="expected"}):
                malformed.append({**doc,"results":[invalid]})
        raw_reports = [json.dumps(x) for x in malformed] + ['{"version":"1-1",' + json.dumps(failed)[1:]]
        for raw in raw_reports:
            with patch.object(client, "_request", return_value=("application/json", raw)):
                expect_error(lambda: client.validate_shacl("DEFAULT", shapes, version=version), 200, "response_format")
        for data, rules, pin in (("relative", shapes, None), ("DEFAULT", "DEFAULT", None),
                                 (shapes, shapes, None), ("DEFAULT", shapes, "bad")):
            with patch.object(client, "_request", side_effect=AssertionError("invalid input reached transport")):
                try:
                    client.validate_shacl(data, rules, version=pin)
                except ValueError:
                    pass
                else:
                    raise AssertionError("invalid SHACL selectors accepted")
        try:
            Client(url).validate_shacl("DEFAULT", shapes)
        except ValueError:
            pass
        else:
            raise AssertionError("anonymous SDK validation unexpectedly sent")
        assert request(url, target(pin=stale))[:2] == (409, "no-store")
        assert request(url, target("urn:missing"))[:2] == (404, "no-store")
        assert request(url, target(rules="urn:invalid"))[:2] == (400, "no-store")
    with serving(binary, base, False, **{**opts, "timeout_ms": 350}) as url:
        client = Client(url, token=tokens["operator"])
        with (base / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            started = time.monotonic()
            timed = request(url)
            assert timed[:2] == (504, "no-store") and "results" not in timed[2], timed
            assert time.monotonic() - started < 2
            expect_error(lambda: client.validate_shacl("DEFAULT", shapes), 504, "timeout")
            blocked_floating = request(url, target(rules="urn:floating"))
            assert blocked_floating[:2] == (504, "no-store") and "results" not in blocked_floating[2], blocked_floating
            blocked_timestamp = request(url, target(rules="urn:timestamp"))
            assert blocked_timestamp[:2] == (504, "no-store") and "results" not in blocked_timestamp[2], blocked_timestamp
            blocked_choice = request(url, target(rules="urn:disjunction"))
            assert blocked_choice[:2] == (504, "no-store") and "results" not in blocked_choice[2], blocked_choice
    # A fresh ordinary-budget request must succeed after the reader lock
    # is released, with the original catalog and report unchanged.
    with serving(binary, base, False, **opts) as url:
        assert request(url) == (200, "no-store", failed)
    scoped = directory / "shacl-scoped.json"
    scoped.write_text(json.dumps({"version": 3, "tokens": [{
        "role": "read", "principal_id": "scoped", "graph_iri": good,
        "sha256": hashlib.sha256(tokens["scoped"].encode()).hexdigest()}]}))
    scoped.chmod(0o600)
    with serving(binary, base, False, dataset=True, auth_policy=AuthPolicy.load(scoped)) as url:
        assert request(url, role="scoped")[0] == 403
    with serving(binary, base, False, **opts, dataset_disk_reads=True, fixed_catalog_version=version) as url:
        assert request(url)[0] == 404

    class BadReceipt(Endpoint):
        def _managed_read(self, *args, **kwargs):
            return json.dumps(failed).encode(), 0

    with serving(binary, base, False, endpoint=BadReceipt, **opts) as url:
        assert request(url)[:2] == (500, "no-store")
    class BadFinding(Endpoint):
        def _managed_read(self, *args, **kwargs):
            return json.dumps({**failed, "results": [dict(failed["results"][0], count=True)]}).encode(), 3

    with serving(binary, base, False, endpoint=BadFinding, **opts) as url:
        assert request(url)[:2] == (500, "no-store")
    # Native wire forms (including nullable length and inverse-path metadata).
    common = {"shape": "<urn:shape>", "focus": "<urn:focus>", "path": "<urn:path>"}
    fields = [
        {"constraint": "minCount", "count": 0, "bound": 1},
        {"constraint": "maxCount", "count": 3, "bound": 2},
        {"constraint": "minLength", "value": "_:b", "length": None, "bound": 2},
        {"constraint": "maxLength", "value": '"abc"', "length": 3, "bound": 2},
        {"constraint": "uniqueLang", "language": "en", "count": 2},
        {"constraint": "hasValue", "expected": "<urn:value>"},
        {"constraint": "closed", "value": "<urn:value>"},
    ] + [{"constraint": k, "value": '"value"', "expected": "<urn:expected>"}
         for k in ("pattern", "minInclusive", "maxInclusive", "minExclusive", "maxExclusive", "equals",
                   "disjoint", "lessThan", "lessThanOrEquals", "languageIn", "in", "nodeKind", "datatype",
                   "class", "or")]
    fields[0]["inverse_predicate"] = "<urn:inverse>"
    for field in fields:
        if field["constraint"] in ("lessThan", "lessThanOrEquals"):
            field["comparison_value"] = '"comparison"'
    rows = [dict(common, **f) for f in fields]
    typed = decode_shacl_report(json.dumps({**failed, "results": rows}), data_graph=None, shapes_graph=shapes, version=version)
    assert typed.results == tuple(ShaclViolation(**row) for row in rows)
    assert {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()} == before
    print("Operator SHACL validation matches pinned native results, authorization and deadlines without writes")


def fixed_catalog_readiness(binary, directory):
    from triplebit_http import Client, DatasetReadiness
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    dataset = directory / "fixed-ready"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    token = json.loads(subprocess.check_output([binary, "dataset-health", dataset, "--with-version"]))["version"]
    options = dict(dataset=True, dataset_disk_reads=True, fixed_catalog_version=token)

    def probe(url, path, status, bearer=None):
        headers = {} if bearer is None else {"Authorization": "Bearer " + bearer}
        try:
            response = urlopen(Request(url + path, headers=headers), timeout=5)
        except HTTPError as error:
            response = error
        with response:
            assert response.code == status and response.headers.get("Cache-Control") == "no-store"
            return json.load(response)

    try:
        Endpoint(binary, dataset, dataset=True, fixed_catalog_readiness=True)
    except ValueError as error:
        assert "requires a fixed catalog version" in str(error)
    else:
        raise AssertionError("fixed readiness accepted without a version")
    with serving(binary, dataset, False, **options) as url:
        assert probe(url, "/v1/ready", 404)["code"] == "not_found"
        expect_error(Client(url).dataset_readiness, 404, "not_found")

    with serving(binary, dataset, False, fixed_catalog_readiness=True, **options) as url:
        expected = {"status": "ready", "check": "metadata", "graphs": 1,
                    "named_graphs": 0, "wal_segments": 0, "version": token}
        client = Client(url)
        assert probe(url, "/v1/ready", 200) == expected
        assert client.dataset_readiness() == DatasetReadiness(True, graphs=1, named_graphs=0,
                                                              wal_segments=0, version=token)
        assert probe(url, "/v1/metrics", 404)["code"] == "not_found"
        assert probe(url, "/v1/ready?unrelated=1", 404)["code"] == "not_found"
        base, = dataset.glob("graph-*.tb")
        displaced = base.with_suffix(".held")
        base.rename(displaced)
        try:
            assert probe(url, "/v1/ready", 503) == {
                "status": "not_ready", "check": "metadata", "reason": "metadata_unavailable"}
            assert client.dataset_readiness() == DatasetReadiness(False, "metadata_unavailable")
        finally:
            displaced.rename(base)
        assert probe(url, "/v1/ready", 200) == expected

        secrets_by_role = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
        config = directory / "fixed-readiness-auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(secret.encode("ascii")).hexdigest()}
            for role, secret in secrets_by_role.items()
        ]}), encoding="ascii")
        config.chmod(0o600)
        with serving(binary, dataset, False, fixed_catalog_readiness=True,
                     auth_policy=AuthPolicy.load(config), **options) as protected:
            assert probe(protected, "/v1/ready", 401)["code"] == "unauthenticated"
            assert probe(protected, "/v1/ready", 403, secrets_by_role["read"])["code"] == "forbidden"
            assert probe(protected, "/v1/ready", 200, secrets_by_role["operator"]) == expected
            expect_error(Client(protected).dataset_readiness, 401, "unauthenticated")
            expect_error(Client(protected, token=secrets_by_role["read"]).dataset_readiness, 403, "forbidden")
            assert Client(protected, token=secrets_by_role["operator"]).dataset_readiness() == client.dataset_readiness()

        subprocess.run([binary, "dataset-update", dataset, "-"],
                       input=b"INSERT DATA { <urn:after> <urn:p> <urn:o> }", check=True)
        assert probe(url, "/v1/live", 200) == {"status": "alive"}
        assert probe(url, "/v1/ready", 503) == {
            "status": "not_ready", "check": "metadata", "reason": "stale_dataset"}
        assert client.dataset_readiness() == DatasetReadiness(False, "stale_dataset")
    with serving(binary, dataset, False, dataset=True) as standard:
        assert Client(standard).dataset_readiness() == DatasetReadiness(True, graphs=1, named_graphs=0, wal_segments=1)
    print("Fixed-catalog readiness is opt-in, checks the exact version and preserves operator gating")
    print("Python readiness SDK preserves metadata reasons, fixed versions, and permission errors")


def readiness_sdk_bad_responses():
    from triplebit_http import Client

    ready = {"status": "ready", "check": "metadata", "graphs": 2, "named_graphs": 1, "wal_segments": 0}
    not_ready = {"status": "not_ready", "check": "metadata", "reason": "stale_dataset"}
    fixtures = [
        (200, "1", {**ready, "graphs": True}, "response_format"),
        (200, "1", {**ready, "named_graphs": 2}, "response_format"),
        (200, "1", {**ready, "version": "invalid"}, "response_format"),
        (200, "1", not_ready, "response_format"),
        (503, "1", ready, "response_format"),
        (503, "1", {**not_ready, "version": "1-2"}, "response_format"),
        (503, "0", not_ready, "version_mismatch"),
        (503, "1", {**not_ready, "padding": "x" * 9000}, "response_too_large"),
        (302, "1", None, "redirect_refused"),
    ]

    class Probe(BaseHTTPRequestHandler):
        def do_GET(self):
            status, version, body, _ = fixtures.pop(0)
            assert self.path == "/v1/ready" and self.headers.get("Accept") == "application/json"
            self.send_response(status)
            self.send_header("X-TripleBit-API-Version", version)
            self.send_header("Content-Type", "application/json")
            if status == 302:
                self.send_header("Location", "/should-not-be-followed")
            self.end_headers()
            if body is not None:
                self.wfile.write(json.dumps(body).encode("utf-8"))

    with HTTPServer(("127.0.0.1", 0), Probe) as server:
        cases = [(status, code) for status, _, _, code in fixtures]
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            client = Client(f"http://127.0.0.1:{server.server_port}")
            for status, code in cases:
                expect_error(client.dataset_readiness, status, code)
            assert not fixtures
        finally:
            server.shutdown()
            worker.join()


def managed_readiness(binary, directory):
    from triplebit_http import Client
    from triplebit_http.server import Endpoint

    dataset = directory / "readiness"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"],
                   input=b"CREATE GRAPH <urn:empty>; INSERT DATA { <urn:a> <urn:p> <urn:b> }", check=True)
    wal = next(dataset.glob("delta-*.txn"))
    original = wal.read_bytes()
    good = {"status": "ready", "check": "metadata", "graphs": 2, "named_graphs": 1, "wal_segments": 1}

    def get(url, target, status=200):
        try:
            response = urlopen(url + target, timeout=6)
        except HTTPError as error:
            response = error
        with response:
            assert response.status == status, response.status
            assert response.headers.get("Cache-Control") == "no-store" or status == 404
            return json.load(response)

    def managed_metrics(url):
        with urlopen(url + "/v1/metrics", timeout=6) as response:
            assert response.status == 200
            text = response.read().decode("ascii")
        assert str(dataset) not in text
        return {name: int(value) for line in text.splitlines()
                if line.startswith(("triplebit_managed_catalog_enabled ", "triplebit_managed_metadata_observed ", "triplebit_managed_metadata_throttled ",
                                    "triplebit_managed_graphs ", "triplebit_managed_named_graphs ",
                                    "triplebit_managed_wal_segments "))
                for name, value in [line.split()]}

    observed = {"triplebit_managed_catalog_enabled": 1, "triplebit_managed_metadata_observed": 1, "triplebit_managed_metadata_throttled": 0,
                "triplebit_managed_graphs": 2, "triplebit_managed_named_graphs": 1,
                "triplebit_managed_wal_segments": 1}
    unknown = {"triplebit_managed_catalog_enabled": 1, "triplebit_managed_metadata_observed": 0,
               "triplebit_managed_metadata_throttled": 0}
    throttled = {**unknown, "triplebit_managed_metadata_throttled": 1}

    with serving(binary, dataset, False, dataset=True) as url:
        assert get(url, "/v1/live") == {"status": "alive"}
        assert get(url, "/v1/ready") == good
        assert managed_metrics(url) == observed
        assert managed_metrics(url) == throttled
        # Explicit readiness is not throttled by metrics.
        assert get(url, "/v1/ready") == good
        time.sleep(1.05)
        wal.unlink()
        try:
            assert get(url, "/v1/live") == {"status": "alive"}
            assert get(url, "/v1/ready", 503) == {
                "status": "not_ready", "check": "metadata", "reason": "metadata_unavailable"}
            assert managed_metrics(url) == unknown
        finally:
            wal.write_bytes(original)
        assert get(url, "/v1/ready") == good
        time.sleep(1.05)
        assert managed_metrics(url) == observed

    snapshot = directory / "liveness.tb"
    subprocess.run([binary, "build", "-", snapshot], input=b"<urn:a> <urn:p> <urn:b> .", check=True)
    with serving(binary, snapshot, False) as url:
        assert get(url, "/v1/live") == {"status": "alive"}
        assert get(url, "/v1/ready", 404)["code"] == "not_found"
        assert managed_metrics(url) == {"triplebit_managed_catalog_enabled": 0}

    entered, release = Event(), Event()

    class HeldQuery(Endpoint):
        def _execute(self, update, body, output, control):
            entered.set()
            assert release.wait(5), "query was not released"
            return super()._execute(update, body, output, control)

    with serving(binary, dataset, False, HeldQuery, dataset=True, workers=1, queue_size=0) as url:
        with ThreadPoolExecutor(max_workers=1) as calls:
            query = calls.submit(Client(url).query, "ASK { <urn:a> <urn:p> <urn:b> }")
            try:
                assert entered.wait(5)
                assert get(url, "/v1/ready") == good
            finally:
                release.set()
            assert query.result(timeout=5) is True

    entered, release = Event(), Event()

    class HeldProbe(Endpoint):
        def _metadata_probe(self):
            entered.set()
            assert release.wait(5), "probe was not released"
            return super()._metadata_probe()

    with serving(binary, dataset, False, HeldProbe, dataset=True) as url:
        with ThreadPoolExecutor(max_workers=1) as calls:
            probe = calls.submit(get, url, "/v1/ready")
            try:
                assert entered.wait(5)
                assert get(url, "/v1/ready", 503)["reason"] == "probe_busy"
                assert managed_metrics(url) == unknown
                assert get(url, "/v1/live") == {"status": "alive"}
            finally:
                release.set()
            assert probe.result(timeout=5) == good
        assert get(url, "/v1/ready") == good

    class FailedProbe(Endpoint):
        fail_timeout = True

        def _metadata_probe(self):
            if self.fail_timeout:
                self.fail_timeout = False
                raise subprocess.TimeoutExpired("binary-path-not-for-http", 2)
            return subprocess.CompletedProcess([], 0, b"not JSON", b"diagnostic-not-for-http")

    with serving(binary, dataset, False, FailedProbe, dataset=True) as url:
        assert get(url, "/v1/ready", 503)["reason"] == "probe_timeout"
        assert get(url, "/v1/ready", 503)["reason"] == "probe_failed"
        assert managed_metrics(url) == unknown


def managed_graph_catalog(binary, directory):
    from triplebit_http import Client, GraphCatalogCursor, GraphCatalogPage
    dataset = directory / "graph-catalog"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    path = "/v1/graphs"
    escaped = "https://example.test/catalog%2F+&name#part"
    unicode = "urn:z:北京"
    empty_names = [f"urn:empty:{i:03}" for i in range(104)]

    def request(url, path=path, *, status=200, headers=None):
        try:
            response = urlopen(Request(url + path, headers=headers or {}), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            assert response.code == status, (path, response.code, status)
            if status != 404:
                assert response.headers["Cache-Control"] == "no-store"
            assert response.headers["X-TripleBit-API-Version"] == "1"
            return json.load(response)

    def page(url, **parameters):
        return request(url, path + "?" + urlencode(parameters))

    with serving(binary, dataset, False, dataset=True) as reader:
        client = Client(reader)
        empty = request(reader)
        assert empty["graphs"] == [None] and empty["next_offset"] is None
        assert client.list_graphs() == GraphCatalogPage(empty["version"], (None,), None)
        # The catalog remains listable without the default graph's payload.
        payload, = dataset.glob("graph-*.tb")
        held = dataset / "held-graph-payload"
        payload.rename(held)
        try:
            assert request(reader) == empty
            assert client.list_graphs() == GraphCatalogPage(empty["version"], (None,), None)
        finally:
            held.rename(payload)
        names = sorted([escaped, unicode, *empty_names])
        subprocess.run([binary, "dataset-update", dataset, "-"], check=True, input=(
            "; ".join(f"CREATE GRAPH <{name}>" for name in empty_names + [unicode])
            + f"; INSERT DATA {{ GRAPH <{escaped}> {{ <urn:s> <urn:p> <urn:o> }} }}"
        ).encode())
        before = (dataset / "HEAD").read_bytes()
        expected = [None, *names]
        first = request(reader)
        assert first["version"] != empty["version"]
        assert first["graphs"] == expected[:50] and first["next_offset"] == 50
        maximum = page(reader, limit=100)
        assert maximum["graphs"] == expected[:100] and maximum["next_offset"] == 100
        end = page(reader, offset=100, version=maximum["version"], limit=100)
        assert end == {"version": maximum["version"], "graphs": expected[100:], "next_offset": None}
        assert page(reader, offset=len(expected), version=first["version"])["graphs"] == []
        # Walk actual catalog pages through the typed SDK. Switching the page
        # size must not reset the offset or change the pinned catalog version.
        first_sdk = client.list_graphs(limit=2)
        sdk_cursor = GraphCatalogCursor(first["version"], 2)
        assert first_sdk == GraphCatalogPage(first["version"], tuple(expected[:2]), sdk_cursor)
        second_sdk = client.list_graphs(limit=100, cursor=sdk_cursor)
        assert second_sdk.graphs == tuple(expected[2:102])
        assert second_sdk.next_cursor == GraphCatalogCursor(first["version"], 102)
        last_sdk = client.list_graphs(cursor=second_sdk.next_cursor)
        assert last_sdk == GraphCatalogPage(first["version"], tuple(expected[102:]), None)
        assert first_sdk.graphs + second_sdk.graphs + last_sdk.graphs == tuple(expected)
        at_end = GraphCatalogCursor(first["version"], len(expected))
        assert client.list_graphs(cursor=at_end) == GraphCatalogPage(first["version"], (), None)

        # CLI output and HTTP share the same pinned slice. The legacy output is untouched.
        cli = subprocess.check_output([binary, "dataset-list", dataset, "--json", "--limit", "100"])
        assert json.loads(cli) == maximum
        old = subprocess.check_output([binary, "dataset-list", dataset], text=True).splitlines()
        assert old == ["DEFAULT", *(f"<{name}>" for name in names)]
        # A listed URI is directly usable in graph selectors; no URL re-decoding or fetch.
        named = first_sdk.graphs[1]
        assert named == escaped
        assert client.query("ASK { <urn:s> <urn:p> <urn:o> }",
                            default_graph_uris=[named]) is True
        assert client.query(f"ASK {{ GRAPH <{empty_names[0]}> {{}} }}",
                            named_graph_uris=[empty_names[0]]) is True
        assert (dataset / "HEAD").read_bytes() == before

        for bad in ("limit=0", "limit=101", "limit=", "limit=2&limit=3", "offset=1",
                    "offset=-1", "offset=10000000000000000000", "version=%FF", "version=%GG",
                    "version=foo", "unknown=1"):
            assert request(reader, path + "?" + bad, status=400)["code"] == "graph_catalog_parameters", bad
        assert request(reader, headers={"Origin": "https://example.test"}, status=403)["code"] == "origin"
        assert request(reader, headers={"Host": "example.test"}, status=403)["code"] == "host"
        subprocess.run([binary, "dataset-update", dataset, "-"], check=True,
                       input=f"DROP GRAPH <{empty_names[0]}>".encode())
        stale = path + "?" + urlencode({"offset": first["next_offset"], "version": first["version"]})
        assert request(reader, stale, status=409)["code"] == "stale_dataset"
        expect_error(lambda: client.list_graphs(cursor=sdk_cursor), 409, "stale_dataset")
        assert client.list_graphs().version != first_sdk.version
        stale_cli = subprocess.run(
            [binary, "dataset-list", dataset, "--json", "--offset", "50", "--expect-version", first["version"]],
            capture_output=True,
        )
        assert stale_cli.returncode == 4 and not stale_cli.stdout
        fresh = request(reader)
        assert fresh["version"] != first["version"] and empty_names[0] not in fresh["graphs"]

    snapshot = directory / "catalog-snapshot.tb"
    subprocess.run([binary, "build", "-", snapshot], input=b"<urn:a> <urn:p> <urn:b> .", check=True)
    with serving(binary, snapshot, False) as reader:
        assert request(reader, status=404)["code"] == "not_found"
        expect_error(lambda: Client(reader).list_graphs(), 404, "not_found")
    print("Version-pinned graph catalog pagination passed")
    print("Python SDK version-pinned graph catalog paging and scoped query passed")


def graph_catalog_sdk_bad_responses():
    from triplebit_http import Client, GraphCatalogCursor

    class Response(BytesIO):
        status = 200

        def __init__(self, body, content_type="application/json", api_version="1"):
            super().__init__(body)
            self.headers = Message()
            self.headers["Content-Type"] = content_type
            self.headers["X-TripleBit-API-Version"] = api_version

    client = Client("http://127.0.0.1:1")
    cursor = GraphCatalogCursor("1-2", 2)

    def call(body, content_type="application/json", api_version="1", cursor=None):
        payload = body if isinstance(body, bytes) else json.dumps(body).encode()
        with patch("triplebit_http.client.urlopen", return_value=Response(payload, content_type, api_version)):
            return client.list_graphs(limit=2, cursor=cursor)

    valid = {"version": "1-2", "graphs": [None, "urn:name"], "next_offset": 2}
    for body in ([], b"incomplete{", b"\xff", {**valid, "version": "unexpected"},
                 {**valid, "graphs": []}, {**valid, "graphs": ["urn:name", None]},
                 {**valid, "graphs": [None, None]}, {**valid, "graphs": [None, "relative"]},
                 {**valid, "graphs": [None, "urn:\ud800"]}, {**valid, "graphs": [None, "urn:a", "urn:b"]},
                 {**valid, "graphs": [None], "next_offset": 1}, {**valid, "next_offset": True},
                 {**valid, "next_offset": 3}):
        expect_error(lambda: call(body), 200, "response_format")
    expect_error(lambda: call(valid, "text/plain"), 200, "response_format")
    expect_error(lambda: call(valid, api_version="2"), 200, "version_mismatch")
    expect_error(lambda: call(b"x" * (1024 * 1024 + 1)), 200, "response_too_large")
    expect_error(lambda: call({"version": "1-3", "graphs": ["urn:ok"], "next_offset": None},
                              cursor=cursor), 200, "response_format")
    expect_error(lambda: call({"version": "1-2", "graphs": [None], "next_offset": None},
                              cursor=cursor), 200, "response_format")
    with patch("triplebit_http.client.urlopen", side_effect=AssertionError("must fail before request")):
        invalid_inputs = (
            (ValueError, lambda: client.list_graphs(limit=True)),
            (ValueError, lambda: client.list_graphs(limit=0)),
            (ValueError, lambda: client.list_graphs(limit=101)),
            (TypeError, lambda: client.list_graphs(cursor="1-2")),
            (ValueError, lambda: GraphCatalogCursor("invalid", 1)),
            (ValueError, lambda: GraphCatalogCursor("1-2", 0)),
            (ValueError, lambda: GraphCatalogCursor("1-2", True)),
            (ValueError, lambda: GraphCatalogCursor("1-2", 10**19)),
        )
        for error, request in invalid_inputs:
            try:
                request()
            except error:
                pass
            else:
                raise AssertionError("invalid catalog input accepted")
    print("Python SDK graph catalog rejects invalid pages and unbounded responses")


def neighborhood_sdk_bad_responses():
    from triplebit_http import Client

    class Response(BytesIO):
        status = 200

        def __init__(self, body):
            super().__init__(body)
            self.headers = Message()
            self.headers["Content-Type"] = "application/json"
            self.headers["X-TripleBit-API-Version"] = "1"

    client = Client("http://127.0.0.1:1")
    edge = {"graph": None, "subject": "<urn:x>", "predicate": "<urn:p>", "object": "<urn:y>",
            "neighbor": "<urn:y>", "direction": "out", "hop": 1}
    data = {"root": "<urn:x>", "version": "1-2", "truncated": False, "examined_edges": 1,
            "edges": [edge]}

    def call(payload):
        content = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        with patch("triplebit_http.client.urlopen", return_value=Response(content)):
            return client.neighborhood("urn:x", version="1-2", predicates=["urn:p"], max_edges=3)

    assert call(data).edges[0].neighbor == "<urn:y>"
    for payload in ({**data, "version": "1-3"}, {**data, "root": "<urn:other>"},
                    {**data, "examined_edges": True}, {**data, "examined_edges": 4},
                    {**data, "examined_edges": 0}, {**data, "truncated": True},
                    {**data, "examined_edges": 2, "edges": [edge, edge]},
                    *({**data, "edges": [{**edge, **changed}]} for changed in (
                          {"graph": "<urn:wrong>"}, {"hop": 2}, {"hop": False},
                          {"subject": "<urn:disconnected>"}, {"predicate": "<urn:wrong>"},
                          {"neighbor": "<urn:wrong>"}, {"direction": "in"}))):
        expect_error(lambda: call(payload), 200, "response_format")
    expect_error(lambda: call(b"x" * (1024 * 1024 + 1)), 200, "response_too_large")
    with patch("triplebit_http.client.urlopen", side_effect=AssertionError("must fail before request")):
        for args, options, error in (
                (("_:old",), {}, ValueError), (("urn:x",), {"max_edges": True}, ValueError),
                (("urn:x",), {"max_hops": 65}, ValueError),
                (("urn:x",), {"predicates": "urn:p"}, TypeError),
                (("urn:x",), {"predicates": ("urn:p", "<urn:p>")}, ValueError),
                (("urn:x",), {"graph": "urn:g", "all_graphs": True}, ValueError)):
            try:
                client.neighborhood(*args, **options)
            except error:
                pass
            else:
                raise AssertionError("invalid neighborhood request accepted")
    print("Python SDK rejects unbounded or inconsistent neighborhood replies")


def graph_store_sdk_bad_responses():
    from triplebit_http import Client
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Reply(BaseHTTPRequestHandler):
        def do_GET(self):
            _, selector = self.path.split("?")
            self.send_response(404 if selector.endswith("broken-error") else 200)
            self.send_header("X-TripleBit-API-Version", "1")
            media = "application/n-triples" if not selector.endswith("broken-error") else "application/json"
            if selector.endswith("wrong-media"):
                media = "text/html"
            self.send_header("Content-Type", media)
            if selector.endswith("wrong-version"):
                self.send_header("X-TripleBit-Dataset-Version", "1-3")
            if selector.endswith("double-version"):
                assert self.headers.get_all("X-TripleBit-Expect-Version") == ["1-2"]
                self.send_header("X-TripleBit-Dataset-Version", "1-2")
                self.send_header("X-TripleBit-Dataset-Version", "1-2")
            if selector.endswith("truncated"):
                self.send_header("Content-Length", "20000")
            self.end_headers()
            try:
                if selector.endswith("oversized"):
                    for _ in range(257):
                        self.wfile.write(b"x" * 65536)
                else:
                    self.wfile.write(b"\xff" if selector.endswith("bad-utf8") else b" " * 8193)
            except (BrokenPipeError, ConnectionResetError):
                # The client closes the stream once its limit is reached.
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Reply)
    server_thread = Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        client = Client("http://127.0.0.1:" + str(server.server_port))
        expect_error(lambda: client.get_graph("urn:oversized"), 200, "response_too_large")
        expect_error(lambda: client.get_graph("urn:wrong-media"), 200, "response_format")
        expect_error(lambda: client.get_graph("urn:bad-utf8"), 200, "response_format")
        expect_error(lambda: client.get_graph("urn:truncated"), 200, "response_format")
        expect_error(lambda: client.get_graph("urn:broken-error"), 404, "response_format")
        for graph in ("urn:old-server", "urn:wrong-version", "urn:double-version"):
            expect_error(lambda: client.get_graph(graph, version="1-2"), 200, "response_format")
        with patch.object(client, "_request") as send:
            try:
                client.get_graph("urn:graph", version="1-2\nInjected: x")
            except ValueError:
                pass
            else:
                raise AssertionError("invalid version should fail before sending")
            send.assert_not_called()
    finally:
        server.shutdown()
        server_thread.join()
        server.server_close()


def graph_creation_sdk_bad_responses():
    """Only a validated acknowledgment returns a graph name; never replay a POST."""
    from triplebit_http import Client, GraphCreationOutcomeUnknown, ServiceError
    from http.server import ThreadingHTTPServer

    location = "urn:uuid:11111111-2222-4333-8444-555555555555"
    token = secrets.token_urlsafe(32)
    document = '<urn:test> <urn:p> "do-not-echo Ω" .'
    calls = []
    spec = {}

    class Reply(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(("GET", self.path))
            self.send_error(500)

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            calls.append(("POST", self.path, body, self.headers.get("Authorization")))
            if spec.get("drop"):
                return
            self.send_response(spec["status"])
            for key, value in spec["headers"]:
                self.send_header(key, value)
            self.end_headers()
            if spec["body"]:
                self.wfile.write(spec["body"])

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Reply)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = "http://127.0.0.1:" + str(server.server_port)
    client = Client(url, token=token, timeout=3)
    plain = Client(url, timeout=3)
    version = [("X-TripleBit-API-Version", "1")]
    length = [("Content-Length", "0")]
    good = version + length + [("Location", location)]

    def case(status=201, headers=good, body=b"", *, expected=None, cause=None, caller=client, drop=False):
        spec.update(status=status, headers=headers, body=body, drop=drop)
        before = len(calls)
        try:
            result = caller.create_graph(document)
        except GraphCreationOutcomeUnknown as error:
            assert cause == error.cause_code and error.write_outcome == "unknown", (cause, error.cause_code)
            assert error.code == "graph_creation_outcome_unknown"
            assert token not in str(error) and document not in str(error)
        except ServiceError as error:
            assert expected == error.code and error.status == status and error.write_outcome == "not_committed"
            assert token not in str(error) and document not in str(error)
        else:
            assert expected is None and cause is None and result == location
        assert len(calls) == before + 1, calls[before:]
        assert calls[-1] == ("POST", "/v1/data", document.encode("utf-8"),
                             "Bearer " + token if caller is client else None)

    def problem(status, code, *, outcome=None, expected=None, cause=None, body=None, version_header=version):
        if body is None:
            payload = {"code": code, "message": token + document}
            if outcome is not None:
                payload["write_outcome"] = outcome
            body = json.dumps(payload).encode()
        case(status, version_header + [("Content-Type", "application/json"),
                                       ("Content-Length", str(len(body)))],
             body, expected=expected, cause=cause)

    try:
        case()
        # Neither authenticated nor unauthenticated creation consults even
        # an explicitly configured proxy. No peer-provided URL is followed.
        with patch.dict(os.environ, {"http_proxy": url + "/trap", "HTTP_PROXY": url + "/trap",
                                     "all_proxy": url, "ALL_PROXY": url,
                                     "no_proxy": "", "NO_PROXY": ""}):
            case(caller=plain)
            case(caller=client)
        for status in (301, 302, 303, 307, 308):
            case(status, version + length + [("Location", url + "/trap")], cause="redirect_refused")
            case(status, version + length + [("Location", url + "/trap")], caller=plain,
                 cause="redirect_refused")
        for headers, cause in (
            (length + [("Location", location)], "version_mismatch"),
            (good + version, "version_mismatch"),
            (length + [("Location", location), ("X-TripleBit-API-Version", "2")], "version_mismatch"),
            (version + length, "response_format"),
            (good + [("Location", location)], "response_format"),
            (good + length, "response_format"),
            (version + [("Location", location)], "response_format"),
            (version + [("Content-Length", "wat"), ("Location", location)], "response_format"),
            (good + [("Transfer-Encoding", "chunked")], "response_format"),
            (good + [("Content-Encoding", "gzip")], "response_format"),
        ):
            case(headers=headers, cause=cause)
        for bad in ("", "https://untrusted.invalid/path", "/relative", location.upper(),
                    location.replace("-4333-", "-1333-"), location.replace("-8444-", "-7444-"),
                    location + "?x=y", location + " "):
            case(headers=version + length + [("Location", bad)], cause="response_format")
        case(headers=version + [("Content-Length", "1"), ("Location", location)], body=b"x",
             cause="response_format")
        case(status=200, cause="unexpected_status")
        case(status=204, cause="unexpected_status")
        case(drop=True, cause="transport_error")

        for status, code in ((400, "invalid_rdf"), (401, "unauthenticated"), (403, "forbidden"),
                             (403, "read_only"), (404, "not_found"), (413, "request_too_large"),
                             (415, "rdf_dependency"), (503, "busy"), (504, "write_admission_timeout")):
            problem(status, code, expected=code)
        problem(409, "graph_exists", outcome="not_committed", expected="graph_exists")
        problem(409, "conflict", outcome="not_committed", expected="conflict")
        problem(409, "graph_exists", cause="unconfirmed_rejection")
        problem(400, "invalid_rdf", outcome="committed", cause="unconfirmed_rejection")
        problem(500, "engine_error", cause="server_error")
        problem(504, "timeout", cause="server_error")
        problem(418, "unknown_" + token, cause="unconfirmed_rejection")
        problem(403, "forbidden", version_header=[], cause="version_mismatch")
        problem(400, "invalid_rdf", body=b'{"code":"invalid_rdf","code":"truncated","message":"ambiguous"}',
                cause="response_format")
        problem(400, "invalid_rdf", body=b"x" * 8193, cause="response_format")
        problem(400, "invalid_rdf", body=b"not json", cause="response_format")
        case(status=400, headers=version + [("Content-Length", "100"),
                                            ("Content-Type", "application/json")],
             body=b'{}', cause="response_format")
        case(status=400, headers=version + [("Content-Length", "0")], cause="response_format")
        before = len(calls)
        with patch("triplebit_http.client.HTTPConnection") as transport:
            for action in (
                lambda: Client("http://localhost:1").create_graph(""),
                lambda: Client("https://127.0.0.1:1234").create_graph(""),
                lambda: Client("http://127.0.0.1:65536").create_graph(""),
                lambda: Client("http://127.0.0.1:0").create_graph(""),
                lambda: Client("http://127.0.0.1:1234@external.invalid").create_graph(""),
                lambda: Client("http://127.0.0.1:1234/path").create_graph(""),
                lambda: plain.create_graph("\ud800"),
                lambda: plain.create_graph(b"\xff"),
                lambda: plain.create_graph("é" * 524289),
                lambda: plain.create_graph(b"x" * (1024 * 1024 + 1)),
                lambda: plain.create_graph(None),
                lambda: plain.create_graph("", content_type="multipart/form-data"),
                lambda: plain.create_graph("", content_type="text/turtle\r\nX-Test: 1"),
            ):
                try:
                    action()
                except (ValueError, TypeError):
                    pass
                else:
                    raise AssertionError("bad graph creation input was accepted")
            client.endpoint = "http://127.0.0.1:1234/v1/sparql"
            try:
                client.create_graph(document)
            except ValueError:
                pass
            else:
                raise AssertionError("token origin changed")
            finally:
                client.endpoint = url + "/v1/sparql"
            transport.assert_not_called()
        assert len(calls) == before
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    print("Graph creation Python SDK: direct one POST, strict acknowledgment, no redirect/proxy, sanitized rejection, uncertain outcomes")


def graph_creation_python_sdk(binary, directory):
    """Real creation, authentication, lost acknowledgment and persisted graph identity."""
    from importlib.util import find_spec
    from uuid import UUID
    from triplebit_http import Client, GraphCreationOutcomeUnknown, ServiceError
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    db = directory / "sdk-generated-graph"
    subprocess.run([binary, "dataset-create", db], check=True)
    head = db / "HEAD"
    known = {}
    payload = '<urn:exact> <urn:p> "Ω" .\n'
    def rejected(call, status, code):
        try:
            call()
        except ServiceError as error:
            assert not isinstance(error, GraphCreationOutcomeUnknown)
            assert (error.status, error.code, error.write_outcome) == (status, code, "not_committed")
        else:
            raise AssertionError("graph creation was not rejected")

    with serving(binary, db, True, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        client.update('INSERT DATA { <urn:default> <urn:p> "seed" . }')
        default = client.get_graph()
        one = client.create_graph(payload)
        two = client.create_graph(payload.encode())
        empty = client.create_graph(b"")
        assert len({one, two, empty}) == 3
        known.update({one: payload, two: payload, empty: ""})
        for iri, value in known.items():
            assert client.get_graph(iri) == value
        if find_spec("rdflib") is not None:
            for media, rdf, expected in (
                ("text/turtle", '@prefix e: <urn:e:> . e:s e:p "ttl" .', '<urn:e:s> <urn:e:p> "ttl" .\n'),
                ("application/rdf+xml", '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:p="urn:x:"><rdf:Description rdf:about="urn:x:s"><p:p>xml</p:p></rdf:Description></rdf:RDF>', '<urn:x:s> <urn:x:p> "xml" .\n'),
                ("application/ld+json", '{"@id":"urn:x:s","urn:x:p":"json"}', '<urn:x:s> <urn:x:p> "json" .\n'),
            ):
                iri = client.create_graph(rdf, content_type=media)
                assert client.get_graph(iri) == expected
                known[iri] = expected
        else:
            rejected(lambda: client.create_graph("<urn:s> <urn:p> <urn:o> .", content_type="text/turtle"), 415, "rdf_dependency")
        before = head.read_bytes()
        rejected(lambda: client.create_graph("<urn:s> <urn:p>"), 400, "invalid_rdf")
        with patch("triplebit_http.server.uuid4", return_value=UUID(one[9:])):
            rejected(lambda: client.create_graph('<urn:other> <urn:p> "collision" .'), 409, "graph_exists")
        assert head.read_bytes() == before and client.get_graph(one) == payload

        # Complete a real commit, then lose the response before the SDK
        # sees any status or Location. Count sends and verify one new graph.
        calls = []
        observed = []
        class DropReply(HTTPConnection):
            def request(self, method, path, *args, **kwargs):
                calls.append((method, path))
                return super().request(method, path, *args, **kwargs)

            def getresponse(self):
                with super().getresponse() as response:
                    assert response.status == 201 and not response.read()
                    observed.append(response.headers["Location"])
                raise TimeoutError("simulated lost acknowledgment")

        with patch("triplebit_http.client.HTTPConnection", DropReply):
            try:
                client.create_graph(payload)
            except GraphCreationOutcomeUnknown as error:
                assert error.cause_code == "transport_error" and error.write_outcome == "unknown"
            else:
                raise AssertionError("unobserved commit reported success")
        assert calls == [("POST", "/v1/data")] and len(observed) == 1
        assert observed[0] not in known
        known[observed[0]] = payload
        assert set(client.list_graphs().graphs) == {None, *known}
        assert client.get_graph(observed[0]) == payload and client.get_graph() == default

    before = head.read_bytes()
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        rejected(lambda: client.create_graph(payload), 403, "read_only")
        assert set(client.list_graphs().graphs) == {None, *known}
        for iri, value in known.items():
            assert client.get_graph(iri) == value
        assert client.get_graph() == default
    assert head.read_bytes() == before

    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
    config = directory / "sdk-generated-auth.json"
    config.touch(mode=0o600)
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in tokens.items()]}), encoding="ascii")
    with serving(binary, db, True, dataset=True, auth_policy=AuthPolicy.load(config)) as url:
        rejected(lambda: Client(url).create_graph(payload), 401, "unauthenticated")
        rejected(lambda: Client(url, token=tokens["read"]).create_graph(payload), 403, "forbidden")
        assert head.read_bytes() == before
        iri = Client(url, token=tokens["write"]).create_graph(payload)
        assert Client(url, token=tokens["read"]).get_graph(iri) == payload

    before = head.read_bytes()
    for profile in (3, 4, 5):
        role = "write" if profile == 5 else "read"
        token = tokens[role]
        config.write_text(json.dumps({"version": profile, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest(),
             "principal_id": "sdk-scoped", "graph_iri": one}]}), encoding="ascii")
        with AuthorizationAudit(directory / f"sdk-scoped-{profile}.jsonl", version=2) as audit:
            with serving(binary, db, profile == 5, dataset=True, auth_policy=AuthPolicy.load(config),
                         auth_audit=audit) as url:
                rejected(lambda: Client(url, token=token).create_graph(payload), 403, "forbidden")
    assert head.read_bytes() == before
    print("Graph creation Python SDK: real isolated graphs, empty graph, RDF media, one committed lost acknowledgment, auth and reopen")



def pinned_graph_store(binary, directory):
    dataset = directory / "pinned-graph-store"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    default, = dataset.glob("graph-*.tb")

    def request(url, method, path, version, body=None):
        return urlopen(Request(url + "/v1/data?" + path, method=method, data=body, headers={
            "X-TripleBit-Expect-Version": version, "Accept": "application/n-triples",
            "Content-Type": "application/n-triples"}), timeout=10)

    def error(url, method, path, version, status, code, body=None):
        try:
            with request(url, method, path, version, body=body):
                raise AssertionError("unexpected success on version-pinned graph request")
        except HTTPError as e:
            with e:
                assert e.code == status and e.headers["Cache-Control"] == "no-store", (e.code, status)
                if method == "HEAD":
                    assert not e.read()
                else:
                    assert json.load(e)["code"] == code

    from triplebit_http import Client
    name = "graph=" + quote("urn:graph:pin%2F+&北京", safe="")
    empty, missing = "graph=urn%3Agraph%3Aempty", "graph=urn%3Agraph%3Amissing"
    with serving(binary, dataset, True, dataset=True) as url:
        client = Client(url)
        client.update("""CREATE GRAPH <urn:graph:empty>; INSERT DATA {
          <urn:root> <urn:p> "default" .
          GRAPH <urn:graph:pin%2F+&北京> { <urn:only> <urn:p> "selected" }
        }""")
        reviewed = client.list_graphs().version
        head = (dataset / "HEAD").read_bytes()
        hidden = default.with_suffix(".held")
        default.rename(hidden)
        try:
            with request(url, "GET", name, reviewed) as response:
                expected = b'<urn:only> <urn:p> "selected" .\n'
                assert response.read() == expected and response.headers["Cache-Control"] == "no-store"
                assert response.headers.get_all("X-TripleBit-Dataset-Version") == [reviewed]
            # Ordinary Graph Store reads must also avoid every unrelated graph.
            assert client.get_graph("urn:graph:pin%2F+&北京") == expected.decode("utf-8")
            assert client.get_graph("urn:graph:empty") == ""
            expect_error(lambda: client.get_graph("urn:graph:missing"), 404, "graph_not_found")
            with urlopen(Request(url + "/v1/data?" + name, method="HEAD",
                                 headers={"Accept": "application/n-triples"}), timeout=10) as response:
                assert int(response.headers["Content-Length"]) == len(expected) and not response.read()
                assert response.headers.get_all("X-TripleBit-Dataset-Version") is None
            assert client.get_graph("urn:graph:pin%2F+&北京", version=reviewed) == expected.decode("utf-8")
            assert client.get_graph("urn:graph:empty", version=reviewed) == ""
            with request(url, "HEAD", name, reviewed) as response:
                assert response.headers.get_all("X-TripleBit-Dataset-Version") == [reviewed]
                assert int(response.headers["Content-Length"]) == len(expected) and not response.read()
            with request(url, "GET", empty, reviewed) as response:
                assert response.status == 200 and not response.read()
            error(url, "GET", missing, reviewed, 404, "graph_not_found")
        finally:
            hidden.rename(default)
        error(url, "GET", name, "bad-version", 400, "graph_version")
        error(url, "PUT", name, reviewed, 400, "graph_version", b'<urn:bad> <urn:p> <urn:o> .')
        assert (dataset / "HEAD").read_bytes() == head
        with request(url, "GET", "default", reviewed) as response:
            assert response.read() == b'<urn:root> <urn:p> "default" .\n'
        client.update("DROP GRAPH <urn:graph:pin%2F+&北京>")
        current = client.list_graphs().version
        error(url, "GET", name, reviewed, 409, "stale_dataset")
        error(url, "HEAD", name, reviewed, 409, "stale_dataset")
        expect_error(lambda: client.get_graph("urn:graph:pin%2F+&北京", version=reviewed), 409, "stale_dataset")
        expect_error(lambda: client.get_graph("urn:graph:pin%2F+&北京", version=current), 404, "graph_not_found")
        error(url, "GET", name, current, 404, "graph_not_found")
        expect_error(lambda: client.get_graph("urn:graph:pin%2F+&北京"), 404, "graph_not_found")
        try:
            with urlopen(Request(url + "/v1/data?" + name, method="HEAD"), timeout=10):
                raise AssertionError("deleted graph unexpectedly returned successful HEAD")
        except HTTPError as response:
            with response:
                assert response.code == 404 and not response.read()
    print("Graph Store reads GET and HEAD from one catalog with or without a version precondition")


def graph_store_lossless_selectors(binary, directory):
    """Malformed raw graph URI parameters must never alias existing graphs."""
    from http.client import HTTPResponse
    import socket
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    dataset = directory / "graph-store-lossless"
    subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
    config = directory / "graph-store-lossless-auth.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(value.encode("ascii")).hexdigest()}
        for role, value in tokens.items()]}), encoding="ascii")
    config.chmod(0o600)
    policy = AuthPolicy.load(config)

    replacement = "urn:gsp:lossless:alias:\uFFFD"
    fragment_prefix = "urn:gsp:lossless:fragment"
    fragment = fragment_prefix + "#tail"
    percent = "urn:gsp:lossless:percent:%2F"
    slash = "urn:gsp:lossless:percent:/"
    unicode_iri = "urn:gsp:lossless:raw:\u00e9"
    mojibake = "urn:gsp:lossless:raw:\u00c3\u00a9"
    long_iri = "urn:gsp:lossless:long:" + "a" * 2200
    names = (replacement, fragment_prefix, fragment, percent, slash, unicode_iri, mojibake, long_iri)
    expected = {name: f'<urn:seed> <urn:p> "marker-{index}" .\n'.encode("ascii")
                for index, name in enumerate(names)}
    default = b'<urn:default> <urn:p> "default" .\n'
    seed = "INSERT DATA { " + default.decode("ascii") + "".join(
        f"GRAPH <{name}> {{ {triples.decode('ascii')} }}" for name, triples in expected.items()) + " }"
    subprocess.run([binary, "dataset-update", dataset, "-"], input=seed.encode("utf-8"),
                   check=True, timeout=15)

    def target(name):
        return b"/v1/data?graph=" + quote(name, safe="").encode("ascii")

    def request(url, method, raw_target, role, body=None):
        # Send the exact request-target bytes. High-level URL clients may
        # reject/quote raw fragments or non-ASCII before reaching HTTP.
        port = urlsplit(url).port
        prefix = method.encode("ascii") + b" " + raw_target + b" HTTP/1.1\r\n"
        fields = [f"Host: 127.0.0.1:{port}", "Accept: application/n-triples", "Connection: close"]
        if role is not None:
            fields.append("Authorization: Bearer " + tokens[role])
        if body is not None:
            fields.extend(("Content-Type: application/n-triples", "Content-Length: " + str(len(body))))
        wire = prefix + "\r\n".join(fields).encode("ascii") + b"\r\n\r\n" + (body or b"")
        with socket.create_connection(("127.0.0.1", port), timeout=10) as connection:
            connection.sendall(wire)
            with HTTPResponse(connection, method=method) as response:
                response.begin()
                return response.status, response.headers, response.read()

    def exact_reads(url):
        for name, triples in expected.items():
            for method in ("GET", "HEAD"):
                status, headers, body = request(url, method, target(name), "read")
                assert status == 200 and headers.get("Cache-Control") == "no-store", (method, name, status)
                assert int(headers["Content-Length"]) == len(triples)
                assert body == (triples if method == "GET" else b"")
        assert request(url, "GET", b"/v1/data?default", "read")[2] == default

    # Invalid UTF-8 used to decode to U+FFFD, raw fragments used to select
    # the fragment-less IRI, and raw UTF-8 requestline bytes could alias
    # the ISO-8859-1 spelling. All are real distinct seeded graph names.
    aliases = [
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%FF", "graph_target"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%E2%82", "graph_target"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%C3", "graph_target"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%ZZ", "graph_target"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%", "graph_target"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%25ZZ", "graph_iri"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%00", "graph_iri"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%0D", "graph_iri"),
        (b"/v1/data?graph=urn%3Agsp%3Alossless%3Aalias%3A%7F", "graph_iri"),
        (b"/v1/data?graph=urn:gsp:lossless:alias:\x01", "graph_target"),
        (b"/v1/data?graph=urn:gsp:lossless:fragment#tail", "graph_target"),
        (b"/v1/data?graph=urn:gsp:lossless:fragment#", "graph_target"),
        (b"/v1/data?graph=urn:gsp:lossless:raw:\xc3\xa9", "graph_target"),
        (target(replacement) + b"&graph=" + quote(fragment, safe="").encode("ascii"), "graph_target"),
    ]
    change = b'<urn:wrong> <urn:p> "must-not-publish" .\n'
    with serving(binary, dataset, True, dataset=True, dataset_disk_reads=True, auth_policy=policy) as url:
        client = Client(url, token=tokens["read"])
        reviewed = client.list_graphs()
        head = (dataset / "HEAD").read_bytes()
        exact_reads(url)

        # Observe (do not replace) native dispatch. Mutating/read methods
        # on malformed selectors must stop before either adapter or
        # any extra subprocess-based RDF normalization is reached.
        dispatch = []
        launch = []
        execute, managed_read, popen = Endpoint.execute, Endpoint._managed_read, subprocess.Popen
        def observed_execute(endpoint, *args, **kwargs):
            dispatch.append("execute")
            return execute(endpoint, *args, **kwargs)
        def observed_read(endpoint, *args, **kwargs):
            dispatch.append("managed_read")
            return managed_read(endpoint, *args, **kwargs)
        def observed_launch(*args, **kwargs):
            launch.append(True)
            return popen(*args, **kwargs)
        with (patch.object(Endpoint, "execute", observed_execute),
              patch.object(Endpoint, "_managed_read", observed_read),
              patch.object(subprocess, "Popen", observed_launch)):
            for raw_target, code in aliases:
                for method in ("GET", "HEAD", "PUT", "POST", "DELETE"):
                    role = "read" if method in ("GET", "HEAD") else "write"
                    payload = change if method in ("PUT", "POST") else None
                    status, headers, body = request(url, method, raw_target, role, payload)
                    assert status == 400, (method, raw_target, status)
                    assert headers.get("Cache-Control") == "no-store"
                    if method == "HEAD":
                        assert not body
                    else:
                        assert json.loads(body)["code"] == code, (raw_target, body)
                    assert (dataset / "HEAD").read_bytes() == head
                    assert not dispatch and not launch
            # No credential or role regression while a valid encoded
            # selector is provided; read-only auth still cannot mutate.
            status, headers, body = request(url, "DELETE", target(replacement), "read")
            assert status == 403 and json.loads(body)["code"] == "forbidden"
            status, headers, body = request(url, "GET", target(replacement), None)
            assert status == 401 and json.loads(body)["code"] == "unauthenticated"
            assert not dispatch and not launch
        assert (dataset / "HEAD").read_bytes() == head
        assert client.list_graphs() == reviewed
        exact_reads(url)

        # Exact valid percent-encoded graph IRI is decoded once and
        # distinct from the graph whose name includes a literal slash.
        assert request(url, "PUT", target(percent), "write", change)[0] == 204
        assert request(url, "GET", target(percent), "read")[2] == change
        assert request(url, "GET", target(slash), "read")[2] == expected[slash]
        assert request(url, "POST", target(replacement), "write", change)[0] == 204
        assert set(request(url, "GET", target(replacement), "read")[2].splitlines()) == {
            expected[replacement].rstrip(b"\n"), change.rstrip(b"\n")}
        assert request(url, "DELETE", target(fragment), "write")[0] == 204
        assert request(url, "GET", target(fragment_prefix), "read")[2] == expected[fragment_prefix]
        assert request(url, "GET", target(fragment), "read")[0] == 404
    # The optional unauthenticated local mode rejects malformed selectors
    # with no-store too. It never needs to normalize or open a graph.
    head = (dataset / "HEAD").read_bytes()
    with serving(binary, dataset, False, dataset=True, dataset_disk_reads=True) as url:
        status, headers, body = request(url, "GET", aliases[0][0], None)
        assert status == 400 and headers.get("Cache-Control") == "no-store"
        assert json.loads(body)["code"] == "graph_target"
    assert (dataset / "HEAD").read_bytes() == head
    print("Graph Store raw malformed selectors fail closed before native dispatch; exact Unicode, percent and fragment graph identities preserved")


def graph_store(binary, directory):
    from triplebit_http import Client

    dataset = directory / "graph-store"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    graph = quote("urn:graph:one", safe="")
    path = f"/v1/data?graph={graph}"

    def request(url, method, target, body=None, media="application/n-triples", accept=None):
        headers = {"Content-Type": media}
        if accept:
            headers["Accept"] = accept
        return urlopen(Request(url + target, data=body, method=method, headers=headers))

    with serving(binary, dataset, True, dataset=True) as url:
        client = Client(url)
        assert client.get_graph() == ""
        client.update("""CREATE GRAPH <urn:py-gsp:empty>;
            INSERT DATA {
                <urn:py-gsp:default> <urn:gsp-p> "默认" .
                GRAPH <urn:py-gsp:encoded%2F+&name#北京> { <urn:py-gsp:only> <urn:gsp-p> "苏州"@zh . }
            }""")
        snapshot = (dataset / "HEAD").read_bytes()
        assert client.get_graph() == '<urn:py-gsp:default> <urn:gsp-p> "默认" .\n'
        assert client.get_graph("urn:py-gsp:encoded%2F+&name#北京") == (
            '<urn:py-gsp:only> <urn:gsp-p> "苏州"@zh .\n')
        assert client.get_graph("urn:py-gsp:empty") == ""
        expect_error(lambda: client.get_graph("urn:py-gsp:missing"), 404, "graph_not_found")
        for invalid in ("", "relative", "<urn:bracketed>", "urn:has space"):
            try:
                client.get_graph(invalid)
            except ValueError:
                pass
            else:
                raise AssertionError("accepted invalid graph selector")
        assert (dataset / "HEAD").read_bytes() == snapshot
        print("Python Graph Store reads exactly one graph and distinguishes empty and missing graphs")
        client.update("CLEAR DEFAULT; DROP GRAPH <urn:py-gsp:empty>; DROP GRAPH <urn:py-gsp:encoded%2F+&name#北京>")
        try:
            request(url, "GET", path)
        except HTTPError as error:
            with error:
                assert error.code == 404 and json.load(error)["code"] == "graph_not_found"
        else:
            raise AssertionError("missing named graph was readable")
        with request(url, "PUT", path, b'<urn:a> <urn:p> "one" .') as response:
            assert response.status == 201
        with request(url, "GET", path, accept="application/n-triples") as response:
            assert response.headers.get_content_type() == "application/n-triples"
            assert response.read() == b'<urn:a> <urn:p> "one" .\n'
        with request(url, "POST", path, b'<urn:b> <urn:p> "two" .') as response:
            assert response.status == 204
        with request(url, "PUT", path, b'<urn:c> <urn:p> "replacement" .') as response:
            assert response.status == 204
        with request(url, "GET", path) as response:
            assert response.headers.get_content_type() == "text/turtle"
            assert response.read() == b'<urn:c> <urn:p> "replacement" .\n'
        try:
            request(url, "PUT", path, b"not RDF")
        except HTTPError as error:
            with error:
                assert error.code == 400 and json.load(error)["code"] == "invalid_rdf"
        else:
            raise AssertionError("invalid graph replacement succeeded")
        with request(url, "GET", path) as response:
            assert response.read() == b'<urn:c> <urn:p> "replacement" .\n'
        before = (dataset / "HEAD").read_bytes()
        malformed = b'<urn:valid> <urn:p> "term" .\n<urn:incomplete> <urn:p>'
        for method in ("PUT", "POST"):
            try:
                request(url, method, path, malformed)
            except HTTPError as error:
                with error:
                    assert error.code == 400 and json.load(error)["code"] == "invalid_rdf"
            else:
                raise AssertionError("partially valid N-Triples was accepted")
            assert (dataset / "HEAD").read_bytes() == before
        prefix, suffix = b'<urn:s> <urn:p> "', b'" .\n'
        large = prefix + b"a" * (1024 * 1024 - len(prefix) - len(suffix)) + suffix
        try:
            request(url, "PUT", path, large)
        except HTTPError as error:
            with error:
                assert error.code == 413 and json.load(error)["code"] == "request_too_large"
        else:
            raise AssertionError("oversized normalized update was accepted")
        assert (dataset / "HEAD").read_bytes() == before
        typed = b'_:b1 <urn:p> "001"^^<http://www.w3.org/2001/XMLSchema#integer> .'
        with request(url, "PUT", path, typed) as response:
            assert response.status == 204
        with request(url, "GET", path, accept="application/n-triples") as response:
            result = response.read()
            assert result.startswith(b"_:") and result.endswith(typed[len(b"_:b1"):] + b"\n"), result
        try:
            import rdflib  # noqa: F401 - the rdf extra enables protocol syntax coverage
        except ImportError:
            pass
        else:
            turtle = b'@prefix ex: <urn:turtle:> . ex:s ex:p "caf\xc3\xa9"@fr .'
            with request(url, "PUT", path, turtle, media="text/turtle") as response:
                assert response.status == 204
            with request(url, "GET", path, accept="application/n-triples") as response:
                assert response.read() == b'<urn:turtle:s> <urn:turtle:p> "caf\xc3\xa9"@fr .\n'
            try:
                request(url, "PUT", path, turtle + b" !", media="text/turtle")
            except HTTPError as error:
                with error:
                    assert error.code == 400 and json.load(error)["code"] == "invalid_rdf"
            else:
                raise AssertionError("invalid Turtle replacement succeeded")
            with request(url, "GET", path, accept="application/n-triples") as response:
                assert response.read() == b'<urn:turtle:s> <urn:turtle:p> "caf\xc3\xa9"@fr .\n'
            xml = b"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
              xmlns:p="urn:x:"><rdf:Description rdf:about="urn:x:s"><p:p>value</p:p>
              </rdf:Description></rdf:RDF>"""
            valid = (("application/rdf+xml", xml),
                     ("application/ld+json", b'{"@id":"urn:x:s","urn:x:p":"value"}'))
            for media, text in valid:
                with request(url, "PUT", path, text, media=media) as response:
                    assert response.status == 204
                with request(url, "GET", path, accept="application/n-triples") as response:
                    assert response.read() == b'<urn:x:s> <urn:x:p> "value" .\n'
            for media, syntax in (("application/rdf+xml", "xml"), ("application/ld+json", "json-ld")):
                with request(url, "GET", path, accept=media) as response:
                    assert response.headers.get_content_type() == media
                    exported = rdflib.Graph().parse(data=response.read(), format=syntax)
                    assert list(exported) == [(rdflib.URIRef("urn:x:s"), rdflib.URIRef("urn:x:p"), rdflib.Literal("value"))]
            for media, text in (
                ("application/rdf+xml", b"<!DOCTYPE rdf:RDF>" + xml),
                ("application/ld+json", b'{"@context":"file:///missing-context.jsonld"}'),
                ("application/ld+json", b'{"@id":"urn:g","@graph":[{"@id":"urn:s","urn:p":"o"}]}'),
            ):
                try:
                    request(url, "PUT", path, text, media=media)
                except HTTPError as error:
                    with error:
                        assert error.code == 400 and json.load(error)["code"] == "invalid_rdf"
                else:
                    raise AssertionError("out of scope RDF replacement succeeded")
            with request(url, "GET", path, accept="application/n-triples") as response:
                assert response.read() == b'<urn:x:s> <urn:x:p> "value" .\n'
        with request(url, "DELETE", path) as response:
            assert response.status == 204
        with request(url, "PUT", "/v1/data?default", b"<urn:d> <urn:p> <urn:o> .") as response:
            assert response.status == 204
        with request(url, "GET", "/v1/data?default") as response:
            assert response.read() == b"<urn:d> <urn:p> <urn:o> .\n"

    with serving(binary, dataset, False, dataset=True) as url:
        try:
            request(url, "DELETE", "/v1/data?default")
        except HTTPError as error:
            with error:
                assert error.code == 403 and json.load(error)["code"] == "read_only"
        else:
            raise AssertionError("read-only graph store accepted DELETE")


def optional_graph_encoding_is_bounded(binary, directory):
    from importlib.util import find_spec
    if find_spec("rdflib") is None:
        return
    from rdflib import Graph
    from triplebit_http import Client
    from triplebit_http.server import Endpoint
    dataset = directory / "bounded-graph-output"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"], input=(
        "INSERT DATA { GRAPH <urn:representation> { <urn:s> <urn:p> \"old\" } }"), text=True, check=True)
    route = "/v1/data?graph=urn%3Arepresentation"

    def get(url, accept, method="GET", extra=None):
        headers = {"Accept": accept}
        headers.update(extra or {})
        req = Request(url + route, method=method, headers=headers)
        try:
            response = urlopen(req, timeout=30)
        except HTTPError as error:
            response = error
        with response:
            return response.status, dict(response.headers), response.read()

    before = (dataset / "HEAD").read_bytes()
    with serving(binary, dataset, False, dataset=True) as url:
        version = json.loads(subprocess.check_output([binary, "dataset-list", dataset, "--json"]))["version"]
        pin = {"X-TripleBit-Expect-Version": version}
        expected = Graph().parse(data='<urn:s> <urn:p> "old" .', format="nt")
        from rdflib.compare import isomorphic
        for accept, syntax in (("application/rdf+xml", "xml"), ("application/ld+json", "json-ld")):
            status, headers, body = get(url, accept, extra=pin)
            assert status == 200 and headers["X-TripleBit-Dataset-Version"] == version
            assert isomorphic(Graph().parse(data=body, format=syntax), expected)
            status, head_headers, no_body = get(url, accept, "HEAD", extra=pin)
            assert status == 200 and not no_body and int(head_headers["Content-Length"]) == len(body)

        run = subprocess.run
        observed = []
        def slow(args, **kwargs):
            if len(args) > 3 and isinstance(args[3], str) and "triplebit_http.graph_encoding import main" in args[3]:
                observed.append(kwargs["timeout"])
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            return run(args, **kwargs)
        with patch("subprocess.run", side_effect=slow):
            status, _, raw = get(url, "application/rdf+xml", extra=pin)
        assert status == 504 and json.loads(raw)["code"] == "timeout" and len(observed) == 1 and observed[0] > 0
        assert (dataset / "HEAD").read_bytes() == before
        assert Client(url).get_graph("urn:representation") == '<urn:s> <urn:p> "old" .\n'

    # RDF/XML escaping can make a valid native result exceed the
    # representation cap; refuse it without returning partial RDF.
    # Avoid one enormous RDF term (which would primarily exercise native
    # lexical handling instead of the optional representation encoder).
    long_literal = "&" * 4096
    expanded = "".join(f'<urn:big:{i}> <urn:p> "{long_literal}" .\n' for i in range(900))
    subprocess.run([binary, "dataset-update", dataset, "-"], input=(
        'INSERT DATA { GRAPH <urn:representation> { ' + expanded + ' } }'),
        text=True, check=True)
    subprocess.run([binary, "dataset-checkpoint", dataset], check=True, capture_output=True)
    post = (dataset / "HEAD").read_bytes()
    def roomy(*args, **options):
        options["memory_mib"] = 64
        return Endpoint(*args, **options)
    with serving(binary, dataset, False, endpoint=roomy, dataset=True) as url:
        status, _, raw = get(url, "application/rdf+xml")
        assert status == 413 and json.loads(raw)["code"] == "result_too_large", (status, raw[:300])
        status, _, raw = get(url, "application/n-triples")
        assert status == 200 and len(raw.splitlines()) == 901
        assert ('<urn:big:0> <urn:p> "' + long_literal + '" .').encode() in raw
    assert (dataset / "HEAD").read_bytes() == post
    print("Optional Graph Store representations share the pinned deadline and output cap; timeout and oversized XML emit no partial RDF")


def single_graph_optional_parser_is_bounded(binary, directory):
    from importlib.util import find_spec
    from triplebit_http import Client
    dataset = directory / "bounded-single-rdf"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"], input=(
        "INSERT DATA { GRAPH <urn:bounded> { <urn:old> <urn:p> <urn:o> } }"), text=True, check=True)
    old = (dataset / "HEAD").read_bytes()
    route = "/v1/data?graph=urn%3Abounded"

    def put(url, body, media="text/turtle"):
        req = Request(url + route, method="PUT", data=body, headers={"Content-Type": media})
        try:
            response = urlopen(req, timeout=65)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.read()

    # This is a structural cap regression, not a parsing-speed test. On a
    # shared runner the 131,073 duplicate Turtle statements can require more
    # than ten seconds even on the preceding engine. Give the normal parser
    # enough fixture time to reach the cap; the injected timeout below still
    # verifies deadline rejection before publication.
    with serving(binary, dataset, True, dataset=True, timeout_ms=60000) as url:
        valid = b'<urn:new> <urn:p> <urn:o> .'
        if find_spec("rdflib") is None:
            assert put(url, valid)[0] == 415
            assert (dataset / "HEAD").read_bytes() == old
            return
        # A compact Turtle prefix expands to more than the 1 MiB
        # normalized-update cap, although the submitted document is small.
        huge_prefix = b"urn:" + b"x" * 4096
        expansion = b"@prefix ex: <" + huge_prefix + b"> .\n" + b"".join(
            f"ex:s{i} ex:p ex:o .\n".encode() for i in range(150))
        assert len(expansion) < 8192
        status, raw = put(url, expansion)
        assert status == 413 and json.loads(raw)["code"] == "request_too_large", (status, raw)
        assert (dataset / "HEAD").read_bytes() == old
        from triplebit_http.graph_document import MAX_TRIPLES
        duplicates = (b"@prefix x: <urn:> . x:s x:p " +
                      b",".join([b"x:o"] * (MAX_TRIPLES + 1)) + b" .")
        assert len(duplicates) < 1024 * 1024
        status, raw = put(url, duplicates)
        assert status == 413 and json.loads(raw)["code"] == "request_too_large", (status, raw)
        assert (dataset / "HEAD").read_bytes() == old

        # Deterministically exhaust the normalizer's parent deadline before
        # publication, then prove the native worker is still usable.
        run = subprocess.run
        observed = []
        def slow(args, **kwargs):
            if len(args) > 3 and isinstance(args[3], str) and "triplebit_http.graph_document import main" in args[3]:
                observed.append(kwargs["timeout"])
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            return run(args, **kwargs)
        with patch("subprocess.run", side_effect=slow):
            status, raw = put(url, valid)
        assert status == 504 and json.loads(raw)["code"] == "timeout" and len(observed) == 1
        assert observed[0] > 0 and (dataset / "HEAD").read_bytes() == old
        client = Client(url)
        assert client.get_graph("urn:bounded") == "<urn:old> <urn:p> <urn:o> .\n"
        assert put(url, valid)[0] == 204
        assert client.get_graph("urn:bounded") == "<urn:new> <urn:p> <urn:o> .\n"
    print("Optional single RDF graph normalization is isolated, bounded, and pre-publication failures preserve existing data")


def direct_graph_store(binary, directory):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    from importlib.util import find_spec

    dataset = directory / "direct-graph-store"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    route = "/v1/data/named/order-17"
    one = b"<urn:s> <urn:p> <urn:o> .\n"
    two = b"<urn:s2> <urn:p> <urn:o2> .\n"

    def call(url, method, target=route, body=None, extra=None):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
        headers = {"Content-Type": "application/n-triples", "Accept": "application/n-triples"}
        headers.update(extra or {})
        try:
            c.request(method, target, body=body, headers=headers)
            response = c.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            c.close()

    initial = (dataset / "HEAD").read_bytes()
    with serving(binary, dataset, True, dataset=True) as url:
        assert call(url, "GET")[0] == 404
        assert call(url, "PUT", body=one)[0] == 404
    assert (dataset / "HEAD").read_bytes() == initial

    with serving(binary, dataset, True, dataset=True, dataset_direct_graph_store=True) as url:
        client = Client(url)
        iri = url + route
        assert call(url, "GET")[0] == 404
        assert call(url, "PUT", body=one)[0] == 201
        assert call(url, "GET")[2] == one
        status, headers, body = call(url, "HEAD")
        assert status == 200 and int(headers["Content-Length"]) == len(one) and body == b""
        assert client.get_graph(iri) == one.decode()
        version = json.loads(subprocess.check_output([binary, "dataset-list", dataset, "--json"]))["version"]
        status, headers, body = call(url, "GET", extra={"X-TripleBit-Expect-Version": version})
        assert status == 200 and headers["X-TripleBit-Dataset-Version"] == version and body == one
        assert call(url, "POST", body=two)[0] == 204
        assert call(url, "GET")[0] == 200
        assert set(call(url, "GET")[2].splitlines()) == set((one + two).splitlines())
        assert call(url, "HEAD", extra={"X-TripleBit-Expect-Version": version})[0] == 409

        # Every rejected alias is checked before any graph mutation.
        before = (dataset / "HEAD").read_bytes()
        for bad in (route + "?", route + "?default", route + "?graph=urn:x",
                    "/v1/data/named/%6frder-17", route + "/../child", route + "/",
                    route + "//child", route + "/child%2Fother", route + "/a/b/c/d/e/f/g/h",
                    "/v1/data/named/" + "/".join(["x" * 128] * 4) + "/y",
                    "/v1/data/named/..", "//" + route.lstrip("/"), url + route):
            assert call(url, "PUT", bad, body=one)[0] in (400, 404), bad
        assert call(url, "PUT", body=one, extra={"Host": f"localhost:{urlsplit(url).port}"})[0] == 403
        assert (dataset / "HEAD").read_bytes() == before
        assert call(url, "PUT", body=two)[0] == 204
        assert client.get_graph(iri) == two.decode()
        child = route + "/person/1.ttl"
        assert call(url, "PUT", child, body=one)[0] == 201
        assert client.get_graph(url + child) == one.decode()
        assert client.get_graph(iri) == two.decode()
        assert call(url, "DELETE", child)[0] == 204
        alt = route + "-other"
        assert call(url, "POST", alt, body=one)[0] == 201
        assert client.get_graph(url + alt) == one.decode()

        if find_spec("rdflib") is not None:
            # A relative RDF IRI in a direct graph payload resolves against
            # the exact graph request IRI, not the indirect endpoint base.
            assert call(url, "PUT", body=b"<child> <urn:p> <urn:o> .",
                        extra={"Content-Type": "text/turtle"})[0] == 204
            expected = f"<{url}/v1/data/named/child> <urn:p> <urn:o> .\n".encode()
            assert call(url, "GET")[2] == expected
            rdfxml = (b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:p="urn:">'
                      b'<rdf:Description rdf:about="child"><p:p rdf:resource="urn:o"/></rdf:Description></rdf:RDF>')
            assert call(url, "PUT", body=rdfxml, extra={"Content-Type": "application/rdf+xml"})[0] == 204
            assert call(url, "GET")[2] == expected
            jsonld = b'{"@id":"child","urn:p":{"@id":"urn:o"}}'
            assert call(url, "PUT", body=jsonld, extra={"Content-Type": "application/ld+json"})[0] == 204
            assert call(url, "GET")[2] == expected
            multipart = (b'--direct-part\r\nContent-Disposition: form-data; name="rdf"\r\n'
                         b'Content-Type: text/turtle\r\n\r\n<other> <urn:p> <urn:o> .\r\n--direct-part--\r\n')
            assert call(url, "POST", body=multipart, extra={
                "Content-Type": "multipart/form-data; boundary=direct-part"})[0] == 204
            other = f"<{url}/v1/data/named/other> <urn:p> <urn:o> .\n".encode()
            assert set(call(url, "GET")[2].splitlines()) == set((expected+other).splitlines())
            assert call(url, "POST", child, body=multipart, extra={
                "Content-Type": "multipart/form-data; boundary=direct-part"})[0] == 201
            expected_child = f"<{url}{route}/person/other> <urn:p> <urn:o> .\n".encode()
            assert call(url, "GET", child)[2] == expected_child
            assert call(url, "DELETE", child)[0] == 204
        else:
            assert call(url, "PUT", body=b"<child> <urn:p> <urn:o> .",
                        extra={"Content-Type": "text/turtle"})[0] == 415

        assert call(url, "DELETE")[0] == 204
        assert call(url, "GET")[0] == 404 and call(url, "DELETE")[0] == 404
        assert client.get_graph(url + alt) == one.decode()
        assert client.get_graph() == ""

    # Use a fresh local credential configuration; a read token cannot
    # mutate via the direct alias, and graph-scoped modes reject the option.
    read_token, write_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    auth = directory / "direct-auth.json"
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"version": 1, "tokens": [
            {"role": "read", "sha256": hashlib.sha256(read_token.encode()).hexdigest()},
            {"role": "write", "sha256": hashlib.sha256(write_token.encode()).hexdigest()}]}, f)
    policy = AuthPolicy.load(auth)
    with serving(binary, dataset, True, dataset=True, dataset_direct_graph_store=True, auth_policy=policy) as url:
        reader = {"Authorization": f"Bearer {read_token}"}
        writer = {"Authorization": f"Bearer {write_token}"}
        assert call(url, "GET")[0] == 401
        assert call(url, "PUT", body=one, extra=reader)[0] == 403
        assert call(url, "PUT", body=one, extra=writer)[0] == 201
        assert call(url, "GET", extra=reader)[2] == one
        assert call(url, "DELETE", extra=reader)[0] == 403
        assert call(url, "DELETE", extra=writer)[0] == 204
    with serving(binary, dataset, False, dataset=True, dataset_direct_graph_store=True) as url:
        assert call(url, "PUT", body=one)[0] == 403
    for options in (dict(dataset=False),
                    dict(dataset=True, dataset_disk_reads=True, fixed_catalog_version="1-2"),
                    dict(dataset=True, auth_policy=AuthPolicy(3, ()))):
        try:
            Endpoint(binary, dataset, dataset_direct_graph_store=True, **options)
        except ValueError:
            pass
        else:
            raise AssertionError("direct Graph Store accepted incompatible data mode")
    from triplebit_http.direct_graph import direct_graph_base
    assert direct_graph_base("<http://127.0.0.1:7878/v1/data/named/person/1.ttl>") == (
        "http://127.0.0.1:7878/v1/data/named/person/1.ttl")
    for invalid in ("<https://127.0.0.1:7878/v1/data/named/x>",
                    "<http://localhost:7878/v1/data/named/x>",
                    "<http://127.0.0.1:07878/v1/data/named/x>",
                    "<http://127.0.0.1:7878/v1/data/named/x?>",
                    "<http://127.0.0.1:7878/v1/data/named/x/../y>"):
        try:
            direct_graph_base(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("noncanonical multipart graph base")
    print("Opt-in direct Graph Store maps one canonical URI; CRUD, version, aliases and access checks verified")


def native_workspace_refusal_is_not_corruption(binary, directory):
    from triplebit_http import Client
    from triplebit_http.server import Endpoint, engine_problem
    dataset = directory / "workspace-refusal"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"], input="CREATE GRAPH <urn:large>", text=True, check=True)
    long_literal = "x" * 300000
    update = ('INSERT DATA { GRAPH <urn:large> { <urn:s> <urn:p> "' +
              long_literal + '" . } }')
    subprocess.run([binary, "dataset-update", dataset, "-"], input=update, text=True, check=True)
    before = (dataset / "HEAD").read_bytes()
    wal, = dataset.glob("delta-*.txn")
    original = wal.read_bytes()
    query = "ASK { GRAPH <urn:large> { <urn:s> <urn:p> ?o } }"

    with serving(binary, dataset, False, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        expect_error(lambda: client.query(query), 422, "memory_budget")
        expect_error(lambda: client.get_graph("urn:large"), 422, "memory_budget")
        # Corruption or a missing component remains an internal failure, not
        # a resource refusal, and no native filesystem path is exposed.
        hidden = wal.with_suffix(".held")
        wal.rename(hidden)
        try:
            expect_error(lambda: client.query(query), 500, "engine_error")
            expect_error(lambda: client.get_graph("urn:large"), 500, "engine_error")
        finally:
            hidden.rename(wal)

    def roomy(*args, **options):
        options["memory_mib"] = 8
        return Endpoint(*args, **options)
    with serving(binary, dataset, False, endpoint=roomy, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        assert client.query(query) is True
        assert client.get_graph("urn:large") == f'<urn:s> <urn:p> "{long_literal}" .\n'
    assert (dataset / "HEAD").read_bytes() == before and wal.read_bytes() == original
    refused = engine_problem("line 3: disk write memory budget exceeded by input term", managed_update=True)
    malformed = engine_problem("line 3: expected a term", managed_update=True)
    assert (refused.status, refused.code) == (422, "memory_budget")
    assert (malformed.status, malformed.code) == (400, "invalid_sparql")
    print("Committed WAL workspace refusal maps to 422, missing files remain 500, larger budget reopens exact RDF")


def slow_request_headers_release_connection_slots(binary, directory):
    import socket
    from triplebit_http import Client
    dataset = directory / "slow-headers"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    before = (dataset / "HEAD").read_bytes()
    with serving(binary, dataset, True, dataset=True, workers=1, queue_size=0,
                 request_header_timeout_ms=350) as url:
        port = urlsplit(url).port

        def drip(initial, data):
            conn = socket.create_connection(("127.0.0.1", port), timeout=3)
            done = Event()
            started = time.monotonic()
            conn.sendall(initial)

            def sender():
                while not done.wait(.04):
                    try:
                        conn.sendall(data)
                    except OSError:
                        return
            thread = Thread(target=sender)
            thread.start()
            try:
                # An incomplete request line/header does not warrant a
                # success response. The server closes the connection.
                received = b""
                while True:
                    try:
                        block = conn.recv(4096)
                    except ConnectionResetError:
                        # BSD/macOS may deliver RST rather than EOF when the
                        # server closes with unread bytes from the drip sender.
                        # Either is a transport close, not an HTTP success.
                        break
                    if not block:
                        break
                    received += block
                assert not received or b" 200 " not in received and b" 204 " not in received
                assert time.monotonic() - started < 2
            finally:
                done.set()
                thread.join(timeout=2)
                conn.close()

        drip(b"POST /v1/sparql", b" ")
        drip((f"POST /v1/sparql HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
              "Content-Type: application/sparql-update\r\nX-Slow: ").encode(), b"x")
        assert (dataset / "HEAD").read_bytes() == before
        with urlopen(url + "/v1/metrics", timeout=5) as response:
            text = response.read().decode()
        assert "triplebit_request_header_timeouts_total 2\n" in text, text
        # A complete request including body bytes may arrive in one read.
        client = Client(url)
        client.update("INSERT DATA { <urn:after> <urn:p> <urn:o> }")
        # A 204 can reach the client immediately before the handler's
        # finally block releases the only engine admission slot. Permit
        # only bounded retries on an explicit pre-execution 503 busy;
        # a leaked slot, timeout, or wrong committed result still fails.
        observed, _ = with_busy_retry(lambda: client.query("ASK { <urn:after> <urn:p> <urn:o> }"))
        assert observed is True
    assert subprocess.check_output([binary, "dataset-export", dataset, "nquads"], text=True) == (
        "<urn:after> <urn:p> <urn:o> .\n")
    print("Absolute request-line/header deadline closes dripping connections, preserves normal buffered bodies and exact writes")


def slow_request_bodies_do_not_hold_admission(binary, directory):
    from triplebit_http import Client
    dataset = directory / "slow-request-bodies"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"], input=(
        "INSERT DATA { <urn:initial> <urn:p> <urn:o> . "
        "GRAPH <urn:slow> { <urn:old> <urn:p> <urn:o> } }"), text=True, check=True)
    before = (dataset / "HEAD").read_bytes()
    graph_path = "/v1/data?graph=urn%3Aslow"
    with serving(binary, dataset, True, dataset=True, timeout_ms=350, workers=2, queue_size=0) as url:
        port = urlsplit(url).port

        def drip(method, target, media):
            conn = HTTPConnection("127.0.0.1", port, timeout=3)
            done = Event()
            started = time.monotonic()
            conn.putrequest(method, target)
            conn.putheader("Content-Type", media)
            conn.putheader("Content-Length", "4096")
            conn.endheaders()
            conn.send(b" ")
            # Each fragment arrives well inside the normal socket's idle
            # timeout. Only an absolute body deadline frees the admitted slot.
            def sender():
                while not done.wait(0.04):
                    try:
                        conn.send(b" ")
                    except OSError:
                        return
            thread = Thread(target=sender)
            thread.start()
            try:
                response = conn.getresponse()
                assert response.status == 504, (method, target, response.status)
                assert json.loads(response.read())["code"] == "timeout"
                assert time.monotonic() - started < 2, (method, target)
            finally:
                done.set()
                thread.join(timeout=2)
                conn.close()

        for method, target, media in (
            ("POST", "/v1/sparql", "application/sparql-query"),
            ("POST", "/v1/sparql", "application/sparql-update"),
            ("POST", "/v1/sparql", "application/x-www-form-urlencoded"),
            ("POST", "/v1/explain", "application/sparql-query"),
            ("PUT", graph_path, "application/n-triples"),
            ("POST", graph_path, "application/n-triples"),
        ):
            drip(method, target, media)
            assert (dataset / "HEAD").read_bytes() == before

        # No blocked writer/reader admission remains after the timeouts.
        client = Client(url)
        assert client.get_graph("urn:slow") == "<urn:old> <urn:p> <urn:o> .\n"
        assert client.get_graph() == "<urn:initial> <urn:p> <urn:o> .\n"
        client.update("INSERT DATA { <urn:retry> <urn:p> <urn:o> }")
        assert "<urn:retry>" in client.get_graph()
    exact = subprocess.check_output([binary, "dataset-export", dataset, "nquads"], text=True)
    assert len(exact.splitlines()) == 3 and "<urn:retry>" in exact and "<urn:old>" in exact
    print("Slow SPARQL/Explain/Graph Store bodies time out before dispatch; admission and exact reopen preserved")


def concurrent_named_graph_store(binary, directory):
    """Another process can change a named graph after parsing, before the writer begins."""
    from importlib.util import find_spec
    from triplebit_http import Client
    from triplebit_http.server import Endpoint

    dataset = directory / "concurrent-graph-store"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    name = "urn:graph:concurrent"
    path = "/v1/data?graph=" + quote(name, safe="")
    other = "urn:graph:unrelated"
    doc = b'<urn:s> <urn:p> "new" .'
    old = b'<urn:s> <urn:p> "old" .'
    def cli(update):
        subprocess.run([binary, "dataset-update", dataset, "-"], input=update.encode(),
                       check=True, capture_output=True, timeout=10)
    cli(f"CREATE GRAPH <{other}>; INSERT DATA {{ GRAPH <{other}> {{ <urn:u> <urn:p> <urn:o> }} }}")
    steps, calls = [], []
    class InterleavingEndpoint(Endpoint):
        def execute(self, update, body, output, query_id=None, **kwargs):
            calls.append((update, kwargs.get("receipt_opcode")))
            if update and steps:
                cli(steps.pop(0))
            return super().execute(update, body, output, query_id, **kwargs)
    def request(url, method, body=None, media="application/n-triples"):
        headers = {"Content-Type": media}
        if method == "DELETE":
            body = None
        try:
            response = urlopen(Request(url + path, data=body, method=method, headers=headers), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.read()

    with serving(binary, dataset, True, InterleavingEndpoint, dataset=True) as url:
        client = Client(url)
        # Missing at HTTP entry; external CREATE commits before native begin.
        steps.append(f'CREATE GRAPH <{name}>; INSERT DATA {{ GRAPH <{name}> {{ {old.decode()} }} }}')
        calls.clear()
        assert request(url, "POST", doc) == (204, b"")
        assert calls == [(True, b"G")], calls
        assert set(client.get_graph(name).splitlines()) == {old.decode(), doc.decode()}
        # Existing at entry, but external DROP commits before native begin.
        steps.append(f"DROP GRAPH <{name}>")
        calls.clear()
        assert request(url, "PUT", doc) == (201, b"")
        assert calls == [(True, b"G")]
        assert client.get_graph(name) == doc.decode() + "\n"
        # A missing DELETE is a metadata-only no-op.
        cli(f"DROP GRAPH <{name}>")
        before = (dataset / "HEAD").read_bytes()
        code, data = request(url, "DELETE")
        assert code == 404 and json.loads(data)["code"] == "graph_not_found"
        assert (dataset / "HEAD").read_bytes() == before
        # A missing graph becomes present after admission. DELETE must
        # actually drop it rather than answering from an earlier preflight.
        steps.append(f"CREATE GRAPH <{name}>")
        calls.clear()
        assert request(url, "DELETE") == (204, b"")
        assert calls == [(True, b"G")]
        expect_error(lambda: client.get_graph(name), 404, "graph_not_found")
        cli(f"CREATE GRAPH <{name}>")
        steps.append(f"DROP GRAPH <{name}>")
        code, data = request(url, "DELETE")
        assert code == 404 and json.loads(data)["code"] == "graph_not_found"
        if find_spec("rdflib") is not None:
            boundary = "status-concurrency"
            multi = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"rdf\"\r\n"
                     "Content-Type: application/n-triples\r\n\r\n").encode() + doc + f"\r\n--{boundary}--\r\n".encode()
            steps.append(f"CREATE GRAPH <{name}>")
            assert request(url, "POST", multi, f"multipart/form-data; boundary={boundary}") == (204, b"")
            steps.append(f"DROP GRAPH <{name}>")
            assert request(url, "POST", multi, f"multipart/form-data; boundary={boundary}") == (201, b"")
            assert client.get_graph(name) == doc.decode() + "\n"
            cli(f"DROP GRAPH <{name}>")
        # Two independent services and actual native workers, not merely
        # threads sharing the service's writer mutex.
        with serving(binary, dataset, True, dataset=True) as second:
            with ThreadPoolExecutor(max_workers=2) as pool:
                a = pool.submit(request, url, "POST", old)
                b = pool.submit(request, second, "POST", doc)
                result = [a.result(), b.result()]
            assert sorted(code for code, _ in result) in ([201, 204], [201, 409]), result
            expected = set()
            for (code, data), triple in zip(result, (old, doc)):
                if code == 409:
                    assert json.loads(data)["write_outcome"] == "not_committed"
                else:
                    expected.add(triple.decode())
            assert set(client.get_graph(name).splitlines()) == expected
        assert client.get_graph(other) == "<urn:u> <urn:p> <urn:o> .\n"

    # A malformed private frame cannot mutate another graph or be reported as
    # a successful named operation. The worker stays usable for the next frame.
    before = (dataset / "HEAD").read_bytes()
    frames = [
        b"A\n<urn:graph:concurrent>\nDROP GRAPH <urn:graph:unrelated>",
        b"A\n<urn:graph:concurrent>\nCREATE SILENT GRAPH <urn:graph:concurrent>; INSERT DATA { GRAPH <urn:graph:unrelated> { <urn:bad> <urn:p> <urn:o> } }",
        b"D\n<urn:graph:concurrent>\nDROP ALL",
        b"X\n<urn:graph:concurrent>\nDROP GRAPH <urn:graph:concurrent>",
    ]
    missing = b"D\n<urn:graph:missing>\nDROP GRAPH <urn:graph:missing>"
    encoded = b"".join(b"G " + str(len(frame)).encode() + b"\n" + frame for frame in [*frames, missing])
    raw = subprocess.run([binary, "dataset-protocol-worker", dataset, "--memory-mib", "1"],
                         input=encoded, check=True, capture_output=True, timeout=10).stdout
    stream = BytesIO(raw)
    for _ in frames:
        header = stream.readline().split()
        assert header[0] == b"ERR", raw
        assert len(stream.read(int(header[1]))) == int(header[1])
    header = stream.readline().split()
    assert header[:2] == [b"OK", b"-"] and header[-1] == b"3"
    assert stream.read(3) == b"404"
    assert not stream.read() and (dataset / "HEAD").read_bytes() == before
    with serving(binary, dataset, False, dataset=True) as url:
        client = Client(url)
        assert set(client.get_graph(name).splitlines()) == expected
        assert client.get_graph(other) == "<urn:u> <urn:p> <urn:o> .\n"
    print("Named Graph Store transaction statuses follow external lifecycle changes and competing writers")


def generated_graph_store(binary, directory):
    """Generated locations are identifiers, and CREATE + upload is atomic."""
    from importlib.util import find_spec
    from uuid import UUID
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint, Problem, MAX_REQUEST_BYTES

    db = directory / "generated-graphs"
    subprocess.run([binary, "dataset-create", db], check=True)
    head = db / "HEAD"
    payload = b'_:person <urn:p> "value" .'
    known = {}
    available = find_spec("rdflib") is not None

    def request(url, status, *, target="/v1/data", method="POST", body=payload,
                media="application/n-triples", code=None, extra=None, generated=False):
        headers = {"Content-Type": media, **(extra or {})}
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
        try:
            conn.request(method, target, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            assert response.status == status, (target, response.status, status, data[:300])
            locations = response.headers.get_all("Location") or []
            if generated:
                assert status == 201 and len(locations) == 1 and not data
                location = locations[0]
                assert location.startswith("urn:uuid:") and UUID(location[9:]).version == 4
                assert location == "urn:uuid:" + str(UUID(location[9:]))
                assert response.headers["Cache-Control"] == "no-store"
                assert response.headers["Content-Length"] == "0"
                return location
            assert not locations, locations
            if code:
                assert json.loads(data)["code"] == code, data
            return data
        finally:
            conn.close()

    boundary = "generated-graph-proof"
    multipart_media = "multipart/form-data; boundary=" + boundary
    def multipart(parts):
        return b"".join(
            (f"--{boundary}\r\nContent-Disposition: form-data; name=graph\r\n"
             f"Content-Type: {media}\r\n\r\n").encode() + body + b"\r\n"
            for media, body in parts
        ) + f"--{boundary}--\r\n".encode()

    multi = multipart([("application/n-triples", b'_:same <urn:p> "one" .'),
                       ("text/turtle", b'_:same <urn:p> "two" .')])
    documents = [("application/n-triples", payload),
                 ("text/turtle", b'@prefix e: <urn:e:> . e:s e:p "turtle" .'),
                 ("application/rdf+xml", b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:p="urn:x:"><rdf:Description rdf:about="urn:x:s"><p:p>xml</p:p></rdf:Description></rdf:RDF>'),
                 ("application/ld+json", b'{"@id":"urn:x:s","urn:x:p":"json"}'),
                 (multipart_media, multi)]
    with serving(binary, db, True, dataset=True, dataset_disk_reads=True,
                 dataset_bounded_data_writes=True, workers=4) as url:
        client = Client(url)
        client.update('INSERT DATA { <urn:seed> <urn:p> "default" . }')
        default = client.get_graph()
        one = request(url, 201, generated=True)
        two = request(url, 201, generated=True)
        assert one != two
        for iri in (one, two):
            known[iri] = client.get_graph(iri)
            assert known[iri].startswith("_:") and known[iri].endswith(' <urn:p> "value" .\n')
        assert client.query(f'ASK {{ GRAPH <{one}> {{ ?b <urn:p> "value" }} GRAPH <{two}> {{ ?b <urn:p> "value" }} }}') is False
        empty = request(url, 201, body=b"", generated=True)
        known[empty] = client.get_graph(empty)
        assert known[empty] == ""
        if available:
            for media, doc in documents[1:]:
                iri = request(url, 201, media=media, body=doc, generated=True)
                known[iri] = client.get_graph(iri)
            from rdflib import Graph, Literal, URIRef
            merged = Graph().parse(data=known[iri], format="nt")
            first, = merged.subjects(URIRef("urn:p"), Literal("one"))
            second, = merged.subjects(URIRef("urn:p"), Literal("two"))
            assert first != second and len(merged) == 2
        else:
            before = head.read_bytes()
            request(url, 415, media="text/turtle", body=b"<urn:s> <urn:p> <urn:o> .", code="rdf_dependency")
            request(url, 415, media=multipart_media, body=multi, code="rdf_dependency")
            assert head.read_bytes() == before

        # A generated-name collision is a strict CREATE failure inside the
        # same native transaction, across all available parsing paths.
        before = head.read_bytes()
        with patch("triplebit_http.server.uuid4", return_value=UUID(one[9:])):
            for media, doc in (documents if available else documents[:1]):
                failure = request(url, 409, body=doc, media=media, code="graph_exists")
                assert json.loads(failure)["write_outcome"] == "not_committed"
                assert head.read_bytes() == before and client.get_graph(one) == known[one]

        for target in ("/v1/data?", "/v1/data?graph=", "/v1/data?graph=urn:a&graph=urn:b",
                       "/v1/data?default&graph=urn:a", "/v1/data?other=x", url + "/v1/data",
                       "//v1/data"):
            request(url, 400, target=target, code="graph_target")
        for method in ("GET", "HEAD", "PUT", "DELETE"):
            request(url, 400, method=method, body=None if method in ("GET", "HEAD", "DELETE") else payload,
                    code="graph_target" if method != "HEAD" else None)
        request(url, 400, body=b'<urn:first> <urn:p> <urn:o> .\n<urn:incomplete> <urn:p>', code="invalid_rdf")
        request(url, 400, body=b"\xff", code="encoding")
        request(url, 415, media="text/plain", code="content_type")
        request(url, 415, media="application/n-triples; charset=iso-8859-1", code="content_type")
        request(url, 415, extra={"Content-Encoding": "gzip"}, code="content_type")
        request(url, 413, body=b"", extra={"Content-Length": str(MAX_REQUEST_BYTES + 1)}, code="request_too_large")
        # The source document fits, but strict CREATE plus the normalized
        # INSERT must also fit before submission.
        prefix, suffix = b'<urn:s> <urn:p> "', b'" .\n'
        fits = prefix + b"x" * (MAX_REQUEST_BYTES - len(prefix) - len(suffix)) + suffix
        request(url, 413, body=fits, code="request_too_large")
        request(url, 403, extra={"Host": "untrusted.invalid"}, code="host")
        request(url, 403, extra={"Origin": "https://untrusted.invalid"}, code="origin")
        version = client.list_graphs().version
        request(url, 400, extra={"X-TripleBit-Expect-Version": version}, code="graph_version")
        request(url, 400, extra={"X-TripleBit-Write-ID": "a" * 32}, code="write_request_id")
        if available:
            request(url, 400, media="text/turtle", body=b"<urn:s> <urn:p>", code="invalid_rdf")
            request(url, 400, media="application/ld+json", body=b'{"@context":"file:///missing"}', code="invalid_rdf")
            request(url, 400, media=multipart_media,
                    body=multipart([("application/n-triples", payload), ("text/turtle", b"<urn:s> <urn:p>")]),
                    code="invalid_rdf")
        assert head.read_bytes() == before

        # A dispatched failure must not be turned into a successful 201 or
        # emit a Location header. Actual native conflict was tested above.
        with patch.object(Endpoint, "execute", side_effect=Problem(503, "engine_unavailable", "test fault")):
            request(url, 503, code="engine_unavailable")
        assert head.read_bytes() == before

        def create(index):
            data = f'<urn:c{index}> <urn:p> "concurrent" .\n'
            return request(url, 201, body=data.encode(), generated=True), data
        with ThreadPoolExecutor(max_workers=4) as pool:
            for iri, data in pool.map(create, range(4)):
                assert iri not in known
                known[iri] = data
                assert client.get_graph(iri) == data
        assert client.get_graph() == default
        assert set(client.list_graphs().graphs) == {None, *known}
        version = client.list_graphs().version

    before = head.read_bytes()
    # The persisted catalog and all graph contents survive a service reopen.
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        client = Client(url)
        assert set(client.list_graphs().graphs) == {None, *known}
        for iri, value in known.items():
            assert client.get_graph(iri) == value
        assert client.get_graph() == default
        request(url, 403, code="read_only")
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True, fixed_catalog_version=version) as url:
        request(url, 404, code="not_found")
    assert head.read_bytes() == before

    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "operator", "write")}
    auth = directory / "generated-auth.json"
    auth.touch(mode=0o600)
    auth.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in tokens.items()]}), encoding="utf-8")
    with serving(binary, db, True, dataset=True, auth_policy=AuthPolicy.load(auth)) as url:
        request(url, 401, code="unauthenticated")
        for role in ("read", "operator"):
            request(url, 403, code="forbidden", extra={"Authorization": "Bearer " + tokens[role]})
        assert head.read_bytes() == before
        iri = request(url, 201, generated=True, extra={"Authorization": "Bearer " + tokens["write"]})
        assert Client(url, token=tokens["read"]).get_graph(iri).endswith(' <urn:p> "value" .\n')

    before = head.read_bytes()
    # Timeout while reading a partial request or parsing before submission.
    with serving(binary, db, True, dataset=True, timeout_ms=250) as url:
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            conn.putrequest("POST", "/v1/data")
            conn.putheader("Content-Type", "application/n-triples")
            conn.putheader("Content-Length", "50")
            conn.endheaders(b"<")
            response = conn.getresponse()
            assert response.status == 504 and json.loads(response.read())["code"] == "timeout"
            assert not response.headers.get_all("Location")
        finally:
            conn.close()
        run = subprocess.run
        def slow(args, **kwargs):
            if len(args) > 1 and args[1] == "protocol-normalize-nt":
                return run([sys.executable, "-I", "-c", "import time; time.sleep(5)"], **kwargs)
            return run(args, **kwargs)
        with patch("triplebit_http.server.subprocess.run", side_effect=slow):
            request(url, 504, code="timeout")
    assert head.read_bytes() == before
    standalone = directory / "generated-standalone.tb"
    subprocess.run([binary, "build", "-", standalone], input=b"", check=True)
    with serving(binary, standalone, True) as url:
        request(url, 404, code="not_found")
    print("Generated Graph Store locations: strict atomic CREATE, unique concurrent names, parser and auth failures, reopen and timeout passed")


def api_authentication(binary, directory):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy

    base = directory / "auth-dataset"
    subprocess.run([binary, "dataset-create", base], check=True, timeout=15)
    config = directory / "api-auth.json"
    # Synthetic high-entropy tokens, never printed or placed in argv.
    token = {role: secrets.token_urlsafe(32) for role in ("read", "write", "operator")}
    entries = [{"role": role, "sha256": hashlib.sha256(value.encode("ascii")).hexdigest()}
               for role, value in token.items()]
    document = {"version": 1, "tokens": entries}
    config.write_text(json.dumps(document), encoding="utf-8")
    config.chmod(0o600)
    policy = AuthPolicy.load(config)

    def fetch(url, method, path, role=None, data=None, media=None, extra=None):
        headers = {} if extra is None else dict(extra)
        if role is not None:
            headers["Authorization"] = "Bearer " + token[role]
        if media:
            headers["Content-Type"] = media
        request = Request(url + path, data=data, method=method, headers=headers)
        try:
            response = urlopen(request, timeout=4)
        except HTTPError as error:
            response = error
        with response:
            assert response.headers.get("Cache-Control") == "no-store"
            assert response.headers.get("Connection") == "close"
            return response.status, response.headers, response.read()

    def denied(*args, status, code, **kwargs):
        actual, headers, body = fetch(*args, **kwargs)
        assert actual == status, (actual, body)
        if args[1] == "HEAD":
            assert not body
        else:
            assert json.loads(body)["code"] == code
        if status == 401:
            assert headers.get("WWW-Authenticate") == 'Bearer realm="TripleBit"'

    def accepts(url, role, query):
        status, _, body = fetch(url, "POST", "/v1/sparql", role, query.encode("utf-8"),
                                "application/sparql-query")
        assert status == 200
        return json.loads(body)["boolean"]

    read_path = "/v1/sparql?" + urlencode({"query": "ASK { <urn:auth-probe> ?p ?o }"})
    update = b"INSERT DATA { <urn:auth-probe> <urn:p> <urn:o> }"
    form = urlencode({"update": update.decode("utf-8")}).encode()
    graph_write = ("PUT", "/v1/data?graph=urn%3Aauth-created")
    redacted = StringIO()
    with redirect_stderr(redacted):
        with serving(binary, base, True, dataset=True, auth_policy=policy) as url:
            status, _, plain = fetch(url, "GET", "/v1/live")
            assert status == 200 and json.loads(plain) == {"status": "alive"}
            for method, path in (("GET", read_path), ("POST", "/v1/sparql"),
                                 ("GET", "/v1/data?default"), ("HEAD", "/v1/data?default"),
                                 ("GET", "/v1/graphs"), ("POST", "/v1/explain"), ("POST", "/v1/retrieve"),
                                 ("GET", "/v1/metrics"), ("GET", "/v1/ready"), ("GET", "/workbench")):
                denied(url, method, path, status=401, code="unauthenticated")
            assert not accepts(url, "read", "ASK { ?s ?p ?o }")
            assert fetch(url, "GET", read_path, "read")[0] == 200
            assert fetch(url, "HEAD", "/v1/data?default", "read")[0] == 200
            denied(url, "GET", "/workbench", "read", status=404, code="not_found")
            denied(url, "GET", read_path, "read", extra={"Origin": "https://elsewhere.invalid"},
                   status=403, code="origin")
            denied(url, "GET", read_path, extra={"Authorization": "Bearer " + secrets.token_urlsafe(32)},
                   status=401, code="unauthenticated")
            for role in ("read", "write"):
                for resource in ("/v1/ready", "/v1/metrics", "/v1/queries"):
                    denied(url, "GET", resource, role, status=403, code="forbidden")
                denied(url, "DELETE", "/v1/queries/auth-check", role, status=403, code="forbidden")
            for resource in ("/v1/ready", "/v1/metrics", "/v1/queries"):
                assert fetch(url, "GET", resource, "operator")[0] == 200

            # Authenticate before awaiting a body; reject duplicate credentials
            # even when both are identical and individually valid.
            port = urlsplit(url).port
            for headers in ([], [token["read"], token["read"]]):
                with _http_connection(port) as wire:
                    wire.putrequest("POST", "/v1/sparql")
                    wire.putheader("Content-Type", "application/sparql-update")
                    wire.putheader("Content-Length", "64")
                    for value in headers:
                        wire.putheader("Authorization", "Bearer " + value)
                    wire.endheaders()
                    with wire.getresponse() as response:
                        assert response.status == 401 and json.load(response)["code"] == "unauthenticated"

            initial = (base / "HEAD").read_bytes()
            for role in ("read", "operator"):
                denied(url, "POST", "/v1/sparql", role, update, "application/sparql-update",
                       status=403, code="forbidden")
                denied(url, "POST", "/v1/sparql", role, form, "application/x-www-form-urlencoded",
                       status=403, code="forbidden")
                denied(url, *graph_write, role, b"<urn:s> <urn:p> <urn:o> .", "application/n-triples",
                       status=403, code="forbidden")
                denied(url, "POST", "/v1/data?default", role, b"<urn:s> <urn:p> <urn:o> .",
                       "application/n-triples", status=403, code="forbidden")
                denied(url, "DELETE", "/v1/data?default", role, status=403, code="forbidden")
            assert (base / "HEAD").read_bytes() == initial
            assert fetch(url, "POST", "/v1/sparql", "write", update, "application/sparql-update")[0] == 204
            assert accepts(url, "read", "ASK { <urn:auth-probe> <urn:p> <urn:o> }")
            reader = Client(url, token=token["read"])
            writer = Client(url + "/", token=token["write"])
            operator = Client(url, token=token["operator"])
            assert reader.query("ASK { <urn:auth-probe> <urn:p> <urn:o> }") is True
            assert reader.list_graphs().graphs == (None,)
            assert "<urn:auth-probe> <urn:p> <urn:o> ." in reader.get_graph()
            expect_error(Client(url).get_graph, 401, "unauthenticated")
            assert operator.list_queries() == ()
            expect_error(lambda: reader.list_queries(), 403, "forbidden")
            expect_error(lambda: reader.update("CLEAR DEFAULT"), 403, "forbidden")
            expect_error(lambda: Client(url).query("ASK { ?s ?p ?o }"), 401, "unauthenticated")
            writer.update("INSERT DATA { <urn:sdk-write> <urn:p> <urn:o> }")
            assert reader.query("ASK { <urn:sdk-write> <urn:p> <urn:o> }") is True
            form_write = urlencode({"update": "INSERT DATA { <urn:form-write> <urn:p> <urn:o> }"}).encode()
            assert fetch(url, "POST", "/v1/sparql", "write", form_write,
                         "application/x-www-form-urlencoded")[0] == 204
            assert accepts(url, "read", "ASK { <urn:form-write> <urn:p> <urn:o> }")
            assert fetch(url, *graph_write, "write", b"<urn:g> <urn:p> <urn:o> .",
                         "application/n-triples")[0] == 201
            assert fetch(url, "DELETE", graph_write[1], "write")[0] == 204

        with serving(binary, base, False, dataset=True, auth_policy=policy) as url:
            denied(url, "POST", "/v1/sparql", "write", form, "application/x-www-form-urlencoded",
                   status=403, code="read_only")
    logs = redacted.getvalue()
    assert "API request status=" in logs and "auth-probe" not in logs
    assert not any(value in logs for value in token.values())

    def fail_config(path, message):
        denied_process = subprocess.run(
            [sys.executable, "-m", "triplebit_http.server", str(base), "--dataset", "--binary", str(binary),
             "--port", "0", "--auth-config", str(path)],
            env={**os.environ, "PYTHONPATH": str(Path(sys.path[0]))},
            capture_output=True, text=True, timeout=5)
        assert denied_process.returncode == 2 and not denied_process.stdout
        assert message in denied_process.stderr and not any(value in denied_process.stderr for value in token.values())

    config.chmod(0o644)
    fail_config(config, "owner-only file")
    config.chmod(0o600)
    link = directory / "api-auth-link.json"
    link.symlink_to(config)
    fail_config(link, "owner-only file")
    pipe = directory / "api-auth-pipe"
    os.mkfifo(pipe, 0o600)
    fail_config(pipe, "owner-only file")
    for bad in ({"version": True, "tokens": entries}, {"version": 1, "tokens": [entries[0], entries[0]]},
                {"version": 1, "tokens": [{"role": "write", "sha256": token["write"]}]},
                {"version": 1, "tokens": []}):
        config.write_text(json.dumps(bad), encoding="utf-8")
        fail_config(config, "invalid API credentials configuration")
    for bad_file in ('{"version":1,"version":1,"tokens":[]}', " " * (16 * 1024 + 1)):
        config.write_text(bad_file, encoding="utf-8")
        fail_config(config, "invalid API credentials configuration")
    print("Loopback API credentials enforce authentication, roles, no-store and write gates")


def offline_audit_verification(root):
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.audit_verify import verify_audit, VerificationFailure

    work = (root / "verify-audit").resolve()
    work.mkdir(mode=0o700)
    journals = []
    for version in (1, 2):
        path = work / f"audit-v{version}.jsonl"
        with AuthorizationAudit(path, version=version) as audit:
            audit.record("authenticate", None, "deny", "unauthenticated")
            audit.record("operator", "operator", "allow", "authorized",
                         principal_id="synthetic-operator" if version == 2 else None)
        before = path.read_bytes()
        expected = {"status": "valid", "version": version, "records": 2, "allowed": 1, "denied": 1,
                    "bytes": len(before), "sha256": hashlib.sha256(before).hexdigest()}
        assert verify_audit(path, len(before)) == expected
        assert path.read_bytes() == before
        journals.append(before)
    empty = work / "empty.jsonl"
    empty.touch(mode=0o600)
    assert verify_audit(empty) == {"status": "valid", "version": None, "records": 0, "allowed": 0,
                                   "denied": 0, "bytes": 0, "sha256": hashlib.sha256(b"").hexdigest()}

    def expect(path, reason, line=None, limit=256*1024*1024):
        try:
            verify_audit(path, limit)
        except VerificationFailure as error:
            assert (error.reason, error.line) == (reason, line), (error.reason, error.line)
        else:
            raise AssertionError("invalid journal accepted")
    first, second = journals[0].splitlines(keepends=True)
    cases = [
        (journals[0][:-1], "partial_record", 2),
        (second + first, "invalid_sequence", 1),
        (first + second.replace(b'"sequence":2', b'"sequence":3'), "invalid_sequence", 2),
        (first + second.replace(b'"sequence":2', b'"sequence":true'), "invalid_sequence", 2),
        (first + second.replace(b'"sequence":2', br'"sequence":2,"sequ\u0065nce":2'), "invalid_record", 2),
        (first + second.replace(b'"authorized"', b'"untrusted-secret-value"'), "invalid_record", 2),
        (first + second.replace(b'"event":"authorization"', b'"event":"authorization","secret":"x"'), "invalid_record", 2),
        (first + journals[1].splitlines(keepends=True)[1], "invalid_version", 2),
        (first + b"!" * 4096 + b"\n", "record_too_large", 2),
        (first + b"\xff\n", "invalid_record", 2),
    ]
    for index, (data, reason, line) in enumerate(cases):
        path = work / f"malformed-{index}.jsonl"
        path.write_bytes(data)
        path.chmod(0o600)
        expect(path, reason, line)
        assert path.read_bytes() == data
    path = work / "audit-v1.jsonl"
    expect(path, "size_limit", limit=len(journals[0])-1)
    expect(Path("relative"), "unsafe_file")
    unsafe = work / "unsafe.jsonl"
    unsafe.write_bytes(journals[0])
    unsafe.chmod(0o644)
    expect(unsafe, "unsafe_file")
    linked = work / "linked.jsonl"
    linked.symlink_to(path)
    expect(linked, "unsafe_file")
    fifo = work / "fifo.jsonl"
    os.mkfifo(fifo, 0o600)
    expect(fifo, "unsafe_file")
    hard = work / "hard.jsonl"
    os.link(path, hard)
    expect(path, "unsafe_file")
    hard.unlink()

    # Mutate only a disposable test log during a scan; no clean receipt.
    original_fstat = os.fstat
    with patch("triplebit_http.audit_verify.os.fstat") as touched:
        calls = 0
        def changed(fd):
            nonlocal calls
            info = original_fstat(fd)
            if info.st_mode & 0o170000 == 0o100000:
                calls += 1
                if calls == 2:
                    with path.open("ab") as target:
                        target.write(b"external append")
                    info = original_fstat(fd)
            return info
        touched.side_effect = changed
        expect(path, "file_changed")
    # The native package launcher prints only fixed diagnostics.
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    command = [sys.executable, "-m", "triplebit_http.audit_verify"]
    valid = subprocess.run([*command, str(work / "audit-v2.jsonl")], env=env,
                           capture_output=True, timeout=10, check=True)
    assert json.loads(valid.stdout)["records"] == 2 and b"synthetic-operator" not in valid.stdout
    invalid = subprocess.run([*command, str(work / "malformed-5.jsonl")], env=env,
                             capture_output=True, timeout=10)
    assert invalid.returncode == 1 and json.loads(invalid.stdout) == {"status": "invalid", "reason": "invalid_record", "line": 2}
    assert b"untrusted-secret-value" not in invalid.stdout+invalid.stderr
    print("Offline audit verifier: exact v1/v2 counts and SHA, malformed or changing/unsafe files rejected, no record output")


def bounded_authorization_audit(binary, root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit, AuditUnavailable

    work = (root / "bounded-audit").resolve()
    work.mkdir(mode=0o700)
    base = work / "dataset"
    subprocess.run([binary, "dataset-create", base], check=True)
    token = secrets.token_urlsafe(32)
    cfg = work / "roles.json"
    cfg.write_text(json.dumps({"version": 1, "tokens": [
        {"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()}]}))
    cfg.chmod(0o600)
    policy = AuthPolicy.load(cfg)
    def files():
        return {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}
    def update(url):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            c.request("POST", "/v1/sparql", b"INSERT DATA { <urn:blocked> <urn:p> <urn:o> }",
                      {"Authorization": "Bearer " + token, "Content-Type": "application/sparql-update"})
            response = c.getresponse()
            return response.status, response.read()
        finally:
            c.close()
    def reject(url):
        before = files()
        status, body = update(url)
        assert status == 503 and json.loads(body)["code"] == "audit_unavailable", (status, body)
        assert files() == before
        with urlopen(url + "/v1/live", timeout=5) as response:
            assert response.status == 200

    sample = work / "sample.jsonl"
    with AuthorizationAudit(sample) as audit, patch("triplebit_http.auth_audit.time.time_ns", return_value=1234567890123000000):
        audit.record("write", "write", "allow", "authorized")
    line = sample.read_bytes()
    exact = work / "exact.jsonl"
    with AuthorizationAudit(exact, max_bytes=len(line)) as audit, patch("triplebit_http.auth_audit.time.time_ns", return_value=1234567890123000000):
        audit.record("write", "write", "allow", "authorized")
        assert exact.read_bytes() == line
        for _ in range(2):
            try:
                audit.record("write", "write", "allow", "authorized")
            except AuditUnavailable:
                pass
            else:
                raise AssertionError("full audit accepted an event")
        assert exact.read_bytes() == line
    for invalid in (0, -1, True, 2**63, 1.0):
        path = work / "invalid.jsonl"
        try:
            AuthorizationAudit(path, max_bytes=invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid cap accepted")
        assert not path.exists()

    capped = work / "capped.jsonl"
    with AuthorizationAudit(capped, max_bytes=1) as audit, serving(
            binary, base, True, dataset=True, auth_policy=policy, auth_audit=audit) as url:
        reject(url)
        reject(url)
        assert capped.read_bytes() == b""

    for change in ("truncate", "append"):
        path = work / (change + ".jsonl")
        with AuthorizationAudit(path) as audit, serving(
                binary, base, True, dataset=True, auth_policy=policy, auth_audit=audit) as url:
            audit.record("write", "write", "allow", "authorized")
            original = path.read_bytes()
            inode = path.stat().st_ino
            if change == "truncate":
                path.write_bytes(original[:-2])
            else:
                with path.open("ab") as f:
                    f.write(b"external append\n")
            assert path.stat().st_ino == inode
            altered = path.read_bytes()
            reject(url)
            assert path.read_bytes() == altered
            # Restoring the byte count later does not revive the failed sink.
            path.write_bytes(original)
            reject(url)
            assert path.read_bytes() == original

    # CLI validation must happen before file creation and bind.
    command = [sys.executable, "-m", "triplebit_http.server", base, "--binary", binary,
               "--dataset", "--port", "0", "--auth-config", cfg]
    path = work / "cli-invalid.jsonl"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    for flags in (["--auth-audit-max-bytes", "1024"],
                  ["--auth-audit-log", path, "--auth-audit-max-bytes", "0"]):
        proc = subprocess.run([*command, *flags], env=env, capture_output=True, timeout=10)
        assert proc.returncode == 2 and b"--auth-audit-max-bytes" in proc.stderr and not path.exists()
    # Check launcher option on a real protected request as well.
    path = work / "cli-capped.jsonl"
    proc = subprocess.Popen([*command, "--allow-update", "--auth-audit-log", path,
                             "--auth-audit-max-bytes", "1"], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    try:
        import select
        ready, _, _ = select.select([proc.stdout], [], [], 10)
        assert ready, "server did not start"
        url = proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        reject(url)
        assert not path.read_bytes()
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.communicate(timeout=10)
    print("Audit capacity and same-inode size changes fail closed without a partial append or dataset mutation")


def storage_capacity_metrics(binary, root):
    from types import SimpleNamespace

    # Exercise a noncanonical caller path even on Linux, where a
    # temporary root usually does not include macOS's /var symlink.
    real_root = root / "capacity-real"
    real_root.mkdir()
    alias = root / "capacity-alias"
    alias.symlink_to(real_root.resolve(strict=True), target_is_directory=True)
    root = alias
    dataset = root / "capacity-dataset"
    snapshot = root / "capacity.tb"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "build", "-", snapshot], input=b"<urn:a> <urn:p> <urn:b> .", check=True)
    prefix = "triplebit_storage_"

    def scrape(url):
        with urlopen(url + "/v1/metrics", timeout=6) as response:
            assert response.status == 200
            body = response.read().decode("ascii")
        assert str(root) not in body and str(root.resolve(strict=True)) not in body
        return {name: int(value) for line in body.splitlines() if line.startswith(prefix)
                for name, value in [line.split()]}

    for path, managed in ((snapshot, False), (dataset, True)):
        before = ({p.name: p.read_bytes() for p in path.iterdir() if p.is_file()}
                  if managed else path.read_bytes())
        with serving(binary, path, False, dataset=managed) as url:
            actual = os.statvfs(path)
            metrics = scrape(url)
            assert metrics[prefix + "capacity_observed"] == 1
            assert metrics[prefix + "total_bytes"] == actual.f_frsize * actual.f_blocks
            assert 0 <= metrics[prefix + "available_bytes"] <= metrics[prefix + "total_bytes"]
            # Synthetic capacity snapshots are exact; user-available blocks
            # need not match privileged free blocks.
            sample = SimpleNamespace(f_frsize=4096, f_blocks=100, f_bavail=30,
                                     f_bfree=50, f_files=50, f_favail=7)
            with patch("triplebit_http.metrics.os.statvfs", return_value=sample) as mocked:
                assert scrape(url) == {prefix + "capacity_observed": 1,
                    prefix + "total_bytes": 409600, prefix + "available_bytes": 122880,
                    prefix + "total_inodes": 50, prefix + "available_inodes": 7}
                mocked.assert_called_once_with(path.resolve(strict=True))
            sample.f_files = 0
            with patch("triplebit_http.metrics.os.statvfs", return_value=sample):
                assert scrape(url) == {prefix + "capacity_observed": 1,
                    prefix + "total_bytes": 409600, prefix + "available_bytes": 122880}
            for failure in (OSError("internal-path-not-public"), PermissionError("private-path")):
                with patch("triplebit_http.metrics.os.statvfs", side_effect=failure):
                    assert scrape(url) == {prefix + "capacity_observed": 0}
            sample.f_bavail = 101
            with patch("triplebit_http.metrics.os.statvfs", return_value=sample):
                assert scrape(url) == {prefix + "capacity_observed": 0}
        after = ({p.name: p.read_bytes() for p in path.iterdir() if p.is_file()}
                 if managed else path.read_bytes())
        assert before == after
    print("Storage capacity metrics report service-available bytes/inodes, omit unknown readings and never mutate data")


def subclass_membership_http(binary, root):
    from triplebit_http import Client, MembershipPair, SubclassMembership
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    from triplebit_http.subclass_membership import parse_subclass_membership
    import fcntl

    db=root/"subclass-membership-http"
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=20)
    cli("dataset-create",db)
    default,=db.glob("graph-*.tb")
    def graph(name):
        before=set(db.glob("graph-*.tb"))
        cli("dataset-update",db,"-",data=f"CREATE GRAPH <{name}>".encode())
        payload,=set(db.glob("graph-*.tb"))-before
        return payload
    dg,sg,decoy="urn:data","urn:schema","urn:decoy"
    data,schema,noise=(graph(g) for g in (dg,sg,decoy))
    t="<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    sub="<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
    cli("dataset-update",db,"-",data=(f"INSERT DATA {{ GRAPH <{dg}> {{ <urn:x> {t} <urn:Leaf> . <urn:y> {t} <urn:Distinct> }} "
        f"GRAPH <{sg}> {{ <urn:Leaf> {sub} <urn:Root> . <urn:Root> {sub} <urn:Leaf> }} "
        f"GRAPH <{decoy}> {{ <urn:Root> {sub} <urn:Hidden> }} }}").encode())
    def version(): return json.loads(cli("dataset-list",db,"--json"))["version"]
    v=version()
    tokens={role:secrets.token_urlsafe(32) for role in ("read","write","operator")}
    config=root/"membership-roles.json"
    config.write_text(json.dumps({"version":1,"tokens":[{"role":r,"sha256":hashlib.sha256(token.encode()).hexdigest()} for r,token in tokens.items()]}))
    config.chmod(0o600)
    profile=dict(dataset=True,auth_policy=AuthPolicy.load(config),timeout_ms=1000)
    path="/v1/maintenance/subclass-membership"
    params=urlencode({"data":dg,"schema":sg,"version":v})
    expected=SubclassMembership(v,dg,sg,(MembershipPair("<urn:x>","<urn:Leaf>"),MembershipPair("<urn:x>","<urn:Root>"),MembershipPair("<urn:y>","<urn:Distinct>")))
    def raw(url,query=params,role="operator",body=None,method="GET",status=200):
        conn=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=6)
        try:
            headers={} if role is None else {"Authorization":"Bearer "+tokens[role]}
            conn.request(method,path+"?"+query,body=body,headers=headers)
            reply=conn.getresponse();content=reply.read()
            assert reply.status==status,(reply.status,content)
            assert reply.getheader("Cache-Control")=="no-store"
            return json.loads(content)
        finally: conn.close()
    with serving(binary,db,False,dataset=True) as url:
        # An operator-only feature does not become anonymously accessible.
        assert raw(url,role=None,status=404)["code"]=="not_found"
    with serving(binary,db,False,**profile) as url:
        c=Client(url,token=tokens["operator"])
        for role in ("read","write",None):
            raw(url,role=role,status=401 if role is None else 403)
        for invalid in ("",params+"&schema=urn:x",params+"&other=x",params.replace("urn%3Aschema","relative"),params.split("&version")[0],params.replace("urn%3Aschema","urn%3Adata")):
            assert raw(url,query=invalid,status=400)["code"]=="membership_parameters"
        assert raw(url,body=b"x",status=400)["code"]=="membership_parameters"
        result=raw(url)
        assert c.subclass_membership(dg,sg,version=v)==expected
        assert parse_subclass_membership(json.dumps(result).encode(),dg,sg,v)==expected
        head=(db/"HEAD").read_bytes()
        for payload in (default,noise):
            held=payload.with_suffix(".held");payload.rename(held)
            try: assert c.subclass_membership(dg,sg,version=v)==expected
            finally: held.rename(payload)
        held=data.with_suffix(".held");data.rename(held)
        try: expect_error(lambda:c.subclass_membership(dg,sg,version=v),500,"engine_error")
        finally: held.rename(data)
        expect_error(lambda:c.subclass_membership(dg,"urn:absent",version=v),404,"graph_not_found")
        with (db/"READERS").open("rb") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            expect_error(lambda:c.subclass_membership(dg,sg,version=v),504,"timeout")
            with ThreadPoolExecutor(max_workers=1) as calls:
                future=calls.submit(c.subclass_membership,dg,sg,version=v,query_id="subclass-cancel")
                deadline=time.monotonic()+.7
                while not any(q.id=="subclass-cancel" for q in c.list_queries()):
                    assert time.monotonic()<deadline
                    time.sleep(.01)
                c.cancel("subclass-cancel")
                expect_error(lambda:future.result(timeout=5),409,"query_cancelled")
        assert (db/"HEAD").read_bytes()==head
        cli("dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <{sg}> {{ <urn:Root> {sub} _:bad }} }}".encode())
        expect_error(lambda:c.subclass_membership(dg,sg,version=v),409,"stale_dataset")
        expect_error(lambda:c.subclass_membership(dg,sg,version=version()),400,"invalid_subclass_schema")
    for malformed in (
        {**result,"version":"1-1"},{**result,"pairs":[result["pairs"][0]]*2},
        {**result,"pairs":[{"entity":"_:b","class":"<urn:Root>"}]},{**result,"schema_graph":"<urn:other>"}):
        try: parse_subclass_membership(json.dumps(malformed).encode(),dg,sg,v)
        except ValueError: pass
        else: raise AssertionError("invalid membership receipt accepted")
    class Broken(Endpoint):
        def _managed_read(self, command, args, started, **kwargs):
            if command=="dataset-subclass-membership":
                return json.dumps({**result,"version":"1-1"}).encode()
            return super()._managed_read(command,args,started,**kwargs)
    with serving(binary,db,False,Broken,**profile) as url:
        expect_error(lambda:Client(url,token=tokens["operator"]).subclass_membership(dg,sg,version=v),500,"engine_error")
    print("HTTP subclass membership: exact scope/version, typed SDK, auth, timeout and fail-closed receipt")


def domain_range_membership_http(binary, root):
    from triplebit_http import Client, DomainRangeMembership, SubpropertyMembership, EquivalentClassMembership, MembershipPair
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    from triplebit_http.subclass_membership import parse_domain_range_membership, parse_subclass_membership, parse_subproperty_membership, parse_equivalent_class_membership
    db=root/"domain-range-http"
    def cli(*args,data=None): return subprocess.check_output([binary,*args],input=data,timeout=20)
    cli("dataset-create",db)
    t="<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    sub="<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
    domain="<http://www.w3.org/2000/01/rdf-schema#domain>"
    subprop="<http://www.w3.org/2000/01/rdf-schema#subPropertyOf>"
    range_="<http://www.w3.org/2000/01/rdf-schema#range>"
    equiv="<http://www.w3.org/2002/07/owl#equivalentClass>"
    cli("dataset-update",db,"-",data=(f"CREATE GRAPH <urn:data>; CREATE GRAPH <urn:schema>; INSERT DATA {{ "
      f"GRAPH <urn:data> {{ <urn:a> <urn:p> <urn:b>; {t} <urn:Leaf> . <urn:a> <urn:p> \"literal\" . <urn:c> <urn:q> <urn:d> }} "
      f"GRAPH <urn:schema> {{ <urn:p> {domain} <urn:Leaf>; {range_} <urn:Root> . <urn:Leaf> {sub} <urn:Root> . <urn:q> {subprop} <urn:middle> . <urn:middle> {subprop} <urn:p> . <urn:Alias> {equiv} <urn:Leaf> . <urn:Root> {equiv} <urn:Top> }} }}").encode())
    def version(): return json.loads(cli("dataset-list",db,"--json"))["version"]
    v=version()
    tokens={role:secrets.token_urlsafe(32) for role in ("operator","read","write")}
    cfg=root/"domain-range-http-auth.json"
    cfg.write_text(json.dumps({"version":1,"tokens":[{"role":r,"sha256":hashlib.sha256(t.encode()).hexdigest()} for r,t in tokens.items()]}));cfg.chmod(0o600)
    opts=dict(dataset=True,auth_policy=AuthPolicy.load(cfg))
    expected=DomainRangeMembership(v,"urn:data","urn:schema",(
        MembershipPair("<urn:a>","<urn:Leaf>"),MembershipPair("<urn:a>","<urn:Root>"),MembershipPair("<urn:b>","<urn:Root>")))
    inherited=SubpropertyMembership(v,"urn:data","urn:schema",expected.pairs+(
        MembershipPair("<urn:c>","<urn:Leaf>"),MembershipPair("<urn:c>","<urn:Root>"),MembershipPair("<urn:d>","<urn:Root>")))
    equivalent=EquivalentClassMembership(v,"urn:data","urn:schema",
        tuple(MembershipPair("<urn:a>",f"<urn:{cls}>") for cls in ("Alias","Leaf","Root","Top")))
    query=urlencode({"data":"urn:data","schema":"urn:schema","version":v})
    def inherited_request(url, role=None, body=None, params=query, status=200, route="subproperty-membership"):
        conn=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=6)
        try:
            headers={} if role is None else {"Authorization":"Bearer "+tokens[role]}
            conn.request("GET","/v1/maintenance/"+route+"?"+params,body=body,headers=headers)
            reply=conn.getresponse(); content=reply.read()
            assert reply.status==status,(reply.status,content)
            assert reply.getheader("Cache-Control")=="no-store"
            return json.loads(content)
        finally: conn.close()
    with serving(binary,db,False,dataset=True) as url:
        assert inherited_request(url,status=404)["code"]=="not_found"
        assert inherited_request(url,status=404,route="equivalent-class-membership")["code"]=="not_found"
    with serving(binary,db,False,**opts) as url:
        c=Client(url,token=tokens["operator"])
        assert inherited_request(url,status=401)["code"]=="unauthenticated"
        assert inherited_request(url,status=401,route="equivalent-class-membership")["code"]=="unauthenticated"
        assert inherited_request(url,role="operator",body=b"x",status=400,route="equivalent-class-membership")["code"]=="membership_parameters"
        assert inherited_request(url,role="operator",params=query+"&version="+v,status=400,route="equivalent-class-membership")["code"]=="membership_parameters"
        assert inherited_request(url,role="operator",body=b"x",status=400)["code"]=="membership_parameters"
        assert inherited_request(url,role="operator",params=query+"&version="+v,status=400)["code"]=="membership_parameters"
        before=(db/"HEAD").read_bytes()
        assert c.domain_range_membership("urn:data","urn:schema",version=v)==expected
        assert c.subproperty_membership("urn:data","urn:schema",version=v)==inherited
        assert c.equivalent_class_membership("urn:data","urn:schema",version=v,query_id="equiv-pin")==equivalent
        expect_error(lambda:c.equivalent_class_membership("urn:data","urn:missing",version=v),404,"graph_not_found")
        expect_error(lambda:c.subproperty_membership("urn:data","urn:missing",version=v),404,"graph_not_found")
        old=c.subclass_membership("urn:data","urn:schema",version=v)
        assert old.pairs==expected.pairs[:2]
        for role in ("read","write"):
            other=Client(url,token=tokens[role])
            expect_error(lambda:other.domain_range_membership("urn:data","urn:schema",version=v),403,"forbidden")
            expect_error(lambda:other.subproperty_membership("urn:data","urn:schema",version=v),403,"forbidden")
            expect_error(lambda:other.equivalent_class_membership("urn:data","urn:schema",version=v),403,"forbidden")
        assert before==(db/"HEAD").read_bytes()
        req=Request(url+"/v1/maintenance/domain-range-membership?"+query,headers={"Authorization":"Bearer "+tokens["operator"]})
        with urlopen(req,timeout=6) as reply:
            assert reply.headers.get("Cache-Control")=="no-store"
            raw=json.load(reply)
        assert raw["profile"]=="domain_range_subclass"
        with urlopen(Request(url+"/v1/maintenance/subproperty-membership?"+query,headers={"Authorization":"Bearer "+tokens["operator"]}),timeout=6) as reply:
            assert reply.headers.get("Cache-Control")=="no-store"
            inherited_raw=json.load(reply)
        assert inherited_raw["profile"]=="subproperty_domain_range_subclass"
        equivalent_raw=inherited_request(url,role="operator",route="equivalent-class-membership")
        assert equivalent_raw["profile"]=="equivalent_class_subclass"
        assert parse_equivalent_class_membership(json.dumps(equivalent_raw).encode(),"urn:data","urn:schema",v)==equivalent
        for parser,payload in ((parse_equivalent_class_membership,inherited_raw),
                               (parse_subproperty_membership,equivalent_raw),
                               (parse_equivalent_class_membership,{**equivalent_raw,"version":"1-2"}),
                               (parse_equivalent_class_membership,{**equivalent_raw,"pairs":equivalent_raw["pairs"]*2})):
            try: parser(json.dumps(payload).encode(),"urn:data","urn:schema",v)
            except ValueError: pass
            else: raise AssertionError("wrong equivalent-class receipt accepted")
        assert parse_subproperty_membership(json.dumps(inherited_raw).encode(),"urn:data","urn:schema",v)==inherited
        for parser,payload in ((parse_subproperty_membership,raw),(parse_domain_range_membership,inherited_raw),(parse_subclass_membership,inherited_raw),
                               (parse_subproperty_membership,{k:val for k,val in inherited_raw.items() if k!="profile"})):
            try: parser(json.dumps(payload).encode(),"urn:data","urn:schema",v)
            except ValueError: pass
            else: raise AssertionError("different membership profile accepted")
        for malformed in ({k:val for k,val in raw.items() if k!="profile"},{**raw,"profile":"full_rdfs"}):
            try: parse_domain_range_membership(json.dumps(malformed).encode(),"urn:data","urn:schema",v)
            except ValueError: pass
            else: raise AssertionError("wrong membership profile accepted")
        try: parse_subclass_membership(json.dumps(raw).encode(),"urn:data","urn:schema",v)
        except ValueError: pass
        else: raise AssertionError("broader receipt accepted by subclass-only parser")
        cli("dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <urn:schema> {{ <urn:q> {subprop} _:bad }} }}".encode())
        expect_error(lambda:c.subproperty_membership("urn:data","urn:schema",version=v),409,"stale_dataset")
        expect_error(lambda:c.subproperty_membership("urn:data","urn:schema",version=version()),400,"invalid_subclass_schema")
        assert c.domain_range_membership("urn:data","urn:schema",version=version()).pairs==expected.pairs
        cli("dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <urn:schema> {{ <urn:p> {domain} _:bad }} }}".encode())
        expect_error(lambda:c.domain_range_membership("urn:data","urn:schema",version=v),409,"stale_dataset")
        expect_error(lambda:c.domain_range_membership("urn:data","urn:schema",version=version()),400,"invalid_subclass_schema")
        assert c.subclass_membership("urn:data","urn:schema",version=version()).pairs==old.pairs
        assert c.equivalent_class_membership("urn:data","urn:schema",version=version()).pairs==equivalent.pairs
        previous=version()
        cli("dataset-update",db,"-",data=f"INSERT DATA {{ GRAPH <urn:schema> {{ <urn:Leaf> {equiv} _:expression }} }}".encode())
        expect_error(lambda:c.equivalent_class_membership("urn:data","urn:schema",version=previous),409,"stale_dataset")
        expect_error(lambda:c.equivalent_class_membership("urn:data","urn:schema",version=version()),400,"invalid_subclass_schema")
        assert c.subclass_membership("urn:data","urn:schema",version=version()).pairs==old.pairs
    class WrongProfile(Endpoint):
        def _managed_read(self,command,args,started,**kwargs):
            if command=="dataset-equivalent-class-membership":
                return json.dumps(inherited_raw).encode()
            if command=="dataset-subproperty-membership":
                return json.dumps(raw).encode()
            if command=="dataset-domain-range-membership":
                return json.dumps({**raw,"profile":"full_rdfs"}).encode()
            return super()._managed_read(command,args,started,**kwargs)
    with serving(binary,db,False,WrongProfile,**opts) as url:
        expect_error(lambda:Client(url,token=tokens["operator"]).domain_range_membership("urn:data","urn:schema",version=v),500,"engine_error")
        expect_error(lambda:Client(url,token=tokens["operator"]).subproperty_membership("urn:data","urn:schema",version=v),500,"engine_error")
        expect_error(lambda:Client(url,token=tokens["operator"]).equivalent_class_membership("urn:data","urn:schema",version=v),500,"engine_error")
    print("HTTP subproperty and domain/range: explicit broader profile, strict receipt, authorization and subclass isolation")


def recorded_receipt_capacity_metrics(binary, root):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    db = root / "recorded-receipt-capacity-metrics"
    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=15)
    cli("dataset-create", db)
    def health(version=None):
        args = ("--expect-version", version) if version else ()
        result = json.loads(cli("dataset-health", db, *args, "--with-receipt-usage"))
        assert result["version"] == result["receipt_usage"]["version"]
        assert result["receipt_usage"] == json.loads(cli("dataset-write-receipts", db))
        return result["receipt_usage"]
    first = health()
    assert first["used"] == 0 and first["limit"] == 1024
    assert "receipt_usage" not in json.loads(cli("dataset-health", db))
    assert health(first["version"]) == first
    for flags in (("--graph","DEFAULT","--with-receipt-usage"),
                  ("--with-receipt-usage","--with-receipt-usage")):
        rejected = subprocess.run([binary,"dataset-health",db,*flags],capture_output=True,timeout=5)
        assert rejected.returncode != 0 and not rejected.stdout
    tokens = {role: secrets.token_urlsafe(32) for role in ("read","write","operator")}
    config = root / "recorded-receipt-capacity-roles.json"
    config.write_text(json.dumps({"version":1,"tokens":[
        {"role":r,"sha256":hashlib.sha256(t.encode()).hexdigest()} for r,t in tokens.items()]}))
    config.chmod(0o600)
    profile = dict(dataset=True,dataset_coordinate_writes=True,dataset_write_receipts=True,
                   auth_policy=AuthPolicy.load(config))
    prefix = "triplebit_recorded_receipt_"
    def scrape(url, role="operator", code=200):
        request = Request(url+"/v1/metrics", headers={"Authorization":"Bearer "+tokens[role]})
        try:
            response = urlopen(request, timeout=6)
        except HTTPError as error:
            response = error
        with response:
            assert response.status == code
            if code != 200:
                assert prefix.encode() not in response.read()
                return None
            assert response.headers.get("Cache-Control")=="no-store"
            body = response.read().decode("ascii")
            assert str(db) not in body and not any(t in body for t in tokens.values())
            return {k.removeprefix(prefix):int(v) for line in body.splitlines()
                    if line.startswith(prefix) for k,v in [line.split()]}
    def expected(used,limit):
        return {"capacity_enabled":1,"capacity_observed":1,"used":used,"limit":limit,
                "remaining":max(0,limit-used),"capacity_exhausted":int(used>=limit)}
    unknown = {"capacity_enabled":1,"capacity_observed":0}
    with serving(binary, db, True, **profile) as url:
        assert scrape(url,"read",403) is None and scrape(url,"write",403) is None
        assert scrape(url) == expected(0,1024)
        assert scrape(url) == unknown  # throttled, never stale data or fabricated zero
        writer = Client(url, token=tokens["write"])
        rid = "1234"*8
        body = "INSERT DATA { <urn:capacity> <urn:p> <urn:o> }"
        writer.update_recorded(body,request_id=rid)
        writer.update_recorded(body,request_id=rid)
        assert health()["used"] == 1
        cli("dataset-write-receipt-limit", db,"4096")
        now = health()
        assert now["limit"]==4096 and now["used"]==1
        stale = subprocess.run([binary,"dataset-health",db,"--expect-version",first["version"],
                                "--with-receipt-usage"],capture_output=True,timeout=5)
        assert stale.returncode==4 and not stale.stdout
        time.sleep(1.05)
        assert scrape(url) == expected(1,4096)
        cli("dataset-write-receipt-limit",db,"1024")
        time.sleep(1.05)
        assert scrape(url) == expected(1,1024)
        wal = next(db.glob("delta-*.txn")); raw = wal.read_bytes()
        time.sleep(1.05)
        wal.unlink()
        try:
            assert scrape(url) == unknown
        finally:
            wal.write_bytes(raw)
        time.sleep(1.05)
        assert scrape(url) == expected(1,1024)
        req = Request(url+"/v1/ready", headers={"Authorization":"Bearer "+tokens["operator"]})
        assert "receipt_usage" not in json.load(urlopen(req,timeout=6))
    # Unauthenticated metrics never expose the capacity even if the protocol
    # is enabled. A failed or malformed native probe must omit the figures.
    with serving(binary,db,True,dataset=True,dataset_coordinate_writes=True,dataset_write_receipts=True) as url:
        with urlopen(url+"/v1/metrics",timeout=6) as response:
            lines=[l for l in response.read().decode("ascii").splitlines() if l.startswith(prefix)]
        assert lines == [prefix+"capacity_enabled 0"]
    class InvalidReceiptProbe(Endpoint):
        def _metadata_probe(self,with_receipts=False):
            response = super()._metadata_probe(with_receipts)
            if with_receipts:
                data=json.loads(response.stdout);data["receipt_usage"]["remaining"]+=1
                return subprocess.CompletedProcess(response.args,0,json.dumps(data).encode(),b"")
            return response
    with serving(binary,db,True,InvalidReceiptProbe,**profile) as url:
        assert scrape(url)==unknown
    warning_profile = dict(profile, recorded_receipt_warning_slots=1023)
    with serving(binary,db,True,**warning_profile) as url:
        before = (db/"HEAD").read_bytes()
        assert scrape(url, "read", 403) is None and scrape(url, "write", 403) is None
        assert scrape(url) == {**expected(1,1024),"warning_slots":1023,"warning":1}
        assert scrape(url) == {**unknown,"warning_slots":1023}
        assert (db/"HEAD").read_bytes()==before
        cli("dataset-write-receipt-limit",db,"4096")
        time.sleep(1.05)
        assert scrape(url)=={**expected(1,4096),"warning_slots":1023,"warning":0}
        cli("dataset-write-receipt-limit",db,"1024")
        # Warning is advisory: it does not reject fresh writes or change receipt semantics.
        writer=Client(url,token=tokens["write"])
        writer.update_recorded("INSERT DATA { <urn:warning> <urn:p> <urn:o> }",request_id="b"*32)
        time.sleep(1.05)
        assert scrape(url)=={**expected(2,1024),"warning_slots":1023,"warning":1}
    with serving(binary,db,True,InvalidReceiptProbe,**warning_profile) as url:
        assert scrape(url)=={**unknown,"warning_slots":1023}
    source_policy = profile["auth_policy"]
    no_operator = AuthPolicy(source_policy.version, tuple((digest, credential)
                 for digest,credential in source_policy.credentials if credential.role != "operator"))
    for options in ({**profile,"recorded_receipt_warning_slots":0},
                   {**profile,"recorded_receipt_warning_slots":4097},
                   {**profile,"recorded_receipt_warning_slots":True},
                   {**profile,"auth_policy":None,"recorded_receipt_warning_slots":1},
                   {**profile,"auth_policy":no_operator,"recorded_receipt_warning_slots":1},
                   {**profile,"dataset_write_receipts":False,"recorded_receipt_warning_slots":1}):
        try:
            with Endpoint(binary,db,updates=True,**options):pass
        except ValueError as error:
            assert "receipt warning" in str(error),error
        else:raise AssertionError("invalid warning configuration accepted")
    command=[sys.executable,"-m","triplebit_http.server",str(db),"--binary",str(binary),
             "--dataset","--allow-update","--dataset-coordinate-writes","--dataset-write-receipts",
             "--auth-config",str(config),"--recorded-receipt-warning-slots","0"]
    invalid=subprocess.run(command,capture_output=True,timeout=10,
                           env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)})
    assert invalid.returncode==2 and b"receipt-warning-slots" in invalid.stderr, invalid.stderr
    # Opt-in cold HEAD reference warning uses the same metadata probe, not
    # a full archive scan. It neither authorizes rotation nor exposes IDs.
    prefix = "triplebit_recorded_cold_"
    cold_profile = dict(profile, recorded_cold_warning_segments=63)
    def cold_expected(used):
        return {"segment_warning_threshold":63,"segment_metadata_observed":1,
                "segments_used":used,"segments_limit":64,"segments_remaining":64-used,
                "segment_warning":int(64-used<=63)}
    cold_unknown={"segment_warning_threshold":63,"segment_metadata_observed":0}
    with serving(binary,db,True,**cold_profile) as url:
        assert scrape(url,"read",403) is None and scrape(url,"write",403) is None
        assert scrape(url)==cold_expected(0) and scrape(url)==cold_unknown
        token=health()["version"]
        policy=json.loads(cli("dataset-write-receipt-policy",db,"--require-fenced","--expect-version",token))
        pin=policy["receipt_usage"]["version"]
        backup,candidate=root/"cold-warning-backup",root/"cold-warning-candidate"
        cli("dataset-backup",db,backup,"--expect-version",pin)
        archive=json.loads(cli("dataset-backup-verify",backup,"--with-archive-id"))["archive_id"]
        args=(db,backup,candidate,"--expect-version",pin,"--expect-archive-id",archive)
        segment=json.loads(cli("dataset-write-receipt-segment-stage",*args))["segment_id"]
        cli("dataset-write-receipt-segment-verify",*args,"--expect-segment-id",segment)
        rotated=json.loads(cli("dataset-write-receipt-rotate",*args,"--expect-segment-id",segment))
        assert rotated["cold_segment_count"]==1
        time.sleep(1.05)
        assert scrape(url)==cold_expected(1)
        # The warning remains advisory and does not interfere with a valid
        # fresh fenced write. The native archived ID stays recoverable.
        writer=Client(url,token=tokens["write"])
        writer.update_recorded_at("INSERT DATA { <urn:cold-warning> <urn:p> <urn:o> }",
                                  request_id="e"*32,expected_version=rotated["receipt_usage"]["version"])
        assert writer.write_receipt_usage().used==1
        time.sleep(1.05)
        manifest=next(db.glob("cold-receipt-segment-*.tbr"));raw=manifest.read_bytes()
        manifest.unlink()
        try:
            assert scrape(url)==cold_expected(1)  # metadata only, not proof of archive integrity
            failed=subprocess.run([binary,"dataset-write-receipt-segment-status",db],capture_output=True,timeout=10)
            assert failed.returncode!=0 and not failed.stdout
        finally:manifest.write_bytes(raw)
        before=(db/"HEAD").read_bytes()
        time.sleep(1.05)
        assert scrape(url)==cold_expected(1) and (db/"HEAD").read_bytes()==before
        req=Request(url+"/v1/ready",headers={"Authorization":"Bearer "+tokens["operator"]})
        assert "cold_headroom" not in json.load(urlopen(req,timeout=6))
    class InvalidColdProbe(Endpoint):
        def _metadata_probe(self,with_receipts=False):
            response=super()._metadata_probe(with_receipts)
            if with_receipts:
                data=json.loads(response.stdout);data["cold_headroom"]["segments_remaining"]+=1
                return subprocess.CompletedProcess(response.args,0,json.dumps(data).encode(),b"")
            return response
    with serving(binary,db,True,InvalidColdProbe,**cold_profile) as url:
        assert scrape(url)==cold_unknown
    for options in ({**profile,"recorded_cold_warning_segments":0},
                   {**profile,"recorded_cold_warning_segments":65},
                   {**profile,"recorded_cold_warning_segments":True},
                   {**profile,"auth_policy":None,"recorded_cold_warning_segments":1},
                   {**profile,"auth_policy":no_operator,"recorded_cold_warning_segments":1},
                   {**profile,"dataset_write_receipts":False,"recorded_cold_warning_segments":1}):
        try:
            with Endpoint(binary,db,updates=True,**options):pass
        except ValueError as error:
            assert "cold receipt warning" in str(error),error
        else:raise AssertionError("invalid cold warning configuration accepted")
    invalid=subprocess.run([*command[:-2],"--recorded-cold-warning-segments","0"],capture_output=True,timeout=10,
                           env={**os.environ,"PYTHONPATH":os.pathsep.join(sys.path)})
    assert invalid.returncode==2 and b"cold-warning-segments" in invalid.stderr,invalid.stderr
    print("Recorded receipt capacity: pinned metadata, quota change, replay, auth, no stale metrics, advisory active and cold warnings")


def audit_capacity_metrics(binary, root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    work = (root / "audit-capacity-metrics").resolve()
    work.mkdir(mode=0o700)
    base = work / "dataset"
    subprocess.run([binary, "dataset-create", base], check=True)
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "operator")}
    config = work / "roles.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    config.chmod(0o600)
    policy = AuthPolicy.load(config)
    before = {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}

    def request(url, role="operator", route="/v1/metrics"):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            headers = {} if role is None else {"Authorization": "Bearer " + tokens[role]}
            c.request("GET", route, headers=headers)
            r = c.getresponse()
            return r.status, r.getheader("Cache-Control"), r.read()
        finally:
            c.close()

    def metrics(url, expected_cache="no-store"):
        status, cache, body = request(url)
        assert (status, cache) == (200, expected_cache), (status, cache)
        assert str(work).encode() not in body
        assert all(token.encode() not in body for token in tokens.values())
        return {name: int(value) for line in body.decode().splitlines()
                if line.startswith("triplebit_authorization_audit_")
                for name, value in [line.split()]}

    prefix = "triplebit_authorization_audit_"
    with serving(binary, base, False, dataset=True, auth_policy=policy) as url:
        assert metrics(url) == {prefix + "enabled": 0}
    with AuthorizationAudit(work / "uncapped.jsonl") as audit, serving(
            binary, base, False, dataset=True, auth_policy=policy, auth_audit=audit) as url:
        for role, status in ((None, 401), ("read", 403)):
            reply = request(url, role)
            assert reply[0] == status and b"triplebit_authorization_audit_" not in reply[2]
        values = metrics(url, "no-store")
        assert values == {prefix + "enabled": 1, prefix + "records_total": 3,
                          prefix + "recorded_bytes": (work / "uncapped.jsonl").stat().st_size,
                          prefix + "limit_configured": 0}
    sample = work / "sample.jsonl"
    with patch("triplebit_http.auth_audit.time.time_ns", return_value=1234567890123000000):
        with AuthorizationAudit(sample) as audit:
            audit.record("operator", "operator", "allow", "authorized")
        one = sample.stat().st_size
        path = work / "capped.jsonl"
        with AuthorizationAudit(path, max_bytes=2*one) as audit, serving(
                binary, base, False, dataset=True, auth_policy=policy, auth_audit=audit) as url:
            for count in (1, 2):
                values = metrics(url, "no-store")
                assert values == {prefix + "enabled": 1, prefix + "records_total": count,
                                  prefix + "recorded_bytes": count*one, prefix + "limit_configured": 1,
                                  prefix + "limit_bytes": 2*one, prefix + "remaining_bytes": (2-count)*one}
                assert path.stat().st_size == count*one
            original = path.read_bytes()
            status, _, body = request(url)
            assert status == 503 and json.loads(body)["code"] == "audit_unavailable"
            assert path.read_bytes() == original
            assert request(url, None, "/v1/live")[0] == 200
            assert path.read_bytes() == original
    assert {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()} == before
    print("Operator-only audit metrics report exact synced bytes and capacity, capped audit still fails closed")


def api_authorization_audit(binary, root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    work = (root / "auth-audit").resolve()
    work.mkdir(mode=0o700)
    base = work / "dataset"
    subprocess.run([binary, "dataset-create", base], check=True)
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write", "operator")}
    digests = {role: hashlib.sha256(token.encode("ascii")).hexdigest() for role, token in tokens.items()}
    config = work / "roles.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": digest} for role, digest in digests.items()
    ]}), encoding="utf-8")
    config.chmod(0o600)
    policy = AuthPolicy.load(config)
    path = work / "audit.jsonl"
    moved = work / "saved-audit.jsonl"
    assert not path.exists()

    marker = "urn:private-synthetic-audit-test"
    query = f"ASK {{ <{marker}> ?p ?o }}"
    update = f"INSERT DATA {{ <{marker}> <urn:p> <urn:visible> }}"
    graph = "/v1/data?default"
    uncommitted = "urn:synthetic-must-not-commit"

    def call(url, method, route, role=None, body=None, media=None, extra=None):
        headers = {"Connection": "close", **(extra or {})}
        if role:
            headers["Authorization"] = "Bearer " + tokens[role]
        if media:
            headers["Content-Type"] = media
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            conn.request(method, route, body, headers)
            response = conn.getresponse()
            assert response.headers.get("Cache-Control") == "no-store"
            return response.status, response.read()
        finally:
            conn.close()

    def assert_status(code, *args, problem=None, **kwargs):
        status, body = call(*args, **kwargs)
        assert status == code, (args[1:3], status)
        if problem:
            assert json.loads(body)["code"] == problem
        return body

    read_url = "/v1/sparql?" + urlencode({"query": query})
    with AuthorizationAudit(path) as sink:
        assert path.stat().st_mode & 0o777 == 0o600
        with serving(binary, base, True, dataset=True, auth_policy=policy, auth_audit=sink) as url:
            assert_status(200, url, "GET", "/v1/live")
            assert not path.read_bytes()
            assert_status(401, url, "GET", read_url, problem="unauthenticated")
            assert_status(401, url, "GET", read_url, extra={"Authorization": "Bearer invalid-fixture-token"},
                          problem="unauthenticated")
            assert_status(403, url, "GET", read_url, "read", extra={"Origin": "https://origin-secret.invalid"},
                          problem="origin")
            assert_status(403, url, "GET", read_url, "read", extra={"Host": "host-secret.invalid"}, problem="host")
            assert_status(404, url, "GET", "/workbench", "read", problem="not_found")
            assert_status(200, url, "GET", read_url, "read")
            assert_status(200, url, "HEAD", graph, "read")
            assert_status(200, url, "POST", "/v1/sparql", "read", query.encode(), "application/sparql-query")
            assert_status(200, url, "POST", "/v1/sparql", "read", urlencode({"query": query}).encode(),
                          "application/x-www-form-urlencoded")
            assert_status(403, url, "GET", "/v1/metrics", "read", problem="forbidden")
            assert_status(200, url, "GET", "/v1/metrics", "operator")
            assert_status(403, url, "POST", "/v1/sparql", "read", update.encode(),
                          "application/sparql-update", problem="forbidden")
            assert_status(403, url, "POST", "/v1/sparql", "read", urlencode({"update": update}).encode(),
                          "application/x-www-form-urlencoded", problem="forbidden")
            assert_status(204, url, "POST", "/v1/sparql", "write", urlencode({"update": update}).encode(),
                          "application/x-www-form-urlencoded")
            rdf = f"<{marker}> <urn:p> <urn:from-graph-store> .\n".encode()
            assert_status(403, url, "POST", graph, "operator", rdf, "application/n-triples", problem="forbidden")
            assert_status(204, url, "POST", graph, "write", rdf, "application/n-triples")
            with ThreadPoolExecutor(max_workers=6) as pool:
                futures = [pool.submit(assert_status, 200, url, "GET", read_url, "read") for _ in range(12)]
                assert all(json.loads(future.result(timeout=10))["boolean"] for future in futures)

            expected = [
                *[("authenticate", None, "deny", "unauthenticated")] * 2,
                ("authenticate", None, "deny", "invalid_origin"),
                ("authenticate", None, "deny", "invalid_host"),
                ("authenticate", "read", "deny", "route_disabled"),
                *[("read", "read", "allow", "authorized")] * 4,
                ("operator", "read", "deny", "operator_required"),
                ("operator", "operator", "allow", "authorized"),
                *[("write", "read", "deny", "write_required")] * 2,
                ("write", "write", "allow", "authorized"),
                ("write", "operator", "deny", "write_required"),
                ("write", "write", "allow", "authorized"),
                *[("read", "read", "allow", "authorized")] * 12,
            ]
            data = path.read_text(encoding="ascii")
            records = [json.loads(line) for line in data.splitlines()]
            assert [(row["action"], row["role"], row["decision"], row["reason"]) for row in records] == expected
            assert [row["sequence"] for row in records] == list(range(1, len(records) + 1))
            for row in records:
                assert set(row) == {"version", "event", "sequence", "unix_ms", "action", "role", "decision", "reason"}
                assert row["version"] == 1 and row["event"] == "authorization" and row["unix_ms"] > 0
            assert all(value not in data for value in
                       [*tokens.values(), *digests.values(), marker, "origin-secret", "host-secret", "127.0.0.1"])

            # A renamed destination no longer matches the descriptor. Refuse
            # even otherwise-authorized work, before reaching the engine.
            path.rename(moved)
            blocked = f"INSERT DATA {{ <{uncommitted}> <urn:p> <urn:o> }}".encode()
            assert_status(503, url, "POST", "/v1/sparql", "write", blocked, "application/sparql-update",
                          problem="audit_unavailable")
            moved.rename(path)
            assert_status(503, url, "GET", read_url, "read", problem="audit_unavailable")
            assert_status(200, url, "GET", "/v1/live")
            assert path.read_text(encoding="ascii") == data

    result = subprocess.run([binary, "dataset-export", base, "nquads"], capture_output=True, text=True, check=True)
    assert "urn:visible" in result.stdout and "urn:from-graph-store" in result.stdout
    assert uncommitted not in result.stdout

    readonly = work / "readonly.jsonl"
    with AuthorizationAudit(readonly) as sink:
        with serving(binary, base, False, dataset=True, auth_policy=policy, auth_audit=sink) as url:
            assert_status(403, url, "POST", "/v1/sparql", "write", update.encode(),
                          "application/sparql-update", problem="read_only")
    row, = map(json.loads, readonly.read_text().splitlines())
    assert (row["action"], row["role"], row["decision"], row["reason"]) == ("write", "write", "deny", "read_only")

    # Native launcher checks that this option cannot be used insecurely or
    # overwrite a credential file, symlink, FIFO or a prior audit file.
    cli_env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    command = [sys.executable, "-m", "triplebit_http.server", base, "--binary", binary,
               "--dataset", "--port", "0"]

    def refused(destination, *, authenticated=True):
        flags = ["--auth-config", str(config)] if authenticated else []
        result = subprocess.run([*command, *flags, "--auth-audit-log", str(destination)],
                                capture_output=True, text=True, env=cli_env, timeout=7)
        expected_error = "authorization audit" if authenticated else "--auth-audit-log requires --auth-config"
        assert result.returncode == 2 and not result.stdout and expected_error in result.stderr, result

    credentials_before = config.read_bytes()
    refused(config)
    assert config.read_bytes() == credentials_before
    refused(path)
    assert path.read_text(encoding="ascii") == data
    symlink, fifo = work / "link", work / "pipe"
    symlink.symlink_to(config)
    os.mkfifo(fifo, mode=0o600)
    refused(symlink)
    refused(fifo)
    public_parent = work / "unsafe-parent"
    public_parent.mkdir()
    public_parent.chmod(0o777)
    try:
        refused(public_parent / "never-created")
        assert not (public_parent / "never-created").exists()
    finally:
        public_parent.chmod(0o700)
    unopened = work / "requires-auth.jsonl"
    refused(unopened, authenticated=False)
    assert not unopened.exists()

    # Verify the supported launcher wires the sink, not just the Endpoint constructor.
    import selectors
    cli_sink = work / "cli-audit.jsonl"
    with subprocess.Popen([*command, "--auth-config", config, "--auth-audit-log", cli_sink],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=cli_env) as process:
        try:
            with selectors.DefaultSelector() as ready:
                ready.register(process.stdout, selectors.EVENT_READ)
                assert ready.select(8), "audit-enabled launcher did not become ready"
            url = process.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            assert_status(200, url, "GET", read_url, "read")
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=8)
    row, = map(json.loads, cli_sink.read_text().splitlines())
    assert (row["sequence"], row["action"], row["decision"]) == (1, "read", "allow")
    print("Authorization audit records only decisions and refuses unaudited protected work")


def api_named_authorization_audit(binary, root):
    import selectors

    from triplebit_http.auth import AuthPolicy

    work = (root / "named-auth-audit").resolve()
    work.mkdir(mode=0o700)
    base = work / "dataset"
    subprocess.run([binary, "dataset-create", base], check=True)
    subjects = {"read-a": "audit-fixture-reader-a", "read-b": "audit-fixture-reader-b",
                "write": "audit-fixture-writer", "operator": "audit-fixture-operator"}
    tokens = {key: secrets.token_urlsafe(32) for key in (*subjects, "invalid")}
    digests = {key: hashlib.sha256(value.encode("ascii")).hexdigest() for key, value in tokens.items()}
    entries = [{"principal_id": principal, "role": key.split("-")[0], "sha256": digests[key]}
               for key, principal in subjects.items()]

    config = work / "roles.json"
    config.touch(mode=0o600)
    for bad in (None, 12, "A", "emoji-😃", "-bad", "a" * 49, "a\n", subjects["read-b"]):
        config.write_text(json.dumps({"version": 2, "tokens": [
            {**entries[0], "principal_id": bad}, entries[1]
        ]}), encoding="utf-8")
        try:
            AuthPolicy.load(config)
        except ValueError as error:
            assert str(error) == "invalid API credentials configuration"
        else:
            raise AssertionError("invalid or duplicate local principal ID accepted")
    config.write_text(json.dumps({"version": 2, "tokens": entries}), encoding="utf-8")
    sink_path = work / "named.jsonl"
    moved = work / "moved.jsonl"
    secrets_in_fixture = (*subjects.values(), *tokens.values(), *digests.values(),
                          "caller-supplied-fixture-id", "urn:fixture-principal-write", "urn:blocked-principal-write")
    caller = {"X-Principal-ID": "caller-supplied-fixture-id", "X-Query-ID": "caller-supplied-fixture-id"}
    ok_query = "/v1/sparql?" + urlencode({"query": "ASK { <urn:fixture-principal-write> ?p ?o }"})
    blocked = "/v1/sparql?" + urlencode({"query": "ASK { <urn:blocked-principal-write> ?p ?o }"})
    write_request = b"INSERT DATA { <urn:fixture-principal-write> <urn:p> <urn:ok> }"
    never_write = b"INSERT DATA { <urn:blocked-principal-write> <urn:p> <urn:never> }"
    update_media = {"Content-Type": "application/sparql-update"}

    def call(url, status, method="GET", route=ok_query, key=None, body=None, headers=None):
        headers = {"Connection": "close", **(headers or {})}
        if key is not None:
            headers["Authorization"] = "Bearer " + tokens[key]
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            conn.request(method, route, body, headers)
            response = conn.getresponse()
            data = response.read()
            assert response.status == status, (method, status, response.status)
            response_text = repr(response.getheaders()) + data.decode("utf-8")
            assert not any(value in response_text for value in secrets_in_fixture)
            return data
        finally:
            conn.close()

    cmd = [sys.executable, "-m", "triplebit_http.server", base, "--binary", binary, "--dataset", "--port", "0",
           "--allow-update", "--auth-config", config, "--auth-audit-log", sink_path]
    cli_env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    with tempfile.TemporaryFile() as log, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log,
                                                             text=True, env=cli_env) as process:
        try:
            with selectors.DefaultSelector() as ready:
                ready.register(process.stdout, selectors.EVENT_READ)
                assert ready.select(10), "named audit service did not become ready"
            url = process.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            call(url, 200, route="/v1/live")
            assert not sink_path.read_bytes()
            call(url, 401, headers=caller)
            call(url, 401, key="invalid", headers={**caller, "X-Principal-ID": subjects["read-b"]})
            call(url, 403, key="read-a", headers={"Origin": "https://synthetic.invalid"})
            assert not json.loads(call(url, 200, key="read-a", headers={
                **caller, "X-Principal-ID": subjects["read-b"]}))["boolean"]
            assert not json.loads(call(url, 200, key="read-b"))["boolean"]
            call(url, 403, route="/v1/metrics", key="read-a")
            call(url, 200, route="/v1/metrics", key="operator")
            call(url, 403, "POST", "/v1/sparql", "read-b", write_request, update_media)
            head = (base / "HEAD").read_bytes()
            call(url, 400, "POST", "/v1/sparql", "write", b"INSERT DATA {", update_media)
            assert (base / "HEAD").read_bytes() == head
            call(url, 204, "POST", "/v1/sparql", "write", write_request, update_media)
            assert (base / "HEAD").read_bytes() != head
            assert json.loads(call(url, 200, key="read-a"))["boolean"]
            with ThreadPoolExecutor(max_workers=6) as pool:
                queries = [pool.submit(call, url, 200, key=key)
                           for key in ["read-a", "read-b"] * 4]
                assert all(json.loads(result.result(timeout=10))["boolean"] for result in queries)

            expected = [
                ("authenticate", None, None, "deny", "unauthenticated"),
                ("authenticate", None, None, "deny", "unauthenticated"),
                ("authenticate", None, None, "deny", "invalid_origin"),
                ("read", "read", subjects["read-a"], "allow", "authorized"),
                ("read", "read", subjects["read-b"], "allow", "authorized"),
                ("operator", "read", subjects["read-a"], "deny", "operator_required"),
                ("operator", "operator", subjects["operator"], "allow", "authorized"),
                ("write", "read", subjects["read-b"], "deny", "write_required"),
                ("write", "write", subjects["write"], "allow", "authorized"),
                ("write", "write", subjects["write"], "allow", "authorized"),
                ("read", "read", subjects["read-a"], "allow", "authorized"),
            ]
            text = sink_path.read_text(encoding="ascii")
            rows = [json.loads(line) for line in text.splitlines()]
            assert all(row["version"] == 2 and set(row) == {
                "action", "decision", "event", "principal_id", "reason", "role", "sequence", "unix_ms", "version"
            } for row in rows)
            assert [r["sequence"] for r in rows] == list(range(1, len(rows) + 1))
            decisions = [tuple(row[k] for k in ("action", "role", "principal_id", "decision", "reason"))
                         for row in rows]
            assert decisions[:len(expected)] == expected
            assert sorted(decisions[len(expected):]) == sorted([expected[3], expected[4]] * 4)
            assert not any(value in text for value in secrets_in_fixture if value not in subjects.values())
            assert sink_path.stat().st_mode & 0o777 == 0o600
            committed = (base / "HEAD").read_bytes()
            sink_path.rename(moved)
            call(url, 503, "POST", "/v1/sparql", "write", never_write, update_media)
            call(url, 503, route=blocked, key="read-b")
            call(url, 200, route="/v1/live")
            assert (base / "HEAD").read_bytes() == committed
            assert not sink_path.exists() and moved.read_text(encoding="ascii") == text
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=8)
        log.seek(0)
        errors = log.read().decode("utf-8")
        assert not any(value in errors for value in secrets_in_fixture)
    print("Named authorization audit distinguishes same-role credentials without trusting caller identity")



def api_graph_scoped_export(binary, root):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Endpoint, GRAPH_EXPORT_MAX_BYTES, GRAPH_EXPORT_ROUTE

    work = (root / "scoped-export").resolve()
    work.mkdir(mode=0o700)
    dataset = work / "dataset"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    graph = {key: f"urn:scope-fixture:{key}" for key in ("alpha", "beta", "empty", "absent", "large")}
    markers = {key: f"scope-fixture-value-{key}" for key in ("alpha", "beta", "default")}
    before_beta = set(dataset.glob("graph-*.tb"))
    subprocess.run([binary, "dataset-update", dataset, "-"],
                   input=f'CREATE GRAPH <{graph["beta"]}>'.encode(), check=True)
    beta_snapshot, = set(dataset.glob("graph-*.tb")) - before_beta
    seed = f'''CREATE GRAPH <{graph["empty"]}>;
        INSERT DATA {{ <urn:d> <urn:p> "{markers["default"]}" .
        GRAPH <{graph["alpha"]}> {{ <urn:a> <urn:p> "{markers["alpha"]}" }}
        GRAPH <{graph["beta"]}> {{ <urn:b> <urn:p> "{markers["beta"]}" }} }}'''
    subprocess.run([binary, "dataset-update", dataset, "-"], input=seed.encode(), check=True)
    large = f'INSERT DATA {{ GRAPH <{graph["large"]}> {{\n' + "".join(
        f'<urn:row:{i}> <urn:p> "{i}-{"x" * 220}" .\n' for i in range(GRAPH_EXPORT_MAX_BYTES // 200 + 8)
    ) + "\n} }"
    subprocess.run([binary, "dataset-update", dataset, "-"], input=large.encode(), check=True)

    tokens = {key: secrets.token_urlsafe(32) for key in (*graph, "invalid")}
    entries = {key: {"role": "read", "principal_id": f"scope-reader-{key}", "graph_iri": iri,
                     "sha256": hashlib.sha256(tokens[key].encode("ascii")).hexdigest()}
               for key, iri in graph.items()}
    config = work / "roles.json"
    config.touch(mode=0o600)

    def policy(version, items):
        config.write_text(json.dumps({"version": version, "tokens": items}), encoding="utf-8")
        return AuthPolicy.load(config)

    alpha = entries["alpha"]
    for entry in (
        {k: v for k, v in alpha.items() if k != "graph_iri"},
        {**alpha, "role": "write"}, {**alpha, "role": "operator"},
        *({**alpha, "graph_iri": bad} for bad in (None, "DEFAULT", "relative", "urn:", "urn:x y", "urn:bad%xx",
                                                  "<urn:x>", "urn:\ud800", "urn:" + "a" * 2049)),
    ):
        try:
            policy(3, [entry])
        except ValueError as err:
            assert str(err) == "invalid API credentials configuration"
        else:
            raise AssertionError("invalid graph scope accepted")

    scoped = policy(3, list(entries.values()))
    assert scoped.audit_version == 2 and scoped.graph_export_only
    for changes in ({}, {"updates": True, "dataset": True}, {"dataset": True, "service_base": "https://example.invalid/"}):
        try:
            Endpoint(binary, dataset, auth_policy=scoped, **changes)
        except ValueError as err:
            assert "read-only managed dataset" in str(err)
        else:
            raise AssertionError("graph credentials accepted with incompatible server settings")
    state = (dataset / "HEAD").read_bytes()
    no_metadata = (*graph.values(), *tokens.values(), *(entry["sha256"] for entry in entries.values()),
                   *(entry["principal_id"] for entry in entries.values()), "caller-identity-label")

    def request(url, expected, *, key=None, target=GRAPH_EXPORT_ROUTE, method="GET", body=None,
                headers=None, error_code=None):
        headers = {"Connection": "close", **(headers or {})}
        if key is not None:
            headers["Authorization"] = "Bearer " + tokens[key]
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
        try:
            conn.request(method, target, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            assert response.status == expected, (method, expected, response.status)
            assert response.getheader("X-TripleBit-API-Version") == "1"
            assert response.getheader("Cache-Control") == "no-store"
            assert all("version" not in name.lower() or name.lower() == "x-triplebit-api-version"
                       for name, _ in response.getheaders())
            observed = repr(response.getheaders()) + data.decode("utf-8")
            assert all(label not in observed for label in no_metadata)
            if error_code and method != "HEAD":
                assert json.loads(data)["code"] == error_code
            if response.status == 200 and target == GRAPH_EXPORT_ROUTE:
                assert response.getheader("Content-Type") == "text/turtle; charset=utf-8"
            return data
        finally:
            conn.close()

    journal = work / "scoped.jsonl"
    with AuthorizationAudit(journal, version=scoped.audit_version) as audit:
        with serving(binary, dataset, False, dataset=True, auth_policy=scoped, auth_audit=audit) as url:
            assert json.loads(request(url, 200, target="/v1/live")) == {"status": "alive"}
            assert not journal.read_bytes()
            request(url, 401, error_code="unauthenticated")
            request(url, 401, key="invalid", error_code="unauthenticated")
            request(url, 403, key="alpha", headers={"Origin": "http://example.invalid"}, error_code="origin")
            for key in ("alpha", "beta"):
                payload = request(url, 200, key=key, headers={"X-Principal-ID": "caller-identity-label"})
                assert markers[key].encode() in payload
                assert all(value.encode() not in payload for label, value in markers.items() if label != key)
            assert request(url, 200, key="empty") == b""
            request(url, 503, key="absent", error_code="graph_unavailable")
            request(url, 413, key="large", error_code="result_too_large")
            for route in ("/v1/sparql", "/v1/graphs", "/v1/neighborhood", "/v1/data?default",
                          "/v1/ready", "/v1/metrics", "/v1/maintenance/checkpoint", "/workbench", GRAPH_EXPORT_ROUTE + "?",
                          GRAPH_EXPORT_ROUTE + "?graph=urn%3Ascope-fixture%3Abeta"):
                request(url, 403, key="alpha", target=route, error_code="forbidden")
            for method in ("HEAD", "POST", "PUT", "DELETE"):
                request(url, 403, key="alpha", method=method, error_code="forbidden")
            request(url, 403, key="alpha", method="GET", body=b"x", error_code="forbidden")
            text = journal.read_text(encoding="ascii")
            rows = list(map(json.loads, text.splitlines()))
            assert all(row["version"] == 2 and row["event"] == "authorization" for row in rows)
            assert [row["principal_id"] for row in rows[:8]] == (
                [None, None, None] + [entries[key]["principal_id"] for key in graph]
            )
            assert all(row["decision"] == "allow" and row["action"] == "read" for row in rows[3:8])
            assert all(row["decision"] == "deny" and row["reason"] == "graph_scope_required" for row in rows[8:])
            assert not any(label in text for label in no_metadata if not label.startswith("scope-reader-"))
            journal.rename(work / "scoped-sealed.jsonl")
            request(url, 503, key="alpha", error_code="audit_unavailable")
            request(url, 200, target="/v1/live")
            assert not journal.exists() and (dataset / "HEAD").read_bytes() == state

    # Withhold only a synthetic snapshot; reading alpha must not use it.
    with serving(binary, dataset, False, dataset=True, auth_policy=scoped) as url:
        alpha_before = request(url, 200, key="alpha")
        client = Client(url, token=tokens["alpha"])
        assert client.export_bound_graph() == alpha_before.decode("utf-8")
        expect_error(lambda: client.get_graph(graph["beta"]), 403, "forbidden")
        client.endpoint = "http://127.0.0.1:1/irrelevant"
        assert client.export_bound_graph() == alpha_before.decode("utf-8")
        assert Client(url, token=tokens["empty"]).export_bound_graph() == ""
        expect_error(Client(url, token=tokens["absent"]).export_bound_graph, 503, "graph_unavailable")
        expect_error(Client(url, token=tokens["large"]).export_bound_graph, 413, "result_too_large")
        expect_error(Client(url, token=tokens["invalid"]).export_bound_graph, 401, "unauthenticated")
        try:
            Client(url).export_bound_graph()
        except ValueError:
            pass
        else:
            raise AssertionError("anonymous SDK export did not fail locally")
        print("Python bound graph export uses the credential's fixed graph and origin")
        withheld = beta_snapshot.with_suffix(".withheld")
        beta_snapshot.rename(withheld)
        try:
            assert request(url, 200, key="alpha") == alpha_before
            request(url, 503, key="beta", error_code="graph_unavailable")
        finally:
            withheld.rename(beta_snapshot)
        assert markers["beta"].encode() in request(url, 200, key="beta")
    assert (dataset / "HEAD").read_bytes() == state

    # Compatibility is explicit: v1/v2 can still query the database normally
    # but do not silently gain access to a different endpoint or journal format.
    for version in (1, 2):
        legacy = {k: v for k, v in alpha.items() if k not in (("graph_iri", "principal_id") if version == 1 else ("graph_iri",))}
        old = policy(version, [legacy])
        with serving(binary, dataset, False, dataset=True, auth_policy=old) as url:
            request(url, 404, key="alpha", error_code="not_found")
            expect_error(Client(url, token=tokens["alpha"]).export_bound_graph, 404, "not_found")
            result = request(url, 200, key="alpha", target="/v1/sparql?" + urlencode({"query": "ASK { ?s ?p ?o }"}))
            assert json.loads(result)["boolean"] is True
    with serving(binary, dataset, False, dataset=True) as url:
        with urlopen(url + "/v1/live", timeout=5) as response:
            assert json.load(response) == {"status": "alive"}
        try:
            urlopen(url + GRAPH_EXPORT_ROUTE, timeout=5)
        except HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError("export endpoint available without credentials")

    # Ensure no partial RDF is sent if the read worker exceeds its deadline.
    slow_reader = work / "slow-reader"
    slow_reader.write_text("#!/bin/sh\nprintf '<urn:partial> <urn:p> <urn:o> .\\n'\nexec sleep 2\n", encoding="ascii")
    slow_reader.chmod(0o700)
    with serving(slow_reader, dataset, False, dataset=True, auth_policy=scoped, timeout_ms=100) as url:
        payload = request(url, 504, key="alpha", error_code="timeout")
        assert b"urn:partial" not in payload
    print("Graph-export-only credentials select one configured graph and deny every other operation")




def api_bound_graph_query(binary, root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import GRAPH_QUERY_ROUTE

    work = (root / "bound-graph-query").resolve()
    work.mkdir(mode=0o700)
    db = work / "dataset"
    subprocess.run([binary, "dataset-create", db], check=True, stdout=subprocess.DEVNULL)
    default_snapshot, = db.glob("graph-*.tb")
    names = {key: f"urn:query-fixture:{key}" for key in ("alpha", "beta", "empty", "absent", "large")}
    markers = {key: f"bound-query-value-{key}" for key in ("alpha", "beta", "default")}

    def update(body):
        subprocess.run([binary, "dataset-update", db, "-"], input=body.encode(), check=True,
                       stdout=subprocess.DEVNULL)

    graphs_before = set(db.glob("graph-*.tb"))
    update(f'CREATE GRAPH <{names["beta"]}>')
    beta_snapshot, = set(db.glob("graph-*.tb")) - graphs_before
    update(f'''CREATE GRAPH <{names["empty"]}>;
       INSERT DATA {{
          <urn:default> <urn:p> "{markers["default"]}" .
          GRAPH <{names["alpha"]}> {{ <urn:a> <urn:p> "{markers["alpha"]}" }}
          GRAPH <{names["beta"]}> {{ <urn:b> <urn:p> "{markers["beta"]}" }}
       }}''')
    update(f'INSERT DATA {{ GRAPH <{names["large"]}> {{\n' +
           "".join(f'<urn:row:{i}> <urn:p> "{i}-{"x" * 240}" .\n' for i in range(4800)) + "\n} }")
    expected_head = (db / "HEAD").read_bytes()

    tokens = {key: secrets.token_urlsafe(32) for key in (*names, "invalid")}
    entries = {key: {"role": "read", "principal_id": f"query-reader-{key}", "graph_iri": iri,
                     "sha256": hashlib.sha256(tokens[key].encode("ascii")).hexdigest()}
               for key, iri in names.items()}
    config = work / "credentials.json"
    config.touch(mode=0o600)

    def load(version, rows):
        config.write_text(json.dumps({"version": version, "tokens": rows}), encoding="utf-8")
        return AuthPolicy.load(config)

    for entry in ({**entries["alpha"], "role": "operator"},
                  {**entries["alpha"], "graph_iri": "DEFAULT"}):
        try:
            load(4, [entry])
        except ValueError as error:
            assert str(error) == "invalid API credentials configuration"
        else:
            raise AssertionError("v4 accepted a broader role or an unbound graph")

    policy = load(4, list(entries.values()))
    assert policy.graph_query_only and not policy.graph_export_only and policy.audit_version == 2
    select = 'SELECT ?value { ?s <urn:p> ?value }'
    ask = 'ASK { ?s <urn:p> ?value }'
    client_form = {"Content-Type": "application/sparql-query", "X-Principal-ID": "fake-fixture-principal"}
    non_public = (*tokens.values(), *names.values(), "fake-fixture-principal",
                  *(entry["sha256"] for entry in entries.values()), *(entry["principal_id"] for entry in entries.values()))

    def request(url, expected, *, key=None, method="POST", target=GRAPH_QUERY_ROUTE, body=select,
                headers=client_form, error_code=None):
        headers = {"Connection": "close", **headers}
        if key:
            headers["Authorization"] = "Bearer " + tokens[key]
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
        try:
            conn.request(method, target, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            assert resp.status == expected, (resp.status, expected, target, data)
            assert resp.getheader("Cache-Control") == "no-store"
            assert all("version" not in key.lower() or key.lower() == "x-triplebit-api-version"
                       for key, _ in resp.getheaders())
            observed = repr(resp.getheaders()) + data.decode("utf-8")
            assert not any(fragment in observed for fragment in non_public)
            if error_code:
                assert json.loads(data)["code"] == error_code, data
            return resp.getheader("Content-Type"), data
        finally:
            conn.close()

    journal = work / "query.jsonl"
    with AuthorizationAudit(journal, version=policy.audit_version) as audit:
        with serving(binary, db, False, dataset=True, auth_policy=policy, auth_audit=audit) as url:
            assert json.loads(request(url, 200, target="/v1/live", method="GET", body=None, headers={})[1]) == {"status": "alive"}
            assert not journal.read_bytes()
            request(url, 401, error_code="unauthenticated")
            request(url, 401, key="invalid", error_code="unauthenticated")
            request(url, 403, key="alpha", headers={**client_form, "Origin": "https://example.invalid"},
                    error_code="origin")

            # Withhold only unrelated synthetic payloads while alpha queries.
            held = []
            try:
                for path in (default_snapshot, beta_snapshot):
                    hold = path.with_suffix(".withheld")
                    path.rename(hold)
                    held.append((path, hold))
                media, data = request(url, 200, key="alpha")
                assert media == "text/tab-separated-values; charset=utf-8"
                assert data == f'?value\n"{markers["alpha"]}"\n'.encode()
                request(url, 503, key="beta", error_code="graph_unavailable")
            finally:
                for path, hold in reversed(held):
                    hold.rename(path)

            assert request(url, 200, key="beta")[1] == f'?value\n"{markers["beta"]}"\n'.encode()
            for query in ('ASK { GRAPH ?g { ?s ?p ?o } }',
                          f'ASK {{ ?s <urn:p> "{markers["beta"]}" }}'):
                media, data = request(url, 200, key="alpha", body=query)
                assert media == "application/sparql-results+json; charset=utf-8"
                assert json.loads(data)["boolean"] is False
            for query,truth in (
                (f'ASK {{ BIND(EXISTS {{ GRAPH <{names["beta"]}> {{ ?s ?p ?o }} }} AS ?has) FILTER(?has) }}', False),
                (f'ASK {{ BIND(NOT EXISTS {{ ?s <urn:p> "{markers["beta"]}" }} AS ?missing) FILTER(?missing) }}', True),
                (f'ASK {{ BIND(EXISTS {{ ?s <urn:p> "{markers["alpha"]}" }} AS ?has) FILTER(?has) }}', True),
            ):
                assert json.loads(request(url,200,key="alpha",body=query)[1])["boolean"] is truth
            for query,truth in (
                (f'SELECT (EXISTS {{ GRAPH <{names["beta"]}> {{ ?s ?p ?o }} }} AS ?has) {{}}', "false"),
                (f'SELECT (NOT EXISTS {{ ?s <urn:p> "{markers["beta"]}" }} AS ?has) {{}}', "true"),
                (f'SELECT (EXISTS {{ ?s <urn:p> "{markers["alpha"]}" }} AS ?has) {{}}', "true"),
            ):
                media,raw=request(url,200,key="alpha",body=query)
                assert media=="text/tab-separated-values; charset=utf-8"
                assert raw==f'?has\n"{truth}"^^<http://www.w3.org/2001/XMLSchema#boolean>\n'.encode()
            # Project opaque labels, not the graph selectors or marker
            # values supplied by the caller. A foreign match would reverse
            # the expected ordering even without projecting the source.
            q=(f'SELECT ?choice {{ VALUES (?choice ?g) {{ (<urn:zzzz-absent> <urn:zzzz-absent>) '
               f'(<urn:present-check> <{names["beta"]}>) }} }} '
               'ORDER BY DESC(EXISTS { GRAPH ?g { ?s ?p ?o } }) DESC(?choice)')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\n<urn:zzzz-absent>\n<urn:present-check>\n'
            q=(f'SELECT ?choice {{ VALUES (?choice ?value) {{ (<urn:a> "{markers["alpha"]}") '
               f'(<urn:b> "{markers["beta"]}") }} }} '
               'ORDER BY DESC(EXISTS { ?s <urn:p> ?value }) DESC(?choice)')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\n<urn:a>\n<urn:b>\n'
            q=(f'SELECT ?choice (COUNT(*) AS ?n) {{ VALUES (?choice ?g) {{ (<urn:present-check> <{names["beta"]}>) }} }} '
               'GROUP BY ?choice ?g HAVING(EXISTS { GRAPH ?g { ?s ?p ?o } })')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\t?n\n'
            q=(f'SELECT ?choice (COUNT(*) AS ?n) {{ VALUES (?choice ?value) {{ (<urn:a> "{markers["alpha"]}") '
               f'(<urn:b> "{markers["beta"]}") }} }} GROUP BY ?choice ?value HAVING(EXISTS {{ ?s <urn:p> ?value }})')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\t?n\n<urn:a>\t"1"^^<http://www.w3.org/2001/XMLSchema#integer>\n'
            q=(f'SELECT ?choice (EXISTS {{ GRAPH ?g {{ <urn:b> <urn:p> "{markers["beta"]}" }} }} AS ?has) '
               f'{{ VALUES (?choice ?g) {{ (<urn:present-check> <{names["beta"]}>) }} }} GROUP BY ?choice ?g')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\t?has\n<urn:present-check>\t"false"^^<http://www.w3.org/2001/XMLSchema#boolean>\n'
            q=(f'SELECT ?choice {{ VALUES (?choice ?g) {{ (<urn:zzzz-absent> <urn:zzzz-absent>) (<urn:present-check> <{names["beta"]}>) }} }} '
               f'GROUP BY ?choice ?g ORDER BY DESC(EXISTS {{ GRAPH ?g {{ <urn:b> <urn:p> "{markers["beta"]}" }} }}) DESC(?choice)')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\n<urn:zzzz-absent>\n<urn:present-check>\n'
            q=(f'SELECT ?choice {{ VALUES (?choice ?value) {{ (<urn:a> "{markers["alpha"]}") (<urn:b> "{markers["beta"]}") }} }} '
               'GROUP BY ?choice ?value ORDER BY DESC(EXISTS { <urn:a> <urn:p> ?value }) DESC(?choice)')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\n<urn:a>\n<urn:b>\n'
            q=(f'SELECT ?choice (SUM(IF(EXISTS {{ GRAPH ?g {{ <urn:b> <urn:p> "{markers["beta"]}" }} }},1,0)) AS ?n) '
               f'{{ VALUES (?choice ?g) {{ (<urn:present-check> <{names["beta"]}>) }} }} GROUP BY ?choice')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==b'?choice\t?n\n<urn:present-check>\t"0"^^<http://www.w3.org/2001/XMLSchema#integer>\n'
            q=(f'SELECT ?choice (COUNT(IF(EXISTS {{ <urn:a> <urn:p> ?value }},?choice,?missing)) AS ?n) '
               f'{{ VALUES (?choice ?value) {{ (<urn:a> "{markers["alpha"]}") (<urn:b> "{markers["beta"]}") }} }} '
               'GROUP BY ?choice ORDER BY ?choice')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==(b'?choice\t?n\n<urn:a>\t"1"^^<http://www.w3.org/2001/XMLSchema#integer>\n'
                         b'<urn:b>\t"0"^^<http://www.w3.org/2001/XMLSchema#integer>\n')
            q=(f'SELECT ?choice (EXISTS {{ <urn:a> <urn:p> ?value }} AS ?has) '
               f'{{ VALUES (?choice ?value) {{ (<urn:a> "{markers["alpha"]}") (<urn:b> "{markers["beta"]}") }} }} '
               'GROUP BY ?choice ?value ORDER BY ?choice')
            media,raw=request(url,200,key="alpha",body=q)
            assert media=="text/tab-separated-values; charset=utf-8"
            assert raw==(b'?choice\t?has\n<urn:a>\t"true"^^<http://www.w3.org/2001/XMLSchema#boolean>\n'
                         b'<urn:b>\t"false"^^<http://www.w3.org/2001/XMLSchema#boolean>\n')
            assert json.loads(request(url, 200, key="alpha", body=ask)[1])["boolean"] is True
            assert json.loads(request(url, 200, key="empty", body=ask)[1])["boolean"] is False
            request(url, 503, key="absent", error_code="graph_unavailable")
            request(url, 413, key="large", error_code="result_too_large")
            request(url, 413, key="alpha", body="a" * (65536 + 1), error_code="request_too_large")
            request(url, 415, key="alpha", headers={"Content-Type": "application/json"}, error_code="content_type")
            request(url, 400, key="alpha", body=b"\xff", error_code="encoding")
            for query in (f'SELECT ?value FROM <{names["beta"]}> {{ ?s ?p ?value }}',
                          f'ASK FROM NAMED <{names["beta"]}> {{ GRAPH ?g {{ ?s ?p ?o }} }}',
                          'CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }', 'DESCRIBE <urn:a>',
                          'INSERT DATA { <urn:new> <urn:p> <urn:o> }', 'SELECT {'):
                request(url, 400, key="alpha", body=query, error_code="scoped_query")
            for target in ("/v1/sparql", "/v1/data?default", "/v1/export-graph",
                           "/v1/graphs", "/v1/metrics", "/v1/explain", GRAPH_QUERY_ROUTE + "?",
                           GRAPH_QUERY_ROUTE + "?default-graph-uri=urn%3Aquery-fixture%3Abeta"):
                request(url, 403, key="alpha", target=target, error_code="forbidden")
            request(url, 403, key="alpha", method="GET", body=None, error_code="forbidden")
            assert (db / "HEAD").read_bytes() == expected_head

            saved_text = journal.read_text(encoding="ascii")
            rows = list(map(json.loads, saved_text.splitlines()))
            assert all(row["version"] == 2 and row["event"] == "authorization" for row in rows)
            assert [row["sequence"] for row in rows] == list(range(1, len(rows) + 1))
            assert [row["principal_id"] for row in rows[:6]] == [None, None, None,
                entries["alpha"]["principal_id"], entries["beta"]["principal_id"], entries["beta"]["principal_id"]]
            assert rows[4]["decision"] == "allow"  # It was authorized, but native read failed.
            assert rows[-1]["reason"] == "graph_scope_required" and rows[-1]["decision"] == "deny"
            assert not any(x in saved_text for x in (*names.values(), *tokens.values(), *markers.values(),
                                                    "fake-fixture-principal", "SELECT", str(db)))
            journal.rename(work / "sealed.jsonl")
            request(url, 503, key="alpha", error_code="audit_unavailable")
            assert not journal.exists()

    # Versions 1–3 keep their respective contracts, including no v4 route access.
    for version in (1, 2, 3):
        rows = [{key: value for key, value in entries["alpha"].items()
                 if (version >= 2 or key != "principal_id") and (version >= 3 or key != "graph_iri")}]
        with serving(binary, db, False, dataset=True, auth_policy=load(version, rows)) as url:
            request(url, 403 if version == 3 else 404, key="alpha",
                    error_code="forbidden" if version == 3 else "not_found")

    # Simulate only a slow native child over a local pipe; no partial result
    # should escape the deadline even after the media prefix has arrived.
    slow = work / "slow-query"
    slow.write_text("#!/bin/sh\nprintf 'text/tab-separated-values\\n?value\\npartial-fixture\\n'\nexec sleep 2\n",
                    encoding="ascii")
    slow.chmod(0o700)
    with serving(slow, db, False, dataset=True, auth_policy=policy, timeout_ms=150) as url:
        assert b"partial-fixture" not in request(url, 504, key="alpha", error_code="timeout")[1]
    print("Bound graph query credentials run ASK and SELECT on only the configured graph")



def sdk_loopback_credentials():
    from triplebit_http import Client, ServiceError

    token = secrets.token_urlsafe(32)
    query = "ASK { ?s ?p ?o }"
    observation = []
    unexpected = []

    class Quiet(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

    class OtherOrigin(Quiet):
        def unexpected_request(self):
            unexpected.append(True)
            self.send_response(502)
            self.end_headers()

        do_GET = do_POST = unexpected_request

    class SelectedOrigin(Quiet):
        def do_POST(self):
            # Drain the POST before closing; unread bytes can reset the socket
            # before a client finishes reading a close-delimited error response.
            length = int(self.headers["Content-Length"])
            body = self.rfile.read(length)
            observation.append((self.headers.get("Authorization") == "Bearer " + token, body))
            status = self.server.response_status
            payload = json.dumps({"code": "forbidden", "message": token}).encode("utf-8") if status == 403 else b""
            self.send_response(status)
            if status != 403:
                self.send_header("Location", self.server.redirect_target)
            else:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)

    @contextmanager
    def live(handler):
        with HTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            try:
                yield server, f"http://127.0.0.1:{server.server_port}"
            finally:
                server.shutdown()
                thread.join()

    with live(OtherOrigin) as (_, other), live(SelectedOrigin) as (server, origin):
        server.redirect_target = other + "/v1/sparql"
        # A configured local proxy is not the authorized API origin.
        with patch.dict(os.environ, {"http_proxy": other, "HTTP_PROXY": other,
                                    "no_proxy": "", "NO_PROXY": ""}):
            client = Client(origin, token=token)
            for status in (301, 302, 303, 307, 308):
                server.response_status = status
                expect_error(lambda: client.query(query), status, "redirect_refused")
            server.response_status = 403
            try:
                client.query(query)
            except ServiceError as error:
                assert (error.status, error.code) == (403, "forbidden") and str(error) == "[redacted]"
            else:
                raise AssertionError("fixture should reject the query")
            client.endpoint = other + "/v1/sparql"
            try:
                client.query(query)
            except ValueError as error:
                assert "original local API" in str(error)
            else:
                raise AssertionError("credential left its configured origin")
        assert observation == [(True, query.encode("utf-8"))] * 6 and not unexpected

    invalid_origins = ("https://127.0.0.1:7878", "http://127.0.0.1", "http://localhost:7878",
                       "http://127.0.0.1:65536", "http://127.0.0.1:7878?query=x",
                       "http://u@127.0.0.1:7878", "http://127.0.0.1:7878/v1",
                       "http://127.0.0.1:7878#fragment", "http://127.0.0.1:7878\n")
    for base in invalid_origins:
        try:
            Client(base, token=token)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted an unconfigured credential origin")
    for invalid in ("", "not-a-credential", "x" * 42 + "\n", b"x" * 43):
        try:
            Client("http://127.0.0.1:7878", token=invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted a malformed credential")
    print("Python SDK credentials stay on the selected local origin without redirects or proxies")


@contextmanager
def _http_connection(port):
    wire = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        yield wire
    finally:
        wire.close()


def response_connection_close(binary, directory):
    dataset = directory / "response-connection"
    subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)
    with serving(binary, dataset, True, dataset=True) as url, _http_connection(urlsplit(url).port) as wire:
        for status, suffix, media, text in (
            (204, "", "application/sparql-update", "INSERT DATA { <urn:close> <urn:p> <urn:o> }"),
            (200, "", "application/sparql-query", "ASK { <urn:close> <urn:p> <urn:o> }"),
            (400, "", "application/sparql-query", "SELECT {"),
            (400, "?default-graph-uri=relative", "application/sparql-query", "ASK {}"),
            (200, "", "application/sparql-query", "ASK { <urn:close> <urn:p> <urn:o> }"),
        ):
            wire.request("POST", "/v1/sparql" + suffix, text.encode("ascii"), {"Content-Type": media})
            with wire.getresponse() as reply:
                assert reply.status == status and reply.version == 10
                assert reply.getheader("Connection") == "close" and reply.will_close
                assert reply.getheader("X-TripleBit-API-Version") == "1"
                data = reply.read()
                if status == 200:
                    assert json.loads(data)["boolean"] is True
                elif status == 204:
                    assert not data
    print("Loopback HTTP responses explicitly close after success and errors")


def bounded_managed_data_writes(binary, directory):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    dataset = directory / "bounded-managed-data"
    subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)
    for options in ({"updates": True}, {"dataset": True}):
        try:
            Endpoint(binary, dataset, dataset_bounded_data_writes=True, **options)
        except ValueError as error:
            assert str(error) == "bounded data writes require a writable managed dataset"
        else:
            raise AssertionError("bounded writes accepted without managed write mode")
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
    path = directory / "bounded-digests.json"
    path.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in tokens.items()
    ]}), encoding="ascii")
    path.chmod(0o600)
    policy = AuthPolicy.load(path)
    seed = 'INSERT DATA { <urn:key> <urn:x> "start" }'
    batch = 'DELETE DATA { <urn:key> <urn:x> "start" }; INSERT DATA { <urn:key> <urn:x> "end" }'
    head = dataset / "HEAD"
    with serving(binary, dataset, True, dataset=True, auth_policy=policy,
                 dataset_bounded_data_writes=True) as url:
        a, r, w = (Client(url, token=token) for token in (None, tokens["read"], tokens["write"]))
        empty = head.read_bytes()
        expect_error(lambda: a.update(seed), 401, "unauthenticated")
        expect_error(lambda: r.update(seed), 403, "forbidden")
        assert head.read_bytes() == empty
        w.update(seed)
        expect_error(lambda: w.update(batch + "; INSERT DATA {"), 400, "invalid_sparql")
        assert r.query('ASK { <urn:key> <urn:x> "start" }') is True
        assert r.query('ASK { <urn:key> <urn:x> "end" }') is False
        w.update(batch)
        after = head.read_bytes()
        w.update(batch)
        assert head.read_bytes() == after
        w.update("INSERT { ?s <urn:confirmed> ?o } WHERE { ?s <urn:x> ?o }")
        w.update("INSERT DATA { GRAPH <urn:new> { <urn:extra> <urn:y> <urn:o> } }")
        w.update("INSERT DATA { GRAPH <urn:new> { <urn:ground> <urn:y> <urn:o> } }")
        multi = ("INSERT DATA { <urn:multi> <urn:z> <urn:one> "
                 "GRAPH <urn:new> { <urn:multi> <urn:z> <urn:two> } }")
        w.update(multi)
        multi_head = head.read_bytes()
        w.update(multi)
        assert head.read_bytes() == multi_head
        expect_error(lambda: w.update("DELETE DATA { <urn:multi> <urn:z> <urn:one> "
            "GRAPH <urn:new> { <urn:multi> <urn:z> <urn:two> } }; INSERT DATA {"), 400, "invalid_sparql")
        assert head.read_bytes() == multi_head
    with serving(binary, dataset, False, dataset=True, dataset_disk_reads=True) as url:
        reader = Client(url)
        assert reader.query('ASK { <urn:key> <urn:x> "start" }') is False
        assert reader.query('ASK { <urn:key> <urn:x> "end"; <urn:confirmed> "end" }') is True
        assert reader.query("ASK { GRAPH <urn:new> { <urn:extra> <urn:y> <urn:o> . <urn:ground> <urn:y> <urn:o> } }") is True
        assert reader.query("ASK { <urn:multi> <urn:z> <urn:one> . GRAPH <urn:new> { <urn:multi> <urn:z> <urn:two> } }") is True
    print("Opt-in bounded managed DATA checks credentials and reopens exact RDF")


def graph_append_sdk_bad_responses():
    from triplebit_http import Client, GraphAppendOutcomeUnknown, ServiceError
    from http.server import ThreadingHTTPServer
    token = secrets.token_urlsafe(32)
    data = '<urn:append> <urn:p> "do-not-echo Ω" .'
    calls, spec = [], {}
    class Reply(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            calls.append((self.path, body, self.headers.get("Authorization"),
                          self.headers.get("Content-Type")))
            if spec.get("drop"):
                self.close_connection = True
                return
            self.send_response(spec["status"])
            for key,value in spec["headers"]: self.send_header(key,value)
            self.end_headers()
            if spec["body"]: self.wfile.write(spec["body"])
        def do_GET(self):
            calls.append(("unexpected GET",self.path))
            self.send_error(500)
        def log_message(self,*_): pass
    with ThreadingHTTPServer(("127.0.0.1",0),Reply) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f"http://127.0.0.1:{server.server_port}"
        client=Client(url,token=token,timeout=3)
        def case(status,body,*,expected=None,cause=None,rejected=None,headers=None,drop=False):
            if headers is None:
                headers=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),("Content-Length",str(len(body)))]
            spec.update(status=status,headers=headers,body=body,drop=drop)
            before=len(calls)
            try:
                assert client.append_bound_graph(data)==expected
                assert expected is not None and cause is None and rejected is None
            except GraphAppendOutcomeUnknown as error:
                assert error.cause_code==cause and error.write_outcome=="unknown",(cause,error.cause_code)
                assert token not in str(error) and data not in str(error)
            except ServiceError as error:
                assert (error.status,error.code,error.write_outcome)==(status,rejected,"not_committed")
                assert token not in str(error) and data not in str(error)
            assert calls[before:]==[("/v1/append-graph",data.encode(),"Bearer "+token,"application/n-triples")]
        try:
            case(200,b'{"inserted":0}',expected=0)
            case(200,b'{"inserted":18446744073709551615}',expected=2**64-1)
            for bad in (b'{"inserted":true}',b'{"inserted":-1}',b'{"inserted":1.0}',
                        b'{"inserted":18446744073709551616}',b'{"inserted":1,"inserted":2}',
                        b'{"inserted":1,"extra":0}',b'{"inserted":"1"}',b'[]',b'{}'):
                case(200,bad,cause="response_format")
            case(200,b'{"inserted":1}',headers=[("Content-Length","14"),("X-TripleBit-API-Version","1")],cause="response_format")
            case(200,b'{"inserted":1}',headers=[("Content-Length","14"),("X-TripleBit-API-Version","2"),("Content-Type","application/json")],cause="version_mismatch")
            case(200,b'{"inserted":1}',headers=[("Content-Length","100"),("X-TripleBit-API-Version","1"),("Content-Type","application/json")],cause="response_format")
            case(302,b"",headers=[("X-TripleBit-API-Version","1"),("Location",url+"/wrong"),("Content-Length","0")],cause="redirect_refused")
            case(503,json.dumps({"code":"append_outcome_unknown","message":token}).encode(),cause="append_outcome_unknown")
            case(400,json.dumps({"code":"invalid_ground_batch","message":token}).encode(),rejected="invalid_ground_batch")
            case(400,b'{"code":"invalid_ground_batch","message":"x","write_outcome":"unknown"}',cause="unconfirmed_rejection")
            case(500,b'{"code":"unknown","message":"x"}',cause="server_error")
            case(200,b"",drop=True,cause="transport_error")
            before=len(calls)
            for bad in (b"\xff", "\ud800", b"#"*65537, "轴"*22000, None):
                try: client.append_bound_graph(bad)
                except (ValueError,TypeError): pass
                else: raise AssertionError("invalid append document admitted")
            try: Client(url).append_bound_graph(data)
            except ValueError: pass
            else: raise AssertionError("anonymous append admitted")
            client.endpoint=url+"/wrong/v1/sparql"
            try: client.append_bound_graph(data)
            except ValueError: pass
            else: raise AssertionError("mutated endpoint admitted")
            assert len(calls)==before
        finally:
            server.shutdown()
            thread.join(timeout=5)
    print("Python bound append accepts only strict acknowledgment and never retries/redirects a request")


def graph_append_python_sdk(binary, root):
    from triplebit_http import Client, GraphAppendOutcomeUnknown
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from http.server import ThreadingHTTPServer
    work=root/"append-sdk"
    work.mkdir(mode=0o700)
    db=work/"db"
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=25)
    cli("dataset-create",db)
    cli("dataset-update",db,"-",data=b"CREATE GRAPH <urn:append:a>; CREATE GRAPH <urn:append:b>")
    alpha,beta=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
    config=work/"auth.json"
    config.write_text(json.dumps({"version":5,"tokens":[
        {"role":"write","principal_id":key,"graph_iri":"urn:append:"+key,"sha256":hashlib.sha256(token.encode()).hexdigest()}
        for key,token in (("a",alpha),("b",beta))]}))
    config.chmod(0o600)
    journal=work/"audit.jsonl"
    data=b'<urn:s> <urn:p> "a" .\n'
    lost=b'<urn:s> <urn:p> "lost" .\n'
    other=b'<urn:s> <urn:p> "b" .\n'
    seen=[]
    with AuthorizationAudit(journal,version=2) as audit, serving(
            binary,db,True,dataset=True,auth_policy=AuthPolicy.load(config),auth_audit=audit,timeout_ms=5000) as url:
        a,b=Client(url,token=alpha),Client(url,token=beta)
        assert a.append_bound_graph(data)==1
        head=(db/"HEAD").read_bytes()
        assert a.append_bound_graph(data)==0 and (db/"HEAD").read_bytes()==head
        assert b.append_bound_graph(other)==1
        expect_error(lambda:a.append_bound_graph(b"_:b <urn:p> <urn:x> ."),400,"invalid_ground_batch")
        expect_error(lambda:a.query("ASK {}"),403,"forbidden")
        target=urlsplit(url)
        class LosingReply(BaseHTTPRequestHandler):
            def log_message(self,*_): pass
            def do_POST(self):
                body=self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.path,body,self.headers.get("Authorization")))
                conn=HTTPConnection(target.hostname,target.port,timeout=10)
                try:
                    conn.request("POST",self.path,body=body,headers={
                        "Authorization":self.headers["Authorization"],"Content-Type":self.headers["Content-Type"]})
                    response=conn.getresponse()
                    assert response.status==200 and json.loads(response.read())=={"inserted":1}
                finally: conn.close()
                self.close_connection=True
        with ThreadingHTTPServer(("127.0.0.1",0),LosingReply) as proxy:
            thread=Thread(target=proxy.serve_forever,daemon=True);thread.start()
            try:
                try: Client(f"http://127.0.0.1:{proxy.server_port}",token=alpha).append_bound_graph(lost)
                except GraphAppendOutcomeUnknown as error:
                    assert error.write_outcome=="unknown" and alpha not in str(error)
                else: raise AssertionError("lost append acknowledgement was accepted")
            finally: proxy.shutdown();thread.join(timeout=5)
        assert seen==[("/v1/append-graph",lost,"Bearer "+alpha)]
    expected={b'<urn:s> <urn:p> "a" <urn:append:a> .',b'<urn:s> <urn:p> "lost" <urn:append:a> .',
              b'<urn:s> <urn:p> "b" <urn:append:b> .'}
    assert set(cli("dataset-export",db,"nquads").splitlines())==expected
    log=journal.read_text()
    assert all(secret not in log for secret in (alpha,beta,"urn:append:a","urn:append:b",'"lost"'))
    print("Python bound append preserves credential scope and exact durable data after lost acknowledgement")


def api_graph_scoped_append(binary, root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import GRAPH_APPEND_ROUTE

    work = (root / "scoped-append").resolve()
    work.mkdir(mode=0o700)
    db = work / "dataset"
    subprocess.run([binary, "dataset-create", db], check=True, capture_output=True)
    default_snapshot, = db.glob("graph-*.tb")
    graphs_before = set(db.glob("graph-*.tb"))
    subprocess.run([binary, "dataset-update", db, "-"], input=b"CREATE GRAPH <urn:append:beta>",
                   check=True, capture_output=True)
    beta_snapshot, = set(db.glob("graph-*.tb")) - graphs_before
    subprocess.run([binary, "dataset-update", db, "-"], input=b"CREATE GRAPH <urn:append:alpha>",
                   check=True, capture_output=True)
    names = {k: f"urn:append:{k}" for k in ("alpha", "beta", "missing")}
    tokens = {k: secrets.token_urlsafe(32) for k in names}
    rows = [{"role": "write", "principal_id": f"append-writer-{k}", "graph_iri": iri,
             "sha256": hashlib.sha256(tokens[k].encode("ascii")).hexdigest()} for k, iri in names.items()]
    config = work / "credentials.json"
    config.touch(mode=0o600)
    for invalid in ({**rows[0], "role": "read"}, {**rows[0], "graph_iri": "DEFAULT"}):
        config.write_text(json.dumps({"version": 5, "tokens": [invalid]}), encoding="ascii")
        try:
            AuthPolicy.load(config)
        except ValueError as error:
            assert str(error) == "invalid API credentials configuration"
        else:
            raise AssertionError("append profile accepted a broader role or unbound graph")
    config.write_text(json.dumps({"version": 5, "tokens": rows}), encoding="ascii")
    policy = AuthPolicy.load(config)
    assert policy.graph_append_only and policy.audit_version == 2
    data_a = b'<urn:a> <urn:p> "ground fixture alpha" .\n'
    data_b = b'<urn:b> <urn:p> "ground fixture beta" .\n'
    media = {"Content-Type": "application/n-triples", "X-Principal-ID": "caller-not-authoritative"}
    head_path = db / "HEAD"

    def request(url, expected_status, expected, key=None, payload=data_a, path=GRAPH_APPEND_ROUTE,
                method="POST", headers=media):
        wire = dict(headers)
        if key:
            wire["Authorization"] = "Bearer " + tokens[key]
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
        try:
            conn.request(method, path, body=payload, headers=wire)
            reply = conn.getresponse()
            response = reply.read()
            assert reply.status == expected_status, (reply.status, expected_status, response)
            assert reply.getheader("Cache-Control") == "no-store"
            assert not any(v.encode() in response for v in (*tokens.values(), *names.values()))
            obj = json.loads(response)
            if isinstance(expected, str):
                assert obj["code"] == expected, obj
            else:
                assert obj == expected, obj
        finally:
            conn.close()

    def export(iri):
        return subprocess.check_output([binary, "dataset-export", db, "turtle", "--graph", iri,
                                        "--graph-memory-mib", "1"])

    initial = head_path.read_bytes()
    # The dedicated route is not enabled by an existing credential mode,
    # including the legacy roles allowed to perform ordinary updates.
    for version in (1, 2, 3, 4):
        old_row = {"role": "write" if version <= 2 else "read", "sha256": rows[0]["sha256"]}
        if version >= 2:
            old_row["principal_id"] = "legacy-fixture"
        if version >= 3:
            old_row["graph_iri"] = names["alpha"]
        config.write_text(json.dumps({"version": version, "tokens": [old_row]}), encoding="ascii")
        with serving(binary, db, version <= 2, dataset=True, auth_policy=AuthPolicy.load(config)) as url:
            conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
            try:
                conn.request("POST", GRAPH_APPEND_ROUTE, body=data_a,
                             headers={**media, "Authorization": "Bearer " + tokens["alpha"]})
                reply = conn.getresponse()
                status, code = (404, "not_found") if version <= 2 else (403, "forbidden")
                assert reply.status == status and json.loads(reply.read())["code"] == code
            finally:
                conn.close()
    assert head_path.read_bytes() == initial
    journal = work / "append.jsonl"
    access_log = StringIO()
    with redirect_stderr(access_log), AuthorizationAudit(journal, version=2) as audit, serving(
            binary, db, True, dataset=True, auth_policy=policy, auth_audit=audit) as url:
        request(url, 401, "unauthenticated")
        request(url, 200, {"status": "alive"}, path="/v1/live", method="GET", payload=None, headers={})
        for alternate in (GRAPH_APPEND_ROUTE + "?graph=urn:append:beta", "/v1/sparql", "/v1/data",
                          "/v1/query-graph", "/v1/export-graph", "/v1/metrics"):
            request(url, 403, "forbidden", "alpha", path=alternate)
        request(url, 415, "content_type", "alpha", headers={"Content-Type": "text/turtle"})
        request(url, 415, "content_type", "alpha", headers={**media, "Content-Encoding": "gzip"})
        request(url, 413, "request_too_large", "alpha", payload=b"#" * (64 * 1024 + 1))
        request(url, 400, "encoding", "alpha", payload=b"\xff")
        for invalid in (b"_:local <urn:p> <urn:o> .", b"<urn:s> <urn:p> <urn:o> <urn:other> ."):
            request(url, 400, "invalid_ground_batch", "alpha", payload=invalid)
        request(url, 503, "append_outcome_unknown", "missing")
        assert head_path.read_bytes() == initial

        held_files = [(p, p.with_suffix(".withheld")) for p in (default_snapshot, beta_snapshot)]
        try:
            for original, held in held_files:
                original.rename(held)
            request(url, 200, {"inserted": 1}, "alpha")
            committed = head_path.read_bytes()
            request(url, 200, {"inserted": 0}, "alpha")
            assert head_path.read_bytes() == committed != initial
        finally:
            for original, held in held_files:
                if held.exists():
                    held.rename(original)
        request(url, 200, {"inserted": 1}, "beta", payload=data_b)
        assert export(names["alpha"]) == data_a and export(names["beta"]) == data_b
        assert export("DEFAULT") == b""
        committed = head_path.read_bytes()
        journal.rename(work / "audit-withheld.jsonl")
        request(url, 503, "audit_unavailable", "alpha", payload=b'<urn:never> <urn:p> <urn:o> .')
        assert head_path.read_bytes() == committed

    events = (work / "audit-withheld.jsonl").read_text(encoding="ascii")
    private = (*tokens.values(), *names.values(), "ground fixture", "caller-not-authoritative",
               *(row["sha256"] for row in rows))
    assert not any(item in events or item in access_log.getvalue() for item in private)
    assert "API request status=200" in access_log.getvalue()
    assert any(event["principal_id"] == "append-writer-beta" and event["decision"] == "allow"
               for event in map(json.loads, events.splitlines()))

    # This fixture runs the actual native command, then deliberately withholds
    # only the reply, so a subsequent independent read can establish its fate.
    wrapper = work / "withhold-ack"
    native_ack = work / "native-ack"
    wrapper.write_text("#!/usr/bin/env python3\nimport pathlib, subprocess, sys, time\n"
                       f"r = subprocess.run([{str(binary)!r}, *sys.argv[1:]], stdout=subprocess.PIPE)\n"
                       f"if r.returncode == 0: pathlib.Path({str(native_ack)!r}).write_bytes(r.stdout)\n"
                       "time.sleep(20)\nsys.exit(r.returncode)\n", encoding="utf-8")
    wrapper.chmod(0o700)
    late = b'<urn:late> <urn:p> "committed before the missing reply" .\n'
    with AuthorizationAudit(work / "late.jsonl", version=2) as audit, serving(
            wrapper, db, True, dataset=True, auth_policy=policy, auth_audit=audit, timeout_ms=2000) as url:
        request(url, 503, "append_outcome_unknown", "alpha", payload=late)
        assert native_ack.read_bytes() == b"1\n"
    after_lost_ack = head_path.read_bytes()
    assert after_lost_ack != committed and late in export(names["alpha"])
    with AuthorizationAudit(work / "retry.jsonl", version=2) as audit, serving(
            binary, db, True, dataset=True, auth_policy=policy, auth_audit=audit, timeout_ms=2000) as url:
        request(url, 200, {"inserted": 0}, "alpha", payload=late)
        # Supply a complete header but an incomplete body; no worker is
        # admitted for native execution until all declared bytes arrive.
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
        try:
            conn.putrequest("POST", GRAPH_APPEND_ROUTE)
            conn.putheader("Content-Type", "application/n-triples")
            conn.putheader("Authorization", "Bearer " + tokens["alpha"])
            conn.putheader("Content-Length", "50")
            conn.endheaders(b"<")
            response = conn.getresponse()
            assert response.status == 504 and json.loads(response.read())["code"] == "timeout"
        finally:
            conn.close()
    assert head_path.read_bytes() == after_lost_ack and export(names["beta"]) == data_b
    print("Append-only credentials isolate named writes and distinguish a lost acknowledgement")


def graph_store_multipart(binary, directory):
    from importlib.util import find_spec
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http import multipart_graph

    work = (directory / "multipart-rdf").resolve()
    work.mkdir(mode=0o700)
    db = work / "dataset"
    subprocess.run([binary, "dataset-create", db], check=True, capture_output=True)
    subprocess.run([binary, "dataset-update", db, "-"], check=True, capture_output=True,
                   input=b'CREATE GRAPH <urn:multipart:a>; INSERT DATA { GRAPH <urn:multipart:b> '
                         b'{ <urn:b> <urn:p> "not part of the batch" } }')
    uri_a, uri_b = "urn:multipart:a", "urn:multipart:b"
    path = "/v1/data?graph=" + quote(uri_a, safe="")
    head = db / "HEAD"
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
    rows = {role: {"role": role, "sha256": hashlib.sha256(key.encode()).hexdigest(),
                   "principal_id": "multipart-" + role} for role, key in tokens.items()}
    config = work / "credentials.json"
    config.touch(mode=0o600)

    def policy(version, keys):
        form = []
        for key in keys:
            row = dict(rows[key])
            if version == 1:
                del row["principal_id"]
            if version >= 3:
                row["graph_iri"] = uri_a
            form.append(row)
        config.write_text(json.dumps({"version": version, "tokens": form}), encoding="ascii")
        return AuthPolicy.load(config)

    boundary = b"scope-proof-12345"
    outer = "multipart/form-data; boundary=" + boundary.decode()
    turtle = b'_:person <urn:kind> "first" ; <urn:link> <urn:one> .'
    ntriples = b'_:person <urn:kind> "second" .\n_:person <urn:link> <urn:two> .'
    label = 'form-data; name="graphs"; filename="test-metadata-only.nt"'

    def batch(parts, *, close=True):
        out = bytearray()
        for media, data in parts:
            out.extend(b"--" + boundary + b"\r\n")
            out.extend(f"Content-Disposition: {label}\r\nContent-Type: {media}\r\n\r\n".encode("ascii"))
            out.extend(data + b"\r\n")
        if close:
            out.extend(b"--" + boundary + b"--\r\n")
        return bytes(out)

    valid = batch([("text/turtle; charset=utf-8", turtle), ("application/n-triples", ntriples)])

    def send(url, status, key="write", *, method="POST", target=path, body=valid,
             media=outer, extra=None, code=None):
        headers = {"Content-Type": media, **(extra or {})}
        if key:
            headers["Authorization"] = "Bearer " + tokens[key]
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
        try:
            conn.request(method, target, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            assert response.status == status, (response.status, status, data[:200])
            if code:
                assert json.loads(data)["code"] == code, data
            if status == 204:
                assert not data
            assert b"test-metadata-only.nt" not in data
        finally:
            conn.close()

    def export(graph_name):
        return subprocess.check_output([binary, "dataset-export", db, "turtle", "--graph", graph_name,
                                        "--graph-memory-mib", "1"], timeout=10)

    before = head.read_bytes()
    protected = {name: export(name) for name in (uri_b, "DEFAULT")}
    for version, key in ((3, "read"), (4, "read"), (5, "write")):
        with AuthorizationAudit(work / f"scoped-{version}.jsonl", version=2) as log, serving(
                binary, db, version == 5, dataset=True,
                auth_policy=policy(version, (key,)), auth_audit=log) as url:
            send(url, 403, key, code="forbidden")
            send(url, 403, key, target="/v1/data", code="forbidden")
    assert head.read_bytes() == before

    audit_path = work / "authorization.jsonl"
    with AuthorizationAudit(audit_path, version=2) as audit, serving(
            binary, db, True, dataset=True, auth_policy=policy(2, ("write", "read")), auth_audit=audit) as url:
        send(url, 401, None, code="unauthenticated")
        send(url, 403, "read", code="forbidden")
        send(url, 415, method="PUT", code="content_type")
        send(url, 400, target="/v1/data?graph=", code="graph_target")
        send(url, 415, extra={"Content-Encoding": "gzip"}, code="content_type")
        send(url, 413, body=b" " * (multipart_graph.MAX_BODY + 1), code="request_too_large")
        available = find_spec("rdflib") is not None
        if not available:
            send(url, 415, code="rdf_dependency")
        else:
            send(url, 400, body=batch([("text/turtle", turtle),
                                       ("text/turtle", b"<urn:s> <urn:p>")]), code="invalid_rdf")
            send(url, 400, body=batch([("text/turtle", turtle)], close=False), code="invalid_rdf")
            send(url, 400, body=batch([("application/n-triples", b"\xff")]), code="invalid_rdf")
            long_iri = b"<urn:" + b"x" * 2500 + b"> <urn:p> <urn:o> ."
            send(url, 400, body=batch([("application/n-triples", long_iri)]), code="invalid_rdf")
            send(url, 415, body=batch([("multipart/form-data; boundary=inner", b"nested")]), code="content_type")
            send(url, 413, body=batch([("text/turtle", turtle)] * (multipart_graph.MAX_PARTS + 1)),
                 code="request_too_large")
            send(url, 413, body=batch([("text/turtle; charset=" + "x" * multipart_graph.MAX_HEADER, turtle)]),
                 code="request_too_large")
            clauses = b'<urn:r> <urn:p> ' + b','.join([b'[]'] * (multipart_graph.MAX_TRIPLES + 1)) + b'.'
            send(url, 413, body=batch([("text/turtle", clauses)]), code="request_too_large")
            assert head.read_bytes() == before and export(uri_a) == b""
            wal = set(db.glob("delta-*.txn"))
            send(url, 204)
            assert head.read_bytes() != before
            assert len(set(db.glob("delta-*.txn")) - wal) == 1

    if not available:
        assert head.read_bytes() == before and export(uri_a) == b""
        print("Multipart Graph Store requires the optional RDF parser")
        return

    from rdflib import Graph, BNode, Literal, URIRef
    reopened = Graph().parse(data=export(uri_a), format="turtle")
    first, = reopened.subjects(URIRef("urn:kind"), Literal("first"))
    second, = reopened.subjects(URIRef("urn:kind"), Literal("second"))
    assert isinstance(first, BNode) and isinstance(second, BNode) and first != second
    assert len(reopened) == 4
    assert (first, URIRef("urn:link"), URIRef("urn:one")) in reopened
    assert (second, URIRef("urn:link"), URIRef("urn:two")) in reopened
    assert {name: export(name) for name in protected} == protected
    assert b"test-metadata-only.nt" not in audit_path.read_bytes()
    done = head.read_bytes()
    run = subprocess.run
    observed = []

    def slow_normalizer(args, **kwargs):
        if (len(args) > 3 and isinstance(args[3], str)
                and "from triplebit_http.multipart_graph import main" in args[3]):
            observed.append(kwargs["timeout"])
            # The fake does not access any data. It proves that the real
            # process timeout stops a stuck parser before update dispatch.
            return run([sys.executable, "-I", "-c", "import time; time.sleep(10)"], **kwargs)
        return run(args, **kwargs)

    with serving(binary, db, True, dataset=True, auth_policy=policy(1, ("write",)), timeout_ms=1000) as url:
        with patch("triplebit_http.server.subprocess.run", side_effect=slow_normalizer):
            send(url, 504, code="timeout")
    assert len(observed) == 1 and 0 < observed[0] <= 1 and head.read_bytes() == done

    # A valid legacy writer still uses the existing write gate. A body that
    # never finishes cannot reach normalization or the transaction.
    with serving(binary, db, True, dataset=True, auth_policy=policy(1, ("write",)), timeout_ms=300) as url:
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
        try:
            conn.putrequest("POST", path)
            conn.putheader("Authorization", "Bearer " + tokens["write"])
            conn.putheader("Content-Type", outer)
            conn.putheader("Content-Length", str(len(valid)))
            conn.endheaders(valid[:25])
            response = conn.getresponse()
            assert response.status == 504 and json.loads(response.read())["code"] == "timeout"
        finally:
            conn.close()
    assert head.read_bytes() == done
    # The legacy write token and default-graph selector still work normally.
    with serving(binary, db, True, dataset=True, auth_policy=policy(1, ("write",))) as url:
        send(url, 204, target="/v1/data?default",
             body=batch([("application/n-triples", b'<urn:default:extra> <urn:p> <urn:o> .')]))
    assert export("DEFAULT") == b"<urn:default:extra> <urn:p> <urn:o> .\n"
    assert export(uri_b) == protected[uri_b]
    # This uses the same bounded worker and admission policy as existing DATA writes.
    with serving(binary, db, True, dataset=True, auth_policy=policy(2, ("write", "read")),
                 dataset_bounded_data_writes=True) as url:
        send(url, 204, body=batch([("text/turtle", b'<urn:bounded:extra> <urn:p> <urn:o> .')]))
    assert b"<urn:bounded:extra> <urn:p> <urn:o> ." in export(uri_a)
    assert export(uri_b) == protected[uri_b]
    print("Multipart Graph Store atomically merges bounded documents and preserves graph and blank-node scope")


def process_peak_rss_test():
    from triplebit_http import __file__ as module_file
    from triplebit_http.metrics import process_peak_rss_bytes
    from types import SimpleNamespace
    with patch("triplebit_http.metrics.sys.platform","linux"), patch(
            "builtins.open",return_value=StringIO("Name: test\nVmHWM:\t 1234 kB\nVmRSS: 1000 kB\n")):
        assert process_peak_rss_bytes()==(1234*1024,True)
    for bad in ("VmHWM: invalid kB","VmHWM: 3 MB","VmHWM: 0 kB","VmRSS: 1000 kB"):
        with patch("triplebit_http.metrics.sys.platform","linux"), patch(
                "builtins.open",return_value=StringIO(bad)), patch(
                "triplebit_http.metrics.resource.getrusage",return_value=SimpleNamespace(ru_maxrss=456)):
            assert process_peak_rss_bytes()==(456*1024,False)
    with patch("triplebit_http.metrics.sys.platform","linux"), patch(
            "builtins.open",side_effect=OSError("procfs not available")), patch(
            "triplebit_http.metrics.resource.getrusage",return_value=SimpleNamespace(ru_maxrss=456)):
        assert process_peak_rss_bytes()==(456*1024,False)
    with patch("triplebit_http.metrics.sys.platform","darwin"), patch(
            "builtins.open",side_effect=AssertionError("Do not read procfs on macOS")), patch(
            "triplebit_http.metrics.resource.getrusage",return_value=SimpleNamespace(ru_maxrss=456)):
        assert process_peak_rss_bytes()==(456,False)
    if sys.platform.startswith("linux") and Path("/proc/self/status").is_file():
        # The child exec must not report the artificially large parent RSS.
        child = r"""
from triplebit_http.metrics import process_peak_rss_bytes
import resource
def hwm():
    with open("/proc/self/status") as status:
        return next(int(line.split()[1])*1024 for line in status if line.startswith("VmHWM:"))
before=hwm()
value,observed=process_peak_rss_bytes()
after=hwm()
assert observed and before<=value<=after, (before,value,after)
print(value,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024)
"""
        parent = bytearray(96*1024*1024)
        for i in range(0,len(parent),4096):parent[i]=1
        child_env={**os.environ,"PYTHONPATH":str(Path(module_file).resolve().parents[1])}
        result=subprocess.check_output([sys.executable,"-c",child],env=child_env,start_new_session=True,timeout=30)
        observed,legacy=map(int,result.split())
        assert observed<96*1024*1024,(observed,legacy)
        print("Exec-local Linux peak RSS and legacy high water bytes:",observed,legacy)
    print("Self RSS peak procfs and platform fallback behavior passed")


def metrics_test(binary, directory):
    from triplebit_http import Client
    db = directory / "metrics.tb"
    payload = "".join(f'<urn:{i}> <urn:p> "value-{20000-i:05}" .\n' for i in range(20000))
    subprocess.run([binary, "build", "-", db], input=payload.encode(), check=True)
    with serving(binary, db, True) as url:
        client = Client(url)
        rows = client.query("SELECT ?s ?v { ?s <urn:p> ?v } ORDER BY ?v").rows
        assert len(rows) == 20000 and rows[0][0] == "<urn:19999>"
        client.update("INSERT DATA { <urn:new> <urn:p> 1 }")
        expect_error(lambda: client.query("SELECT {"), 400, "invalid_sparql")

        def metrics():
            with urlopen(url + "/v1/metrics") as result:
                return {name: float(value) for line in result.read().decode().splitlines()
                        if not line.startswith("#") for name, value in [line.split()]}

        # The endpoint records completed requests in the handler finally
        # block, after response bytes can already be visible. A metrics
        # scrape does not increment these counters. Wait for that terminal
        # observation, not another data operation, and retain exact totals.
        deadline = time.monotonic() + 5
        values = metrics()
        while values["triplebit_requests_total"] < 3:
            assert time.monotonic() < deadline, values
            time.sleep(0.01)
            values = metrics()
        assert values["triplebit_requests_total"] == values["triplebit_request_duration_seconds_count"] == 3
        assert values["triplebit_errors_total"] == 1 and values["triplebit_request_duration_seconds_sum"] > 0
        assert values["triplebit_query_spill_bytes_total"] > 0 and values["triplebit_query_workspace_peak_bytes"] > 0
        assert values["triplebit_wal_bytes"] > 0 and values["triplebit_wal_segments"] == 1
        assert values["triplebit_managed_wal_maintenance_active"] == 0
        assert values["triplebit_managed_wal_maintenance_duration_seconds_count"] == 0
        for operation in ("read", "update"):
            measured = values[f'triplebit_protocol_worker_duration_seconds_count{{operation="{operation}"}}']
            assert values[f'triplebit_protocol_worker_wal_overlap_duration_seconds_count'
                          f'{{operation="{operation}",maintenance_overlap="false"}}'] == measured
            assert values[f'triplebit_protocol_worker_wal_overlap_duration_seconds_count'
                          f'{{operation="{operation}",maintenance_overlap="true"}}'] == 0
        assert values["triplebit_process_peak_rss_bytes"] > 0 and values["triplebit_child_peak_rss_bytes"] > 0
        assert values["triplebit_process_peak_rss_procfs_observed"] in (0,1)
        if sys.platform.startswith("linux") and Path("/proc/self/status").is_file():
            assert values["triplebit_process_peak_rss_procfs_observed"] == 1
        subprocess.run([binary, "checkpoint", db], check=True)
        assert metrics()["triplebit_wal_segments"] == 0
    print("Service latency, request/error, workspace/RSS, spill and WAL metrics passed")


def protocol_worker_stage_metrics(binary, directory):
    from triplebit_http import Client
    from triplebit_http.server import Endpoint

    db = directory / "stage-dataset"
    subprocess.run([binary, "dataset-create", db], check=True, timeout=15)
    writer_entered, reads_queued, release = Event(), Event(), Event()

    class HeldEndpoint(Endpoint):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            submit = self._engines.submit
            reads = 0
            observe_lock = Lock()

            def observe(func, *params):
                nonlocal reads
                job = submit(func, *params)
                if func == self._dispatch and not params[0]:
                    # Both read requests are now admitted to the real executor.
                    with observe_lock:
                        reads += 1
                        if reads == 2:
                            reads_queued.set()
                return job

            self._engines.submit = observe

        def _execute(self, update, body, output, control):
            if update and body.startswith(b"# staged-test"):
                writer_entered.set()
                assert release.wait(8), "test writer was never released"
            return super()._execute(update, body, output, control)

    def scrape(url):
        with urlopen(url + "/v1/metrics", timeout=4) as response:
            raw = response.read().decode("ascii")
        assert all(secret not in raw for secret in ("queue-sensitive", "urn:phase-secret", "stage-dataset"))
        return {sample: float(value) for line in raw.splitlines()
                if not line.startswith("#") for sample, value in [line.split()]}

    def samples(stats, stage, sample, operation):
        return stats[f'triplebit_protocol_worker_{stage}_seconds_{sample}{{operation="{operation}"}}']

    with serving(binary, db, True, HeldEndpoint, dataset=True, workers=1, queue_size=2) as url:
        client = Client(url)
        with ThreadPoolExecutor(max_workers=3) as callers:
            writer = callers.submit(client.update, "# staged-test\nINSERT DATA { <urn:phase-secret> <urn:p> <urn:o> }")
            try:
                assert writer_entered.wait(4), "managed writer did not start"
                reader = callers.submit(client.query, "ASK { <urn:phase-secret> <urn:p> <urn:o> }",
                                        query_id="queue-sensitive")
                cancelled = callers.submit(client.query, "ASK {}", query_id="queue-sensitive-cancelled")
                assert reads_queued.wait(4), "reads did not enter the worker queue"
                assert {row.state for row in client.list_queries()} == {"queued"}
                expect_error(lambda: client.query("ASK {}"), 503, "busy")
                client.cancel("queue-sensitive-cancelled")
                before = scrape(url)
                for operation in ("read", "update"):
                    for stage in ("queue", "duration"):
                        assert samples(before, stage, "count", operation) == 0
                # Hold both intervals open long enough to land outside the
                # 25 ms bucket regardless of the relative start ordering.
                time.sleep(0.08)
            finally:
                release.set()
            writer.result(timeout=8)
            assert reader.result(timeout=8) is True
            expect_error(lambda: cancelled.result(timeout=8), 409, "query_cancelled")
        stats = scrape(url)
        for operation in ("read", "update"):
            for stage in ("queue", "duration"):
                assert samples(stats, stage, "count", operation) == 1
                assert samples(stats, stage, "sum", operation) >= 0
                prefix = f"triplebit_protocol_worker_{stage}_seconds_bucket"
                buckets = [v for k, v in stats.items() if k.startswith(f'{prefix}{{operation="{operation}",')]
                assert buckets == sorted(buckets) and buckets[-1] == 1
        assert samples(stats, "queue", "sum", "read") >= 0.05
        assert samples(stats, "duration", "sum", "update") >= 0.05
        assert stats['triplebit_protocol_worker_queue_seconds_bucket{operation="read",le="0.025"}'] == 0
        assert stats['triplebit_protocol_worker_duration_seconds_bucket{operation="update",le="0.025"}'] == 0
        # Native parse failure counts as a worker call, but not a write.
        expect_error(lambda: client.query("SELECT {"), 400, "invalid_sparql")
        after = scrape(url)
        for stage in ("queue", "duration"):
            assert samples(after, stage, "count", "read") == 2
            assert samples(after, stage, "count", "update") == 1
        assert stats["triplebit_rejected_connections_total"] == 1
    print("Protocol-worker queue and duration histograms separate staged read and update service time")


def recorded_write_preflight_deadline(binary, directory):
    from triplebit_http import Client

    base = directory / "recorded-write-preflight-deadline"
    subprocess.run([binary, "dataset-create", base], check=True, timeout=10)
    options = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True)
    requests = [(base / "READERS", "a" * 32, "urn:reader"),
                (base, "b" * 32, "urn:publication")]
    initial = (base / "HEAD").read_bytes()
    with serving(binary, base, True, timeout_ms=180, **options) as url:
        client = Client(url, timeout=3)
        for gate, rid, term in requests:
            query = f"INSERT DATA {{ <{term}> <urn:recorded> <urn:once> }}"
            fd = os.open(gate, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                expect_error(lambda: client.update_recorded(query, request_id=rid),
                             504, "write_admission_timeout")
                assert (base / "HEAD").read_bytes() == initial
            finally:
                os.close(fd)
            assert client.write_receipt(rid) is None

    # An identical retry can commit once after either refusal. A replay also
    # succeeds while the writer gate is occupied, without admitting a new write.
    with serving(binary, base, True, timeout_ms=2000, **options) as url:
        client = Client(url, timeout=4)
        for _, rid, term in requests:
            query = f"INSERT DATA {{ <{term}> <urn:recorded> <urn:once> }}"
            client.update_recorded(query, request_id=rid)
            receipt = client.write_receipt(rid)
            assert receipt is not None
            committed = (base / "HEAD").read_bytes()
            with (base / "HTTP-WRITER").open("rb") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                client.update_recorded(query, request_id=rid)
                expect_error(lambda: client.update_recorded(query + " ", request_id=rid),
                             409, "write_request_mismatch")
            assert client.write_receipt(rid) == receipt and (base / "HEAD").read_bytes() == committed

    image = subprocess.check_output([binary, "dataset-export", base, "nquads"], text=True)
    assert sorted(image.splitlines()) == [
        "<urn:publication> <urn:recorded> <urn:once> .", "<urn:reader> <urn:recorded> <urn:once> .",
    ]
    print("Recorded writes bound both preflight locks and preserve gate-free exact replay")


def receipt_status_read_deadline(binary, directory):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy

    base = directory / "receipt-status-read-deadline"
    subprocess.run([binary, "dataset-create", base], check=True, timeout=10)
    rid, missing = "c" * 32, "d" * 32
    token = secrets.token_urlsafe(32)
    auth = directory / "receipt-status-deadline-auth.json"
    auth.write_text(json.dumps({"version": 1, "tokens": [
        {"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()},
    ]}))
    auth.chmod(0o600)
    options = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   auth_policy=AuthPolicy.load(auth))
    with serving(binary, base, True, timeout_ms=2000, **options) as url:
        client = Client(url, token=token, timeout=4)
        client.update_recorded("INSERT DATA { <urn:receipt> <urn:p> <urn:once> }", request_id=rid)
        receipt, usage = client.write_receipt(rid), client.write_receipt_usage()
        assert receipt is not None and usage.used == 1
    before = (base / "HEAD").read_bytes()

    with serving(binary, base, True, timeout_ms=180, **options) as url:
        client = Client(url, token=token, timeout=3)
        for gate in (base / "READERS", base):
            fd = os.open(gate, os.O_RDONLY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                expect_error(lambda: client.write_receipt(rid), 504, "timeout")
                expect_error(lambda: client.write_receipt(missing), 504, "timeout")
                expect_error(client.write_receipt_usage, 504, "timeout")
                assert (base / "HEAD").read_bytes() == before
            finally:
                os.close(fd)
            assert client.write_receipt(rid) == receipt
            assert client.write_receipt(missing) is None
            assert client.write_receipt_usage() == usage
    print("Receipt status and usage deadlines distinguish contention from an absent receipt")


def receipt_cache_read_http(binary, directory):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    db = directory / "receipt-cache-read"
    def cli(*args, input=None):
        return subprocess.check_output([binary, *args], input=input, timeout=20)
    cli("dataset-create", db)
    cli("dataset-update", db, "-", input=b"CREATE GRAPH <urn:hot>; INSERT DATA { <urn:s> <urn:p> <urn:a> }")
    before = set(db.glob("delta-*.txn"))
    cli("dataset-update", db, "-", input=b"INSERT DATA { GRAPH <urn:hot> { <urn:s> <urn:p> <urn:a> } }")
    wal, = set(db.glob("delta-*.txn")) - before
    config = directory / "receipt-cache-auth.json"
    token = secrets.token_urlsafe(32)
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()}]}))
    config.chmod(0o600)
    options = dict(dataset=True, dataset_disk_reads=True, dataset_coordinate_writes=True,
        dataset_write_receipts=True, dataset_scope_named_reads=True, dataset_reuse_named_reads=True,
        dataset_scope_default_reads=True, dataset_reuse_default_reads=True,
        workers=1, auth_policy=AuthPolicy.load(config), timeout_ms=5000)
    with serving(binary, db, True, **options) as url:
        client = Client(url, token=token)
        rid = "e" * 32
        client.update_recorded("INSERT DATA { <urn:s> <urn:p> <urn:a> }", request_id=rid)
        receipt = client.write_receipt(rid)
        usage = client.write_receipt_usage()
        assert receipt is not None and usage.used == 1
        default = "SELECT ?o { <urn:s> <urn:p> ?o }"
        named = "SELECT ?o { GRAPH <urn:hot> { <urn:s> <urn:p> ?o } }"
        for query in (default, named):
            assert client.query(query).rows == (("<urn:a>",),)
            assert client.write_receipt(rid) == receipt
            assert client.query(query).rows == (("<urn:a>",),)
            assert client.write_receipt_usage() == usage
            assert client.query(query).rows == (("<urn:a>",),)
            assert client.write_receipt("f" * 32) is None
            assert client.query(query).rows == (("<urn:a>",),)
        # Receipt polling must not hide a missing component in the cached graph.
        held = wal.with_suffix(".held")
        wal.rename(held)
        try:
            assert client.write_receipt(rid) == receipt
            expect_error(lambda: client.query(named), 500, "engine_error")
        finally:
            held.rename(wal)
        assert client.query(named).rows == (("<urn:a>",),)
        assert client.write_receipt_usage() == usage
        cli("dataset-update", db, "-", input=b"DELETE DATA { GRAPH <urn:hot> { <urn:s> <urn:p> <urn:a> } }; INSERT DATA { GRAPH <urn:hot> { <urn:s> <urn:p> <urn:b> } }")
        assert client.write_receipt(rid) == receipt
        assert client.query(named).rows == (("<urn:b>",),)
        client.update_recorded("INSERT DATA { GRAPH <urn:hot> { <urn:s> <urn:p> <urn:c> } }", request_id="d" * 32)
        assert client.query(named).rows == (("<urn:b>",), ("<urn:c>",))
        assert client.write_receipt_usage().used == 2
    print("Receipt polling interleaves safely with scoped cache, corruption checks and writes")


def recorded_managed_http_write(binary, directory):
    from triplebit_http.auth import AuthPolicy
    from socket import create_connection
    base = directory / "receipts"
    subprocess.run([binary, "dataset-create", base], check=True, timeout=15)
    config = directory / "receipts-auth.json"
    tokens = {role: secrets.token_urlsafe(32) for role in ("write", "read", "operator")}
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(value.encode()).hexdigest()}
        for role, value in tokens.items()]}))
    config.chmod(0o600)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   auth_policy=AuthPolicy.load(config), timeout_ms=5000)
    rid = "9" * 32
    capacity_route = "/v1/write-receipts"
    route = capacity_route + "/" + rid
    data = b"INSERT DATA { _:new <urn:received> <urn:once> }"

    def call(url, method, path, body=None, *, role="write", key=None):
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
        headers = {} if role is None else {"Authorization": "Bearer " + tokens[role]}
        if body is not None:
            headers["Content-Type"] = "application/sparql-update"
        if key is not None:
            headers["X-TripleBit-Write-ID"] = key
        try:
            conn.request(method, path, body=body, headers=headers)
            reply = conn.getresponse()
            payload = reply.read()
            return reply.status, reply.getheader("Cache-Control"), json.loads(payload) if payload else None
        finally:
            conn.close()

    def cli_capacity():
        return json.loads(subprocess.check_output([binary, "dataset-write-receipts", base], timeout=10))

    anonymous = dict(profile)
    anonymous.pop("auth_policy")
    with serving(binary, base, True, **anonymous) as local:
        r = call(local, "GET", route, role=None)
        assert r[:2] == (404, "no-store") and r[2]["code"] == "receipt_not_observed"
        assert call(local, "GET", capacity_route, role=None)[:2] == (404, "no-store")
    with serving(binary, base, True, dataset=True, auth_policy=profile["auth_policy"]) as disabled:
        r = call(disabled, "POST", "/v1/sparql", data, key=rid)
        assert r[0] == 400 and r[2]["code"] == "write_receipts_disabled"
        assert call(disabled, "GET", capacity_route)[:2] == (404, "no-store")
    with serving(binary, base, True, **profile) as left, serving(binary, base, True, **profile) as right:
        assert call(right, "GET", capacity_route, role=None)[:2] == (401, "no-store")
        assert call(right, "GET", capacity_route, role="read")[:2] == (403, "no-store")
        assert call(right, "POST", capacity_route)[:2] == (404, "no-store")
        assert call(right, "HEAD", capacity_route)[:2] == (404, "no-store")
        for bad in ("?", "?scope=all"):
            invalid = call(right, "GET", capacity_route + bad)
            assert invalid[:2] == (400, "no-store") and invalid[2]["code"] == "receipt_usage_request"
        assert call(right, "GET", capacity_route, b"unexpected body")[:2] == (400, "no-store")
        empty = cli_capacity()
        assert (empty["used"], empty["limit"], empty["remaining"]) == (0, 1024, 1024)
        assert call(right, "GET", capacity_route) == (200, "no-store", empty)
        assert call(right, "GET", route, role=None)[:2] == (401, "no-store")
        assert call(right, "GET", route, role="read")[:2] == (403, "no-store")
        assert call(right, "GET", route)[2]["code"] == "receipt_not_observed"
        # Use a loopback-only synthetic request. Hold admission before HEAD
        # opens, wait for native coordination ownership, then drop the reply.
        port = urlsplit(left).port
        with (base / "WRITERS").open("rb") as hold:
            fcntl.flock(hold, fcntl.LOCK_EX)
            sock = create_connection(("127.0.0.1", port), timeout=4)
            try:
                head = (f"POST /v1/sparql HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                        f"Authorization: Bearer {tokens['write']}\r\n"
                        f"Content-Type: application/sparql-update\r\nContent-Length: {len(data)}\r\n"
                        f"X-TripleBit-Write-ID: {rid}\r\n\r\n")
                sock.sendall(head.encode() + data)
                gate = base / "HTTP-WRITER"
                deadline = time.monotonic() + 3
                while True:
                    try:
                        with gate.open("rb") as observe:
                            fcntl.flock(observe, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    except BlockingIOError:
                        break
                    except FileNotFoundError:
                        pass
                    assert time.monotonic() < deadline, "native update never reached admission"
                    time.sleep(.01)
                status, cache, body = call(right, "GET", route)
                assert (status, cache, body["code"]) == (404, "no-store", "receipt_not_observed")
            finally:
                sock.close()
                fcntl.flock(hold, fcntl.LOCK_UN)
        deadline = time.monotonic() + 4
        while True:
            status, cache, body = call(right, "GET", route)
            if status == 200:
                assert cache == "no-store" and body["status"] == "committed" and body["inserted"] == 1
                break
            assert status == 404 and cache == "no-store" and time.monotonic() < deadline
            time.sleep(.01)
        catalog = (base / "HEAD").read_bytes()
        assert call(right, "POST", "/v1/sparql", data, key=rid) == (204, "no-store", None)
        mismatch = call(right, "POST", "/v1/sparql", data + b" ", key=rid)
        assert mismatch[0] == 409 and mismatch[2]["code"] == "write_request_mismatch"
        booked = cli_capacity()
        assert booked["used"] == 1 and booked["version"] == body["committed_version"]
        assert call(left, "GET", capacity_route) == call(right, "GET", capacity_route) == (200, "no-store", booked)
        assert (base / "HEAD").read_bytes() == catalog
    with serving(binary, base, True, **profile) as reopened:
        assert call(reopened, "GET", route)[2] == body
        assert call(reopened, "GET", capacity_route) == (200, "no-store", booked)
        exact = subprocess.check_output([binary, "dataset-export", base, "nquads"], text=True, timeout=10)
        assert len(exact.splitlines()) == 1 and "<urn:received> <urn:once>" in exact
        with redirect_stderr(StringIO()):
            for i in range(1023):
                fill = call(reopened, "POST", "/v1/sparql", b"PREFIX ex: <urn:example:> # no operations",
                            key=f"{i:032x}")
                assert fill == (204, "no-store", None), (i, fill)
        full = (base / "HEAD").read_bytes()
        usage = cli_capacity()
        assert call(reopened, "GET", capacity_route) == (200, "no-store", usage)
        assert (usage["used"], usage["limit"], usage["remaining"]) == (1024, 1024, 0)
        def capacity_metrics():
            req = Request(reopened + "/v1/metrics", headers={"Authorization":"Bearer "+tokens["operator"]})
            with urlopen(req,timeout=6) as response:
                assert response.headers.get("Cache-Control")=="no-store"
                return {k:int(v) for line in response.read().decode("ascii").splitlines()
                        if line.startswith("triplebit_recorded_receipt_") for k,v in [line.split()]}
        assert capacity_metrics() == {
            "triplebit_recorded_receipt_capacity_enabled":1,"triplebit_recorded_receipt_capacity_observed":1,
            "triplebit_recorded_receipt_used":1024,"triplebit_recorded_receipt_limit":1024,
            "triplebit_recorded_receipt_remaining":0,"triplebit_recorded_receipt_capacity_exhausted":1}

        assert call(reopened, "POST", "/v1/sparql", data, key=rid) == (204, "no-store", None)
        assert call(reopened, "POST", "/v1/sparql", data + b" ", key=rid)[2]["code"] == "write_request_mismatch"
        fresh = "f" * 32
        rejected = call(reopened, "POST", "/v1/sparql", b"INSERT DATA { <urn:unexpected> <urn:p> <urn:o> }",
                        key=fresh)
        assert rejected[:2] == (507, "no-store") and rejected[2]["code"] == "write_receipt_capacity"
        assert call(reopened, "GET", "/v1/write-receipts/" + fresh)[2]["code"] == "receipt_not_observed"
        # A fresh recorded request is rejected at the full pinned catalog
        # before parsing/applying SPARQL. Existing ID replay still wins.
        unparsed = call(reopened, "POST", "/v1/sparql", b"INSERT DATA {", key=fresh)
        assert unparsed[:2] == (507, "no-store") and unparsed[2]["code"] == "write_receipt_capacity"
        assert call(reopened, "GET", "/v1/write-receipts/" + fresh)[2]["code"] == "receipt_not_observed"
        assert (base / "HEAD").read_bytes() == full
        subprocess.check_output([binary,"dataset-write-receipt-limit",base,"4096"],timeout=10)
        assert call(reopened,"POST","/v1/sparql",b"PREFIX ex: <urn:example:> # no operations",key=fresh)==(204,"no-store",None)
        subprocess.check_output([binary,"dataset-write-receipt-limit",base,"1024"],timeout=10)
        time.sleep(1.05)
        assert capacity_metrics() == {
            "triplebit_recorded_receipt_capacity_enabled":1,"triplebit_recorded_receipt_capacity_observed":1,
            "triplebit_recorded_receipt_used":1025,"triplebit_recorded_receipt_limit":1024,
            "triplebit_recorded_receipt_remaining":0,"triplebit_recorded_receipt_capacity_exhausted":1}

    assert subprocess.check_output([binary, "dataset-export", base, "nquads"], text=True, timeout=10) == exact
    print("HTTP write receipts: lost reply, exact reopen, write authorization, no-store, replay and full capacity verified")


def fenced_recorded_http_write(binary, directory):
    from triplebit_http import Client, ServiceError
    from triplebit_http.auth import AuthPolicy

    base, archive, restored = (directory / name for name in ("fence-live", "fence-old", "fence-restore"))

    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=15)

    cli("dataset-create", base)
    cli("dataset-backup", base, archive)
    roles = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
    config = directory / "fence-auth.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in roles.items()]}))
    config.chmod(0o600)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   auth_policy=AuthPolicy.load(config), timeout_ms=5000)

    def raw(url, payload, headers=(), route="/v1/recorded-sparql"):
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
        try:
            conn.putrequest("POST", route)
            conn.putheader("Content-Type", "application/sparql-update")
            conn.putheader("Content-Length", str(len(payload)))
            for key, value in headers:
                conn.putheader(key, value)
            conn.endheaders(payload)
            reply = conn.getresponse()
            body = reply.read()
            return reply.status, json.loads(body) if body else None
        finally:
            conn.close()

    rid, absent, fresh = "1" * 32, "2" * 32, "3" * 32
    data = "INSERT DATA { <urn:fenced> <urn:shipped> <urn:already> }"
    other = "INSERT DATA { <urn:fenced> <urn:shipped> <urn:fresh> }"
    with serving(binary, base, True, **profile) as url:
        writer = Client(url, token=roles["write"])
        version = writer.write_receipt_usage().version
        auth = ("Authorization", "Bearer " + roles["write"])
        ver = ("X-TripleBit-Write-Expect-Version", version)
        key = ("X-TripleBit-Write-ID", rid)
        for headers, route, code in (
            ((auth, key), "/v1/recorded-sparql", "write_catalog_version"),
            ((auth, ver), "/v1/recorded-sparql", "write_request_id"),
            ((auth, ver, ver, key), "/v1/recorded-sparql", "write_catalog_version"),
            ((auth, ("X-TripleBit-Write-Expect-Version", "invalid"), key), "/v1/recorded-sparql", "write_catalog_version"),
            ((auth, ver, key), "/v1/sparql", "fenced_write_target"),
            ((auth, ver, key), "/v1/recorded-sparql?", "fenced_write_target"),
        ):
            status, error = raw(url, data.encode(), headers, route)
            assert (status, error["code"]) == (400, code), error
        assert raw(url, data.encode(), (ver, key))[0] == 401
        assert raw(url, data.encode(), (("Authorization", "Bearer " + roles["read"]), ver, key))[0] == 403
        assert writer.write_receipt_usage().version == version
        writer.update_recorded_at(data, request_id=rid, expected_version=version)
        current = writer.write_receipt_usage().version
        assert current != version
        assert writer.write_receipt(rid).committed_version == current
        writer.update_recorded_at(data, request_id=rid, expected_version=version)
        expect_error(lambda: writer.update_recorded_at(other, request_id=rid, expected_version=version),
                     409, "write_request_mismatch")
        expect_error(lambda: writer.update_recorded_at(other, request_id=absent, expected_version=version),
                     409, "stale_write_catalog")
        assert writer.write_receipt_usage().version == current
        assert writer.write_receipt(absent) is None

        # Publish a new catalog after the HTTP request entered the native
        # coordinator, but before it opens a transaction. The initial lookup
        # alone must not authorize a write against the newly published HEAD.
        with ThreadPoolExecutor(max_workers=1) as pool:
            with (base / "WRITERS").open("rb") as hold:
                fcntl.flock(hold, fcntl.LOCK_EX)
                future = pool.submit(raw, url, other.encode(), (
                    auth, ("X-TripleBit-Write-Expect-Version", current), ("X-TripleBit-Write-ID", absent)))
                deadline = time.monotonic() + 3
                gate = base / "HTTP-WRITER"
                while True:
                    try:
                        with gate.open("rb") as observe:
                            fcntl.flock(observe, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    except BlockingIOError:
                        break
                    assert time.monotonic() < deadline, "write did not reach native coordination"
                    time.sleep(.01)
                changed = json.loads(cli("dataset-write-receipt-limit", base, "4096"))
                assert changed["version"] != current and changed["used"] == 1
                fcntl.flock(hold, fcntl.LOCK_UN)
            status, error = future.result(timeout=8)
        assert (status, error["code"], error["write_outcome"]) == (409, "stale_write_catalog", "not_committed")
        assert writer.write_receipt_usage().version == changed["version"]
        assert writer.write_receipt(absent) is None
        assert b"<urn:fresh>" not in cli("dataset-export", base, "nquads")

    cli("dataset-restore", archive, restored)
    with serving(binary, restored, False, dataset=True) as disabled:
        status, error = raw(disabled, data.encode(), (ver, key))
        assert (status, error["code"]) == (404, "not_found")
    with serving(binary, restored, True, **profile) as url:
        writer = Client(url, token=roles["write"])
        recovered = writer.write_receipt_usage().version
        assert recovered not in (version, current)
        try:
            writer.update_recorded_at(data, request_id=rid, expected_version=version)
        except ServiceError as error:
            assert (error.status, error.code, error.write_outcome) == (409, "stale_write_catalog", "not_committed")
        else:
            raise AssertionError("old request rewrote a restored dataset")
        assert writer.write_receipt(rid) is None
        assert writer.write_receipt_usage().version == recovered
        assert not cli("dataset-export", restored, "nquads").strip()
        writer.update_recorded_at(other, request_id=fresh, expected_version=recovered)
        assert b"<urn:fenced> <urn:shipped> <urn:fresh> ." in cli("dataset-export", restored, "nquads")
        assert writer.write_receipt_usage().used == 1


def persisted_recorded_write_policy(binary, directory):
    from triplebit_http import Client, ServiceError
    from triplebit_http.auth import AuthPolicy
    token = secrets.token_urlsafe(32)
    config = directory / "fenced-policy-auth.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()}]}))
    config.chmod(0o600)
    live = directory / "fenced-policy"
    archive = directory / "fenced-policy-backup"
    restored = directory / "fenced-policy-restored"
    legacy = directory / "legacy-policy-backup"
    old_restored = directory / "legacy-policy-restored"
    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=20)
    def policy(path):
        return json.loads(cli("dataset-write-receipt-policy", path))
    def enable(path, version):
        return json.loads(cli("dataset-write-receipt-policy", path, "--require-fenced", "--expect-version", version))
    def snapshot(path):
        return (path / "HEAD").read_bytes(), cli("dataset-export", path, "nquads")
    cli("dataset-create", live)
    assert not policy(live)["require_fenced_receipts"]
    cli("dataset-backup", live, legacy)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   dataset_bounded_data_writes=True, timeout_ms=5000, auth_policy=AuthPolicy.load(config))
    rid = "1" * 32
    unseen = "2" * 32
    data = "INSERT DATA { <urn:policy> <urn:p> <urn:retained> }"
    new = "INSERT DATA { <urn:policy> <urn:p> <urn:fresh> }"
    with serving(binary, live, True, **profile) as url:
        writer = Client(url, token=token)
        writer.update_recorded(data, request_id=rid)
        old = writer.write_receipt_usage().version
        before = snapshot(live)
        rejected = subprocess.run([binary, "dataset-write-receipt-policy", live,
                        "--require-fenced", "--expect-version", "0-0"], capture_output=True, timeout=10)
        assert rejected.returncode == 4 and not rejected.stdout and snapshot(live) == before
        # An old-style HTTP request already inside the native writer admission
        # cannot slip through a concurrent policy activation.
        with ThreadPoolExecutor(max_workers=1) as pool:
            with (live / "WRITERS").open("rb") as hold:
                fcntl.flock(hold, fcntl.LOCK_EX)
                future = pool.submit(writer.update_recorded, new, request_id=unseen)
                deadline = time.monotonic() + 3
                while True:
                    try:
                        with (live / "HTTP-WRITER").open("rb") as observe:
                            fcntl.flock(observe, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    except BlockingIOError:
                        break
                    assert time.monotonic() < deadline, "request did not reach native admission"
                    time.sleep(.01)
                state = enable(live, old)
                fcntl.flock(hold, fcntl.LOCK_UN)
            expect_error(lambda: future.result(timeout=8), 409, "fenced_receipts_required")
        assert state["require_fenced_receipts"] is True
        current = state["receipt_usage"]["version"]
        assert current != old and state["receipt_usage"]["used"] == 1
        after = snapshot(live)
        assert after[1] == before[1] and after[0].startswith(b"TBDSET07")
        assert enable(live, current) == state and snapshot(live) == after
        writer.update_recorded(data, request_id=rid)
        try:
            writer.update_recorded(new, request_id=unseen)
        except ServiceError as err:
            assert (err.status, err.code, err.write_outcome) == (409, "fenced_receipts_required", "not_committed")
        else:
            raise AssertionError("unfenced legacy write bypassed persisted policy")
        assert writer.write_receipt(unseen) is None and snapshot(live) == after
        writer.update_recorded_at(new, request_id=unseen, expected_version=current)
        writer.update("INSERT DATA { <urn:ordinary> <urn:p> <urn:o> }")
        assert policy(live)["require_fenced_receipts"] is True
        assert writer.write_receipt_usage().used == 2
    contents = snapshot(live)[1]
    cli("dataset-write-receipt-limit", live, "4096")
    cli("dataset-checkpoint", live, "--memory-mib", "64")
    assert policy(live)["require_fenced_receipts"] is True
    cli("dataset-backup", live, archive)
    assert (archive / "BACKUP").read_bytes().startswith(b"TBDBAK05")
    cli("dataset-backup-verify", archive)
    cli("dataset-restore", archive, restored)
    state = policy(restored)
    assert state["require_fenced_receipts"] is True
    assert state["receipt_usage"]["used"] == 2 and snapshot(restored)[1] == contents
    assert state["receipt_usage"]["limit"] == 1024  # Existing explicit restore quota semantics.
    with serving(binary, restored, True, **profile) as url:
        writer = Client(url, token=token)
        writer.update_recorded(data, request_id=rid)
        expect_error(lambda: writer.update_recorded(new, request_id="3"*32), 409, "fenced_receipts_required")
        writer.update_recorded_at("INSERT DATA { <urn:restored> <urn:p> <urn:o> }",
                                  request_id="3"*32, expected_version=state["receipt_usage"]["version"])
    cli("dataset-restore", legacy, old_restored)
    assert policy(old_restored)["require_fenced_receipts"] is False
    assert enable(old_restored, policy(old_restored)["receipt_usage"]["version"])["require_fenced_receipts"]
    # Empty protected backup must remain protected even with no receipt rows.
    empty_archive = directory / "empty-protected-backup"
    empty_restore = directory / "empty-protected-restore"
    cli("dataset-backup", old_restored, empty_archive)
    cli("dataset-restore", empty_archive, empty_restore)
    assert policy(empty_restore)["require_fenced_receipts"] is True
    assert policy(empty_restore)["receipt_usage"]["used"] == 0
    print("Persisted receipt policy survives checkpoint, quota, empty/populated backup and restore")


def receipt_archive_preflight(binary, directory):
    import shutil, struct, zlib
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    token = secrets.token_urlsafe(32)
    config = directory / "archive-preflight-auth.json"
    config.write_text(json.dumps({"version":1,"tokens":[{"role":"write","sha256":hashlib.sha256(token.encode()).hexdigest()}]}))
    config.chmod(0o600)
    live, archive, stale, legacy, alternative = (directory / name for name in
        ("archive-live", "archive-good", "archive-stale", "archive-legacy", "archive-alternative"))
    def cli(*args, code=0, data=None):
        p = subprocess.run([binary, *args], input=data, capture_output=True, timeout=30)
        assert p.returncode == code, (args, p.returncode, p.stderr)
        if code:
            assert not p.stdout
            return p.stderr
        return p.stdout
    def usage(path):
        return json.loads(cli("dataset-write-receipts", path))
    def aid(path):
        return json.loads(cli("dataset-backup-verify", path, "--with-archive-id"))["archive_id"]
    def files(path):
        return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in path.rglob("*") if p.is_file()}
    def verify(path, archive_id, version=None, code=0):
        return cli("dataset-write-receipt-archive-preflight", live, path, "--expect-version",
                   version or usage(live)["version"], "--expect-archive-id", archive_id, code=code)
    def lookup(path, archive_id, rid):
        return json.loads(cli("dataset-backup-write-receipt", path, rid, "--expect-archive-id", archive_id))
    cli("dataset-create", live)
    cli("dataset-backup", live, legacy)
    legacy_id = aid(legacy)
    assert b"protected live" in verify(legacy, legacy_id, code=1)
    cli("dataset-write-receipt-policy", live, "--require-fenced", "--expect-version", usage(live)["version"])
    assert b"protected backup" in verify(legacy, legacy_id, code=1)
    cli("dataset-backup", live, stale)
    stale_id = aid(stale)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   dataset_bounded_data_writes=True, timeout_ms=5000, auth_policy=AuthPolicy.load(config))
    rid = "a" * 32
    payload = "INSERT DATA { <urn:archive> <urn:p> <urn:o> }"
    with serving(binary, live, True, **profile) as url:
        writer = Client(url, token=token)
        writer.update_recorded_at(payload, request_id=rid, expected_version=usage(live)["version"])
    assert b"receipt count differs" in verify(stale, stale_id, code=1)
    # Discard creation response, recover the archive ID and compare full rows.
    cli("dataset-backup", live, archive)
    archive_id = aid(archive)
    version = usage(live)["version"]
    before_live, before_archive = files(live), files(archive)
    report = json.loads(verify(archive, archive_id, version))
    assert report["matched_receipts"] == 1 and report["rotation_authorized"] is False
    assert report["scope"] == "receipt_set_only" and report["verified_archive_graphs"] == 1
    row = lookup(archive, archive_id, rid)
    assert row["receipt"] == json.loads(cli("dataset-write-receipt", live, rid))
    assert row["digest"] == hashlib.sha256(b"TripleBit direct managed SPARQL update v1\x00" + payload.encode()).hexdigest()
    assert lookup(archive, archive_id, "b"*32)["receipt"]["status"] == "not_observed"
    assert files(live) == before_live and files(archive) == before_archive
    candidate = directory / "cold-stage"
    def stage(path=archive, expected_id=archive_id, expected_version=version, out=candidate, code=0):
        return cli("dataset-write-receipt-segment-stage", live, path, out, "--expect-version",
                   expected_version, "--expect-archive-id", expected_id, code=code)
    def verify_segment(seg, expected_version=version, code=0):
        return cli("dataset-write-receipt-segment-verify", live, archive, candidate,
                   "--expect-version", expected_version, "--expect-archive-id", archive_id,
                   "--expect-segment-id", seg, code=code)
    staged = json.loads(stage())
    assert staged["scope"] == "unbound_segment_candidate" and not staged["rotation_authorized"]
    assert staged["matched_receipts"] == 1 and staged["receipt_usage"] == usage(live)
    seg = staged["segment_id"]
    before_segment = files(candidate)
    assert json.loads(verify_segment(seg)) == staged
    assert files(live) == before_live and files(archive) == before_archive and files(candidate) == before_segment
    # Same count and same request identifier do not suffice: altered digest.
    damaged = directory / "archive-wrong-digest"
    shutil.copytree(archive, damaged)
    catalog = damaged / "BACKUP"
    original = catalog.read_bytes()
    digest = row["digest"].encode()
    assert original.count(digest) == 1
    changed = original[:-4].replace(digest, b"0"*64)
    catalog.write_bytes(changed + struct.pack("<I", zlib.crc32(changed)))
    assert b"receipt content differs" in verify(damaged, archive_id, code=1)
    assert b"receipt content differs" in stage(damaged, out=directory / "bad-digest-stage", code=1)
    assert not (directory / "bad-digest-stage").exists()
    # Same count and different identifier from another real protected database.
    other = directory / "archive-other-live"
    cli("dataset-restore", stale, other)
    with serving(binary, other, True, **profile) as url:
        Client(url, token=token).update_recorded_at(payload, request_id="b"*32, expected_version=usage(other)["version"])
    cli("dataset-backup", other, alternative)
    assert b"receipt content differs" in verify(alternative, aid(alternative), code=1)
    assert b"receipt content differs" in stage(alternative, aid(alternative), out=directory / "bad-id-stage", code=1)
    assert not (directory / "bad-id-stage").exists()
    # Matching receipt rows are insufficient when an archive graph is damaged.
    damaged_graph = directory / "archive-corrupt-graph"
    shutil.copytree(archive, damaged_graph)
    next(damaged_graph.glob("graph-*.tb")).write_bytes(b"truncated")
    verify(damaged_graph, archive_id, code=1)
    stage(damaged_graph, out=directory / "bad-graph-stage", code=1)
    assert not (directory / "bad-graph-stage").exists()
    # A regular graph write invalidates the old exact version, even though
    # receipt set equality can be re-established at the new version.
    cli("dataset-update", live, "-", data=b"INSERT DATA { <urn:ordinary> <urn:p> <urn:o> }")
    assert b"version is stale" in verify(archive, archive_id, version, code=4)
    assert json.loads(verify(archive, archive_id))["matched_receipts"] == 1
    assert b"version is stale" in stage(out=directory / "stale-stage", code=4)
    assert not (directory / "stale-stage").exists()
    assert b"version is stale" in verify_segment(seg, code=4)
    # Same receipt set can stage at new catalog version, with distinct digest.
    latest = usage(live)["version"]
    next_stage = json.loads(stage(expected_version=latest))
    assert next_stage["segment_id"] != seg
    verify_segment(seg, expected_version=latest, code=1)
    assert json.loads(verify_segment(next_stage["segment_id"], expected_version=latest)) == next_stage
    # Staging is not rotation: old IDs are still observed after new graph write.
    assert json.loads(cli("dataset-write-receipt", live, rid)) == row["receipt"]
    # A newly recorded write after backup invalidates even current-version proof.
    with serving(binary, live, True, **profile) as url:
        Client(url, token=token).update_recorded_at(payload, request_id="c"*32, expected_version=usage(live)["version"])
    assert b"receipt count differs" in verify(archive, archive_id, code=1)
    assert b"receipt count differs" in stage(expected_version=usage(live)["version"],
                                              out=directory / "late-stage", code=1)
    assert not (directory / "late-stage").exists()
    print("Archive receipt lookup and exact read-only preflight: lost reply, competing receipt, content, graph integrity, version")


def scoped_receipt_monitor(binary, directory):
    from triplebit_http import Client, WriteReceiptUsage
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    root = (directory / "scoped-receipt-monitor").resolve()
    root.mkdir(mode=0o700)
    base, config, logfile = (root / name for name in ("dataset", "policy.json", "audit.jsonl"))
    subprocess.run([binary, "dataset-create", base], check=True, timeout=15)
    roles = ("receipt_monitor", "read", "write", "operator")
    tokens = {role: secrets.token_urlsafe(32) for role in roles}
    entries = {role: {"role": role, "principal_id": role + "-fixture",
                      "sha256": hashlib.sha256(tokens[role].encode()).hexdigest()} for role in roles}

    def load(version, rows):
        config.write_text(json.dumps({"version": version, "tokens": rows}), encoding="utf-8")
        config.chmod(0o600)
        return AuthPolicy.load(config)

    def bad(version, rows):
        try:
            load(version, rows)
        except ValueError:
            return
        raise AssertionError("policy accepted a forbidden monitor role or duplicate verifier")

    monitor = entries["receipt_monitor"]
    bad(1, [{k: v for k, v in monitor.items() if k != "principal_id"}])
    for version in (3, 4, 5):
        bad(version, [dict(monitor, graph_iri="urn:test")])
    for role in roles[1:]:
        same = dict(entries[role], sha256=monitor["sha256"])
        bad(2, [monitor, same])
        bad(2, [same, monitor])
    policy = load(2, list(entries.values()))
    usage = "/v1/write-receipts"
    key = "e" * 32
    body = b"INSERT DATA { _:onlyonce <urn:monitor_fixture> <urn:once> }"
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True)

    def call(url, path, *, method="GET", role="receipt_monitor", body=None, headers=None):
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
        request_headers = {"Authorization": "Bearer " + tokens[role]}
        request_headers.update(headers or {})
        try:
            conn.request(method, path, body=body, headers=request_headers)
            reply = conn.getresponse()
            raw = reply.read()
            return reply.status, reply.getheader("Cache-Control"), raw
        finally:
            conn.close()

    with AuthorizationAudit(logfile, version=2) as audit:
        with serving(binary, base, True, dataset=True, auth_policy=policy, auth_audit=audit) as url:
            assert call(url, usage)[:2] == (404, "no-store")
        with serving(binary, base, True, **profile, auth_policy=policy, auth_audit=audit) as url:
            assert call(url, "/v1/live")[0] == 200
            empty = call(url, usage)
            assert empty[:2] == (200, "no-store")
            assert json.loads(empty[2])["remaining"] == 1024
            assert call(url, usage, headers={"Content-Length": "0"}) == empty
            monitor = Client(url, token=tokens["receipt_monitor"])
            initial = json.loads(empty[2])
            assert monitor.write_receipt_usage() == WriteReceiptUsage(**initial)
            expect_error(lambda: Client(url, token=tokens["read"]).write_receipt_usage(),
                         403, "forbidden")
            head = (base / "HEAD").read_bytes()
            subprocess.run([binary, "dataset-write-receipt-limit", base, "4096"], check=True,
                           capture_output=True, timeout=15)
            expanded = monitor.write_receipt_usage()
            assert (expanded.used, expanded.limit, expanded.remaining) == (0, 4096, 4096)
            assert expanded.version != initial["version"] and (base / "HEAD").read_bytes() != head
            expanded_head = (base / "HEAD").read_bytes()
            assert monitor.write_receipt_usage() == expanded
            assert (base / "HEAD").read_bytes() == expanded_head
            subprocess.run([binary, "dataset-write-receipt-limit", base, "1024"], check=True,
                           capture_output=True, timeout=15)
            assert monitor.write_receipt_usage().limit == 1024
            for role in ("read", "operator"):
                assert call(url, usage, role=role)[0] == 403
            for target in (usage + "?", usage + "/", usage + "/" + key,
                           "//" + usage.lstrip("/"), url + usage,
                           "/v1/sparql?query=ASK%20%7B%7D", "/v1/data", "/v1/graphs",
                           "/v1/metrics", "/v1/ready", "/v1/queries", "/workbench"):
                assert call(url, target)[:2] == (403, "no-store"), target
            for headers in ({"Transfer-Encoding": "chunked"}, {"Expect": "unexpected"}):
                assert call(url, usage, headers=headers)[:2] == (403, "no-store")
            assert call(url, usage, body=b"invalid")[:2] == (403, "no-store")
            assert call(url, usage, method="HEAD")[:2] == (404, "no-store")
            mutation = {"Content-Type": "application/sparql-update", "X-TripleBit-Write-ID": key}
            assert call(url, "/v1/sparql", method="POST", body=body, headers=mutation)[0] == 403
            assert json.loads(call(url, usage)[2])["used"] == 0
            assert call(url, "/v1/sparql", method="POST", role="write", body=body, headers=mutation)[0] == 204
            assert json.loads(call(url, usage)[2])["used"] == 1
            snapshot = monitor.write_receipt_usage()
            assert (snapshot.used, snapshot.remaining) == (1, 1023)
            assert json.loads(call(url, usage + "/" + key, role="write")[2])["request_id"] == key

    audit_text = logfile.read_text()
    assert not any(value in audit_text for value in (*tokens.values(), key, "urn:monitor_fixture"))
    events = [entry for entry in map(json.loads, audit_text.splitlines()) if entry["role"] == "receipt_monitor"]
    assert {entry["decision"] for entry in events} == {"allow", "deny"}
    assert all(entry["action"] == "receipt_usage" and entry["principal_id"] == "receipt_monitor-fixture"
               for entry in events)
    print("Receipt monitor: exact capacity-only access, duplicate verifier rejection, safe audit")


def write_receipt_usage_cli(binary, directory):
    base = directory / "usage-source"
    restored = directory / "usage-restored"
    archive = directory / "usage-archive"
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True)
    def run(*args):
        return subprocess.check_output([binary, *args], text=True, timeout=15)
    def usage(path, used):
        snapshot = (path / "HEAD").read_bytes()
        version = json.loads(run("dataset-verify", path, "--with-version"))["version"]
        actual = json.loads(run("dataset-write-receipts", path))
        assert actual == dict(version=version, used=used, limit=1024, remaining=1024-used)
        assert (path / "HEAD").read_bytes() == snapshot
        return actual
    for bad in ([], [base, "--extra"], [directory / "absent"]):
        result = subprocess.run([binary, "dataset-write-receipts", *bad], capture_output=True, timeout=10)
        assert result.returncode != 0 and not result.stdout
    run("dataset-create", base)
    empty = usage(base, 0)
    rid = "6" * 32
    def lookup(path, key):
        return json.loads(run("dataset-write-receipt", path, key))
    assert lookup(base, rid) == dict(status="not_observed", request_id=rid)
    for args in ([base], [base, "F" * 32], [base, "../receipt"], [base, rid, "--extra"]):
        result = subprocess.run([binary, "dataset-write-receipt", *args], capture_output=True, timeout=10)
        assert result.returncode != 0 and not result.stdout
    noop = "PREFIX ex: <urn:example:> # no operations"
    from triplebit_http import Client
    with serving(binary, base, True, **profile) as url:
        client = Client(url)
        client.update_recorded(noop, request_id=rid)
        booked = usage(base, 1)
        assert booked["version"] != empty["version"]
        receipt = lookup(base, rid)
        assert receipt == dict(status="committed", request_id=rid, previous_version=empty["version"],
                               committed_version=booked["version"], inserted=0, deleted=0)
        http_receipt = client.write_receipt(rid)
        assert http_receipt and vars(http_receipt) == {k: v for k, v in receipt.items() if k != "status"}
        client.update_recorded(noop, request_id=rid)
        assert usage(base, 1) == booked
    assert usage(base, 1) == booked
    run("dataset-backup", base, archive)
    run("dataset-restore", archive, restored)
    usage(restored, 1)
    assert lookup(base, rid) == lookup(restored, rid) == receipt
    assert lookup(restored, "e" * 32) == dict(status="not_observed", request_id="e" * 32)
    print("Receipt CLI usage and lookup: empty, no-op, replay, reopened, restored and invalid arguments verified")


def write_receipt_rotation_preflight(binary, directory):
    from triplebit_http import Client

    dataset = directory / "receipt-rotation-preflight"
    archive = directory / "receipt-rotation-preflight-archive"
    restored = directory / "receipt-rotation-preflight-restored"

    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=20)

    def usage(path):
        return json.loads(cli("dataset-write-receipts", path))

    def preflight(path, version):
        return [binary, "dataset-write-receipt-preflight", path, "--expect-version", version]

    def verify(path, expected):
        report = json.loads(subprocess.check_output(preflight(path, expected["version"]), timeout=20))
        assert report["receipt_usage"] == expected
        assert report["permanent_reader_lock"] is True
        assert report["rotation_authorized"] is False
        assert report["verified_inline"] == 0
        return report

    def contents(path):
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in path.iterdir() if p.is_file()}

    cli("dataset-create", dataset)
    initial = usage(dataset)
    assert verify(dataset, initial)["verified_pages"] == 0
    noop = "PREFIX ex: <urn:example:> # no operations"
    with serving(binary, dataset, True, dataset=True, dataset_coordinate_writes=True,
                 dataset_write_receipts=True, timeout_ms=5000) as url:
        client = Client(url)
        for number in range(1, 81):
            client.update_recorded(noop, request_id=f"{number:032x}")
    current = usage(dataset)
    assert current["used"] == 80 and current["version"] != initial["version"]
    before = contents(dataset)
    assert verify(dataset, current)["verified_pages"] >= 2
    assert verify(dataset, current)["verified_pages"] >= 2
    assert contents(dataset) == before

    stale = subprocess.run(preflight(dataset, initial["version"]), capture_output=True, timeout=20)
    assert stale.returncode != 0 and not stale.stdout and b"preflight version is stale" in stale.stderr
    assert contents(dataset) == before

    cli("dataset-backup", dataset, archive)
    cli("dataset-restore", archive, restored)
    report = usage(restored)
    before = contents(restored)
    checked = json.loads(subprocess.check_output(preflight(restored, report["version"]), timeout=20))
    assert checked["verified_inline"] == 80 and checked["verified_pages"] == 0
    assert checked["receipt_usage"]["used"] == 80 and checked["rotation_authorized"] is False
    assert contents(restored) == before

    # Injury is limited to a synthetic copy and validates detection, not repair.
    import shutil
    broken = directory / "receipt-rotation-preflight-damaged"
    shutil.copytree(dataset, broken)
    # Remove every page so at least one catalog-referenced page is missing.
    for page in broken.glob("receipt-*.tbp"):
        page.unlink()
    damaged_before = contents(broken)
    assert usage(broken) == current  # Usage is deliberately the cheap metadata-only path.
    refused = subprocess.run(preflight(broken, current["version"]), capture_output=True, timeout=20)
    assert refused.returncode != 0 and not refused.stdout and b"open receipt leaf" in refused.stderr
    assert contents(broken) == damaged_before
    assert json.loads(cli("dataset-write-receipt", dataset, f"{1:032x}"))["status"] == "committed"
    print("Receipt rotation preflight verifies pinned live pages and restored inline receipts, without mutation")


def recorded_storage_reserve_http(binary, directory):
    from triplebit_http import Client, ServiceError, WriteOutcomeUnknown
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint

    base = directory / "storage-reserve-http"
    subprocess.run([binary, "dataset-create", base], check=True)
    token = secrets.token_urlsafe(32)
    operator = secrets.token_urlsafe(32)
    config = directory / "storage-reserve-auth.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()},
        {"role": "operator", "sha256": hashlib.sha256(operator.encode()).hexdigest()}]}))
    config.chmod(0o600)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   dataset_bounded_data_writes=True, auth_policy=AuthPolicy.load(config), timeout_ms=5000)
    key_a, key_b = "a"*32, "b"*32
    payload_a = "INSERT DATA { <urn:a> <urn:p> <urn:b> }"
    payload_b = "INSERT DATA { <urn:c> <urn:p> <urn:d> }"

    def usage():
        return json.loads(subprocess.check_output([binary,"dataset-write-receipts",base]))

    def files():
        return {p.name: p.read_bytes() for p in base.iterdir() if p.is_file()}

    prefix = "triplebit_recorded_storage_"
    def scrape(url, credential=operator):
        c=HTTPConnection("127.0.0.1",urlsplit(url).port,timeout=6)
        try:
            c.request("GET","/v1/metrics",headers={"Authorization":"Bearer "+credential})
            r=c.getresponse(); body=r.read()
            if credential!=operator:
                assert r.status==403
                return {}
            assert r.status==200
            assert token.encode() not in body and operator.encode() not in body and str(base).encode() not in body
            return {name.removeprefix(prefix):int(value) for line in body.decode().splitlines()
                    if line.startswith(prefix) for name,value in [line.split()]}, r.getheader("Cache-Control")
        finally:c.close()

    old = usage()["version"]
    with serving(binary, base, True, **profile) as url:
        client = Client(url, token=token)
        client.update_recorded_at(payload_a, request_id=key_a, expected_version=old)
        saved = client.write_receipt(key_a)
        values,_=scrape(url)
        assert values == {"reserve_configured":0, 'refusals_total{reason="reserve"}':0,
                          'refusals_total{reason="probe_unavailable"}':0}
    before = files()
    current = usage()["version"]
    high = (1 << 63)-1
    info = os.statvfs(base)
    assert info.f_bavail * info.f_frsize < high
    with serving(binary, base, True, **profile, recorded_min_free_bytes=high) as url:
        client = Client(url, token=token)
        values,cache=scrape(url)
        assert cache=="no-store" and values["reserve_configured"]==1 and values["reserve_bytes"]==high
        assert values["reserve_observed"]==1 and values["below_reserve"]==1
        assert values["headroom_bytes"]==0 and values["shortfall_bytes"]>0
        assert values['refusals_total{reason="reserve"}']==0
        scrape(url,token)
        from types import SimpleNamespace
        for available in (high-1,high,high+1):
            sample=SimpleNamespace(f_frsize=1,f_blocks=high+1,f_bavail=available,f_files=0)
            with patch("triplebit_http.metrics.os.statvfs",return_value=sample):
                values,_=scrape(url)
                assert values["below_reserve"]==int(available<high)
                assert values["headroom_bytes"]==max(0,available-high)
                assert values["shortfall_bytes"]==max(0,high-available)
        with patch("triplebit_http.metrics.os.statvfs",side_effect=OSError("not observable")):
            values,_=scrape(url)
            assert values["reserve_observed"]==0 and values["reserve_bytes"]==high
            assert not {"below_reserve","headroom_bytes","shortfall_bytes"} & values.keys()
        client.update_recorded_at(payload_a, request_id=key_a, expected_version=old)
        assert client.write_receipt(key_a) == saved
        expect_error(lambda: client.update_recorded_at(payload_b, request_id=key_a, expected_version=old),
                     409, "write_request_mismatch")
        expect_error(lambda: client.update_recorded_at(payload_b, request_id=key_b, expected_version=old),
                     409, "stale_write_catalog")
        for attempt in (lambda: client.update_recorded(payload_b, request_id=key_b),
                        lambda: client.update_recorded_at(payload_b, request_id=key_b, expected_version=current)):
            try:
                attempt()
            except ServiceError as error:
                assert (error.status, error.code, error.write_outcome) == (507, "storage_reserve", "not_committed")
            else:
                raise AssertionError("reserve did not refuse fresh recorded write")
        assert client.write_receipt(key_b) is None and client.query("ASK { <urn:a> <urn:p> <urn:b> }") is True
        values,_=scrape(url)
        assert values['refusals_total{reason="reserve"}']==2
        assert values['refusals_total{reason="probe_unavailable"}']==0
        assert files() == before
        # Proof-sensitive SDK classification for both dedicated refusals.
        for status, code in ((507, "storage_reserve"), (503, "storage_probe_unavailable")):
            for outcome in (None, "unknown", "not_committed"):
                with patch.object(client, "_request", side_effect=ServiceError(status, code, "proof",
                                                                               write_outcome=outcome)) as sent:
                    try:
                        client.update_recorded(payload_b, request_id=key_b)
                    except (ServiceError, WriteOutcomeUnknown) as error:
                        if outcome == "not_committed":
                            assert not isinstance(error, WriteOutcomeUnknown)
                            assert error.write_outcome == outcome and error.code == code
                        else:
                            assert isinstance(error, WriteOutcomeUnknown) and error.request_id == key_b
                    else:
                        raise AssertionError("unexpected success")
                    sent.assert_called_once()
            from urllib.error import HTTPError
            from io import BytesIO
            from email.message import Message
            headers = Message()
            headers["X-TripleBit-API-Version"] = "1"
            headers["Content-Type"] = "application/json"
            for payload in (f'{{"code":"{code}","message":"refused"}}',
                            f'{{"code":"{code}","message":"ambiguous","write_outcome":"unknown","write_outcome":"not_committed"}}'):
                fake = HTTPError(url + "/v1/sparql", status, "fixture", headers, BytesIO(payload.encode()))
                with patch.object(client._auth_opener, "open", side_effect=fake) as sender:
                    try:
                        client.update_recorded(payload_b, request_id=key_b)
                    except WriteOutcomeUnknown as error:
                        assert error.request_id == key_b
                    else:
                        raise AssertionError("ambiguous reserve response became safe rejection")
                    sender.assert_called_once()
    with serving(binary, base, True, **profile, recorded_min_free_bytes=1) as url:
        client = Client(url, token=token)
        client.update_recorded_at(payload_b, request_id=key_b, expected_version=current)
        assert client.write_receipt(key_b).inserted == 1 and client.write_receipt(key_a) == saved
    assert usage()["used"] == 2
    rdf = subprocess.check_output([binary, "dataset-export", base, "nquads"])
    assert sorted(rdf.splitlines()) == [b"<urn:a> <urn:p> <urn:b> .", b"<urn:c> <urn:p> <urn:d> ."]
    for value in (0, -1, True, 2**63):
        try:
            Endpoint(binary, base, updates=True, **profile, recorded_min_free_bytes=value)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid reserve")
    try:
        Endpoint(binary, base, updates=True, dataset=True, recorded_min_free_bytes=1)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted reserve without recorded writes")
    command = [sys.executable, "-m", "triplebit_http.server", base, "--binary", binary,
               "--dataset", "--allow-update", "--port", "0"]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    for flags in (["--recorded-min-free-bytes", "1"],
                  ["--dataset-coordinate-writes", "--dataset-write-receipts", "--recorded-min-free-bytes", "0"]):
        result = subprocess.run([*command, *flags], env=env, capture_output=True, timeout=10)
        assert result.returncode == 2 and b"--recorded-min-free-bytes" in result.stderr
    print("HTTP recorded reserve preserves replay and fences, reports only proven pre-execution refusal, frees no shared disk")


def recorded_write_python_sdk(binary, directory):
    from triplebit_http import Client, RecordedWriteConflict, ServiceError, WriteOutcomeUnknown, WriteReceipt
    from triplebit_http.server import engine_problem
    base = directory / "sdk-receipts"
    subprocess.run([binary, "dataset-create", base], check=True, timeout=15)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True)
    key = "d" * 32
    data = "INSERT DATA { _:sdk <urn:sdk-receipt> <urn:once> }"
    with serving(binary, base, True, dataset=True) as url:
        expect_error(lambda: Client(url).write_receipt(key), 404, "not_found")
    with serving(binary, base, True, **profile) as url:
        client = Client(url)
        assert client.write_receipt(key) is None
        # Complete a real loopback request, then simulate transport losing
        # its response before the SDK sees any status or body.
        from urllib.request import build_opener as actual_opener

        count = 0

        class DropReply:
            def __init__(self, opener):
                self.opener = opener

            def open(self, *args, **kwargs):
                nonlocal count
                count += 1
                with self.opener.open(*args, **kwargs) as reply:
                    assert reply.status == 204
                    raise TimeoutError("test client did not see the reply")

        with patch("triplebit_http.client.build_opener", side_effect=lambda *args: DropReply(actual_opener(*args))):
            try:
                client.update_recorded(data, request_id=key)
            except WriteOutcomeUnknown as problem:
                assert problem.request_id == key and problem.cause_code == "transport_error"
            else:
                raise AssertionError("SDK guessed the outcome after losing its response")
        assert count == 1, "SDK must not retry an uncertain POST"
        receipt = client.write_receipt(key)
        assert isinstance(receipt, WriteReceipt)
        assert receipt.request_id == key and receipt.inserted == 1 and receipt.deleted == 0
        catalog = (base / "HEAD").read_bytes()
        client.update_recorded(data, request_id=key)
        assert (base / "HEAD").read_bytes() == catalog and client.write_receipt(key) == receipt
        expect_error(lambda: client.update_recorded(data + " ", request_id=key), 409, "write_request_mismatch")
        for bad in ["D" * 32, "../x", "9" * 33, None]:
            with patch.object(client, "_request") as sender:
                for action in (lambda: client.write_receipt(bad), lambda: client.update_recorded(data, request_id=bad)):
                    try:
                        action()
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("invalid write IDs must be rejected locally")
                sender.assert_not_called()
        for fake in [
            dict(receipt.__dict__, status="committed", request_id="e" * 32),
            dict(receipt.__dict__, status="committed", inserted=True),
            dict(receipt.__dict__, status="committed", previous_version=receipt.committed_version),
        ]:
            with patch.object(client, "_request", return_value=("application/json", json.dumps(fake))):
                expect_error(lambda: client.write_receipt(key), 200, "response_format")
        with patch.object(client, "_request", side_effect=ServiceError(500, "engine_error", "lost result")) as sender:
            try:
                client.update_recorded(data, request_id=key)
            except WriteOutcomeUnknown as problem:
                assert (problem.status, problem.request_id, problem.cause_code) == (500, key, "engine_error")
            else:
                raise AssertionError("engine error after dispatch can hide a commit")
            sender.assert_called_once()
        with patch.object(client, "_request", side_effect=ServiceError(504, "write_admission_timeout", "not started")) as sender:
            expect_error(lambda: client.update_recorded(data, request_id=key), 504, "write_admission_timeout")
            sender.assert_called_once()
        native = "dataset transaction conflict: head changed after begin"
        assert engine_problem(native, managed_update=True).write_outcome == "not_committed"
        assert engine_problem(native).write_outcome is None
        assert engine_problem("opaque transaction conflict error", managed_update=True).write_outcome is None
        # A message containing these words is not a typed operating-system
        # error from the worker and must not be classified as storage_full.
        opaque = engine_problem("fake No space left on device", managed_update=True)
        assert (opaque.status, opaque.code, opaque.write_outcome) == (500, "engine_error", None)
        for status, code, message, outcome, typed in (
                (409, "conflict", "snapshot changed during update", "not_committed", True),
                (409, "conflict", "snapshot changed during update", None, False),
                (409, "write_request_mismatch", "already used", "not_committed", False)):
            from urllib.error import HTTPError
            from io import BytesIO
            from email.message import Message
            headers = Message()
            headers["X-TripleBit-API-Version"] = "1"
            headers["Content-Type"] = "application/json"
            body = {"code": code, "message": message}
            if outcome is not None:
                body["write_outcome"] = outcome
            response = HTTPError(url + "/v1/sparql", status, message, headers,
                                 BytesIO(json.dumps(body).encode()))
            with patch("triplebit_http.client.build_opener") as opener:
                sender = opener.return_value.open
                sender.side_effect = response
                try:
                    client.update_recorded(data, request_id=key)
                except ServiceError as error:
                    assert isinstance(error, RecordedWriteConflict) is typed
                    assert (error.status, error.code) == (status, code)
                    if typed:
                        assert error.request_id == key and error.write_outcome == "not_committed"
                else:
                    raise AssertionError("recorded write error reported success")
                sender.assert_called_once()
    with serving(binary, base, True, **profile) as url:
        assert Client(url).write_receipt(key) == receipt
        exact = subprocess.check_output([binary, "dataset-export", base, "nquads"], text=True, timeout=10)
        assert len(exact.splitlines()) == 1 and "<urn:sdk-receipt> <urn:once>" in exact
    print("Python SDK write receipts: uncertain outcome with ID, no auto retry, typed lookup and exact reopen verified")


def receipt_usage_python_sdk():
    from triplebit_http import Client, ServiceError, WriteReceiptUsage

    client = Client("http://127.0.0.1:8080")
    good = dict(version="1-2", used=1025, limit=1024, remaining=0)
    with patch.object(client, "_request", return_value=("application/json", json.dumps(good))) as send:
        assert client.write_receipt_usage() == WriteReceiptUsage(**good)
        request = send.call_args.args[0]
        assert request.get_method() == "GET" and request.data is None
        assert request.full_url == "http://127.0.0.1:8080/v1/write-receipts"
        assert request.get_header("Cache-control") == "no-cache"
        assert send.call_args.kwargs["local_receipt"] and send.call_args.kwargs["maximum"] == 4096
    for fake in [[], dict(good, version="not-version"), dict(good, used=True),
                 dict(good, limit=0), dict(good, used=-1), dict(good, used=1 << 64),
                 dict(good, remaining=1), dict(good, remaining=0.0)]:
        with patch.object(client, "_request", return_value=("application/json", json.dumps(fake))):
            expect_error(client.write_receipt_usage, 200, "response_format")
    with patch.object(client, "_request", return_value=("text/plain", json.dumps(good))):
        expect_error(client.write_receipt_usage, 200, "response_format")
    with patch.object(client, "_request", side_effect=ServiceError(404, "not_found", "disabled")):
        expect_error(client.write_receipt_usage, 404, "not_found")
    for url in ["http://localhost:8080", "https://127.0.0.1:8080", "http://127.0.0.1:8080/path"]:
        other = Client(url)
        with patch.object(other, "_request") as send:
            try:
                other.write_receipt_usage()
            except ValueError:
                pass
            else:
                raise AssertionError("receipt usage should only use numeric loopback")
            send.assert_not_called()
    print("Python SDK receipt usage: typed snapshot, quota reset, strict validation, and local-only policy")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--python-root", type=Path, default=Path(__file__).resolve().parents[1] / "python")
    args = parser.parse_args()
    sys.path.insert(0, str(args.python_root.resolve()))
    check_busy_retry_policy()
    check_request_body_framing()
    receipt_usage_python_sdk()
    sdk_loopback_credentials()
    with tempfile.TemporaryDirectory() as temp:
        check_numeric_loopback(args.binary.resolve(), Path(temp))
        exercise(args.binary.resolve(), Path(temp))
        api_authentication(args.binary.resolve(), Path(temp))
        if sys.platform.startswith("linux"):
            from http_tls import check as http_tls
            http_tls(args.binary.resolve(), Path(temp))
            from sdk_https import check as sdk_https
            sdk_https(args.binary.resolve())
            from python_bound_graph_query import check as bound_graph_query_sdk
            bound_graph_query_sdk(args.binary.resolve())
        api_authorization_audit(args.binary.resolve(), Path(temp))
        bounded_authorization_audit(args.binary.resolve(), Path(temp))
        audit_capacity_metrics(args.binary.resolve(), Path(temp))
        storage_capacity_metrics(args.binary.resolve(), Path(temp))
        recorded_receipt_capacity_metrics(args.binary.resolve(), Path(temp))
        from http_membership_lease import check as membership_terminal_lease
        membership_terminal_lease(args.binary.resolve(), Path(temp))
        subclass_membership_http(args.binary.resolve(), Path(temp))
        domain_range_membership_http(args.binary.resolve(), Path(temp))
        offline_audit_verification(Path(temp))
        api_named_authorization_audit(args.binary.resolve(), Path(temp))
        api_graph_scoped_export(args.binary.resolve(), Path(temp))
        api_bound_graph_query(args.binary.resolve(), Path(temp))
        api_graph_scoped_append(args.binary.resolve(), Path(temp))
        graph_append_sdk_bad_responses()
        graph_append_python_sdk(args.binary.resolve(), Path(temp))
        response_connection_close(args.binary.resolve(), Path(temp))
        bounded_managed_data_writes(args.binary.resolve(), Path(temp))
        process_peak_rss_test()
        metrics_test(args.binary.resolve(), Path(temp))
        protocol_worker_stage_metrics(args.binary.resolve(), Path(temp))
        from sparql_observability import sparql_observability
        sparql_observability(args.binary.resolve(), Path(temp))
        concurrent_clients(args.binary.resolve(), Path(temp))
        resident_engine(args.binary.resolve(), Path(temp))
        client_cancellation(args.binary.resolve(), Path(temp))
        result_formats(args.binary.resolve(), Path(temp))
        sparql_protocol_forms(args.binary.resolve(), Path(temp))
        sparql_service_base(args.binary.resolve(), Path(temp))
        sparql_protocol_datasets(args.binary.resolve(), Path(temp))
        sparql_protocol_update_datasets(args.binary.resolve(), Path(temp))
        scoped_protocol_opens_selected_sources(args.binary.resolve(), Path(temp))
        scoped_protocol_opens_selected_sources(args.binary.resolve(), Path(temp), reuse=True)
        scoped_comparison_disk_reads(args.binary.resolve(), Path(temp))
        scoped_comparison_disk_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_bound_comparison_reads(args.binary.resolve(), Path(temp))
        scoped_bound_comparison_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_construct_reads(args.binary.resolve(), Path(temp))
        scoped_construct_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_variable_aggregate_reads(args.binary.resolve(), Path(temp))
        scoped_variable_aggregate_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_ordered_disk_reads(args.binary.resolve(), Path(temp))
        scoped_ordered_disk_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_union_disk_reads(args.binary.resolve(), Path(temp))
        scoped_union_disk_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_path_disk_reads(args.binary.resolve(), Path(temp))
        scoped_path_disk_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_optional_disk_reads(args.binary.resolve(), Path(temp))
        scoped_optional_disk_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_exists_reads(args.binary.resolve(), Path(temp))
        scoped_exists_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_textual_dataset_reads(args.binary.resolve(), Path(temp))
        scoped_textual_dataset_reads(args.binary.resolve(), Path(temp), reuse=True)
        scoped_constant_named_reads(args.binary.resolve(), Path(temp))
        scoped_constant_named_reads(args.binary.resolve(), Path(temp), reuse=True)
        managed_dataset(args.binary.resolve(), Path(temp))
        standalone_writer_isolation(args.binary.resolve(), Path(temp))
        managed_writer_isolation(args.binary.resolve(), Path(temp))
        managed_write_admission_deadline(args.binary.resolve(), Path(temp))
        managed_coordinated_writes(args.binary.resolve(), Path(temp))
        recorded_write_preflight_deadline(args.binary.resolve(), Path(temp))
        receipt_status_read_deadline(args.binary.resolve(), Path(temp))
        receipt_cache_read_http(args.binary.resolve(), Path(temp))
        recorded_managed_http_write(args.binary.resolve(), Path(temp))
        fenced_recorded_http_write(args.binary.resolve(), Path(temp))
        from http_shutdown import test_stop
        test_stop(args.binary.resolve(), Path(temp))
        from staged_transactions_http import registry_checks, staged_transactions_http
        registry_checks()
        staged_transactions_http(args.binary.resolve(), Path(temp))
        from staged_sdk import staged_sdk
        staged_sdk(args.binary.resolve(), Path(temp))
        persisted_recorded_write_policy(args.binary.resolve(), Path(temp))
        receipt_archive_preflight(args.binary.resolve(), Path(temp))
        scoped_receipt_monitor(args.binary.resolve(), Path(temp))
        write_receipt_usage_cli(args.binary.resolve(), Path(temp))
        write_receipt_rotation_preflight(args.binary.resolve(), Path(temp))
        recorded_write_python_sdk(args.binary.resolve(), Path(temp))
        from recorded_write_execution_timeout import check as recorded_execution_timeout
        recorded_execution_timeout(args.binary.resolve(), Path(temp))
        recorded_storage_reserve_http(args.binary.resolve(), Path(temp))
        managed_read_deadline(args.binary.resolve(), Path(temp))
        managed_exploration(args.binary.resolve(), Path(temp))
        managed_evidence(args.binary.resolve(), Path(temp))
        sdk_evidence_response_bound()
        managed_checkpoint_plan_http(args.binary.resolve(), Path(temp))
        managed_wal_inventory_http(args.binary.resolve(), Path(temp))
        managed_graph_health_http(args.binary.resolve(), Path(temp))
        managed_graph_info_http(args.binary.resolve(), Path(temp))
        managed_verification_http(args.binary.resolve(), Path(temp))
        from operator_execution_release import check as operator_execution_release
        operator_execution_release(args.binary.resolve(), Path(temp) / "operator-execution-release")
        managed_active_receipts_http(args.binary.resolve(), Path(temp))
        active_receipts_python_sdk()
        managed_receipt_preflight_http(args.binary.resolve(), Path(temp))
        managed_receipt_segment_status_http(args.binary.resolve(), Path(temp))
        managed_shacl_http(args.binary.resolve(), Path(temp))
        from update_preview_http import check as update_preview_http
        update_preview_http(args.binary.resolve(), Path(temp))
        from guarded_write_http import check as guarded_write_http
        guarded_write_http(args.binary.resolve(), Path(temp))
        from guarded_write_sdk import check as guarded_write_sdk
        guarded_write_sdk(args.binary.resolve(), Path(temp))
        if sys.platform.startswith("linux"):
            from recorded_append_http import exercise as recorded_append_http
            recorded_append_http(args.binary.resolve(), Path(temp))
        from recorded_append_sdk import bad_responses as recorded_append_bad_responses, real_replay as recorded_append_replay
        recorded_append_bad_responses()
        if sys.platform.startswith("linux"):
            recorded_append_replay(args.binary.resolve(), Path(temp))
        fixed_catalog_readiness(args.binary.resolve(), Path(temp))
        readiness_sdk_bad_responses()
        managed_readiness(args.binary.resolve(), Path(temp))
        managed_graph_catalog(args.binary.resolve(), Path(temp))
        graph_catalog_sdk_bad_responses()
        neighborhood_sdk_bad_responses()
        graph_store_sdk_bad_responses()
        graph_creation_sdk_bad_responses()
        graph_creation_python_sdk(args.binary.resolve(), Path(temp))
        graph_store(args.binary.resolve(), Path(temp))
        graph_store_lossless_selectors(args.binary.resolve(), Path(temp))
        direct_graph_store(args.binary.resolve(), Path(temp))
        single_graph_optional_parser_is_bounded(args.binary.resolve(), Path(temp))
        optional_graph_encoding_is_bounded(args.binary.resolve(), Path(temp))
        native_workspace_refusal_is_not_corruption(args.binary.resolve(), Path(temp))
        slow_request_headers_release_connection_slots(args.binary.resolve(), Path(temp))
        slow_request_bodies_do_not_hold_admission(args.binary.resolve(), Path(temp))
        concurrent_named_graph_store(args.binary.resolve(), Path(temp))
        generated_graph_store(args.binary.resolve(), Path(temp))
        pinned_graph_store(args.binary.resolve(), Path(temp))
        graph_store_multipart(args.binary.resolve(), Path(temp))
    print("HTTP API and SDK passed")
