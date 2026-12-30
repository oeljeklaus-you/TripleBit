#!/bin/bash
set -euo pipefail
test "$(id -u)" != 0
test "$(id -g)" != 0
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:rw,nosuid,nodev,size=3221225472 \
  --mount "type=bind,src=$GITHUB_WORKSPACE/.github/benchmarks/v1a,dst=/bench-code,readonly" \
  --mount "type=bind,src=$RUNNER_TEMP/v1a-bounded,dst=/bench" \
  -e GITHUB_ACTIONS -e GITHUB_RUN_ID -e GITHUB_RUN_ATTEMPT -e GITHUB_SHA -e GITHUB_JOB \
  "$V1A_IMAGE_ID" /bin/bash /bench-code/run_benchmark.sh
