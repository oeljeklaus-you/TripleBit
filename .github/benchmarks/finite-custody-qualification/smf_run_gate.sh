#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check smf-reviewed-files.sha256
(set -C; python3 -B /bench-code/smf_live_expiry.py --stage arm > /bench/container-preapproval.json)
chmod 0400 /bench/container-preapproval.json
approval="$(python3 -B /bench-code/smf_prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
(set -C; python3 -B /bench-code/smf_live_expiry.py --stage arm > /bench/container-preprobe.json)
chmod 0400 /bench/container-preprobe.json
(set -C; python3 -B /bench-code/smf_observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 3999b2ca974aaa8686e317b710cf8a926e67059a7579887c7975f36889053d4c --observer-sha256 00c37eba1c6f9bea52bcd7994226e22a4a4d84105466200436ede213c22ffb11 > /bench/prework-observer-normal-return.json)
(set -C; python3 -B /bench-code/smf_live_expiry.py --stage finish > /bench/container-postprobe.json)
chmod 0400 /bench/container-postprobe.json /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json /bench/prework-probe-run1/terminal.json /bench/prework-probe-run1/default-scope.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
python3 -B - <<'PY'
from pathlib import Path
import recovery_guard as g
import benign_probe as b
import smf_observe_prework_probe as o
raw=g.read_regular(Path('/bench/prework-observer-normal-return.json'),g.MIB)
v=o.verify_observed_prework_probe('/bench','3999b2ca974aaa8686e317b710cf8a926e67059a7579887c7975f36889053d4c','00c37eba1c6f9bea52bcd7994226e22a4a4d84105466200436ede213c22ffb11',b.ci_context(),g.sha(raw))
g.need(raw==g.canon(v)+b'\n','actual external observer return exact')
print(raw.decode(),end='',flush=True)
PY
