"""Real service-PID SIGTERM: admitted work, exact receipts, and drain ownership."""
from contextlib import contextmanager
import errno
import fcntl
import hashlib
from http.client import HTTPConnection, HTTPSConnection
import json
import os
from pathlib import Path
import secrets
import selectors
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time


def until(predicate, message, timeout=5):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, message
        time.sleep(0.01)


def refused(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=.2):
            return False
    except OSError as error:
        return error.errno == errno.ECONNREFUSED


def child_start(pid):
    try:
        return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19]
    except (FileNotFoundError, ProcessLookupError):
        return None


def children(pid):
    if not sys.platform.startswith('linux'):
        return {}
    owned = {}
    # /proc/<pid>/task/*/children is optional (and absent in some
    # containerized test kernels). Read only process identity/parent fields.
    for stat in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = stat.read_text().rsplit(')', 1)[1].split()
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        if fields[1] == str(pid):
            owned[stat.parent.name] = fields[19]
    return owned


def assert_reaped(owned):
    until(lambda: all(child_start(pid) != stamp for pid, stamp in owned.items()),
          'owned native child not reaped')


@contextmanager
def process(binary, db, *options, scheme='http'):
    from http_tls import launcher
    command, env = launcher(binary, db, *options)
    proc = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=15), 'service not ready'
        url = proc.stdout.readline().decode().strip()
        assert url.startswith(f'{scheme}://127.0.0.1:'), url
        yield proc, int(url.rsplit(':', 1)[1])
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
        stdout, stderr = proc.communicate(timeout=20)
        assert proc.returncode == 0, (proc.returncode, stdout, stderr)
        assert not stdout
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()  # Only the service process owned by this fixture.
                proc.communicate(timeout=5)
        proc.stdout.close()
        proc.stderr.close()


def test_stop(binary, directory):
    from triplebit_http import Client
    directory = directory / 'sigterm-service'
    directory.mkdir()
    db, config = directory / 'graph', directory / 'roles.json'
    token = secrets.token_urlsafe(32)
    config.write_text(json.dumps({'version': 1, 'tokens': [
        {'role': 'write', 'sha256': hashlib.sha256(token.encode()).hexdigest()}]}))
    config.chmod(0o600)

    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=15)

    def usage():
        return json.loads(cli('dataset-write-receipts', db))

    cli('dataset-create', db)
    options = ('--dataset', '--allow-update', '--dataset-coordinate-writes',
               '--dataset-write-receipts', '--auth-config', config,
               '--timeout-ms', '15000', '--workers', '2', '--queue-size', '0')

    for i, drop_ack in enumerate((False, True), 1):
        original = usage()['version']
        rid = f'{i:032x}'
        body = f'INSERT DATA {{ <urn:term-{i}> <urn:p> <urn:o> }}'
        headers = {'Authorization': 'Bearer ' + token,
                   'Content-Type': 'application/sparql-update',
                   'X-TripleBit-Write-Expect-Version': original,
                   'X-TripleBit-Write-ID': rid}
        with process(binary, db, *options) as (proc, port):
            conn = HTTPConnection('127.0.0.1', port, timeout=18)
            try:
                with (db / 'WRITERS').open('rb') as hold:
                    fcntl.flock(hold, fcntl.LOCK_EX)
                    conn.request('POST', '/v1/recorded-sparql', body=body, headers=headers)

                    def writer_owned():
                        try:
                            with (db / 'HTTP-WRITER').open('rb') as gate:
                                fcntl.flock(gate, fcntl.LOCK_SH | fcntl.LOCK_NB)
                        except BlockingIOError:
                            return True
                        except FileNotFoundError:
                            return False
                        return False

                    until(writer_owned, 'native writer did not reach coordination')
                    owned = children(proc.pid)
                    if sys.platform.startswith('linux'):
                        assert owned, 'no native child observed'
                    if drop_ack:
                        conn.close()  # Caller has an unknown outcome; do not retransmit.
                    proc.send_signal(signal.SIGTERM)
                    until(lambda: refused(port), 'listener still open during drain')
                    assert proc.poll() is None, 'service exited before admitted write drained'
                    proc.send_signal(signal.SIGTERM)  # Idempotent while waiting.
                    fcntl.flock(hold, fcntl.LOCK_UN)
                if not drop_ack:
                    reply = conn.getresponse()
                    assert reply.status == 204 and reply.getheader('Cache-Control') == 'no-store'
                    assert reply.read() == b''
                assert proc.wait(timeout=18) == 0
                assert_reaped(owned)
            finally:
                conn.close()
        assert usage()['used'] == i
        committed = usage()['version']
        head = (db / 'HEAD').read_bytes()
        with process(binary, db, *options) as (_, port):
            writer = Client(f'http://127.0.0.1:{port}', token=token)
            receipt = writer.write_receipt(rid)
            assert receipt is not None and (receipt.request_id, receipt.previous_version,
                                               receipt.committed_version, receipt.inserted, receipt.deleted) == (
                                                   rid, original, committed, 1, 0)
            writer.update_recorded_at(body, request_id=rid, expected_version=original)
            assert writer.write_receipt_usage().used == i
            assert (db / 'HEAD').read_bytes() == head
    expected = {b'<urn:term-1> <urn:p> <urn:o> .', b'<urn:term-2> <urn:p> <urn:o> .'}
    assert set(cli('dataset-export', db, 'nquads').splitlines()) == expected
    print('SIGTERM real process: exact acknowledged and lost-ack writes, replay, child ownership')

    # An actual TLS handshake proves this socket was admitted before SIGTERM.
    # A request on it may finish; a new connection cannot enter the listener.
    if sys.platform.startswith('linux'):
        from http_tls import generate_certificate
        cert, key = generate_certificate(directory, 'stop')
        verify = ssl.create_default_context(cafile=str(cert))
        with process(binary, db, *options, '--tls-certificate', cert,
                     '--tls-private-key', key, '--request-header-timeout-ms', '10000',
                     scheme='https') as (proc, port):
            conn = HTTPSConnection('127.0.0.1', port, timeout=8, context=verify)
            try:
                conn.connect()
                proc.send_signal(signal.SIGTERM)
                until(lambda: refused(port), 'TLS listener still open')
                assert proc.poll() is None
                conn.request('GET', '/v1/live')
                reply = conn.getresponse()
                assert reply.status == 200
                reply.read()
                assert proc.wait(timeout=12) == 0
            finally:
                conn.close()
        print('SIGTERM real TLS process: admitted verified connection drained')

        # Gate only the test wrapper ahead of the real checkpoint executable.
        # This is a controller/owned-process test, not a mid-fsync crash test.
        started, release = directory / 'checkpoint-started', directory / 'checkpoint-release'
        wrapper = directory / 'native-wrapper'
        wrapper.write_text(f'#!{sys.executable}\n'
            'import os, sys, time\nfrom pathlib import Path\n'
            f'if sys.argv[1:2] == ["dataset-checkpoint"]:\n'
            f'    marker = Path({str(started)!r})\n'
            '    with marker.open("a") as log:\n'
            '        log.write(str(os.getpid()) + "\\n")\n'
            f'    gate = Path({str(release)!r})\n'
            '    deadline = time.monotonic() + 12\n'
            '    while not gate.exists():\n'
            '        assert time.monotonic() < deadline\n'
            '        time.sleep(.01)\n'
            f'os.execv({str(binary)!r}, [{str(binary)!r}, *sys.argv[1:]])\n')
        wrapper.chmod(0o700)
        with process(wrapper, db, *options, '--dataset-auto-wal-compact-segments', '2',
                     '--dataset-auto-wal-compact-interval-ms', '1000',
                     '--dataset-auto-wal-compact-timeout-ms', '12000') as (proc, port):
            try:
                until(lambda: started.exists() and started.read_text().strip().isdigit(), 'maintenance child did not start')
                owned = children(proc.pid)
                assert started.read_text().strip() in owned
                proc.send_signal(signal.SIGTERM)
                until(lambda: refused(port), 'maintenance blocked listener closure')
                assert proc.poll() is None
            finally:
                release.touch()
            assert proc.wait(timeout=18) == 0
            assert_reaped(owned)
        assert len(started.read_text().splitlines()) == 1
        assert set(cli('dataset-export', db, 'nquads').splitlines()) == expected
        assert usage()['used'] == 2
        print('SIGTERM active maintenance controller: listener closes, owned checkpoint drains, RDF and receipts preserved')


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
    with tempfile.TemporaryDirectory() as directory:
        test_stop(Path(sys.argv[1]).resolve(), Path(directory))
