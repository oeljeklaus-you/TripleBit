"""No generic executable entry. Exact independently reviewed group/index only."""
import sys,os,pathlib
import scope
import dsdm_provider as provider
import dsdm_group_controller as controller
import dsdm_actual_binding as binding
import dsdm_adapter as adapter
import dsdm_trace_prework_guard as guard
import dsdm_expiry as expiry
import recovery_guard as g
def main():
    provider.require_frozen_authority()
    if len(sys.argv)!=3 or sys.argv[1] not in ("0","1","2","3") or sys.argv[2] not in ("0","1","2","3"):raise ValueError("fixed group/arm only")
    group,index=int(sys.argv[1]),int(sys.argv[2]);mode=scope.ORDER[index];w=pathlib.Path("/bench")
    ci,source=provider.verify_runtime_context(w)
    g.need(ci["group"]==group,"exact external current group")
    proof=w/"dsdm-batch-proof"
    expected={"batch-attempt.json"}|{f"arm-{i}-approval.json" for i in range(index+1)}|{f"arm-{i}-{k}.json" for i in range(index) for k in ("attempt","expiry")}
    g.need(proof.resolve(strict=True)==proof and set(p.name for p in proof.iterdir())==expected,"exact fresh sequential arm proof")
    approval=controller.read_sealed(proof/f"arm-{index}-approval.json",g.MIB);x=binding.unique(approval)
    psha=g.sha(controller.read_sealed(w/"group-provider.json",g.MIB));bsha=g.sha(controller.read_sealed(w/"group-benign.json",g.MIB))
    spec=adapter.Adapter(mode,group,w,source["source_set_sha256"],g.sha(approval),bsha,psha,index)
    g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True,"exact one current arm admission")
    controller.write_sealed(proof/f"arm-{index}-attempt.json",binding.canonical({"group":group,"index":index,"mode":mode,"approval_sha256":g.sha(approval),"ci_sha256":binding.sha(binding.canonical(ci))}))
    pre={"monotonic_ns":controller.now(),"receipt":expiry.model("arm",controller.utc(),provider.expiry_artifacts())}
    result=guard.run_prework_arm(w,w/f"dsdm-group-{group}-arm-{index}",spec,w/"dsdm-exclusive.lock")
    post={"monotonic_ns":controller.now(),"receipt":expiry.model("finish",controller.utc(),provider.expiry_artifacts())}
    controller.write_sealed(proof/f"arm-{index}-expiry.json",binding.canonical({"group":group,"index":index,"mode":mode,"ci_sha256":binding.sha(binding.canonical(ci)),"approval_sha256":g.sha(approval),"pre":pre,"post":post}))
    g.need(result["final_event"]=="PASS","actual guarded normal return only")
    sys.stdout.buffer.write(binding.canonical(result));sys.stdout.buffer.flush()
if __name__=="__main__":main()
