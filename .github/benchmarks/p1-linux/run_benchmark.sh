#!/bin/bash
set -euo pipefail
umask 077
cd /bench
test "$(uname -m)" = x86_64
test "$(getconf GNU_LIBC_VERSION)" = 'glibc 2.41'
dpkg-query -W libstdc++6 libgcc-s1 libpcre2-8-0 libssl3t64 binutils
cd /bench-code
sha256sum --check <<'PINS'
fd9ecb236173e422eb653c9fbee63bffcc99732360c2abcab88d51ef67f4756d  recovery_guard.py
30120391776eefb6ea1521d5665e5e45cc6a82bc1c63297bf6902af4ab97a317  benign_probe.py
b5eb162a420eaa92e985eb164ce84f8ac3aedbfa755b12770fca85a748e17ed3  prepare_probe_approval.py
d883583f0fbec3604b7afe5b0ecb8c1cb814288837766c25cb468272a61043ca  observe_probe.py
PINS
cd /bench
GUARD=fd9ecb236173e422eb653c9fbee63bffcc99732360c2abcab88d51ef67f4756d
PROBE=30120391776eefb6ea1521d5665e5e45cc6a82bc1c63297bf6902af4ab97a317
OBSERVER=d883583f0fbec3604b7afe5b0ecb8c1cb814288837766c25cb468272a61043ca
APPROVAL="$(python3 -B /bench-code/prepare_probe_approval.py --workspace /bench --authorization-ref independent-linux-ci-gate-only-v1 --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE")"
[[ "$APPROVAL" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_probe.py --workspace /bench --approval-sha256 "$APPROVAL" --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE" --observer-sha256 "$OBSERVER" | tee /bench/gate-probe-return.json
cmp /bench/gate-probe-return.json /bench/gate-probe-observed.json
OBSERVED="$(sha256sum /bench/gate-probe-observed.json | cut -d ' ' -f1)"
[[ "$OBSERVED" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/paired_batch.py --workspace /bench --lane p1 --plan-sha256 b1ff5c9146a82ebaf2e85ebdebf51e72a0cb7a1913fb6bf184af43ca4580ed50 --probe-observed-sha256 "$OBSERVED" | tee /bench/p1-batch-return.json
cmp /bench/p1-batch-return.json /bench/p1-batch-proof/result.json
python3 -B -c 'import json; x=json.load(open("/bench/p1-batch-return.json")); assert x["final_event"]=="ABBA_PASS" and len(x["arms"])==4 and len(x["pairs"])==2; print("P1 bounded paired measurement complete")'
