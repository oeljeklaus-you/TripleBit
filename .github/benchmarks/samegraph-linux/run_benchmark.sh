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
python3 -B /bench-code/observe_probe.py --workspace /bench --approval-sha256 "$APPROVAL" --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE" --observer-sha256 "$OBSERVER"
export TRIPLEBIT_CI_GUARD_SHA256="$GUARD" TRIPLEBIT_CI_PROBE_SHA256="$PROBE" TRIPLEBIT_CI_PROBE_OBSERVER_SHA256="$OBSERVER"
export TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256=9b5d15056cde833c0fa0879c5f29d6bc45f8e5b63aa1b6eecdeacb9c3068ffef
export TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256=c4e65508f4b1e3ff045cc4a83889adbc67e98fc7449447099fb86a92bda60975
export TRIPLEBIT_CI_SAMEGRAPH_RUNNER_SHA256=a41fdc5100c4031b054430a949fd6e36ca6c82dc8c0225a5329584b9c9082ac4
export TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256=bc1ce6a68fc80c1fcf284e4f0701f968ba43762dd386ca55dc5cf53e26faa162
python3 -B /bench-code/samegraph_ci_runner.py --workspace /bench --archive /bench-input/samegraph.zip
