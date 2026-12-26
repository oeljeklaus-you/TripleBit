# Managed bounded checkpoint cancellation during private encoding

Exact base source `314264517bced7cced2521cdabee1330030273e5`. Previously
`DatasetStore::checkpoint_impl` passed no token to `Snapshot::stage_snapshot`,
though the bounded writer already supports cooperative cancellation checks.
Forward the existing stop token to the private stage. Default untimed behavior,
validation, file formats, lock order, synchronization, publication and
durability remain unchanged. Individual in-memory sorts or blocking I/O may
still exceed a deadline; the unbounded encoder is not made interruptible
by this change.

The deterministic native recovery fixture stops at the already-existing
private bounded encode hook after the first emitted chunk, before staging
completion or sync. It requires actual cancellation, no completion/publication
event, every directory entry unchanged (including cleanup of the private
temporary file), byte-identical HEAD, identical version and WAL segment count,
and exact old-pinned RDF for both default and named graphs. It then checks
the existing pre-publication cancellation and post-publication stop semantics
and successful explicit retry with preserved old reader contents.

The same updated recovery executable linked against baseline product objects
fails at the new assertion (exit 1); linked against the candidate passes the
whole recovery suite (exit 0), including 3 rounds and 9 interruptions. This
is local Linux deterministic correctness evidence, not a hard wall-time
guarantee or 10M checkpoint performance claim.

The unchanged native translation units from exact `99a9938` were reused
after confirming no src/include/build-rule/recovery-test change between
`99a9938` and `3142645`, with the modified snapshot and test source recompiled
under the same GCC C++20 -O2 flags. Native candidate CLI SHA256:
`3ddd8c30e1e7c3985029bb9b936c9d6115734087f9beb273b57b3b7b21fc0591`.
