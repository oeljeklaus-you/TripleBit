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


def build(repo, ref, dest, jobs):
    if platform.system() != "Linux":
        raise SystemExit("the binary release target is Linux")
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
            "manifest.json": ((json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode(), 0o644),
            wheel.name: (wheel.read_bytes(), 0o644),
        }
        for doc in ("operations.md", "http.md", "snapshot-format.md"):
            files["docs/" + doc] = ((tree / "docs" / doc).read_bytes(), 0o644)
        archive(base / name, files, epoch)
        names = [name, wheel.name]
        checks = "".join(f"{hashlib.sha256((base / n).read_bytes()).hexdigest()}  {n}\n" for n in names)
        (base / "SHA256SUMS").write_text(checks)
        for n in names + ["SHA256SUMS"]:
            shutil.copyfile(base / n, dest / n)
        print(checks, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    build(Path(__file__).resolve().parents[1], args.ref, args.output.resolve(), args.jobs)
