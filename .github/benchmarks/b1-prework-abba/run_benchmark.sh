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
python3 -B /bench-code/paired_batch.py --workspace /bench --plan-sha256 72c3c6e3a2311f8ed828c172c0807694c0f3bdedbe906691dbaf9bec4ce3ccd0 --prework-observed-sha256 "$observed" > /bench/b1-batch-return.json
cmp /bench/b1-batch-return.json /bench/b1-batch-proof/result.json
cat /bench/b1-batch-return.json
