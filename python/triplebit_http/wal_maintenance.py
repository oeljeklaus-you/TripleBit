"""Opt-in bounded background maintenance of a writable managed catalog."""
from threading import Event, Thread
import re
import subprocess


def validate_wal_maintenance(minimum, interval_ms, timeout_ms, *, dataset, updates, coordinated, graph_scoped, resident=False, publication_retry_ms=None, max_graphs_per_pass=None, allow_budget_skip=False, rotate_graphs=False):
    if type(allow_budget_skip) is not bool or (allow_budget_skip and max_graphs_per_pass is None):
        raise ValueError("automatic WAL budget skip requires a graph cap")
    if type(rotate_graphs) is not bool or (rotate_graphs and max_graphs_per_pass is None):
        raise ValueError("automatic WAL graph rotation requires a graph cap")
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
    return minimum, interval_ms, timeout_ms, publication_retry_ms, max_graphs_per_pass, allow_budget_skip, rotate_graphs


class WalMaintenance:
    """One sequential opt-in worker; native publication and writer admission
    are authoritative. A refused/deferred command is never retried in a
    tight loop. A timeout may have published; later passes are idempotent.
    """

    def __init__(self, binary, snapshot, memory_mib, config, metrics):
        minimum, interval_ms, timeout_ms, publication_retry_ms, max_graphs_per_pass, allow_budget_skip, rotate_graphs = config
        self.command = [str(binary), "dataset-checkpoint", str(snapshot), "--wal-only",
                        "--min-wal-segments", str(minimum), "--yield-to-writes",
                        "--memory-mib", str(memory_mib), "--timeout-ms", str(timeout_ms)]
        if publication_retry_ms is not None:
            self.command.extend(("--publication-retry-ms", str(publication_retry_ms)))
        if max_graphs_per_pass is not None:
            self.command.extend(("--max-graphs-per-pass", str(max_graphs_per_pass)))
        if allow_budget_skip:
            self.command.append("--allow-budget-skip")
        self.allow_budget_skip = allow_budget_skip
        self.max_graphs_per_pass = max_graphs_per_pass
        self.rotate_graphs = rotate_graphs
        self.graph_window_offset = 0
        try:
            help_result = subprocess.run([str(binary), "--help"], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
            supported = any(b"dataset-checkpoint " in line and b"--wal-only" in line
                            and b"--yield-to-writes" in line and b"--timeout-ms" in line
                            and (publication_retry_ms is None or b"--publication-retry-ms" in line)
                            and (max_graphs_per_pass is None or b"--max-graphs-per-pass" in line)
                            and (not allow_budget_skip or b"--allow-budget-skip" in line)
                            and (not rotate_graphs or b"--graph-window-offset" in line)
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
            outcome, count, skipped = "failed", 0, 0
            try:
                command = self.command
                if self.rotate_graphs:
                    command = [*command, "--graph-window-offset", str(self.graph_window_offset)]
                result = subprocess.run(command, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        timeout=self.timeout)
                if result.returncode == 75:
                    outcome = "deferred"
                elif result.returncode == 0:
                    pattern = rb"compacted WAL\t(?P<count>[0-9]{1,2}) graphs"
                    if self.allow_budget_skip:
                        pattern += rb"\t(?P<skipped>[0-9]{1,2}) budget-skipped"
                    if self.rotate_graphs:
                        pattern += rb"\t(?P<offset>[0-9]{1,20}) next-graph-offset"
                    match = re.fullmatch(pattern + rb"\n", result.stdout)
                    if match is not None:
                        candidate_count = int(match.group("count"))
                        candidate_skipped = int(match.group("skipped")) if self.allow_budget_skip else 0
                        candidate_offset = int(match.group("offset")) if self.rotate_graphs else 0
                        if (candidate_count + candidate_skipped <= (self.max_graphs_per_pass or 32)
                                and candidate_offset < 2**64):
                            count, skipped = candidate_count, candidate_skipped
                            self.graph_window_offset = candidate_offset
                            outcome = "compacted" if count else "budget_blocked" if skipped else "skipped"
            except subprocess.TimeoutExpired:
                outcome = "timeout"
            except (OSError, ValueError):
                pass
            finally:
                # Include refusal, timeout and subprocess failure as completed
                # observations; a scrape never sees an outcome without timing.
                self.metrics.wal_maintenance_result(outcome, count, skipped)
