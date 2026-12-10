"""Run installed native binaries and the matching source service on a disposable catalog."""
from contextlib import contextmanager
import json
from pathlib import Path
import select
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlencode
from urllib.request import urlopen


PREDICATE = "urn:knows"
REQUEST = "/v1/shortest-path?" + urlencode({
    "source": "urn:alice", "target": "urn:carol", "predicate": PREDICATE,
})


def command(cli, operation, catalog, update=None):
    args = [cli, operation, catalog] + (["-"] if update is not None else [])
    subprocess.run(args, input=update, text=True, check=True, timeout=15)


@contextmanager
def service(cli, catalog, worker=None, *, python=None, graph=None, predicates=(PREDICATE,)):
    # Isolate an independently installed old wheel from the candidate's PYTHONPATH.
    launcher = [str(python), "-I"] if python is not None else [sys.executable]
    args = launcher + ["-m", "triplebit_http.server", str(catalog),
            "--binary", str(cli), "--dataset", "--port", "0"]
    if worker is not None:
        args += ["--memory-explorer", str(worker), "--memory-explorer-mib", "2"]
        for predicate in predicates:
            args += ["--memory-explorer-predicate", predicate]
        if graph is not None:
            args += ["--memory-explorer-graph", graph]
    with subprocess.Popen(args, stdout=subprocess.PIPE, text=True) as process:
        try:
            readable, _, _ = select.select([process.stdout], [], [], 15)
            url = process.stdout.readline().strip() if readable else ""
            if not url.startswith("http://127.0.0.1:"):
                raise AssertionError("The service did not start on loopback")
            yield url
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise AssertionError("The service did not stop after its normal interrupt")


def path(url, request=REQUEST):
    with urlopen(url + request, timeout=4) as response:
        return response.headers["X-TripleBit-Exploration-Backend"], json.load(response)


def warmed(url, expected, request=REQUEST):
    for _ in range(100):
        target, payload = path(url, request)
        assert target in {"disk", "memory"} and payload == expected
        if target == "memory":
            return
        time.sleep(0.05)
    raise AssertionError("The installed worker never served a resident read")


def main():
    disk_prefix, opt_in_prefix = map(Path, sys.argv[1:])
    disk_cli = disk_prefix / "bin/triplebit"
    opt_in_cli = opt_in_prefix / "bin/triplebit"
    relative_worker = Path("libexec/triplebit/memory_worker")
    worker = opt_in_prefix / relative_worker
    assert not (disk_prefix / relative_worker).exists(), "Default install must not include the helper"
    assert worker.is_file() and worker.stat().st_mode & 0o111
    assert not (opt_in_prefix / "bin/memory_worker").exists(), "Do not publish the private helper on PATH"

    with TemporaryDirectory(prefix="triplebit-resident-install-") as work:
        catalog = Path(work) / "durable catalog"
        command(disk_cli, "dataset-create", catalog)
        command(disk_cli, "dataset-update", catalog, """
            INSERT DATA { <urn:alice> <urn:knows> <urn:bob> .
                          <urn:bob> <urn:knows> <urn:carol> . }""")
        with service(disk_cli, catalog) as url:
            route, expected = path(url)
            assert route == "disk" and len(expected["edges"]) == 2

        # Installing the helper does not turn it on. Opt in only at start.
        with service(opt_in_cli, catalog) as url:
            assert path(url) == ("disk", expected)
        with service(opt_in_cli, catalog, worker) as url:
            warmed(url, expected)
            command(opt_in_cli, "dataset-update", catalog,
                    "INSERT DATA { <urn:alice> <urn:knows> <urn:carol> . }")
            _, newer = path(url)
            assert newer["version"] != expected["version"] and len(newer["edges"]) == 1
            warmed(url, newer)

        # Revert only the optional start flags; reuse the WAL-backed catalog.
        with service(opt_in_cli, catalog) as url:
            assert path(url) == ("disk", newer)
        command(disk_cli, "dataset-verify", catalog)

    print("PASS: default install, optional installed worker, WAL refresh, disk-only restart and verification")


if __name__ == "__main__":
    main()
