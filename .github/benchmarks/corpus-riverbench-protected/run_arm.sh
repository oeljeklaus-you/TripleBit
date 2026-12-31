#!/bin/bash
set -euo pipefail
umask 077
cd /bench-db
sha256sum --check reviewed-files.sha256 > /dev/null
(cd /bench-code && sha256sum --check reviewed-files.sha256 > /dev/null)
source_sha="$(sha256sum reviewed-files.sha256 | awk '{print $1}')"
[[ "$source_sha" =~ ^[0-9a-f]{64}$ ]]
record() { python3 -B /bench-db/expiry_chain.py --workspace /bench --name "$1"; }
record expiry-before-approval.json
approval="$(python3 -B /bench-code/prepare_approval.py)"
[[ "$approval" =~ ^[0-9a-f]{64}$ ]]
record expiry-before-original-probe.json
(set -C; python3 -B /bench-code/observe_prework_probe.py --workspace /bench --approval-sha256 "$approval" --launcher-sha256 7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20 --observer-sha256 5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f > /bench/prework-observer-normal-return.json)
chmod 0400 /bench/prework-observer-normal-return.json
cmp /bench/prework-observer-normal-return.json /bench/prework-probe-observed.json
observed="$(sha256sum /bench/prework-observer-normal-return.json | awk '{print $1}')"
provider="$(cat /bench/corpus-provider-sha.txt)"
[[ "$observed" =~ ^[0-9a-f]{64}$ && "$provider" =~ ^[0-9a-f]{64}$ ]]
record expiry-after-original-probe.json
(set -C; python3 -B river_corpus_controller.py --source-set-sha256 "$source_sha" --provider-sha256 "$provider" --original-observed-sha256 "$observed" > /bench/corpus-controller-normal-return.json)
chmod 0400 /bench/corpus-controller-normal-return.json
cmp /bench/corpus-controller-normal-return.json /bench/corpus-admission/observed.json
record expiry-final-shell.json
(set -C; python3 -B final_binding.py > /bench/corpus-final-binding-sha.txt)
chmod 0400 /bench/corpus-final-binding-sha.txt
[[ "$(cat /bench/corpus-final-binding-sha.txt)" = "$(sha256sum /bench/corpus-controller-normal-return.json | awk '{print $1}')" ]]
cat /bench/corpus-controller-normal-return.json
