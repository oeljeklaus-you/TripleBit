#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
python3 -B - <<'PYPLAN'
import json
p=json.load(open('/bench-code/reviewed-plan.json'))
assert p['native_authorized'] is True and p['all_four_exact_accepted_required'] is True and p['operation']=='write' and p['shape']=='multi' and p['historical_timing_reuse'] is False
PYPLAN
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 286ecf5ed17b0c3ddf76e25dba513f391e7c0a11a486952b0a2d9575344721e8 --observer-sha256 d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775 > /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | cut -d ' ' -f 1)"
[[ "$observed" =~ ^[0-9a-f]{64}$ ]]
export TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256="$observed"
export TRIPLEBIT_CI_GUARD_SHA256=1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0
export TRIPLEBIT_CI_PROBE_SHA256=e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4
export TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256=82c7f8d3b600af71a1602979b5a6ea21b6e3ecaba4941ccadefd4560063315fa
export TRIPLEBIT_CI_SG_PREWORK_LAUNCHER_SHA256=286ecf5ed17b0c3ddf76e25dba513f391e7c0a11a486952b0a2d9575344721e8
export TRIPLEBIT_CI_SG_PREWORK_OBSERVER_SHA256=d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775
export TRIPLEBIT_CI_SG_PREWORK_SOURCE_SHA256=ce352082a3a888e188ecd201e46dce4fa32fb46690dee71dc4445c704ce52288
export TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256=031d926f60d9e591896d4761f8b918483889d2375be2f43b2e61eb921cfec43a
export TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256=bc1ce6a68fc80c1fcf284e4f0701f968ba43762dd386ca55dc5cf53e26faa162
export TRIPLEBIT_CI_A1_TERMINAL_VERIFY_SHA256=5c51b3042c96c308baf1da67bcbc4b71c22e43991a18c064d7d8ddd0b84f1d70
export TRIPLEBIT_CI_A1_MODEL_SHA256=58fc375b5e5b456e31dc08b24dcd88886b0f1c29d529a2ced7f2ce2ae8bcf456
export TRIPLEBIT_CI_A1_METRICS_SHA256=ba30d69cce7a8a89c0d47b3ac7dc9bfc76354dd757b5ae93252c3c2f2fb60c07
export TRIPLEBIT_CI_A1_RUNNER_SHA256=cff8e25e5045c22a3bed0bbf3ee903c9d36c7978d22a813c9000c2ce054bbded
export TRIPLEBIT_CI_A1_PLAN_SHA256=f15cc70054704899f6d17d9b63c305dfa394c9e7c61f17f4243a7a9365e8caea
export TRIPLEBIT_CI_A1_PAIR_PROOF_SHA256=9d8cee06b0b24dac220bed39646665b5cd17ebc3f4d3bd1f5f8d206e188c6ed6
export TRIPLEBIT_CI_A1_GREEN_SHA256=572b68149bac050d75fde93800f948394701c12eb7142c3d2ffd6b6749a2a609
export TRIPLEBIT_CI_A1_PROVIDER_VERIFY_SHA256=9f4738b630223da20cb77f0df366e0c6ef335cc4682282f50cd394a3330c00c0
python3 -B /bench-code/a1_runner.py --workspace /bench --archive /bench-input/psdc-a1.zip
