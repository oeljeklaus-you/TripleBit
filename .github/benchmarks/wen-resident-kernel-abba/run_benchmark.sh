#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
python3 -B /bench-code/live_expiry.py --stage batch
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/live_expiry.py --stage batch
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
provider="$(cat /bench/resident-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/live_expiry.py --stage batch
python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 482fab56e07ef0a2643313f9fd557db7b745939148649a2255dd47aa41e16f18 --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/resident-batch-return.json
python3 -B /bench-code/live_expiry.py --stage finish
cmp /bench/resident-batch-return.json /bench/resident-batch-proof/result.json
cat /bench/resident-batch-return.json
