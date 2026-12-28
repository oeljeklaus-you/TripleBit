"""Test strict macOS package metadata without a Mac or native compiler."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from macos_release import (
    ARCHES, DOCS, NOTICES, PCRE2_SOURCE_SHA256, PCRE2_VERSION, artifact_names,
    check_archive, minimum_os, packager_provenance, sha256, system_libraries, PACKAGER_FILES,
)
from release import archive, add_doctor_files, finalize_manifest, doctor_source_digests, DOCTOR_SOURCES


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
TREE = "a" * 40
PACKAGER = {"packager_source": "b" * 40, "packager_files_sha256": {name: "c" * 64 for name in PACKAGER_FILES}}
NAME, SUMS, WHEEL = artifact_names(VERSION, ARCH)


def check(bundle, sums, source, version, arch, out, *, tree=TREE, packager=PACKAGER, project_notices=None, doctor_sources=None):
    return check_archive(bundle, sums, source, version, arch, out,
                         source_tree=tree, packager=packager, project_notices=project_notices, doctor_sources=doctor_sources)


def archive_case(root):
    bin_bytes, whl_bytes = b"synthetic binary, not a real Mac package", b"synthetic wheel"
    pcre, unicode = b"synthetic PCRE notice", b"synthetic Unicode notice"
    meta = {
        "source": SOURCE, "source_tree": TREE, **PACKAGER, "version": VERSION,
        "target": "macos-" + ARCH, "api_major": 1,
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
    assert check(bundle, sums, SOURCE, VERSION, ARCH, out) == meta
    assert (out / "bin/triplebit").read_bytes() == bin_bytes
    assert (out / WHEEL).read_bytes() == whl_bytes
    assert {str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()} == set(files)
    project = {"LICENSE": b"synthetic project license", "NOTICE": b"synthetic project notice"}
    expected = {name: digest(data) for name, data in project.items()}
    licensed_meta = {**meta, "project_notices_sha256": expected}
    licensed = {**files, **{name: (data, 0o644) for name, data in project.items()},
                "manifest.json": (json.dumps(licensed_meta).encode(), 0o644)}
    rebuild(licensed)
    assert check(bundle, sums, SOURCE, VERSION, ARCH, root / "licensed",
                 project_notices=expected) == licensed_meta
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "unexpected-licensed"),
           "archive asset")
    rebuild({**licensed, "NOTICE": (b"tampered notice", 0o644)})
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "changed-notice",
                         project_notices=expected), "differs from exact source")
    rebuild(files)
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "missing-project",
                         project_notices=expected), "archive asset")
    fake_tree = root / "doctor-source"
    for name, path in DOCTOR_SOURCES.items():
        f = fake_tree / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(("fixture " + name).encode())
    doctor_meta = dict(meta)
    doctor_files = dict(files)
    add_doctor_files(fake_tree, doctor_files, doctor_meta)
    finalize_manifest(doctor_files, doctor_meta)
    source_digests = {n: digest(doctor_files[n][0]) for n in DOCTOR_SOURCES}
    rebuild(doctor_files)
    assert check(bundle, sums, SOURCE, VERSION, ARCH, root / "doctor-package",
                 doctor_sources=source_digests) == doctor_meta
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "doctor-on-old-tag"), "archive asset")
    rebuild({**doctor_files, "SHA256SUMS.doctor": (b"tampered", 0o644)})
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "doctor-bad-checks",
                         doctor_sources=source_digests), "embedded checksum")
    rebuild({**doctor_files, "bin/triplebit-doctor.py": (b"tampered", 0o644)})
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "doctor-bad-source",
                         doctor_sources=source_digests), "exact product source")
    rebuild(files)
    sums.write_text("0" * 64 + "  " + NAME + "\n")
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-sha"), "checksum mismatch")
    missing = dict(files)
    del missing[NOTICES[1]]
    rebuild(missing)
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-inventory"), "archive asset")
    assert not (root / "bad-inventory").exists()
    rebuild({**files, "../unexpected": (b"escape", 0o644)})
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-path"), "archive asset")
    assert not (root / "unexpected").exists()
    rebuild({**files, "bin/triplebit": (bin_bytes, 0o644)})
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-mode"), "exact permissions")
    rebuild({**files, WHEEL: (b"changed wheel", 0o644)})
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "bad-meta"), "provenance")
    rebuild(files)
    refuse(lambda: check(bundle, sums, "0" * 40, VERSION, ARCH, root / "wrong-source"), "provenance")
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "wrong-tree", tree="0" * 40), "provenance")
    wrong_packager = dict(PACKAGER, packager_source="0" * 40)
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "wrong-packager",
                         packager=wrong_packager), "provenance")
    wrong_hash = dict(PACKAGER, packager_files_sha256={**PACKAGER["packager_files_sha256"],
                                                    PACKAGER_FILES[0]: "0" * 64})
    refuse(lambda: check(bundle, sums, SOURCE, VERSION, ARCH, root / "wrong-tool-hash",
                         packager=wrong_hash), "provenance")


def packager_case(root):
    repo = root / "packager-checkout"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    for i, name in enumerate(PACKAGER_FILES):
        file = repo / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(f"fake tool executable {i}".encode())
    subprocess.run(["git", "add", *PACKAGER_FILES], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                    "commit", "-qm", "first packager"], cwd=repo, check=True)
    got = packager_provenance(repo)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    assert got == {"packager_source": revision,
                   "packager_files_sha256": {name: sha256(repo / name) for name in PACKAGER_FILES}}
    assert doctor_source_digests(repo, revision) == {}
    doctor_refs = list(DOCTOR_SOURCES.values())
    for ref in doctor_refs:
        path = repo / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(("doctor fixture " + ref).encode())
    subprocess.run(["git","add",*doctor_refs],cwd=repo,check=True)
    subprocess.run(["git","-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                    "commit","-qm","doctor-enabled product"],cwd=repo,check=True)
    new = subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True).strip()
    assert doctor_source_digests(repo, revision) == {}
    assert doctor_source_digests(repo, new) == {n:sha256(repo / p) for n,p in DOCTOR_SOURCES.items()}
    (repo / doctor_refs[0]).unlink()
    subprocess.run(["git","add","-u",doctor_refs[0]],cwd=repo,check=True)
    subprocess.run(["git","-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                    "commit","-qm","incomplete product fixture"],cwd=repo,check=True)
    incomplete = subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True).strip()
    refuse(lambda:doctor_source_digests(repo,incomplete), "both doctor")
    (repo / PACKAGER_FILES[0]).write_bytes(b"unauthenticated modification")
    refuse(lambda: packager_provenance(repo), "differs from its recorded Git revision")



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
        packager_case(Path(temporary))
    print("macOS packaging: native target, loader paths, fixed inventory, notices, checksum and provenance gates passed")


if __name__ == "__main__":
    main()
