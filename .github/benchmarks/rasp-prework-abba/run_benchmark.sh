#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d --observer-sha256 d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775 > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 7491a993a8e1cd942f9686cb12628516fa83abd016a0c3b20eb0b3cae0e2bead --prework-observed-sha256 "$observed" > /bench/rasp-batch-return.json
cmp /bench/rasp-batch-return.json /bench/rasp-batch-proof/result.json
cat /bench/rasp-batch-return.json
python3 -B - <<'PY_CHECK'
import json
r=json.load(open('/bench/rasp-batch-return.json'))
if r.get('final_event')!='ABBA_PASS' or r.get('timing_adequate') is not True or r.get('performance_pass') is not True:
    raise SystemExit('RASP HOLD: exact completed arms but predeclared performance qualification not met; inspect retained proof')
PY_CHECK
