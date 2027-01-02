"""Fixed old/new ON diagnostic adapter; exact external first-ref and same-job gates before physical action."""
import pathlib
import recovery_guard as g
import dsdm_provider as p
import scope
import dsdm_observation as receipt
import dsdm_admission as admission
import dsdm_actual_binding as binding
import dsdm_group_controller as controller
import observe_prework_probe as observer
import benign_probe as benign
class Adapter:
    prework_protocol="b1-main-entry-grant-eof-v1"
    def __init__(self,mode,group,workspace,plan_sha,approval_sha,observed_sha,provider_sha,index):
        self.workspace=pathlib.Path(workspace)
        g.need(type(index) is int and 0<=index<4 and mode==scope.ORDER[index] and type(group) is int and group==0,"exact fixed group and four arm sequence")
        self.index=index;self.mode=mode;self.bundle=group;self.scope=scope.SCOPE
        self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha;self.provider_sha=provider_sha
        self.directory=self.workspace/"dsdm-artifacts";self.binary=self.directory/(mode+"-binary")
        v=p.frozen_role_pins()[mode]["elf"];self.binary_sha=v["sha256"];self.binary_size=v["bytes"]
        self.argv=[str(self.binary),scope.group_argv(group)];self.allocator="single-arena";self.artifact_roots=self.expected_artifact_roots()
    def expected_artifact_roots(self):
        w=self.workspace
        return tuple(w/n for n in ("dsdm-artifacts","dsdm-batch-proof","dsdm-provider-proof","prework-benign-input","prework-probe-proof","prework-probe-run1",*[f"dsdm-group-{self.bundle}-arm-{j}" for j in range(self.index)]))
    def verify_ordinary_ci(self):
        ci,source=p.verify_runtime_context(self.workspace)
        g.need(ci["group"]==self.bundle and source["source_set_sha256"]==self.plan_sha,"exact current source and provider context")
        return True
    def verify_runtime_approval(self):
        ci,source=p.verify_runtime_context(self.workspace)
        path=self.workspace/"dsdm-batch-proof"/f"arm-{self.index}-approval.json"
        raw=controller.read_sealed(path,g.MIB)
        g.need(g.sha(raw)==self.approval_sha,"exact consumed one-arm approval")
        x=binding.unique(raw)
        g.need(admission.validate_approval_shape(x,p.role_pins())["shape_only"] is True and x["ci"]==binding.sha(binding.canonical(ci)) and x["group"]==self.bundle and x["index"]==self.index and x["mode"]==self.mode and x["plan_sha256"]==self.plan_sha and x["source_set_sha256"]==source["source_set_sha256"] and x["provider_sha256"]==self.provider_sha and x["same_job_benign_sha256"]==self.observed_sha,"exact source and current group/arm one-attempt approval")
        return True
    def verify_provenance(self):
        g.need(self.verify_ordinary_ci() is True and self.verify_runtime_approval() is True,"exact current source, provider, and arm approval")
        raw=controller.read_sealed(self.workspace/"group-provider.json",g.MIB)
        b=controller.read_sealed(self.workspace/"group-benign.json",g.MIB)
        g.need(g.sha(raw)==self.provider_sha and g.sha(b)==self.observed_sha,"exact current same-job provider and benign proof")
        proof=binding.unique(b)
        normal=controller.read_sealed(self.workspace/"prework-observer-normal-return.json",g.MIB)
        g.need(controller.benign_raw_digest(controller.sealed_benign_members())==proof["raw_members_sha256"] and observer.verify_observed_prework_probe(self.workspace,controller.LAUNCHER_SHA,controller.OBSERVER_SHA,benign.ci_context(),g.sha(normal))==binding.unique(normal),"actual unchanged benign observation")
        p.validate_pair_directory(self.directory)
        return True
    def verify_receipts(self,stdout,stderr):
        w=self.workspace/f"dsdm-group-{self.bundle}-arm-{self.index}"
        g.need(w.resolve(strict=True)==w and not w.is_symlink() and not list(w.iterdir()),"exact child no file writes")
        return receipt.exact_receipt(stdout,stderr,self.mode,self.bundle)
