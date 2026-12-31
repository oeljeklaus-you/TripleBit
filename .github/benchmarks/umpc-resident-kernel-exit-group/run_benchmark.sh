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
provider="$(cat /bench/umpc-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import umpc_admission as c,sys; c.provider_proof("/bench",sys.argv[1])' "$provider"
record_expiry batch /bench/expiry-before-approval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
record_expiry batch /bench/expiry-before-probe.json
(set -C; python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json)
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import umpc_admission as c,sys; c.seal_benign("/bench",sys.argv[1],sys.argv[2])' "$approval" "$observed"
record_expiry batch /bench/expiry-after-probe.json
(set -C; python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 9ac1e6f2b30af92920d7444cffbf9484ada213f1727a8dc3adb2a25918e26cad --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/umpc-batch-return.json)
chmod 0400 /bench/umpc-batch-return.json
record_expiry finish /bench/expiry-batch-finish.json
python3 -B -c 'import umpc_admission as c,sys; assert c.verify_final_files("/bench",*sys.argv[1:]) is True' 9ac1e6f2b30af92920d7444cffbf9484ada213f1727a8dc3adb2a25918e26cad "$observed" "$provider"
cmp /bench/umpc-batch-return.json /bench/umpc-batch-proof/result.json
cat /bench/umpc-batch-return.json
