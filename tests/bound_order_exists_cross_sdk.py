"""Opt-in exact cross-SDK ordered TSV on a credential-bound graph over TLS."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import os
import secrets
import subprocess
import sys
from urllib.parse import urlsplit
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'python'))
from http_service import serving
from http_tls import generate_certificate, credentials, entry
from triplebit_http import Client
from triplebit_http.auth import AuthPolicy
from triplebit_http.transport_tls import local_tls_context
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('binary', type=Path)
parser.add_argument('java_classpath', help='Classpath for the tested packaged Java client')
args = parser.parse_args()
BINARY = args.binary.resolve()
CP = args.java_classpath
cases = [('SELECT ?choice { VALUES (?choice ?value) { (<urn:a> "alpha") (<urn:b> "beta") } } ORDER BY DESC(EXISTS { ?s <urn:p> ?value }) DESC(?choice)', '?choice\n<urn:a>\n<urn:b>\n'), ('SELECT ?choice { VALUES (?choice ?g) { (<urn:zzzz-absent> <urn:zzzz-absent>) (<urn:present-check> <urn:beta>) } } ORDER BY DESC(EXISTS { GRAPH ?g { ?s ?p ?o } }) DESC(?choice)', '?choice\n<urn:zzzz-absent>\n<urn:present-check>\n')]

def cli(*args, data=None):
    return subprocess.check_output([str(BINARY), *map(str, args)], input=data, timeout=30)
with TemporaryDirectory(prefix='bound-order-exists-evidence-') as tmp:
    root = Path(tmp)
    db = root / 'db'
    cli('dataset-create', db)
    cli('dataset-update', db, '-', data=b'INSERT DATA { GRAPH <urn:alpha> { <urn:a> <urn:p> "alpha" } GRAPH <urn:beta> { <urn:b> <urn:p> "beta" } }')
    before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
    token = secrets.token_urlsafe(32)
    cfg = root / 'auth.json'
    credentials(cfg, [entry('read', token, 'alpha', graph_iri='urn:alpha')], version=4)
    cert, key = generate_certificate(root, 'local')
    env = {**os.environ, 'TB_SYNTHETIC_TOKEN': token}
    with serving(str(BINARY), db, False, dataset=True, auth_policy=AuthPolicy.load(cfg), tls_context=local_tls_context(cert, key, authenticated=True)) as address:
        url = 'https://' + urlsplit(address).netloc
        port = str(urlsplit(address).port)
        client = Client(url, token=token, tls=True, ca_file=cert)
        for q, expected in cases:
            native = cli('dataset-bound-graph-query', db, 'urn:alpha', '--graph-memory-mib', '1', '--timeout-ms', '10000', data=q.encode())
            assert native == b'text/tab-separated-values\n' + expected.encode(), native
            python = client.select_bound_graph_tsv(q)
            java = subprocess.check_output(['java', '-cp', CP, str(ROOT / 'sdk/java/src/test/fixtures/InstalledBoundOrderExistsEvidence.java'), url, str(cert), q], env=env, timeout=30).decode()
            node = subprocess.check_output(['node', '--input-type=module', '-e', "import {readFileSync} from 'node:fs';import {TripleBitGraphReader} from " + json.dumps((ROOT / 'sdk/javascript/client.mjs').as_uri()) + ";const [port,ca,q]=process.argv.slice(1);const r=new TripleBitGraphReader({port:Number(port),token:process.env.TB_SYNTHETIC_TOKEN,tls:true,ca:readFileSync(ca,'utf8')});process.stdout.write(await r.selectTsv(q));", port, str(cert), q], env=env, timeout=30).decode()
            assert python == java == node == expected, (python, java, node, expected)
    assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before
print('Two bound ORDER EXISTS exact ordered TSV query cases native/Python/Node/Java verified HTTPS; disjoint graph scope preserved; data unchanged')
