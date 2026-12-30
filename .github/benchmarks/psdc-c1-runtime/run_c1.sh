#!/bin/bash
set -euo pipefail
umask 077
cd /bench-code
sha256sum --check reviewed-files.sha256
python3 -B - <<'PYPLAN'
import json
p=json.load(open('/bench-code/reviewed-plan.json'))
assert p['native_authorized'] is True and p['all_four_exact_accepted_required'] is True and p['cohorts'][__import__('os').environ['PSDC_C1_COHORT']] in [['single','write'],['small','write'],['single','point1'],['single','point8'],['single','scan1'],['single','scan8']] and p['historical_timing_reuse'] is False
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
export TRIPLEBIT_CI_C1_TERMINAL_VERIFY_SHA256=5c51b3042c96c308baf1da67bcbc4b71c22e43991a18c064d7d8ddd0b84f1d70
export TRIPLEBIT_CI_C1_MODEL_SHA256=d8d6694d3c244d240f4273aa210f679be7d32c2e8328db1315f9bc56d04484f2
export TRIPLEBIT_CI_C1_METRICS_SHA256=f464a568e31f83ea5de40b2c1cd06fd20631c46b71730729d9741be8ef38c6e8
export TRIPLEBIT_CI_C1_RUNNER_SHA256=2138134c562cc71e393b08af80da572837ec84f36be1e283e428967e9e080d99
export TRIPLEBIT_CI_C1_PLAN_SHA256=9ebdef07732586f7adef25636eda2de9a268ce46e0dbce7f7cbbc5185799c04d
export TRIPLEBIT_CI_C1_PAIR_PROOF_SHA256=48597def466a32f2783b8c91270d6f0fbcee4615d7170214cf62a4fd99091777
export TRIPLEBIT_CI_C1_GREEN_SHA256=72f8a359506d0d8ea8d7b2e7bfff54a2bb25b91bbffbf6bc13e99f87ccd55a00
export TRIPLEBIT_CI_C1_PROVIDER_VERIFY_SHA256=2a4d4da62926dedeac7b0b9888ba1a3de2b5600eab84e19ec9a5e57628bbcf87
python3 -B /bench-code/c1_runner.py --workspace /bench --archive /bench-input/psdc-c1.zip
