"""Exact immutable historical external role coordinate. No wire mode alias."""
import pathlib
import recovery_guard as g
import expiry_chain as expiry
import historical_role_identity as identity
import historical_external_review as external
ORDER=identity.ORDER
BRANCH=identity.BRANCH
JOB=identity.JOB
COORD='fixed-arm-coordinate.json'

def verify(x,ci,source,provider,transport):
    reviewed=external.require_authenticated_review()
    g.need(type(x) is dict and ci==reviewed['record']['ci'] and source==reviewed['runtime']['source_set_sha256'],'exact observed first-ref runtime source context')
    observed={'ci':ci,'index':x['index'],'source_set_sha256':source,'provider_sha256':provider,'transport_receipt_sha256':transport,'batch_intent_sha256':x['batch_intent_sha256'],'previous_arm_normal_sha256':x['previous_arm_normal_sha256'],'runtime_source_sha256':reviewed['sha256']}
    value=identity._coord_binding(identity.canonical(x),observed,identity.ACTUAL_STATIC_PINS,reviewed['runtime'])
    g.need(value==x,'exact historical source-bound role coordinate')
    return value

def read(w,ci,source,provider,transport):
    raw=expiry.read_immutable(pathlib.Path(w)/COORD,g.MIB);x=g.unique_json(raw)
    g.need(raw==expiry.canonical(x),'canonical immutable fixed coordinate')
    return verify(x,ci,source,provider,transport)
