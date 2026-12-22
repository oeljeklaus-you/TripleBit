#!/bin/sh
# Real ENOSPC after sync of WAL and receipt components; private 8 MiB volume only.
set -eu
mode=user
if [ "${1:-}" = "--github-hosted" ]; then
    [ "${GITHUB_ACTIONS:-}" = "true" ] && [ "${RUNNER_ENVIRONMENT:-}" = "github-hosted" ] ||
        { echo "privileged mount setup is only for GitHub-hosted Actions" >&2; exit 2; }
    mode=ci
    shift
fi
[ "$#" -eq 1 ] || { echo "usage: sh tests/run_late_enospc.sh /path/to/triplebit_late_enospc" >&2; exit 2; }
binary=$(realpath -- "$1")
[ -x "$binary" ]
work=$(mktemp -d "${TMPDIR:-/tmp}/triplebit-late-enospc.XXXXXX")
trap 'rmdir -- "$work"' EXIT
runner_uid=$(id -u)
runner_gid=$(id -g)
setup='
mount -t tmpfs -o "size=8m,nodev,nosuid,noexec,mode=0700,uid=$3,gid=$4" tmpfs "$1"
if [ "$5" = ci ]; then
    exec setpriv --reuid "$3" --regid "$4" --clear-groups -- "$2" "$1" late
fi
exec "$2" "$1" late
'
if [ "$mode" = ci ]; then
    sudo -- unshare --mount --propagation private sh -eu -c "$setup" sh "$work" "$binary" "$runner_uid" "$runner_gid" "$mode"
else
    unshare --user --map-root-user --mount --propagation private sh -eu -c "$setup" sh "$work" "$binary" 0 0 "$mode"
fi
