#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
capture_expiry() {
  local stage="$1" dst="$2"
  test ! -e "$dst" && test ! -L "$dst"
  (set -C; python3 -B /bench-code/live_expiry.py --stage "$stage" > "$dst")
  chmod 400 "$dst"
  cat "$dst"
}
capture_expiry batch /bench/dpc-provider/container-start-expiry.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
capture_expiry batch /bench/dpc-provider/before-harmless-expiry.json
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
provider="$(cat /bench/resident-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
capture_expiry batch /bench/dpc-provider/after-harmless-expiry.json
python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 3f00b641b3e5c5170a52e0fbe4e29395ddc3e3b83d0f3969265f345890844362 --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/resident-batch-return.json
capture_expiry finish /bench/resident-batch-proof/outer-final-expiry.json
cmp /bench/resident-batch-return.json /bench/resident-batch-proof/result.json
python3 -B -c "import dpc_resident_admission as c; assert c.verify_outer_finish('/bench')"
cat /bench/resident-batch-return.json
