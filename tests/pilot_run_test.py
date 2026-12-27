"""Offline safety/contract tests; real synthetic fixture requires explicit separate execution."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from pilot_input import Invalid
from pilot_input_fixture import create_fixture, write_ref
from pilot_run import Failure, Pilot, reviewed_bundle, artifact_bytes, strict_data

SOURCE='a'*40
BINARY='b'*64

def runner_fixture(root,artifact=None,host=None):
    """Independent 3-graph, 3-epoch fixture; backup retains insert, excludes delete."""
    doc=create_fixture(root,artifact=artifact or {'source_revision':SOURCE,'native_sha256':BINARY,'distribution':'source'},host=host,extra_bag=True)
    for epoch in doc['epochs']:
        for read in epoch['reads']:read['concurrency']=1
    doc['execution']['request_max_count']=32
    doc['execution']['response_max_bytes']=65536
    doc['targets']['private_disk_max_mib']=64
    doc['targets']['wall_max_ms']=120000
    # Restore cut after the insert and independently verify a later delete.
    write=write_ref(root,'delete.ru','DELETE DATA { GRAPH <urn:g> { <urn:new> <urn:q> "2"^^<http://www.w3.org/2001/XMLSchema#integer> . } }')
    no=write_ref(root,'ask-no.json','{"head":{},"boolean":false}')
    doc['epochs'].append({'id':'delete','write':{'id':'write-two','form':'DELETE','request':write,'expected_inserted':0,'expected_deleted':1},
        'state':copy.deepcopy(doc['epochs'][0]['state']),'reads':[{'id':'ask-delete','form':'ASK','query':doc['epochs'][1]['reads'][0]['query'],
        'oracle':{'file':no,'mode':'boolean','rows':None},'warmups':0,'repetitions':1,'concurrency':1}]})
    doc['recovery']={'backup_after_epoch':'after','restore_after_epoch':'delete'}
    (root/'pilot.json').write_text(json.dumps(doc));return doc


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


class RunnerSafety(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve(strict=True);self.source=self.root/'source';self.source.mkdir(mode=0o700)
        self.doc=runner_fixture(self.source);self.manifest=self.source/'pilot.json'
    def bundle(self,name='copy',pin=None,source=SOURCE,binary=BINARY):
        return reviewed_bundle(self.manifest,pin or digest(self.manifest),source,binary,self.root/name)
    def rewrite(self):self.manifest.write_text(json.dumps(self.doc))
    def test_offline_import_without_psutil_and_execution_dependency_gate(self):
        # Load fresh modules while the dependency is explicitly unavailable;
        # no process/network is needed to import or validate a reviewed bundle.
        def load(name,path):
            spec=importlib.util.spec_from_file_location(name,path)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            return module
        with patch.dict(sys.modules,{'psutil':None}),patch('subprocess.Popen',side_effect=AssertionError('no child')),patch('socket.socket',side_effect=AssertionError('no socket')):
            smoke=load('isolated_pilot_smoke',ROOT/'tests/pilot_input_smoke.py')
            with patch.dict(sys.modules,{'pilot_input_smoke':smoke}):
                runner=load('isolated_pilot_runner',ROOT/'tools/pilot_run.py')
                copied,summary=runner.reviewed_bundle(self.manifest,digest(self.manifest),SOURCE,BINARY,self.root/'no-psutil')
                self.assertEqual(copied,self.doc);self.assertEqual(summary['planned_writes'],2)
                with self.assertRaisesRegex(smoke.Failure,'psutil required'):smoke.host_profile(self.root)
                with self.assertRaisesRegex(smoke.Failure,'psutil required'):smoke.Guard(self.root,None,None,0)

    def test_reviewed_copy_and_invalid_pins_are_pre_dispatch(self):
        with patch('subprocess.Popen',side_effect=AssertionError('no child')),patch('socket.socket',side_effect=AssertionError('no socket')):
            copied,summary=self.bundle();self.assertEqual(copied,self.doc);self.assertEqual(summary['planned_writes'],2)
            with self.assertRaises((Failure,Invalid)):self.bundle('wrong-manifest',pin='0'*64)
            with self.assertRaises(Failure):self.bundle('wrong-source',source='0'*40)
            with self.assertRaises(Failure):self.bundle('wrong-binary',binary='0'*64)
            bogus=self.root/'bad';bogus.write_bytes(b'not artifact')
            with self.assertRaises(Invalid):artifact_bytes(bogus,BINARY)
            body=self.source/'query.rq';body.write_bytes(body.read_bytes()+b' ')
            with self.assertRaises(Invalid):self.bundle('tamper')
            self.assertFalse((self.root/'tamper').exists())
    def test_sanitized_rejected_before_reference_read(self):
        self.doc['metadata']['classification']='sanitized';self.rewrite()
        with patch('pilot_run.validate',side_effect=AssertionError('must not enter reference validation')):
            with self.assertRaises(Failure):self.bundle('sanitized')
    def test_path_and_scope_adversaries(self):
        self.doc['initial']['graphs'][0]['file']['path']='../escape';self.rewrite()
        with self.assertRaises(Invalid):self.bundle('traversal')
        with self.assertRaises((Failure,Invalid)):
            strict_data(b'INSERT DATA { GRAPH <urn:outside> { <urn:s> <urn:p> <urn:o> . } }','INSERT',{None,'urn:g'})
        for body in (b'INSERT DATA { <urn:s> <urn:p> <urn:o> . }; DROP ALL',b'INSERT DATA { <urn:s> <urn:p> ?o . }',b'INSERT DATA { <urn:s> <urn:p> <urn:o> }',b'INSERT DATA { GRAPH <urn:g> { GRAPH <urn:g> { <urn:s> <urn:p> <urn:o> . } } }'):
            with self.assertRaises((Failure,Invalid)):strict_data(body,'INSERT',{None,'urn:g'})
        strict_data(b'INSERT DATA { GRAPH <urn:g> { <urn:s> <urn:p> "x"@en . } <urn:x> <urn:p> <urn:y> . }','INSERT',{None,'urn:g'})
    def test_symlink_rejected_and_over_budget(self):
        q=self.source/'query.rq';raw=q.read_bytes();q.unlink();outside=self.root/'other';outside.write_bytes(raw);q.symlink_to(outside)
        with self.assertRaises(Invalid):self.bundle('symlink')
        q.unlink();q.write_bytes(raw);self.doc['execution']['request_max_count']=1000;self.rewrite()
        with self.assertRaises(Failure):self.bundle('budget')
    def test_unknown_write_stops_without_replay_and_wrong_read_fails(self):
        pilot=Pilot.__new__(Pilot);pilot.g=Mock();pilot.bundle=self.source;pilot.doc=self.doc;pilot.receipts={};pilot.writes=[]
        pilot.request=Mock(side_effect=OSError('transport'))
        with self.assertRaises(OSError):pilot.write(0,self.doc['epochs'][1]['write'],'1-1')
        self.assertEqual(pilot.request.call_count,1);self.assertEqual(pilot.receipts,{})
        self.assertEqual(pilot.g.record.call_args.args[0],'write_outcome_not_qualified')
        pilot.request=Mock(return_value=(200,Mock(get_content_type=lambda:'application/sparql-results+json'),b'{"head":{},"boolean":false}',1))
        with self.assertRaises(Failure):pilot.read(0,self.doc['epochs'][1]['reads'][0])
        self.assertEqual(pilot.request.call_count,1)


if __name__=='__main__':unittest.main()
