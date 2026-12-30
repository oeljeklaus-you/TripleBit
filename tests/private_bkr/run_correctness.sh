#!/bin/bash
set -euo pipefail
umask 077
mkdir -p evidence
build_one(){
  local mode="$1"; local flags='' typ=Release compiler=c++ linker=''
  case "$mode" in
    off) ;;
    on) flags='-DTRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE=1' ;;
    b1) flags='-DTRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE=1 -DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1 -DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1' ;;
    sanitize) flags='-DTRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE=1 -DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1 -DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer'; typ=Debug; compiler=clang++; linker='-fsanitize=address,undefined' ;;
    *) exit 1 ;;
  esac
  local build="build-$mode" evidence="evidence/$mode"
  test ! -e "$build" && test ! -e "$evidence"; mkdir "$evidence"
  cmake -S . -B "$build" -DCMAKE_BUILD_TYPE="$typ" -DBUILD_TESTING=ON -DBUILD_SHARED_LIBS=OFF -DCMAKE_EXPORT_COMPILE_COMMANDS=ON "-DCMAKE_CXX_FLAGS=$flags" "-DCMAKE_EXE_LINKER_FLAGS=$linker" "-DCMAKE_CXX_COMPILER=$compiler"
  cp "$build/compile_commands.json" "$evidence/compile_commands.json"
  python3 - "$mode" "$evidence" <<'PY'
import json,shlex,sys,pathlib
mode,dir_=sys.argv[1:];p=pathlib.Path(dir_)
entries=json.loads((p/'compile_commands.json').read_text())
flags={'TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE':mode!='off',
       'TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY':mode in ('b1','sanitize'),
       'TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION':mode in ('b1','sanitize'),
       'TRIPLEBIT_PRIVATE_MEMORY_SHARED_BUCKETS':False,
       'TRIPLEBIT_PRIVATE_MEMORY_C1_BLOCK_PAYLOADS':False,
       'TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA':False}
assert entries
scalar=frozen=0
for e in entries:
 args=e.get('arguments') or shlex.split(e['command'])
 for name,active in flags.items():
  defs=[x for x in args if x=='-D'+name or x.startswith('-D'+name+'=') or x=='-U'+name]
  assert defs==(['-D'+name+'=1'] if active else []),(e['file'],name,defs)
 assert ('-fsanitize=address,undefined' in args)==(mode=='sanitize')
 if e['file'].endswith('/src/storage/storage.cpp') and '-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1' in args:scalar+=1
 if e['file'].endswith('/tests/frozen_dictionary.cpp'):frozen+=1
assert scalar==1 and frozen==1
(p/'abi.json').write_text(json.dumps(dict(mode=mode,entries=len(entries),flags=flags,scalar=scalar,frozen=frozen),sort_keys=True)+'\n')
PY
  cmake --build "$build" --parallel 2 --target triplebit_frozen_dictionary_test triplebit_swar_decode_test triplebit_swar_decode_scalar_test
  ctest --test-dir "$build" --no-tests=error --output-on-failure --output-junit "$PWD/$evidence/ctest.junit.xml" --parallel 1 -R '^(frozen_dictionary_generations|swar_decode_default|swar_decode_scalar)$' | tee "$evidence/ctest.txt"
  cp "$build/Testing/Temporary/LastTest.log" "$evidence/last-test.log"
  python3 - "$mode" "$evidence" <<'PY'
import json,re,sys,pathlib,xml.etree.ElementTree as ET
mode,p=sys.argv[1:];p=pathlib.Path(p)
names={'frozen_dictionary_generations','swar_decode_default','swar_decode_scalar'}
cases=list(ET.parse(p/'ctest.junit.xml').getroot().iter('testcase'))
assert len(cases)==len(names) and {c.attrib['name'] for c in cases}==names
assert all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases)
def stdout(name):return ''.join(x.text or '' for c in cases if c.attrib['name']==name for x in c.iter('system-out'))
r=re.findall(r'^bkr_blocks=(\d+) bkr_relative_blocks=(\d+) bkr_stream_bytes=(\d+) bkr_legacy_bytes=(\d+) bkr_restart_bytes=(\d+)$',stdout('frozen_dictionary_generations'),re.M)
if mode=='off':assert r==[]
else:
 assert len(r)==1
 blocks,relative,stream,legacy,restarts=map(int,r[0]);assert blocks==20 and relative==2 and legacy>=stream+2048 and restarts>0
for name in names-{'frozen_dictionary_generations'}:
 assert re.search(r'^PASS (?:default-word|portable-scalar|forced-scalar) cases=106368 accepted=\d+ rejected=\d+ SO=2051 OS=2051$',stdout(name),re.M)
(p/'result.json').write_text(json.dumps(dict(mode=mode,tests=sorted(names),witness=r,scope='logical encoded bytes and correctness only'),sort_keys=True)+'\n')
PY
}
case "$MODE" in
 cross)
   build_one off; build_one on
   D="$PWD/evidence/cross";mkdir "$D"
   OFF="$PWD/build-off/triplebit_frozen_dictionary_test";ON="$PWD/build-on/triplebit_frozen_dictionary_test"
   "$OFF" --bkr-cross save "$D/off.tb" | tee "$D/off-save.txt"
   "$ON" --bkr-cross save "$D/on.tb" | tee "$D/on-save.txt"
   "$ON" --bkr-cross check "$D/off.tb" | tee "$D/on-check-off.txt"
   "$OFF" --bkr-cross check "$D/on.tb" | tee "$D/off-check-on.txt"
   python3 -B tests/private_bkr/verify_cross.py "$D/off.tb" "$D/on.tb" "$D/corrupt-block.tb" "$D/corrupt-crc.tb" | tee "$D/raw-proof.json"
   for corruption in corrupt-block corrupt-crc; do
     "$OFF" --bkr-cross reject "$D/$corruption.tb" | tee "$D/off-reject-$corruption.txt"
     "$ON" --bkr-cross reject "$D/$corruption.tb" | tee "$D/on-reject-$corruption.txt"
   done
   python3 - "$D" <<'PY'
import pathlib,re,sys,json
p=pathlib.Path(sys.argv[1])
ex={'off-save.txt':'off save','on-save.txt':'on save','on-check-off.txt':'on check','off-check-on.txt':'off check',**{f'{mode}-reject-{kind}.txt':mode+' reject' for mode in ('off','on') for kind in ('corrupt-block','corrupt-crc')}}
for file,tag in ex.items():
 s=(p/file).read_text();assert re.findall(r'^BKR_CROSS (\w+ \w+) rows=10024 PASS$',s,re.M)==[tag]
r=re.findall(r'^BKR_CROSS_RELATIVE blocks=(\d+) stream=(\d+) legacy=(\d+)$',(p/'on-save.txt').read_text(),re.M)
assert len(r)==1;blocks,stream,legacy=map(int,r[0]);assert blocks==2 and legacy>=stream+2048
x=json.loads((p/'raw-proof.json').read_text());assert x['normalized_equal'] is True and x['corruptions_rejected']==2
print('BKR_CROSS_COMPLETE two independent build modes, exact legacy raw + checksums, both cross opens and four corruption rejections')
PY
   ;;
 b1|sanitize) build_one "$MODE" ;;
 *) exit 1 ;;
esac
