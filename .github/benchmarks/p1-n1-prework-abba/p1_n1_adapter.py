"""Fixed actual N1 pair; no arbitrary mode/input; verified same-job G/EOF admission."""
import pathlib
import recovery_guard as g
import prework_guard as h
import p1_n1_admission as c
import p1_n1_provenance as v
import p1_n1_receipts as receipt
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,mode,workspace,plan_sha,approval_sha,observed):
        w,_=c.root_paths(workspace);g.need(mode in ('off','on'),'exact pair mode')
        self.workspace=w;self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed=observed
        self.pins=v.pins();self.mode=mode;self.directory=w/'p1-n1-artifacts'
        self.binary=self.directory/mode/'p1_n1';a=self.pins['artifacts'][mode]
        self.binary_sha=a['binary_sha256'];self.binary_size=a['binary_size'];self.argv=[str(self.binary)]
        self.allocator='single-arena';self.artifact_roots=(self.directory,);self.scope=c.SCOPE
    def verify_ordinary_ci(self):
        g.need(v.pins()==self.pins,'same actual reviewed provider pin')
        return v.verify_source()
    def verify_runtime_approval(self):
        return c.validate_runtime_approval(self.workspace,self.plan_sha,self.approval_sha,self.observed)
    def verify_provenance(self):
        g.need(h.require_base_guard() is None and self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True,'exact source guard and actual same-job approval')
        return v.verify_bundle(self.directory)
    verify_receipts=staticmethod(receipt.verify_receipts)
    @staticmethod
    def diagnose_failure(stdout,stderr):
        if stdout==receipt.READY and stderr in (b'HOLD BUSY\n',b'HOLD STALE\n',b'HOLD OOM\n',b'HOLD EXCEPTION\n',b'HOLD UNKNOWN\n'):
            return {'type':stderr.decode().strip().split()[1],'exact_work':False}
        return None
