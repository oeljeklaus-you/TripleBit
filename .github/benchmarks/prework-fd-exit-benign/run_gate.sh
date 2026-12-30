#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 d68cc798593ca33078995b8cf60d27b274a09ee290a08784a9bae5e70ee2c08f --observer-sha256 20df4e628cfa637b08d01ad63fd6eb14745cdadd8e8c5523eebe5badcc400ba3 > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
python3 -B - <<'PY'
from pathlib import Path
import recovery_guard as g
import benign_probe as b
import observe_prework_probe as o
raw=g.read_regular(Path('/bench/prework-observer-normal-return.json'),g.MIB)
v=o.verify_observed_prework_probe('/bench','d68cc798593ca33078995b8cf60d27b274a09ee290a08784a9bae5e70ee2c08f','20df4e628cfa637b08d01ad63fd6eb14745cdadd8e8c5523eebe5badcc400ba3',b.ci_context(),g.sha(raw))
g.need(raw==g.canon(v)+b'\n','actual external observer return exact')
print(raw.decode(),end='',flush=True)
PY
