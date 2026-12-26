# Interrupted managed backup/restore private stage qualification

This is a local Linux functional qualification of the deterministic
native recovery fixture, not a performance result, a real application
pilot, or a filesystem power-loss test. No production dataset was used.

- Published base: `6e0f0c47ec75a3eb136109ba943eefb9ebd29500`.
- Qualified test source: `ebf04b0b2aa0a205f98932e8d46bdd23a88e510b`
  (tree `2b5be9acfec09ecbc9ea635b91862c4870037058`).
- Product C++, headers, Python, SDKs, Makefile and CMakeLists unchanged
  against the published base. The native core matches the independently
  qualified conditional DISTINCT stock source. Verified 21 unchanged
  core objects, dependency bytes, dependency-file hashes and exact
  build flags before linking; 19 came from the earlier qualified
  transaction-fence set, two from the conditional DISTINCT set. Only
  `tests/managed_recovery_rounds.cpp` was recompiled. The stock CLI
  SHA-256 remained
  `73da88c946a0fa49417775e71fe1fecd842afb2fb2f46cc20d4258f910261e2e`.
- New recovery test executable SHA-256:
  `49ce5a0239bad2f9b928e9efaa9c0189d95affa655e557261a45d2bf81ee0473`.

Both the focused `triplebit_recovery_rounds --copy-residue-only`
and the entire existing `triplebit_recovery_rounds` gate exited 0
once, within the existing 120-second gate limit. Each gate checked
at least 4 GiB available in both the workspace and the separate
temporary filesystem before starting.

| Synthetic run | Backup private files / logical bytes | Restore private files / logical bytes | Exit |
| --- | ---: | ---: | ---: |
| Focused | 4 / 2,063 | 6 / 2,180 | 0 |
| Full recovery rounds | 4 / 2,062 | 6 / 2,178 | 0 |

The private file counts and logical bytes are observations in a tiny,
test-owned temporary parent, not allocated disk usage or a bound on
real data. Generated opaque identifiers can vary run to run. The
fixture uses an existing SIGKILL injection boundary before the
destination directory rename and after publication/parent sync, for
both backup and restore. It requires the prepublication target to
remain absent, exactly one new private directory per such interruption,
and exact prior directory inventory preserved. Same-target retry
publishes only the final target. Separate postpublication lost replies
are verified as published, with no extra private directory. The
source and archive component contents remain byte-identical; exact
eager/disk RDF, graph roster (including empty graph), live WAL
source version and original retained write receipt are checked,
including an absent receipt. Subsequent copies leave both retained
private stages byte-identical. The fixture's existing own temporary
directory destructor performs the only cleanup.

The full gate also passed its existing recovery, bounded data,
concurrent pinned backup, WAL compaction, checkpoint interruption
and large canonical WAL checks. No throughput or latency comparison,
hosted CI, new release package, production reclaimer, or broad
crash/power-loss guarantee is claimed.

Raw local log SHA-256:

- Build: `104d54bc87f7c30a6deac66a1ce602a89f886cb337e3a56a428717ba69375735`
- Object provenance: `9619459add6340c9a414de37e0e471cc44c384b5972c6b56916a5c2c3fa3289e`
- Focused: `a88fa9f4e9f3a63dbf01da1216316160276a69ffe37f7b125b622ef106664dd5`
- Full recovery: `4ff0091262e6a2666413b091c08c6f36496f6271a9d7ae67c2e991a499d627f6`

For operational handling, see [interrupted backup or restore](../operations.md#interrupted-backup-or-restore-inspect-before-reclaiming-space).
The private directory name alone never establishes orphan status.
