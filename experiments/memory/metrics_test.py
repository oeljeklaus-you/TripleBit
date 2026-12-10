"""Verify read-only metrics alongside actual opt-in shortest-path traffic."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.request import urlopen

from http_worker_test import PRED, ask, serving, wait_for
from triplebit_http import memory_explorer


def metric(base, name, label=None):
    actual = scrape(base)
    key = "triplebit_memory_explorer_" + name
    if label:
        key += label
    return [int(row.split()[1]) for row in actual.splitlines() if row.split()[0] == key][0]


def scrape(base):
    with urlopen(base + "/v1/metrics", timeout=5) as response:
        return response.read().decode("ascii")


def main():
    cli, probe, worker = (Path(p).resolve() for p in sys.argv[1:4])
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "internal-snapshot-name"
        subprocess.run([probe, "verify", db], check=True)
        with serving(cli, db, False, dataset=True) as disk:
            expected = ask(disk)
            assert expected[:2] == (200, "disk")
            assert metric(disk, "state", '{state="disabled"}') == 1
            assert metric(disk, "index_budget_bytes") == 0
            assert metric(disk, "retirements_total", '{reason="version_changed"}') == 0
            assert metric(disk, "retirements_total", '{reason="helper_exited"}') == 0
            assert metric(disk, "requests_total", '{result="disabled"}') == 1
            # Scraping does not count as exploration traffic.
            assert metric(disk, "requests_total", '{result="disabled"}') == 1
        allow_ready = False

        class ControlledWorker(memory_explorer._Worker):
            def warmed(self):
                return allow_ready and super().warmed()

        with (patch.object(memory_explorer, "_Worker", ControlledWorker),
              serving(cli, db, False, dataset=True, memory_explorer=worker,
                      memory_predicate=PRED, memory_index_mib=2) as fast):
            wait_for(lambda: metric(fast, "state", '{state="building"}') == 1)
            assert metric(fast, "helpers", '{phase="building"}') == 1
            assert metric(fast, "index_budget_bytes") == 2 * 1024 * 1024
            for _ in range(10):
                assert ask(fast) == expected
                if metric(fast, "requests_total", '{result="not_ready"}') > 0:
                    break
            assert metric(fast, "requests_total", '{result="not_ready"}') > 0
            allow_ready = True
            wait_for(lambda: ask(fast) == (200, "memory", expected[2]))
            assert metric(fast, "state", '{state="ready"}') == 1
            assert metric(fast, "helpers", '{phase="active"}') == 1
            assert metric(fast, "builds_total", '{result="ready"}') == 1
            assert metric(fast, "requests_total", '{result="memory"}') >= 1
            assert ask(fast, scope="all")[:2] == (200, "disk")
            assert metric(fast, "requests_total", '{result="request_ineligible"}') == 1

            def declined():
                assert ask(fast, version="1-1")[0] == 409
                return metric(fast, "requests_total", '{result="helper_declined"}') > 0

            wait_for(declined)
            out = scrape(fast)
            assert PRED not in out and str(db) not in out and expected[2]["version"] not in out
    print("PASS: disabled/building/active metrics, exact routes, bounded labels and disk fallback parity")


if __name__ == "__main__":
    main()
