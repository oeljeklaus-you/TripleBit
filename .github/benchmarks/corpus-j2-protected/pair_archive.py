"""Prospective, pure historical pair selector. Static identity only, never launch."""
import historical_role_identity as identity
ORDER=identity.ORDER
WIRE=identity.WIRE
PINS=identity.ACTUAL_STATIC_PINS
PROOF_SHA=identity.PRIMARY_PROJECTION_SHA
ZIP_SHA=PINS['zip']['sha256']
ZIP_SIZE=PINS['zip']['bytes']
MEMBER_CAP=identity.MEMBER_CAP
TOTAL_CAP=identity.TOTAL_CAP

def verify_pair(raw,proof_raw,second_raw):
    # Exactly the audited external COUNT matched compiler V2 artifact/proof, not old analyzed ON.
    return identity._verify_pair(raw,proof_raw,second_raw,PINS)

def select_fixed_arm(index,raw,proof_raw,second_raw):
    identity.need(type(index) is int and 0<=index<4,'fixed historical ABBA arm only')
    role=ORDER[index]
    fs=verify_pair(raw,proof_raw,second_raw)
    b=fs[identity.ROLE_FOLDER[role]+'/uniprot-count-expanded'];pin=PINS['binaries'][role];s=identity.SOURCE[role]
    identity.need(identity.info(b)==pin,'exact source-bound role ELF from actual compiler artifact')
    return {'index':index,'role':role,'wire_mode':WIRE,'sink_macro_mode':identity.SINK_MODE[role],'source_commit':s['commit'],'source_tree':s['tree'],'binary_sha256':pin['sha256'],'binary_bytes':pin['bytes'],'pair_artifact_id':PINS['artifact_id'],'pair_artifact_sha256':ZIP_SHA,'binary':b,'identity_only':True,'guard_admission':False}
