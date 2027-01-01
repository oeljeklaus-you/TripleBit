"""Independent finite-state and sequential lexical delete oracle. Pure only."""
from itertools import product
from collections import Counter
from copy import deepcopy
INVALID,ABSENT,KNOWN=-1,0,1
def lookup(k,d):
    if k.startswith("invalid:"):return INVALID
    return KNOWN if k in d else ABSENT
def route(row,d,buckets,shape=True):
    states=[lookup(x,d) for x in row]
    return shape and INVALID not in states and (ABSENT in states or row[1] not in buckets),states
def orig_delete(row,d,buckets,rows):
    # Original read_triples: lookups all terms; only all nonzero creates group.
    # Invalid lexical term is deliberately outside the fast-route domain.
    if not all(x in d for x in row) or row[1] not in buckets:return rows,0
    return rows-{row},int(row in rows)
def model():
    counts=Counter()
    for st in product((INVALID,ABSENT,KNOWN),repeat=3):
        for bucket in (False,True):
            values=tuple(f"invalid:{i}" if k==INVALID else f"x{i}" for i,k in enumerate(st))
            d={x for x,k in zip(values,st) if k==KNOWN}
            bins={values[1]} if bucket else set()
            fast,got=route(values,d,bins)
            assert tuple(got)==st
            original_can_change=(all(k==KNOWN for k in st) and bucket)
            independently_safe=(INVALID not in st and not original_can_change)
            assert fast==independently_safe
            assert not route(values,d,bins,False)[0]
            counts["state_models"]+=1
            counts["admit"]+=fast
            if fast:
                before={values} if original_can_change else {("base","p","o")}
                after,n=orig_delete(values,d,bins,before)
                assert n==0 and after==before
    # Known predicate only as subject or object and dictionary survives bucket erase.
    rows={("a","p","b"),("b","p","a"),("a","emptied","b"),("only_s","marker","a"),("a","marker","only_o")}
    d={x for row in rows for x in row}
    bins={r[1] for r in rows}
    for row in (("a","only_s","b"),("a","only_o","b")):
        assert route(row,d,bins)[0] and orig_delete(row,d,bins,rows)==(rows,0)
    pinned=frozenset(rows)
    r=("a","emptied","b");assert not route(r,d,bins)[0]
    after,n=orig_delete(r,d,bins,rows);assert n==1
    new_bins={v[1] for v in after};assert "emptied" in d and "emptied" not in new_bins
    assert route(r,d,new_bins)[0] and orig_delete(r,d,new_bins,after)==(after,0) and pinned==rows
    # Mixed and net-zero sequence retain nonzero receipts, never fast.
    a=("a","p","b");missing=("unknown","p","b")
    assert not route(missing,d,bins,False)[0]
    after1,n1=orig_delete(missing,d,bins,rows);after2,n2=orig_delete(a,d,bins,after1)
    assert n1==0 and n2==1 and after2==rows-{a}
    after3=after2|{a};assert after3==rows and n2==1
    # Force mismatch and cancellation are no mutation before fallback or throw.
    assert route(missing,d,bins)[0] and orig_delete(missing,d,bins,rows)==(rows,0)
    counts["dictionary_bucket_cases"]=3
    counts["multiop_cases"]=2
    counts["fault_mismatch_cases"]=1
    return dict(counts)
if __name__=="__main__":raise SystemExit(78)
