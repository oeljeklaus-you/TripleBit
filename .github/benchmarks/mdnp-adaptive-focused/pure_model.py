"""Exact pure receipt/case closure, no engine execution."""
from collections import Counter
def model(receiver):
    names=[x['case'] for x in receiver.CASES]
    assert len(names)==len(set(names))==62
    assert sum(n.endswith('_0') or n.endswith('_1') for n in names)>=40
    assert len(receiver.expected(0))==len(receiver.expected(1))==3459
    assert receiver.receive(receiver.expected(0),0)['cases']==receiver.receive(receiver.expected(1),1)['cases']==62
    duplicate_rejected=0
    for bag in [[('p','o0'),('p','o1')],[('s0','p'),('s1','p')]]:
        assert Counter(bag)==Counter(reversed(bag))
        for row in bag:
            mutated=bag+[row]
            assert set(mutated)==set(bag) and Counter(mutated)!=Counter(bag)
            duplicate_rejected+=1
    return {'cases':62,'duplicate_endpoint_mutants':duplicate_rejected,'role_receipts':2}
