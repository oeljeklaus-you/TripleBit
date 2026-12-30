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
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
python3 -B - <<'PY'
from pathlib import Path
import recovery_guard as g
import benign_probe as b
import observe_prework_probe as o
raw=g.read_regular(Path('/bench/prework-observer-normal-return.json'),g.MIB)
v=o.verify_observed_prework_probe('/bench','73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1','5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f',b.ci_context(),g.sha(raw))
g.need(raw==g.canon(v)+b'\n' and v['kernel_exit_stop_observed'] is True and v['ptrace_revision']=='owned-kernel-exit-stop-v1','actual external kernel-stop observer return exact')
print(raw.decode(),end='',flush=True)
PY
export PATH=/usr/bin:/bin LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC
obs="$(sha256sum /bench/prework-probe-observed.json | cut -d' ' -f1)"
[[ "$obs" =~ ^[0-9a-f]{64}$ ]]
plan="$(sha256sum /bench-code/mjs-plan.json | cut -d' ' -f1)"
[[ "$plan" =~ ^[0-9a-f]{64}$ ]]
/usr/local/bin/python3 -B /bench-code/mjs_runtime.py --plan-sha256 "$plan" --observed-sha256 "$obs"
