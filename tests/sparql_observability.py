"""Bounded SPARQL completion metrics over the real loopback HTTP entry point."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Condition, Event, Lock
from unittest.mock import patch
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from http_service import expect_error, serving


def sparql_observability(binary, directory):
    from triplebit_http import Client
    from triplebit_http.metrics import Metrics, SPARQL_OUTCOMES
    from triplebit_http.server import Endpoint, Handler

    db = directory / "private-metrics-dataset.tb"
    triples = "".join(f"<urn:s{i}> <urn:p> <urn:o> .\n" for i in range(2000))
    subprocess.run([binary, "build", "-", db], input=triples.encode(), check=True, timeout=15)
    held, release = Event(), Event()
    endpoint = None

    class HeldEndpoint(Endpoint):
        def __init__(self, *args, **kwargs):
            nonlocal endpoint
            self.done_condition = Condition()
            self.done_count = 0
            super().__init__(*args, **kwargs)
            endpoint = self

        def completed(self):
            with self.done_condition:
                return self.done_count

        def wait_completed(self, expected):
            with self.done_condition:
                assert self.done_condition.wait_for(lambda: self.done_count >= expected, 5), (
                    self.done_count, expected)
                assert self.done_count == expected, (self.done_count, expected)

        def _handle_connection(self, request, address):
            try:
                return super()._handle_connection(request, address)
            finally:
                # Admission, metrics and accepted-connection slots have all
                # completed before the next sequential fixture request.
                with self.done_condition:
                    self.done_count += 1
                    self.done_condition.notify_all()

        def _execute(self, update, body, output, control, **options):
            if not update and b"private-hold-secret" in body:
                held.set()
                assert release.wait(8), "test failed to release the held read"
            return super()._execute(update, body, output, control, **options)

    # Sequential assertions consume exactly one connection, when other
    # concurrent fixture requests (if any) are held on explicit gates.
    # A complete response is not evidence of service admission cleanup.
    def serial(call):
        before = endpoint.completed()
        try:
            return call()
        finally:
            endpoint.wait_completed(before + 1)

    # Observe fixed-cardinality and exact threshold boundary independently of
    # scheduler timing; no raw outcome can expand the map.
    m = Metrics()
    m.sparql_completion(False, "success", 0.999)
    m.sparql_completion(False, "success", 1.0)
    assert m.sparql_completions["read", "success"] == 2
    assert m.sparql_slow_completions["read", "success"] == 1
    try:
        m.sparql_completion(False, "unexpected-private-label", 10)
    except KeyError:
        pass
    else:
        raise AssertionError("unexpected label was accepted")
    assert len(m.sparql_completions) == len(m.sparql_slow_completions) == 2 * len(SPARQL_OUTCOMES)

    def _scrape(url):
        with urlopen(url + "/v1/metrics", timeout=4) as response:
            raw = response.read().decode("ascii")
        assert all(private not in raw for private in
                   ("private-metrics-dataset", "private-hold-secret", "private-cancel-id",
                    "private-rdf-term", "private-rejected-before-admission",
                    "private-invalid-origin", "unexpected-private-label"))
        values = {key: float(value) for line in raw.splitlines()
                  if not line.startswith("#") for key, value in [line.split()]}
        assert values["triplebit_sparql_slow_threshold_seconds"] == 1
        for family in ("completions", "slow_completions"):
            prefix = f"triplebit_sparql_{family}_total"
            expected = {f'{prefix}{{operation="{operation}",outcome="{outcome}"}}'
                        for operation in ("read", "update") for outcome in SPARQL_OUTCOMES}
            assert {key for key in values if key.startswith(prefix)} == expected
        for operation in ("read", "update"):
            for outcome in SPARQL_OUTCOMES:
                assert 0 <= sample(values, operation, outcome, slow=True) <= sample(values, operation, outcome)
        return values

    def scrape(url):
        return serial(lambda: _scrape(url))

    def sample(stats, operation, outcome, *, slow=False):
        prefix = "triplebit_sparql_" + ("slow_" if slow else "") + "completions_total"
        return stats[f'{prefix}{{operation="{operation}",outcome="{outcome}"}}']

    def await_total(url, count):
        deadline = time.monotonic() + 5
        while True:
            stats = scrape(url)
            observed = sum(sample(stats, operation, outcome)
                           for operation in ("read", "update") for outcome in SPARQL_OUTCOMES)
            if observed == count:
                return stats
            assert observed < count and time.monotonic() < deadline, (observed, count)
            time.sleep(0.01)

    with serving(binary, db, True, HeldEndpoint, workers=1, queue_size=1,
                 timeout_ms=100) as url:
        client = Client(url)
        await_total(url, 0)
        # Direct GET and form POST consume both real responses while the
        # two admitted handlers deliberately wait at their post-reply cleanup
        # boundary. Demonstrate the normal busy refusal with both slots held;
        # the rejected write is a distinct marker, never retried.
        original = Handler.sparql_execute
        paused, resume, both = 0, Event(), Event()
        pause_lock = Lock()

        def pause_after_reply(handler, update, *args, **kwargs):
            nonlocal paused
            status = original(handler, update, *args, **kwargs)
            if not update:
                with pause_lock:
                    paused += 1
                    if paused == 2:
                        both.set()
                assert resume.wait(8), "test did not release admitted replies"
            return status

        before = endpoint.completed()
        refused_mutation = "INSERT DATA { <urn:private-rejected-before-admission> <urn:p> <urn:o> }"
        with patch.object(Handler, "sparql_execute", pause_after_reply):
            try:
                with urlopen(url + "/v1/sparql?" + urlencode({"query": "ASK {}"}), timeout=5) as response:
                    assert response.status == 200 and response.read()
                with urlopen(Request(url + "/v1/sparql",
                                    data=urlencode({"query": "ASK {}"}).encode(),
                                    headers={"Content-Type": "application/x-www-form-urlencoded"}),
                             timeout=5) as response:
                    assert response.status == 200 and response.read()
                assert both.wait(5) and endpoint.completed() == before
                serial(lambda: expect_error(lambda: client.update(refused_mutation), 503, "busy"))
            finally:
                resume.set()
            endpoint.wait_completed(before + 3)
        # A different, admitted update succeeds once both prior handlers
        # complete. All original completion-metric assertions still apply.
        serial(lambda: client.update("INSERT DATA { <urn:private-rdf-term> <urn:p> <urn:o> }"))
        serial(lambda: expect_error(lambda: client.query("SELECT {"), 400, "invalid_sparql"))
        serial(lambda: expect_error(lambda: client.query(
            "SELECT ?s ?t { ?s <urn:p> ?a . ?t <urn:p> ?b }"), 504, "timeout"))
        baseline = await_total(url, 5)

        # Transport and authorization refusals are deliberately outside the
        # admitted execution metric.
        def reject_request(request, expected):
            try:
                urlopen(request, timeout=4)
            except HTTPError as error:
                assert error.code == expected
                error.close()
            else:
                raise AssertionError("invalid transport request was accepted")

        serial(lambda: reject_request(Request(url + "/v1/sparql", data=b"ASK {}",
                              headers={"Content-Type": "text/plain"}), 415))
        serial(lambda: reject_request(Request(url + "/v1/sparql", data=b"private-invalid-origin",
                              headers={"Content-Type": "application/sparql-query",
                                       "Origin": "https://example.invalid"}), 403))
        with ThreadPoolExecutor(max_workers=2) as callers:
            slow = callers.submit(client.query, "# private-hold-secret\nASK {}")
            try:
                assert held.wait(5)
                cancelled = callers.submit(client.query, "ASK {}", query_id="private-cancel-id")
                deadline = time.monotonic() + 5
                while not any(q.id == "private-cancel-id" and q.state == "queued"
                              for q in serial(client.list_queries)):
                    assert time.monotonic() < deadline
                    time.sleep(0.01)
                serial(lambda: expect_error(lambda: client.query("ASK {}"), 503, "busy"))
                serial(lambda: client.cancel("private-cancel-id"))
                # Exclude incomplete calls even once the threshold elapses.
                time.sleep(1.05)
                stats = await_total(url, 5)
                assert sample(stats, "read", "success", slow=True) == sample(
                    baseline, "read", "success", slow=True)
            finally:
                before_release = endpoint.completed()
                release.set()
            assert slow.result(timeout=5) is True
            expect_error(lambda: cancelled.result(timeout=5), 409, "query_cancelled")
            endpoint.wait_completed(before_release + 2)

        stats = await_total(url, 7)
        assert sample(stats, "read", "success") == 3
        assert sample(stats, "read", "success", slow=True) == 1 + sample(
            baseline, "read", "success", slow=True)
        assert sample(stats, "read", "cancelled") == 1
        assert sample(stats, "read", "cancelled", slow=True) == 1
        assert sample(stats, "read", "timeout") == 1
        assert sample(stats, "read", "invalid_request") == 1
        assert sample(stats, "update", "success") == 1
        assert not serial(client.list_queries)
        assert serial(lambda: client.query("ASK { <urn:private-rdf-term> <urn:p> <urn:o> }")) is True
        await_total(url, 8)
    # Check outside HTTP metrics that the intentionally refused write
    # did not mutate the native dataset. It is never submitted again.
    assert subprocess.check_output([binary, "query", db, "-"],
        input=b"ASK { <urn:private-rejected-before-admission> <urn:p> <urn:o> }",
        timeout=15) == b"false\n"
    print("SPARQL admission cleanup proof: two complete 200 replies hold both slots, distinct write 503, handler completion permits update, refused marker absent")
    # Process-local service counters reset when a new service starts.
    with serving(binary, db, True, HeldEndpoint) as url:
        await_total(url, 0)
    print("SPARQL outcome/slow counters: exact success, parser error, native timeout, "
          "queued cancellation, threshold, pre-dispatch exclusion and privacy verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--python-root", type=Path, default=Path(__file__).resolve().parents[1] / "python")
    args = parser.parse_args()
    sys.path.insert(0, str(args.python_root.resolve()))
    with TemporaryDirectory() as temp:
        sparql_observability(args.binary.resolve(), Path(temp))
