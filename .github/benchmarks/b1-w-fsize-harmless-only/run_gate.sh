#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
python3 -B /bench-code/live_expiry.py --stage arm > /bench/container-preapproval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/live_expiry.py --stage arm > /bench/container-preprobe.json
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 42dcdd0fea3f97a4dd8dd41cd3cb4606627afc938df37e3e478fadae8d15c611 --observer-sha256 6fb9393bd106684767ef7ed1b6cc04a885a815973dc81392643aa3d55a41f469 > /bench/prework-observer-normal-return.json
python3 -B /bench-code/live_expiry.py --stage finish > /bench/container-postprobe.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
python3 -B - <<'PY'
from pathlib import Path
import recovery_guard as g
import benign_probe as b
import observe_prework_probe as o
raw=g.read_regular(Path('/bench/prework-observer-normal-return.json'),g.MIB)
v=o.verify_observed_prework_probe('/bench','42dcdd0fea3f97a4dd8dd41cd3cb4606627afc938df37e3e478fadae8d15c611','6fb9393bd106684767ef7ed1b6cc04a885a815973dc81392643aa3d55a41f469',b.ci_context(),g.sha(raw))
g.need(raw==g.canon(v)+b'\n','actual external observer return exact')
print(raw.decode(),end='',flush=True)
PY
