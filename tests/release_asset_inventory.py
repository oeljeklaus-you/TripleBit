"""Check release staging with the real native outputs and clearly synthetic Java bytes."""

import argparse
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import zipfile


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from release_assets import SUMS, names_for, sha256, stage, verify


def read(directory):
    return {f.name: f.read_bytes() for f in directory.iterdir()}


def require_error(action, clue):
    try:
        action()
    except (OSError, ValueError) as error:
        if clue not in str(error):
            raise AssertionError(error) from error
    else:
        raise AssertionError(f"invalid assets accepted; expected {clue}")


def check(standard_base, preview, version, temp):
    standard, resident = names_for(version)
    root = Path(__file__).resolve().parents[1]
    license_name = "licenses/UNICODE-LICENSE.txt"
    license_bytes = (
        Path(__file__).resolve().parents[1] / "src/rdf/UNICODE-LICENSE.txt"
    ).read_bytes()
    for bundle in (standard_base / standard[0], preview / resident[0]):
        with tarfile.open(bundle, "r:gz") as tar:
            notice, = (entry for entry in tar if entry.name == license_name)
            assert notice.isfile() and notice.mode == 0o644, bundle
            with tar.extractfile(notice) as contents:
                assert contents.read() == license_bytes, bundle
            for name in ("LICENSE", "NOTICE"):
                member = tar.getmember(name)
                assert member.isfile() and member.mode == 0o644, bundle
                with tar.extractfile(member) as contents:
                    assert contents.read() == (root / name).read_bytes(), bundle
    with zipfile.ZipFile(standard_base / standard[1]) as wheel:
        for name in ("LICENSE", "NOTICE"):
            paths = [path for path in wheel.namelist()
                     if ".dist-info/" in path and path.rsplit("/", 1)[-1] == name]
            assert len(paths) == 1 and wheel.read(paths[0]) == (root / name).read_bytes()
            assert (root / "python" / name).read_bytes() == (root / name).read_bytes()
    print("Standard/resident packages and wheel carry exact applicable project and Unicode notices")
    inputs = read(standard_base), read(preview)
    ordinary = temp / "standard and Java fixtures"
    shutil.copytree(standard_base, ordinary)
    # Normal CI does not package Java. This checks inventory handling; the
    # actual release builds and tests Java before invoking this gate.
    with (ordinary / SUMS).open("a", encoding="ascii") as manifest:
        for name in standard[2:]:
            fixture = ordinary / name
            fixture.write_bytes(("fixture only, not publishable: " + name).encode())
            manifest.write(f"{sha256(fixture)}  {name}\n")

    output = temp / "staged"
    stage(ordinary, preview, output, version)
    assert verify(output, version) == standard + resident + (SUMS,)
    assert all((output / n).read_bytes() == (ordinary / n).read_bytes() for n in standard)
    assert all((output / n).read_bytes() == (preview / n).read_bytes() for n in resident)
    assert inputs == (read(standard_base), read(preview))

    require_error(lambda: stage(ordinary, preview, output, version), "File exists")
    require_error(lambda: stage(ordinary, preview, ordinary / "nested", version), "must be separate")
    assert not (ordinary / "nested").exists()
    require_error(lambda: verify(output, "bad-version"), "invalid release version")
    require_error(lambda: verify(output, "9999.0.0"), "unexpected asset inventory")

    checks = (output / SUMS).read_text()
    stored = (output / resident[0]).read_bytes()
    (output / resident[0]).unlink()
    require_error(lambda: verify(output, version), "missing")
    (output / resident[0]).symlink_to((preview / resident[0]).resolve())
    require_error(lambda: verify(output, version), "not links")
    (output / resident[0]).unlink()
    (output / resident[0]).write_bytes(stored + b"tampered")
    require_error(lambda: verify(output, version), "checksum mismatch")
    (output / resident[0]).write_bytes(stored)
    (output / "unexpected.tar.gz").write_bytes(b"")
    require_error(lambda: verify(output, version), "extra")
    (output / "unexpected.tar.gz").unlink()
    (output / SUMS).write_text(checks + checks.splitlines()[0] + "\n")
    require_error(lambda: verify(output, version), "duplicate")
    (output / SUMS).write_text(checks + "1" * 64 + "  ../other-file\n")
    require_error(lambda: verify(output, version), "malformed")
    (output / SUMS).write_text("\n".join(checks.splitlines()[:-1]) + "\n")
    require_error(lambda: verify(output, version), "does not list exactly")
    (output / SUMS).write_text(checks)
    assert verify(output, version) == standard + resident + (SUMS,)

    broken = temp / "broken preview"
    shutil.copytree(preview, broken)
    (broken / resident[0]).write_bytes(b"altered before staging")
    rejected = temp / "must stay absent"
    require_error(lambda: stage(ordinary, broken, rejected, version), "checksum mismatch")
    assert not rejected.exists()
    print("Release inventory verified: five assets, independent preview, rejects incorrect files or checksums")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("standard", type=Path)
    parser.add_argument("preview", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="triplebit-release-inventory-") as work:
        check(args.standard, args.preview, args.version, Path(work))
