"""Opt-in: measure cold receipt lookup/replay/fresh no-op HTTP writes.

Input fixtures must come from benchmark_cold_receipts.cpp setup; all 64 IDs
were actual native writes, equally distributed into 0/1/8/32/64 segments.
Each measured trial uses a fresh copy and actual installed service/wheel.
Version acquisition, fixture copying, startup and warmup are not measured.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import os
import secrets
import shutil
import sys
import subprocess
import time

sys.path.append(str(Path(__file__).resolve().parent))
from installed_http_crash_receipts import service
from triplebit_http import Client, __file__ as wheel_module

QUERY="INSERT DATA { <urn:fixed> <urn:p> <urn:o> }"


def key(n):
    return f"{n:032x}"


def summarize(n,effective,mode,operation,values):
    values.sort()
    samples=len(values)
    print(json.dumps({"source_segments":n,"segment_count":effective,"mode":mode,"op":operation,
                      "samples":samples,"p50_ms":values[samples//2],
                      "p95_ms":values[(samples*95+99)//100-1]}),flush=True)


def bench(binary,launcher,fixtures,round_no,samples):
    assert Path(wheel_module).is_relative_to(sys.prefix)
    order=[0,1,8,32,64]
    if round_no%2: order.reverse()
    for n in order:
        for bounded in (False,True):
            mode="http-bounded" if bounded else "http-ordinary"
            with TemporaryDirectory(prefix="cold-receipt-bench-") as tmp:
                root=Path(tmp)
                live=root/"live"
                shutil.copytree(fixtures/f"segments-{n}",live)
                effective=len(json.loads(subprocess.check_output([binary,
                    "dataset-write-receipt-segment-status",live],timeout=30))["segment_ids"])
                token=secrets.token_urlsafe(32)
                auth=root/"auth.json"
                fd=os.open(auth,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,"w") as stream:
                    json.dump({"version":1,"tokens":[{"role":"write",
                        "sha256":hashlib.sha256(token.encode()).hexdigest()}]},stream)
                with service(launcher,binary,live,auth,bounded) as (_,port):
                    client=Client(f"http://127.0.0.1:{port}",token=token)
                    old=client.write_receipt(key(16))
                    initial=client.write_receipt_usage()
                    assert initial.used==(0 if n else 64)
                    for i in range(8): assert client.write_receipt(key((i+1)*16))
                    for operation in ("known_lookup","gap_lookup","replay","fresh_noop_write"):
                        values=[]
                        for i in range(samples):
                            if operation=="fresh_noop_write":
                                version=client.write_receipt_usage().version
                            start=time.perf_counter_ns()
                            if operation=="known_lookup":
                                result=client.write_receipt(key((i%64+1)*16))
                            elif operation=="gap_lookup":
                                result=client.write_receipt(key((i%63+1)*16+1))
                            elif operation=="replay":
                                client.update_recorded_at(QUERY,request_id=key(16),
                                    expected_version=old.previous_version)
                            else:
                                client.update_recorded_at(QUERY,request_id=key(4096+i),
                                    expected_version=version)
                            values.append((time.perf_counter_ns()-start)/1e6)
                            if operation=="known_lookup": assert result is not None
                            elif operation=="gap_lookup": assert result is None
                        summarize(n,effective,mode,operation,values)
                    final=client.write_receipt_usage()
                    assert final.used==initial.used+samples
                    assert client.write_receipt(key(16))==old


if __name__=="__main__":
    binary,launcher,fixtures=(Path(p).absolute() for p in sys.argv[1:4])
    bench(binary,launcher,fixtures,int(sys.argv[4]),int(sys.argv[5]))
