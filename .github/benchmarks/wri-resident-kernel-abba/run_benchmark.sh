#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
record_expiry() {
    (set -C; python3 -B /bench-code/live_expiry.py --stage "$1" > "$2")
    chmod 0400 "$2"
}
record_expiry batch /bench/expiry-before-approval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
record_expiry batch /bench/expiry-before-probe.json
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
record_expiry batch /bench/expiry-after-probe.json
provider="$(cat /bench/resident-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 ea68dc1ddfac2554adcd9a00b638ef4fff4df2f3be49547127d8f436b70cd6e2 --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/resident-batch-return.json
record_expiry finish /bench/expiry-batch-finish.json
python3 -B -c 'import json,hashlib,live_expiry as l,recovery_guard as g; r=json.load(open("/bench/resident-batch-return.json")); a=json.load(open("/bench/resident-batch-proof/approval.json")); x=r["expiry_finish"]; y=json.load(open("/bench/expiry-batch-finish.json")); assert x==l.evaluate("finish",x["observed_utc_epoch_ns"]) and y==l.evaluate("finish",y["observed_utc_epoch_ns"]) and x["observed_utc_epoch_ns"]<=y["observed_utc_epoch_ns"]; assert r["expiry_chain"]==a["expiry_chain"] and r["expiry_chain_sha256"]==a["expiry_chain_sha256"]==g.sha(g.canon(a["expiry_chain"])) and r["expiry_file_sha256"]==a["expiry_file_sha256"] and r["performance_decision"]["no_automatic_merge"] is True'
cmp /bench/resident-batch-return.json /bench/resident-batch-proof/result.json
cat /bench/resident-batch-return.json
