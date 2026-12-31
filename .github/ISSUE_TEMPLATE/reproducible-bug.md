---
name: Reproducible bug
about: Report a query, import, storage, or integration problem with a small reproducible case.
title: ""
labels: ''
assignees: ''
---

**Version and mode**
- Release tag or exact commit:
- Stable/durable, memory-session preview, or source-only feature:
- OS/architecture, compiler or package checksum (if relevant):

**Small reproducible case**
Provide minimal synthetic RDF triples, query, and the exact command or SDK call. Do not attach real customer data, credentials, or private graph contents.

**Expected and observed**
Include the expected result bag (duplicates matter), actual result/error and exit status. Unordered query row order is not necessarily a bug.

**Additional evidence**
Include relevant logs and, for persistence issues, snapshot version and exact create/update/open steps using a disposable copy. If possible, confirm the same behavior on a supported tagged version.
