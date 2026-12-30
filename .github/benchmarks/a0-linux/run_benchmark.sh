#!/bin/bash
set -euo pipefail
umask 077
test "$GITHUB_ACTIONS" = true
test "$GITHUB_RUN_ATTEMPT" = 1
test "$(uname -m)" = x86_64
test "$(getconf GNU_LIBC_VERSION)" = 'glibc 2.41'
dpkg-query -W libstdc++6 libgcc-s1 libpcre2-8-0 libssl3t64 binutils
cd /bench-code
sha256sum --check <<'PINS'
400b166d8f4e3bef05666df29e1aec56caacb56e99c3b7a58803fe44805be592  a0_admission.py
5c65cc4b5a82f8b6c66ae300676fd9ee19a9b965ccf3e39785500a276f6d4cd8  a0_arm_runner.py
429a8ccf285adf9aa248b6e5640a64341c9d864d3490008172d82a58b8d0ce73  a0_artifact_verify.py
1d180e104ba140bd5c48ac1e755e590ee9e2cb64c4c850c91b5cf6caa7f25f1f  a0_batch.py
fa2f6b078a15b9f1d8ba60fbc95a5170643c312e044a6eed336cbcb273bcf6ec  a0_input.py
1d43f246f152d9b1a01d746e823e0f3c6528611abb7633b0cbf65b50de50a23c  a0_receipts.py
c4c852317447e631a180419fb80649df965ac3fd3a3801f9811984a767c11ac4  audit_input_order.py
d0a8d540538d68f5cc7de344ee7ceb37da439313034217d7ddec44da8949a296  benign_input_probe.py
e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4  benign_probe.py
e814370f3c7f478b501295e59f5d3f890fdf8f194df4e3a66dfddbdf8bdf9951  echo_protocol.py
21b2fcd2fea6f07d5915e13e0664d55dc00b8d9e7b073f14421050654d4f039b  observe_input_probe.py
c6b40835cbc77241711fdf48d37847bf98c4fc61de7431de43ac45b8f44c921a  observe_probe.py
8f7e16382d2b9f3f9d21ec48e3a65b24e11d5e284895b93f1721bf7d553be4f2  pipe_guard.py
ed6ed2a615f79b03416a77dc4253e0685c2985a7e72394b9d4903faeca2cf427  pipe_proof.py
a4998a90bfbf95b6948be0b8c14e4d9628e79c7279f6b25c234ff70b6c975e81  prepare_input_probe_approval.py
b5eb162a420eaa92e985eb164ce84f8ac3aedbfa755b12770fca85a748e17ed3  prepare_probe_approval.py
1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0  recovery_guard.py
8e770c06ebd6dce64c0bc50342d92e72e7939961f1bfbe0dc82df7e381a46a3e  verify_provider.py
0978abb738533cc7e96706c20c80ec57ad00befc3d10f3c7be7f4af35bec854f  a0-plan.json
0a35cfcf85637748c2af425a83c4a9f64a730f46224f75f5a4685ba495ad71ae  a0-provider.json
3c985c017a1434822ec03dd7d6a15c06180095c0ccfc1e83b9cdc27575fd3eee  input-source-pins.json
PINS
python3 -B /bench-code/audit_input_order.py
cd /bench
test -d a0-artifact
test ! -e gate-probe-proof
test ! -e input-gate-probe-proof
test ! -e a0-hot-only-batch-proof
GUARD=1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0
PROBE=e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4
OBSERVER=c6b40835cbc77241711fdf48d37847bf98c4fc61de7431de43ac45b8f44c921a
APPROVAL="$(python3 -B /bench-code/prepare_probe_approval.py --workspace /bench --authorization-ref independent-linux-ci-exit-readiness-gate-only-v1 --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE")"
[[ "$APPROVAL" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_probe.py --workspace /bench --approval-sha256 "$APPROVAL" --guard-sha256 "$GUARD" --launcher-sha256 "$PROBE" --observer-sha256 "$OBSERVER" > /bench/gate-probe-return.json
cmp /bench/gate-probe-return.json /bench/gate-probe-observed.json
python3 -B -c 'import json; x=json.load(open("/bench/gate-probe-observed.json")); assert x["kind"]=="benign-gate-only-observed-v1" and x["returncode"]==0; print("Same-job output gate observed")'
INPUT_PINS="$(cat /bench-code/input-source-pins.json)"
INPUT_APPROVAL="$(python3 -B /bench-code/prepare_input_probe_approval.py --workspace /bench --authorization-ref independent-linux-ci-bounded-input-gate-only-v1 --source-pins-json "$INPUT_PINS")"
[[ "$INPUT_APPROVAL" =~ ^[0-9a-f]{64}$ ]]
python3 -B /bench-code/observe_input_probe.py --workspace /bench --approval-sha256 "$INPUT_APPROVAL" --source-pins-json "$INPUT_PINS" > /bench/input-gate-probe-return.json
cmp /bench/input-gate-probe-return.json /bench/input-gate-probe-observed.json
python3 -B -c 'import json; x=json.load(open("/bench/input-gate-probe-observed.json")); assert x["kind"]=="benign-input-gate-observed-v1" and x["returncode"]==0; print("Same-job independent bounded-input gate observed")'
INPUT_OBSERVED="$(sha256sum /bench/input-gate-probe-observed.json | cut -d ' ' -f1)"
[[ "$INPUT_OBSERVED" =~ ^[0-9a-f]{64}$ ]]
# One hot-only fixed cell. Product initial exec/FD/provenance failure is HOLD;
# no retries, no weakening, no alternate cell or result on partial completion.
python3 -B /bench-code/a0_batch.py --workspace /bench --cell hot-only --plan-sha256 0978abb738533cc7e96706c20c80ec57ad00befc3d10f3c7be7f4af35bec854f --input-probe-observed-sha256 "$INPUT_OBSERVED" > /bench/a0-hot-only-batch-return.json
cmp /bench/a0-hot-only-batch-return.json /bench/a0-hot-only-batch-proof/result.json
python3 -B -c 'import json; x=json.load(open("/bench/a0-hot-only-batch-return.json")); assert x["final_event"]=="ABBA_PASS" and x["cell"]=="hot-only" and len(x["arms"])==4 and len(x["pairs"])==2; print("A0 guarded hot-only paired measurement complete")'
