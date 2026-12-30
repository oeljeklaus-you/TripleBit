"""Fixed native class arg, no generic executable or dataset input."""
import pathlib
import recovery_guard as g
import density_trace_guard as h
import density_admission as c
import density_provider as p
import density_kernel_oracle as oracle
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,workspace,plan_sha,approval_sha,observed_sha,provider_sha):
        self.workspace=pathlib.Path(workspace);self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha;self.provider_sha=provider_sha
        self.plan=c.plan(workspace,plan_sha);self.bundle=p.class_id();self.mode='BASE'
        self.binary=self.workspace/'density-artifacts/density-correctness';v=p.binary_pin(self.bundle,self.mode,self.plan)
        self.binary_sha=v['sha256'];self.binary_size=v['size'];self.argv=[str(self.binary),str(self.bundle)]
        self.allocator='single-arena';self.scope=oracle.scope(self.bundle);self.artifact_roots=self.expected_artifact_roots()
    def expected_artifact_roots(self):
        return tuple(self.workspace/n for n in ('density-artifacts','density-input','density-provider','density-arm-proof','prework-benign-input','prework-probe-proof','prework-probe-run1'))
    def verify_ordinary_ci(self):
        c.provider_proof(self.workspace,self.provider_sha);return True
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed_sha,self.provider_sha)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True and p.validate_artifact(self.workspace) is True,'exact actual source, harmless proof and binary')
        return True
    def verify_receipts(self,stdout,stderr):
        root=self.workspace/'density-arm'
        g.need(root.resolve(strict=True)==root and not root.is_symlink() and not list(root.iterdir()),'resident child creates no files or directories')
        return oracle.exact_receipt(stdout,stderr,self.mode,self.bundle)
