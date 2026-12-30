#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
export PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 LC_ALL=C TZ=UTC
for k in GITHUB_ACTIONS GITHUB_RUN_ID GITHUB_RUN_ATTEMPT GITHUB_SHA GITHUB_JOB; do test -n "${!k}"; done
sha256sum --check reviewed-files.sha256
record_expiry() {
    (set -C; python3 -B /bench-code/live_expiry.py --stage "$1" > "$2")
    chmod 0400 "$2"
}
provider="$(cat /bench/wric-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import wric_admission as c,sys; c.provider_proof("/bench",sys.argv[1])' "$provider"
record_expiry batch /bench/expiry-before-approval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
record_expiry batch /bench/expiry-before-probe.json
(set -C; python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json)
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import wric_admission as c,sys; c.seal_benign("/bench",sys.argv[1],sys.argv[2])' "$approval" "$observed"
record_expiry batch /bench/expiry-after-probe.json
(set -C; python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 00955528c86d3bb696698e044e89b8dc34096255446841d8c6ae6efadea444c9 --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/wric-batch-return.json)
chmod 0400 /bench/wric-batch-return.json
record_expiry finish /bench/expiry-batch-finish.json
python3 -B -c 'import wric_admission as c,sys; assert c.verify_final_files("/bench",*sys.argv[1:]) is True' 00955528c86d3bb696698e044e89b8dc34096255446841d8c6ae6efadea444c9 "$observed" "$provider"
cmp /bench/wric-batch-return.json /bench/wric-batch-proof/result.json
cat /bench/wric-batch-return.json
