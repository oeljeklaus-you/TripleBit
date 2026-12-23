"""Disposable, opt-in full active-quota rotation and restart qualification."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time

from http_service import serving
from triplebit_http import Client, ServiceError
from triplebit_http.auth import AuthPolicy


def qualify(binary, root, capacity):
    live, backup, candidate = (root / name for name in ('live', 'backup', 'candidate'))
    tokens = {role: secrets.token_urlsafe(32) for role in ('operator', 'write')}
    auth = root / 'auth.json'
    auth.write_text(json.dumps({'version': 2, 'tokens': [
        {'role': role, 'principal_id': role, 'sha256': hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    auth.chmod(0o600)
    options = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   dataset_bounded_data_writes=True, dataset_disk_reads=True,
                   auth_policy=AuthPolicy.load(auth), timeout_ms=20000)

    def cli(*args):
        return subprocess.check_output([binary, *map(str, args)], timeout=120)

    def obj(*args):
        return json.loads(cli(*args))

    def usage():
        return obj('dataset-write-receipts', live)

    def key(n):
        return f'{n:032x}'

    def payload(n):
        if n in {1, capacity // 2, capacity, capacity + 1}:
            return f'INSERT DATA {{ _:item <urn:commit> <urn:row:{n}> }}'
        return 'PREFIX ex: <urn:example:> # no operations'

    def reject(call, status, code):
        try:
            call()
        except ServiceError as exc:
            assert (exc.status, exc.code) == (status, code), exc
        else:
            raise AssertionError(f'expected {status} {code}')

    def enumerate_active(operator):
        page = operator.active_receipts(limit=100)
        first, rows = page, list(page.receipts)
        while page.next_after is not None:
            page = operator.active_receipts(limit=100, after=page.next_after, version=first.usage.version)
            assert page.usage == first.usage
            rows.extend(page.receipts)
        assert len(rows) == first.usage.used
        return first, rows

    cli('dataset-create', live)
    cli('dataset-write-receipt-limit', live, capacity)
    cli('dataset-write-receipt-policy', live, '--require-fenced', '--expect-version', usage()['version'])
    known = {}
    start = time.monotonic()
    with serving(binary, live, True, **options) as url:
        writer, operator = (Client(url, token=tokens[role], timeout=30) for role in ('write', 'operator'))
        for n in range(1, capacity + 1):
            version = writer.write_receipt_usage().version
            writer.update_recorded_at(payload(n), request_id=key(n), expected_version=version)
            if n in (1, capacity // 2, capacity - 1, capacity):
                known[n] = writer.write_receipt(key(n))
                assert known[n].previous_version == version
            if n % 256 == 0:
                print(f'{n}/{capacity} recorded, {time.monotonic()-start:.2f}s', flush=True)
        first, rows = enumerate_active(operator)
        assert [r.request_id for r in rows] == [key(n) for n in range(1, capacity + 1)]
        assert first.usage.remaining == 0
        assert all(rows[n-1] == val for n,val in known.items())
        pin = first.usage.version
        rdf_before = cli('dataset-export', live, 'nquads')
        head = (live / 'HEAD').read_bytes()
        denied_at = time.monotonic()
        reject(lambda: writer.update_recorded_at(payload(capacity+1), request_id=key(capacity+1), expected_version=pin), 507, 'write_receipt_capacity')
        assert writer.write_receipt(key(capacity+1)) is None and (live/'HEAD').read_bytes() == head
        assert cli('dataset-export',live,'nquads') == rdf_before
        print('full quota: new ID refused; HEAD and RDF unchanged', flush=True)
        stage_start = time.monotonic()
        cli('dataset-backup', live, backup, '--expect-version', pin)
        archive_id = obj('dataset-backup-verify', backup, '--with-archive-id')['archive_id']
        args = [live, backup, candidate, '--expect-version', pin, '--expect-archive-id', archive_id]
        segment = obj('dataset-write-receipt-segment-stage', *args)['segment_id']
        args += ['--expect-segment-id', segment]
        obj('dataset-write-receipt-segment-verify', *args)
        assert (live/'HEAD').read_bytes() == head
        rotate_start = time.monotonic()
        result = obj('dataset-write-receipt-rotate', *args)
        rotate_end = time.monotonic()
        assert result['rotated_receipts'] == capacity and result['receipt_usage']['used'] == 0
        fresh = writer.write_receipt_usage()
        assert fresh.used == 0 and fresh.remaining == capacity
        reject(lambda: operator.active_receipts(limit=100, after=first.next_after, version=pin), 409, 'stale_dataset')
        assert operator.active_receipts().receipts == ()
        writer.update_recorded_at(payload(capacity+1), request_id=key(capacity+1), expected_version=fresh.version)
        resumed_at = time.monotonic()
        fresh_receipt = writer.write_receipt(key(capacity+1))
        assert fresh_receipt.inserted == 1
        assert writer.write_receipt_usage().used == 1
        for n, receipt in known.items():
            assert writer.write_receipt(key(n)) == receipt
            writer.update_recorded_at(payload(n), request_id=key(n), expected_version=receipt.previous_version)
            assert writer.write_receipt(key(n)) == receipt
        assert writer.write_receipt_usage().used == 1
        print(json.dumps({'capacity':capacity,'fill_seconds':round(denied_at-start,3),
            'backup_stage_verify_seconds':round(rotate_start-stage_start,3),
            'rotation_seconds':round(rotate_end-rotate_start,3),
            'refused_to_resumed_seconds':round(resumed_at-denied_at,3)}), flush=True)
    cli('dataset-verify',live)
    with serving(binary,live,True,**options) as url:
        writer, operator = (Client(url, token=tokens[role], timeout=30) for role in ('write','operator'))
        _, active = enumerate_active(operator)
        assert active == [fresh_receipt]
        for receipt in rows:
            assert writer.write_receipt(receipt.request_id) == receipt
        assert writer.write_receipt(key(capacity+1)) == fresh_receipt
        before = cli('dataset-export',live,'nquads')
        for n,receipt in known.items():
            writer.update_recorded_at(payload(n),request_id=key(n),expected_version=receipt.previous_version)
        assert cli('dataset-export',live,'nquads') == before
    rdf = before.splitlines()
    assert len(rdf) == 4
    assert all(sum(f'<urn:row:{n}>'.encode() in row for row in rdf)==1 for n in (1,capacity//2,capacity,capacity+1))
    print(f'PASS: {capacity} cold receipts + one active receipt verified after reopening; exact four RDF statements',flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary',type=Path)
    parser.add_argument('--capacity',type=int,choices=(1024,4096),default=1024)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='triplebit-rotation-qualification-') as tmp:
        qualify(args.binary.resolve(),Path(tmp),args.capacity)
