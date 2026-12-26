"""Actual CLI opt-in recorded update deadline; exact replay and process ownership."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import selectors
import subprocess
import sys
import tempfile
import time

from http_tls import credentials, entry, launcher, serve
from http_service import expect_error


def check(binary, directory):
    from triplebit_http import Client, StagedUpdatePlan, StagedTransactionOutcomeUnknown, WriteOutcomeUnknown

    binary = Path(binary).resolve()
    root = directory / "recorded-execution-timeout"
    root.mkdir()
    db = root / "db"
    subprocess.run([binary, "dataset-create", db], check=True, timeout=10)
    mode, marker, wrapper = root / "mode", root / "marker", root / "native"
    # Test-only boundary hook. The normal case execs the real native binary
    # in the same PID. The post-publication case waits/reaps the real child
    # before withholding the acknowledgement, so the timeout cannot orphan
    # a native writer. No product hooks or changes to the native executable.
    wrapper.write_text(f"""#!{sys.executable}
import os, pathlib, stat, subprocess, sys, time
native = {str(binary)!r}
mode = pathlib.Path({str(mode)!r})
marker = pathlib.Path({str(marker)!r})
args = [native, *sys.argv[1:]]
if sys.argv[1] == "dataset-protocol-worker" and stat.S_ISREG(os.fstat(0).st_mode):
    state = mode.read_text()
    if state == "post":
        complete = subprocess.run(args, stdin=sys.stdin.buffer, stdout=subprocess.PIPE, check=True)
        assert complete.stdout.startswith(b"OK - ") and complete.stdout.endswith(b" 0\\n")
        marker.write_text(str(os.getpid()))
        time.sleep(60)
    elif state == "malformed":
        sys.stdout.buffer.write(b"ERR 4\\nxxxxextra")
        sys.exit(0)
    else:
        marker.write_text(str(os.getpid()))
os.execv(native,args)
""")
    wrapper.chmod(0o700)
    auth = root / "auth.json"
    token = secrets.token_urlsafe(32)
    credentials(auth, [entry("write", token, "writer")])
    profile = ("--dataset", "--allow-update", "--dataset-coordinate-writes",
               "--dataset-write-receipts", "--dataset-staged-transactions", "--auth-config", auth,
               "--workers", "2", "--queue-size", "1", "--timeout-ms", "10000",
               "--recorded-write-execution-timeout-ms", "900")
    head = db / "HEAD"

    def version():
        return json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"], timeout=10))["version"]

    def dead():
        pid = int(marker.read_text())
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        raise AssertionError("dedicated child still exists after response")

    def unknown(call, request_id):
        try:
            call()
        except WriteOutcomeUnknown as error:
            assert error.request_id == request_id and error.status == 504
            assert error.cause_code == "recorded_write_execution_timeout"
        else:
            raise AssertionError("missing unknown write outcome")
        dead()

    def stage_unknown(handle):
        try:
            handle.commit()
        except StagedTransactionOutcomeUnknown as error:
            assert error.status == 503 and error.write_outcome == "unknown"
            assert error.cause_code == "transaction_outcome_unknown"
        else:
            raise AssertionError("missing staged unknown")
        dead()

    with serve(wrapper, db, *profile, scheme="http") as port:
        c = Client(f"http://127.0.0.1:{port}", token=token, timeout=5)
        mode.write_text("normal")
        # The SDK intentionally wraps unknown; separately assert the exact
        # wire outcome, version and no-store framing for the HTTP contract.
        with (db / "READERS").open("rb") as gate:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            original = head.read_bytes()
            conn = HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("POST", "/v1/sparql", body=b"INSERT DATA {}", headers={
                    "Content-Type": "application/sparql-update", "Authorization": "Bearer " + token,
                    "X-TripleBit-Write-ID": "0"*32})
                response = conn.getresponse()
                assert response.status == 504 and response.getheader("X-TripleBit-API-Version") == "1"
                assert response.getheader("Cache-Control") == "no-store"
                problem = json.loads(response.read())
                assert problem["code"] == "recorded_write_execution_timeout" and problem["write_outcome"] == "unknown"
                dead()
                assert head.read_bytes() == original
            finally:
                conn.close()
        # Native waits on an actual reader pin, before any publication.
        # The new execution deadline is shorter than the native admission
        # deadline and must report unknown, never admission refusal.
        for ident, fenced in (("a"*32, False), ("b"*32, True)):
            v, before = version(), head.read_bytes()
            body = f'INSERT DATA {{ <urn:{ident[0]}> <urn:p> "once" }}'
            submit = (lambda: c.update_recorded_at(body, request_id=ident, expected_version=v)
                      ) if fenced else (lambda: c.update_recorded(body, request_id=ident))
            with (db / "READERS").open("rb") as gate:
                fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
                unknown(submit, ident)
                assert head.read_bytes() == before
            assert c.write_receipt(ident) is None
            submit()
            receipt = c.write_receipt(ident)
            assert receipt is not None
            committed = head.read_bytes()
            submit()
            assert head.read_bytes() == committed and c.write_receipt(ident) == receipt
            expect_error(lambda: c.update_recorded(body + " ", request_id=ident), 409, "write_request_mismatch")
        # Actual native commits and exits, then the boundary hook withholds
        # the reply. Identical replay proves no second publication.
        for ident, fenced in (("c"*32, False), ("d"*32, True)):
            v, before = version(), head.read_bytes()
            body = f'INSERT DATA {{ <urn:{ident[0]}> <urn:p> "once" }}'
            submit = (lambda: c.update_recorded_at(body, request_id=ident, expected_version=v)
                      ) if fenced else (lambda: c.update_recorded(body, request_id=ident))
            mode.write_text("post")
            unknown(submit, ident)
            committed, receipt = head.read_bytes(), c.write_receipt(ident)
            assert committed != before and receipt is not None
            mode.write_text("normal")
            submit()
            assert head.read_bytes() == committed and c.write_receipt(ident) == receipt
        # Staged T frame uses the same dedicated child, but retains the
        # original owner ID/version/manifest and its existing unknown code.
        for ident, post in (("e"*32, False), ("f"*32, True)):
            v, before = version(), head.read_bytes()
            plan = StagedUpdatePlan(ident, v, [f'INSERT DATA {{ <urn:{ident[0]}> <urn:p> "once" }}'])
            handle = c.begin_staged_transaction(plan)
            handle.append(0)
            mode.write_text("post" if post else "normal")
            if post:
                stage_unknown(handle)
                assert head.read_bytes() != before
                committed = head.read_bytes()
                mode.write_text("normal")
                handle.commit()
                assert head.read_bytes() == committed
            else:
                with (db / "READERS").open("rb") as gate:
                    fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    stage_unknown(handle)
                    assert head.read_bytes() == before
                handle.commit()
            committed = head.read_bytes()
            handle.commit()
            assert head.read_bytes() == committed
        mode.write_text("malformed")
        before = head.read_bytes()
        try:
            c.update_recorded("INSERT DATA {}", request_id="1"*32)
        except WriteOutcomeUnknown as error:
            assert (error.status, error.cause_code) == (503, "recorded_write_outcome_unknown")
        else:
            raise AssertionError("trailing frame accepted")
        assert head.read_bytes() == before
        mode.write_text("normal")
        expect_error(lambda: c.update_recorded("BAD", request_id="2"*32), 400, "invalid_sparql")
        c.update_recorded('INSERT DATA { <urn:next> <urn:p> "once" }', request_id="3"*32)
        assert c.query('ASK { <urn:next> <urn:p> "once" }') is True
        assert c.write_receipt_usage().used == 7
        # Commit another staged plan then lose its acknowledgement; close
        # the entire endpoint with the session still uncertain.
        restart_plan = StagedUpdatePlan("5"*32, version(), ['INSERT DATA { <urn:restart> <urn:p> "once" }'])
        handle = c.begin_staged_transaction(restart_plan)
        handle.append(0)
        mode.write_text("post")
        stage_unknown(handle)
        committed = head.read_bytes()
    mode.write_text("normal")
    with serve(wrapper, db, *profile, scheme="http") as port:
        c = Client(f"http://127.0.0.1:{port}", token=token, timeout=5)
        restored = c.begin_staged_transaction(restart_plan, reconcile=True)
        restored.append(0)
        restored.commit()
        assert head.read_bytes() == committed and c.write_receipt_usage().used == 8
        assert c.query('ASK { <urn:restart> <urn:p> "once" }') is True
    # Native admission expires first: preserve its existing definite
    # refusal, rather than treating every native error as an unknown.
    native_first = list(profile)
    native_first[native_first.index("--timeout-ms")+1] = "180"
    with serve(wrapper, db, *native_first, scheme="http") as port:
        c = Client(f"http://127.0.0.1:{port}", token=token, timeout=5)
        with (db / "READERS").open("rb") as gate:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            expect_error(lambda: c.update_recorded("INSERT DATA {}", request_id="6"*32),
                         504, "write_admission_timeout")
            dead()
            assert head.read_bytes() == committed
    # Shutdown while an actual admitted native request is blocked. Native
    # is exec'd as the marked child; the server must reap before exiting.
    command, env = launcher(wrapper, db, *profile)
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=10), "service did not print its address"
        url = process.stdout.readline().decode().strip()
        assert url.startswith("http://127.0.0.1:")
        marker.unlink()
        c = Client(url, token=token, timeout=5)
        before = head.read_bytes()
        with (db / "READERS").open("rb") as gate, ThreadPoolExecutor(max_workers=1) as callers:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            job = callers.submit(c.update_recorded, "INSERT DATA {}", request_id="4"*32)
            deadline = time.monotonic() + 3
            while not marker.exists():
                assert time.monotonic() < deadline
                time.sleep(.01)
            process.terminate()
            try:
                job.result(timeout=4)
            except WriteOutcomeUnknown as error:
                assert error.request_id == "4"*32
            else:
                raise AssertionError("shutdown falsely acknowledged pending update")
            stdout, stderr = process.communicate(timeout=5)
            assert process.returncode == 0, (stdout, stderr)
            dead()
            assert head.read_bytes() == before
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()

    # Invalid CLI option fails before binding, and default remains compatible.
    for extra in (("--recorded-write-execution-timeout-ms", "99"),
                  ("--recorded-write-execution-timeout-ms", "600001"),
                  ("--recorded-write-execution-timeout-ms", "900")):
        args = (*profile[:-2], *extra) if extra[-1] != "900" else extra
        command, env = launcher(binary, db, *args)
        failed = subprocess.run(command, env=env, capture_output=True, timeout=5)
        assert failed.returncode == 2 and not failed.stdout
    print("Recorded execution deadline: native pre/post publication, exact R/T/staged replay, process reap and shutdown PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="tb-recorded-execution-timeout-") as temp:
        check(Path(sys.argv[1]), Path(temp))
