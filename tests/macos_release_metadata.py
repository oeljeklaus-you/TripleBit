"""Test strict macOS package metadata without a Mac or native compiler."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from macos_release import (
    ARCHES, DOCS, NOTICES, PCRE2_SOURCE_SHA256, PCRE2_VERSION, artifact_names,
    check_archive, minimum_os, sha256, system_libraries,
)
from release import archive


def refuse(action, expected):
    try:
        action()
    except ValueError as error:
        assert expected in str(error), error
    else:
        raise AssertionError(f"expected {expected}")


def digest(value):
    return hashlib.sha256(value).hexdigest()


VERSION, SOURCE, ARCH = "0.14.0", "f" * 40, "arm64"
NAME, SUMS, WHEEL = artifact_names(VERSION, ARCH)


def archive_case(root):
    bin_bytes, whl_bytes = b"synthetic binary, not a real Mac package", b"synthetic wheel"
    pcre, unicode = b"synthetic PCRE notice", b"synthetic Unicode notice"
    meta = {
        "source": SOURCE, "version": VERSION, "target": "macos-" + ARCH, "api_major": 1,
        "pcre2": PCRE2_VERSION, "pcre2_source_sha256": PCRE2_SOURCE_SHA256,
        "binary_sha256": digest(bin_bytes), "wheel_sha256": digest(whl_bytes),
        "pcre2_license_sha256": digest(pcre), "unicode_license_sha256": digest(unicode),
    }
    files = {"bin/triplebit": (bin_bytes, 0o755), WHEEL: (whl_bytes, 0o644),
             NOTICES[0]: (unicode, 0o644), NOTICES[1]: (pcre, 0o644),
             "manifest.json": (json.dumps(meta).encode(), 0o644),
             **{doc: (doc.encode(), 0o644) for doc in DOCS}}
    bundle, sums = root / NAME, root / SUMS

    def rebuild(entries):
        archive(bundle, entries, 1234567890)
        sums.write_text(f"{sha256(bundle)}  {NAME}\n", encoding="ascii")

    rebuild(files)
    out = root / "valid"
    assert check_archive(bundle, sums, SOURCE, VERSION, ARCH, out) == meta
    assert (out / "bin/triplebit").read_bytes() == bin_bytes
    assert (out / WHEEL).read_bytes() == whl_bytes
    assert {str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()} == set(files)
    sums.write_text("0" * 64 + "  " + NAME + "\n")
    refuse(lambda: check_archive(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-sha"), "checksum mismatch")
    missing = dict(files)
    del missing[NOTICES[1]]
    rebuild(missing)
    refuse(lambda: check_archive(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-inventory"), "archive asset")
    assert not (root / "bad-inventory").exists()
    rebuild({**files, "../unexpected": (b"escape", 0o644)})
    refuse(lambda: check_archive(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-path"), "archive asset")
    assert not (root / "unexpected").exists()
    rebuild({**files, "bin/triplebit": (bin_bytes, 0o644)})
    refuse(lambda: check_archive(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-mode"), "exact permissions")
    rebuild({**files, WHEEL: (b"changed wheel", 0o644)})
    refuse(lambda: check_archive(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-meta"), "provenance")
    rebuild(files)
    refuse(lambda: check_archive(bundle, sums, "0" * 40, VERSION, ARCH, root / "wrong-source"), "provenance")


def main():
    for arch in ARCHES:
        assert artifact_names(VERSION, arch)[0].endswith(f"macos-{arch}.tar.gz")
    refuse(lambda: artifact_names("../bad", ARCH), "invalid version")
    refuse(lambda: artifact_names(VERSION, "universal"), "architecture")
    header = "/path with space/bin/triplebit:\n"
    def library(path):
        return f"\t{path} (compatibility version 1.0.0, current version 2.3.4)\n"
    dylibs = ["/usr/lib/libSystem.B.dylib", "/usr/lib/libc++.1.dylib",
              "/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation"]
    data = header + "".join(map(library, dylibs))
    assert system_libraries(data) == sorted(dylibs)
    for path in ("/opt/homebrew/lib/libother.dylib", "@rpath/libsomething.dylib",
                 "/usr/lib/../local/libsomething.dylib"):
        refuse(lambda: system_libraries(data + library(path)), "non-system")
    refuse(lambda: system_libraries(data + library("/usr/lib/libpcre2-8.0.dylib")), "dynamically linked")
    refuse(lambda: system_libraries(data + library(dylibs[0])), "duplicate")
    refuse(lambda: system_libraries(header), "missing")
    modern = "Load command 0\n      cmd LC_BUILD_VERSION\n  cmdsize 32\n platform MACOS\n    minos 15.0\n      sdk 15.5\n"
    legacy = "Load command 1\n      cmd LC_VERSION_MIN_MACOSX\n  cmdsize 16\n  version 14.0\n      sdk 15.5\n"
    assert minimum_os(modern) == "15.0" and minimum_os(legacy) == "14.0"
    assert minimum_os(modern.replace("MACOS", "1")) == "15.0"
    refuse(lambda: minimum_os(modern.replace("MACOS", "IOS")), "not a macOS")
    refuse(lambda: minimum_os(modern + legacy), "exactly one")
    refuse(lambda: minimum_os(modern + "Load command 2\n      cmd LC_RPATH\n"), "loader search path")
    refuse(lambda: minimum_os(modern + "Load command 2\n      cmd LC_DYLD_ENVIRONMENT\n"), "loader search path")
    with tempfile.TemporaryDirectory() as temporary:
        archive_case(Path(temporary))
    print("macOS packaging: native target, loader paths, fixed inventory, notices, checksum and provenance gates passed")


if __name__ == "__main__":
    main()
