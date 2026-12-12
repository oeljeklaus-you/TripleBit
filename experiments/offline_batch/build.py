"""Build the first offline ground batch from two independently verified backups."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from receive import StaleCatalog, json_reply, native
from verify import FORMAT, InvalidBatch, LABEL, MAX_GRAPHS, canonical, decode_batch, iri, literal, matches, require

MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_ARCHIVE_FILES = 64
MAX_ROWS = 1024
# Accept only the selected native export's single-line ground spelling, not
# arbitrary Turtle syntax. Quoted objects may contain escaped quote/backslash.
ROW = re.compile(r'<([^<>\s]+)> <([^<>\s]+)> (<([^<>\s]+)>|"(?:[^"\\\r\n]|\\["\\])*") \.')


def archive_path(name):
    supplied = Path(name)
    require(not supplied.is_symlink(), "archive directory must not be a symlink")
    path = supplied.resolve(strict=True)
    require(path.is_dir(), "archive must be a local directory")
    total, files = 0, 0
    for entry in path.iterdir():
        info = entry.lstat()
        require(stat.S_ISREG(info.st_mode), "archive must contain only flat regular files")
        files += 1
        total += info.st_size
        require(files <= MAX_ARCHIVE_FILES and total <= MAX_ARCHIVE_BYTES, "archive exceeds experimental size limit")
    require(files > 0, "archive is empty")
    return path


def parse_rows(output):
    rows = set()
    require(not output or output.endswith("\n"), "incomplete graph export")
    for line in output.split("\n")[:-1]:
        match = ROW.fullmatch(line)
        require(match is not None, "unsupported RDF term in graph export")
        subject, predicate, obj, obj_iri = match.groups()
        require(iri(subject) and iri(predicate), "unsupported subject or predicate in graph export")
        if obj_iri is not None:
            require(iri(obj_iri), "unsupported object IRI in graph export")
            row = (subject, predicate, "iri", obj_iri)
        else:
            value = json.loads(obj)
            require(literal(value), "unsupported literal in graph export")
            row = (subject, predicate, "text", value)
        require(row not in rows, "duplicate row in graph export")
        rows.add(row)
    return rows


def restore(cli, archive, archive_id, target):
    check = json_reply(native(cli, ["dataset-backup-verify", str(archive), "--expect-archive-id", archive_id]))
    count = check.get("graphs")
    require(check.get("status") == "verified" and check.get("archive_id") == archive_id and
            type(count) is int and 0 < count <= MAX_GRAPHS, "expected a verified archive with at most 16 graphs")
    opened = json_reply(native(cli, ["dataset-restore", str(archive), str(target), "--expect-archive-id",
                                     archive_id, "--with-receipt"]))
    version = opened.get("restored_version")
    require(opened.get("status") == "restored" and opened.get("archive_id") == archive_id and
            opened.get("graphs") == count and matches(LABEL, version), "invalid restore receipt")
    pinned = ["--expect-version", version]
    page = json_reply(native(cli, ["dataset-list", str(target), "--json", "--limit", str(MAX_GRAPHS), *pinned]))
    names = page.get("graphs")
    require(page.get("version") == version and page.get("next_offset", 0) is None and
            type(names) is list and len(names) == count and
            all(name is None or iri(name) for name in names), "unsupported graph directory")
    require(None in names and len(set(names)) == len(names), "invalid graph directory")
    return pinned, set(names)


def read_snapshot(cli, target, pinned, names):
    total, result = 0, {}
    for name in sorted(names, key=lambda value: value or ""):
        graph = "DEFAULT" if name is None else name
        scope = "DEFAULT" if name is None else f"<{name}>"
        info = json_reply(native(cli, ["dataset-info", str(target), "--graph", scope, *pinned]))
        count = info.get("triples")
        require(type(count) is int and count >= 0 and info.get("version") == pinned[1] and
                info.get("graph") == name, "invalid graph count")
        total += count
        require(total <= MAX_ROWS, "snapshot exceeds 1024 triples")
        result[name] = parse_rows(native(cli, ["dataset-export", str(target), "turtle", "--graph", graph, *pinned]))
        require(len(result[name]) == count, "graph count differs from export")
    return result


def structured(rows):
    return [[subject, predicate, {kind: value}] for subject, predicate, kind, value in sorted(rows)]


def build(args):
    cli = str(Path(args.triplebit).resolve(strict=True))
    before, after = archive_path(args.before), archive_path(args.after)
    require(before != after and args.before_id != args.after_id, "provide two different archives and archive IDs")
    with tempfile.TemporaryDirectory(prefix="triplebit-build-batch-") as tmp:
        left, right = Path(tmp) / "left", Path(tmp) / "right"
        left_pin, left_names = restore(cli, before, args.before_id, left)
        right_pin, right_names = restore(cli, after, args.after_id, right)
        require(left_names == right_names, "graph names changed")
        old = read_snapshot(cli, left, left_pin, left_names)
        new = read_snapshot(cli, right, right_pin, right_names)
    changes = [{"graph": g, "delete": structured(old[g] - new[g]), "insert": structured(new[g] - old[g])}
               for g in old if old[g] != new[g]]
    require(bool(changes), "no ground edits between these archives")
    body = {"format": FORMAT, "stream": args.stream, "archive": args.before_id, "sequence": 1,
            "previous": None, "graphs": changes}
    envelope = {**body, "sha256": hashlib.sha256(canonical(body)).hexdigest()}
    wire = canonical(envelope) + b"\n"
    decode_batch(wire)  # Same shape, size and digest gate as the receiver.
    return wire


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for option in ("triplebit", "before", "before-id", "after", "after-id", "stream"):
        parser.add_argument("--" + option, required=True)
    args = parser.parse_args()
    if not all(matches(LABEL, value) for value in (args.before_id, args.after_id, args.stream)):
        parser.error("invalid supplied stream or archive ID")
    try:
        sys.stdout.buffer.write(build(args))
        sys.stdout.buffer.flush()
    except StaleCatalog:
        print("offline batch: supplied archive ID or temporary catalog version did not match", file=sys.stderr)
        return 4
    except (ValueError, OSError) as error:
        print(f"offline batch: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
