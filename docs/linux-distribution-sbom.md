# Linux distribution inventory pilot / Linux 发行制品清单试验

This offline, opt-in tool audits the **standard Linux x86-64 CI ZIP** against
an explicitly pinned source commit and ZIP SHA-256/size. It does not extract,
execute or install product files, change the release archive, attach release
assets, or resolve dependencies. It emits two sidecars in a new output
directory: `inventory.json` and `distribution.spdx.json` (SPDX 2.3).
This is not a signature, independent build attestation or license clearance.

这是一个离线、显式执行的标准 Linux x86-64 CI 制品审计工具。核对源代码提交、
ZIP SHA-256 和字节数后，生成独立的文件清单及 SPDX 2.3 清单，不解压写入、不执行
或安装制品，不修改历史发行包。它不是签名、独立构建证明或法律合规结论。

## Run

Obtain the ZIP through the official GitHub Actions artifact for the intended
source revision. Obtain size and SHA-256 from the authorized artifact metadata,
not from an untrusted archive alone. The checkout must have the complete Git
commit object; reading source uses that commit, not working-tree files.
Example (unreleased CI candidate, not a new v0.14.0 release):

```sh
python tools/linux_distribution_sbom.py candidate.zip --repo . \
  --source cd0964e04497e972aefc0c351a1822a42de96788 \
  --sha256 bf24c37eaeb11ff0ae37eea8bb72f868193f3e59c35bc2482ec4cc5108bf1af2 \
  --size 1804425 --output sbom-review
python tests/linux_distribution_sbom.py
```

The historical example above has 3 ZIP members, 9 native tar members, and 46
wheel members. A later [exact `4950d16` candidate](benchmarks/p3-linux-package-4950d16-qualification.md)
has 47 wheel members. The verifier derives the allowed wheel source paths
from the pinned source commit, plus seven generated metadata/notice entries;
a changed source member count is not by itself a declaration of compatibility.
The verifier requires the exact approved member set and ordinary
file types, bounded sizes, independently pinned ZIP bytes, inner SHA256SUMS,
matching embedded wheel, matching source documentation and notices, exact
wheel source files and RECORD, metadata for the existing bare/RDF profiles,
and source/version/target/build timestamp in the native manifest. The ELF
header is checked for the x86-64 target; this is **not** a binary/source
reproducibility proof. A nested archive or package-layout change fails closed
until the tool is deliberately reviewed.

The SPDX sidecar identifies the distribution, native package, one Python wheel
component (the same bytes are distributed twice), and the source-identified
Unicode case data. Files have SHA-256/SHA-1 checksums, package verification
codes and containment relationships; unknown file/license conclusions use
NOASSERTION. The declared licenses do not settle third-party obligations.
Creation timestamp is deterministically anchored to the source commit, not a
statement of audit wall-clock time. The inventory records the external host
runtime and the optional RDF dependency declaration separately; there is no
resolved host dependency graph, no implied Java/Maven/container inventory,
and no vulnerability coverage.

## Evidence and format validation

For the exact candidate above (CI 52037661333, artifact 17947401868), the
two runs emitted byte-identical sidecars, with 4 package entries, 58 logical
file entries and 63 relationships:

- inventory SHA-256: `e66b33d2d44a250521c02a6813724ffd172e31e47f7a1699f3a3603917a52e7f`
- SPDX SHA-256: `ef29aa9810974f6e93d20338207795f8a406aada44df63b8b36d9821a3d1b70e`

The six generated-archive regression groups passed, including malformed
member names, symlinks/duplicates, mismatched pins and checksums, notice and
manifest changes, mismatched wheel/RECORD, profile tampering and expanded
member cap. Both exact sidecars validated against the official
[SPDX v2.3 JSON schema at the pinned commit](https://github.com/spdx/spdx-spec/blob/aadf3b0b8dbbabdb4d880b0fc714255fea436ff7/schemas/spdx-schema.json)
using jsonschema 4.26.0. The schema SHA-256 is
`239208b7ac287b3cf5d9a9af23f9d69863971102a5e1587a27a398b43490b89b`.
A schema-invalid control was rejected. Generated-fixture tests also verify
relationship references and package verification codes, independently of
schema checks. Schema validation is not automatically executed by the
standalone stdlib tool.

上述证据仅适用于这一精确 CI 制品：两次输出完全一致，6 组生成式测试通过，
SPDX 官方固定版本 JSON Schema 校验通过。外部系统动态库、Python 额外依赖的
实际安装解析、Java 运行时依赖和最终容器镜像清单仍需单独验证。
