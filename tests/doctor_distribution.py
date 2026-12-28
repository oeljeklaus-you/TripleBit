"""Tiny offline producer checks, no product binary or build."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from release import add_doctor_files,finalize_manifest,DOCTOR_SOURCES,DOCTOR_CHECKED
from release_resident_preview import verify_common_members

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
    def test_resident_common_member_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"source"
            for name,rel in DOCTOR_SOURCES.items():
                p=source/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(name.encode())
            files={"bin/triplebit":(b"fixture CLI",0o755),"fixture.txt":(b"same",0o644)}
            manifest={"version":"0.14.0"}
            add_doctor_files(source,files,manifest);finalize_manifest(files,manifest)
            preview=dict(files);preview["libexec/triplebit/memory_worker"]=(b"worker",0o755)
            preview_m=dict(manifest,resident_preview={"enabled_by_default":False})
            finalize_manifest(preview,preview_m)
            base,resident=root/"base",root/"resident"
            for dest,members in ((base,files),(resident,preview)):
                for name,(data,mode) in members.items():
                    p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);p.chmod(mode)
            names=set(files)
            # Previously failed although both archives were correct.
            self.assertFalse(all((base/n).read_bytes()==(resident/n).read_bytes()
                                 for n in names-{"manifest.json"}))
            self.assertEqual(json.loads((base/"manifest.json").read_bytes()),manifest)
            actual=json.loads((resident/"manifest.json").read_bytes())
            self.assertEqual(actual.pop("resident_preview"),{"enabled_by_default":False})
            self.assertEqual(actual,manifest)
            verify_common_members(base,resident,names,manifest)
            for install in (base,resident):
                checks=install/"SHA256SUMS.doctor";original=checks.read_bytes()
                lines=original.splitlines(keepends=True)
                variants=[b"0"*64+lines[0][64:]+b"".join(lines[1:]),
                          b"".join([lines[1],lines[0],*lines[2:]]),
                          b"".join(lines[:-1]),original+b"".join(lines[:1])]
                for changed in variants:
                    checks.write_bytes(changed)
                    with self.assertRaises(AssertionError):verify_common_members(base,resident,names,manifest)
                checks.write_bytes(original)
                checks.unlink()
                with self.assertRaises((AssertionError,FileNotFoundError)):verify_common_members(base,resident,names,manifest)
                checks.write_bytes(original)
            checks=resident/"SHA256SUMS.doctor";original=checks.read_bytes()
            checks.write_bytes((base/"SHA256SUMS.doctor").read_bytes())
            with self.assertRaises(AssertionError):verify_common_members(base,resident,names,manifest)
            checks.write_bytes(original)
            other=resident/"fixture.txt";other.write_bytes(b"different")
            with self.assertRaises(AssertionError):verify_common_members(base,resident,names,manifest)
            other.write_bytes(b"same")
            verify_common_members(base,resident,names,manifest)

    def test_resident_common_members_historical_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            base,resident=Path(tmp)/"base",Path(tmp)/"resident"
            base.mkdir();resident.mkdir()
            manifest={"version":"0.14.0"}
            for dest in (base,resident):
                (dest/"manifest.json").write_text(json.dumps(dict(manifest,preview=(dest==resident))))
                (dest/"fixture.txt").write_bytes(b"same")
            names={"manifest.json","fixture.txt"}
            verify_common_members(base,resident,names,manifest)
            (resident/"fixture.txt").write_bytes(b"different")
            with self.assertRaises(AssertionError):verify_common_members(base,resident,names,manifest)
            (resident/"fixture.txt").write_bytes(b"same")
            for dest in (base,resident):(dest/"SHA256SUMS.doctor").write_bytes(b"unexpected")
            with self.assertRaises(AssertionError):
                verify_common_members(base,resident,names|{"SHA256SUMS.doctor"},manifest)
if __name__=="__main__":unittest.main(verbosity=2)
