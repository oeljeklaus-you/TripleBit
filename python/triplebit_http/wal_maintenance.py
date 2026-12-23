"""Opt-in bounded background maintenance of a writable managed catalog."""
from threading import Event, Thread
import re
import subprocess


def validate_wal_maintenance(minimum, interval_ms, timeout_ms, *, dataset, updates, coordinated, graph_scoped, resident=False, publication_retry_ms=None, max_graphs_per_pass=None):
    if minimum is None:
        if interval_ms is not None or timeout_ms is not None or publication_retry_ms is not None or max_graphs_per_pass is not None:
            raise ValueError("automatic WAL maintenance timing requires a segment threshold")
        return None
    if not (dataset and updates and coordinated) or graph_scoped:
        raise ValueError("automatic WAL maintenance requires coordinated writable managed updates without graph-scoped credentials")
    if resident:
        raise ValueError("automatic WAL maintenance is not supported with the experimental resident explorer")
    interval_ms = 5000 if interval_ms is None else interval_ms
    timeout_ms = 30000 if timeout_ms is None else timeout_ms
    if type(minimum) is not int or not 2 <= minimum <= 2147483647:
        raise ValueError("automatic WAL maintenance segment threshold must be in 2..2147483647")
    if type(interval_ms) is not int or not 1000 <= interval_ms <= 3600000:
        raise ValueError("automatic WAL maintenance interval must be in 1000..3600000 ms")
    if type(timeout_ms) is not int or not 1000 <= timeout_ms <= 60000:
        raise ValueError("automatic WAL maintenance timeout must be in 1000..60000 ms")
    if publication_retry_ms is not None and (type(publication_retry_ms) is not int or not 1 <= publication_retry_ms <= 1000):
        raise ValueError("automatic WAL publication retry must be in 1..1000 ms")
    if max_graphs_per_pass is not None and (type(max_graphs_per_pass) is not int or not 1 <= max_graphs_per_pass <= 32):
        raise ValueError("automatic WAL graph cap must be in 1..32")
    return minimum, interval_ms, timeout_ms, publication_retry_ms, max_graphs_per_pass


class WalMaintenance:
    """One sequential opt-in worker; native publication and writer admission
    are authoritative. A refused/deferred command is never retried in a
    tight loop. A timeout may have published; later passes are idempotent.
    """

    def __init__(self, binary, snapshot, memory_mib, config, metrics):
        minimum, interval_ms, timeout_ms, publication_retry_ms, max_graphs_per_pass = config
        self.command = [str(binary), "dataset-checkpoint", str(snapshot), "--wal-only",
                        "--min-wal-segments", str(minimum), "--yield-to-writes",
                        "--memory-mib", str(memory_mib), "--timeout-ms", str(timeout_ms)]
        if publication_retry_ms is not None:
            self.command.extend(("--publication-retry-ms", str(publication_retry_ms)))
        if max_graphs_per_pass is not None:
            self.command.extend(("--max-graphs-per-pass", str(max_graphs_per_pass)))
        try:
            help_result = subprocess.run([str(binary), "--help"], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
            supported = any(b"dataset-checkpoint " in line and b"--wal-only" in line
                            and b"--yield-to-writes" in line and b"--timeout-ms" in line
                            and (publication_retry_ms is None or b"--publication-retry-ms" in line)
                            and (max_graphs_per_pass is None or b"--max-graphs-per-pass" in line)
                            for line in help_result.stdout.splitlines())
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError("cannot verify automatic WAL maintenance support in native CLI") from None
        if help_result.returncode or not supported:
            raise ValueError("native CLI does not support yielding, deadline-bounded WAL maintenance")
        self.interval = interval_ms / 1000
        self.timeout = timeout_ms / 1000 + 2
        self.metrics = metrics
        self._stop = Event()
        self._thread = Thread(target=self._run, name="triplebit-wal-maintenance", daemon=True)
        self._started = False

    def start(self):
        self.metrics.enable_wal_maintenance()
        self._thread.start()
        self._started = True

    def close(self):
        self._stop.set()
        # The executing native child is bounded by its deadline and the
        # subprocess watchdog. Do not leave a mutation running after close.
        if self._started:
            self._thread.join()

    def _run(self):
        while not self._stop.wait(self.interval):
            self.metrics.wal_maintenance_begin()
            outcome, count = "failed", 0
            try:
                result = subprocess.run(self.command, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        timeout=self.timeout)
                if result.returncode == 75:
                    outcome = "deferred"
                elif result.returncode == 0:
                    match = re.fullmatch(rb"compacted WAL\t([0-9]+) graphs\n", result.stdout)
                    if match is not None:
                        count = int(match.group(1))
                        outcome = "compacted" if count else "skipped"
            except subprocess.TimeoutExpired:
                outcome = "timeout"
            except (OSError, ValueError):
                pass
            finally:
                # Include refusal, timeout and subprocess failure as completed
                # observations; a scrape never sees an outcome without timing.
                self.metrics.wal_maintenance_result(outcome, count)
