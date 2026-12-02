#!/bin/sh
# Mount only inside a private namespace and keep all fixture writes under 8 MiB.
set -eu
mode=user
if [ "${1:-}" = "--github-hosted" ]; then
    [ "${GITHUB_ACTIONS:-}" = "true" ] && [ "${RUNNER_ENVIRONMENT:-}" = "github-hosted" ] ||
        { echo "privileged mount setup is only for GitHub-hosted Actions" >&2; exit 2; }
    mode=ci
    shift
fi
[ "$#" -eq 1 ] || { echo "usage: sh tests/run_enospc.sh /path/to/triplebit" >&2; exit 2; }
binary=$(realpath -- "$1")
test_script=$(realpath -- "$(dirname "$0")/managed_enospc.py")
[ -x "$binary" ]
work=$(mktemp -d "${TMPDIR:-/tmp}/triplebit-enospc.XXXXXX")
trap 'rmdir -- "$work"' EXIT
runner_uid=$(id -u)
runner_gid=$(id -g)

setup='
mount -t tmpfs -o "size=8m,nodev,nosuid,noexec,mode=0700,uid=$4,gid=$5" tmpfs "$1"
if [ "$6" = ci ]; then
    exec setpriv --reuid "$4" --regid "$5" --clear-groups -- python3 "$2" "$3" "$1"
fi
exec python3 "$2" "$3" "$1"
'
if [ "$mode" = ci ]; then
    sudo -- unshare --mount --propagation private         sh -eu -c "$setup" sh "$work" "$test_script" "$binary" "$runner_uid" "$runner_gid" "$mode"
else
    unshare --user --map-root-user --mount --propagation private         sh -eu -c "$setup" sh "$work" "$test_script" "$binary" 0 0 "$mode"
fi
