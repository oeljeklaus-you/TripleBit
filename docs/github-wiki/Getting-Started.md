# Getting started

[Home](Home) · [Integrations](Integrations) · [中文文档](Chinese-Guide)

## Install TripleBit

| System | Path |
| --- | --- |
| Linux compatible with Ubuntu 24.04 x86-64 | [v0.14.0 prebuilt CLI](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0), optional Python wheel and Java SDK |
| macOS arm64 | [Separate published archive and checksum](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0); actual 26.7.3, linker minimum 26.7, not Developer ID signed or notarized |
| Other environments | [Source build](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/CONTRIBUTING.md#build-and-test) from the v0.14.0 tag |
| Container evaluation | [Digest-pinned source container preview](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/container.md) |
| Optional resident traversal | [Separate Linux preview archive](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/operations.md#install-the-separate-linux-resident-preview) |

Use the matching [Linux installation steps](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/operations.md#install-and-start)
or [macOS installation steps](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/macos-package.md#install-the-published-v0140-macos-arm64-package)
on main, explicitly pinned to v0.14.0. The tag's historical installation
examples may still use older filenames. The native CLI by itself needs
no Python. The official Mac archive is not qualified on Intel or older macOS.

## Create a dataset

Run from the extracted release directory (substitute `build/triplebit`
for a source build):

```sh
demo_dir=$(mktemp -d)
db="$demo_dir/db"
bin/triplebit dataset-create "$db"
printf '%s\n' 'INSERT DATA {
  GRAPH <urn:places> { <urn:beijing> <urn:name> "北京"@zh }
}' | bin/triplebit dataset-update "$db" -
printf '%s\n' 'SELECT ?name WHERE {
  GRAPH <urn:places> { <urn:beijing> <urn:name> ?name }
}' | bin/triplebit dataset-query "$db" -
```

Expected result: `"北京"@zh`.

## Continue

- [Connect an application](Integrations) with Python, Java or HTTP.
- [Verify and recover](Operations) your newly created database.
- [Run the supply-chain demo](https://github.com/oeljeklaus-you/TripleBit/tree/main/examples/supply-chain)
  with the verified prebuilt query-only walkthrough.
- [CLI reference](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/command-surface.md)
  and [SPARQL language reference](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/query-language.md).
