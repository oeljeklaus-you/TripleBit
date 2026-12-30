#!/bin/bash
set -euo pipefail
BASE=python@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
CODE=.github/benchmarks/v1a
docker pull "$BASE"
docker build --pull=false --build-arg BASE="$BASE" --tag triplebit-v1a-runtime:local --file "$CODE/Dockerfile" "$CODE"
IMAGE_ID="$(docker image inspect triplebit-v1a-runtime:local --format '{{.Id}}')"
[[ "$IMAGE_ID" =~ ^sha256:[0-9a-f]{64}$ ]]
printf 'V1A_IMAGE_ID=%s\n' "$IMAGE_ID" >> "$GITHUB_ENV"
{ uname -a; printf 'logical_cpu_count='; nproc; lscpu --json; df -h "$RUNNER_TEMP"; } > "$RUNNER_TEMP/v1a-provider/host-context.txt"
test "$(wc -c < "$RUNNER_TEMP/v1a-provider/host-context.txt")" -le 65536
