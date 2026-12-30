"""Validation provenance only; exact corrected parent and current-main ancestry."""
import hashlib,json,os,subprocess
from pathlib import Path
def git(*a):return subprocess.check_output(['git',*a]).decode().strip()
PARENT='2e412d17f80ed1fee37475978d4b50105700744c'
FAILED='6314149202db2cc62988618718dea5cc379558d5'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BRANCH='refs/heads/validation/dpc-deferred-predicate-clone-full-linux-20261231'
CHANGED=['.github/benchmarks/dpc-full/source.py','.github/benchmarks/dpc-full/verify.py','.github/workflows/ci.yml','.github/workflows/dpc-full-linux.yml','.github/workflows/dpc-old-off-objects.yml']
PINS={'.github/benchmarks/dpc-focused/verify.py': '4557fc63a9e4a7bd0a7ced1801aef66e9671d470', 'CMakeLists.txt': 'dd426c48d06ac3552b97db0c647c935385010b81', 'include/triplebit.hpp': '9356be6b7a1e97e1f7d1a83572253cb3c1820241', 'src/cli/main.cpp': 'c06acf7c48b83ca1e266696190e04259ab6a95dd', 'src/rdf/rdf_value.cpp': 'ac1b433bdd6ad177218cdc162ea92965baf5cdf9', 'src/sparql/sparql_update.cpp': '26be0f97d3bad3974512c2dc3974b8e4bed7036d', 'src/sparql/syntax.cpp': '66fe7b41a5b37af5ab64cdf0400614d85b6a1ab5', 'src/sparql/syntax.hpp': '7d13abf254f94c94fcd13484a94390b337dbf7e9', 'src/storage/dpc_test.hpp': '2442047cf266bdad66f37fa35e654cb828cd54d2', 'src/storage/graph.hpp': '5424cdca79e88fd332d66b87e80202e928169f6a', 'src/storage/memory_generation.hpp': '7d833011c6628cba300053903509950f2e3c89d3', 'src/storage/memory_session.hpp': '737b1a4e8b785c4593fdc9994386dd67ab719414', 'src/storage/snapshot.cpp': '8ba7b96fa71cf597f9a028ceb8da2896ce21d847', 'src/storage/storage.cpp': '0f526840a5da5ca4e931bb7628ab10de19625c6b', 'tests/deferred_predicate_clone.cpp': '297384e7e1fcd70e36a77576255e47dd671292ee', 'tests/frozen_dictionary.cpp': '1f72e860398275eb287d5f201c4d1ca1fbd67fea', 'tests/memory_generation.cpp': 'cde8ba009ba7a8af06bde119245760b52e64f1fd', 'tests/memory_session.cpp': 'a7bc74a8038e2dbeed0a153d824941d3dd03e09f', 'tests/memory_session_protocol.py': 'a77f23ba7a2394e3abc98d82e9f7f8a7a2b34af3', 'tests/swar_decode.cpp': '57b6726dfcbef3f85c703c52741b1d5a494ff893', '.github/workflows/dpc-focused.yml': '11efb1cceb39dffd3724a4f94c820d5b85e33ccd', 'Makefile': '9cb93b692eba07601417ad96d8c69cdb70fa46ba', 'tests/pilot_input_test.py': '83f226cd96d2f37ab74afb79cc35b728e6dae334', 'tests/pilot_run_test.py': 'af82aac74710eecf20deae19145a75e14f527e63', 'tests/p0_managed_maintenance_resources.py': 'b306a59795efdc321614c24dbe6eb333628d3328', 'tests/p0_maintenance_restricted_procfs.py': '99d4b819ca7ed9ffb13f8e395ce466accaff1087', 'tests/managed_recovery.py': 'b0b6e54124f9234e87b50907a631413481cd7124', 'tests/backup_read_takeover.py': '8c40489aa8ad1b878366708c047f1ed83117d6f9', 'src/rdf/UNICODE-LICENSE.txt': '1f96dd24ed629bea36ffe96b01d15d4c280408c8'}
assert os.environ['GITHUB_REF']==BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and git('rev-parse','HEAD')==os.environ['GITHUB_SHA']
assert git('show','-s','--format=%P','HEAD')==PARENT
assert git('rev-parse',PARENT+'^{tree}')=='b795a9f82fd37da2643208d956397a78063abe6b'
assert git('show','-s','--format=%P',PARENT)==FAILED and git('rev-parse',FAILED+'^{tree}')=='1482e38e7911fdea567ee1bef8549755c8db2c54'
assert git('show','-s','--format=%P',FAILED)==BASE and git('rev-parse',BASE+'^{tree}')=='109d22dd74be764bb604a05f738b98ec49ecacb1'
assert not git('status','--porcelain')
assert sorted(git('diff','--name-only','HEAD^','HEAD').splitlines())==CHANGED
subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
for path,sha in PINS.items():
 b=Path(path).read_bytes()
 assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==sha==git('rev-parse','HEAD:'+path)
Path('evidence').mkdir(exist_ok=False)
Path('evidence/source.json').write_text(json.dumps(dict(head=git('rev-parse','HEAD'),tree=git('rev-parse','HEAD^{tree}'),parent=PARENT,failed=FAILED,base=BASE,changed=CHANGED,pins=PINS),sort_keys=True)+'\n')
