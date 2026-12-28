"""Tiny fixture-only unit tests. Never execute a native executable."""
import hashlib,json,os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import triplebit_doctor as d

def H(x):return hashlib.sha256(x).hexdigest()
def good(x):return ("ok",0,json.dumps(x).encode(),b"")
PIN="123-456";ARCHIVE="789-012";U=dict(version=PIN,used=700,limit=1024,remaining=324)
C=dict(segments_used=1,segments_limit=64,segments_remaining=63,verified=False)
META=dict(status="ready",check="metadata",version=PIN,graphs=2,named_graphs=1,wal_segments=3,receipt_usage=U,cold_headroom=C)
LINUX=dict(os="Linux",arch="x86_64",libc="glibc 2.41",macos="")
class TestDoctor(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="doctor-unit-",dir=Path(__file__).parent);self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.install=self.root/"install";self.install.mkdir();(self.install/"bin").mkdir()
        self.binary=self.install/"bin/triplebit";self.binary.write_bytes(b"not executable program, synthetic shim only");self.binary.chmod(0o700)
        self.manifest=self.install/"manifest.json"
        self.write_manifest(dict(source="a"*40,version="0.14.0",api_major=1,target="linux-x86_64",libc="glibc 2.39"))
        self.db=self.root/"db";self.db.mkdir();self.backup=self.root/"backup";self.backup.mkdir()
        self.calls=[];self.overrides={}
    def write_manifest(self,m):self.manifest.write_text(json.dumps(m))
    def args(self,*more):
        return d.parser().parse_args(["--install",str(self.install),"--binary-sha256",H(self.binary.read_bytes()),"--manifest-sha256",H(self.manifest.read_bytes()),"--workspace",str(self.root),"--tmp",str(self.root),"--workspace-mib","1","--tmp-mib","1","--dataset",str(self.db),*more])
    def runner(self,args,timeout):
        self.calls.append((args,timeout))
        if args[0]=="/usr/bin/ldd":return self.overrides.get("ldd",("ok",0,b"libfoo.so => /private/test-secret",b""))
        if args[0]=="/usr/bin/otool":return ("ok",0,b"/private/test-secret",b"")
        self.assertEqual(args[0],str(self.binary))
        op=args[1];self.assertIn(op,("dataset-health","dataset-verify","dataset-write-receipt-segment-status","dataset-backup-verify"))
        self.assertIn("--timeout-ms",args)
        if op in self.overrides:return self.overrides[op]
        if op=="dataset-health":return good(META)
        if op=="dataset-verify":
            self.assertIn(PIN,args);self.assertIn("--address-space-mib",args)
            return good(dict(status="verified",scope="dataset",version=PIN,graphs=2))
        if op=="dataset-write-receipt-segment-status":
            self.assertIn(PIN,args)
            return good(dict(receipt_usage=U,cold_usage=dict(segments_used=1,segments_limit=64,segments_remaining=63,archived_receipts=11,entries_per_segment_limit=4096),segment_ids=["private-test-secret"]))
        self.assertIn(ARCHIVE,args);self.assertIn("--restore-receipt-limit",args)
        return good(dict(status="verified",archive_id=ARCHIVE,graphs=2,receipt_usage_after_restore=dict(used=700,limit=1024,remaining=324)))
    def run_eval(self,*args):
        before={str(p.relative_to(self.root)):H(p.read_bytes()) for p in self.root.rglob("*") if p.is_file()}
        report=d.evaluate(self.args(*args),self.runner,LINUX)
        after={str(p.relative_to(self.root)):H(p.read_bytes()) for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before,after)
        for sensitive in (str(self.root),"private-test-secret",PIN,ARCHIVE):self.assertNotIn(sensitive,json.dumps(report))
        return report["checks"]
    def test_shallow_exact_metadata_and_no_mutation(self):
        c=self.run_eval();self.assertEqual(c["dataset_metadata"]["status"],"pass");self.assertEqual(c["payload_verification"]["status"],"unknown")
        self.assertEqual(c["cold_segment_headroom"]["verified"],False)
        self.assertEqual([v[0][1] for v in self.calls if v[0][0]==str(self.binary)],["dataset-health"])
    def test_full_probes_and_backup(self):
        c=self.run_eval("--verify","--backup",str(self.backup),"--archive-id",ARCHIVE,"--backup-target",str(self.root/"newbackup"),"--backup-mib","1")
        for key in ("payload_verification","receipt_integrity","observation_consistency","backup_archive","backup_target","backup_target_space"):self.assertEqual(c[key]["status"],"pass",c)
        self.assertTrue(c["receipt_integrity"]["verified"]);self.assertEqual(c["receipt_integrity"]["archived_receipts"],11)
        self.assertEqual([v[0][1] for v in self.calls if v[0][0]==str(self.binary)],["dataset-health","dataset-verify","dataset-write-receipt-segment-status","dataset-health","dataset-backup-verify"])
    def test_hash_mismatch_stops_all_native_commands(self):
        a=self.args();a.binary_sha256="0"*64;r=d.evaluate(a,self.runner,LINUX)
        self.assertEqual(r["overall"],"not_ready");self.assertFalse(self.calls)
    def test_missing_and_symlink_dataset(self):
        self.db.rmdir();c=self.run_eval();self.assertEqual(c["dataset_metadata"]["reason"],"missing")
        self.db.symlink_to(self.backup,target_is_directory=True);c=self.run_eval();self.assertEqual(c["dataset_metadata"]["reason"],"symlink_refused")
        self.assertFalse(any(x[0][0]==str(self.binary) for x in self.calls))
    def test_wrong_type_and_permission(self):
        self.db.rmdir();self.db.write_bytes(b"file");c=self.run_eval();self.assertEqual(c["dataset_metadata"]["reason"],"wrong_type")
        from unittest.mock import patch
        with patch.object(d.os,"access",return_value=False):self.assertEqual(d.file_state(self.db,"file"),"permission_denied")
    def test_metadata_native_fail_and_malformed(self):
        self.overrides["dataset-health"]=("ok",1,b'{"status":"not_ready","check":"metadata"}',b"private-test-secret")
        self.assertEqual(self.run_eval()["dataset_metadata"]["status"],"fail")
        self.overrides["dataset-health"]=good({**META,"receipt_usage":{**U,"remaining":999}})
        self.assertEqual(self.run_eval()["dataset_metadata"]["reason"],"malformed_response")
        self.overrides["dataset-health"]=("ok",0,b'{"status":"ready","status":"ready"}',b"")
        self.assertEqual(self.run_eval()["dataset_metadata"]["reason"],"malformed_response")
    def test_timeout_and_stale_do_not_claim_verified(self):
        self.overrides["dataset-verify"]=("timeout",None,b"",b"")
        self.overrides["dataset-write-receipt-segment-status"]=("ok",4,b"",b"private-test-secret")
        c=self.run_eval("--verify");self.assertEqual(c["payload_verification"]["reason"],"timeout");self.assertEqual(c["receipt_integrity"]["reason"],"stale_catalog")
    def test_receipt_and_cold_warning_and_backup_target(self):
        c=self.run_eval("--receipt-warning","324","--cold-warning","63","--backup-target",str(self.backup))
        self.assertEqual(c["active_receipt_headroom"]["status"],"warn");self.assertEqual(c["cold_segment_headroom"]["status"],"warn")
        self.assertEqual(c["backup_target"]["reason"],"target_must_be_absent")
        c=self.run_eval("--backup-target",str(self.db/"inside"));self.assertEqual(c["backup_target"]["reason"],"target_must_be_separate_from_live_dataset")
    def test_unsupported_and_unresolved_dependencies(self):
        bad=dict(LINUX,arch="arm64")
        self.assertEqual(d.evaluate(self.args(),self.runner,bad)["overall"],"not_ready");self.assertFalse(self.calls)
        self.overrides["ldd"]=("ok",1,b"libfoo.so => not found",b"private-test-secret")
        c=self.run_eval();self.assertEqual(c["native_dependencies"]["status"],"fail")
        self.assertFalse(any(x[0][0]==str(self.binary) for x in self.calls))
    def test_mac_minimum_and_linux_old_glibc(self):
        m=dict(target="macos-arm64",minimum_os="26.7")
        self.assertEqual(d.host_support(m,dict(os="Darwin",arch="arm64",macos="26.3.1"))[0],"fail")
        self.assertEqual(d.host_support(m,dict(os="Darwin",arch="arm64",macos="26.7.3"))[0],"pass")
        self.assertEqual(d.host_support(dict(target="linux-x86_64",libc="glibc 2.39"),dict(LINUX,libc="glibc 2.36"))[0],"warn")
    def test_capped_runner_without_native_cli(self):
        self.assertEqual(d.bounded_run([sys.executable,"-c","print('x'*70000)"],2)[0],"output_limit")
        self.assertEqual(d.bounded_run([sys.executable,"-c","import time; time.sleep(1)"],.03)[0],"timeout")
if __name__=="__main__":unittest.main(verbosity=2)
