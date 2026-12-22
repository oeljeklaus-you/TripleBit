#!/bin/sh
# Only fill a fresh 8 MiB tmpfs inside a private mount namespace.
set -eu
mode=user
if [ "${1:-}" = "--github-hosted" ]; then
    [ "${GITHUB_ACTIONS:-}" = "true" ] && [ "${RUNNER_ENVIRONMENT:-}" = "github-hosted" ] ||
        { echo "privileged mount setup is only for GitHub-hosted Actions" >&2; exit 2; }
    mode=ci
    shift
fi
[ "$#" -eq 3 ] || { echo "usage: sh tests/run_http_enospc.sh /path/to/triplebit /path/to/venv/bin/python /path/to/venv/bin/triplebit-serve" >&2; exit 2; }
binary=$(realpath -- "$1")
# Preserve the venv executable name, not the target of its Python symlink.
python="$(realpath -- "$(dirname "$2")")/$(basename "$2")"
launcher="$(realpath -- "$(dirname "$3")")/$(basename "$3")"
test_script=$(realpath -- "$(dirname "$0")/installed_http_enospc.py")
[ -x "$binary" ] && [ -x "$python" ] && [ -x "$launcher" ]
work=$(mktemp -d "${TMPDIR:-/tmp}/triplebit-http-enospc.XXXXXX")
trap 'rmdir -- "$work"' EXIT
setup='
mount -t tmpfs -o "size=8m,nodev,nosuid,noexec,mode=0700,uid=$6,gid=$7" tmpfs "$1"
if [ "$8" = ci ]; then
    exec setpriv --reuid "$6" --regid "$7" --clear-groups -- "$2" -I "$3" "$4" "$5" "$1" "$9"
fi
exec "$2" -I "$3" "$4" "$5" "$1" "$9"
'
for page in 0 1; do
    if [ "$mode" = ci ]; then
        sudo -- unshare --mount --propagation private sh -eu -c "$setup" sh "$work" "$python" "$test_script" "$binary" "$launcher" "$(id -u)" "$(id -g)" "$mode" "$page"
    else
        unshare --user --map-root-user --mount --propagation private sh -eu -c "$setup" sh "$work" "$python" "$test_script" "$binary" "$launcher" 0 0 "$mode" "$page"
    fi
done
