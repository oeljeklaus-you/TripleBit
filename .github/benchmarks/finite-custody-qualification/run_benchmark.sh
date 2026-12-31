#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
export PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 LC_ALL=C TZ=UTC
for k in GITHUB_ACTIONS GITHUB_RUN_ID GITHUB_RUN_ATTEMPT GITHUB_SHA GITHUB_JOB; do test -n "${!k}"; done
sha256sum --check reviewed-files.sha256
sha256sum --check smf-reviewed-files.sha256
record_expiry() {
    (set -C; python3 -B /bench-code/live_expiry.py --stage "$1" > "$2")
    chmod 0400 "$2"
}
provider="$(cat /bench/finite-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import finite_admission as c,sys; c.provider_proof("/bench",sys.argv[1])' "$provider"
record_smf_expiry() {
    (set -C; python3 -B /bench-code/smf_live_expiry.py --stage "$1" > "$2")
    chmod 0400 "$2"
}
record_expiry batch /bench/expiry-before-approval.json
record_smf_expiry arm /bench/container-preapproval.json
approval="$(python3 -B /bench-code/smf_prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
record_expiry batch /bench/expiry-before-probe.json
record_smf_expiry arm /bench/container-preprobe.json
(set -C; python3 -B /bench-code/smf_observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 3999b2ca974aaa8686e317b710cf8a926e67059a7579887c7975f36889053d4c --observer-sha256 00c37eba1c6f9bea52bcd7994226e22a4a4d84105466200436ede213c22ffb11 > /bench/prework-observer-normal-return.json)
record_smf_expiry finish /bench/container-postprobe.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import finite_admission as c,sys; c.seal_benign("/bench",sys.argv[1],sys.argv[2])' "$approval" "$observed"
record_expiry batch /bench/expiry-after-probe.json
(set -C; python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 4a2ebe19fa9dac136e37eb5ad3560ed57921c91ae3d1a94e61a84e2fef83c367 --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/finite-batch-return.json)
chmod 0400 /bench/finite-batch-return.json
record_expiry finish /bench/expiry-batch-finish.json
python3 -B -c 'import finite_admission as c,sys; assert c.verify_final_files("/bench",*sys.argv[1:]) is True' 4a2ebe19fa9dac136e37eb5ad3560ed57921c91ae3d1a94e61a84e2fef83c367 "$observed" "$provider"
cmp /bench/finite-batch-return.json /bench/finite-batch-proof/result.json
cat /bench/finite-batch-return.json
