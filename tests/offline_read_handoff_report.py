"""Consume the local recovery report from the real drill command as CI would."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys


STAGES = frozenset((
    "backup",
    "verify_archive",
    "restore_receiver",
    "replay_verified_events",
    "compare_source_and_receiver",
    "verify_retained_cut_without_source",
    "fixed_reader_start_to_bound",
    "first_fixed_select",
    "source_withheld_to_verified_select",
))


def reject_constant(value):
    raise ValueError(f"not a JSON constant: {value}")


def check_report(stdout, binary):
    # Parse the complete stdout: extra lines of progress or a second report fail.
    report = json.loads(stdout, parse_constant=reject_constant)
    if not isinstance(report, dict):
        raise ValueError("expected one JSON report object")
    expected = {
        "format": "triplebit-local-recovery-drill-v1",
        "scope": "single_host_synthetic_loopback",
        "service_mode": "fixed_catalog_version",
        "native_cli_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "target_verified_through": 2,
        "fixture_acknowledged_not_transferred": [3],
    }
    mismatched = [key for key, value in expected.items() if report.get(key) != value]
    if mismatched:
        raise ValueError(f"unexpected recovery evidence: {', '.join(mismatched)}")
    elapsed = report.get("elapsed_ms")
    if not isinstance(elapsed, dict) or elapsed.keys() != STAGES:
        raise ValueError("missing or unexpected recovery timing fields")
    for stage, value in elapsed.items():
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(f"invalid elapsed milliseconds for {stage}: {value!r}")


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve(strict=True)
    drill = Path(__file__).with_name("offline_read_handoff.py")
    result = subprocess.run([sys.executable, "-E", "-B", drill, binary, "--json-report"],
                            stdout=subprocess.PIPE, check=True, timeout=100)
    check_report(result.stdout, binary)
    print("Local recovery JSON verified: native executable, fixed reader, target event 2, omitted event 3")
