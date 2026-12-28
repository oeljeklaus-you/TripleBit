# Third-party provenance review / 第三方来源审查

This repository-only inventory is anchored to source `0094e8d9a49069f466f6aabe2405f19d5549f845`.
The project's own material is under [Apache-2.0](../LICENSE); the [NOTICE](../NOTICE)
records research attribution and separate third-party terms. A source hash,
version pin, successful build or SPDX inventory does **not** prove ownership,
upstream permission, complete dependency closure or legal clearance. Historical
release assets and evidence archives are unchanged.

## Product source and distribution / 产品源码与分发

| Component | Evidence and remaining review |
| --- | --- |
| Native Unicode tables | [`unicode_case_data.hpp`](../src/rdf/unicode_case_data.hpp) declares Unicode 15.1.0 and the [generator](../tools/generate_unicode_case.py) uses `UnicodeData.txt`, `SpecialCasing.txt`, `DerivedCoreProperties.txt` and `ReadMe.txt`. The checked-in [Unicode license](../src/rdf/UNICODE-LICENSE.txt) is carried by native Linux, macOS, CMake install and container packaging. The generator rejects any of the four inputs unless their SHA-256 values equal the exact official 15.1.0 inputs, and parses the verified bytes. Independent reproduction against public source `8381c4778d534be8cd42f4ba545c1b4d902dd534` used the [official UCD directory](https://www.unicode.org/Public/15.1.0/ucd/) and produced the identical tracked header SHA-256 `457ff9f159a7efff4a470b2321939b8115535206ce7d7183b5efb2c031e2ad2e`. Run `python3 tests/unicode_case_provenance.py /path/to/official-ucd` offline. The [current official Unicode License V3](https://www.unicode.org/license.txt) retrieved 2026-12-28 has SHA-256 `e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96`; its text differs from the tracked notice SHA-256 `e81216455bf760eb9f12d9346a8c46aed1cee50b688232a6c0a7b1e0204ef6d1` only in the copyright year range. The exact historical notice is retained; this does not establish legal clearance. |
| Linux native | PCRE2 and OpenSSL are separately resolved host libraries; build manifests record version strings, not the installed host dependency closure. The [distribution SBOM](linux-distribution-sbom.md) checks precise archive members, sources, notices and checksums, not linked-component attribution or vulnerabilities. |
| macOS native | [Packager](../tools/macos_release.py) pins PCRE2 10.50 source SHA-256 `6b82c13aec938cc8187e31d067277160ebd2262524c3ecd2dbf392511d623e4d`, links it statically, includes its notice and records license/library hashes. macOS system-linked components and exact future target-host closure remain separate. |
| Python SDK | [`pyproject.toml`](../python/pyproject.toml) declares no bare runtime dependency and pins optional RDFLib 7.1.4; hosted release qualification selects RDFLib 7.1.4 and pyparsing 3.2.3. LICENSE/NOTICE are verified in the wheel; installed optional dependency closure and notices are not the wheel-only SBOM. |
| Java SDK | [`pom.xml`](../sdk/java/pom.xml) declares Jackson Databind 2.17.2, JUnit Jupiter 6.0.3 (test only), pinned build plugins and packaged META-INF LICENSE/NOTICE. Resolve and audit the exact deployed transitive dependency set separately. |
| Node.js SDK | [Source-only ESM preview](../sdk/javascript/README.md) has no npm runtime dependency declaration and is not published to npm or in the native/Python release assets. Node.js itself remains a host dependency. |
| Container | [Dockerfile](../Dockerfile) pins full and slim Python Debian image digests and installs a separately [hash-pinned build tool set](../packaging/container/build-tools.txt); the runtime copies project and Unicode notices. A final-image package/OS inventory, platform-specific base resolution and applicable notices are separate from the Linux archive SBOM. |

A tracked path review found no Git submodule, named vendor tree or standalone
`.jar`, `.so`, `.a`, `.dll`, `.dylib`, `.wasm`, `.exe`, `.ttf`, `.woff` or
`.woff2` path at this revision. This is not a content-level source similarity
or authorship audit; embedded material and historical evidence still require
review where relevant.

## Qualification data and tools / 验收数据与工具

- W3C RDF/SPARQL fixtures (`w3c/rdf-tests` at
  `c68f23406f98e880073304552177a43836735e63`) and SHACL fixtures
  (`w3c/data-shapes` at `bbd8296379a019802b014ccf8d8597089bf8354d`)
  are fetched into the CI build area. The [SHACL file manifest](../tests/w3c-shacl-fixtures.json)
  pins 27 fixture SHA-256 values. The ordinary distribution does not ship
  those fixture directories. Individual logs or derived results can retain
  upstream material; review their terms before redistributing them.
- Jena 5.4.0 is checksum-pinned by [CI](../.github/workflows/ci.yml) as
  an independent comparator; [RDF4J 5.3.2](../tests/rdf4j-pom.xml) is a
  separate Java interoperability test. Neither is a declared TripleBit
  product runtime dependency. Comparator versions and hashes do not replace
  review of their terms or the test evidence derived from them.
- **S3 Stanford SNAP patents.** The [dataset page](https://snap.stanford.edu/data/cit-Patents.html)
  and [preparation script](../tests/s3_patents.py) identify the citation network,
  transformed to RDF as ordered prefixes of unique edges. The
  [benchmark workflow](../.github/workflows/s3-patents.yml) pins source archive
  SHA-256 `9d05955aa997fbc84953c9eb7786675af80336a356404e75dc18aaa90d3553b0`.
  Three tracked evidence ZIPs include manifests with source-derived IDs/query
  parameters, expected and observed result bags, host/timing/load logs and,
  in later archives, mutation and checkpoint results. The input archive and
  full generated RDF graph are not listed as members. All six manifests in
  those ZIPs pin that archive and the respective prepared RDF bytes. These
  records are benchmark evidence, not ordinary release contents. Upstream
  source/reuse terms for the retained derived material are not independently
  verified here; project Apache-2.0 does not grant rights to third-party data.

  | Previously tracked evidence ZIP | SHA-256 |
  | --- | --- |
  | [190b8894-native.zip](benchmarks/s3/190b8894-native.zip) | `851a371d8d1b6b45bc8bca7d458f16d7a39ad47f07a10f643f2b8c18b997f660` |
  | [1d9ccc33-read-write.zip](benchmarks/s3/1d9ccc33-read-write.zip) | `4392f799c344e43dfe87d8f51018716b99cc10679dbbb2ba11a09cd33b13796c` |
  | [83cadd91-s3.zip](benchmarks/s3/83cadd91-s3.zip) | `68c4b4381fbba74e1b853c539453382e0b98351dd59dc61e1fe4a97a9b354e35` |
- **S4 Touché 2020/BEIR.** The [separate data attribution](benchmarks/s4/NOTICE.md)
  identifies retained topic texts, judgments, filter material and prior archive
  checksums. The original rights-chain review remains open; no new redistribution
  is inferred. The [optional encoder script](../tests/s4_embeddings.py) pins its
  model revision and ONNX SHA-256. Model weights and tokenizer are externally
  obtained for this optional experiment, not normal release contents; review
  their exact model/tokenizer terms separately.

## Remaining gates / 尚未完成的条件

Keep exact source-origin and contribution records (including any imported or
adapted code/fixtures), independent reproduction evidence for future Unicode updates, S3/S4 original and derived-data rights verification, and exact
resolved platform/container/SDK dependency inventories. Publication of a
checksum-verified artifact does not replace any of these checks.

中文：上述为固定源码版本的离线清单与分发边界核验，不是法律合规结论。
项目自有材料采用 Apache-2.0；第三方字节及衍生数据仍按其原有条款。
Unicode 15.1 四份官方输入已通过 SHA-256 固定及独立重生成，历史许可声明与当前官方许可仅版权年份范围不同，仍保留历史声明；Linux
制品 SBOM 不覆盖宿主机动态库、Python 可选依赖实际解析、Java 传递依赖、
最终容器镜像或漏洞分析。S3 保留的是带数据来源的查询/结果证据，并非完整
原始语料，须确认该衍生材料的上游条款；S4 独立声明已记录，原始权利链及模型
许可仍需独立确认。上述证据不能代替代码来源、贡献权属、第三方条款和部署清单核验。
