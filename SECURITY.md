# Reporting security issues

The current endpoint is for trusted loopback use, including its optional
[local TLS profile](docs/http.md#optional-tls-for-the-authenticated-local-listener).
Do not expose it as a remote authenticated or multi-tenant service. Inspect the [deployment
boundary](docs/http.md) before forwarding ports or using a proxy.

Use the repository’s [Security tab](https://github.com/oeljeklaus-you/TripleBit/security)
and choose **Report a vulnerability** if private reporting is available.
If that option is unavailable, open a public issue asking the maintainers
for a private reporting channel. Include no vulnerability details, proof
of concept, private RDF data or credentials in the public issue.

Once a private channel is established, include the tested release or
commit, affected configuration, expected/observed behavior and impact.
Use sanitized data and describe reproduction only in the private report.
No response SLA or supported release window is promised at this stage.
