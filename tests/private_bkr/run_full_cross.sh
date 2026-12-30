#!/bin/bash
set -euo pipefail
umask 077
test "$RUNNER_OS" = Linux
test "$MODE" = combo
test ! -e build-off
cmake -S . -B build-off -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON -DBUILD_SHARED_LIBS=OFF -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DCMAKE_CXX_FLAGS= -DCMAKE_EXE_LINKER_FLAGS= -DCMAKE_CXX_COMPILER=c++
cp build-off/compile_commands.json evidence/cross-off-compile_commands.json
python3 - <<'PYABI'
import json,shlex
from pathlib import Path
entries=json.loads(Path('evidence/cross-off-compile_commands.json').read_text())
assert entries
for e in entries:
 args=e.get('arguments') or shlex.split(e['command'])
 assert not any(a.startswith(('-DTRIPLEBIT_PRIVATE_MEMORY_','-UTRIPLEBIT_PRIVATE_MEMORY_')) for a in args),(e['file'],args)
 assert '-fsanitize=address,undefined' not in args
PYABI
cmake --build build-off --parallel 2 --target triplebit_frozen_dictionary_test
   D="$PWD/evidence/cross";mkdir "$D"
   OFF="$PWD/build-off/triplebit_frozen_dictionary_test";ON="$PWD/build/triplebit_frozen_dictionary_test"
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
