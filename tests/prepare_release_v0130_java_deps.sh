#!/usr/bin/env bash
# Prepare precisely the published v0.13.0 Java client's pinned runtime.
# No candidate dependencies, checksum bypass, or alternate versions.
set -euo pipefail
if [[ $# != 1 ]]; then
  echo "Usage: $0 DESTINATION" >&2
  exit 2
fi
dest=$1
manifest="$(cd "$(dirname "$0")" && pwd)/release-v0130-jackson.sha256"
maven_root=${MAVEN_REPOSITORY_LOCAL:-"$HOME/.m2/repository"}
if [[ -L "$dest" ]]; then
  echo "Release dependency directory must not be a symlink" >&2
  exit 1
fi
mkdir -p "$dest"
valid() {
  [[ -f "$2" && ! -L "$2" ]] && printf '%s  %s\n' "$1" "$2" | sha256sum --check --status
}
temp=
trap '[[ -z "$temp" ]] || rm -f -- "$temp"' EXIT
while read -r expected name; do
  if [[ ! "$expected" =~ ^[0-9a-f]{64}$ || ! "$name" =~ ^jackson-(annotations|core|databind)-2\.17\.2\.jar$ ]]; then
    echo "Invalid release checksum manifest" >&2
    exit 1
  fi
  target="$dest/$name"
  if valid "$expected" "$target"; then
    echo "Verified cached $name"
    continue
  fi
  dep=${name%-2.17.2.jar}
  repo_file="com/fasterxml/jackson/core/$dep/2.17.2/$name"
  temp=$(mktemp "$dest/.$name.XXXXXX")
  if valid "$expected" "$maven_root/$repo_file"; then
    cp -- "$maven_root/$repo_file" "$temp"
  else
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
      --retry 2 --connect-timeout 10 --max-time 90 \
      "https://repo.maven.apache.org/maven2/$repo_file" -o "$temp"
  fi
  if ! valid "$expected" "$temp"; then
    echo "Checksum verification failed for $name" >&2
    exit 1
  fi
  mv -fT -- "$temp" "$target"
  temp=
done < "$manifest"
# The rehearsal forms a classpath from the directory. Do not accept any
# extra artifacts (including unrelated JARs, subdirectories or symlinks).
shopt -s nullglob dotglob
entries=("$dest"/*)
if [[ ${#entries[@]} != 3 ]]; then
  echo "Unexpected release dependency directory contents" >&2
  exit 1
fi
(cd "$dest"; sha256sum --check "$manifest")
