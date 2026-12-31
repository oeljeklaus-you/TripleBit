"""Prospective, pure historical pair selector. Static identity only, never launch."""
import historical_role_identity as identity
ORDER=identity.ORDER
WIRE=identity.WIRE
PINS=identity.ACTUAL_STATIC_PINS
PROOF_SHA=None if PINS is None else PINS['independent_raw_proof_sha256']
ZIP_SHA=None if PINS is None else PINS['zip']['sha256']
ZIP_SIZE=None if PINS is None else PINS['zip']['bytes']
MEMBER_CAP=identity.MEMBER_CAP
TOTAL_CAP=identity.TOTAL_CAP

def verify_pair(raw,proof_raw):
    # Exactly the audited external V3 artifact/proof, not old analyzed ON.
    return identity._verify_pair(raw,proof_raw,PINS)

def select_fixed_arm(index,raw,proof_raw):
    identity.need(type(index) is int and 0<=index<4,'fixed historical ABBA arm only')
    role=ORDER[index]
    fs=verify_pair(raw,proof_raw)
    b=fs[role+'/uniprot-version-read'];pin=PINS['binaries'][role];s=identity.SOURCE[role]
    identity.need(identity.info(b)==pin,'exact source-bound role ELF from actual compiler artifact')
    return {'index':index,'role':role,'wire_mode':WIRE,'macro_name':identity.MACRO,'macro_value':identity.MACRO_VALUE[role],'source_commit':s['commit'],'source_tree':s['tree'],'binary_sha256':pin['sha256'],'binary_bytes':pin['bytes'],'pair_artifact_id':PINS['artifact_id'],'pair_artifact_sha256':ZIP_SHA,'binary':b,'identity_only':True,'guard_admission':False}
