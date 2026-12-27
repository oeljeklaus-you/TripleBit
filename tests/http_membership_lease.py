"""Deterministic native-backed terminal-response inspection lease contract."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import patch
from urllib.parse import urlencode


def check(binary, directory):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint, Handler
    from triplebit_http import MembershipPair, SubclassMembership
    from triplebit_http.subclass_membership import parse_subclass_membership

    root = directory / "membership-terminal-lease"
    root.mkdir(mode=0o700)
    db = root / "catalog"
    def cli(*args, data=None):
        return subprocess.check_output([binary, *map(str, args)], input=data, timeout=10)
    cli("dataset-create", db)
    before = set(db.glob("graph-*.tb"))
    dg, sg = "urn:data", "urn:schema"
    cli("dataset-update", db, "-", data=b"CREATE GRAPH <urn:data>")
    data_file, = set(db.glob("graph-*.tb")) - before
    cli("dataset-update", db, "-", data=b"CREATE GRAPH <urn:schema>")
    cli("dataset-update", db, "-", data=(
        b"INSERT DATA { GRAPH <urn:data> { <urn:x> a <urn:Leaf> . } "
        b"GRAPH <urn:schema> { <urn:Leaf> <http://www.w3.org/2000/01/rdf-schema#subClassOf> <urn:Root> . } }"))
    usage = json.loads(cli("dataset-write-receipts", db))
    pin = usage["version"]
    head = (db / "HEAD").read_bytes()
    expected = SubclassMembership(pin, dg, sg, (
        MembershipPair("<urn:x>", "<urn:Leaf>"), MembershipPair("<urn:x>", "<urn:Root>")))
    operator, reader = (secrets.token_urlsafe(32) for _ in range(2))
    config = root / "auth.json"
    config.write_text(json.dumps({"version":1,"tokens":[
        {"role":"operator","sha256":hashlib.sha256(operator.encode()).hexdigest()},
        {"role":"read","sha256":hashlib.sha256(reader.encode()).hexdigest()}]}))
    config.chmod(0o600)
    path = "/v1/maintenance/subclass-membership?" + urlencode({"data":dg,"schema":sg,"version":pin})
    failures = []
    real_reply, real_finish, real_popen = Handler.reply, Handler.finish, subprocess.Popen

    with Endpoint(binary, db, dataset=True, dataset_disk_reads=True,
                  auth_policy=AuthPolicy.load(config), memory_mib=1,
                  workers=2, queue_size=4, timeout_ms=5000) as service:
        server = Thread(target=service.serve_forever, kwargs={"poll_interval":.02})
        server.start()
        children = []
        spawned = Event()
        def popen(args, *a, **kw):
            child = real_popen(args, *a, **kw)
            if len(args) > 1 and args[1] == "dataset-subclass-membership":
                children.append(child)
                spawned.set()
            return child

        def open_request(qid, *, token=operator, selected=path):
            conn = HTTPConnection("127.0.0.1", service.server_port, timeout=7)
            try:
                conn.request("GET", selected, headers={"Authorization":"Bearer "+token,"X-TripleBit-Query-ID":qid})
                return conn, conn.getresponse()
            except BaseException:
                conn.close()
                raise

        def request(qid, **kw):
            conn, reply = open_request(qid, **kw)
            try:
                payload = reply.read(8193)
                assert len(payload) <= 8192 and reply.getheader("Cache-Control") == "no-store"
                return reply.status, payload
            finally:
                conn.close()

        def exact(result):
            status, payload = result
            assert status == 200 and parse_subclass_membership(payload, dg, sg, pin) == expected
        def typed(result, status, code):
            actual, payload = result
            assert actual == status and json.loads(payload)["code"] == code

        def idle():
            # Handler.finish is after the original handler finally; no polling
            # a clock or retrying a busy reply to obtain a desired outcome.
            assert not service._verification_lock.locked()
            with service._query_lock:
                assert not service._queries
            assert all(p.poll() is not None for p in children)

        def finish_gate(qid, finished):
            def finish(handler):
                try:
                    real_finish(handler)
                finally:
                    if handler.headers.get("X-TripleBit-Query-ID") == qid:
                        finished.set()
            return finish

        def response_gate(qid, seen, resume, *, before_body=False):
            def reply(handler, *args, **kw):
                real_reply(handler, *args, **kw)
                if handler.headers.get("X-TripleBit-Query-ID") != qid:
                    return
                original = handler.wfile
                class BodyGate:
                    def __getattr__(self, name):
                        return getattr(original, name)
                    def write(self, data):
                        # Only the first terminal body write is gated. Headers
                        # have already gone through the actual socket writer.
                        handler.wfile = original
                        if before_body:
                            seen.set()
                            assert resume.wait(5)
                            return original.write(data)
                        written = original.write(data)
                        seen.set()
                        assert resume.wait(5)
                        return written
                handler.wfile = BodyGate()
            return reply

        try:
            with patch("triplebit_http.server.subprocess.Popen", side_effect=popen):
                # Explicitly synchronize each test's final handler cleanup.
                # Fresh native result without any mutation; denied role and
                # wrong version preserve existing errors.
                for qid, verify, kw in (
                    ("baseline", exact, {}),
                    ("denied-role", lambda r: typed(r,403,"forbidden"), {"token":reader}),
                    ("stale-pin", lambda r: typed(r,409,"stale_dataset"), {"selected":path.replace(pin,"1-1")})):
                    done = Event()
                    with patch.object(Handler,"finish",finish_gate(qid,done)):
                        verify(request(qid,**kw))
                        assert done.wait(5)
                    idle()

                for label, error in (("success",False),("typed-error",True)):
                    first_id = "terminal-"+label
                    sent, resume, first_done, second_done = Event(), Event(), Event(), Event()
                    held = data_file.with_suffix(".held")
                    if error:
                        data_file.rename(held)
                    count = len(children)
                    def finish(handler):
                        try:
                            real_finish(handler)
                        finally:
                            qid = handler.headers.get("X-TripleBit-Query-ID")
                            if qid == first_id: first_done.set()
                            if qid == "second-"+label: second_done.set()
                    try:
                        with patch.object(Handler,"reply",response_gate(first_id,sent,resume)), patch.object(Handler,"finish",finish):
                            first = request(first_id)
                            assert sent.wait(5)
                            if error:
                                typed(first,500,"engine_error")
                                held.rename(data_file)
                            else:
                                exact(first)
                            # Native first child already reaped. The client has
                            # fully read the complete terminal response, while
                            # the only artificial pause is after that write.
                            assert len(children)==count+1 and children[-1].poll() is not None
                            with service._query_lock:
                                assert first_id not in service._queries
                            old_lease = service._verification_lock.locked()
                            second = request("second-"+label)
                            status = second[0]
                            if status == 200:
                                exact(second)
                            else:
                                typed(second,503,"busy")
                            print(f"terminal {label}: first={first[0]}, second={status}, lease_at_completed_response={old_lease}",flush=True)
                            if old_lease or status != 200:
                                failures.append(label)
                            # A rejected second dispatch must not start native
                            # work; an accepted second must complete exactly one.
                            assert len(children)==count+1+(status==200)
                            assert second_done.wait(5)
                            resume.set()
                            assert first_done.wait(5)
                    finally:
                        resume.set()
                        if held.exists(): held.rename(data_file)
                    idle()

                # Truly active native inspection, not completed HTTP response:
                # hold the synthetic catalog's READERS lock until the actual
                # membership child has spawned. Concurrent second must be busy.
                first_done, second_done = Event(), Event()
                def active_finish(handler):
                    try:
                        real_finish(handler)
                    finally:
                        qid=handler.headers.get("X-TripleBit-Query-ID")
                        if qid=="active":first_done.set()
                        if qid=="active-concurrent":second_done.set()
                count=len(children)
                spawned.clear()
                with patch.object(Handler,"finish",active_finish), ThreadPoolExecutor(max_workers=1) as requests:
                    with (db/"READERS").open("rb") as lock:
                        fcntl.flock(lock,fcntl.LOCK_EX)
                        future=requests.submit(request,"active")
                        assert spawned.wait(5) and len(children)==count+1 and children[-1].poll() is None
                        assert service._verification_lock.locked()
                        typed(request("active-concurrent"),503,"busy")
                        assert second_done.wait(5) and len(children)==count+1
                    exact(future.result(timeout=7))
                    assert first_done.wait(5)
                idle()
                print("active native inspection concurrent refusal: 503; first exact; no extra native child",flush=True)

                # Actual peer disconnect after headers and before body. Native
                # completion is already proven. Resume the real socket write
                # and wait for existing cleanup, irrespective of TCP send result.
                seen,resume,done=Event(),Event(),Event()
                count=len(children)
                with patch.object(Handler,"reply",response_gate("disconnect",seen,resume,before_body=True)), patch.object(Handler,"finish",finish_gate("disconnect",done)):
                    conn, reply=open_request("disconnect")
                    try:
                        assert seen.wait(5) and reply.status==200
                        assert len(children)==count+1 and children[-1].poll() is not None
                        # Abortive close at the client; no mock network failure.
                        sock=conn.sock or reply.fp.raw._sock
                        sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0))
                        reply.close()
                        conn.close()
                    finally:
                        resume.set()
                        conn.close()
                    assert done.wait(5)
                idle()
                assert len(children)==count+1
                done=Event()
                with patch.object(Handler,"finish",finish_gate("after-disconnect",done)):
                    exact(request("after-disconnect"))
                    assert done.wait(5)
                idle()
                print("peer disconnect cleaned up; fresh native exact read",flush=True)
        finally:
            service.shutdown()
            server.join(5)
            assert not server.is_alive()
    assert (db/"HEAD").read_bytes()==head and json.loads(cli("dataset-write-receipts",db))==usage
    print("role/pin/HEAD/receipt inventory unchanged; all native inspection children reaped",flush=True)
    assert not failures, ("terminal response lease retained",failures)


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"python"))
    with TemporaryDirectory() as directory:
        check(Path(sys.argv[1]).resolve(),Path(directory))
