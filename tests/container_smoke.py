"""Exercise only disposable, network-isolated Docker containers and volumes."""

import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time


# This code runs with the image's installed SDK, not the source checkout.
PROBE = """
import os
import sys
from pathlib import Path
from triplebit_http import Client, ServiceError, Table

assert os.getuid() == os.getgid() == 10001
assert str(Path(__import__("triplebit_http").__file__).resolve()).startswith("/usr/local/lib/")
mode, read, write = sys.argv[1:]
url = "http://127.0.0.1:7878"
query = "SELECT ?o WHERE { <urn:fixture> <urn:status> ?o } ORDER BY ?o"
change = "INSERT DATA { <urn:fixture> <urn:status> <urn:acknowledged> }"
expected = Table(("o",), (("<urn:seeded>",),))
anon, reader, writer = (Client(url, timeout=3, token=token or None) for token in ("", read, write))


def denied(call, status, code):
    try:
        call()
    except ServiceError as error:
        assert (error.status, error.code) == (status, code), (error.status, error.code)
    else:
        raise AssertionError(f"expected {status} {code}")


if mode == "default":
    assert anon.query(query) == expected
    denied(lambda: anon.update(change), 403, "read_only")
    assert anon.query(query) == expected
elif mode == "write":
    denied(lambda: anon.query(query), 401, "unauthenticated")
    denied(lambda: reader.update(change), 403, "forbidden")
    assert reader.query(query) == expected
    writer.update(change)
    assert reader.query(query) == Table(("o",), (("<urn:acknowledged>",), ("<urn:seeded>",)))
elif mode in ("reopen", "restored", "live-after-backup"):
    terms = ("<urn:acknowledged>", "<urn:seeded>")
    if mode == "live-after-backup":
        terms = ("<urn:acknowledged>", "<urn:after-backup>", "<urn:seeded>")
    assert anon.query(query) == Table(("o",), tuple((term,) for term in terms))
    if mode != "reopen":
        # The original gets a synthetic marker after the backup. Reading it
        # would make a restored dataset check fail, even if all old rows exist.
        marker = anon.query("ASK { <urn:fixture> <urn:status> <urn:after-backup> }")
        assert marker is (mode == "live-after-backup")
        denied(lambda: anon.update(change), 403, "read_only")
else:
    raise AssertionError(mode)
"""
EXPECTED = (
    "<urn:fixture> <urn:status> <urn:acknowledged> .\n"
    "<urn:fixture> <urn:status> <urn:seeded> .\n"
)


def docker(*args, data=None, check=True):
    result = subprocess.run(
        ["docker", *args], input=data, text=True, capture_output=True, timeout=45,
    )
    if check and result.returncode:
        # Do not echo client token arguments, even for these disposable credentials.
        raise RuntimeError(f"docker {args[0]} failed ({result.returncode}): {result.stderr.strip()}")
    return result.stdout if check else result


def smoke(image):
    config = json.loads(docker("image", "inspect", image))[0]["Config"]
    assert config["User"] == "10001:10001"
    assert not config.get("ExposedPorts")
    assert config["Cmd"] == ["triplebit-serve", "/var/lib/triplebit/live", "--dataset"]
    name = "triplebit-smoke-" + secrets.token_hex(8)
    data, backups = name + "-data", name + "-backups"
    read, write = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    roles = {"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in (("read", read), ("write", write))
    ]}
    options = ["--network", "none", "--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,mode=1777",
               "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "--mount", f"type=volume,src={data},dst=/var/lib/triplebit"]
    backup_mount = ["--mount", f"type=volume,src={backups},dst=/backup"]

    def run(*args, stdin=None, extra=()):
        return docker("run", "--rm", "-i", *options, *extra, image, *args, data=stdin)

    def stop():
        docker("stop", "--time", "10", name, check=False)
        docker("rm", "-f", name, check=False)

    def check(mode, *server):
        docker("run", "-d", "--init", "--name", name, *options, image, *server)
        try:
            state = json.loads(docker("inspect", name))[0]
            assert state["HostConfig"]["NetworkMode"] == "none"
            assert not state["HostConfig"].get("PortBindings")
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if "http://127.0.0.1:7878" in docker("logs", name):
                    break
                if docker("inspect", "-f", "{{.State.Running}}", name).strip() != "true":
                    break
                time.sleep(0.2)
            else:
                raise RuntimeError("loopback service did not become ready")
            docker("exec", "-i", name, "python", "-I", "-", mode, read, write, data=PROBE)
        except Exception:
            logs = docker("logs", name, check=False)
            print(logs.stdout + logs.stderr, file=sys.stderr)
            raise
        finally:
            stop()

    try:
        for volume in (data, backups):
            docker("volume", "create", volume)
        # Read the final image's notice as its configured user, without a source mount.
        source_notice = Path(__file__).resolve().parents[1] / "src/rdf/UNICODE-LICENSE.txt"
        image_digest = run("python", "-I", "-c",
            "import hashlib, os; from pathlib import Path; "
            "assert os.getuid() == os.getgid() == 10001; "
            "notice = Path('/usr/local/share/triplebit/licenses/UNICODE-LICENSE.txt'); "
            "print(hashlib.sha256(notice.read_bytes()).hexdigest())")
        assert image_digest.strip() == hashlib.sha256(source_notice.read_bytes()).hexdigest()
        print("Container non-root user read the exact Unicode data notice")
        for name in ("LICENSE", "NOTICE"):
            got = run("python", "-I", "-c",
                "import hashlib,sys; from pathlib import Path; "
                "print(hashlib.sha256((Path('/usr/local/share/triplebit')/sys.argv[1]).read_bytes()).hexdigest())",
                name)
            assert got.strip() == hashlib.sha256((source_notice.parents[2] / name).read_bytes()).hexdigest()
        print("Container non-root user read exact project LICENSE and NOTICE")
        # Populate the volumes with the image's non-root user; never chmod host paths.
        run("triplebit", "dataset-create", "live")
        run("triplebit", "dataset-update", "live", "-",
            stdin="INSERT DATA { <urn:fixture> <urn:status> <urn:seeded> }")
        check("default")
        print("Container default loopback service is non-root and read-only")
        run("python", "-I", "-c",
            "import sys; from pathlib import Path; p = Path('roles.json'); "
            "p.touch(mode=0o600, exist_ok=False); p.write_text(sys.stdin.read(), encoding='utf-8')",
            stdin=json.dumps(roles))
        check("write", "triplebit-serve", "live", "--dataset", "--allow-update",
              "--auth-config", "roles.json")
        check("reopen")
        print("Container authorization gates writes and acknowledges durable data across replacement")
        run("triplebit", "dataset-checkpoint", "live", "--no-locked-rebuild")
        # The server is stopped; archive the checked dataset to a separate volume.
        run("triplebit", "dataset-backup", "live", "/backup/backup-001", extra=backup_mount)
        run("triplebit", "dataset-backup-verify", "/backup/backup-001", extra=backup_mount)
        run("triplebit", "dataset-restore", "/backup/backup-001", "restored", extra=backup_mount)
        run("triplebit", "dataset-verify", "restored")
        before = run("triplebit", "dataset-export", "live", "nquads")
        restored = run("triplebit", "dataset-export", "restored", "nquads")
        assert "".join(sorted(before.splitlines(keepends=True))) == EXPECTED
        assert "".join(sorted(restored.splitlines(keepends=True))) == EXPECTED
        print("Container verified checkpoint, backup and restore against exact RDF")
        # Diverge only the disposable source so a wrong selector cannot pass.
        run("triplebit", "dataset-update", "live", "-",
            stdin="INSERT DATA { <urn:fixture> <urn:status> <urn:after-backup> }")
        check("restored", "triplebit-serve", "/var/lib/triplebit/restored", "--dataset")
        check("live-after-backup")
        print("Container read-only restored path does not open the original live dataset")
    finally:
        stop()
        docker("volume", "rm", data, backups, check=False)


if __name__ == "__main__":
    smoke(sys.argv[1])
