"""Fixed actual new B1 prework pair adapter, ordinary CI success remains mandatory."""
import pathlib,os
import recovery_guard as g
import prework_guard as h
import b1_prework_admission as c
import b1_prework_source as source
import b1_prework_bundle as bundle
import b1_prework_provider as provider
import b1_prework_receipts as receipt
SOURCE=source.SOURCE
PAIR='f184a5f1c2d5687e1698d5999298c5de03a34df9bc27b5fb02b594fce5c3c20a'
PROVIDER_SHA='c5f5307da205dabdba24d78e3a5c19b39bd39675f9c4dbf129013bfe8dc1c433'
SCOPE='B1 existing-ID independent four-graph W0 short512 N4; common frozen dictionary ON, block pair fusion OFF/ON; no same-graph or durable throughput claim'
CODE=pathlib.Path('/bench-code')
def pins():
    p=g.unique_json(g.read_regular(CODE/'b1-provider.json',g.MIB,PROVIDER_SHA))
    g.need(p['pair']==PAIR and p['ordinary_run']==provider.ORDINARY and p['dedicated_run']==provider.DEDICATED and p['ordinary_full_success_required'] is True,'exact actual pair and required ordinary full pass')
    return p
def validate_untimed(p):
    raw=g.read_regular(CODE/'b1-admission.json',g.MIB,p['admission_sha256']);v=g.unique_json(raw)
    lines=[f'ADMISSION lane={i} warm_hits={w} timed_hits={t} final_rows=8192 revision=160' for w,t in ((0,0),(16,128)) for i in range(4)]
    g.need(v=={'kind':'b1-prework-actual-untimed-admission-v1','run':provider.DEDICATED,'job':p['dedicated_jobs']['correctness'],'run_attempt':1,'source':SOURCE,'lines':lines},'exact actual untimed OFF/ON proof, not performance result')
    return True
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha):
        self.workspace=pathlib.Path(workspace).resolve(strict=True);self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha
        self.pins=pins();g.need(mode in ('off','on'),'exact bounded pair mode');self.mode=mode
        self.directory=self.workspace/'b1-artifacts';self.source=self.workspace/'b1-source'
        self.binary=self.directory/mode/bundle.NAME;v=self.pins['artifacts'][mode];self.binary_sha=v['binary'];self.binary_size=v['binary_size'];self.argv=[str(self.binary),'4'];self.allocator='single-arena';self.artifact_roots=(self.directory,self.source);self.scope=SCOPE
    def verify_ordinary_ci(self):
        g.need(pins()==self.pins,'same actual reviewed provider constants')
        raw=g.read_regular(self.source/'provider.json',8*g.MIB);return provider.verify_provider(g.unique_json(raw),self.pins)
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed_sha,SOURCE,PAIR,PROVIDER_SHA)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True,'exact source guard and same-job actual admission')
        g.need({n.name for n in self.source.iterdir()}==set(source.PROOF_SHA)|{'provider.json'},'exact immutable source/provider input inventory')
        inputs=source.validate_source(self.source);build=bundle.validate_build_data(g.unique_json(g.read_regular(CODE/'b1-build-proof.json',g.MIB,self.pins['build_proof_sha256'])),self.pins)
        g.need(validate_untimed(self.pins) is True and bundle.oracle()==bundle.FINAL,'exact untimed control+independent fixture')
        bundle.check_pair(self.directory,inputs,build,self.pins)
        return True
    verify_receipts=staticmethod(receipt.verify_receipts)
    diagnose_failure=staticmethod(receipt.typed_failure)
