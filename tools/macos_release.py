"""Build and qualify an independent, native macOS candidate (never publish it)."""

import argparse
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import posixpath
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile

from release import (archive, add_doctor_files, finalize_manifest, doctor_source_digests,
                     DOCTOR_SOURCES, DOCTOR_CHECKSUM, DOCTOR_CHECKED, doctor_descriptor)

# Publisher's release asset digest, obtained from its GitHub Releases API.
PCRE2_VERSION = "10.50"
PCRE2_SOURCE_SHA256 = "6b82c13aec938cc8187e31d067277160ebd2262524c3ecd2dbf392511d623e4d"
ARCHES = ("arm64", "x86_64")
DOCS = ("docs/operations.md", "docs/http.md", "docs/snapshot-format.md")
NOTICES = ("licenses/UNICODE-LICENSE.txt", "licenses/PCRE2-LICENCE.md")
PACKAGER_FILES = ("tools/macos_release.py", "tools/release.py")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args, cwd=None, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def capture(*args, cwd=None, env=None):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True).strip()


def packager_provenance(repo):
    """The pinned product source may be older than the packager checkout."""
    revision = capture("git", "rev-parse", "--verify", "HEAD^{commit}", cwd=repo)
    script_hashes = {}
    for name in PACKAGER_FILES:
        tracked = subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=repo)
        actual = (repo / name).read_bytes()
        if actual != tracked:
            raise ValueError(f"packager file differs from its recorded Git revision: {name}")
        script_hashes[name] = hashlib.sha256(actual).hexdigest()
    return {"packager_source": revision, "packager_files_sha256": script_hashes}


def version_tuple(value):
    if not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("expected macOS major.minor[.patch]")
    parts = tuple(map(int, value.split(".")))
    return parts + (0,) * (3 - len(parts))


def system_libraries(output):
    lines = output.splitlines()
    if not lines or not lines[0].endswith(":"):
        raise ValueError("unexpected otool library inventory")
    paths = []
    for row in lines[1:]:
        match = re.fullmatch(r"\s+(.+?) \(compatibility version [0-9.]+, current version [0-9.]+\)", row)
        if not match:
            raise ValueError("unexpected otool dependency")
        path = match[1]
        if (not path.startswith(("/usr/lib/", "/System/Library/Frameworks/"))
                or posixpath.normpath(path) != path):
            raise ValueError(f"non-system dynamic dependency: {path}")
        # PCRE2 must actually be static, even if macOS supplies a dylib.
        if "pcre2" in path.casefold():
            raise ValueError("PCRE2 is dynamically linked")
        paths.append(path)
    if not paths or len(paths) != len(set(paths)):
        raise ValueError("missing or duplicate dynamic dependency")
    return sorted(paths)


def minimum_os(output):
    blocks = re.split(r"(?m)^Load command [0-9]+\n", output)
    versions = []
    for block in blocks[1:]:
        if re.search(r"(?m)^\s*cmd\s+LC_(?:RPATH|DYLD_ENVIRONMENT)\s*$", block):
            raise ValueError("unexpected runtime loader search path")
        if re.search(r"(?m)^\s*cmd\s+LC_BUILD_VERSION\s*$", block):
            kind = re.search(r"(?m)^\s*platform\s+(\S+)\s*$", block)
            minimum = re.search(r"(?m)^\s*minos\s+(\S+)\s*$", block)
            if not kind or kind[1].lower() not in ("1", "macos") or not minimum:
                raise ValueError("Mach-O is not a macOS executable")
            versions.append(minimum[1])
        elif re.search(r"(?m)^\s*cmd\s+LC_VERSION_MIN_MACOSX\s*$", block):
            minimum = re.search(r"(?m)^\s*version\s+(\S+)\s*$", block)
            if not minimum:
                raise ValueError("missing Mach-O minimum OS")
            versions.append(minimum[1])
    if len(versions) != 1:
        raise ValueError("expected exactly one macOS deployment target")
    version_tuple(versions[0])
    return versions[0]


def inspect_binary(binary, arch, target):
    if capture("/usr/bin/lipo", "-archs", binary).split() != [arch]:
        raise ValueError("wrong or universal Mach-O architecture")
    linked = system_libraries(capture("/usr/bin/otool", "-L", binary))
    minimum = minimum_os(capture("/usr/bin/otool", "-l", binary))
    if version_tuple(minimum) != version_tuple(target):
        raise ValueError(f"Mach-O minimum OS {minimum} differs from requested {target}")
    if arch == "arm64":
        # Apple arm64 binaries require a valid signature to execute.
        # Linker ad-hoc signatures do not imply Developer ID or notarization.
        run("/usr/bin/codesign", "--verify", "--strict", binary)
    return linked


def artifact_names(version, arch):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or arch not in ARCHES:
        raise ValueError("invalid version or native macOS architecture")
    return (f"TripleBit-{version}-macos-{arch}.tar.gz", f"SHA256SUMS.macos-{arch}",
            f"triplebit_http-{version}-py3-none-any.whl")


def source_notice_digests(repo, revision):
    # Determine expected notices from the exact product source, not the current
    # packager, so pre-license tags retain their original archive inventory.
    names = ("LICENSE", "NOTICE")
    paths = capture("git", "ls-tree", "--name-only", revision, "--", *names, cwd=repo).splitlines()
    if not paths:
        return {}
    if set(paths) != set(names):
        raise ValueError("product source must contain both LICENSE and NOTICE")
    return {name: hashlib.sha256(subprocess.check_output(
        ["git", "show", f"{revision}:{name}"], cwd=repo)).hexdigest() for name in names}


def check_archive(bundle, sums, revision, version, arch, output, *, source_tree, packager,
                  project_notices=None, doctor_sources=None):
    name, checks, wheel = artifact_names(version, arch)
    if bundle.name != name or sums.name != checks:
        raise ValueError("unexpected macOS artifact filename")
    if sums.read_text(encoding="ascii") != f"{sha256(bundle)}  {name}\n":
        raise ValueError("macOS archive checksum mismatch")
    project_notices = project_notices or {}
    doctor_sources = doctor_sources or {}
    if doctor_sources and set(doctor_sources) != set(DOCTOR_SOURCES):
        raise ValueError("unexpected doctor source digest inventory")
    expected = {"bin/triplebit", "manifest.json", wheel, *NOTICES, *DOCS, *project_notices}
    if doctor_sources:
        expected.update((*DOCTOR_SOURCES, DOCTOR_CHECKSUM))
    with tarfile.open(bundle, "r:gz") as tar:
        members = tar.getmembers()
        if len(members) != len(expected) or {entry.name for entry in members} != expected:
            raise ValueError("unexpected or duplicate macOS archive asset")
        for entry in members:
            mode = 0o755 if entry.name == "bin/triplebit" else 0o644
            if not entry.isfile() or entry.mode != mode:
                raise ValueError("macOS archive must contain regular files and exact permissions")
        # Extract only the previously validated fixed names, never links.
        output.mkdir(exist_ok=False)
        tar.extractall(output, filter="data")
    manifest = json.loads((output / "manifest.json").read_text())
    if not isinstance(manifest, dict) or type(manifest.get("api_major")) is not int:
        raise ValueError("invalid macOS package manifest")
    binary = output / "bin/triplebit"
    expected_meta = {"source": revision, "source_tree": source_tree, "version": version,
                     "target": "macos-" + arch, **packager,
                     "api_major": 1, "pcre2": PCRE2_VERSION,
                     "pcre2_source_sha256": PCRE2_SOURCE_SHA256,
                     "binary_sha256": sha256(binary), "wheel_sha256": sha256(output / wheel),
                     "pcre2_license_sha256": sha256(output / NOTICES[1]),
                     "unicode_license_sha256": sha256(output / NOTICES[0])}
    if project_notices:
        if any(sha256(output / name) != digest for name, digest in project_notices.items()):
            raise ValueError("project notice differs from exact source")
        expected_meta["project_notices_sha256"] = project_notices
    elif "project_notices_sha256" in manifest:
        raise ValueError("unexpected project notice metadata for historical source")
    if doctor_sources:
        if any(sha256(output / name) != digest for name, digest in doctor_sources.items()):
            raise ValueError("doctor differs from exact product source")
        expected_meta["doctor"] = doctor_descriptor(doctor_sources)
        if not isinstance(manifest.get("doctor"), dict) or manifest["doctor"].get("read_only") is not True:
            raise ValueError("invalid doctor metadata")
        checks = "".join(f"{sha256(output / name)}  {name}\n" for name in DOCTOR_CHECKED)
        if (output / DOCTOR_CHECKSUM).read_bytes() != checks.encode("ascii"):
            raise ValueError("doctor embedded checksum mismatch")
    elif "doctor" in manifest:
        raise ValueError("unexpected doctor metadata for historical source")
    if any(manifest.get(key) != val for key, val in expected_meta.items()):
        raise ValueError("macOS package provenance or content mismatch")
    return manifest


def clean_environment(home, epoch):
    allowed = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
               "HOME": str(home), "TMPDIR": str(home),
               "SOURCE_DATE_EPOCH": str(epoch), "LC_ALL": "C", "TZ": "UTC",
               "PYTHONNOUSERSITE": "1", "PYTHONHASHSEED": "0",
               "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
               "COPYFILE_DISABLE": "1"}
    return allowed


def qualify(tree, package, arch, target, env, revision):
    binary = package / "bin/triplebit"
    inspect_binary(binary, arch, target)
    work = package.parent / "isolated-runtime"
    work.mkdir()
    # Probe Unicode PCRE2 behaviour and Apple's CommonCrypto digest using the
    # extracted CLI and no developer search paths or external libraries.
    db = work / "regex.tb"
    subprocess.run([binary, "build", "-", db], cwd=work, env=env,
                   input=b"<urn:s> <urn:p> <urn:o> .\n", check=True)
    query = ('SELECT (REPLACE("é😀"@fr, ".", "x") AS ?s) '
             '(REGEX("AbC", "abc", "i") AS ?b) (SHA256("abc") AS ?h) {}')
    actual = subprocess.check_output([binary, "query", db, "-"], cwd=work, env=env, input=query.encode())
    expected = ('"xx"@fr\t"true"^^<http://www.w3.org/2001/XMLSchema#boolean>\t'
                '"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"\n').encode()
    if actual != expected:
        raise ValueError(f"unexpected native regex/digest result: {actual!r}")
    wheel, = package.glob("*.whl")
    virtual = work / "venv"
    run(sys.executable, "-m", "venv", virtual, env=env, cwd=work)
    python = virtual / "bin/python"
    run(python, "-m", "pip", "install", "--no-deps", "--no-index", wheel, env=env, cwd=work)
    version = json.loads((package / "manifest.json").read_text())["version"]
    check_version = (
        "from importlib.metadata import version; import sys, triplebit_http; "
        "from pathlib import Path; "
        "assert version('triplebit-http') == triplebit_http.__version__ == sys.argv[1]; "
        "assert Path(triplebit_http.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())"
    )
    run(python, "-I", "-c", check_version, version, env=env, cwd=work)
    # Real installed-service, exact named/default graphs, receipt replay,
    # backup/restore, read-only and guarded operations from this source cut.
    launcher = virtual / "bin/triplebit-serve"
    run(python, "-I", tree / "tests/installed_operator_workflow.py", binary,
        launcher, wheel, revision, env=env, cwd=work)
    # Use the exact product source's installed crash qualification. Both
    # writer modes must recover durable confirmed receipts, refuse/retry
    # pre-dispatch busy correctly, and preserve the complete catalog.
    for extra in ((), ("--bounded",)):
        run(python, "-I", tree / "tests/installed_http_crash_receipts.py",
            binary, launcher, "64", *extra, env=env, cwd=work)


def build(repo, ref, dest, pcre_source, jobs, deployment_target=None):
    if platform.system() != "Darwin" or platform.machine() not in ARCHES:
        raise ValueError("run natively on macOS arm64 or x86_64")
    arch = platform.machine()
    # Reject Rosetta rather than passing an emulated host as a native x86 job.
    translated = subprocess.run(["/usr/sbin/sysctl", "-in", "sysctl.proc_translated"],
                                capture_output=True, text=True, check=False)
    if translated.stdout.strip() == "1":
        raise ValueError("translated process is not a native macOS qualification host")
    host = capture("/usr/bin/sw_vers", "-productVersion")
    target = deployment_target or ".".join(host.split(".")[:2])
    if version_tuple(target) > version_tuple(host):
        raise ValueError("requested deployment target is newer than this test host")
    if arch == "arm64" and version_tuple(target) < (11, 0, 0):
        raise ValueError("arm64 requires at least macOS 11")
    if dest.exists() or dest.is_symlink():
        raise ValueError("candidate output directory must not exist")
    if sha256(pcre_source) != PCRE2_SOURCE_SHA256:
        raise ValueError("PCRE2 source checksum mismatch")
    revision = capture("git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}", cwd=repo)
    source_tree = capture("git", "rev-parse", "--verify", revision + "^{tree}", cwd=repo)
    packager = packager_provenance(repo)
    epoch = int(capture("git", "show", "-s", "--format=%ct", revision, cwd=repo))
    with tempfile.TemporaryDirectory(prefix="triplebit-macos-") as temporary:
        base = Path(temporary)
        home = base / "build-home"
        home.mkdir()
        env = clean_environment(home, epoch)
        tree = base / "src"
        tree.mkdir()
        run("git", "archive", "-o", base / "source.tar", revision, cwd=repo, env=env)
        run("/usr/bin/tar", "-xf", base / "source.tar", "-C", tree, env=env)
        version = (tree / "VERSION").read_text().strip()
        name, sums_name, wheel_name = artifact_names(version, arch)

        # Build the checksum-pinned upstream source in a disposable prefix.
        # No Homebrew dependency at runtime, no edits to the system.
        with tarfile.open(pcre_source, "r:gz") as source:
            source.extractall(base, filter="data")
        pcre = base / f"pcre2-{PCRE2_VERSION}"
        prefix = base / "pcre2-install"
        sdk = capture("/usr/bin/xcrun", "--sdk", "macosx", "--show-sdk-path")
        common = f"-arch {arch} -mmacosx-version-min={target} -isysroot {shlex.quote(sdk)}"
        pcre_env = dict(env, CC="/usr/bin/clang",
                        CFLAGS=f"-O2 {common} -ffile-prefix-map={shlex.quote(str(pcre))}=.",
                        LDFLAGS=common)
        run("./configure", f"--prefix={prefix}", "--enable-static", "--disable-shared",
            "--disable-jit", "--disable-pcre2-16", "--disable-pcre2-32",
            "--disable-pcre2grep-libz", "--disable-pcre2grep-libbz2",
            "--disable-pcre2test-libedit", "--disable-pcre2test-libreadline",
            cwd=pcre, env=pcre_env)
        run("/usr/bin/make", f"-j{jobs}", cwd=pcre, env=pcre_env)
        run("/usr/bin/make", "check", cwd=pcre, env=pcre_env)
        run("/usr/bin/make", "install", cwd=pcre, env=pcre_env)
        static = prefix / "lib/libpcre2-8.a"
        if not static.is_file() or capture("/usr/bin/lipo", "-archs", static).split() != [arch]:
            raise ValueError("wrong or missing native static PCRE2")
        flags = f"-O2 -std=c++20 -DNDEBUG -pthread {common} -ffile-prefix-map={shlex.quote(str(tree))}=."
        make = ("/usr/bin/make", f"-j{jobs}", "all", "test", "CXX=/usr/bin/clang++",
                "CXXFLAGS=" + flags, "LDFLAGS=-Wl,-fatal_warnings",
                "PCRE2_CFLAGS=-I" + shlex.quote(str(prefix / "include")),
                "PCRE2_LIBS=" + shlex.quote(str(static)))
        run(*make, cwd=tree, env=env)
        binary = tree / "build/triplebit"
        linked = inspect_binary(binary, arch, target)
        run(sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
            "--no-index", "-w", base, tree / "python", cwd=base, env=env)
        wheel = base / wheel_name
        if not wheel.is_file():
            raise ValueError("Python wheel and release version differ")
        license_file = pcre / "LICENCE.md"
        unicode_file = tree / "src/rdf/UNICODE-LICENSE.txt"
        manifest = {
            "version": version, "source": revision, "source_tree": source_tree, "api_major": 1,
            **packager, "target": "macos-" + arch, "source_date_epoch": epoch,
            "minimum_os": target, "qualified_host_os": host,
            "compiler": capture("/usr/bin/clang++", "--version").splitlines()[0],
            "sdk_version": capture("/usr/bin/xcrun", "--sdk", "macosx", "--show-sdk-version"),
            "python": platform.python_version(), "setuptools": metadata.version("setuptools"),
            "wheel": metadata.version("wheel"),
            "pcre2": PCRE2_VERSION, "pcre2_source_sha256": PCRE2_SOURCE_SHA256,
            "pcre2_static_sha256": sha256(static), "pcre2_license_sha256": sha256(license_file),
            "unicode_license_sha256": sha256(unicode_file), "system_dylibs": linked,
            "binary_sha256": sha256(binary), "wheel_sha256": sha256(wheel),
            "distribution": "macOS qualification candidate; not Developer ID signed or notarized",
        }
        project_notices = source_notice_digests(repo, revision)
        if project_notices:
            manifest["project_notices_sha256"] = project_notices
        files = {
            "bin/triplebit": (binary.read_bytes(), 0o755),
            **{name: ((tree / name).read_bytes(), 0o644) for name in project_notices},
            wheel_name: (wheel.read_bytes(), 0o644),
            NOTICES[0]: (unicode_file.read_bytes(), 0o644),
            NOTICES[1]: (license_file.read_bytes(), 0o644),
        }
        for doc in DOCS:
            files[doc] = ((tree / doc).read_bytes(), 0o644)
        add_doctor_files(tree, files, manifest)
        finalize_manifest(files, manifest)
        bundle, sums = base / name, base / sums_name
        archive(bundle, files, epoch)
        sums.write_text(f"{sha256(bundle)}  {name}\n", encoding="ascii")
        package = base / "extracted"
        checked = check_archive(bundle, sums, revision, version, arch, package,
                                source_tree=source_tree, packager=packager,
                                project_notices=project_notices,
                                doctor_sources=doctor_source_digests(repo, revision))
        if checked != manifest:
            raise ValueError("manifest changed during packaging")
        qualify(tree, package, arch, target, env, revision)
        # Delivery only after tests have passed. The Linux release publisher
        # neither reads nor stages this independent candidate directory.
        dest.mkdir(parents=True, exist_ok=False)
        for item in (bundle, sums):
            delivered = dest / item.name
            shutil.copyfile(item, delivered)
            if sha256(delivered) != sha256(item):
                raise ValueError("macOS candidate copy checksum mismatch")
        print(sums.read_text(), end="")
        print(f"Qualified native macOS {arch} candidate on macOS {host}: "
              f"source={revision} tree={source_tree} packager={packager['packager_source']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--pcre2-source", type=Path, required=True,
                        help=f"verified pcre2-{PCRE2_VERSION}.tar.gz release asset")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--deployment-target", help="macOS major.minor; defaults to the actual host")
    args = parser.parse_args()
    if not 1 <= args.jobs <= 16:
        parser.error("jobs must be in 1..16")
    try:
        build(Path(__file__).resolve().parents[1], args.ref, args.output.absolute(),
              args.pcre2_source.resolve(strict=True), args.jobs, args.deployment_target)
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.exit(1, f"macOS candidate qualification failed: {error}\n")
