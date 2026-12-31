"""Exact fixed resident-role adapter. No generic executable or argument input."""
import pathlib
import recovery_guard as g
import eeie_trace_prework_guard as h
import eeie_provider as p
import eeie_admission as c
import eeie_scope as scope
import eeie_observe as oracle
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha,provider_sha,index):
        self.workspace=pathlib.Path(workspace);selected=p.selection(self.workspace);g.need(type(index) is int and 0<=index<4 and mode==selected['sequence'][index],'exact sequential bundle arm');self.index=index
        self.mode=mode;self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha;self.provider_sha=provider_sha
        m=scope.ROLES[mode];work=selected['group'];self.bundle=int(work);self.directory=self.workspace/'eeie-artifacts';self.binary=self.directory/(m+'-binary')
        v=p.pins()['stacks'][selected['stack']]['binaries'][mode]
        self.binary_sha=v['sha256'];self.binary_size=v['size'];kind,group=scope.workload(self.bundle);self.argv=[str(self.binary),kind,str(group)];self.allocator='single-arena';self.artifact_roots=self.expected_artifact_roots();self.scope=scope.SCOPE
    def expected_artifact_roots(self):
        w=self.workspace
        return tuple(w/n for n in ('eeie-artifacts','eeie-batch-proof','prework-benign-input','prework-probe-proof','prework-probe-run1',*[f'eeie-arm-{j}' for j in range(self.index)]))
    def verify_ordinary_ci(self):
        return p.verify_provider(c.provider_proof(self.workspace,self.provider_sha)) is True
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed_sha,self.provider_sha)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True and p.validate_pair(self.directory,p.selection(self.workspace)['stack']) is True,'exact pair and same-job admission before and after')
        return True
    def verify_receipts(self,stdout,stderr):
        root=self.workspace/f'eeie-arm-{self.index}'
        g.need(root.resolve(strict=True)==root and not root.is_symlink() and not list(root.iterdir()),'resident child creates no files or directories')
        return oracle.verify_receipts(stdout,stderr,self.mode,self.bundle)
