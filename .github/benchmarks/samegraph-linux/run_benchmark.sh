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
export TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256=eb55c3bb38a41bf3a629a4f8bc13a74b3c279487832bf2ab76cbc7bfe00db8e3
export TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256=c4e65508f4b1e3ff045cc4a83889adbc67e98fc7449447099fb86a92bda60975
export TRIPLEBIT_CI_SAMEGRAPH_RUNNER_SHA256=18e5e4a02602c562a4c7a435682204f35e7e6dccd4364e6c0c676d38fdce91ea
python3 -B /bench-code/samegraph_ci_runner.py --workspace /bench --archive /bench-input/samegraph.zip
