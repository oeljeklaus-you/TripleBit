"""Focused safety/rejection tests for the built-in synthetic executor.

No database, HTTP listener or recorded write. The termination test uses only
one deliberately owned inert Python child process, not a live external service.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from threading import Lock
import time
import unittest
import psutil
from unittest.mock import patch

from pilot_input_smoke import Failure, Guard, NATIVE_SHA, binary_bytes, copy_fixture, host_profile, report_file
from pilot_input import Invalid, preflight
from pilot_input_fixture import create_fixture


class SmokeSafety(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="tb-smoke-guard-")
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve(strict=True)

    def test_wrong_artifact_and_host_before_process_or_network(self):
        bogus=self.root/"fake";bogus.write_bytes(b"not a database")
        with patch("subprocess.Popen",side_effect=AssertionError("must not start a child")),              patch("socket.socket",side_effect=AssertionError("must not open socket")):
            with self.assertRaises(Failure):binary_bytes(bogus,hashlib.sha256(bogus.read_bytes()).hexdigest())
            with self.assertRaises(Invalid):binary_bytes(bogus,NATIVE_SHA)
            with patch("platform.system",return_value="Windows"):
                with self.assertRaises(Failure):host_profile(self.root)
            with patch("platform.system",return_value="Linux"),patch("platform.machine",return_value="aarch64"):
                with self.assertRaises(Failure):host_profile(self.root)

    def test_copy_exact_and_tamper_refusal_before_spawn(self):
        source=self.root/"source";source.mkdir(mode=0o700)
        doc=create_fixture(source,extra_bag=True)
        with patch("subprocess.Popen",side_effect=AssertionError("must not spawn")),              patch("socket.socket",side_effect=AssertionError("must not network")):
            dest=self.root/"dest";copy_fixture(source,dest,doc)
            self.assertEqual(preflight(source/"pilot.json"),preflight(dest/"pilot.json"))
            # Raw materialized bytes changed without changing manifest.
            q=source/"query.rq";raw=q.read_bytes();q.write_bytes(raw+b" ")
            with self.assertRaises(Invalid):copy_fixture(source,self.root/"refused",doc)
            self.assertFalse((self.root/"refused").exists())
            q.write_bytes(raw)
            # A changed self-consistent manifest is still not the in-memory
            # generated fixture. It may pass the offline validator, not runner.
            altered=copy.deepcopy(doc);altered["metadata"]["owner_reference"]="changed"
            (source/"pilot.json").write_text(json.dumps(altered))
            self.assertEqual(preflight(source/"pilot.json")["status"],"preflight_valid_only")
            with self.assertRaises(Failure):copy_fixture(source,self.root/"refused2",doc)
            self.assertFalse((self.root/"refused2").exists())

    def test_report_exclusive_owner_only(self):
        from pilot_input_smoke import private_scratch
        self.assertEqual(private_scratch(self.root),self.root)
        self.root.chmod(0o755)
        try:
            with self.assertRaises(Failure):private_scratch(self.root)
            with self.assertRaises(Failure):
                with report_file(self.root,self.root/"unsafe-report.jsonl"):pass
        finally:self.root.chmod(0o700)
        with self.assertRaises(Failure):private_scratch(self.root/".."/self.root.name)
        report=self.root/"report.jsonl"
        with report_file(self.root,report) as stream:stream.write("synthetic\n")
        self.assertEqual(report.stat().st_mode&0o777,0o600)
        with self.assertRaises(FileExistsError):
            with report_file(self.root,report):pass
        link=self.root/"alias";link.symlink_to(report)
        with self.assertRaises(FileExistsError):
            with report_file(self.root,link):pass
        with self.assertRaises(Failure):
            with report_file(self.root,self.root.parent/"outside-report"):pass

    @unittest.skipUnless(os.name=="posix","private process group test is POSIX only")
    def test_forced_cleanup_of_owned_inert_process(self):
        proc=subprocess.Popen([sys.executable,"-c",
            "import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);print('ready',flush=True);time.sleep(60)"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,start_new_session=True)
        # A bounded ready check prevents a test hang if a spawn succeeded
        # but interpreter startup failed. No other process is signalled.
        import selectors
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout,selectors.EVENT_READ)
                self.assertTrue(selector.select(5))
                self.assertEqual(proc.stdout.readline(),b"ready\n")
            guard=Guard.__new__(Guard);guard.lock=Lock();guard.members={proc.pid:set()};guard.identities={proc.pid:psutil.Process(proc.pid).create_time()}
            begun=time.monotonic()
            guard.terminate(proc)
            self.assertEqual(proc.poll(),-signal.SIGKILL)
            self.assertLess(time.monotonic()-begun,8)
            self.assertTrue(proc.stdin.closed)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=3)
            if not proc.stdin.closed:proc.stdin.close()
            proc.stdout.close()

    @unittest.skipUnless(sys.platform.startswith("linux"),"Linux private session membership")
    def test_cleanup_unobserved_orphan_of_owned_session(self):
        # Leader starts a deliberately inert child which inherits its private
        # session, prints the PID, then exits before any monitor can observe.
        script = ("import subprocess,sys; "
                  "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'],"
                  "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); "
                  "print(p.pid,flush=True)")
        proc=subprocess.Popen([sys.executable,"-c",script],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,start_new_session=True)
        child=None
        guard=Guard.__new__(Guard);guard.lock=Lock();guard.members={proc.pid:set()}
        guard.identities={proc.pid:psutil.Process(proc.pid).create_time()}
        try:
            out,_=proc.communicate(timeout=5)
            self.assertEqual(proc.returncode,0)
            child=psutil.Process(int(out.strip()))
            self.assertEqual(os.getsid(child.pid),proc.pid)
            guard.terminate(proc)
            self.assertTrue(not child.is_running() or child.status()==psutil.STATUS_ZOMBIE)
        finally:
            if child is not None and child.is_running() and child.status()!=psutil.STATUS_ZOMBIE:
                if os.getsid(child.pid)==proc.pid:child.kill()
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=3)


if __name__=="__main__":unittest.main()
