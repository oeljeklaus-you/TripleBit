"""Fixed resident-only executable adapter, no generic argv or admitted filesystem work."""
import pathlib
import recovery_guard as g
import combo_trace_prework_guard as h
import combo_resident_provider as p
import combo_resident_admission as c
import combo_kernel_exit_observer as oracle
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed_sha,provider_sha,index):
        g.need(mode in c.SEQUENCE and type(index) is int and 0<=index<4,'exact arm')
        self.workspace=pathlib.Path(workspace);self.mode=mode;self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha;self.provider_sha=provider_sha;self.index=index
        self.plan=c.plan(workspace,plan_sha);self.bundle=c.JOBS[c.benign.ci_context()['job']]
        self.directory=self.workspace/'physical-combo-artifacts';self.binary=self.directory/p.name(self.bundle,mode);v=p.binary_pin(self.bundle,mode,self.plan)
        self.binary_sha=v['sha256'];self.binary_size=v['size'];self.argv=[str(self.binary),str(self.bundle),self.mode];self.allocator='single-arena';self.scope=oracle.scope(self.bundle);self.artifact_roots=self.expected_artifact_roots()
    def expected_artifact_roots(self):
        w=self.workspace
        return tuple(w/n for n in ('physical-combo-artifacts','physical-combo-input','physical-combo-provider','resident-batch-proof','prework-benign-input','prework-probe-proof','prework-probe-run1',*[f'resident-arm-{j}' for j in range(self.index)]))
    def verify_ordinary_ci(self):
        c.provider_proof(self.workspace,self.provider_sha,self.plan);return True
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed_sha,self.provider_sha)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True and p.validate_pair(self.workspace,self.plan,self.bundle) is True,'exact actual gate and pair')
        return True
    def verify_receipts(self,stdout,stderr):
        root=self.workspace/f'resident-arm-{self.index}'
        g.need(root.resolve(strict=True)==root and not root.is_symlink() and not list(root.iterdir()),'resident child creates no files or directories')
        return oracle.exact_receipt(stdout,stderr,self.mode,self.bundle)
