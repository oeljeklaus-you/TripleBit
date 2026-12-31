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
provider="$(cat /bench/finite-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import finite_admission as c,sys; c.provider_proof("/bench",sys.argv[1])' "$provider"
record_expiry batch /bench/expiry-before-approval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
record_expiry batch /bench/expiry-before-probe.json
(set -C; python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 dc72188cef95dcfd3a3590dda7575f3145a30a035c95da7c9911caf020e494b3 --observer-sha256 93fb1986a9435e16c521ea383dd953915d3cbe8623e32e79a22d407593dcc2fb > /bench/prework-observer-normal-return.json)
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
python3 -B -c 'import finite_admission as c,sys; c.seal_benign("/bench",sys.argv[1],sys.argv[2])' "$approval" "$observed"
record_expiry batch /bench/expiry-after-probe.json
(set -C; python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 664e23c9283cac35fdd5fca550e099fd549f0b59ee353dacb777a53a2cfb2eb8 --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/finite-batch-return.json)
chmod 0400 /bench/finite-batch-return.json
record_expiry finish /bench/expiry-batch-finish.json
python3 -B -c 'import paired_batch as c,sys; assert c.verify_diagnostic_final("/bench",*sys.argv[1:]) is True' 664e23c9283cac35fdd5fca550e099fd549f0b59ee353dacb777a53a2cfb2eb8 "$observed" "$provider"
cmp /bench/finite-batch-return.json /bench/finite-batch-proof/result.json
cat /bench/finite-batch-return.json
