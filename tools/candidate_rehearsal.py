"""Build and verify a Linux release candidate locally, without publishing it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def inventory(directory):
    files = sorted(directory.iterdir())
    if not files or any(not item.is_file() or item.is_symlink() for item in files):
        raise ValueError("expected a flat candidate artifact directory")
    return {item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in files}


def rehearse(ref, output, jobs):
    revision = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
        cwd=ROOT, text=True).strip()
    if output.exists() or output.is_symlink():
        raise ValueError("candidate output already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".triplebit-candidate-", dir=output.parent) as temp:
        work = Path(temp)
        tests = work / "revision"
        tests.mkdir()
        sources = work / "qualification.tar"
        run("git", "archive", "-o", sources, revision, "tools/release.py", "tests")
        run("tar", "-xf", sources, "-C", tests)
        # Build the pinned revision with its own release script. The script
        # locates Git from its own path, so extract it and its tests next to
        # a read-only reference to the source repository's objects.
        first, second = work / "first", work / "second"
        builder = tests / "tools" / "release.py"
        git_dir = subprocess.check_output(
            ["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT, text=True).strip()
        (tests / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
        for dest in (first, second):
            run(sys.executable, builder, "--ref", revision, "--output", dest, "--jobs", str(jobs))
        verified = inventory(first)
        if verified != inventory(second):
            raise ValueError("candidate builds differ")
        run(sys.executable, tests / "tests" / "release_operations.py", first, revision)
        report = {"source": revision, "checks": ["reproducible_on_this_host", "installed_release_operations"],
                  "artifacts": verified, "published": False}
        (first / "candidate-verification.json").write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        # Refuse to replace a path another process may have created. The
        # report is transferred last, so an interrupted copy cannot imply
        # the directory is a fully delivered candidate.
        output.mkdir(exist_ok=False)
        for name in verified:
            (first / name).rename(output / name)
        (first / "candidate-verification.json").rename(output / "candidate-verification.json")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    try:
        report = rehearse(args.ref, args.output.absolute(), args.jobs)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Candidate verification failed: {error}\n")
    print(f"Verified local candidate {report['source']} without publishing")


if __name__ == "__main__":
    main()
