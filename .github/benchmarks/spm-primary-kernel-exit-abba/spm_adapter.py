"""Fixed audited SPM source/artifact adapter; no generic executable input."""
import pathlib
import recovery_guard as g
import spm_trace_prework_guard as h
import spm_provider as p
import spm_admission as c
import spm_observe as oracle
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha,provider_sha):
        g.need(mode in c.SEQUENCE,'exact mode')
        self.workspace=pathlib.Path(workspace);self.mode=mode;self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha;self.provider_sha=provider_sha
        self.directory=self.workspace/'spm-artifacts';self.binary=self.directory/('spm-primary-select-'+mode.lower());v=p.pins()['modes'][mode]
        self.binary_sha=v['sha256'];self.binary_size=v['size'];self.argv=[str(self.binary),mode.lower()];self.allocator='single-arena';self.artifact_roots=(self.directory,);self.scope=c.SCOPE
    def verify_ordinary_ci(self):
        return p.verify_provider(c.provider_proof(self.workspace,self.provider_sha)) is True
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed_sha,self.provider_sha)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True and p.validate_pair(self.directory) is True,'exact source/pair/actual same-job admission before and after')
        return True
    def verify_receipts(self,stdout,stderr):
        return oracle.verify_receipts(stdout,stderr,self.mode)
