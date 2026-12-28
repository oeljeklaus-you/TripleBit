"""Build a versioned Linux CLI distribution and universal Python wheel from a Git revision."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile


def run(*args, cwd=None, env=None):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True).strip()


def archive(path, files, epoch):
    with path.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=epoch) as gzip_file:
        with tarfile.open(fileobj=gzip_file, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for name, (contents, mode) in sorted(files.items()):
                member = tarfile.TarInfo(name)
                member.size, member.mode, member.mtime = len(contents), mode, epoch
                tar.addfile(member, io.BytesIO(contents))


def project_notice_files(tree):
    names = ("LICENSE", "NOTICE")
    present = [name for name in names if (tree / name).is_file()]
    if not present:
        # Historical source tags retain their original package contents.
        return {}
    if set(present) != set(names):
        raise ValueError("product source must contain both LICENSE and NOTICE")
    files = {name: ((tree / name).read_bytes(), 0o644) for name in names}
    for name in names:
        if (tree / "python" / name).read_bytes() != files[name][0]:
            raise ValueError("Python project notice differs from root")
    return files


DOCTOR_SOURCES = {"bin/triplebit-doctor.py": "tools/triplebit_doctor.py",
                  "docs/doctor.md": "docs/doctor.md"}
DOCTOR_CHECKSUM = "SHA256SUMS.doctor"
DOCTOR_CHECKED = ("bin/triplebit", "bin/triplebit-doctor.py", "docs/doctor.md", "manifest.json")


def doctor_source_digests(repo, revision):
    """Use the selected product ref; never add current tools to historical tags."""
    rows = run("git", "ls-tree", revision, "--", *DOCTOR_SOURCES.values(), cwd=repo).splitlines()
    present = []
    for row in rows:
        meta, ref = row.split("\t", 1)
        mode, kind, _ = meta.split()
        if mode not in ("100644", "100755") or kind != "blob":
            raise ValueError("doctor source must be a regular tracked file")
        present.append(ref)
    if not present:
        return {}
    if set(present) != set(DOCTOR_SOURCES.values()):
        raise ValueError("product source must contain both doctor and doctor documentation")
    return {name: hashlib.sha256(subprocess.check_output(
        ["git", "show", f"{revision}:{ref}"], cwd=repo)).hexdigest()
            for name, ref in DOCTOR_SOURCES.items()}


def doctor_descriptor(digests):
    return {"path": "bin/triplebit-doctor.py", "sha256": digests["bin/triplebit-doctor.py"],
            "documentation": "docs/doctor.md", "documentation_sha256": digests["docs/doctor.md"],
            "requires_python": ">=3.10", "read_only": True, "checksums": DOCTOR_CHECKSUM}


def add_doctor_files(tree, files, manifest):
    present = [name for name, ref in DOCTOR_SOURCES.items() if (tree / ref).exists() or (tree / ref).is_symlink()]
    if not present:
        return
    if set(present) != set(DOCTOR_SOURCES):
        raise ValueError("product source must contain both doctor and doctor documentation")
    for name, ref in DOCTOR_SOURCES.items():
        if (tree / ref).is_symlink() or not (tree / ref).is_file():
            raise ValueError("doctor source must be a regular file")
        files[name] = ((tree / ref).read_bytes(), 0o644)
    manifest["binary_sha256"] = hashlib.sha256(files["bin/triplebit"][0]).hexdigest()
    manifest["doctor"] = doctor_descriptor({name: hashlib.sha256(files[name][0]).hexdigest() for name in DOCTOR_SOURCES})


def finalize_manifest(files, manifest):
    files["manifest.json"] = ((json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode(), 0o644)
    if "doctor" in manifest:
        checks = "".join(f"{hashlib.sha256(files[name][0]).hexdigest()}  {name}\n" for name in DOCTOR_CHECKED)
        files[DOCTOR_CHECKSUM] = (checks.encode("ascii"), 0o644)


def build(repo, ref, dest, jobs, *, resident_preview=None):
    if platform.system() != "Linux":
        raise SystemExit("the binary release target is Linux")
    # Keep previews out of the ordinary artifact directory consumed by the
    # existing publisher and all cross-version checks.
    if resident_preview is not None and (
        resident_preview == dest or dest in resident_preview.parents or resident_preview in dest.parents
    ):
        raise ValueError("resident preview output must be separate from ordinary release output")
    revision = run("git", "rev-parse", "--verify", ref + "^{commit}", cwd=repo)
    epoch = int(run("git", "show", "-s", "--format=%ct", revision, cwd=repo))
    env = dict(os.environ, SOURCE_DATE_EPOCH=str(epoch), TZ="UTC", LC_ALL="C", PYTHONHASHSEED="0")
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        base = Path(work)
        tree = base / "src"
        tree.mkdir()
        source = base / "source.tar"
        run("git", "archive", "-o", source, revision, cwd=repo)
        subprocess.run(["tar", "-xf", source, "-C", tree], check=True)
        version = (tree / "VERSION").read_text().strip()
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("invalid release version")
        cxx = env.get("CXX", "g++")
        flags = f"-O2 -std=c++20 -DNDEBUG -pthread -ffile-prefix-map={tree}=."
        subprocess.run(["make", "-s", f"-j{jobs}", "all", "CXX=" + cxx, "CXXFLAGS=" + flags],
                       cwd=tree, env=env, check=True)
        if resident_preview is not None:
            subprocess.run(
                ["make", "-s", f"-j{jobs}", "-f", "Makefile", "-f", "experiments/memory/Makefile",
                 "build/memory_worker", "CXX=" + cxx, "CXXFLAGS=" + flags],
                cwd=tree, env=env, check=True,
            )
        subprocess.run([os.sys.executable, "-m", "pip", "--disable-pip-version-check", "wheel",
                        "--no-deps", "--no-build-isolation", "--no-index", "-w", str(base), str(tree / "python")],
                       env=env, check=True)
        wheel, = base.glob("*.whl")
        if wheel.name != f"triplebit_http-{version}-py3-none-any.whl":
            raise ValueError("SDK and release versions differ")
        target = "linux-" + platform.machine()
        manifest = {
            "version": version, "source": revision, "api_major": 1, "target": target, "source_date_epoch": epoch,
            "compiler": run(cxx, "--version").splitlines()[0], "linker": run("ld", "--version").splitlines()[0],
            "libc": " ".join(platform.libc_ver()), "pcre2": run("pkg-config", "--modversion", "libpcre2-8"),
            "openssl": run("pkg-config", "--modversion", "openssl"),
        }
        name = f"TripleBit-{version}-{target}.tar.gz"
        files = {
            "bin/triplebit": ((tree / "build/triplebit").read_bytes(), 0o755),
            **project_notice_files(tree),
            "licenses/UNICODE-LICENSE.txt": ((tree / "src/rdf/UNICODE-LICENSE.txt").read_bytes(), 0o644),
            wheel.name: (wheel.read_bytes(), 0o644),
        }
        for doc in ("operations.md", "http.md", "snapshot-format.md"):
            files["docs/" + doc] = ((tree / "docs" / doc).read_bytes(), 0o644)
        add_doctor_files(tree, files, manifest)
        finalize_manifest(files, manifest)
        archive(base / name, files, epoch)
        names = [name, wheel.name]
        checks = "".join(f"{hashlib.sha256((base / n).read_bytes()).hexdigest()}  {n}\n" for n in names)
        (base / "SHA256SUMS").write_text(checks)
        for n in names + ["SHA256SUMS"]:
            shutil.copyfile(base / n, dest / n)
        print(checks, end="")
        if resident_preview is not None:
            path = "libexec/triplebit/memory_worker"
            worker = (tree / "build/memory_worker").read_bytes()
            preview_manifest = dict(manifest, resident_preview={
                "path": path,
                "sha256": hashlib.sha256(worker).hexdigest(),
                "enabled_by_default": False,
            })
            preview_files = dict(files)
            preview_files[path] = (worker, 0o755)
            finalize_manifest(preview_files, preview_manifest)
            preview_name = f"TripleBit-{version}-{target}-resident-preview.tar.gz"
            archive(base / preview_name, preview_files, epoch)
            resident_preview.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(base / preview_name, resident_preview / preview_name)
            preview_check = f"{hashlib.sha256((base / preview_name).read_bytes()).hexdigest()}  {preview_name}\n"
            (resident_preview / "SHA256SUMS").write_text(preview_check)
            print(preview_check, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--resident-preview-output", type=Path,
                        help="also build a separate experimental resident archive into this directory")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    preview = args.resident_preview_output.resolve() if args.resident_preview_output is not None else None
    dest = args.output.resolve()
    if preview is not None and (preview == dest or dest in preview.parents or preview in dest.parents):
        parser.error("--resident-preview-output must be separate from --output")
    build(Path(__file__).resolve().parents[1], args.ref, dest, args.jobs, resident_preview=preview)
