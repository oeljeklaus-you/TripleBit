"""Fixed actual PFR pair; no arbitrary mode/input; verified same-job G/EOF admission."""
import pathlib
import recovery_guard as g
import prework_guard as h
import pfr_admission as c
import pfr_provenance as v
import pfr_receipts as receipt
import pfr_group as groups
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed):
        w,_=c.root_paths(workspace);g.need(mode in ('off','on'),'exact pair mode')
        self.workspace=w;self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed=observed
        self.pins=v.pins();self.mode=mode;self.directory=w/'pfr-artifacts'
        self.binary=self.directory/mode/'pfr_counter';a=self.pins['artifacts'][mode]
        self.binary_sha=a['binary_sha256'];self.binary_size=a['binary_size'];self.group=groups.group_from_ci(c.benign.ci_context());self.argv=[str(self.binary),groups.selector(self.group)]
        self.allocator='single-arena';self.artifact_roots=(self.directory,);self.scope=groups.scope(self.group)
    def verify_ordinary_ci(self):
        g.need(v.pins()==self.pins,'same actual reviewed provider pin')
        return v.verify_source()
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True,'exact source guard and actual same-job approval')
        return v.verify_bundle(self.directory)
    def verify_receipts(self,stdout,stderr):
        return receipt.verify_receipts(stdout,stderr,self.mode,self.group)
    @staticmethod
    def diagnose_failure(stdout,stderr):
        # No failure output yields typed success or a partial ratio.
        return None
