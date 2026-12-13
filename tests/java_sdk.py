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


def ranked_evidence(binary, work, classpath, sdk):
    dataset = work / "evidence-db"
    subprocess.run([binary, "dataset-create", dataset], check=True)

    def update(request):
        subprocess.run([binary, "dataset-update", dataset, "-"], input=request.encode("utf-8"), check=True)

    def version():
        return json.loads(subprocess.check_output([binary, "dataset-verify", dataset, "--with-version"]))["version"]

    update("""PREFIX e: <urn:triplebit:evidence:>
        INSERT DATA { GRAPH <urn:evidence:local> {
          <urn:evidence:hit> <urn:evidence:label> "bearing" ;
            <urn:evidence:embedding> "[0.8,0.6]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> ;
            <urn:evidence:selected> <urn:evidence:yes> ; <urn:evidence:related> <urn:evidence:link> ;
            e:representation <urn:evidence:rep> ; e:start 1 ; e:end 3 .
          <urn:evidence:missing> <urn:evidence:label> "bearing" .
          <urn:evidence:vector> <urn:evidence:label> "different" ;
            <urn:evidence:embedding> "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
          <urn:evidence:link> <urn:evidence:related> <urn:evidence:last> .
          <urn:evidence:rep> e:document <urn:evidence:doc> ; e:revision "r1" ; e:content "a😀轴尾" .
        } GRAPH <urn:evidence:unregistered> {
          <urn:evidence:decoy> <urn:evidence:label> "bearing" .
        } }""")
    filter_file = work / "java-evidence-filter.rq"
    filter_file.write_text("SELECT ?resource { ?resource <urn:evidence:selected> <urn:evidence:yes> }",
                           encoding="utf-8")

    def indexes(suffix):
        text, vector = work / f"java-{suffix}.text", work / f"java-{suffix}.vector"
        scope = ("--graph", "<urn:evidence:local>")
        subprocess.run([binary, "dataset-text-index", dataset, text, *scope, "--predicate", "<urn:evidence:label>"],
                       check=True)
        subprocess.run([binary, "dataset-vector-index", dataset, vector, "<urn:evidence:embedding>", *scope],
                       check=True)
        return [("urn:evidence:local", text, vector)]

    def check(url, mode, *expected):
        subprocess.run(["java", "-cp", classpath, str(sdk / "src/test/fixtures/InstalledEvidence.java"),
                        url, mode, *expected], check=True, timeout=60)

    configuration = dict(dataset=True, evidence_filters=[("urn:evidence:local", "selected", filter_file)])
    before = version()
    with serving(binary, dataset, False, evidence_indexes=indexes("before"), **configuration) as endpoint:
        check(endpoint, "initial", before, "r1", "😀轴")
        if version() != before:
            raise RuntimeError("the Java evidence read changed the catalog")
        update("""PREFIX e: <urn:triplebit:evidence:>
          DELETE DATA { GRAPH <urn:evidence:local> { <urn:evidence:rep> e:revision "r1" ; e:content "a😀轴尾" } };
          INSERT DATA { GRAPH <urn:evidence:local> { <urn:evidence:rep> e:revision "r2" ; e:content "a😀泵尾" } }""")
        after = version()
        if before == after:
            raise RuntimeError("the evidence fixture did not advance the catalog")
        check(endpoint, "stale")
    with serving(binary, dataset, False, evidence_indexes=indexes("after"), **configuration) as endpoint:
        check(endpoint, "refreshed", after, "r2", "😀泵")
        if version() != after:
            raise RuntimeError("the refreshed Java evidence read changed the catalog")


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
        ranked_evidence(binary, work, package_classpath, sdk)


if __name__ == "__main__":
    run(str(Path(sys.argv[1]).resolve()))
