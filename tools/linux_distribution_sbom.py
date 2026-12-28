#!/usr/bin/env python3
"""Verify a standard Linux CI ZIP and emit deterministic, offline inventory/SPDX sidecars."""
import argparse
import base64
import csv
import email
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import zipfile
from datetime import datetime, timezone

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_MEMBER = 16 * 1024 * 1024
MAX_FILES = 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data, algorithm="sha256"):
    return hashlib.new(algorithm, data).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def bounded_zip(data, expected):
    require(len(data) <= MAX_ARCHIVE, "ZIP cap exceeded")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        require(len(entries) <= MAX_FILES and len(entries) == len(expected)
                and {i.filename for i in entries} == expected, "ZIP member inventory mismatch")
        require(sum(i.file_size for i in entries) <= MAX_ARCHIVE, "ZIP expanded cap exceeded")
        contents = {}
        for i in entries:
            require(i.orig_filename == i.filename and not i.is_dir()
                    and stat.S_IFMT(i.external_attr >> 16) == stat.S_IFREG
                    and not i.flag_bits & 1 and i.file_size <= MAX_MEMBER
                    and i.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    "unsupported ZIP member")
            with z.open(i) as f:
                b = f.read(MAX_MEMBER + 1)
            require(len(b) == i.file_size and len(b) <= MAX_MEMBER, "ZIP size mismatch")
            contents[i.filename] = b
        return contents


def bounded_tar(data, expected):
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
        raw = f.read(MAX_ARCHIVE + 1)
    require(len(raw) <= MAX_ARCHIVE, "tar expanded cap exceeded")
    contents = {}
    offset = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as t:
        for member in t:
            require(member.name in expected and member.name not in contents
                    and member.type == tarfile.REGTYPE and not member.pax_headers
                    and not member.sparse and member.size <= MAX_MEMBER
                    and member.offset == offset and member.offset_data == offset + 512
                    and member.mode == (0o755 if member.name == "bin/triplebit" else 0o644),
                    "unsupported or duplicate tar member")
            b = t.extractfile(member).read(MAX_MEMBER + 1)
            require(len(b) == member.size and len(b) <= MAX_MEMBER, "tar size mismatch")
            contents[member.name] = b
            offset = member.offset_data + ((member.size + 511) // 512) * 512
        # Only zero padding after the end of the last ordinary member.
        require(len(raw) >= offset + 1024 and not any(raw[offset:]), "invalid tar end padding")
    require(set(contents) == expected, "tar member inventory mismatch")
    return contents


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON field")
        result[key] = value
    return result


def details(data):
    return {"bytes": len(data), "sha256": digest(data)}


def verify(artifact, repo, source, expected_sha, expected_size):
    require(re.fullmatch("[0-9a-f]{40}", source), "full source SHA required")
    require(re.fullmatch("[0-9a-f]{64}", expected_sha), "full ZIP SHA256 required")
    require(0 < expected_size <= MAX_ARCHIVE and artifact.stat().st_size == expected_size,
            "ZIP size pin mismatch")
    with artifact.open("rb") as f:
        raw = f.read(MAX_ARCHIVE + 1)
    require(len(raw) == expected_size and digest(raw) == expected_sha, "ZIP digest pin mismatch")
    require(git(repo, "rev-parse", source + "^{commit}").decode().strip() == source,
            "source pin mismatch")
    def blob(path):
        return git(repo, "show", source + ":" + path)
    version = blob("VERSION").decode().strip()
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), "unsupported version")
    epoch = int(git(repo, "show", "-s", "--format=%ct", source).decode())
    native_name = f"TripleBit-{version}-linux-x86_64.tar.gz"
    wheel_name = f"triplebit_http-{version}-py3-none-any.whl"
    outer = bounded_zip(raw, {"SHA256SUMS", native_name, wheel_name})
    checks = "".join(f"{digest(outer[n])}  {n}\n" for n in (native_name, wheel_name)).encode()
    require(outer["SHA256SUMS"] == checks, "inner checksums mismatch")
    paths = {"LICENSE": "LICENSE", "NOTICE": "NOTICE",
             "licenses/UNICODE-LICENSE.txt": "src/rdf/UNICODE-LICENSE.txt",
             **{f"docs/{name}": f"docs/{name}" for name in
                ("http.md", "operations.md", "snapshot-format.md")}}
    doctor_paths = {"bin/triplebit-doctor.py": "tools/triplebit_doctor.py",
                    "docs/doctor.md": "docs/doctor.md"}
    doctor_rows = git(repo, "ls-tree", source, "--", *doctor_paths.values()).decode().splitlines()
    doctor_present = []
    for row in doctor_rows:
        meta, ref = row.split("\t", 1)
        mode, kind, _ = meta.split()
        require(mode in ("100644", "100755") and kind == "blob", "doctor source must be regular")
        doctor_present.append(ref)
    require(not doctor_present or set(doctor_present) == set(doctor_paths.values()),
            "incomplete doctor product source")
    expected_members = set(paths) | {"manifest.json", "bin/triplebit", wheel_name}
    if doctor_present:
        paths.update(doctor_paths)
        expected_members.update((*doctor_paths, "SHA256SUMS.doctor"))
    native = bounded_tar(outer[native_name], expected_members)
    for path, ref in paths.items():
        require(native[path] == blob(ref), "native source member mismatch: " + path)
    require(blob("src/rdf/unicode_case_data.hpp").startswith(
        b"// Generated by tools/generate_unicode_case.py using Unicode 15.1.0."),
        "unsupported Unicode table version")
    require(native[wheel_name] == outer[wheel_name], "embedded wheel differs")
    require(native["bin/triplebit"][:6] == b"\x7fELF\x02\x01"
            and native["bin/triplebit"][18:20] == b"\x3e\x00", "not x86-64 ELF")
    manifest = json.loads(native["manifest.json"], object_pairs_hook=unique_object)
    require(manifest["source"] == source and manifest["version"] == version
            and manifest["target"] == "linux-x86_64" and manifest["api_major"] == 1
            and manifest["source_date_epoch"] == epoch, "native manifest pin mismatch")
    expected_fields = {"source", "version", "target", "api_major", "source_date_epoch",
                       "compiler", "linker", "libc", "pcre2", "openssl"}
    if doctor_present:
        expected_fields.update(("binary_sha256", "doctor"))
        descriptor = {"path": "bin/triplebit-doctor.py", "sha256": digest(native["bin/triplebit-doctor.py"]),
                      "documentation": "docs/doctor.md", "documentation_sha256": digest(native["docs/doctor.md"]),
                      "requires_python": ">=3.10", "read_only": True, "checksums": "SHA256SUMS.doctor"}
        require(manifest.get("binary_sha256") == digest(native["bin/triplebit"])
                and manifest.get("doctor") == descriptor
                and manifest["doctor"].get("read_only") is True, "doctor manifest mismatch")
        checks = "".join(f"{digest(native[name])}  {name}\n" for name in
                         ("bin/triplebit", "bin/triplebit-doctor.py", "docs/doctor.md", "manifest.json"))
        require(native["SHA256SUMS.doctor"] == checks.encode("ascii"), "doctor embedded checksum mismatch")
    require(set(manifest) == expected_fields
            and all(isinstance(manifest[x], str) and manifest[x] for x in
                    ("compiler", "linker", "libc", "pcre2", "openssl")), "manifest fields mismatch")
    dist = f"triplebit_http-{version}.dist-info/"
    generated = {dist + n for n in ("LICENSE", "NOTICE", "METADATA", "WHEEL",
                                   "entry_points.txt", "top_level.txt", "RECORD")}
    source_names = {p.removeprefix("python/") for p in
                    git(repo, "ls-tree", "-r", "--name-only", "-z", source,
                        "python/triplebit_http").decode().split("\0") if p}
    require(all(re.fullmatch(r"triplebit_http/(?:[A-Za-z0-9_]+\.py|static/[A-Za-z0-9_.-]+\.(?:js|css|html))",
                             p) for p in source_names), "unsupported source wheel path")
    wheel = bounded_zip(outer[wheel_name], source_names | generated)
    for path in source_names:
        require(wheel[path] == blob("python/" + path), "wheel source member mismatch: " + path)
    for path in ("LICENSE", "NOTICE"):
        require(wheel[dist + path] == native[path] == blob("python/" + path),
                "wheel notice mismatch")
    metadata = email.message_from_bytes(wheel[dist + "METADATA"])
    require(metadata.get_all("Name") == ["triplebit-http"] and metadata.get_all("Version") == [version]
            and metadata.get_all("License-File") == ["LICENSE", "NOTICE"]
            and metadata.get_all("Requires-Python") == [">=3.10"]
            and metadata.get_all("Provides-Extra") == ["rdf"]
            and metadata.get_all("Requires-Dist") == ['rdflib==7.1.4; extra == "rdf"'],
            "unsupported wheel metadata/profile")
    wheel_meta = email.message_from_bytes(wheel[dist + "WHEEL"])
    require(wheel_meta.get_all("Tag") == ["py3-none-any"] and
            wheel_meta["Root-Is-Purelib"] == "true", "unexpected wheel tags")
    record = list(csv.reader(io.StringIO(wheel[dist + "RECORD"].decode())))
    require(len(record) == len(wheel) and all(len(r) == 3 for r in record)
            and {r[0] for r in record} == set(wheel), "wheel RECORD inventory mismatch")
    for name, checksum, size in record:
        if name == dist + "RECORD":
            require(checksum == size == "", "invalid RECORD self entry")
        else:
            want = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(wheel[name]).digest()).decode().rstrip("=")
            require(checksum == want and size == str(len(wheel[name])), "wheel RECORD mismatch")
    inventory = {
        "scope": "standard-linux-x86_64-distribution (not resident preview or installed host)",
        "source": source, "manifest_build_metadata_not_host_inventory": manifest,
        "subject": {"name": "CI artifact ZIP", **details(raw)},
        "outer_members": {n: details(b) for n, b in sorted(outer.items())},
        "native_members": {n: details(b) for n, b in sorted(native.items())},
        "wheel_members": {n: details(b) for n, b in sorted(wheel.items())},
        "notice_checks": "exact native and wheel source LICENSE/NOTICE and Unicode notice",
        "external_runtime_profiles": {
            "native": "Host dynamic dependency closure not measured; manifest build versions are not installed versions.",
            "python_bare": {"requires_python": metadata["Requires-Python"], "requires_dist": []},
            "python_rdf_optional": {"requires_dist": metadata.get_all("Requires-Dist"),
                                    "resolution": "not installed or resolved"},
            "container_java_build_ci": "outside this distribution audit"
        },
        "limitations": ["No signature or independent build attestation verified.",
                        "Source/manifest match does not prove the ELF was compiled from that source.",
                        "No host dependency, vulnerability or legal clearance assessment."]
    }
    files, packages, relationships = [], [], []
    def package(identifier, name, ver, data, members, path, declared, comment):
        p = {"SPDXID": identifier, "name": name, "versionInfo": ver,
             "downloadLocation": "NOASSERTION", "filesAnalyzed": bool(members),
             "licenseConcluded": "NOASSERTION", "licenseDeclared": declared,
             "copyrightText": "NOASSERTION", "comment": comment}
        if data is not None:
            p["checksums"] = [{"algorithm": "SHA256", "checksumValue": digest(data)}]
        if members:
            sha1s = []
            for name, b in sorted(members.items()):
                fpath = path + name
                fid = "SPDXRef-File-" + digest(fpath.encode())
                sha1 = digest(b, "sha1")
                sha1s.append(sha1)
                files.append({"SPDXID": fid, "fileName": "./" + fpath,
                              "checksums": [{"algorithm": "SHA1", "checksumValue": sha1},
                                            {"algorithm": "SHA256", "checksumValue": digest(b)}],
                              "licenseConcluded": "NOASSERTION", "licenseInfoInFiles": ["NOASSERTION"],
                              "copyrightText": "NOASSERTION"})
                relationships.append({"spdxElementId": identifier, "relationshipType": "CONTAINS",
                                      "relatedSpdxElement": fid})
            p["packageVerificationCode"] = {"packageVerificationCodeValue":
                                             digest("".join(sorted(sha1s)).encode(), "sha1")}
            p["licenseInfoFromFiles"] = ["NOASSERTION"]
        packages.append(p)
    package("SPDXRef-Distribution", "TripleBit standard Linux CI artifact", version, raw, outer,
            "outer/", "NOASSERTION", "Verified archive; not a host dependency inventory.")
    package("SPDXRef-Native", "TripleBit native distribution", version, outer[native_name], native,
            "native/", "Apache-2.0", "Project-declared license; Unicode data separately noted.")
    package("SPDXRef-Python", "triplebit-http", version, outer[wheel_name], wheel,
            "wheel/", "Apache-2.0", "Embedded and separately distributed identical wheel; optional RDF extra external.")
    packages[-1]["externalRefs"] = [{"referenceCategory": "PACKAGE-MANAGER",
                                      "referenceType": "purl",
                                      "referenceLocator": "pkg:pypi/triplebit-http@" + version}]
    package("SPDXRef-Unicode", "Unicode Character Database case data", "15.1.0", None, {},
            "", "Unicode-3.0", "Generated tables identified by source; linked bytes not independently decomposed.")
    for a, rel, b in (("SPDXRef-DOCUMENT", "DESCRIBES", "SPDXRef-Distribution"),
                      ("SPDXRef-Distribution", "CONTAINS", "SPDXRef-Native"),
                      ("SPDXRef-Distribution", "CONTAINS", "SPDXRef-Python"),
                      ("SPDXRef-Native", "CONTAINS", "SPDXRef-Python"),
                      ("SPDXRef-Native", "CONTAINS", "SPDXRef-Unicode")):
        relationships.append({"spdxElementId": a, "relationshipType": rel, "relatedSpdxElement": b})
    spdx = {"spdxVersion": "SPDX-2.3", "dataLicense": "CC0-1.0",
            "SPDXID": "SPDXRef-DOCUMENT", "name": "TripleBit Linux distribution inventory",
            "documentNamespace": "https://github.com/oeljeklaus-you/TripleBit/sbom/v1/sha256/" + expected_sha,
            "creationInfo": {"created": datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "creators": ["Tool: triplebit-linux-distribution-sbom-1"],
                             "comment": "Deterministic source commit timestamp, not audit wall-clock time."},
            "packages": packages, "files": files, "relationships": relationships}
    return inventory, spdx


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact", type=Path)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--size", type=int, required=True)
    p.add_argument("--output", type=Path, required=True, help="new directory, never overwritten")
    a = p.parse_args()
    try:
        inventory, spdx = verify(a.artifact, a.repo, a.source, a.sha256, a.size)
        a.output.mkdir()
        for name, value in (("inventory.json", inventory), ("distribution.spdx.json", spdx)):
            (a.output / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, tarfile.TarError,
            subprocess.CalledProcessError) as exc:
        p.exit(1, f"verification failed: {exc}\n")


if __name__ == "__main__":
    main()
