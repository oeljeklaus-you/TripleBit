"""Service counters for the loopback endpoint."""
from collections import Counter
from threading import Lock

import os
import resource
import sys
import time

def process_peak_rss_bytes():
    """Return a self-process high water mark and whether Linux procfs supplied it."""
    if sys.platform.startswith("linux"):
        # getrusage(RUSAGE_SELF).ru_maxrss may retain the parent's pre-exec
        # high water mark when the service is launched from a large process.
        # VmHWM measures the current Linux process image since exec().
        try:
            with open("/proc/self/status", encoding="ascii", errors="replace") as status:
                for line in status:
                    if line.startswith("VmHWM:"):
                        fields = line.split()
                        if len(fields) == 3 and fields[2] == "kB" and fields[1].isascii() and fields[1].isdigit():
                            value = int(fields[1])
                            if value > 0:
                                return value * 1024, True
                        break
        except OSError:
            pass
    scale = 1 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale, False


class _Histogram:
    bounds = (0.001, 0.005, 0.025, 0.1, 0.5, 1, 5, 30)

    def __init__(self):
        self.count = 0
        self.total = 0.0
        self.buckets = [0] * len(self.bounds)

    def observe(self, elapsed):
        self.count += 1
        self.total += elapsed
        for i, bound in enumerate(self.bounds):
            self.buckets[i] += elapsed <= bound

    def samples(self, prefix, operation=None, maintenance_overlap=None):
        # The only labels supplied here are server-owned enum values.
        tags = [] if operation is None else [f'operation="{operation}"']
        if maintenance_overlap is not None:
            tags.append(f'maintenance_overlap="{str(maintenance_overlap).lower()}"')
        labels = ",".join(tags)
        suffix = "" if not labels else "{" + labels + "}"
        bucket_labels = "" if not labels else labels + ","
        for bound, count in zip(self.bounds, self.buckets):
            yield f'{prefix}_bucket{{{bucket_labels}le="{bound}"}} {count}'
        yield f'{prefix}_bucket{{{bucket_labels}le="+Inf"}} {self.count}'
        yield f"{prefix}_sum{suffix} {self.total}"
        yield f"{prefix}_count{suffix} {self.count}"


# Fixed labels only: never derive a label from query text, request IDs or
# raw engine errors. Slow observations are a subset of completions.
SPARQL_OUTCOMES = ("success", "timeout", "cancelled", "memory_budget",
                   "result_too_large", "invalid_request", "conflict",
                   "unavailable", "internal_error", "disconnect")
SPARQL_SLOW_SECONDS = 1


class Metrics:
    def __init__(self, recorded_min_free_bytes=None, recorded_receipt_warning_slots=None, recorded_cold_warning_segments=None):
        self._lock = Lock()
        self.recorded_min_free_bytes = recorded_min_free_bytes
        self.recorded_receipt_warning_slots = recorded_receipt_warning_slots
        self.recorded_cold_warning_segments = recorded_cold_warning_segments
        self.recorded_storage_refusals = Counter()
        self.started = time.monotonic()
        self.requests = self.errors = self.spill = self.workspace_peak = 0
        self.child_peak = 0
        self.rejected_connections = 0
        self.header_timeouts = 0
        self.request_duration = _Histogram()
        self.sparql_completions = {(operation, outcome): 0
                                   for operation in ("read", "update") for outcome in SPARQL_OUTCOMES}
        self.sparql_slow_completions = dict.fromkeys(self.sparql_completions, 0)
        self.worker_queue = {operation: _Histogram() for operation in ("read", "update")}
        self.worker_duration = {operation: _Histogram() for operation in ("read", "update")}
        self.worker_wal_overlap_duration = {
            (operation, overlap): _Histogram()
            for operation in ("read", "update") for overlap in (False, True)}
        self.memory_requests = Counter()
        self.wal_maintenance_enabled = False
        self.wal_maintenance_runs = Counter()
        self.wal_maintenance_graphs = 0
        self.wal_maintenance_budget_skipped = 0
        self.wal_maintenance_sequence = 0
        self.wal_maintenance_started_at = None
        self.wal_maintenance_duration = _Histogram()

    def record(self, elapsed, status):
        with self._lock:
            self.requests += 1
            self.errors += status >= 400
            self.request_duration.observe(elapsed)

    def sparql_completion(self, update, outcome, elapsed):
        key = ("update" if update else "read", outcome)
        with self._lock:
            # Unknown caller supplied values must not create new series.
            self.sparql_completions[key] += 1
            if elapsed >= SPARQL_SLOW_SECONDS:
                self.sparql_slow_completions[key] += 1

    def protocol_worker_start(self):
        # A sequence, not merely the active gauge at finish, detects
        # maintenance that both starts and ends during a worker call.
        with self._lock:
            return (time.monotonic(), self.wal_maintenance_sequence,
                    self.wal_maintenance_started_at is not None)

    def protocol_worker_stats(self, update, queued_at, observation):
        operation = "update" if update else "read"
        started, sequence, active = observation
        # All observations for a finished invocation are published together.
        # The overlap window excludes time before native dispatch.
        with self._lock:
            duration = time.monotonic() - started
            overlap = active or sequence != self.wal_maintenance_sequence
            self.worker_queue[operation].observe(started - queued_at)
            self.worker_duration[operation].observe(duration)
            self.worker_wal_overlap_duration[operation, overlap].observe(duration)

    def reject_connection(self):
        with self._lock:
            self.rejected_connections += 1

    def header_timeout(self):
        with self._lock:
            self.header_timeouts += 1

    def query_stats(self, workspace, spill, rss):
        with self._lock:
            self.child_peak = max(self.child_peak, rss)
            self.workspace_peak = max(self.workspace_peak, workspace)
            self.spill += spill

    def memory_decision(self, result):
        with self._lock:
            self.memory_requests[result] += 1

    def enable_wal_maintenance(self):
        with self._lock:
            self.wal_maintenance_enabled = True

    def wal_maintenance_begin(self):
        with self._lock:
            if not self.wal_maintenance_enabled or self.wal_maintenance_started_at is not None:
                raise RuntimeError("WAL maintenance requires one enabled worker")
            self.wal_maintenance_sequence += 1
            self.wal_maintenance_started_at = time.monotonic()

    def wal_maintenance_result(self, result, graphs=0, budget_skipped=0):
        with self._lock:
            if self.wal_maintenance_started_at is None:
                raise RuntimeError("WAL maintenance has no active attempt")
            if result not in ("compacted", "skipped", "deferred", "failed", "timeout", "budget_blocked"):
                raise ValueError("unknown WAL maintenance result")
            self.wal_maintenance_duration.observe(time.monotonic() - self.wal_maintenance_started_at)
            self.wal_maintenance_started_at = None
            self.wal_maintenance_runs[result] += 1
            self.wal_maintenance_graphs += graphs
            self.wal_maintenance_budget_skipped += budget_skipped

    def recorded_storage_refusal(self, reason):
        # Count only typed, pre-application native recorded-write refusals.
        if reason not in ("reserve", "probe_unavailable"):
            raise ValueError("unknown recorded storage refusal")
        with self._lock:
            self.recorded_storage_refusals[reason] += 1

    @staticmethod
    def storage_capacity(snapshot):
        # Free blocks available to this service account, not root-reserved
        # blocks or a promise that a future transaction will fit.
        try:
            info = os.statvfs(snapshot)
            if info.f_frsize <= 0 or not 0 <= info.f_bavail <= info.f_blocks:
                return None
            result = {"total_bytes": info.f_blocks * info.f_frsize,
                      "available_bytes": info.f_bavail * info.f_frsize}
            if info.f_files > 0 and 0 <= info.f_favail <= info.f_files:
                result["total_inodes"] = info.f_files
                result["available_inodes"] = info.f_favail
            return result
        except (OSError, AttributeError):
            return None

    def render(self, snapshot, memory=None, audit=None, managed_metadata=None, *, receipt_capacity=False):
        wal_bytes = wal_segments = 0
        if managed_metadata is None:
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
        storage = self.storage_capacity(snapshot)
        with self._lock:
            return self._format(wal_bytes, wal_segments, memory, audit, managed_metadata, storage, receipt_capacity)

    def _format(self, wal_bytes, wal_segments, memory, audit, managed_metadata, storage, receipt_capacity=False):
        scale = 1 if sys.platform == "darwin" else 1024
        self_peak, self_peak_procfs = process_peak_rss_bytes()
        metrics = [
            ("rejected_connections_total", "counter", self.rejected_connections),
            ("request_header_timeouts_total", "counter", self.header_timeouts),
            ("requests_total", "counter", self.requests),
            ("errors_total", "counter", self.errors),
            ("uptime_seconds", "gauge", time.monotonic() - self.started),
            ("process_peak_rss_bytes", "gauge", self_peak),
            ("process_peak_rss_procfs_observed", "gauge", int(self_peak_procfs)),
            ("child_peak_rss_bytes", "gauge", max(self.child_peak, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * scale)),
            ("query_workspace_peak_bytes", "gauge", self.workspace_peak),
            ("query_spill_bytes_total", "counter", self.spill),
            ("wal_bytes", "gauge", wal_bytes),
            ("wal_segments", "gauge", wal_segments),
        ]
        metrics.append(("storage_capacity_observed", "gauge", int(storage is not None)))
        if storage is not None:
            metrics.extend(("storage_" + name, "gauge", value) for name, value in storage.items())
        reserve = self.recorded_min_free_bytes
        metrics.append(("recorded_storage_reserve_configured", "gauge", int(reserve is not None)))
        if reserve is not None:
            metrics.extend([
                ("recorded_storage_reserve_bytes", "gauge", reserve),
                ("recorded_storage_reserve_observed", "gauge", int(storage is not None)),
            ])
            if storage is not None:
                available = storage["available_bytes"]
                metrics.extend([
                    ("recorded_storage_below_reserve", "gauge", int(available < reserve)),
                    ("recorded_storage_headroom_bytes", "gauge", max(0, available - reserve)),
                    ("recorded_storage_shortfall_bytes", "gauge", max(0, reserve - available)),
                ])
        metrics.append(("managed_catalog_enabled", "gauge", int(managed_metadata is not None)))
        if managed_metadata is not None:
            observed = managed_metadata["status"] == "ready"
            metrics.append(("managed_metadata_observed", "gauge", int(observed)))
            metrics.append(("managed_metadata_throttled", "gauge",
                            int(managed_metadata.get("reason") == "scrape_throttled")))
            # A busy or failed metadata probe is unknown, never zero WAL.
            if observed:
                metrics.extend([
                    ("managed_graphs", "gauge", managed_metadata["graphs"]),
                    ("managed_named_graphs", "gauge", managed_metadata["named_graphs"]),
                    ("managed_wal_segments", "gauge", managed_metadata["wal_segments"]),
                ])
        metrics.append(("recorded_receipt_capacity_enabled", "gauge", int(receipt_capacity)))
        if receipt_capacity:
            usage = managed_metadata.get("receipt_usage") if managed_metadata and managed_metadata["status"] == "ready" else None
            metrics.append(("recorded_receipt_capacity_observed", "gauge", int(usage is not None)))
            warning_slots = self.recorded_receipt_warning_slots
            if warning_slots is not None:
                metrics.append(("recorded_receipt_warning_slots", "gauge", warning_slots))
            if usage is not None:
                metrics.extend(("recorded_receipt_" + name, "gauge", usage[name])
                               for name in ("used", "limit", "remaining"))
                metrics.append(("recorded_receipt_capacity_exhausted", "gauge", int(usage["remaining"] == 0)))
                if warning_slots is not None:
                    metrics.append(("recorded_receipt_warning", "gauge", int(usage["remaining"] <= warning_slots)))
        if receipt_capacity and self.recorded_cold_warning_segments is not None:
            cold = managed_metadata.get("cold_headroom") if managed_metadata and managed_metadata["status"] == "ready" else None
            threshold = self.recorded_cold_warning_segments
            metrics.extend([("recorded_cold_segment_warning_threshold", "gauge", threshold),
                            ("recorded_cold_segment_metadata_observed", "gauge", int(cold is not None))])
            if cold is not None:
                metrics.extend(("recorded_cold_" + name, "gauge", cold[name])
                               for name in ("segments_used", "segments_limit", "segments_remaining"))
                metrics.append(("recorded_cold_segment_warning", "gauge", int(cold["segments_remaining"] <= threshold)))
        metrics.append(("authorization_audit_enabled", "gauge", int(audit is not None)))
        if audit is not None:
            metrics.extend([
                ("authorization_audit_records_total", "counter", audit["records"]),
                ("authorization_audit_recorded_bytes", "gauge", audit["bytes"]),
                ("authorization_audit_limit_configured", "gauge", int(audit["limit"] is not None)),
            ])
            if audit["limit"] is not None:
                metrics.extend([
                    ("authorization_audit_limit_bytes", "gauge", audit["limit"]),
                    ("authorization_audit_remaining_bytes", "gauge", audit.get("remaining", audit["limit"] - audit["bytes"])),
                ])
            if "segments" in audit:
                metrics.extend([
                    ("authorization_audit_segments", "gauge", audit["segments"]),
                    ("authorization_audit_segment_limit", "gauge", audit["segment_limit"]),
                    ("authorization_audit_segment_bytes", "gauge", audit["segment_bytes"]),
                    ("authorization_audit_segment_byte_limit", "gauge", audit["segment_byte_limit"]),
                ])
        lines = []
        for name, kind, value in metrics:
            lines.extend([f"# TYPE triplebit_{name} {kind}", f"triplebit_{name} {value}"])
        prefix = "triplebit_recorded_storage_refusals_total"
        lines.append(f"# TYPE {prefix} counter")
        lines.extend(f'{prefix}{{reason="{reason}"}} {self.recorded_storage_refusals[reason]}'
                     for reason in ("reserve", "probe_unavailable"))
        prefix = "triplebit_request_duration_seconds"
        lines.append(f"# TYPE {prefix} histogram")
        lines.extend(self.request_duration.samples(prefix))
        lines.extend(["# TYPE triplebit_sparql_slow_threshold_seconds gauge",
                      f"triplebit_sparql_slow_threshold_seconds {SPARQL_SLOW_SECONDS}"])
        for name, counts in (("completions", self.sparql_completions),
                             ("slow_completions", self.sparql_slow_completions)):
            prefix = f"triplebit_sparql_{name}_total"
            lines.append(f"# TYPE {prefix} counter")
            lines.extend(f'{prefix}{{operation="{operation}",outcome="{outcome}"}} {count}'
                         for (operation, outcome), count in counts.items())
        for stage, histograms in (("queue", self.worker_queue), ("duration", self.worker_duration)):
            prefix = f"triplebit_protocol_worker_{stage}_seconds"
            lines.append(f"# TYPE {prefix} histogram")
            for operation, histogram in histograms.items():
                lines.extend(histogram.samples(prefix, operation))
        prefix = "triplebit_protocol_worker_wal_overlap_duration_seconds"
        lines.append(f"# TYPE {prefix} histogram")
        for (operation, overlap), histogram in self.worker_wal_overlap_duration.items():
            lines.extend(histogram.samples(prefix, operation, overlap))
        # Fixed label values only; never attach paths, terms, graph names or version tokens.
        memory = memory or {"state": "disabled", "budget": 0, "helpers": {}, "builds": {}, "retirements": {}}
        mem = "triplebit_memory_explorer"
        lines.extend([f"# TYPE {mem}_state gauge",
                      *[f'{mem}_state{{state="{state}"}} {int(memory["state"] == state)}'
                        for state in ("disabled", "waiting", "building", "ready", "backoff")],
                      f"# TYPE {mem}_index_budget_bytes gauge", f'{mem}_index_budget_bytes {memory["budget"]}',
                      f"# TYPE {mem}_helpers gauge",
                      *[f'{mem}_helpers{{phase="{phase}"}} {memory["helpers"].get(phase, 0)}'
                        for phase in ("active", "building", "retired")],
                      f"# TYPE {mem}_builds_total counter",
                      *[f'{mem}_builds_total{{result="{outcome}"}} {memory["builds"].get(outcome, 0)}'
                        for outcome in ("ready", "budget_rejected", "failed", "timeout", "superseded")],
                      f"# TYPE {mem}_retirements_total counter",
                      *[f'{mem}_retirements_total{{reason="{reason}"}} {memory["retirements"].get(reason, 0)}'
                        for reason in ("version_changed", "helper_exited")],
                      f"# TYPE {mem}_requests_total counter",
                      *[f'{mem}_requests_total{{result="{outcome}"}} {self.memory_requests[outcome]}'
                        for outcome in ("disabled", "memory", "request_ineligible", "helper_busy", "not_ready",
                                        "helper_declined", "helper_error", "helper_timeout")]])
        wal = "triplebit_managed_wal_maintenance"
        lines.extend([f"# TYPE {wal}_enabled gauge",
                      f"{wal}_enabled {int(self.wal_maintenance_enabled)}",
                      f"# TYPE {wal}_active gauge",
                      f"{wal}_active {int(self.wal_maintenance_started_at is not None)}",
                      f"# TYPE {wal}_runs_total counter",
                      *[f'{wal}_runs_total{{result="{outcome}"}} {self.wal_maintenance_runs[outcome]}'
                        for outcome in ("compacted", "skipped", "deferred", "failed", "timeout", "budget_blocked")],
                      f"# TYPE {wal}_graphs_compacted_total counter",
                      f"{wal}_graphs_compacted_total {self.wal_maintenance_graphs}",
                      f"# TYPE {wal}_graphs_budget_skipped_total counter",
                      f"{wal}_graphs_budget_skipped_total {self.wal_maintenance_budget_skipped}"])
        prefix = f"{wal}_duration_seconds"
        lines.append(f"# TYPE {prefix} histogram")
        lines.extend(self.wal_maintenance_duration.samples(prefix))
        return ("\n".join(lines) + "\n").encode("ascii")
