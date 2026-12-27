"""One real 37MB managed Java bulk query; exact bag and unchanged ordinary cap."""
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import which
from secrets import token_urlsafe
from hashlib import sha256
from urllib.error import HTTPError
import json
import os
import sys
import subprocess

from bulk_tsv_export import build_fixture, call, version, service, ordinary_read, soon, quiet, IRI, ROWS, LITERAL, file_digest

ROOT = Path(__file__).resolve().parents[1]
QUERY = b"SELECT ?value { ?subject <urn:p1> ?mid . ?mid <urn:p2> ?hub . ?hub <urn:payload> ?value }"


def check(binary, classpath):
    from triplebit_http.auth import AuthPolicy, Credential

    binary = Path(binary).resolve()
    with TemporaryDirectory(prefix="tb-java-bulk-large-") as temp:
        root = Path(temp)
        classes, spool = root / "classes", root / "private"
        classes.mkdir()
        spool.mkdir(mode=0o700)
        compiler = ["javac"] if which("javac") else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
        subprocess.run([*compiler, "-cp", classpath, "-d", str(classes),
                        str(ROOT / "sdk/java/src/test/fixtures/InstalledLargeBulkExport.java")], check=True, timeout=45)
        cp = os.pathsep.join((str(classes), classpath))
        db = build_fixture(binary, root)
        pin = version(binary, db)
        head = (db / "HEAD").read_bytes()

        expected_rows = ROWS * 2
        record = LITERAL + b"\n"
        expected_bytes = len(b"?value\n") + len(record) * expected_rows
        digest = sha256(b"?value\n")
        for _ in range(expected_rows):
            digest.update(record)
        expected_sha = digest.hexdigest()
        assert 16 * 1024**2 < expected_bytes < 40 * 1024**2
        native = root / "native.tsv"
        with native.open("wb") as output:
            call(binary, "dataset-bulk-tsv-query", db, "-", "--graph", "<" + IRI + ">",
                 "--expect-version", pin, "--graph-memory-mib", "4", "--timeout-ms", "30000",
                 data=QUERY, output=output)
        assert native.stat().st_size == expected_bytes and file_digest(native) == expected_sha
        token = token_urlsafe(32)
        policy = AuthPolicy(1, ((sha256(token.encode()).digest(), Credential("read")),))
        with service(binary, db, policy, dataset_bulk_export_mib=64) as (endpoint, url):
            # Real ordinary query must not silently gain the separate bulk cap.
            try:
                with ordinary_read(url, token, QUERY, selected_report=True):
                    raise AssertionError("ordinary result unexpectedly bypassed its cap")
            except HTTPError as refused:
                with refused:
                    assert refused.code == 413, refused.code
                    assert json.load(refused)["code"] == "result_too_large"
            soon(lambda: quiet(endpoint))
            subprocess.run(["java", "-Djava.io.tmpdir=" + str(spool), "-cp", cp, "InstalledLargeBulkExport",
                            url, pin, str(expected_bytes), expected_sha, str(expected_rows)],
                           env={**os.environ, "TB_BULK_TOKEN": token}, check=True, timeout=60)
            soon(lambda: quiet(endpoint))
            assert not list(spool.iterdir())
        assert (db / "HEAD").read_bytes() == head and version(binary, db) == pin
        print(f"Real Java bulk result passed independent native/Java exact bytes: rows={expected_rows}, bytes={expected_bytes}, sha256={expected_sha}; ordinary 413 unchanged; private spool removed")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1], sys.argv[2])
