"""Pure exact MDNP focused receipt validator; no compile/native/ref authority."""
CAP=65536
CASE=(
("missing_subject",0,0,"eligible"),("missing_object",0,0,"eligible"),
("missing_predicate",0,0,"eligible"),("all_missing",0,0,"eligible"),
("predicate_only_as_subject",0,0,"eligible"),("predicate_only_as_object",0,0,"eligible"),
("known_absent_pair_existing_bucket",0,0,"clone"),("unknown_subject_invalid_literal",0,0,"clone"),
("unknown_object_nonascii_iri",0,0,"clone"),("proof_mismatch",0,0,"mismatch"),
("changed_known_delete",1,0,"clone"),("changed_literal_delete",1,0,"clone"),
("empty_bucket_changed_delete",1,0,"clone"),("retained_dictionary_emptied_bucket",0,0,"eligible"),
("set_missing_two",0,0,"clone"),("set_mixed",1,0,"clone"),
("multi_delete_unknown_then_known",1,0,"clone"),("multi_nonzero_net_zero",1,1,"clone"),
("duplicate_insert",0,0,"clone"),("novel_insert",0,1,"clone"),("blank_insert",0,1,"clone"),
("unsupported_where",0,0,"reject"),("malformed_input",0,0,"reject"),
("original_workspace_budget",0,0,"reject"),("pre_cancel",0,0,"reject"),
("proof_cancel_seam",0,0,"proof_cancel"),
("dense_missing_subject",0,0,"eligible"),("sparse_missing_object",0,0,"eligible"))
def need(x,why):
    if not x:raise ValueError(why)
def expected(role):
    need(type(role) is int and role in (0,1),"exact boolean-free role")
    out=[]
    for i,(name,d,a,kind) in enumerate(CASE,1):
        fast=int(role==1 and kind=="eligible")
        proof=int(role==1 and kind in ("eligible","mismatch","proof_cancel"))
        reject=int(kind=="reject" or role==1 and kind=="proof_cancel")
        clone=int(not fast and not reject)
        out.append(f"MDNP_CASE {i} {name} fast={fast} clone={clone} proof={proof} deleted={d} inserted={a} rejected={reject}\n")
    return ("".join(out)+f"MDNP_TERMINAL {len(CASE)}\n").encode("ascii")
def verify(raw,stderr,role):
    need(type(raw) is type(stderr) is bytes and 0<len(raw)<=CAP and stderr==b"","exact bounded no-error focused stdout")
    need(raw==expected(role),"exact complete fixed case/route/count and terminal receipt")
    return {"role":role,"cases":len(CASE),"focused_only":True,"performance_claim":False}
if __name__=="__main__":
    raise SystemExit(78) # HARD: no native/compiler/ref authority
