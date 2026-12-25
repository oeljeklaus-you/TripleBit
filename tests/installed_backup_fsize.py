"""Opt-in Linux installed-package recovery drill: per-file EFBIG, not host ENOSPC.
Never apply to a live database. Only creates a private disposable fixture.
Requires installed wheel Python, cc, and an explicitly selected native binary.
"""
import os, sys, json, hashlib, secrets, subprocess, selectors, shutil, tempfile, random, argparse
from pathlib import Path
from dataclasses import asdict
from triplebit_http import Client, ServiceError, __file__ as wheel_module
from installed_http_crash_receipts import service

def exercise(root, binary, launcher, expected_sha):
    b = binary
    cap = 512 * 1024
    assert root.stat().st_mode & 511 == 448
    assert shutil.disk_usage(root).free > 1024 ** 3
    assert hashlib.sha256(b.read_bytes()).hexdigest() == expected_sha
    assert Path(wheel_module).is_relative_to(sys.prefix)
    assert launcher.parent.resolve() == (Path(sys.prefix) / 'bin').resolve()
    source = Path(__file__).resolve().parent
    subprocess.run(['cc', '-shared', '-fPIC', '-O2', '-Wall', '-Wextra', '-Werror', source / 'installed_backup_fsize_gate.c', '-ldl', '-o', root / 'gate.so'], check=True, timeout=10)
    r = random.Random(12345)
    with (root / 'seed.nt').open('w') as f:
        for i in range(1100):
            f.write(f'<urn:seed:{i:04d}> <urn:p> "{r.randbytes(512).hex()}" .\n')
    live = root / 'live'
    subprocess.run([b, 'dataset-create', live], check=True, timeout=10, capture_output=True)
    subprocess.run([b, 'dataset-update', live, '-', '--load-source', '<urn:source>', root / 'seed.nt'], input=b'CREATE GRAPH <urn:empty>; LOAD <urn:source> INTO GRAPH <urn:large>; INSERT DATA { <urn:base> <urn:p> <urn:old> }', check=True, timeout=10, capture_output=True)
    subprocess.run([b, 'dataset-checkpoint', live], check=True, timeout=10, capture_output=True)
    sizes = [p.stat().st_size for p in live.glob('*.tb')]
    assert any((x > cap for x in sizes)) and any((x < cap for x in sizes)), sizes
    print(json.dumps({'native_sha256': expected_sha, 'snapshot_min': min(sizes), 'snapshot_max': max(sizes), 'file_cap': cap}), flush=True)
    live = root / 'live'
    failed = root / 'failed-backup'
    archive = root / 'archive'
    badrestore = root / 'failed-restore'
    restored = root / 'restored'
    assert not any((p.exists() for p in (failed, archive, badrestore, restored)))

    def cli(*a, expect=0):
        r = subprocess.run([b, *map(str, a)], capture_output=True, timeout=12, env={**os.environ, 'LC_ALL': 'C'})
        assert r.returncode == expect, (a, r.returncode, r.stderr[:400])
        return r.stdout

    def version(db=live):
        return json.loads(cli('dataset-list', db, '--json'))['version']

    def rdf(db):
        return sorted(cli('dataset-export', db, 'nquads').splitlines())

    def digest(rows):
        return hashlib.sha256(b'\n'.join(rows) + b'\n').hexdigest()

    def files(path):
        return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest() for p in path.rglob('*') if p.is_file()}

    def pform(target, kind, *a, inject=False):
        return [sys.executable, str(source / 'installed_backup_fsize_exec.py'), str(cap), str(root / 'gate.so') if inject else '-', str(b), kind, str(target), *map(str, a)]
    seed = []
    for line in (root / 'seed.nt').read_bytes().splitlines():
        seed.append(line[:-2] + b' <urn:large> .')
    expected = seed + [b'<urn:base> <urn:p> <urn:old> .']
    assert rdf(live) == sorted(expected)
    cli('dataset-write-receipt-policy', live, '--require-fenced', '--expect-version', version())
    token = secrets.token_urlsafe(32)
    auth = root / 'auth.json'
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 384)
    with os.fdopen(fd, 'w') as f:
        json.dump({'version': 1, 'tokens': [{'role': 'write', 'sha256': hashlib.sha256(token.encode()).hexdigest()}]}, f)
    receipts = []

    def commit(c, i):
        pin = version()
        body = f'INSERT DATA {{ <urn:write:{i}> <urn:p> <urn:o> . GRAPH <urn:large> {{ <urn:write:{i}> <urn:p> <urn:o> . }} }}'
        rid = f'{i:032x}'
        c.update_recorded_at(body, request_id=rid, expected_version=pin)
        r = c.write_receipt(rid)
        assert r is not None and r.previous_version == pin and (r.inserted == 2) and (r.deleted == 0) and (r.committed_version == version()), r
        receipts.append((rid, body, pin, r))
        expected.extend([f'<urn:write:{i}> <urn:p> <urn:o> .'.encode(), f'<urn:write:{i}> <urn:p> <urn:o> <urn:large> .'.encode()])
        print(json.dumps({'commit': i, 'receipt': asdict(r)}), flush=True)

    def verify_c(c):
        assert c.write_receipt_usage().used == len(receipts)
        for rid, body, pin, r in receipts:
            assert c.write_receipt(rid) == r

    def check_failure(r, out, err):
        assert r == 1 and (not out) and (b'File too large' in err), (r, out, err)
        assert b'"phase":"publishing"' not in err and b'"phase":"complete"' not in err, err
    with service(launcher, b, live, auth, True) as (_, port):
        c = Client(f'http://127.0.0.1:{port}', token=token, timeout=7)
        commit(c, 1)
        v = version()
        old_root = set((p.name for p in root.iterdir()))
        rr, rw = os.pipe()
        gr, gw = os.pipe()
        try:
            env = {**os.environ, 'LC_ALL': 'C', 'TB_TEST_READY_FD': str(rw), 'TB_TEST_RELEASE_FD': str(gr)}
            with subprocess.Popen(pform(live, 'dataset-backup', failed, '--expect-version', v, '--with-archive-id', '--progress', '--timeout-ms', 15000, inject=True), env=env, pass_fds=(rw, gr), stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                os.close(rw)
                rw = -1
                os.close(gr)
                gr = -1
                try:
                    with selectors.DefaultSelector() as sel:
                        sel.register(rr, selectors.EVENT_READ)
                        assert sel.select(5), 'backup never reached pinned gate'
                    assert os.read(rr, 1) == b'R' and proc.poll() is None
                    print(json.dumps({'pinned_backup_version': v}), flush=True)
                    for i in (2, 3, 4):
                        commit(c, i)
                    assert version() != v and proc.poll() is None
                    verify_c(c)
                    os.write(gw, b'G')
                    os.close(gw)
                    gw = -1
                    out, err = proc.communicate(timeout=15)
                    check_failure(proc.returncode, out, err)
                    assert b'"phase":"graph_copied"' in err, err
                    print(json.dumps({'backup_failure': err.decode(), 'exit': proc.returncode}), flush=True)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
        finally:
            for fd in (rr, rw, gr, gw):
                if fd >= 0:
                    os.close(fd)
        assert not failed.exists()
        assert set((p.name for p in root.iterdir())) == old_root, 'owned staging leak'
        assert rdf(live) == sorted(expected)
        verify_c(c)
    livev = version()
    with service(launcher, b, live, auth, True) as (_, port):
        c = Client(f'http://127.0.0.1:{port}', token=token, timeout=7)
        verify_c(c)
        assert version() == livev and rdf(live) == sorted(expected)
    receipt = json.loads(cli('dataset-backup', live, archive, '--expect-version', livev, '--with-archive-id'))
    aid = receipt['archive_id']
    assert receipt['source_version'] == livev
    verify = json.loads(cli('dataset-backup-verify', archive, '--expect-archive-id', aid, '--with-receipt-usage'))
    assert verify['status'] == 'verified' and verify['receipt_usage_after_restore']['used'] == 4
    before = files(archive)
    names = set((p.name for p in root.iterdir()))
    bad = subprocess.run(pform(archive, 'dataset-restore', badrestore, '--expect-archive-id', aid, '--with-receipt', '--progress'), capture_output=True, timeout=15, env={**os.environ, 'LC_ALL': 'C'})
    check_failure(bad.returncode, bad.stdout, bad.stderr)
    assert not badrestore.exists() and set((p.name for p in root.iterdir())) == names and (files(archive) == before)
    print(json.dumps({'restore_failure': bad.stderr.decode(), 'exit': bad.returncode}), flush=True)
    restore = json.loads(cli('dataset-restore', archive, restored, '--expect-archive-id', aid, '--with-receipt'))
    assert files(archive) == before and rdf(restored) == sorted(expected)
    actual = version(restored)
    assert actual != livev and restore['restored_version'] == actual and (restore['archive_id'] == aid)
    assert json.loads(cli('dataset-verify', restored, '--expect-version', actual))['status'] == 'verified'
    assert set(json.loads(cli('dataset-list', restored, '--json'))['graphs']) == {None, 'urn:empty', 'urn:large'}
    with service(launcher, b, restored, auth, True) as (_, port):
        c = Client(f'http://127.0.0.1:{port}', token=token, timeout=7)
        verify_c(c)
        rid, body, pin, r = receipts[0]
        c.update_recorded_at(body, request_id=rid, expected_version=pin)
        assert c.write_receipt(rid) == r and version(restored) == actual
        try:
            c.update_recorded_at('INSERT DATA { <urn:stale> <urn:p> <urn:o> }', request_id='f' * 32, expected_version=pin)
        except ServiceError as e:
            assert (e.status, e.code) == (409, 'stale_write_catalog'), (e.status, e.code)
            print(json.dumps({'stale_rejected': e.code}), flush=True)
        else:
            raise AssertionError('stale accepted')
        assert c.write_receipt('f' * 32) is None
        verify_c(c)
    assert rdf(live) == rdf(restored) == sorted(expected)
    assert version(live) == livev and version(restored) == actual
    final_bytes = sum((p.stat().st_size for p in root.rglob('*') if p.is_file()))
    assert final_bytes < 64 * 1024 ** 2
    print(json.dumps({'result': 'PASS', 'final_fixture_bytes': final_bytes, 'fsize_cap': cap, 'receipts': len(receipts), 'quads': len(expected), 'archive_receipt': receipt, 'restore_receipt': restore, 'rdf_sha256': digest(sorted(expected)), 'archive_verify': verify}, sort_keys=True))
if __name__ == '__main__':
    if not sys.platform.startswith('linux'):
        raise SystemExit('Linux-only controlled file-size-limit exercise')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('launcher', type=Path)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    if not scratch.is_dir() or shutil.disk_usage(scratch).free <= 1024 ** 3:
        raise SystemExit('existing scratch directory with at least 1 GiB free required')
    with tempfile.TemporaryDirectory(prefix='triplebit-backup-fsize-', dir=scratch) as tmp:
        exercise(Path(tmp), args.binary.resolve(), args.launcher.resolve(), args.expected_sha)
