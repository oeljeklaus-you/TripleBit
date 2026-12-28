# Optional local doctor / 可选本机诊断

**Unreleased source packaging capability.** Existing v0.14.0 downloads do not
contain this tool. If the exact selected product source contains both
tools/triplebit_doctor.py and this guide, its future native Linux and macOS
archives include bin/triplebit-doctor.py, docs/doctor.md and SHA256SUMS.doctor.
Historical refs lacking both files retain their original inventory; a partial
pair is rejected. No new separate release asset or change to old release tags.

Doctor is a read-only local operator preflight. Python 3.10+ standard library
only; optional, the native CLI alone does not require Python. No service is
started, no credentials used, no database writes, backup creation, cleanup,
checkpoints, vacuum, receipt rotation or automatic remediation. It is neither
security certification nor production readiness. Run as the intended local
service account on explicitly authorized inputs and a trusted immutable
unpacked installation.

## Verify and run

First verify the exact downloaded native archive using its matching release
checksum: Linux SHA256SUMS, macOS SHA256SUMS.macos-arm64. Extract only after
successful verification to a fresh versioned directory. If the manifest
contains the doctor descriptor, verify the inner inventory from that freshly
verified extraction before ever executing the script:

    # Linux:
    sha256sum --strict -c SHA256SUMS.doctor
    # macOS:
    shasum -a 256 -c SHA256SUMS.doctor

The inner checksum binds exact native binary, doctor script, this guide and
manifest bytes to the already verified outer archive. It is not a signature,
new upstream trust root or independent build proof. Never replace the
expected hashes with recalculated hashes from an unverified installation.
Retain the verified archive and its independently authenticated release pin;
take the expected binary and manifest digests from the verified inner list:

    expected_binary=$(awk '$2=="bin/triplebit" {print $1}' SHA256SUMS.doctor)
    expected_manifest=$(awk '$2=="manifest.json" {print $1}' SHA256SUMS.doctor)
    python3 bin/triplebit-doctor.py --install . \
      --binary-sha256 "$expected_binary" --manifest-sha256 "$expected_manifest" \
      --workspace /path/to/authorized-workspace --tmp /path/to/scratch \
      --dataset /path/to/authorized-managed-dataset

The default only probes bounded current metadata, not complete payload or
receipt integrity. It reports available filesystem space and advisory
headroom; they are not reservations or write tests. Linux dependency
resolution is advisory, not a full ABI/host dependency inventory; on Mac
load-command metadata does not prove all dyld dependencies resolve. Unsupported
or incompatible environments do not run native data probes. The exact
published Mac arm64 build's documented OS requirement remains unchanged.

For explicitly requested bounded full verification on Linux add:

    --verify --backup /path/to/existing-authorized-backup \
    --archive-id ORIGINAL_BACKUP_ARCHIVE_ID \
    --backup-target /path/to/absent-future-backup --backup-mib ESTIMATED_MIB

Native full verification uses the initially observed catalog version, then
rechecks it; a changed catalog is unknown, not healthy. The backup check
verifies the exact archive and predicted restored active receipt capacity,
not an actual restore, backup age, source-cut or RPO/RTO proof. Linux deep
native commands request a 512 MiB address-space bound. Mac deep checks
remain unknown pending actual externally bounded native Mac qualification.
Do not infer Mac runtime validation from passing archive metadata checks.

Output is structured JSON without raw database paths, graph names, RDF,
receipt IDs, catalog/archive tokens, credentials, or raw error text.
Exit 0 means only the requested preflight checks passed; 1 means review
required (warnings/unknowns); 2 means not ready. No result grants authority
to mutate, rotate, reclaim space, or serve publicly. Review
[operations and recovery](operations.md), in particular explicit backup and
rotation windows, as separate operator actions.

## Qualification boundary / 验收边界

The [exact main-source Linux CI package qualification](benchmarks/p3-linux-package-d01f18f-qualification.md)
independently verified the actual extracted doctor: default exit 1 (metadata
only, review required), bounded deep Linux exit 0, exact active/archived
receipts and backup checks, and unchanged file inventories on a tiny
synthetic fixture. It is not a new public release, representative deployment
or native Mac runtime qualification. The current doctor-enabled Mac package
and deep Mac verification still need their own exact target tests.
Preserve all historical evidence and release checksums. Distribution/source
rights, third-party dependency closure and vulnerability review remain
separate.
