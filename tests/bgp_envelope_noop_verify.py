"""Independent exact untimed WEN on already qualified BCE, no performance claim."""
import argparse, hashlib, json, os, re, shlex
from pathlib import Path
import bgp_chunk_envelope_verify as original
A=original.A
B=original.B
C=original.C
D=original.D
HOOKS=original.HOOKS
FIXTURES=original.FIXTURES
WEN='TRIPLEBIT_EXPERIMENTAL_BGP_ENVELOPE_NOOP_BYPASS'
REFERENCE=json.loads('''{"late-0":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240],"events":[1,2,2,0,9,2]},"late-1":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240],"events":[1,2,2,0,9,2]},"late-2":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240],"events":[1,2,2,0,9,2]},"late-3":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240],"events":[1,2,2,0,9,2]},"disjoint":{"result":0,"old":[2,4097,5,20360],"actual":[2,0,0,0],"events":[1,2,0,1,0,0]},"interior-gap":{"result":0,"old":[2,2049,3,8071],"actual":[2,0,0,0],"events":[1,2,1,1,2,2]},"early":{"result":1024,"old":[2,2049,3,9995],"actual":[2,2048,2,9990],"events":[1,2,2,0,7,1]},"identical":{"result":4096,"old":[2,8192,8,36614],"actual":[2,8192,8,36614],"events":[1,2,2,0,0,0]},"tiny":{"result":4,"old":[2,8,2,16],"actual":[2,8,2,16],"events":[1,2,2,0,0,0]},"limit-negative":{"result":4,"old":[2,8,2,16],"actual":[2,8,2,16],"events":[0,0,0,0,0,0]},"four":{"result":2048,"old":[4,20480,20,102275],"actual":[4,8192,8,40960],"events":[1,4,4,0,12,3]},"interleaved":{"result":0,"old":[2,4096,4,16259],"actual":[2,4096,4,16259],"events":[1,2,2,0,0,0]},"split":{"result":2051,"old":[2,3076,5,12179],"actual":[2,3076,5,12179],"events":[1,2,2,0,0,0]}}''')
NEW={'wen-three':(1024,3,False,0,0),'wen-four':(1024,4,False,0,0),
     'wen-touch':(10,2,False,0,0),'wen-mixed':(2048,3,True,2,1)}
BYPASS={'identical','tiny','interleaved','split','wen-three','wen-four','wen-touch'}
def abi(wen, diag, san, compiler, out):
    rows = json.loads((out/'compile_commands.json').read_text())
    assert len(rows) == 66, len(rows)
    core = scalar_storage = scalar_test = 0
    tests = {}
    root = os.path.realpath(os.getcwd()) + '/'
    for row in rows:
        args = row.get('arguments') or shlex.split(row['command'])
        assert os.path.realpath(row['file']).startswith(root)
        assert Path(args[0]).absolute() == Path(compiler).absolute(), (args[0],compiler)
        if san:
            assert Path(args[0]).name == 'clang++', args[0]
        output = args[args.index('-o')+1]
        is_core = output.startswith('CMakeFiles/triplebit_core.dir/')
        core += is_core
        allowed = {'-D'+B+'=1','-D'+C+'=1'}
        if is_core:
            allowed.add('-D'+A+'=1')
        allowed.add('-D'+D+'=1')
        if wen:
            allowed.add('-D'+WEN+'=1')
        if diag:
            allowed.update('-D'+h+'=1' for h in HOOKS)
        if output.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/'):
            assert row['file'].endswith(('/src/storage/storage.cpp','/tests/swar_decode.cpp'))
            allowed.add('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
            scalar_storage += row['file'].endswith('/src/storage/storage.cpp')
            scalar_test += row['file'].endswith('/tests/swar_decode.cpp')
        actual = [x for x in args if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        assert len(actual) == len(allowed) and set(actual) == allowed, (row['file'], actual, allowed)
        assert ('-fsanitize=address,undefined' in args) == san
        assert ('-fno-omit-frame-pointer' in args) == san
        name = Path(row['file']).name
        if name in FIXTURES:
            tests[name] = tests.get(name,0)+1
    assert core==21 and scalar_storage==scalar_test==1 and tests==dict.fromkeys(FIXTURES,1), (core,scalar_storage,scalar_test,tests)
    print('WEN_ABI_EXACT all66 TUs core21 scalar2 four focused TUs',wen,diag,san)


def links(san,compiler,out):
    log=(out/'build.log').read_text()
    for target in ('triplebit_chunk_envelope_test','triplebit_physical_basic_root_test','triplebit_physical_ordered_pair_test','triplebit_aggregate_producer_test'):
        raw=(out/(target+'.link.txt')).read_text().strip()
        args=shlex.split(raw)
        assert args and Path(args[0]).absolute()==Path(compiler).absolute()
        assert ('-fsanitize=address,undefined' in args)==san
        assert raw in log, target

def envelope(data,wen,diag):
    pat=re.compile(r'BCE (\S+) result (\d+) old (\d+) (\d+) (\d+) (\d+) actual (\d+) (\d+) (\d+) (\d+)(?: events (\d+) (\d+) (\d+) (\d+) (\d+) (\d+))?')
    rows={}; witness={}
    for line in data.splitlines():
        m=pat.fullmatch(line)
        if m:
            label=m[1]
            assert label in REFERENCE or label in NEW
            assert label not in rows
            n,oo,orows,oc,ob,no,nrows,nc,nb=map(int,m.groups()[1:10])
            events=m.groups()[10:];assert (events[0] is not None)==diag
            ev=list(map(int,events)) if diag else None
            old=[oo,orows,oc,ob];actual=[no,nrows,nc,nb]
            if label in REFERENCE:
                ref=REFERENCE[label]
                assert n==ref['result'] and old==ref['old'] and actual==ref['actual'],(label,n,old,actual)
                expected=ref['events'].copy()
            else:
                result,inputs,trims,excludes,seeks=NEW[label]
                assert n==result and oo==no==inputs
                assert (all(0<a<b for a,b in zip(actual[1:],old[1:])) if trims else actual==old)
                expected=[1,inputs,inputs,0,excludes,seeks]
            if wen and label in BYPASS:expected[2]=0
            if diag:assert ev==expected,(label,ev,expected)
            rows[label]={'result':n,'old':old,'actual':actual,'events':ev}
        elif line.startswith('WEN '):
            m=re.fullmatch(r'WEN (\S+) skipped ([01])',line);assert m and m[1] not in witness
            witness[m[1]]=int(m[2])
    assert set(rows)==set(REFERENCE)|set(NEW)
    assert witness==({n:int(n in BYPASS) for n in rows} if wen and diag else {}),witness
    for marker in ('BCE both-overflow exact 1050625','BCE cancellation and negative scopes exact',
                   'BCE generation and disk fallback exact','BGP chunk envelope exact qualification passed (no latency assertion)'):
        assert data.count(marker)==1,marker
    return {'bce':rows,'witness':witness}

def statuses(out):
    for stage in ('build','ctest'):
        assert (out/(stage+'-pipestatus.txt')).read_text()=='0\n0\n',stage

def main():
    p=argparse.ArgumentParser()
    p.add_argument('phase',choices=['abi','receipt'])
    for name in ('wen','diag','san'):
        p.add_argument('--'+name,type=int,choices=[0,1],required=True)
    p.add_argument('--compiler',required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--expected-sha256',required=True)
    a=p.parse_args()
    raw=original.EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.expected_sha256
    e=json.loads(raw);assert e['source_oracle_sha256']=='ea98b5aa24ea84dbabdc23845703eefb944dcd6d59d58b8759d8ce4804248d1c'
    if a.san:assert a.wen and a.diag
    if a.phase=='abi':abi(bool(a.wen),bool(a.diag),bool(a.san),a.compiler,a.out)
    else:
        statuses(a.out)
        links(bool(a.san),a.compiler,a.out)
        found=original.extract(a.out,e)
        result=original.prior(found,e,bool(a.diag))
        result.update(envelope(found['bgp_chunk_envelope_exact'],bool(a.wen),bool(a.diag)))
        result.update({'wen':bool(a.wen),'diag':bool(a.diag),'san':bool(a.san),'no_timing':True})
        (a.out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
        print('WEN_FOCUSED_EXACT 4 names A22 B35 C13 cap4 BCE17 exact witness receipts')
if __name__=='__main__':main()
