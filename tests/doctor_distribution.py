"""Tiny offline producer checks, no product binary or build."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from release import add_doctor_files,finalize_manifest,DOCTOR_SOURCES,DOCTOR_CHECKED

class DoctorPackaging(unittest.TestCase):
    def test_historical_and_partial_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);files={"bin/triplebit":(b"fake ELF",0o755)};m={"version":"0.14.0"}
            add_doctor_files(root,files,m)
            finalize_manifest(files,m)
            self.assertEqual(set(files),{"bin/triplebit","manifest.json"})
            self.assertEqual(files["manifest.json"][0],(json.dumps(m,sort_keys=True,indent=2)+"\n").encode())
            one=root/next(iter(DOCTOR_SOURCES.values()))
            one.parent.mkdir();one.write_bytes(b"partial")
            with self.assertRaisesRegex(ValueError,"both doctor"):add_doctor_files(root,files,m)
    def test_exact_members_and_preview_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);files={"bin/triplebit":(b"fake ELF",0o755)};m={"version":"0.14.0"}
            for name,rel in DOCTOR_SOURCES.items():
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(name.encode())
            add_doctor_files(root,files,m);finalize_manifest(files,m)
            self.assertEqual(set(files),{"manifest.json","bin/triplebit","SHA256SUMS.doctor",*DOCTOR_SOURCES})
            for name in DOCTOR_SOURCES:self.assertEqual(files[name],(name.encode(),0o644))
            self.assertEqual(m["binary_sha256"],hashlib.sha256(files["bin/triplebit"][0]).hexdigest())
            self.assertIs(m["doctor"]["read_only"],True)
            def expected(f):return "".join(f"{hashlib.sha256(f[n][0]).hexdigest()}  {n}\n" for n in DOCTOR_CHECKED).encode()
            self.assertEqual(files["SHA256SUMS.doctor"][0],expected(files))
            preview_files=dict(files);preview_m=dict(m,resident_preview={"enabled_by_default":False})
            finalize_manifest(preview_files,preview_m)
            self.assertEqual(preview_files["SHA256SUMS.doctor"][0],expected(preview_files))
            self.assertNotEqual(preview_files["SHA256SUMS.doctor"],files["SHA256SUMS.doctor"])
            self.assertEqual(files["SHA256SUMS.doctor"][0],expected(files))
            first=root/next(iter(DOCTOR_SOURCES.values()))
            first.unlink();first.symlink_to("/nonexistent")
            with self.assertRaisesRegex(ValueError,"regular file"):add_doctor_files(root,files,m)
if __name__=="__main__":unittest.main(verbosity=2)
