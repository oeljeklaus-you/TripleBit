#!/usr/bin/env python3
"""Offline generated-archive guard and SPDX semantic checks; no product execution."""
import base64
import csv
import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import sys
import tarfile
import tempfile
import unittest
import warnings
from unittest.mock import patch
import zipfile

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sbom", REPO / "tools/linux_distribution_sbom.py")
sbom = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sbom)


def zbytes(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, b in files.items():
            i = zipfile.ZipInfo(name)
            i.create_system = 3
            i.external_attr = (stat.S_IFREG | 0o644) << 16
            i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, b)
    return out.getvalue()


def tbytes(files, symlink=None, duplicate=None, trailing=b""):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for name, b in list(files.items()) + ([duplicate] if duplicate else []):
            i = tarfile.TarInfo(name)
            i.mode = 0o755 if name == "bin/triplebit" else 0o644
            if name == symlink:
                i.type = tarfile.SYMTYPE
                i.linkname = "../outside"
                t.addfile(i)
            else:
                i.size = len(b)
                t.addfile(i, io.BytesIO(b))
    return gzip.compress(out.getvalue() + trailing, mtime=0)


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = sbom.git(REPO, "rev-parse", "HEAD").decode().strip()
        cls.version = sbom.git(REPO, "show", cls.source + ":VERSION").decode().strip()
        cls.native_name = f"TripleBit-{cls.version}-linux-x86_64.tar.gz"
        cls.wheel_name = f"triplebit_http-{cls.version}-py3-none-any.whl"
        cls.dist = f"triplebit_http-{cls.version}.dist-info/"
        names = sbom.git(REPO, "ls-tree", "-r", "--name-only", "-z", cls.source,
                         "python/triplebit_http").decode().split("\0")
        cls.wheel = {n.removeprefix("python/"): cls.blob(n) for n in names if n}
        cls.wheel.update({cls.dist + n: cls.blob("python/" + n) for n in ("LICENSE", "NOTICE")})
        cls.wheel.update({cls.dist + n: b for n, b in {
            "METADATA": (f"Name: triplebit-http\nVersion: {cls.version}\n"
                         'Requires-Python: >=3.10\nProvides-Extra: rdf\n'
                         'Requires-Dist: rdflib==7.1.4; extra == "rdf"\n'
                         'License-File: LICENSE\nLicense-File: NOTICE\n\n').encode(),
            "WHEEL": b"Tag: py3-none-any\nRoot-Is-Purelib: true\n",
            "entry_points.txt": b"", "top_level.txt": b"triplebit_http\n"}.items()})
        cls.wheel = cls.record(cls.wheel)
        cls.native = {n: cls.blob(n) for n in ("LICENSE", "NOTICE", "docs/http.md",
                                                "docs/operations.md", "docs/snapshot-format.md")}
        cls.native["licenses/UNICODE-LICENSE.txt"] = cls.blob("src/rdf/UNICODE-LICENSE.txt")
        cls.native["bin/triplebit"] = b"\x7fELF\x02\x01" + b"\0" * 12 + b"\x3e\x00synthetic"
        cls.native["manifest.json"] = json.dumps({
            "source": cls.source, "version": cls.version, "api_major": 1, "target": "linux-x86_64",
            "source_date_epoch": int(sbom.git(REPO, "show", "-s", "--format=%ct", cls.source).decode()),
            **{n: "synthetic" for n in ("compiler", "linker", "libc", "pcre2", "openssl")}
        }).encode()

        doctor_refs = ("tools/triplebit_doctor.py", "docs/doctor.md")
        present = sbom.git(REPO, "ls-tree", "--name-only", cls.source, "--", *doctor_refs).decode().splitlines()
        if present:
            assert set(present) == set(doctor_refs)
            cls.native = cls.doctor_fixture(cls.native, cls.blob(doctor_refs[0]), cls.blob(doctor_refs[1]))

    @classmethod
    def doctor_fixture(cls, native, script, guide):
        files = dict(native)
        files["bin/triplebit-doctor.py"] = script
        files["docs/doctor.md"] = guide
        m = json.loads(files["manifest.json"])
        m["binary_sha256"] = sbom.digest(files["bin/triplebit"])
        m["doctor"] = {"path": "bin/triplebit-doctor.py", "sha256": sbom.digest(script),
                       "documentation": "docs/doctor.md", "documentation_sha256": sbom.digest(guide),
                       "requires_python": ">=3.10", "read_only": True, "checksums": "SHA256SUMS.doctor"}
        files["manifest.json"] = json.dumps(m).encode()
        files["SHA256SUMS.doctor"] = "".join(f"{sbom.digest(files[n])}  {n}\n" for n in
            ("bin/triplebit", "bin/triplebit-doctor.py", "docs/doctor.md", "manifest.json")).encode()
        return files

    @classmethod
    def blob(cls, name):
        return sbom.git(REPO, "show", cls.source + ":" + name)

    @classmethod
    def record(cls, files):
        result = dict(files)
        record = cls.dist + "RECORD"
        result.pop(record, None)
        buf = io.StringIO()
        writer = csv.writer(buf)
        for name, b in sorted(result.items()):
            code = base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip("=")
            writer.writerow([name, "sha256=" + code, len(b)])
        writer.writerow([record, "", ""])
        result[record] = buf.getvalue().encode()
        return result

    def artifact(self, native=None, wheel=None, **tar_opts):
        wheel_bytes = zbytes(self.wheel if wheel is None else wheel)
        contents = dict(self.native if native is None else native)
        contents.setdefault(self.wheel_name, wheel_bytes)
        files = {self.native_name: tbytes(contents, **tar_opts), self.wheel_name: wheel_bytes}
        files["SHA256SUMS"] = "".join(f"{sbom.digest(b)}  {n}\n" for n, b in files.items()).encode()
        return files

    def verify(self, raw, source=None, pin=None):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "artifact.zip"
            path.write_bytes(raw)
            return sbom.verify(path, REPO, source or self.source, pin or sbom.digest(raw), len(raw))

    def test_valid_and_semantics(self):
        raw = zbytes(self.artifact())
        inventory, doc = self.verify(raw)
        self.assertEqual((inventory, doc), self.verify(raw))
        self.assertEqual(doc["spdxVersion"], "SPDX-2.3")
        self.assertEqual(doc["dataLicense"], "CC0-1.0")
        self.assertEqual(inventory["subject"]["sha256"], sbom.digest(raw))
        ids = [doc["SPDXID"]] + [p["SPDXID"] for p in doc["packages"] + doc["files"]]
        self.assertEqual(len(ids), len(set(ids)))
        files = {f["SPDXID"]: f for f in doc["files"]}
        for r in doc["relationships"]:
            self.assertIn(r["spdxElementId"], ids)
            self.assertIn(r["relatedSpdxElement"], ids)
        for p in doc["packages"]:
            if not p["filesAnalyzed"]:
                self.assertNotIn("packageVerificationCode", p)
                continue
            hashes = [c["checksumValue"] for r in doc["relationships"]
                      if r["spdxElementId"] == p["SPDXID"] and r["relatedSpdxElement"] in files
                      for c in files[r["relatedSpdxElement"]]["checksums"] if c["algorithm"] == "SHA1"]
            self.assertEqual(p["packageVerificationCode"]["packageVerificationCodeValue"],
                             hashlib.sha1("".join(sorted(hashes)).encode()).hexdigest())
        self.assertEqual(len(files), 3 + len(self.native) + 1 + len(self.wheel))
        self.assertEqual(len(doc["packages"]), 4)
        self.assertEqual(inventory["external_runtime_profiles"]["python_bare"]["requires_dist"], [])

    def test_optional_doctor_inventory_and_tampering(self):
        script, guide = b"synthetic doctor bytes", b"synthetic operator guide"
        original = sbom.git
        refs = {"tools/triplebit_doctor.py": script, "docs/doctor.md": guide}
        def fixture_git(repo, *args):
            if args[:2] == ("ls-tree", self.source) and args[2:3] == ("--",) and set(args[3:]) == set(refs):
                return "".join(f"100644 blob {'a'*40}\t{n}\n" for n in refs).encode()
            if args[0] == "show" and args[1].startswith(self.source + ":") and args[1].split(":", 1)[1] in refs:
                return refs[args[1].split(":", 1)[1]]
            return original(repo, *args)
        files = self.doctor_fixture(self.native, script, guide)
        with patch.object(sbom, "git", fixture_git):
            inv, spdx = self.verify(zbytes(self.artifact(native=files)))
            self.assertEqual(inv["native_members"]["bin/triplebit-doctor.py"]["sha256"], sbom.digest(script))
            self.assertEqual(inv["native_members"]["SHA256SUMS.doctor"]["sha256"], sbom.digest(files["SHA256SUMS.doctor"]))
            self.assertTrue(any(f["fileName"] == "./native/bin/triplebit-doctor.py" for f in spdx["files"]))
            for change in ({"bin/triplebit-doctor.py": b"tampered"}, {"docs/doctor.md": b"tampered"},
                           {"SHA256SUMS.doctor": b"tampered"},
                           {"manifest.json": files["manifest.json"].replace(b'"read_only": true', b'"read_only": 1')}):
                with self.assertRaises(ValueError):
                    self.verify(zbytes(self.artifact(native={**files, **change})))
            removed = dict(files)
            del removed["SHA256SUMS.doctor"]
            with self.assertRaises(ValueError):self.verify(zbytes(self.artifact(native=removed)))

    def test_pin_checksum_and_unexpected(self):
        files = self.artifact()
        with self.assertRaisesRegex(ValueError, "digest pin"):
            self.verify(zbytes(files), pin="0" * 64)
        with self.assertRaisesRegex(ValueError, "inner checksums"):
            self.verify(zbytes({**files, "SHA256SUMS": b"bad"}))
        with self.assertRaisesRegex(ValueError, "ZIP member"):
            self.verify(zbytes({**files, "../outside": b"x"}))

    def test_tar_guards(self):
        for files, options in (
            ({**self.native, "../outside": b"x"}, {}),
            (self.native, {"symlink": "LICENSE"}),
            (self.native, {"duplicate": ("LICENSE", b"x")}),
            (self.native, {"trailing": b"hidden"}),
        ):
            with self.subTest(options=options):
                with self.assertRaises(ValueError):
                    self.verify(zbytes(self.artifact(native=files, **options)))

    def test_notice_manifest_wheel_identity(self):
        for changes in (
            {"NOTICE": b"tampered"},
            {"manifest.json": self.native["manifest.json"].replace(self.source.encode(), b"0" * 40)},
            {self.wheel_name: b"different"},
        ):
            with self.subTest(changes=list(changes)):
                with self.assertRaises(ValueError):
                    self.verify(zbytes(self.artifact(native={**self.native, **changes})))

    def test_wheel_content_record_profile(self):
        for changes, rebuild_record in (
            ({"triplebit_http/client.py": b"tampered"}, True),
            ({self.dist + "RECORD": b"bad"}, False),
            ({self.dist + "METADATA": self.wheel[self.dist + "METADATA"].replace(b"7.1.4", b"1.0.0")}, True),
            ({"../outside": b"x"}, True),
        ):
            wheel = {**self.wheel, **changes}
            if rebuild_record:
                wheel = self.record(wheel)
            with self.subTest(changes=list(changes)):
                with self.assertRaises(ValueError):
                    self.verify(zbytes(self.artifact(wheel=wheel)))

    def test_zip_symlink_duplicate_and_cap(self):
        for kind in ("symlink", "duplicate"):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as z:
                info = zipfile.ZipInfo("known")
                info.create_system = 3
                info.external_attr = ((stat.S_IFLNK if kind == "symlink" else stat.S_IFREG) | 0o644) << 16
                z.writestr(info, b"x")
                if kind == "duplicate":
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        z.writestr(info, b"y")
            with self.assertRaises(ValueError):
                sbom.bounded_zip(out.getvalue(), {"known"})
        original = sbom.MAX_MEMBER
        try:
            sbom.MAX_MEMBER = 4
            with self.assertRaises(ValueError):
                sbom.bounded_zip(zbytes({"known": b"12345"}), {"known"})
        finally:
            sbom.MAX_MEMBER = original


if __name__ == "__main__":
    unittest.main(verbosity=2)
