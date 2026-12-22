#!/usr/bin/env python3
"""Opt-in verified managed default replay cache: fresh pin, faults, writes and recovery."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from http_service import serving, expect_error
from triplebit_http import Client
from triplebit_http.server import Endpoint

CLI=Path(sys.argv[1]).resolve()
def cli(*args,data=None):
    r=subprocess.run([CLI,*args],input=data,capture_output=True,timeout=60,check=True)
    return r.stdout
@contextmanager
def withhold(path):
    hidden=path.with_name(path.name+".held-test")
    path.rename(hidden)
    try:yield
    finally:hidden.rename(path)

def version(db):
    return json.loads(cli("dataset-health",db,"--with-version"))["version"]

def values(client):
    return set(row[0] for row in client.query("SELECT ?s { ?s <urn:p> <urn:o> }").rows)

def main():
    with TemporaryDirectory() as temp:
        root=Path(temp); db=root/"managed"; backup=root/"backup"
        cli("dataset-create",db)
        cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:seed> <urn:p> <urn:o> . GRAPH <urn:named> { <urn:other> <urn:p> <urn:o> } }")
        cli("dataset-checkpoint",db,"--memory-mib","8")
        cli("dataset-vacuum",db)
        before=set(db.glob("graph-*.tb"))
        cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:wal> <urn:p> <urn:o> }")
        segments=list(db.glob("delta-*.txn"))
        assert len(segments)==1,segments
        wal=segments[0]; original=wal.read_bytes()
        # Locate default and named base paths by graph-scoped exports.
        # Only one referenced WAL; default base name is encoded in its
        # graph-identity prefix. Use catalog names to distinguish bases.
        identity="-".join(wal.name.split("-")[1:3])
        default=next(p for p in before if p.name.startswith("graph-"+identity+"-"))
        other=next(p for p in before if p!=default)
        cli("dataset-backup",db,backup)
        try:
            Endpoint(CLI,db,dataset=True,dataset_disk_reads=True,dataset_reuse_default_reads=True)
        except ValueError:pass
        else:raise AssertionError("reuse without default read scoping accepted")
        options=dict(dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,dataset_reuse_default_reads=True,workers=1)
        with serving(CLI,db,True,**options) as url:
            client=Client(url)
            expected={"<urn:seed>","<urn:wal>"}
            for _ in range(4):assert values(client)==expected
            assert client.query("ASK { <urn:wal> <urn:p> <urn:o> }")
            # Scoped cache must not hide an unrelated graph error from an
            # unscoped request or the readiness probe.
            with withhold(other):
                assert values(client)==expected
                expect_error(lambda:client.query("SELECT ?s { GRAPH <urn:named> { ?s <urn:p> <urn:o> } }"),500,"engine_error")
                try: urlopen(url+"/v1/ready",timeout=5)
                except HTTPError as err: assert err.code==503
                else: raise AssertionError("readiness hid missing named graph")
            assert values(client)==expected
            with withhold(wal):
                expect_error(lambda:values(client),500,"engine_error")
            assert values(client)==expected
            # Mutate bytes without changing HEAD, then restore mtime.
            # Cached replay must be rejected rather than returning old rows.
            stamp=wal.stat()
            bad=bytearray(original);bad[-1]^=1;wal.write_bytes(bad)
            os.utime(wal,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
            expect_error(lambda:values(client),500,"engine_error")
            wal.write_bytes(original)
            assert values(client)==expected
            replacement=wal.with_name("replacement-test")
            replacement.write_bytes(original);os.replace(replacement,wal)
            assert values(client)==expected
            with withhold(default):
                expect_error(lambda:values(client),500,"engine_error")
            assert values(client)==expected
            data=default.read_bytes();corrupt=bytearray(data);corrupt[-1]^=1
            default.write_bytes(corrupt)
            expect_error(lambda:values(client),500,"engine_error")
            default.write_bytes(data)
            assert values(client)==expected
            # An independently updated advisory statistics sidecar is a
            # conservative bypass, not a cache hit against old estimates.
            cli("dataset-analyze",db,"--graph","DEFAULT")
            sidecar=Path(str(default)+".stats")
            assert sidecar.is_file()
            assert values(client)==expected
            sidecar.unlink()
            assert values(client)==expected
            # Native writes from another process advance catalog while
            # the service worker is alive. Concurrent reads may see either
            # exact commit, never a partial or stale-after-commit answer.
            next_values=expected|{"<urn:new>"}
            def reads():
                c=Client(url)
                for _ in range(10):assert values(c) in (expected,next_values)
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending=pool.submit(reads)
                cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:new> <urn:p> <urn:o> }")
                pending.result(timeout=30)
            assert values(client)==next_values
            # A new corrupt suffix cannot publish a partially extended
            # view. Repair forces a full admission; a corrupt old prefix
            # on a later version must also decline extension.
            previous_wals=set(db.glob("delta-*.txn"))
            cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:suffix> <urn:p> <urn:o> }")
            new_wals=set(db.glob("delta-*.txn"))-previous_wals
            assert len(new_wals)==1
            appended=new_wals.pop(); good=appended.read_bytes()
            bad=bytearray(good);bad[-1]^=1;appended.write_bytes(bad)
            expect_error(lambda:values(client),500,"engine_error")
            appended.write_bytes(good)
            next_values.add("<urn:suffix>")
            assert values(client)==next_values
            cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:prefix-check> <urn:p> <urn:o> }")
            bad=bytearray(original);bad[-1]^=1
            stamp=wal.stat();wal.write_bytes(bad)
            os.utime(wal,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
            expect_error(lambda:values(client),500,"engine_error")
            wal.write_bytes(original)
            next_values.add("<urn:prefix-check>")
            assert values(client)==next_values
            # Worker-local write resets cache; checkpoint and vacuum must
            # not be blocked by a retained native catalog reader lock.
            client.update("DELETE DATA { <urn:seed> <urn:p> <urn:o> }")
            next_values.remove("<urn:seed>")
            assert values(client)==next_values
            cli("dataset-checkpoint",db,"--memory-mib","8")
            cli("dataset-vacuum",db)
            assert values(client)==next_values
            cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:after> <urn:p> <urn:o> }")
            assert values(client)==next_values|{"<urn:after>"}
            # Restore a historical snapshot at a new catalog, then swap
            # the directory under the same path. Cached old files cannot
            # stand in for the new committed root.
            restored=root/"restored"
            cli("dataset-restore",backup,restored)
            db.rename(root/"parked")
            restored.rename(db)
            assert values(client)==expected
        cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:fixed> <urn:p> <urn:o> }")
        expected|={"<urn:fixed>"}
        token=version(db)
        with serving(CLI,db,False,**options,fixed_catalog_version=token) as url:
            c=Client(url)
            assert values(c)==expected
            assert values(c)==expected
            cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:later> <urn:p> <urn:o> }")
            expect_error(lambda:values(c),409,"stale_dataset")
    print("Managed default replay cache: opt-in, exact scoped reads, missing/corrupt/replaced files, concurrent writes, vacuum, restore and fixed stale version passed")
if __name__=="__main__":main()
