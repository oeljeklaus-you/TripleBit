# Product documentation acceptance

December 25, 2026. The public GitHub Wiki Home was still pinned to v0.3.0.
These versioned templates replace its one-page layout with seven focused
pages, sidebar and footer. They are staged source documents; publication
to the separate GitHub Wiki is a distinct operation. The repository's
canonical user guide and both READMEs use a product-first structure.

Checked 199 local file/heading links, including 40 future Wiki navigation
links. Eleven v0.13.0 file paths and the referenced release anchors were
read and checked using the GitHub repository's tagged content.

On Linux x86-64, downloaded and verified the published v0.13.0 native tar,
Python wheel, Java JAR and POM against the release SHA256SUMS. Executed
the install block literally with a new virtual environment, both README
quickstarts, the Wiki named-graph query, backup/verified restore with an
exact query result, the installed Python client, actual HTTP ASK probe,
and the Java example using the checksum-verified published JAR and matching
dependencies on JDK 21. The published query-only synthetic trace gave
140 loaded pieces across two orders. The current source example also passed
guarded rejection, version-fenced edit and separate restored receipt checks.
The inline graph mark is self-contained SVG and was rendered for inspection.
The Wiki templates have not yet been published or rendered on GitHub.

No engine implementation, data, license, distribution or release status
was changed by the documentation reorganization.

## December 26, 2026 — v0.14.0 publication update (source templates)

The published release at `4b7f88d` has eight independently verified assets;
the [single-node readiness report](../single-node-readiness.md) records
the exact release and Mac attachment evidence. The installation, operations,
integration, Home and Chinese Guide templates now pin v0.14.0 and distinguish
unreleased main-only features. The updated relative links, immutable tagged
paths/anchors and shell snippet syntax were checked locally; the older
v0.13.0 installation exercise above remains historical evidence. The
separate live Wiki has not been changed or rendered by this source update.
