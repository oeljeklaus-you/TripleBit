#!/bin/bash
set -euo pipefail
umask 077
cd /bench
test "$(uname -m)" = x86_64
test "$(getconf GNU_LIBC_VERSION)" = 'glibc 2.41'
dpkg-query -W libstdc++6 libgcc-s1 libpcre2-8-0 libssl3t64 binutils
cd /bench-code
sha256sum --check <<'PINS'
5aa70eb617b8b9fb6b42d496fb481c95b9a8573dd1f3168a4cb82b248d9db145  recovery_guard.py
9913a36e0f4bbcad0765c5f3492928582e7379c3c3ce4e740f678ec954d8e7d4  benign_probe.py
b5eb162a420eaa92e985eb164ce84f8ac3aedbfa755b12770fca85a748e17ed3  prepare_probe_approval.py
fa9104f0a1a6f37bacb46cbfe11f4dd47098c7bd703842d8cec2b85060375207  observe_probe.py
PINS
cd /bench
GUARD=5aa70eb617b8b9fb6b42d496fb481c95b9a8573dd1f3168a4cb82b248d9db145
PROBE=9913a36e0f4bbcad0765c5f3492928582e7379c3c3ce4e740f678ec954d8e7d4
OBSERVER=fa9104f0a1a6f37bacb46cbfe11f4dd47098c7bd703842d8cec2b85060375207
APPROVAL="$(python3 -B /bench-code/prepare_probe_approval.py --workspace /bench --authorization-ref independent-linux-ci-exit-race-gate-only-v1 --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE")"
[[ "$APPROVAL" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_probe.py --workspace /bench --approval-sha256 "$APPROVAL" --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE" --observer-sha256 "$OBSERVER" | tee /bench/gate-probe-return.json
cmp /bench/gate-probe-return.json /bench/gate-probe-observed.json
OBSERVED="$(sha256sum /bench/gate-probe-observed.json | cut -d ' ' -f1)"
[[ "$OBSERVED" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/paired_batch.py --workspace /bench --lane p1 --plan-sha256 c9bfef580112d58396ad0e0847172499495e325c4788472dd5360585f5e0c19f --probe-observed-sha256 "$OBSERVED" | tee /bench/p1-batch-return.json
cmp /bench/p1-batch-return.json /bench/p1-batch-proof/result.json
python3 -B -c 'import json; x=json.load(open("/bench/p1-batch-return.json")); assert x["final_event"]=="ABBA_PASS" and len(x["arms"])==4 and len(x["pairs"])==2; print("P1 bounded paired measurement complete")'
