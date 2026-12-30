"""Source-only lineage and prior failure receipt for previously NOT_RUN four-reader scope."""
from pathlib import Path
import hashlib,json,subprocess
PARENT='c4393a85b43582dac71113ab41b06d9c020e6310'
PARENT_TREE='dc3d849b3cba418ba5f8dbe065c9723b67b961d8'
ROOT='c488ccf8c06819e51d739878225f368909c0ad56'
ROOT_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
PINS={'.github/workflows/prb-prepared-focused.yml': '69a774972e0db811e4541b8eb863f14a44068486', 'CMakeLists.txt': 'a79f031e86d433916f1ef7f93be2054d64f4ff1d', 'include/triplebit.hpp': '0f6aa65991766192635c8d8091bc13b9d5d554b2', 'src/query/execution.cpp': '68ef40b9c340bcc4347113195e9e69da7f1b13f7', 'tests/prb_focused_verify.py': '0336d089174d7178f714e465f3ca2b01b17f87e9', 'tests/prepared_resident_bgp.cpp': 'a270e288cb885365184600e7acf1e26d915e3057'}
PRIOR={'run': 52821393967, 'head': 'c4393a85b43582dac71113ab41b06d9c020e6310', 'parent': 'c488ccf8c06819e51d739878225f368909c0ad56', 'tree': 'dc3d849b3cba418ba5f8dbe065c9723b67b961d8', 'prior_overall_hold': True, 'prior_raw_proof_sha256': 'e63555693ca92e1a6573f703f4ccf3ab0c9115530c1de0a94d2de5620cf6fa84', 'artifacts': {'max': {'job': 163507766860, 'artifact_id': 18270283381, 'sha256': '00180febf184f2f47c155842a76b437632220db8f9c002eabd8e89283fab6fd9', 'size': 24312, 'conclusion': 'failure', 'serial': 'failed', 'four': 'not_run'}, 'off': {'job': 163507766852, 'artifact_id': 18269817680, 'sha256': '83c8ccc5c46fa25ad0a781b94d2dd72b7a407d5d030aaf8ca40aa0529abb097e', 'size': 22077, 'conclusion': 'failure', 'serial': 'failed', 'four': 'not_run'}, 'oldoff': {'job': 163507766247, 'artifact_id': 18269702820, 'sha256': '1bea3dea226b8476a43e08b101c57fe66e4c5201b8af08dbb74c64a8d222cca4', 'size': 13779, 'conclusion': 'success', 'serial': None, 'four': None}, 'on': {'job': 163507766890, 'artifact_id': 18269592667, 'sha256': 'f227776086751b53df95daaccdca0d67998397a5edd165d7bab2d73690dfb568', 'size': 23426, 'conclusion': 'failure', 'serial': 'failed', 'four': 'not_run'}, 'san': {'job': 163507767127, 'artifact_id': 18269537479, 'sha256': '5d92ba607d0fb0f3922a76ba7af6b37d3dacb7dbba1fea2ebaa7e76e1b00264d', 'size': 24246, 'conclusion': 'success', 'serial': 'passed', 'four': 'passed'}}, 'release_failed_old_tests': ['engine', 'runtime_multibgp_reference'], 'engine_error': 'Resource temporarily unavailable', 'http_error': "RuntimeError: can't start new thread; RemoteDisconnected", 'release_prb_serial': 'ON and max actual exact pass', 'release_four_read': 'ON and max previously NOT_RUN, no claim', 'san_four_read': 'actual four simultaneous callbacks; sanitizer AS unbounded explicit separate scope', 'scope': 'This is a new validation of previously NOT_RUN Release ON/max four-read only, not retry or clearance of old controls. Original overall HOLD remains. No timings/full/product concurrency claims.'}
BRANCH='validation/prb-release-four-read-only-20261231'
def command(*args):return subprocess.check_output(args,text=True).strip()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def require(value,message):
    if not value:raise RuntimeError(message)
def source(out):
    require(command('git','show','-s','--format=%P','HEAD')==PARENT,'exact sole parent')
    require(command('git','rev-parse','HEAD^^{tree}')==PARENT_TREE,'exact parent tree')
    require(command('git','show','-s','--format=%P','HEAD^')==ROOT,'prior original sole parent')
    require(command('git','rev-parse','HEAD^^^{tree}')==ROOT_TREE,'prior original base tree')
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    expected={'.github/workflows/ci.yml','.github/workflows/prb-release-four-read-only.yml','tests/prb_release_four_scope.py'}
    require(set(command('git','diff','--name-only','--no-renames','HEAD^','HEAD').splitlines())==expected,'exact three validation paths only')
    for p,h in PINS.items():
        raw=Path(p).read_bytes();require(blob(raw)==h and raw==subprocess.check_output(['git','show','HEAD^:'+p]),'exact unchanged product/test/old workflow '+p)
    original=subprocess.check_output(['git','show','HEAD^:.github/workflows/ci.yml'])
    old=b'branches-ignore: [validation/prb-prepared-resident-focused-20261231]';new=b'branches-ignore: [validation/prb-prepared-resident-focused-20261231, validation/prb-release-four-read-only-20261231]'
    require(original.count(old)==1 and original.replace(old,new,1)==Path('.github/workflows/ci.yml').read_bytes(),'sole stock branch-ignore append')
    require(PRIOR['prior_overall_hold'] and PRIOR['artifacts']['on']['four']=='not_run' and PRIOR['artifacts']['max']['four']=='not_run','prior HOLD/name scope')
    out.mkdir()
    (out/'prior-reviewed-actual-proof.json').write_text(json.dumps(PRIOR,sort_keys=True,indent=2)+'\n')
    (out/'scope.txt').write_text(PRIOR['scope']+'\n')
if __name__=='__main__':
    import sys
    source(Path(sys.argv[1]))
