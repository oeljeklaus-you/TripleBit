#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
# Exact scoped candidate: publish only after external review of final tree and actual ordinary proof.
python3 -B - <<'PYPLAN'
import json
p=json.load(open('/bench-code/reviewed-plan.json'));assert p['ordinary_ci_verified'] is True and p['native_authorized'] is True
PYPLAN
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 286ecf5ed17b0c3ddf76e25dba513f391e7c0a11a486952b0a2d9575344721e8 --observer-sha256 d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775 > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | cut -d ' ' -f 1)"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
export TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256="$observed"
export TRIPLEBIT_CI_GUARD_SHA256=1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0
export TRIPLEBIT_CI_SG_REVIEWED_PLAN_SHA256=3b28e61e42154ab5aa421f3f3950aa6a566c2d5cc141a0c3fca5726a495d0ba1
export TRIPLEBIT_CI_PROBE_SHA256=e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4
export TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256=82c7f8d3b600af71a1602979b5a6ea21b6e3ecaba4941ccadefd4560063315fa
export TRIPLEBIT_CI_SG_PREWORK_LAUNCHER_SHA256=286ecf5ed17b0c3ddf76e25dba513f391e7c0a11a486952b0a2d9575344721e8
export TRIPLEBIT_CI_SG_PREWORK_OBSERVER_SHA256=d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775
export TRIPLEBIT_CI_SG_PREWORK_SOURCE_SHA256=ce352082a3a888e188ecd201e46dce4fa32fb46690dee71dc4445c704ce52288
export TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256=66c83a9cef3636cafe1f87df6e882a727fa9c8dcc1e4e2251d2e7f440bbfc989
export TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256=031d926f60d9e591896d4761f8b918483889d2375be2f43b2e61eb921cfec43a
export TRIPLEBIT_CI_SAMEGRAPH_RUNNER_SHA256=6176ef7f0af829de86dafa1b41e5708c71cf26bf6d5908258135a0c2cf3302a3
export TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256=bc1ce6a68fc80c1fcf284e4f0701f968ba43762dd386ca55dc5cf53e26faa162
python3 -B /bench-code/samegraph_ci_runner.py --workspace /bench --archive /bench-input/samegraph.zip
