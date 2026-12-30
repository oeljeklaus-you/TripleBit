#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
python3 -B /bench-code/live_expiry.py --stage batch > /bench/expiry-before-approval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/live_expiry.py --stage batch > /bench/expiry-before-probe.json
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/live_expiry.py --stage batch > /bench/expiry-after-probe.json
provider="$(cat /bench/sepe-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 9b456569c4861692a15d6dac920aad4b0e73fd986cb6c3d027e7126898a4ab85 --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/sepe-batch-return.json
python3 -B /bench-code/live_expiry.py --stage finish > /bench/expiry-batch-finish.json
python3 -B -c 'import json,live_expiry as l; a=json.load(open("/bench/sepe-batch-return.json"))["expiry_finish"]; b=json.load(open("/bench/expiry-batch-finish.json")); assert a==l.evaluate("finish",a["observed_utc_epoch_ns"]) and b==l.evaluate("finish",b["observed_utc_epoch_ns"]) and a["observed_utc_epoch_ns"]<=b["observed_utc_epoch_ns"]'
cmp /bench/sepe-batch-return.json /bench/sepe-batch-proof/result.json
cat /bench/sepe-batch-return.json
