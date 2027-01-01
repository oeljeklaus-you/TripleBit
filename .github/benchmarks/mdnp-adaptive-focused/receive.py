"""Exact fixed diagnostic receipt. Pure receiver only; no product launch."""
import json,sys
ROUTES={
 "ordinary":(0,0,0,0,1,1,0),
 "negative":(1,1,1,0,0,0,0),
 "reuse":(1,1,0,1,0,1,0),
 "none":(0,0,0,0,0,0,0),
 "mismatch_row":(1,1,0,0,1,1,1),
 "mismatch_zero":(1,1,1,0,1,1,1),
 "mismatch_after_clone":(1,1,0,1,1,2,1),
 "callback_cancel":(1,1,0,0,0,0,0)
}
CASES=[{"case":"T01_missing_subject_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T01_missing_subject_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T02_missing_object_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T02_missing_object_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T03_missing_predicate_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T03_missing_predicate_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T04_all_missing_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T04_all_missing_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T05_predicate_only_as_subject_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T05_predicate_only_as_subject_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T06_predicate_only_as_object_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T06_predicate_only_as_object_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T07_emptied_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T07_emptied_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"T08_dense_missing_subject_0","route":"negative","counts":[0,0],"rejected":0},{"case":"T08_dense_missing_subject_1","route":"negative","counts":[0,0],"rejected":0},{"case":"C01_dense_known_absent_0","route":"reuse","counts":[0,0],"rejected":0},{"case":"C01_dense_known_absent_1","route":"reuse","counts":[0,0],"rejected":0},{"case":"C02_dense_changed_0","route":"reuse","counts":[1,0],"rejected":0},{"case":"C02_dense_changed_1","route":"ordinary","counts":[0,1],"rejected":0},{"case":"T09_sparse_missing_object_0","route":"negative","counts":[0,0],"rejected":0},{"case":"T09_sparse_missing_object_1","route":"negative","counts":[0,0],"rejected":0},{"case":"C03_sparse_known_absent_0","route":"reuse","counts":[0,0],"rejected":0},{"case":"C03_sparse_known_absent_1","route":"reuse","counts":[0,0],"rejected":0},{"case":"C04_sparse_changed_0","route":"reuse","counts":[1,0],"rejected":0},{"case":"C04_sparse_changed_1","route":"ordinary","counts":[0,1],"rejected":0},{"case":"C05_known_absent_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C05_known_absent_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C06_literal_fallback_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C06_literal_fallback_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C07_nonascii_fallback_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C07_nonascii_fallback_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C08_small_changed_0","route":"ordinary","counts":[1,0],"rejected":0},{"case":"C08_small_changed_1","route":"ordinary","counts":[0,1],"rejected":0},{"case":"C09_set_missing_two_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C09_set_missing_two_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C10_multi_net_zero_0","route":"ordinary","counts":[1,1],"rejected":0},{"case":"C10_multi_net_zero_1","route":"ordinary","counts":[1,1],"rejected":0},{"case":"C11_duplicate_insert_0","route":"ordinary","counts":[0,0],"rejected":0},{"case":"C11_duplicate_insert_1","route":"ordinary","counts":[0,0],"rejected":0},{"case":"size_dense_4095","route":"ordinary","counts":[0,0],"rejected":0},{"case":"size_dense_4096","route":"negative","counts":[0,0],"rejected":0},{"case":"size_dense_4097","route":"negative","counts":[0,0],"rejected":0},{"case":"size_sparse_4095","route":"ordinary","counts":[0,0],"rejected":0},{"case":"size_sparse_4096","route":"negative","counts":[0,0],"rejected":0},{"case":"size_sparse_4097","route":"negative","counts":[0,0],"rejected":0},{"case":"large_missing_0","route":"negative","counts":[0,0],"rejected":0},{"case":"large_missing_1","route":"negative","counts":[0,0],"rejected":0},{"case":"large_missing_2","route":"negative","counts":[0,0],"rejected":0},{"case":"canonical_escaped_alias","route":"negative","counts":[0,0],"rejected":0},{"case":"large_negative_literal","route":"reuse","counts":[0,0],"rejected":0},{"case":"large_negative_utf8","route":"reuse","counts":[0,0],"rejected":0},{"case":"retire_last_bucket","route":"reuse","counts":[1,0],"rejected":0},{"case":"retained_bucket_missing","route":"negative","counts":[0,0],"rejected":0},{"case":"proof_row_mismatch","route":"mismatch_row","counts":[0,0],"rejected":0},{"case":"proof_zero_callback_model","route":"mismatch_zero","counts":[0,0],"rejected":0},{"case":"proof_extra_callback_after_clone_model","route":"mismatch_after_clone","counts":[1,0],"rejected":0},{"case":"unsupported_where","route":"none","counts":[0,0],"rejected":1},{"case":"malformed_input","route":"none","counts":[0,0],"rejected":1},{"case":"pre_cancel","route":"none","counts":[0,0],"rejected":1},{"case":"callback_cancel","route":"callback_cancel","counts":[0,0],"rejected":1},{"case":"clone_bad_alloc","route":"reuse","counts":[0,0],"rejected":1}]
def expected(mode):
    if type(mode) is not int or mode not in (0,1):raise ValueError("mode")
    rows=[]
    for i,x in enumerate(CASES,1):
        role=x['route'];rejected=x['rejected']
        if not mode:
            if role!='none':role='ordinary'
            if x['case']=='callback_cancel':rejected=0
        values=(*ROUTES[role],*x['counts'],rejected)
        rows.append('AMDNP_CASE '+str(i)+' '+x['case']+' '+' '.join(map(str,values)))
    rows.append('AMDNP_TERMINAL 62')
    return ('\n'.join(rows)+'\n').encode('ascii')
def receive(raw,mode):
    if type(raw) is not bytes or raw!=expected(mode):raise ValueError("exact canonical focused stdout")
    return {'mode':mode,'cases':62,'bytes':len(raw)}
if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ('0','1'):raise SystemExit("pure receiver exact mode")
    result=receive(sys.stdin.buffer.read(65537),int(sys.argv[1]))
    print(json.dumps(result,sort_keys=True,separators=(',',':')))
