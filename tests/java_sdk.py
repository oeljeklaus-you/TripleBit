"""Run Java source tests and a packaged SDK client against disposable v1 services."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from http_service import serving

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))


def run(binary):
    from triplebit_http.auth import AuthPolicy

    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        dataset = work / "db"
        classpath = work / "sdk-classpath"
        sdk = ROOT / "sdk/java"
        subprocess.run([binary, "dataset-create", dataset], check=True)
        with (serving(binary, dataset, True, dataset=True) as writer,
              serving(binary, dataset, False, dataset=True) as reader,
              serving(binary, dataset, False, dataset=True, dataset_disk_reads=True) as disk_reader):
            subprocess.run(["mvn", "-B", "-f", str(sdk / "pom.xml"),
                            f"-Dtriplebit.writable={writer}", f"-Dtriplebit.readonly={reader}",
                            f"-Dtriplebit.diskReadonly={disk_reader}", "package",
                            "org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath",
                            "-DincludeScope=runtime", f"-Dmdep.outputFile={classpath}"], check=True)

        # Only the digest goes into the server configuration. The Java fixture gets
        # disposable secrets from its process environment, not the command line.
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
        config = work / "auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
            for role, token in tokens.items()
        ]}), encoding="ascii")
        config.chmod(0o600)
        policy = AuthPolicy.load(config)
        jars = list((sdk / "target").glob("triplebit-client-*.jar"))
        if len(jars) != 1:
            raise RuntimeError("expected exactly one freshly packaged SDK JAR")
        package_classpath = os.pathsep.join((str(jars[0]), classpath.read_text(encoding="utf-8").strip()))
        with (serving(binary, dataset, True, dataset=True, auth_policy=policy) as writable,
              serving(binary, dataset, False, dataset=True, auth_policy=policy) as readonly):
            subprocess.run(["java", "-cp", package_classpath,
                            str(sdk / "src/test/fixtures/InstalledCredentials.java"), writable, readonly],
                           env={**os.environ, "TB_SYNTHETIC_READ": tokens["read"],
                                "TB_SYNTHETIC_WRITE": tokens["write"]}, check=True, timeout=60)


if __name__ == "__main__":
    run(str(Path(sys.argv[1]).resolve()))
