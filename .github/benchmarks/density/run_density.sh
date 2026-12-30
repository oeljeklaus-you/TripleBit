#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
[[ "$DENSITY_CLASS" =~ ^[0-7]$ ]]
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
provider="$(cat /bench/density-provider-sha.txt)"
[[ "$provider" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/density_observe.py --workspace /bench --plan-sha256 fa1e77696b8ce9f352557a92b28ac3651117e6228b53ec69db1aae337a023dae --prework-observed-sha256 "$observed" --provider-sha256 "$provider" > /bench/density-normal-return.json
cmp /bench/density-normal-return.json /bench/density-arm-proof/observed.json
cat /bench/density-normal-return.json
