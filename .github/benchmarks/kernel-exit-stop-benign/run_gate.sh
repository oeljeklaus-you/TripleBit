#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
python3 -B /bench-code/live_expiry.py --stage arm > /bench/container-preapproval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/live_expiry.py --stage arm > /bench/container-preprobe.json
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json
python3 -B /bench-code/live_expiry.py --stage finish > /bench/container-postprobe.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
python3 -B - <<'PY'
from pathlib import Path
import recovery_guard as g
import benign_probe as b
import observe_prework_probe as o
raw=g.read_regular(Path('/bench/prework-observer-normal-return.json'),g.MIB)
v=o.verify_observed_prework_probe('/bench','7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20','5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f',b.ci_context(),g.sha(raw))
g.need(raw==g.canon(v)+b'\n','actual external observer return exact')
print(raw.decode(),end='',flush=True)
PY
