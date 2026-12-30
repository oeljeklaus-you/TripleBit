#!/bin/bash
set -euo pipefail
umask 077
BASE=8f2b97c3db4316c6fa711a893ecf12356c8d2b46
CODE=.github/benchmarks/v1a
case "$GITHUB_JOB" in
  v1a-wide-so|v1a-wide-os|v1a-repeat-so|v1a-repeat-os|v1a-tiny-limit|v1a-tiny-point|v1a-tiny-bound|v1a-eager-controls) ;;
  *) exit 1 ;;
esac
test "$GITHUB_ACTIONS" = true
test "$GITHUB_RUN_ATTEMPT" = 1
test "$GITHUB_REF" = refs/heads/validation/physical-v1a-protected-runtime-20261230
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
test "$(git show -s --format=%P "$GITHUB_SHA")" = "$BASE"
test "$(git rev-parse "$BASE^{tree}")" = 47ca5d7992795924bf254345a21a9f8ffd7145e6
git diff --check "$BASE" "$GITHUB_SHA"
git diff --name-only --no-renames "$BASE" "$GITHUB_SHA" | LC_ALL=C sort | cmp - "$CODE/reviewed-paths.txt"
(cd "$CODE" && sha256sum --check reviewed-files.sha256)
META="$RUNNER_TEMP/v1a-provider"
BENCH="$RUNNER_TEMP/v1a-bounded"
ZIP="$RUNNER_TEMP/v1a-pair.zip"
BZIP="$RUNNER_TEMP/v1a-benign.zip"
test ! -e "$META" && test ! -e "$BENCH" && test ! -e "$ZIP" && test ! -e "$BZIP"
mkdir -m 700 "$META" "$BENCH" "$META/benign" "$META/product"
API=https://api.github.com/repos/oeljeklaus-you/TripleBit
fetch() {
  curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --header "Authorization: Bearer $GH_TOKEN" --header "Accept: application/vnd.github+json" \
    --header "X-GitHub-Api-Version: 2022-11-28" --max-time 60 --max-filesize "$3" "$1" -o "$2"
}
fetch "$API/actions/runs/52665442608" "$META/benign/run.json" 1048576
fetch "$API/actions/runs/52665442608/jobs?per_page=100" "$META/benign/jobs.json" 1048576
fetch "$API/actions/runs/52665442608/artifacts?per_page=100" "$META/benign/artifacts.json" 1048576
fetch "$API/git/commits/e99a05861144e15dfca458d19d52655bb84757f0" "$META/benign/commit.json" 1048576
fetch "$API/actions/artifacts/18205206873/zip" "$BZIP" 1048576
for key in focused oldoff linux build; do
  case "$key" in
    focused) run=52767191848; head=16489138fe0634f57d4be503361bac566946806a ;;
    oldoff) run=52770132084; head=d6ac9a9e1d9a29c5a839b4731fe414f0ab94099b ;;
    linux) run=52773141207; head=c5d2dde55bf5aab1e4d86d961af0bd498da719c9 ;;
    build) run=52778250938; head=8f2b97c3db4316c6fa711a893ecf12356c8d2b46 ;;
  esac
  fetch "$API/actions/runs/$run" "$META/product/$key-run.json" 1048576
  fetch "$API/actions/runs/$run/jobs?per_page=100" "$META/product/$key-jobs.json" 1048576
  fetch "$API/git/commits/$head" "$META/product/$key-commit.json" 1048576
done
fetch "$API/actions/runs/52778250938/artifacts?per_page=100" "$META/product/build-artifacts.json" 1048576
fetch "$API/actions/artifacts/18251034041/zip" "$ZIP" 33554432
unset GH_TOKEN
python3 -B "$CODE/prepare_benign_input.py" --metadata "$META/benign" --zip "$BZIP" --workspace "$BENCH" > "$META/benign-verification.json"
python3 -B "$CODE/prepare_v1a_provider.py" --metadata "$META/product" --zip "$ZIP" --workspace "$BENCH" > "$META/v1a-verification.json"
cp "$META/v1a-verification.json" "$BENCH/v1a-provider-verified.json"
chmod 0400 "$BENCH/v1a-provider-verified.json"
