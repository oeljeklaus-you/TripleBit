"""Exercise the optional local path worker through the real HTTP API."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from http_service import serving
from triplebit_http.server import Endpoint

PRED = "urn:snap:patent:cites"


def ask(base, *, headers=None, **kwargs):
    fields = {"source": "urn:a", "target": "urn:d", "predicate": PRED, **kwargs}
    try:
        r = urlopen(Request(base + "/v1/shortest-path?" + urlencode(fields), headers=headers or {}), timeout=10)
    except HTTPError as error:
        r = error
    with r:
        return r.status, r.headers.get("X-TripleBit-Exploration-Backend"), json.load(r)


def wait_for(check, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.03)
    raise AssertionError("condition not met before deadline")


def expect_warm_payload(base, expected, **options):
    # The HTTP reader deliberately falls back rather than waiting for the
    # supervisor lock. Check every payload and require an actual memory hit
    # for this query, but tolerate a brief handoff while the lock is busy.
    def hit():
        status, route, payload = ask(base, **options)
        assert status == 200 and route in ("disk", "memory") and payload == expected, (
            options, status, route, payload, expected)
        return route == "memory"

    wait_for(hit, seconds=3)


def main():
    cli, probe, worker = (Path(x).resolve() for x in sys.argv[1:4])
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        graph = tmp / "graph"
        subprocess.run([probe, "verify", graph], check=True)
        setup = dict(dataset=True, memory_explorer=worker, memory_predicate=PRED)
        with serving(cli, graph, False, dataset=True) as baseline:
            expected = ask(baseline)
        assert expected[0:2] == (200, "disk") and len(expected[2]["edges"]) == 2
        with serving(cli, graph, False, **setup) as fast:
            wait_for(lambda: ask(fast)[1] == "memory")
            version = expected[2]["version"]
            for direction in ("out", "in", "both"):
                with serving(cli, graph, False, dataset=True) as baseline:
                    baseline_payload = ask(baseline, direction=direction)[2]
                expect_warm_payload(fast, baseline_payload, direction=direction)
            assert ask(fast, scope="all")[:2] == (200, "disk")
            with ThreadPoolExecutor(max_workers=4) as pool:
                parallel = list(pool.map(lambda _: ask(fast, version=version), range(20)))
            assert all(r[0] == 200 and r[2] == expected[2] for r in parallel), parallel
            assert ask(fast, version="1-1")[2]["code"] == "stale_dataset"
            subprocess.run([cli, "dataset-update", graph, "-"],
                           input=b"INSERT DATA { <urn:a> <urn:snap:patent:cites> <urn:d> . }",
                           check=True, capture_output=True)
            fresh = ask(fast)
            assert fresh[0] == 200 and len(fresh[2]["edges"]) == 1
            assert fresh[2]["version"] != version
            stale = ask(fast, version=version)
            assert stale[0] == 409 and stale[2]["code"] == "stale_dataset", stale
            wait_for(lambda: ask(fast) == (200, "memory", fresh[2]))
            assert ask(fast, source="urn:a", target="urn:a")[:2] == (200, "disk")

        # Deterministic blocked helper only in tests, never run against user data.
        entered = tmp / "entered"
        handshake = "READY\t" + fresh[2]["version"]
        slow = tmp / "slow-helper.py"
        slow.write_text("#!/usr/bin/env python3\nimport sys,time\nfrom pathlib import Path\n"
                        f"print({handshake!r},flush=True)\nfor _ in sys.stdin:\n"
                        f"    Path({str(entered)!r}).touch()\n    time.sleep(30)\n")
        slow.chmod(0o700)

        class ObservedEndpoint(Endpoint):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.__class__.memory = self.memory_explorer

        blocked = {**setup, "memory_explorer": slow, "endpoint": ObservedEndpoint}
        with serving(cli, graph, False, **blocked) as url:
            wait_for(lambda: ObservedEndpoint.memory._active is not None)
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(ask, url, headers={"X-TripleBit-Query-ID":"test-cancel"})
                wait_for(entered.exists)
                with urlopen(Request(url + "/v1/queries/test-cancel", method="DELETE"), timeout=5) as result:
                    assert result.status in (200,202,204), result.status
                response = pending.result(timeout=3)
                assert response[0] == 409 and response[2]["code"] == "query_cancelled", response
            assert ask(url)[:2] == (200, "disk")
        entered.unlink()
        with serving(cli, graph, False, timeout_ms=350, **blocked) as url:
            wait_for(lambda: ObservedEndpoint.memory._active is not None)
            response = ask(url)
            assert entered.exists() and response[0] == 504 and response[2]["code"] == "timeout", response
            with urlopen(url + "/v1/metrics", timeout=5) as scrape:
                assert b'triplebit_memory_explorer_requests_total{result="helper_timeout"} 1' in scrape.read()
            assert ask(url)[:2] == (200, "disk")
    print("PASS: resident paths match, simultaneous requests remain scoped, commit/stale fallback, cancel and deadline recover to disk")


if __name__ == "__main__":
    main()
