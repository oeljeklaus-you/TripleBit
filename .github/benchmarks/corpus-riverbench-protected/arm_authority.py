"""SOURCE HOLD. Pure coordinate model only; no operational read."""
import re,pathlib
import recovery_guard as g
import expiry_chain as expiry
import historical_external_review as external
import river_reference_binding as transport
import corpus_provider as provider
COORD="fixed-arm-coordinate.json"
import river_timed_static_identity as identity
from timed_batch_receipt import ORDER
def need(x,m):
    if not x:raise ValueError(m)
def shape(v):return type(v) is str and re.fullmatch(r'[0-9a-f]{64}',v) is not None
def coordinate(ci,source,provider,transport,reference,context,intent,index):
    need(type(ci) is dict and set(ci)=={'run_id','run_attempt','head_sha','job'} and ci['run_attempt']=='1' and ci['job']=='corpus-riverbench-protected-correctness' and type(ci['run_id']) is str and re.fullmatch(r'[1-9][0-9]{0,19}',ci['run_id']) and type(ci['head_sha']) is str and re.fullmatch(r'[0-9a-f]{40}',ci['head_sha']),'exact prospective CI scope')
    need(all(shape(v) for v in (source,provider,transport,reference,context,intent)),'exact source/provider/transport/reference/context digests')
    need(type(index) is int and 0<=index<len(ORDER),'exact fixed ABBA index')
    role=ORDER[index];p=identity.pins((pathlib.Path(__file__).resolve().parent/'RIVER-TIMED-STATIC-PINS.json').read_bytes())
    k=p['roles'][role.removeprefix('riverbench-')]
    return {'kind':'riverbench-historical-timed-coordinate-v1','ci':ci,'index':index,'role':role,'wire_mode':0,'source_commit':k['commit'],'compile_head':p['head'],'compile_tree':p['tree'],'artifact_id':p['artifact'],'artifact_sha256':p['zip']['sha256'],'binary_sha256':k['binary']['sha256'],'binary_bytes':k['binary']['bytes'],'source_set_sha256':source,'provider_sha256':provider,'transport_receipt_sha256':transport,'typed_reference_sha256':reference,'runtime_source_sha256':context,'batch_intent_sha256':intent}
def verify(x,ci,source,provider_digest,transport_digest,reference_digest,context_digest,intent_digest,index):
    context=external.require_authenticated_review()
    need(ci==context["record"]["ci"] and source==context["runtime"]["source_set_sha256"] and context_digest==context["sha256"],"observed exact source and CI")
    expected=coordinate(ci,source,provider_digest,transport_digest,reference_digest,context_digest,intent_digest,index)
    need(type(x) is dict and x==expected,"exact fixed River timed ABBA coordinate")
    return expected
def read(w,ci,source,provider_digest,transport_digest):
    root=pathlib.Path(w)
    context=external.require_authenticated_review()
    tb=expiry.read_immutable(root/"real-transport"/"transport-receipt.json",g.MIB,transport_digest)
    receipt=g.unique_json(tb)
    need(tb==transport.canonical(receipt),"exact canonical transport")
    transport.validate_host_transport(receipt,ci)
    provider.verify_owner_receipt(expiry.read_immutable(root/"real-transport"/"opaque-owner.json",g.MIB),receipt,ci)
    raw=expiry.read_immutable(root/COORD,g.MIB);x=g.unique_json(raw)
    need(raw==expiry.canonical(x),"canonical immutable coordinate")
    intent=expiry.read_immutable(root/"batch-intent.json",g.MIB)
    need(type(x) is dict and type(x.get('index')) is int and 0<=x['index']<len(ORDER),'exact arm-local fixed index')
    return verify(x,ci,source,provider_digest,transport_digest,receipt["reference_sha256"],context["sha256"],g.sha(intent),x['index'])
