"""Exact fixed private finite-write role adapter, no generic executable or argv."""
import pathlib
import recovery_guard as g
import finite_trace_prework_guard as h
import finite_provider as p
import finite_admission as c
import finite_scope as scope
import finite_observe as oracle
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha,provider_sha):
        self.workspace=pathlib.Path(workspace);selected=p.selection(self.workspace);g.need(mode in selected['sequence'],'exact fixed selected role')
        self.mode=mode;self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha;self.provider_sha=provider_sha
        kind,policy,shape=scope.ROLES[mode];self.directory=self.workspace/'finite-artifacts';self.binary=self.directory/(kind+'-binary')
        v=p.pins()['binaries'][kind];self.binary_sha=v['sha256'];self.binary_size=v['size'];self.argv=[str(self.binary),policy,shape];self.allocator='default';self.artifact_roots=(self.directory,);self.scope=scope.SCOPE
    def verify_ordinary_ci(self):
        return p.verify_provider(c.provider_proof(self.workspace,self.provider_sha)) is True
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed_sha,self.provider_sha)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True and p.validate_pair(self.directory,p.selection(self.workspace)['stack']) is True,'exact prior source, pair and same-job actual default scope')
        return True
    def verify_receipts(self,stdout,stderr):
        return oracle.verify_receipts(stdout,stderr,self.mode)
