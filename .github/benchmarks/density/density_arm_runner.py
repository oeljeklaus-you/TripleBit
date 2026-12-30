"""One independent bounded controller, no retries."""
import argparse,sys
import recovery_guard as g
import density_trace_guard as h
import density_admission as c
import density_adapter as a
def main():
    p=argparse.ArgumentParser()
    for n in ('workspace','plan-sha256','approval-sha256','prework-observed-sha256','provider-sha256'):p.add_argument('--'+n,required=True)
    x=p.parse_args();w,proof=c.root_paths(x.workspace)
    spec=a.Adapter(w,x.plan_sha256,x.approval_sha256,x.prework_observed_sha256,x.provider_sha256)
    g.need(spec.verify_runtime_approval() is True and spec.verify_ordinary_ci() is True and {q.name for q in proof.iterdir()}=={'approval.json'},'exact one fresh reviewed controller')
    raw=g.canon({'kind':'density-one-arm-attempt-v1','class':spec.bundle,'approval_sha256':x.approval_sha256,'provider_sha256':x.provider_sha256,'ci':c.benign.ci_context()})+b'\n'
    g.write_new(proof/'attempt-once.json',raw);g.need(g.read_regular(proof/'attempt-once.json',4096)==raw,'exact consumed one attempt')
    ret=h.run_prework_arm(w,w/'density-arm',spec,w/'density-exclusive.lock')
    g.need(ret['final_event']=='PASS','exact actual positive bounded controller')
    sys.stdout.buffer.write(g.canon(ret)+b'\n');sys.stdout.buffer.flush()
if __name__=='__main__':main()
