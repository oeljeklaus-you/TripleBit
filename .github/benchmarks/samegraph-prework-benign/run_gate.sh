#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 286ecf5ed17b0c3ddf76e25dba513f391e7c0a11a486952b0a2d9575344721e8 --observer-sha256 d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775 > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
python3 -B - <<'PY'
from pathlib import Path
import recovery_guard as g
import benign_probe as b
import observe_prework_probe as o
raw=g.read_regular(Path('/bench/prework-observer-normal-return.json'),g.MIB)
v=o.verify_observed_prework_probe('/bench','286ecf5ed17b0c3ddf76e25dba513f391e7c0a11a486952b0a2d9575344721e8','d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775',b.ci_context(),g.sha(raw))
g.need(raw==g.canon(v)+b'\n','actual external observer return exact')
print(raw.decode(),end='',flush=True)
PY
