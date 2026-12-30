#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 d68cc798593ca33078995b8cf60d27b274a09ee290a08784a9bae5e70ee2c08f --observer-sha256 20df4e628cfa637b08d01ad63fd6eb14745cdadd8e8c5523eebe5badcc400ba3 > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
provider="$(cat /bench/rdp-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 59fb587c27e75f751db65ba4558cd9c2d93b096deacdba9e90d914783d24e66e --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/rdp-batch-return.json
cmp /bench/rdp-batch-return.json /bench/rdp-batch-proof/result.json
cat /bench/rdp-batch-return.json
