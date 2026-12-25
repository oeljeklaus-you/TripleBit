"""First bounded, entirely fictional heterogeneous application workload.

128 orders: separate smoke (12 writes, 80 measured reads).
4096 orders: fixed first qualification (120 writes, 1200 measured reads).
No real business inputs/credentials, external downloads, retries or product
configuration changes. Linux/glibc operator-specific resource envelope.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from contextlib import closing
from itertools import zip_longest
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock
from time import monotonic, perf_counter_ns

from bsbm_reads import term
from business_workload_model import Model, GRAPH_NAMES, CATALOG, SHIPPING, AUDIT, QUERY_CLASSES, typed_bag
from managed_http_pilot import Pilot, digest, sorted_hash, MIB, MIN_FREE, CLI_CAP, DISK_CAP, RSS_CAP, VERSION

ROOT = Path(__file__).resolve().parents[1]
JSON_RESULTS = "application/sparql-results+json"
JSON = "application/json"


def decoded(payload, ordered):
    data = json.loads(payload)
    cols = data["head"]["vars"]
    assert len(cols) == len(set(cols)) and cols
    raw = data["results"]["bindings"]
    assert all(set(row) <= set(cols) for row in raw)
    return typed_bag(cols, (tuple(term(row.get(c)) for c in cols) for row in raw), ordered)


def signature(value):
    columns, bag, ordered = value
    # Stable signature with explicit row multiplicities and unbound values.
    rows = sorted(((json.dumps(row, ensure_ascii=True, separators=(",", ":")), n) for row, n in bag.items()))
    raw = json.dumps((columns, rows, ordered), ensure_ascii=True, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


class Business(Pilot):
    def __init__(self, binary, work, logs, out, server_cpus, orders, namespace):
        super().__init__(binary, None, work, logs, out, server_cpus,
                         operator_environment={**os.environ, "MALLOC_ARENA_MAX": "2"}, id_namespace=namespace)
        self.orders = orders
        self.writes = 12 if orders == 128 else 120
        self.per_reader = 20 if orders == 128 else 300
        self.results = []
        self.written = []
        self.results_lock = Lock()
        self.writer_ended = Event()
        self.writer_finished_ns = None
        self.model = None

    def receipt(self, url, id, absent=False):
        status, _, raw, ns = self.request(url, "GET", "/v1/write-receipts/" + id, "write", headers={"Accept": JSON})
        data = json.loads(raw)
        if absent:
            assert status == 404 and data["code"] == "receipt_not_observed", data
            return None, ns
        assert status == 200 and data["status"] == "committed" and data["request_id"] == id, data
        assert VERSION.fullmatch(data["previous_version"]) and VERSION.fullmatch(data["committed_version"]), data
        assert data["previous_version"] != data["committed_version"]
        assert (data["inserted"], data["deleted"]) == (4, 0), data
        return data, ns

    def metadata(self, url):
        status, _, raw, ns = self.request(url, "GET", "/v1/graphs", "read", headers={"Accept": JSON})
        data = json.loads(raw)
        assert status == 200 and set(data["graphs"]) == set(GRAPH_NAMES) and data["next_offset"] is None, data
        assert VERSION.fullmatch(data["version"]), data
        return data["version"], ns

    def read(self, url, oracle, shape, anchor, low, *, reader, index, phase):
        query = self.model.query(shape, anchor, low)
        qhash = sha256(query.encode()).hexdigest()
        started = perf_counter_ns()
        try:
            status, headers, raw, wire_ns = self.request(url, "POST", "/v1/sparql", "read", body=query.encode(),
                headers={"Content-Type": "application/sparql-query", "Accept": JSON_RESULTS})
            ended = perf_counter_ns()
            if status != 200 or headers.get_content_type() != JSON_RESULTS:
                self.record("unexpected_read_status", shape=shape, reader=reader, index=index, phase=phase,
                            status=status, wire_ns=wire_ns, body=raw[:512].decode("utf-8", "replace"))
                raise RuntimeError(("read status", status, shape, reader, index))
            actual = decoded(raw, shape in ("range", "group"))
            if shape == "audit":
                # Both UNION branches must present an exact contiguous prefix
                # of the 1 transaction/4 triples per accepted event model.
                count = sum(actual[1].values())
                assert count % 2 == 0 and 0 <= count // 2 <= self.writes
                prefix = count // 2
                expected = self.model.audit_truth(prefix)
            else:
                prefix = None
                expected = self.model.sql(oracle, shape, anchor, low)
            actual_sig, expected_sig = signature(actual), signature(expected)
            if actual != expected:
                self.record("semantic_mismatch", phase=phase, shape=shape, reader=reader, index=index,
                            anchor=anchor, low=low, query=query, query_sha256=qhash,
                            actual=actual_sig, expected=expected_sig, actual_rows=sum(actual[1].values()),
                            expected_rows=sum(expected[1].values()), actual_sample=str(actual)[:1500],
                            expected_sample=str(expected)[:1500])
                raise AssertionError(("exact RDF mismatch", shape, reader, index))
            row = dict(phase=phase, reader=reader, index=index, shape=shape, anchor=anchor, low=low,
                       query_sha256=qhash, prefix=prefix, wire_ns=wire_ns, start_ns=started, end_ns=ended,
                       response_bytes=len(raw), rows=sum(actual[1].values()), result_sha256=actual_sig)
            self.record("read", **row)
            if phase == "measured":
                with self.results_lock: self.results.append(row)
            return prefix
        except BaseException as error:
            self.record("read_failed", shape=shape, reader=reader, index=index, phase=phase,
                        query_sha256=qhash, anchor=anchor, low=low, exception=type(error).__name__)
            self.abort.set()
            raise

    def accept(self, url, i, token):
        identifier = self.id(i)
        body = self.model.update(i)
        started = perf_counter_ns()
        status, _, raw, wire_ns = self.post(url, identifier, token, body)
        post_end = perf_counter_ns()
        if status != 204 or raw:
            self.record("unexpected_write_status", index=i, request_id=identifier, status=status, wire_ns=wire_ns,
                        body=raw[:512].decode("utf-8", "replace"))
            raise RuntimeError(f"unexpected fenced write status {status}")
        receipt, read_ns = self.receipt(url, identifier)
        ended = perf_counter_ns()
        assert receipt["previous_version"] == token, receipt
        row = dict(index=i, wire_ns=wire_ns, receipt_wire_ns=read_ns, start_ns=started, post_end_ns=post_end,
                   end_ns=ended, body_sha256=sha256(body.encode()).hexdigest(), receipt=receipt)
        self.record("write", **row)
        self.written.append(row)
        return receipt

    def prewrite(self, url, initial, stale_version):
        # Known stale write + four exact query types concurrently, no native
        # accepted writes yet. No adaptive resource or query fallback.
        assert initial != stale_version
        barrier = Barrier(5, timeout=8)
        def reader(i):
            with closing(sqlite3.connect(self.model.path)) as oracle:
                barrier.wait()
                self.read(url, oracle, QUERY_CLASSES[i], 0, 0, reader=i, index=-1, phase="prewrite")
        def stale():
            barrier.wait()
            s, _, raw, ns = self.post(url, self.id(self.writes + 1), stale_version, self.model.update(self.writes + 1))
            error = json.loads(raw)
            assert (s, error["code"], error["write_outcome"]) == (409, "stale_write_catalog", "not_committed"), error
            self.receipt(url, self.id(self.writes + 1), absent=True)
            self.record("prewrite_stale", status=s, receipt_absent=True, wire_ns=ns)
        with ThreadPoolExecutor(max_workers=5) as pool:
            jobs = [pool.submit(reader, i) for i in range(4)] + [pool.submit(stale)]
            for job in jobs: job.result(timeout=self.remaining())
        with closing(sqlite3.connect(self.model.path)) as oracle:
            assert self.read(url, oracle, "audit", 0, 0, reader=-1, index=-1, phase="prewrite") == 0
            # Defined missing-key checks (before mixed measurement).
            for shape in QUERY_CLASSES[:4]:
                self.read(url, oracle, shape, max(self.orders, 128) + 1, 0, reader=-1, index=-2, phase="prewrite")
        assert self.metadata(url)[0] == initial and self.usage(url)["used"] == 0

    def mixed(self, url, initial):
        barrier = Barrier(5, timeout=8)
        start = perf_counter_ns()
        def writer():
            token = initial
            try:
                barrier.wait()
                for i in range(self.writes):
                    if self.abort.is_set(): raise RuntimeError("mixed aborted")
                    self.remaining()
                    token = self.accept(url, i, token)["committed_version"]
                self.writer_finished_ns = perf_counter_ns()
                return token
            except BaseException:
                self.abort.set()
                raise
            finally:
                self.writer_ended.set()
        def reader(lane):
            # Separate per-thread read connections, independent SQL oracle.
            try:
                with closing(sqlite3.connect(self.model.path)) as oracle:
                    barrier.wait()
                    for index in range(self.per_reader):
                        if self.abort.is_set(): raise RuntimeError("mixed aborted")
                        shape, anchor, low = self.model.parameters(lane, index)
                        self.read(url, oracle, shape, anchor, low, reader=lane, index=index, phase="measured")
            except BaseException:
                self.abort.set()
                raise
        with ThreadPoolExecutor(max_workers=5) as pool:
            wf = pool.submit(writer)
            rf = [pool.submit(reader, i) for i in range(4)]
            final = wf.result(timeout=self.remaining())
            for job in rf: job.result(timeout=self.remaining())
        assert len(self.written) == self.writes and len(self.results) == 4 * self.per_reader
        chain = [r["receipt"] for r in self.written]
        assert [r["previous_version"] for r in chain] == [initial] + [r["committed_version"] for r in chain[:-1]]
        assert all(r["prefix"] is None or r["prefix"] <= self.writes for r in self.results)
        assert self.writer_finished_ns is not None
        overlaps = sum(r["start_ns"] < self.writer_finished_ns and r["end_ns"] > self.written[0]["start_ns"] for r in self.results)
        after = sum(r["start_ns"] >= self.writer_finished_ns for r in self.results)
        self.record("mixed_summary", reads=len(self.results), writes=len(self.written), read_overlap=overlaps,
                    read_post_writer=after, read_pre_writer=len(self.results)-overlaps-after,
                    writer_start_ns=self.written[0]["start_ns"], writer_end_ns=self.writer_finished_ns,
                    elapsed_ns=perf_counter_ns()-start, version=final)
        return final, chain

    def controls(self, url, initial, final, chain):
        # Newly generated stale ID cannot commit; explicit same-ID replay is
        # only the deliberate idempotency control, not retry of a failed call.
        stale_id = self.id(self.writes + 2)
        status, _, raw, ns = self.post(url, stale_id, initial, self.model.update(self.writes + 2))
        error = json.loads(raw)
        assert (status, error["code"], error["write_outcome"]) == (409,"stale_write_catalog","not_committed"),error
        self.receipt(url, stale_id, absent=True)
        self.record("stale_control", status=status, absent_receipt=True, wire_ns=ns)
        status, _, raw, ns = self.post(url, self.id(0), initial, self.model.update(0))
        assert status == 204 and not raw
        recovered, _ = self.receipt(url, self.id(0))
        assert recovered == chain[0]
        status, _, raw, ns2 = self.post(url, self.id(0), initial, self.model.update(self.writes+3))
        assert status == 409 and json.loads(raw)["code"] == "write_request_mismatch"
        use = self.usage(url)
        assert use["used"] == self.writes and use["version"] == final
        assert self.metadata(url)[0] == final
        with closing(sqlite3.connect(self.model.path)) as oracle:
            assert self.read(url,oracle,"audit",0,0,reader=-1,index=-1,phase="postwrite") == self.writes
        self.record("replay_control", exact_receipt=True, replay_wire_ns=ns, changed_body_status=status,
                    changed_body_wire_ns=ns2, accepted=use["used"], final_version=final)

    def compare_export(self, actual_path, actual, expected_path, expected, tag):
        if actual != expected:
            pairs = []
            with actual_path.open("rb") as left, expected_path.open("rb") as right:
                for i, (a, b) in enumerate(zip_longest(left,right)):
                    if a != b:
                        pairs.append(dict(row=i, actual=repr(a)[:512], expected=repr(b)[:512]))
                        if len(pairs) == 5: break
            self.record("export_mismatch", tag=tag, actual=actual, expected=expected, first_differences=pairs)
            raise AssertionError(("full RDF export mismatch",tag,actual,expected))

    def execute(self):
        started = monotonic()
        self.model = Model(self.work, self.orders)
        try:
            paths, source, counts = self.model.seed()
            frozen_source = digest(source)
            manifest = {str(g): digest(path) for g,path in paths.items()}
            schedule=[(lane,index,*self.model.parameters(lane,index)) for lane in range(4) for index in range(self.per_reader)]
            self.record("schedule", samples=len(schedule), classes=dict(Counter(row[2] for row in schedule)),
                        schedule_sha256=sha256(json.dumps(schedule,separators=(",",":" )).encode()).hexdigest())
            self.record("fixture", **self.model.stats, source_sha256=frozen_source, graph_nt_sha256=manifest,
                        graph_counts={str(g):n for g,n in counts.items()}, total=sum(counts.values()))
            self.cli("dataset-create", self.db)
            self.cli("dataset-update", self.db, "-", body=(" ; ".join(f"CREATE GRAPH <{g}>" for g in (CATALOG,SHIPPING,AUDIT))).encode())
            script = "BEGIN GRAPH EDITS\n" + "".join(f"INSERT {'DEFAULT' if g is None else '<'+g+'>'} {paths[g].name}\n" for g in (None,CATALOG,SHIPPING)) + "COMMIT\n"
            import_started = monotonic()
            self.cli("dataset-transaction", self.db, "-", "--graph-memory-mib", "8", body=script.encode(), timeout=90)
            import_elapsed = monotonic()-import_started
            checkpoint_started=monotonic()
            self.cli("dataset-checkpoint", self.db, "--memory-mib", "8", timeout=90)
            checkpoint_elapsed=monotonic()-checkpoint_started
            info = self.info()
            assert {g["graph"]:g["triples"] for g in info["graphs"]} == counts, info
            assert all(g["wal_segments"] == 0 for g in info["graphs"]), info
            # Independent generator/model NQ sort versus reopened native export.
            expected = self.work / "seed.sorted.nq"
            self.run("sort", "-S", "16M", "-T", self.work, "-o", expected, source)
            actual_path, actual = self.export("initial", info["version"])
            self.compare_export(actual_path,actual,expected,sorted_hash(expected),"initial")
            assert actual[0] == sum(counts.values())
            self.record("seed_verified", rows=actual[0], sorted_sha256=actual[1], import_s=import_elapsed,
                        checkpoint_s=checkpoint_elapsed, setup_elapsed_s=monotonic()-started,
                        setup_child_ru_maxrss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
            stale_version = info["version"]
            self.cli("dataset-write-receipt-policy", self.db, "--require-fenced", "--expect-version", stale_version)
            initial = self.info()["version"]
            initial_head = digest(self.db/"HEAD")
            with self.server(512, 2, "business-512") as url:
                self.prewrite(url, initial, stale_version)
                assert digest(self.db/"HEAD") == initial_head
                final, chain = self.mixed(url, initial)
                self.controls(url, initial, final, chain)
            info = self.info()
            assert info["version"] == final
            expected_counts = dict(counts)
            expected_counts[None] += self.writes
            expected_counts[AUDIT] += self.writes * 3
            assert {g["graph"]:g["triples"] for g in info["graphs"]} == expected_counts, info
            path = self.model.snapshot(self.writes)
            expected_final = self.work / "expected-final.sorted.nq"
            self.run("sort","-S","16M","-T",self.work,"-o",expected_final,path)
            actual_path,actual = self.export("final",final)
            expected = sorted_hash(expected_final)
            self.compare_export(actual_path,actual,expected_final,expected,"final")
            assert actual[0] == sum(expected_counts.values())
            assert digest(source)==frozen_source and {str(g):digest(path) for g,path in paths.items()}==manifest
            self.record("final_exact_model",rows=actual[0],sha256=actual[1],expected_sha256=expected[1], receipts=self.writes,
                        graph_counts={str(g):n for g,n in expected_counts.items()},source_unchanged=True,
                        elapsed_s=monotonic()-started,disk_peak=self.disk_peak,free_min=self.disk_free_min)
        finally:
            self.model.db.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary",type=Path)
    parser.add_argument("--expect-binary-sha256",required=True)
    parser.add_argument("--expect-source",required=True)
    parser.add_argument("--orders",type=int,choices=(128,4096),required=True)
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--logs",type=Path,required=True)
    parser.add_argument("--server-cpus",default="4-7")
    a=parser.parse_args()
    binary=a.binary.resolve()
    source=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    assert source==a.expect_source and digest(binary)==a.expect_binary_sha256
    assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc ")
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_): raise TimeoutError("overall 240s fictional workload guard")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(240)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-fictional-business-",dir=dest) as tmp:
        work=Path(tmp);assert work.stat().st_mode&0o077==0
        pilot=Business(binary,work,a.logs,out,a.server_cpus,a.orders,4 if a.orders==128 else 5)
        pilot.record("setup",source_revision=source,native_sha256=digest(binary),orders=a.orders,
                     synthetic=True,synthetic_namespace=pilot.id_namespace,operator_arena_max=2,
                     libc=os.confstr("CS_GNU_LIBC_VERSION"),client_affinity=sorted(os.sched_getaffinity(0)),
                     server_affinity=a.server_cpus,workers=5,queue=2,graph_memory_mib=8,
                     limits=dict(overall_s=240,cli_as_mib=CLI_CAP//MIB,server_per_process_as_mib=512,
                                 aggregate_rss_guard_mib=RSS_CAP//MIB,private_disk_bytes=DISK_CAP,
                                 initial_free_bytes=shutil.disk_usage(dest).free))
        try:pilot.execute()
        except BaseException as error:
            pilot.record("failed",exception=type(error).__name__,detail=str(error)[:1000])
            raise
    signal.alarm(0)
    print("fictional business workload exact; private fixture cleaned",flush=True)


if __name__=="__main__":main()
