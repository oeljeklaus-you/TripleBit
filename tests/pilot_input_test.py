"""Synthetic validator unit tests, no engine/HTTP or workload qualification."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from pilot_input import Invalid, preflight, MAX_QUERY, MAX_MANIFEST, FORMAT

class BundleTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="tb-pilot-preflight-test-")
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve(strict=True) # canonical trusted test fixture; macOS /var may be a symlink
        self.path=self.root/"pilot.json"
        self.default='<urn:a> <urn:p> "2"^^<http://www.w3.org/2001/XMLSchema#integer> .\n'
        self.named='<urn:n> <urn:q> "a"@en .\n'
        self.addition='<urn:new> <urn:q> "2"^^<http://www.w3.org/2001/XMLSchema#integer> .\n'
        def ref(name, data):return self.file(name,data)
        seed=ref("default.nt",self.default)
        named=ref("named.nt",self.named)
        initial=ref("initial.nq","".join(sorted((self.default,self.named[:-3]+" <urn:g> .\n"))))
        final=ref("final.nq","".join(sorted((self.default,self.named[:-3]+" <urn:g> .\n",self.addition[:-3]+" <urn:g> .\n"))))
        select=ref("query.rq","SELECT ?s ?v { VALUES ?s { <urn:a> <urn:a> <urn:b> } OPTIONAL { ?s <urn:p> ?v } } ORDER BY ?s ?v")
        results=ref("results.srj",json.dumps({"head":{"vars":["s","v"]},"results":{"bindings":[
            {"s":{"type":"uri","value":"urn:a"},"v":{"type":"literal","value":"2","datatype":"http://www.w3.org/2001/XMLSchema#integer"}},
            {"s":{"type":"uri","value":"urn:a"},"v":{"type":"literal","value":"2","datatype":"http://www.w3.org/2001/XMLSchema#integer"}},
            {"s":{"type":"uri","value":"urn:b"}}]}}))
        ask=ref("ask.rq","ASK { GRAPH <urn:g> { <urn:new> <urn:q> ?v } }")
        ask_yes=ref("ask.json",'{"head":{},"boolean":true}')
        update=ref("write.ru","INSERT DATA { GRAPH <urn:g> { "+self.addition+" } }")
        roster=[{"graph":None,"triples":1},{"graph":"urn:g","triples":1},{"graph":"urn:empty","triples":0}]
        final_roster=copy.deepcopy(roster);final_roster[1]["triples"]=2
        self.doc={
            "format":FORMAT,
            "metadata":{"classification":"synthetic","owner_reference":"local validator fixture (not approval)",
                        "dataset_description":"fabricated three RDF rows","oracle_provenance":"independent explicit unit fixture","oracle_independent":True},
            "artifact":{"source_revision":"0"*40,"native_sha256":"0"*64,"distribution":"archive"},
            "host":{"os":"linux","architecture":"x86_64","cpu_count":4,"ram_mib":1024,"disk_free_mib":4096,
                    "filesystem":"ext4","sdk":"http"},
            "targets":{"read_p95_max_ms":100,"write_p95_max_ms":1000,"unexpected_error_max_ppm":0,
                       "sampled_rss_max_mib":512,"private_disk_max_mib":1024,"rpo_max_acknowledged_receipts_lost":1,
                       "rpo_max_age_ms":60000,"rto_max_ms":60000,"wall_max_ms":300000},
            "execution":{"workers":2,"queue":1,"graph_memory_mib":8,"response_max_bytes":65536,"request_timeout_ms":10000,
                         "request_max_count":1000},
            "initial":{"graphs":[{"graph":None,"triples":1,"file":seed},{"graph":"urn:g","triples":1,"file":named},
                                 {"graph":"urn:empty","triples":0,"file":None}],"nquads":{"file":initial,"rows":2}},
            "epochs":[
                {"id":"before","write":None,"state":{"graphs":roster,"nquads":{"file":initial,"rows":2}},
                 "reads":[{"id":"ordered","form":"SELECT","query":select,"oracle":{"file":results,"mode":"ordered","rows":3},
                           "warmups":1,"repetitions":4,"concurrency":2}]},
                {"id":"after","write":{"id":"write-one","form":"INSERT","request":update,"expected_inserted":1,"expected_deleted":0},
                 "state":{"graphs":final_roster,"nquads":{"file":final,"rows":3}},
                 "reads":[{"id":"ask-after","form":"ASK","query":ask,"oracle":{"file":ask_yes,"mode":"boolean","rows":None},
                           "warmups":0,"repetitions":2,"concurrency":1}]}
            ],
            "recovery":{"backup_after_epoch":"before","restore_after_epoch":"after"}
        }
        self.save()

    def file(self,name,data):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True)
        raw=data.encode() if isinstance(data,str) else data;p.write_bytes(raw)
        return {"path":name,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}

    def save(self,doc=None):
        self.path.write_text(json.dumps(self.doc if doc is None else doc))

    def bad(self,mutate):
        d=copy.deepcopy(self.doc);mutate(d);self.save(d)
        with self.assertRaises(Invalid):preflight(self.path)

    def test_valid_only_no_side_effects(self):
        before={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with patch("subprocess.Popen",side_effect=AssertionError("no subprocess")), patch("socket.socket",side_effect=AssertionError("no network")):
            result=preflight(self.path)
        self.assertEqual(result["status"],"preflight_valid_only")
        self.assertEqual((result["graph_count"],result["initial_rows"],result["final_rows"],result["planned_requests"]),(3,2,3,8))
        self.assertEqual(before,{str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertNotIn("endpoint",result)
        self.assertEqual(result["manifest_sha256"],hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_fail_closed_schema_targets_and_oracles(self):
        for mutate in [
            lambda d:d.pop("targets"),lambda d:d["targets"].pop("rto_max_ms"),
            lambda d:d["targets"].update(rto_max_ms=True),
            lambda d:d["targets"].update(read_p95_max_ms=0),
            lambda d:d["targets"].update(unexpected_error_max_ppm=1000001),
            lambda d:d["targets"].update(rpo_max_age_ms=-1),
            lambda d:d["targets"].update(sampled_rss_max_mib=999999),
            lambda d:d["targets"].update(unknown=1),
            lambda d:d["host"].update(ram_mib=True),
            lambda d:d["host"].update(os="windows"),
            lambda d:d["host"].update(sdk="cpp"),
            lambda d:d["execution"].update(response_max_bytes=1),
            lambda d:d["execution"].update(request_max_count=1),
            lambda d:d["execution"].update(endpoint="http://127.0.0.1"),
            lambda d:d["artifact"].update(native_sha256="A"*64),
            lambda d:d["metadata"].pop("oracle_provenance"),
            lambda d:d["metadata"].update(oracle_independent=False),
            lambda d:d["metadata"].update(oracle_independent=1),
            lambda d:d["metadata"].pop("oracle_independent"),
            lambda d:d["metadata"].update(classification="production"),
            lambda d:d["metadata"].update(owner_reference=""),
            lambda d:d.update(credentials={"token":"not-allowed"}),
            lambda d:d["epochs"][0]["reads"][0].pop("oracle"),
            lambda d:d["epochs"][0]["reads"][0]["oracle"].update(mode="unknown"),
            lambda d:d["epochs"][1]["reads"][0]["oracle"].update(rows=1),
            lambda d:d["epochs"][0]["reads"][0].update(concurrency=4),
            lambda d:d["epochs"][0]["reads"][0].update(repetitions=True),
            lambda d:d["epochs"][0]["reads"][0].update(form="CONSTRUCT"),
            lambda d:d["epochs"][1]["write"].pop("expected_inserted"),
            lambda d:d["epochs"][1]["write"].update(expected_inserted=2),
            lambda d:d["epochs"][1]["write"].update(expected_deleted=1),
            lambda d:d["epochs"][1].update(id="before"),
            lambda d:d["recovery"].update(backup_after_epoch="after"),
            lambda d:d["recovery"].update(restore_after_epoch="before"),
            lambda d:d["initial"]["graphs"].pop(0),
            lambda d:d["initial"]["graphs"].append(copy.deepcopy(d["initial"]["graphs"][0])),
            lambda d:d["initial"]["graphs"][2].update(file=d["initial"]["graphs"][0]["file"]),
            lambda d:d["epochs"][1]["state"]["graphs"][2].update(graph="urn:wrong"),
            lambda d:d["epochs"][1]["state"]["graphs"][1].update(triples=1),
        ]:
            with self.subTest(mutation=mutate):self.bad(mutate)

    def test_relative_paths_and_links(self):
        for path in ("../default.nt","/etc/passwd","C:/x","//host/x","a//b","x\\y","a/../b","./default.nt","a?x","https://host/x","pilot.json","\x00"):
            self.bad(lambda d,p=path:d["initial"]["graphs"][0]["file"].update(path=p))
        symlink=self.root/"link.nt";symlink.symlink_to(self.root/"default.nt")
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(path="link.nt"))
        directory=self.root/"dirlink";directory.symlink_to(self.root,target_is_directory=True)
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(path="dirlink/default.nt"))
        # Use a real intermediate directory to check accepted descriptor traversal.
        nested=self.file("private/data.nt",self.default)
        d=copy.deepcopy(self.doc);d["initial"]["graphs"][0]["file"]=nested;self.save(d);self.assertEqual(preflight(self.path)["status"],"preflight_valid_only")
        hard=self.root/"hard.nt";os.link(self.root/"default.nt",hard)
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(path="hard.nt"))
        fifo=self.root/"pipe";os.mkfifo(fifo)
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(path="pipe",bytes=0,sha256="0"*64))
        self.save();alias=self.root/"alias.json";alias.symlink_to(self.path)
        with self.assertRaises(Invalid):preflight(alias)
        root_alias=self.root/"bundle-alias";root_alias.symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(Invalid):preflight(root_alias/"pilot.json")
        (self.root/"hard.nt").unlink()
        self.root.chmod(0o755)
        try:
            with self.assertRaises(Invalid):preflight(self.path)
        finally:self.root.chmod(0o700)

    def test_integrity_and_malformed_json(self):
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(bytes=1))
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(sha256="f"*64))
        self.bad(lambda d:d["epochs"][0]["state"]["nquads"]["file"].update(sha256="a"*64))
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(path="not-there.nt"))
        self.save();(self.root/"default.nt").write_bytes(b"x")
        with self.assertRaises(Invalid):preflight(self.path)
        (self.root/"default.nt").write_text(self.default)
        overflow = json.dumps(self.doc).replace('"rto_max_ms": 60000', '"rto_max_ms": 1e309')
        self.assertIn("1e309", overflow)
        self.path.write_text(overflow)
        with self.assertRaises(Invalid):preflight(self.path)
        for malformed in (b'{"format":1,"format":2}',b'{"targets":{"rto_max_ms":1,"rto_max_ms":2}}',b'{"targets":NaN}',b'{"targets":Infinity}',b'\xff',b'{"format":',b'{"large":'+b"9"*5000+b'}',b" "* (MAX_MANIFEST+1)):
            self.path.write_bytes(malformed)
            with self.assertRaises(Invalid):preflight(self.path)

    def test_pinned_read_change_and_manifest_hardlink(self):
        path=self.root/"default.nt";inode=path.stat().st_ino
        real_read=os.read;changed=False
        def race(fd,size):
            nonlocal changed
            result=real_read(fd,size)
            if not changed and os.fstat(fd).st_ino==inode and result:
                changed=True
                with path.open("ab") as mutate:mutate.write(b"x")
            return result
        with patch("pilot_input.os.read",side_effect=race):
            with self.assertRaisesRegex(Invalid,"grew|changed"):preflight(self.path)
        self.assertTrue(changed)
        path.write_text(self.default)
        alias=self.root/"hard-manifest.json";os.link(self.path,alias)
        with self.assertRaises(Invalid):preflight(self.path)
        alias.unlink()
        broken=self.root/"broken.nt";broken.symlink_to(self.root/"absent.nt")
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(path="broken.nt"))

    def test_reference_budgets_and_conflicting_roles(self):
        # Exercise the exact production guard without generating giant files.
        with patch("pilot_input.MAX_TOTAL",1):
            with self.assertRaises(Invalid):preflight(self.path)
        with patch("pilot_input.MAX_FILES",1):
            with self.assertRaises(Invalid):preflight(self.path)
        with patch("pilot_input.MAX_REFERENCES",1):
            with self.assertRaises(Invalid):preflight(self.path)
        self.bad(lambda d:d["epochs"][0]["reads"][0].update(query=d["initial"]["graphs"][0]["file"]))
        self.bad(lambda d:d["epochs"][1]["state"]["nquads"].update(rows=4))
        sparse=self.root/"sparse.nt"
        with sparse.open("wb") as fp:fp.truncate(65*1024*1024)
        self.bad(lambda d:d["initial"]["graphs"][0]["file"].update(path="sparse.nt",bytes=65*1024*1024))
        duplicated=self.file("duplicate.srj",'{"head":{"vars":["s","v"]},"results":{"bindings":[],"bindings":[]}}')
        self.bad(lambda d:d["epochs"][0]["reads"][0]["oracle"].update(file=duplicated))

    def test_query_envelopes_and_oracle_validation(self):
        for q in ["CONSTRUCT {} WHERE {}","SELECT ?s FROM <urn:g> WHERE {?s ?p ?o}","SELECT ?s { SERVICE <urn:remote> {?s ?p ?o} } ORDER BY ?s",
                  "SELECT ?s { ?s ?p ?o }", "SELECT ?s { ?s ?p ?o ", "PREFIX x:<urn:x> SELECT ?s { ?s ?p ?o } ORDER BY ?s"]:
            f=self.file("bad.rq",q);self.bad(lambda d,r=f:d["epochs"][0]["reads"][0].update(query=r))
        for q in ["LOAD <urn:remote>","INSERT DATA { <urn:a> <urn:p> <urn:b> }; DELETE DATA { <urn:a> <urn:p> <urn:b> }",
                  "INSERT DATA { ?s <urn:p> <urn:b> }","INSERT DATA { _:x <urn:p> <urn:b> }","DELETE DATA { <urn:a> <urn:p> <urn:b> }"]:
            f=self.file("bad.ru",q);self.bad(lambda d,r=f:d["epochs"][1]["write"].update(request=r))
        long=self.file("big.rq",b"x"*(MAX_QUERY+1));self.bad(lambda d:d["epochs"][0]["reads"][0].update(query=long))
        for data in [
            {"head":{"vars":["s","s"]},"results":{"bindings":[]}},
            {"head":{"vars":["s"]},"results":{"bindings":[{"s":{"type":"bnode","value":"x"}}]*3}},
            {"head":{"vars":["s"]},"results":{"bindings":[{"other":{"type":"uri","value":"urn:x"}}]*3}},
            {"head":{"vars":["s"]},"results":{"bindings":[{"s":{"type":"literal","value":"x","datatype":"urn:t","xml:lang":"en"}}]*3}},
            {"head":{"vars":["s"]},"results":{"bindings":[{"s":{"type":"uri","value":"relative"}}]*3}},
            {"head":{"vars":["s"]},"results":{"bindings":[]}},
        ]:
            f=self.file("bad.srj",json.dumps(data));self.bad(lambda d,r=f:d["epochs"][0]["reads"][0]["oracle"].update(file=r))
        f=self.file("bad-ask.json",'{"head":{},"boolean":1}')
        self.bad(lambda d:d["epochs"][1]["reads"][0]["oracle"].update(file=f))

    def test_rdf_envelope_and_graph_counts(self):
        for raw in ["_:x <urn:p> <urn:o> .\n","< < < .\n","<urn:s> <urn:p> <urn:o> .",self.default*2,
                    '<urn:x> <urn:q> "abc"@en .\n<urn:a> <urn:q> "d" .\n']:
            f=self.file("bad.nt",raw);self.bad(lambda d,r=f:d["initial"]["graphs"][0].update(file=r))
        f=self.file("wrong.nq","".join(sorted((self.default,self.named[:-3]+" <urn:wrong> .\n"))))
        self.bad(lambda d:d["initial"]["nquads"].update(file=f))

    def test_cli_without_execution(self):
        script=Path(__file__).resolve().parents[1]/"tools/pilot_input.py"
        ok=subprocess.run([sys.executable,script,self.path],capture_output=True,text=True,timeout=10)
        self.assertEqual(ok.returncode,0,ok.stderr);self.assertEqual(json.loads(ok.stdout)["status"],"preflight_valid_only")
        self.save({"format":FORMAT})
        bad=subprocess.run([sys.executable,script,self.path],capture_output=True,text=True,timeout=10)
        self.assertEqual(bad.returncode,1);self.assertFalse(bad.stdout);self.assertIn("preflight rejected",bad.stderr)

if __name__=="__main__":unittest.main()
