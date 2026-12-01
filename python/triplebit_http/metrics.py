"""Service counters for the loopback endpoint."""
from threading import Lock

import os
import resource
import sys
import time


class Metrics:
    bounds = (0.001, 0.005, 0.025, 0.1, 0.5, 1, 5, 30)

    def __init__(self):
        self._lock = Lock()
        self.started = time.monotonic()
        self.requests = self.errors = self.spill = self.workspace_peak = 0
        self.child_peak = 0
        self.rejected_connections = 0
        self.duration = 0.0
        self.buckets = [0] * len(self.bounds)

    def record(self, elapsed, status):
        with self._lock:
            self.requests += 1
            self.errors += status >= 400
            self.duration += elapsed
            for i, bound in enumerate(self.bounds):
                self.buckets[i] += elapsed <= bound

    def reject_connection(self):
        with self._lock:
            self.rejected_connections += 1

    def query_stats(self, workspace, spill, rss):
        with self._lock:
            self.child_peak = max(self.child_peak, rss)
            self.workspace_peak = max(self.workspace_peak, workspace)
            self.spill += spill

    def render(self, snapshot):
        wal_bytes = wal_segments = 0
        try:
            with os.scandir(str(snapshot) + ".wal") as entries:
                for entry in entries:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    try:
                        wal_bytes += entry.stat(follow_symlinks=False).st_size
                        wal_segments += entry.name.endswith(".txn")
                    except FileNotFoundError:
                        pass  # A concurrent checkpoint reclaimed this entry.
        except FileNotFoundError:
            pass
        with self._lock:
            return self._format(wal_bytes, wal_segments)

    def _format(self, wal_bytes, wal_segments):
        scale = 1 if sys.platform == "darwin" else 1024
        metrics = [
            ("rejected_connections_total", "counter", self.rejected_connections),
            ("requests_total", "counter", self.requests),
            ("errors_total", "counter", self.errors),
            ("uptime_seconds", "gauge", time.monotonic() - self.started),
            ("process_peak_rss_bytes", "gauge", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale),
            ("child_peak_rss_bytes", "gauge", max(self.child_peak, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * scale)),
            ("query_workspace_peak_bytes", "gauge", self.workspace_peak),
            ("query_spill_bytes_total", "counter", self.spill),
            ("wal_bytes", "gauge", wal_bytes),
            ("wal_segments", "gauge", wal_segments),
        ]
        lines = []
        for name, kind, value in metrics:
            lines.extend([f"# TYPE triplebit_{name} {kind}", f"triplebit_{name} {value}"])
        prefix = "triplebit_request_duration_seconds"
        lines.append(f"# TYPE {prefix} histogram")
        for bound, count in zip(self.bounds, self.buckets):
            lines.append(f'{prefix}_bucket{{le="{bound}"}} {count}')
        lines.extend([f'{prefix}_bucket{{le="+Inf"}} {self.requests}', f"{prefix}_sum {self.duration}",
                      f"{prefix}_count {self.requests}"])
        return ("\n".join(lines) + "\n").encode("ascii")
