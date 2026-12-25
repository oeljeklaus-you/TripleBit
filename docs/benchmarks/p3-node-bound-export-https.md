# Node v3 credential-bound graph export over verified HTTPS

The Node source-preview exporter already supported the v3 fixed, credential-
bound graph export route over HTTP. This change enables explicitly verified
numeric-loopback HTTPS using the existing fixed-document transport. Default
HTTP behavior, exact Turtle bytes (including empty registered graphs),
the 1 MiB result cap and server-side graph permissions are unchanged.
No graph selector, proxy, redirect, retry or plaintext fallback. No native
engine or server changes.

Actual installed native from ORDER EXISTS candidate
`8ca90fc`, integrated at `fcdca17`, SHA-256
`49c6097dad4ddc7b21e24f677a6724e3cba932a0d544c8c2268d826042d565e5`.
Focused native HTTP/HTTPS fixture exit 0: Turtle parity and empty/missing/
oversized graph, disjoint graph isolation, broad and v4/v5 profile denials,
no data or audit leakage, wrong CA/SAN and forced proxy trap with zero
HTTP visits, one GET for encrypted malformed/oversize/drop/timeout/
redirect. Strict TypeScript exit 0. Existing targeted SDK HTTPS and
v4 verified HTTPS regression both passed on the same native.
No repeated full SDK regression was run for this narrow added transport
path; the preceding combined v4 SDK qualification ran the full suite.

[Reproducer](../../tests/javascript_bound_export.py),
[Node fixture](../../tests/javascript_bound_export.mjs);
[focused logs](p3-node-bound-export-https.log.gz) with local checkout prefix
redacted from a syntax warning: gzip SHA-256
`597ce6c8d41104460e684b99755772922e30bb4cec0709682a3db296732bb733`,
decoded SHA-256 `64fb0c417a20d3ee0dd9f55fdce4355a532cdc113ec7a17d64f442fbe3fb9394`.
No new hosted platform or public release claim.
