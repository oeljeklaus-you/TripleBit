# Lossless Graph Store selector: local functional qualification

This is unreleased source qualification, not a performance measurement
or a new authorization profile. The [Graph Store contract](../http.md)
retains the existing default/named graph and read/write permissions.

The existing Graph Store parameter decoder accepted invalid UTF-8 by
substituting U+FFFD. Raw fragments could also be dropped by URL parsing,
and unescaped non-ASCII request-line bytes could be interpreted as
ISO-8859-1. This could select a different existing graph than the caller
intended, including for authorized graph mutations. Strict URL parameter
decoding now rejects malformed targets before native graph dispatch.

The [raw HTTP fixture](../../tests/http_service.py) creates distinct
synthetic graph names containing U+FFFD, fragment marker vs prefix,
literal percent escape vs slash, Unicode vs its mojibake spelling, and
a graph name over 2,048 bytes. It also seeds the default graph. All
14 malformed targets across **GET, HEAD, PUT, POST and DELETE (70
requests)** return non-cacheable HTTP 400 with the expected typed error
and no native graph read, mutation or subprocess launch. The catalog
HEAD, version, graph roster and exact payloads remain unchanged.
Authentication refusals remain distinct, and valid encoded Unicode,
literal percent escapes and fragment identifiers retain exact identities
under reads and authorized edits; the long valid name remains readable.
The unauthenticated local profile likewise refuses malformed selectors.

Local execution used the exact previously qualified native executable
SHA-256
`73da88c946a0fa49417775e71fe1fecd842afb2fb2f46cc20d4258f910261e2e`
and identical native source tree
`fb6323816d6535f1bd83d6469505f603ffc36bd6`. No native or SDK product
source changed. The focused fixture, ten related existing Graph Store,
authorization and protocol tests, canonical full HTTP/Python suite and
full Node SDK suite passed. The optional RDF parser dependency was not
installed in this local environment; its existing optional format
checks were skipped, not claimed as passed.

Two earlier test-harness issues are retained in local evidence. An imported
targeted runner initially set the wrong module path for the existing
authorization subprocess test; using the canonical Python source root
resolved the import error without changing that fixture or product code.
The first canonical HTTP run exposed an existing terminal metrics
accounting race: the invalid-query response can be received before its
handler records completion. A controlled actual HTTP observer in both the
unchanged public predecessor and the candidate observed request/duration/
error counts (2,2,0) while the terminal record was held, then (3,3,1)
after it was released. The metrics test now performs a bounded scrape
wait for that completion, preserving the exact original count and error
assertions and never repeating the data operation. The fresh canonical
full suite then passed.

No hosted CI or release-platform qualification is inferred.
