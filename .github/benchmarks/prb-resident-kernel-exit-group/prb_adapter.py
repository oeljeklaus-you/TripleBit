"""Exact fixed resident-role adapter. No generic executable or argument input."""
import pathlib
import recovery_guard as g
import prb_trace_prework_guard as h
import prb_provider as p
import prb_admission as c
import prb_scope as scope
import prb_observe as oracle
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha,provider_sha):
        self.workspace=pathlib.Path(workspace);selected=p.selection(self.workspace);g.need(mode in selected['sequence'],'exact group mode')
        self.mode=mode;self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha;self.provider_sha=provider_sha
        m,work,feature=scope.ROLES[mode];self.directory=self.workspace/'prb-artifacts';self.binary=self.directory/(m+'-binary')
        v=p.pins()['stacks'][selected['stack']]['binaries'][m]
        self.binary_sha=v['sha256'];self.binary_size=v['size'];self.argv=[str(self.binary),work];self.allocator='single-arena';self.artifact_roots=(self.directory,);self.scope=scope.SCOPE
    def verify_ordinary_ci(self):
        return p.verify_provider(c.provider_proof(self.workspace,self.provider_sha)) is True
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed_sha,self.provider_sha)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True and p.validate_pair(self.directory,p.selection(self.workspace)['stack']) is True,'exact pair and same-job admission before and after')
        return True
    def verify_receipts(self,stdout,stderr):
        return oracle.verify_receipts(stdout,stderr,self.mode)
