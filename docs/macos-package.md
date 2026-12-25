# Standalone macOS native package qualification (candidate)

The Linux x86-64 release and its six-asset publication gate are unchanged.
The Mac candidate is a **separate** operator path, not automatically
part of a published release. The GitHub Actions workflow
[macOS package qualification](../.github/workflows/macos-package.yml)
requires a native arm64 runner; it uploads workflow artifacts only after
qualification by default, and never creates a tag or release. Its optional
`product_ref` selects an exact Git commit or tag independently of the
workflow's own packager revision; the artifact name identifies both.
The tool also accepts a native x86-64
Mac, but a build and qualification run on that architecture is required
before claiming Intel support. Translated (Rosetta) processes are refused.

## Optional attachment to an existing release

Manual qualification is read-only and does not publish release assets unless
the operator explicitly sets `attach_release=true` together with an exact
stable `release_tag` such as `v0.14.0`. If a product ref is also specified,
it must resolve to that release's source. A maintainer can alternatively
request the same operation using **one** final Git commit-message trailer
on a push to main:

```text
Mac-Release-Attach: v0.14.0
```

Ordinary pushes and absent, malformed or duplicate attachment trailers
skip Mac qualification and attachment. Both opt-in routes first require
the existing public, published, non-draft stable release, a complete
existing Linux asset inventory and the live tag's exact commit. The
native qualification then builds that source, not newer main files.

Only the separate post-qualification job has release write permission.
It validates the archive and its independently named checksum, manifest
product tree and packager commit/script hashes; rechecks live tag, release
ID and the original Linux checksum/assets; uploads just the two Mac files
by that release ID; and verifies the remote bytes. It never creates or
moves the tag, replaces a release asset, changes the Linux SHA256SUMS or
edits release metadata. Existing exact bytes are read-back only; conflicts,
a partial existing Mac pair, changed tag/inventory or a rejected upload
fail closed without deletion, replacement or automatic mutation retry.
In particular a partially uploaded pair needs operator review, and
an immutable release may refuse an attachment.

## Build on a Mac

Use an Xcode C++20 toolchain, GNU Make, Python 3.12+ with pip, setuptools
and wheel. No Homebrew library or global dependency installation is required.
The candidate tool compiles the pinned PCRE2 upstream source into a private
temporary prefix with static linkage and JIT disabled; the dependency's
complete license notice is included in the native archive.

Download the [PCRE2 10.50 release archive](https://github.com/PCRE2Project/pcre2/releases/tag/pcre2-10.50).
Its exact gzip asset digest was checked against the upstream GitHub release
record. Do not substitute an unverified build:

```sh
pcre_archive="$PWD/pcre2-10.50.tar.gz"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  'https://github.com/PCRE2Project/pcre2/releases/download/pcre2-10.50/pcre2-10.50.tar.gz' \
  --output "$pcre_archive"
printf '%s  %s\n' 6b82c13aec938cc8187e31d067277160ebd2262524c3ecd2dbf392511d623e4d "$pcre_archive" | shasum -a 256 -c -
python3 tools/macos_release.py --ref HEAD --pcre2-source "$pcre_archive" \
  --output "$PWD/build-macos-candidate" --jobs 2
```

The output directory must not already exist. The build pins one **product**
Git commit (the argument to `--ref`), does not consume uncommitted product
source or executables from an old checkout,
runs upstream PCRE2 and TripleBit native tests, and refuses any non-system
dynamic library or runtime search path. The packaged CLI and matching
embedded Python wheel are unpacked into a fresh directory and tested with
Unicode regular expressions, CommonCrypto SHA256, actual HTTP and SDK
operations, version-pinned integrity checks, backup, restore and receipts.
Both unbounded and bounded installed HTTP crash/replay fixtures run against
the same extracted CLI and installed wheel, not a source-tree server.
The runtime test uses a limited environment without Homebrew library paths
or a source-tree Python import. The manifest records the exact product
`source` commit and `source_tree`, alongside the independent
`packager_source` and SHA256s of both tracked packaging scripts. The
packager is allowed to be newer than the product commit but must match its
own Git revision byte for byte. To qualify a release revision, pass its
full Git commit ID or tag to `--ref`; never infer a release identity just
from the version in the archive filename. Packaging an official release
requires checking its tag resolves to the exact manifest `source`.

The default linker deployment target is the build host's major/minor
macOS version. An explicit `--deployment-target 15.0` is a requested linker
floor, **not** proof of compatibility on all macOS 15+ machines. Only the
actual test host in `manifest.json` is qualified; test an older supported
OS separately before claiming a wider floor. The archive is not
Developer ID signed or notarized.

## Inspect and install a qualified candidate

The output contains a native archive named
`TripleBit-<version>-macos-arm64.tar.gz` (or the tested native x86_64 target)
and `SHA256SUMS.macos-arm64`. These are distinct from the Linux release
checksum file. Check the complete archive and its source/OS/dependency
provenance in `manifest.json`; do not use mismatched binaries or client
versions. Example after selecting the exact archive version:

```sh
cd build-macos-candidate
shasum -a 256 -c SHA256SUMS.macos-arm64
mkdir unpacked
tar -xzf TripleBit-0.14.0-macos-arm64.tar.gz -C unpacked
cat unpacked/manifest.json
cd unpacked
python3 -m venv env
env/bin/python -m pip install --no-deps --no-index triplebit_http-0.14.0-py3-none-any.whl
bin/triplebit dataset-create local-data
env/bin/triplebit-serve local-data --binary bin/triplebit --dataset --port 7878
```

This example uses the 0.14.0 source version only as a filename illustration;
published Linux 0.14.0 does not thereby gain a Mac download. The package is
single-node, loopback-oriented, and ordinary native CLI only; no resident
memory helper, production security certification, Windows, notarization,
cross-architecture or automatic post-upgrade downgrade is implied.
