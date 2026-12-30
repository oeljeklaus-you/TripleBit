"""Full no-hook WEN correctness evidence on qualified BCE; untimed."""
import argparse,hashlib,json,os,re,shlex,sys
from pathlib import Path
import xml.etree.ElementTree as ET
import bgp_chunk_envelope_verify as base
import bgp_envelope_noop_verify as focused

MAX_FLAGS=('TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION')
SCOPED=base.NAMES|{'engine','checked_cursor_interior','exact_pair_replay','eager_factorized_star','frozen_dictionary_generations','memory_session_generations','memory_generation_owner','swar_decode_default','swar_decode_scalar'}
BCE_ACTUAL=json.loads(r'''{"late-0":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"late-1":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"late-2":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"late-3":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"disjoint":{"result":0,"old":[2,4097,5,20360],"actual":[2,0,0,0]},"interior-gap":{"result":0,"old":[2,2049,3,8071],"actual":[2,0,0,0]},"early":{"result":1024,"old":[2,2049,3,9995],"actual":[2,2048,2,9990]},"identical":{"result":4096,"old":[2,8192,8,36614],"actual":[2,8192,8,36614]},"tiny":{"result":4,"old":[2,8,2,16],"actual":[2,8,2,16]},"limit-negative":{"result":4,"old":[2,8,2,16],"actual":[2,8,2,16]},"four":{"result":2048,"old":[4,20480,20,102275],"actual":[4,8192,8,40960]},"interleaved":{"result":0,"old":[2,4096,4,16259],"actual":[2,4096,4,16259]},"split":{"result":2051,"old":[2,3076,5,12179],"actual":[2,3076,5,12179]},"wen-three":{"result":1024,"old":[3,3072,3,11913],"actual":[3,3072,3,11913]},"wen-four":{"result":1024,"old":[4,4096,4,15884],"actual":[4,4096,4,15884]},"wen-touch":{"result":10,"old":[2,1030,3,3995],"actual":[2,1030,3,3995]},"wen-mixed":{"result":2048,"old":[3,8192,8,34691],"actual":[3,6144,6,26624]}}''')
FOCUSED_HEAD='28d44e0e09e5238be24b7d15028dd2464df0d0bf'
ORACLE_SHA='c8c09d81d1c92732aff0876edb3e45001252b8275b5e3c627db97cc06a538e95'

def abi(a):
    rows=json.loads((a.out/'compile_commands.json').read_text());assert len(rows)==66 and len({r['output'] for r in rows})==66
    core=ss=st=0; fixtures={}
    root=os.path.realpath(os.getcwd())+'/'
    for row in rows:
        argv=row.get('arguments') or shlex.split(row['command'])
        assert Path(argv[0]).absolute()==Path(a.compiler).absolute()
        if a.san:assert Path(argv[0]).name=='clang++'
        assert os.path.realpath(row['file']).startswith(root)
        output=argv[argv.index('-o')+1];assert output==row['output']
        is_core=output.startswith('CMakeFiles/triplebit_core.dir/');core+=is_core
        allowed={'-D'+base.B+'=1','-D'+base.C+'=1'}
        if is_core:allowed.add('-D'+base.A+'=1')
        allowed.add('-D'+base.D+'=1')
        if a.wen:allowed.add('-D'+focused.WEN+'=1')
        if a.max_stack:allowed.update('-D'+name+'=1' for name in MAX_FLAGS)
        if output.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/'):
            assert row['file'].endswith(('/src/storage/storage.cpp','/tests/swar_decode.cpp'))
            allowed.add('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
            ss+=row['file'].endswith('/src/storage/storage.cpp');st+=row['file'].endswith('/tests/swar_decode.cpp')
        actual=[x for x in argv if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        assert len(actual)==len(allowed) and set(actual)==allowed,(row['file'],actual,allowed)
        assert ('-fsanitize=address,undefined' in argv)==bool(a.san)
        assert ('-fno-omit-frame-pointer' in argv)==bool(a.san)
        name=Path(row['file']).name
        if name in base.FIXTURES:fixtures[name]=fixtures.get(name,0)+1
    assert core==21 and ss==st==1 and fixtures==dict.fromkeys(base.FIXTURES,1)
    print('WEN_FULL_ABI_EXACT 66 core21 scalar2 four fixtures',a.wen,a.max_stack,a.san)

def all_receipts(a,e):
    registry=[t['name'] for t in json.loads((a.out/'ctest-inventory.json').read_text())['tests']]
    assert len(registry)==len(set(registry))==78 and set(registry)==set(e['full_registry'])|{'bgp_chunk_envelope_exact'}
    expected=SCOPED if a.san else set(registry)
    assert len(expected)==(13 if a.san else 78)
    cases=list(ET.parse(a.out/'ctest.junit.xml').getroot().iter('testcase'))
    assert len(cases)==len(expected) and {c.attrib['name'] for c in cases}==expected
    assert all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases)
    log=(a.out/'last-test.log').read_text()
    header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
    headers=list(header.finditer(log));assert len(headers)==len(expected)
    found={}
    for i,h in enumerate(headers):
        index,total,name=h.groups()
        assert name in expected and name not in found and int(index)==registry.index(name)+1 and int(total)==78 and (i==0 or int(index)>int(headers[i-1][1]))
        section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
        start='Output:\n'+'-'*58+'\n';assert section.count(start)==1
        body=section.split(start,1)[1]
        end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
        matches=list(end.finditer(body));assert len(matches)==1
        found[name]=body[:matches[0].start()]
    assert set(found)==expected
    prior=base.prior(found,e,False)
    focused.statuses(a.out)
    bce=focused.envelope(found['bgp_chunk_envelope_exact'],bool(a.wen),False)['bce']
    for name,v in bce.items():
        r=BCE_ACTUAL[name]
        assert v['result']==r['result'] and v['old']==r['old'] and v['actual']==r['actual'] and v['events'] is None,(name,v,r)
    prior.update(bce=bce,registry=registry,names=sorted(expected),max_stack=bool(a.max_stack),san=bool(a.san),bce_enabled=True,wen_enabled=bool(a.wen),no_timing=True)
    (a.out/'result.json').write_text(json.dumps(prior,sort_keys=True)+'\n')
    print('WEN_FULL_RECEIPTS_EXACT',len(expected),'A22 B35 C13 BCE17 cap4')

def links(a):
    assert (a.out/'build-pipestatus.txt').read_text()=='0\n0\n'
    raw=(a.out/'build.log').read_text().splitlines()
    records={}
    targets=('triplebit_physical_ordered_pair_test','triplebit_physical_basic_root_test','triplebit_aggregate_producer_test','triplebit_chunk_envelope_test')
    if a.san:
        targets+=('triplebit_tests','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_frozen_dictionary_test','triplebit_memory_session_test','triplebit_memory_generation_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test')
    assert len(targets)==(13 if a.san else 4)
    for target in targets:
        path=a.out/('link-'+target+'.txt');argv=shlex.split(path.read_text())
        assert argv[0]==a.compiler and argv[argv.index('-o')+1]==target
        if a.san:assert Path(argv[0]).name=='clang++' and '-fsanitize=address,undefined' in argv
        allowed={'-D'+base.B+'=1','-D'+base.C+'=1'}
        allowed.add('-D'+base.D+'=1')
        if a.wen:allowed.add('-D'+focused.WEN+'=1')
        if a.max_stack:allowed.update('-D'+n+'=1' for n in MAX_FLAGS)
        definitions=[x for x in argv if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        assert len(definitions)==len(allowed) and set(definitions)==allowed,(target,definitions)
        # Make verbose logs print the actual link command, not just target success.
        matches=[]
        for line in raw:
            if not line.lstrip().startswith(a.compiler+' '):continue
            command=shlex.split(line.strip())
            if '-o' in command and command[command.index('-o')+1]==target:matches.append(command)
        assert matches==[argv],(target,matches,argv)
        records[target]=argv
    (a.out/'actual-links.json').write_text(json.dumps(records,sort_keys=True)+'\n')
    print('WEN_FULL_ACTUAL_LINKS_EXACT',len(records),'actual C++ driver commands')

def stock(a):
    assert (a.out/'stock-pipestatus.txt').read_text()=='0\n0\n'
    lines=(a.out/'stock-sanitizer.log').read_text().splitlines()
    expected=['triplebit_frozen_dictionary_test','triplebit_receipt_page_test','triplebit_vacuum_prepare','triplebit_tests','triplebit_recovery_rounds','triplebit_contention --smoke --phases','triplebit_contention --smoke --admission','triplebit_embedded_admission','triplebit_personalized_rank_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test','triplebit_memory_generation_test']
    allowed={'-D'+n+'=1' for n in (base.A,base.B,base.C,base.D,focused.WEN)+MAX_FLAGS}
    actual=[];compiles=[];linked=[]
    for line in lines:
        line=re.sub(r'^(?:(?:ASAN|UBSAN)_OPTIONS=\S+ )+','',line)
        if line.startswith('build-stock-sanitize/triplebit'):
            actual.append(line.removeprefix('build-stock-sanitize/'))
        elif line.startswith(a.compiler+' '):
            argv=shlex.split(line);assert argv[0]==a.compiler
            definitions=[x for x in argv if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
            wanted=set(allowed)
            if '-c' in argv:
                if argv[argv.index('-o')+1].endswith(('/storage_scalar.o','/swar_decode_scalar.o')):
                    wanted.add('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
                assert len(definitions)==len(wanted) and set(definitions)==wanted
                assert '-fsanitize=address,undefined' in argv and '-fno-omit-frame-pointer' in argv
                compiles.append(argv[argv.index('-o')+1])
            elif '-o' in argv:
                assert '-fsanitize=address,undefined' in argv
                assert len(definitions)==len(allowed) and set(definitions)==allowed
                linked.append(argv[argv.index('-o')+1])
    assert actual==expected and len(compiles)==len(set(compiles))==36 and len(linked)==len(set(linked))==14,(actual,len(compiles),len(linked))
    (a.out/'stock-proof.json').write_text(json.dumps(dict(commands=actual,compile_outputs=compiles,link_outputs=linked),sort_keys=True)+'\n')
    print('WEN_STOCK_SANITIZER_EXACT 15 native commands 36 compile outputs 14 links')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('phase',choices=['abi','receipt','links','stock'])
    p.add_argument('--wen',type=int,choices=[0,1],required=True);p.add_argument('--max-stack',type=int,choices=[0,1],required=True);p.add_argument('--san',type=int,choices=[0,1],required=True)
    p.add_argument('--compiler',required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    raw=base.EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==ORACLE_SHA
    e=json.loads(raw)
    if a.san:assert a.wen and a.max_stack
    if a.phase=='abi':abi(a)
    elif a.phase=='receipt':all_receipts(a,e)
    elif a.phase=='links':links(a)
    else:assert a.san;stock(a)
if __name__=='__main__':main()
