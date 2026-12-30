from pathlib import Path
import hashlib,re,subprocess
d=Path.cwd()
base=subprocess.check_output(["git","show","HEAD^:src/query/execution.cpp"]).decode("utf-8")
new=(d/"src/query/execution.cpp").read_text()
def hash_blob(s):
 b=s.encode();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
assert hash_blob(base)=='d76b593df4deebecb5caa67c85e2342be7d588b1'
s=new
header='''#include "basic_root_test.hpp"

#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
#define TB_BASIC_ROOT_EVENT(...) detail::observe_basic_root({__VA_ARGS__})
#else
#define TB_BASIC_ROOT_EVENT(...) (void)0
#endif
'''
assert s.count(header)==1;s=s.replace(header,'')
# Strip diagnostic-only statements; comma expressions restored exactly.
for pattern,original in [
 (r'\(TB_BASIC_ROOT_EVENT\(detail::BasicRootStage::CostedPair\), costed_pair\(storage, patterns\)\)','costed_pair(storage, patterns)'),
 (r'\(TB_BASIC_ROOT_EVENT\(detail::BasicRootStage::MergeKey\), merge_key\(patterns\)\)','merge_key(patterns)'),
 (r'\(TB_BASIC_ROOT_EVENT\(detail::BasicRootStage::ParallelSeedEstimate\), estimate\(storage, seed.values\)\)','estimate(storage, seed.values)')]:
 s,n=re.subn(pattern,original,s);assert n in (1,2)
s,n=re.subn(r'^ +TB_BASIC_ROOT_EVENT\([^;]+\);\n','',s,flags=re.M);assert n==9,n
# Feature conditional selection: inverse exact OFF, retaining other original macros unchanged.
def specialize(src,on):
 lines=src.splitlines(keepends=True);out=[];mode=None
 for line in lines:
  if line=='#ifdef TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT\n':
   assert mode is None;mode=on;continue
  if mode is not None and line=='#else\n':mode=not mode;continue
  if mode is not None and line=='#endif\n':mode=None;continue
  if mode is not False:out.append(line)
 assert mode is None
 return ''.join(out)
off=specialize(s,False)
assert off==base,'inverse OFF must exactly reproduce c488 source'
on=specialize(s,True)
old_body=base.split('    const bool skipped =',1)[1].split('    detail::QueryWorkers reservation',1)[0]
new_body=on.split('    const bool skipped =',1)[1].split('        return {strategy, serial_strategy,',1)[0]
assert old_body==new_body,'planner body byte-identical after hooks removed'
assert on.count('const auto choice = plan_basic_root();')==1
assert on.count('detail::QueryWorkers reservation(explain_only ? 0 : selected_workers);')==1
assert on.count('const auto bound_root = bind_basic_root(choice, reservation);')==1
assert on.count('join.run(output, nullptr, cancellation, 0, pair ? std::optional{pair->first} : std::nullopt);')==1
assert on.count('profile->workers = bound_root.workers;')==1
# Exact non-overlap with V1a's ordered operator and all dispatch kernels.
assert on.split('    planning.finish();\n    if (strategy == Strategy::Empty) return;',1)[1]==base.split('    planning.finish();\n    if (strategy == Strategy::Empty) return;',1)[1]
print('V1B_SOURCE_CONTRACT PASS original OFF exact; shared admission body exact; chosen/bound consumed once; original kernels exact; no native execution')
