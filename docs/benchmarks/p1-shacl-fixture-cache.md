# Pin and cache the W3C SHACL fixture subset

This CI-only change does not modify product code, conformance assertions or
the upstream revision. Two earlier hosted attempts saw HTTP 503 from the
per-file fixture downloader; for example, the
[8de5685 CI run](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51808590980)
failed before executing the comparator. In contrast the [e524576
run](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51807795778)
completed all five jobs, including both SHACL comparisons. This is dependency
availability, not evidence of a SHACL engine failure.

The previous workflow downloaded 27 separate raw GitHub files. The updated
workflow uses one pinned official `w3c/data-shapes` sparse checkout on a
cache miss at commit
[`bbd8296379a019802b014ccf8d8597089bf8354d`](https://github.com/w3c/data-shapes/tree/bbd8296379a019802b014ccf8d8597089bf8354d).
The 18 property, four node and five path files are identical to the prior
roster. Only their [hash manifest](../../tests/w3c-shacl-fixtures.json)
is checked in; no upstream fixture contents are vendored. Each SHA-256
was calculated from the exact official Git blob, whose object ID and file
mode were independently checked, and checkout bytes were compared against
the Git objects. Manifest SHA-256:
`df07da7a176a03705693e07d55da287fef326a02f25cb067166cee99fb7ad301`.

The cache uses the pinned revision and manifest hash, with no fallback
restore key. [Preparation](../../tests/prepare_shacl_fixtures.py) checks
the commit and all 27 source bytes, verifies the entire subset before
atomic publication, and validates the exact roster and SHA-256 on every
cache hit. Missing, unexpected, modified or symlink entries are errors.
A failed cold checkout or check fails CI; neither comparator is skipped
or silently weakened. A cache miss still depends on the upstream host.
There is no claim of hosted reliability until an actual run executes the
new cache path.

## Local acceptance (exact product unchanged)

- Official pinned shallow sparse checkout, cold preparation, and
  subsequent offline verification of all 27 files passed.
- [Seven cache tests](../../tests/test_prepare_shacl_fixtures.py) passed:
  valid, digest mismatch, missing file, unexpected file, symlink file,
  symlink directory, unexpected directory. YAML parsed with five jobs.
- The original property/node and path comparator commands ran against
  the exact new fixture layout with native SHA-256
  `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`
  (product source `0b95865`, unchanged at `1a5203f`) and local Apache
  Jena 5.4.0. Both returned exit 0, including all original path structures
  and synthetic path cases. No test assertion changed.
- [Raw comparison logs](p1-shacl-fixture-cache.log.gz), gzip SHA-256
  `700767af4a6e06a3acc54c95180d3e5b72b94ce54ee5a038e94343793f4d8298`, decoded SHA-256
  `ae5c6dc52cf19a5de8b609921fd609cf3f3d4ed08bdfdddd80b64ba42b3e9a42`.

This does not claim new SHACL coverage, full conformance, or a new
hosted CI pass. The exact hosted cache miss/hit and comparison remain
separate from this local acceptance.
