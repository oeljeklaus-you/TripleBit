"""Immutable fictional data/independent answers shared by unit and smoke tests."""
import copy
import hashlib
import json
from pathlib import Path

FORMAT="triplebit-private-pilot-v1"
DEFAULT='<urn:a> <urn:p> "2"^^<http://www.w3.org/2001/XMLSchema#integer> .\n'
NAMED='<urn:n> <urn:q> "a"@en .\n'
ADDITION='<urn:new> <urn:q> "2"^^<http://www.w3.org/2001/XMLSchema#integer> .\n'

def write_ref(root,name,data):
    p=root/name
    p.parent.mkdir(parents=True,exist_ok=True)
    raw=data.encode() if isinstance(data,str) else data
    p.write_bytes(raw)
    return {"path":name,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}

def create_fixture(root,*,artifact=None,host=None,extra_bag=False):
    def ref(name, data):return write_ref(root,name,data)
    seed=ref("default.nt",DEFAULT)
    named=ref("named.nt",NAMED)
    initial=ref("initial.nq","".join(sorted((DEFAULT,NAMED[:-3]+" <urn:g> .\n"))))
    final=ref("final.nq","".join(sorted((DEFAULT,NAMED[:-3]+" <urn:g> .\n",ADDITION[:-3]+" <urn:g> .\n"))))
    select=ref("query.rq","SELECT ?s ?v { VALUES ?s { <urn:a> <urn:a> <urn:b> } OPTIONAL { ?s <urn:p> ?v } } ORDER BY ?s ?v")
    results=ref("results.srj",json.dumps({"head":{"vars":["s","v"]},"results":{"bindings":[
        {"s":{"type":"uri","value":"urn:a"},"v":{"type":"literal","value":"2","datatype":"http://www.w3.org/2001/XMLSchema#integer"}},
        {"s":{"type":"uri","value":"urn:a"},"v":{"type":"literal","value":"2","datatype":"http://www.w3.org/2001/XMLSchema#integer"}},
        {"s":{"type":"uri","value":"urn:b"}}]}}))
    ask=ref("ask.rq","ASK { GRAPH <urn:g> { <urn:new> <urn:q> ?v } }")
    ask_yes=ref("ask.json",'{"head":{},"boolean":true}')
    update=ref("write.ru","INSERT DATA { GRAPH <urn:g> { "+ADDITION+" } }")
    roster=[{"graph":None,"triples":1},{"graph":"urn:g","triples":1},{"graph":"urn:empty","triples":0}]
    final_roster=copy.deepcopy(roster);final_roster[1]["triples"]=2
    doc={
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
    if artifact is not None:doc["artifact"]=artifact
    if host is not None:doc["host"]=host
    if extra_bag:
        bag=write_ref(root,"bag.rq","SELECT ?s ?v { VALUES ?s { <urn:b> <urn:a> <urn:a> } OPTIONAL { ?s <urn:p> ?v } }")
        doc["epochs"][0]["reads"].append({"id":"bag","form":"SELECT","query":bag,
                "oracle":{"file":results,"mode":"bag","rows":3},"warmups":1,"repetitions":4,"concurrency":2})
    path=root/"pilot.json"
    path.write_text(json.dumps(doc))
    return doc
