#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
# The previously successful harmless gate used the pinned image Python.
# Verify the exact interpreter before cleaning the native PATH; no fallback.
test "$(command -v python3)" = /usr/local/bin/python3
test -x /usr/local/bin/python3
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d --observer-sha256 d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775 > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
python3 -B - <<'PY'
from pathlib import Path
import recovery_guard as g
import benign_probe as b
import observe_prework_probe as o
raw=g.read_regular(Path('/bench/prework-observer-normal-return.json'),g.MIB)
v=o.verify_observed_prework_probe('/bench','7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d','d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775',b.ci_context(),g.sha(raw))
g.need(raw==g.canon(v)+b'\n','actual external observer return exact')
print(raw.decode(),end='',flush=True)
PY
export PATH=/usr/bin:/bin LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC
obs="$(sha256sum /bench/prework-probe-observed.json | cut -d' ' -f1)"
[[ "$obs" =~ ^[0-9a-f]{64}$ ]]
plan="$(sha256sum /bench-code/degree-plan.json | cut -d' ' -f1)"
[[ "$plan" =~ ^[0-9a-f]{64}$ ]]
/usr/local/bin/python3 -B /bench-code/degree_runtime.py --plan-sha256 "$plan" --observed-sha256 "$obs"
