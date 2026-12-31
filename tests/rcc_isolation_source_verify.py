"""Source-only RCC isolation byte and policy proof, no product execution."""
import hashlib,json,subprocess,sys
from pathlib import Path

BASE='c488ccf8c06819e51d739878225f368909c0ad56'
PARENT='6d50b95eb66f86421282102e3347d968f5e7e4d2'
BASE_BLOB='d76b593df4deebecb5caa67c85e2342be7d588b1'
PARENT_BLOB='c4e758b0024ab9bd965a78ecae1de4498b919750'
CANDIDATE_BLOB='379f15fd0798bf397d24d8a27e1c82fe8cffed54'
CANDIDATE_SHA='3132edcff51ee0b9d8c26b41f389994adae8ebf47cb662ad86cc2763d2182534'
PATH='src/query/execution.cpp'
BEGIN={b'#ifdef TRIPLEBIT_EXPERIMENTAL_REDUCTION_COUNT_CARRY\n',
       b'#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY\n',
       b'#if defined(TRIPLEBIT_EXPERIMENTAL_REDUCTION_COUNT_CARRY) || defined(TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY)\n'}

def sha(raw):return hashlib.sha256(raw).hexdigest()
def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def project_off(raw):
    active=True;stack=[];out=[]
    for line in raw.splitlines(keepends=True):
        if line in BEGIN:
            stack.append([active,False]);active=False
        elif line==b'#else\n':
            assert stack and not stack[-1][1]
            stack[-1][1]=True;active=stack[-1][0]
        elif line==b'#endif\n':
            assert stack;active=stack.pop()[0]
        else:
            assert not line.lstrip().startswith((b'#if',b'#else',b'#elif',b'#endif'))
            if active:out.append(line)
    assert not stack
    return b''.join(out)

def section(raw,first,last):
    start=raw.index(first);end=raw.index(last,start+len(first))
    return raw[start:end]
def verify(base,parent,candidate):
    assert blob(base)==BASE_BLOB and blob(parent)==PARENT_BLOB
    assert blob(candidate)==CANDIDATE_BLOB and sha(candidate)==CANDIDATE_SHA
    assert project_off(candidate)==base
    spans={
      'choose_pattern':(b'Candidate choose_pattern(',b'bool same_variables'),
      'reduce_domains':(b'bool reduce_domains(',b'using Groups'),
      'run':(b'    template<class Emit, class Guard = std::nullptr_t>\n    bool run(',b'private:\n    struct Frame'),
      'start':(b'    bool start(Frame&',b'    bool next(Frame&'),
      'normalization':(b'    bool missing_constant = false;',b'    std::vector<std::size_t> projection;'),
      'frame_layout':(b'    struct Frame {',b'    // A broad final two-pattern star/chain')}
    proofs={}
    for name,(a,b) in spans.items():
        original=section(base,a,b)
        # The complete original subsection is present exactly once. New carry
        # methods may be appended immediately after it before next old symbol.
        assert candidate.count(original)==1,name
        proofs[name]={'sha256':sha(original),'bytes':len(original),'exact':True}
    assert b'carry_eligible' not in candidate and b'NoReductionCounts' not in candidate
    assert candidate.count(b'choose_pattern_carry(')==2
    assert candidate.count(b'reduce_domains_carry(')==2
    assert candidate.count(b'run_carry(')==2
    assert candidate.count(b'start_carry(')==3
    assert candidate.count(b'join.run_carry(')==1
    assert candidate.count(b'ReductionCounts counts;')==1
    dispatch=section(candidate,b'    if (runtime_strategy != Strategy::MergeJoin) {',b'    std::vector<MergeInput> scans;')
    assert dispatch.startswith(b'    if (runtime_strategy != Strategy::MergeJoin) {\n        if (runtime_strategy == Strategy::SemiJoin) {\n')
    assert b'patterns.size() >= 8 && patterns.size() <= 32' in dispatch
    assert b'std::all_of(patterns.begin(), patterns.end()' in dispatch
    order=[dispatch.index(x) for x in (b'std::all_of(patterns.begin(), patterns.end()',b'ReductionCounts counts;',b'if (!reduce_domains_carry(',b'join.run_carry(',b'if (!reduce_domains(')]
    assert order==sorted(order) and len(set(order))==5
    return {'base_blob':BASE_BLOB,'parent_blob':PARENT_BLOB,'candidate_blob':CANDIDATE_BLOB,
            'candidate_sha256':CANDIDATE_SHA,'off_projection_exact':True,
            'legacy_sections':proofs,'no_common_per_pattern_gate':True,
            'sole_carry_dispatch_after_actual_semijoin':True,'native':False,'timing':False}

def main():
    assert len(sys.argv)==2
    out=Path(sys.argv[1])
    def old(ref):return subprocess.check_output(['git','show',ref+':'+PATH])
    result=verify(old(BASE),old(PARENT),Path(PATH).read_bytes())
    (out/'source-inverse.json').write_text(json.dumps(result,sort_keys=True)+'\n')
if __name__=='__main__':main()
