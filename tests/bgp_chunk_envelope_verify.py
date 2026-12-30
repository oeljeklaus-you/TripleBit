"""Exact untimed evidence check for BCE layered on the qualified architecture union."""
import argparse, hashlib, json, os, re, shlex
from pathlib import Path
import xml.etree.ElementTree as ET

EXPECTED = Path('tests/bgp_chunk_envelope_expected.json')
A = 'TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR'
B = 'TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT'
C = 'TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER'
D = 'TRIPLEBIT_EXPERIMENTAL_BGP_CHUNK_ENVELOPE'
HOOKS = ('TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR','TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT',
         'TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS','TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE')
NAMES = {'physical_ordered_pair_exact','physical_basic_root','aggregate_producer_exact','bgp_chunk_envelope_exact'}
FIXTURES = {'physical_ordered_pair.cpp','physical_basic_root.cpp','aggregate_producer.cpp','chunk_envelope.cpp'}

def abi(bce, diag, san, compiler, out):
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
        if bce:
            allowed.add('-D'+D+'=1')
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
    print('BCE_ABI_EXACT all66 TUs core21 scalar2 four focused TUs',bce,diag,san)

def extract(out,e):
    inventory=[t['name'] for t in json.loads((out/'ctest-inventory.json').read_text())['tests']]
    assert len(inventory)==len(set(inventory))==78 and set(inventory)==set(e['full_registry'])|{'bgp_chunk_envelope_exact'}
    cases=list(ET.parse(out/'ctest.junit.xml').getroot().iter('testcase'))
    assert len(cases)==4 and {c.attrib['name'] for c in cases}==NAMES
    assert all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases)
    log=(out/'last-test.log').read_text()
    header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
    headers=list(header.finditer(log))
    assert len(headers)==len(NAMES)
    found={}
    for i,h in enumerate(headers):
        index,total,name=h.groups()
        assert name in NAMES and name not in found and int(index)==inventory.index(name)+1 and int(total)==len(inventory) and (i==0 or int(index)>int(headers[i-1][1]))
        section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
        start='Output:\n'+'-'*58+'\n'
        assert section.count(start)==1
        body=section.split(start,1)[1]
        end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
        matches=list(end.finditer(body))
        assert len(matches)==1
        found[name]=body[:matches[0].start()]
    assert set(found)==NAMES
    return found

def prior(found,e,diag):
    klass='diag' if diag else 'nohook'
    a=found['physical_ordered_pair_exact']
    assert a.count('PHYS_PAIR_EXACT_DONE 22')==1
    ar={}
    for name,n,h,s,p0,p1 in re.findall(r"PHYS_PAIR (\S+) rows (\d+) hash (\d+)((?: \d+){9}) probe((?: \d+){6}) probe((?: \d+){6})",a):
        assert name not in ar
        ar[name]={'rows':int(n),'hash':int(h),'stages':list(map(int,s.split())),'probe':[list(map(int,p0.split())),list(map(int,p1.split()))]}
    assert ar==e['a_'+klass] and len(ar)==22 and sum(x['rows'] for x in ar.values())==38914
    b=found['physical_basic_root']
    assert b.count('V1B_NATIVE_CORRECTNESS_ONLY PASS')==1 and re.findall(r'V1B_ASK ([01])',b)==['1','0']
    caps=re.findall(r'V1B_CAPACITY cap=(\d+)',b)
    assert len(caps)==1 and int(caps[0])==e['required_v1b_cap']==4, 'HOLD: qualified actual worker-capacity oracle unavailable'
    assert 'contention-unavailable' not in b
    br={}
    for name,r in re.findall(r'V1B_CASE (\S+) ([^\n\r]+)',b):
        assert name not in br
        br[name]=r
    assert br==e['b_'+klass] and len(br)==35 and sum(int(re.search(r'rows=(\d+)',v)[1]) for v in br.values())==31764
    c=found['aggregate_producer_exact']
    assert c.count('aggregate producer exact qualification passed (no latency assertion)')==1
    assert 'saturation unavailable' not in c
    cr=re.findall(r'producer (\d+ intended [^\n\r]+)',c)
    assert cr==e['c_'+klass] and len(cr)==13
    return {'a':ar,'b':br,'c':cr,'cap':int(caps[0])}

def envelope(data,bce,diag):
    specs={'late-0':1024,'late-1':1024,'late-2':1024,'late-3':1024,'disjoint':0,'interior-gap':0,
           'early':1024,'identical':4096,'tiny':4,'limit-negative':4,'four':2048,'interleaved':0,'split':2051}
    rows={}
    for line in data.splitlines():
        m=re.fullmatch(r'BCE (\S+) result (\d+) old (\d+) (\d+) (\d+) (\d+) actual (\d+) (\d+) (\d+) (\d+)(?: events (\d+) (\d+) (\d+) (\d+) (\d+) (\d+))?',line)
        if not m:
            continue
        label=m[1];assert label in specs and label not in rows
        n,oo,orows,oc,ob,no,nrows,nc,nb=map(int,m.groups()[1:10])
        events=m.groups()[10:];assert (events[0] is not None)==diag
        assert n==specs[label] and oo==no==(4 if label=='four' else 2),(label,m.groups())
        if not bce or label=='limit-negative':
            assert (orows,oc,ob)==(nrows,nc,nb),(label,m.groups())
        if bce and label in ('disjoint','interior-gap'):
            assert (nrows,nc,nb)==(0,0,0)
        if bce and label.startswith('late-'):
            assert (nrows,nc)==(2048,2) and nrows<orows and nc<oc and nb<ob
        if diag:
            ev=tuple(map(int,events))
            if not bce or label=='limit-negative':assert ev==(0,0,0,0,0,0)
            elif label.startswith('late-'):assert ev==(1,2,2,0,9,2)
            elif label=='disjoint':assert ev==(1,2,0,1,0,0)
            elif label=='interior-gap':assert ev==(1,2,1,1,2,2)
        rows[label]={'result':n,'old':[oo,orows,oc,ob],'actual':[no,nrows,nc,nb],
                     'events':list(map(int,events)) if diag else None}
    assert set(rows)==set(specs),rows.keys()
    for marker in ('BCE both-overflow exact 1050625','BCE cancellation and negative scopes exact',
                   'BCE generation and disk fallback exact','BGP chunk envelope exact qualification passed (no latency assertion)'):
        assert data.count(marker)==1,marker
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('phase',choices=['abi','receipt'])
    for name in ('bce','diag','san'):
        p.add_argument('--'+name,type=int,choices=[0,1],required=True)
    p.add_argument('--compiler',required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--expected-sha256',required=True)
    a=p.parse_args()
    raw=EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.expected_sha256
    e=json.loads(raw);assert e['source_oracle_sha256']=='ea98b5aa24ea84dbabdc23845703eefb944dcd6d59d58b8759d8ce4804248d1c'
    if a.san:assert a.bce and a.diag
    if a.phase=='abi':
        abi(bool(a.bce),bool(a.diag),bool(a.san),a.compiler,a.out)
    else:
        found=extract(a.out,e)
        verified=prior(found,e,bool(a.diag))
        verified['bce']=envelope(found['bgp_chunk_envelope_exact'],bool(a.bce),bool(a.diag))
        verified['no_timing']=True
        (a.out/'result.json').write_text(json.dumps(verified,sort_keys=True)+'\n')
        print('BCE_FOCUSED_EXACT 4 names A22 B35 C13 cap4 BCE13 canonical receipts')

if __name__=='__main__':main()
