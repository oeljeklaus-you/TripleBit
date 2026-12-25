"""Broad local Node read credential, strict transport and genuine native query control."""
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

from http_service import serving
from javascript_graph_creation import local_trap

ROOT = Path(__file__).resolve().parents[1]


def check_authenticated_reader(binary):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    binary = Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="triplebit-node-auth-reader-") as scratch, local_trap() as (trap, visits):
        work = Path(scratch)
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "operator", "invalid", "scoped")}
        env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=trap, HTTPS_PROXY=trap,
                   http_proxy=trap, https_proxy=trap, ALL_PROXY=trap, all_proxy=trap, NO_PROXY="", no_proxy="",
                   **{"TB_SYNTHETIC_" + role.upper(): token for role, token in tokens.items()})

        def node(mode, url=trap):
            return subprocess.check_output(["node", ROOT / "tests/javascript_authenticated_reader.mjs",
                                            mode, str(urlsplit(url).port), str(urlsplit(trap).port)],
                                           env=env, timeout=45).decode("utf-8").strip()

        print(node("fake"))
        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=20)

        def policy(version, roles):
            cfg = work / f"auth-{version}.json"
            cfg.touch(mode=0o600)
            rows = []
            for role in roles:
                row = {"role": "read" if role == "scoped" else role,
                       "sha256": sha256(tokens[role].encode()).hexdigest()}
                if version >= 2:
                    row["principal_id"] = "node-" + role
                if version == 4:
                    row["graph_iri"] = "urn:alpha"
                rows.append(row)
            cfg.write_text(json.dumps({"version": version, "tokens": rows}))
            return AuthPolicy.load(cfg)

        db = work / "managed"
        cli("dataset-create", db)
        encoded = "https://example.invalid/café?q=a+b&keep=%2B#片"
        cli("dataset-update", db, "-", data=f"""INSERT DATA {{
            <urn:d> <urn:label> "default" .
            GRAPH <urn:alpha> {{ <urn:a> <urn:label> "alpha-secret 轴Ω"@zh }}
            GRAPH <urn:beta> {{ <urn:b> <urn:label> "beta-secret" }}
            GRAPH <{encoded}> {{ <urn:e> <urn:label> "encoded" }}
        }}""".encode())
        head = (db / "HEAD").read_bytes()
        data = cli("dataset-export", db, "nquads")
        query = "SELECT ?s ?label ?missing WHERE { ?s <urn:label> ?label OPTIONAL { ?s <urn:missing> ?missing }} ORDER BY ?s"
        broad = policy(2, ("read", "operator"))
        audit_path = work / "audit.jsonl"
        with AuthorizationAudit(audit_path, version=2) as audit:
            for disk in (False, True):
                with serving(binary, db, True, dataset=True, dataset_disk_reads=disk,
                             auth_policy=broad, auth_audit=audit) as url:
                    actual = json.loads(node("live", url))
                    oracle = Client(url, token=tokens["read"])
                    native_rows = oracle.query(query, default_graph_uris=("urn:alpha", encoded),
                                               named_graph_uris=("urn:beta",))
                    assert tuple(actual["rows"]["variables"]) == native_rows.columns
                    lexical = []
                    for row in actual["rows"]["bindings"]:
                        label = row["label"]
                        literal = json.dumps(label["value"], ensure_ascii=False)
                        if "xml:lang" in label:
                            literal += "@" + label["xml:lang"]
                        lexical.append(("<" + row["s"]["value"] + ">", literal, None))
                    assert tuple(lexical) == native_rows.rows
                    assert actual["plan"] == oracle.explain(query)
                assert (db / "HEAD").read_bytes() == head
                assert cli("dataset-export", db, "nquads") == data
        log = audit_path.read_text()
        assert all(x not in log for x in (*tokens.values(), "alpha-secret", "beta-secret", "urn:alpha", query))
        with serving(binary, db, False, dataset=True, auth_policy=policy(4, ("scoped",))) as url:
            print(node("scoped", url))
        assert (db / "HEAD").read_bytes() == head
        assert cli("dataset-export", db, "nquads") == data
        snap = work / "slow.tb"
        cli("build", "-", snap, data="".join(f"<urn:row:{i}> <urn:p> <urn:o> .\n" for i in range(2000)).encode())
        snapshot = snap.read_bytes()
        with serving(binary, snap, False, workers=1, queue_size=1, timeout_ms=15000,
                     auth_policy=policy(1, ("read", "operator"))) as url:
            print(node("cancel", url))
        assert snap.read_bytes() == snapshot
        assert not visits, visits
        print("Node authenticated reader: exact Python/native v2 eager/disk reads, v4 isolation, v1 cancellation and no proxy/audit leak")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check_authenticated_reader(Path(sys.argv[1]))
