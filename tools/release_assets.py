"""Stage and verify the exact files that belong to one TripleBit release."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil


SUMS = "SHA256SUMS"


def names_for(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("invalid release version")
    archive = f"TripleBit-{version}-linux-x86_64"
    java = f"triplebit-client-{version}"
    standard = (archive + ".tar.gz", f"triplebit_http-{version}-py3-none-any.whl", java + ".jar", java + ".pom")
    return standard, (archive + "-resident-preview.tar.gz",)


def sha256(path):
    with path.open("rb") as asset:
        return hashlib.file_digest(asset, "sha256").hexdigest()


def checked_sums(directory, names):
    files = set(names) | {SUMS}
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected a real artifact directory")
    actual = {entry.name for entry in directory.iterdir()}
    if actual != files:
        raise ValueError(f"unexpected asset inventory: missing {sorted(files - actual)}, extra {sorted(actual - files)}")
    if any((directory / name).is_symlink() or not (directory / name).is_file() for name in files):
        raise ValueError("all release entries must be regular files, not links")
    expected = {}
    for row in (directory / SUMS).read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_.-]+)", row)
        if match is None:
            raise ValueError("malformed SHA256SUMS entry")
        digest, name = match.groups()
        if name not in names or name in expected:
            raise ValueError(f"unexpected or duplicate SHA256SUMS entry: {name}")
        expected[name] = digest
    if set(expected) != set(names):
        raise ValueError("SHA256SUMS does not list exactly the expected release files")
    for name, digest in expected.items():
        if sha256(directory / name) != digest:
            raise ValueError(f"checksum mismatch: {name}")
    return expected


def stage(standard, preview, output, version):
    standard_names, preview_names = names_for(version)
    dest = output.resolve()
    for source in (standard.resolve(), preview.resolve()):
        if source == dest or source in dest.parents or dest in source.parents:
            raise ValueError("release output must be separate from both input directories")
    candidates = [(standard, checked_sums(standard, standard_names)),
                  (preview, checked_sums(preview, preview_names))]
    # Never modify either input or reuse an already present release directory.
    output.mkdir(exist_ok=False)
    sums = []
    for source, checks in candidates:
        for name in sorted(checks):
            shutil.copyfile(source / name, output / name)
            sums.append(f"{checks[name]}  {name}\n")
    (output / SUMS).write_text("".join(sums), encoding="ascii")
    verify(output, version)


def verify(directory, version):
    standard, preview = names_for(version)
    checked_sums(directory, standard + preview)
    return standard + preview + (SUMS,)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="operation", required=True)
    assemble = subs.add_parser("stage")
    assemble.add_argument("standard", type=Path)
    assemble.add_argument("preview", type=Path)
    assemble.add_argument("output", type=Path)
    assemble.add_argument("version")
    validate = subs.add_parser("verify")
    validate.add_argument("directory", type=Path)
    validate.add_argument("version")
    args = parser.parse_args()
    try:
        if args.operation == "stage":
            stage(args.standard, args.preview, args.output, args.version)
        else:
            # The publishing shell consumes only this validated sequence.
            print(*verify(args.directory, args.version), sep="\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"release assets: {error}\n")


if __name__ == "__main__":
    main()
