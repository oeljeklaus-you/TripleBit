#!/bin/bash
set -euo pipefail
umask 077
cd /bench
test "$(uname -m)" = x86_64
test "$(getconf GNU_LIBC_VERSION)" = 'glibc 2.41'
dpkg-query -W libstdc++6 libgcc-s1 libpcre2-8-0 libssl3t64 binutils
cd /bench-code
sha256sum --check <<'PINS'
1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0  recovery_guard.py
e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4  benign_probe.py
b5eb162a420eaa92e985eb164ce84f8ac3aedbfa755b12770fca85a748e17ed3  prepare_probe_approval.py
c6b40835cbc77241711fdf48d37847bf98c4fc61de7431de43ac45b8f44c921a  observe_probe.py
PINS
cd /bench
GUARD=1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0
PROBE=e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4
OBSERVER=c6b40835cbc77241711fdf48d37847bf98c4fc61de7431de43ac45b8f44c921a
APPROVAL="$(python3 -B /bench-code/prepare_probe_approval.py --workspace /bench --authorization-ref independent-linux-ci-exit-readiness-gate-only-v1 --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE")"
[[ "$APPROVAL" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_probe.py --workspace /bench --approval-sha256 "$APPROVAL" --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE" --observer-sha256 "$OBSERVER" | tee /bench/gate-probe-return.json
cmp /bench/gate-probe-return.json /bench/gate-probe-observed.json
OBSERVED="$(sha256sum /bench/gate-probe-observed.json | cut -d ' ' -f1)"
[[ "$OBSERVED" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/paired_batch.py --workspace /bench --lane p1 --plan-sha256 6ddcaad2fc3eada5e78622835600bb37e604210686a8154b700f0bc728624178 --probe-observed-sha256 "$OBSERVED" | tee /bench/p1-batch-return.json
cmp /bench/p1-batch-return.json /bench/p1-batch-proof/result.json
python3 -B -c 'import json; x=json.load(open("/bench/p1-batch-return.json")); assert x["final_event"]=="ABBA_PASS" and len(x["arms"])==4 and len(x["pairs"])==2; print("P1 bounded paired measurement complete")'
