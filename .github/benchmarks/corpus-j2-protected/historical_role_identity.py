"""Pure identity-only sketch for the fixed initial-build B matched control/candidate comparison.

No runner, workflow, subprocess, file/network access or executable entry point.
Unpopulated real pins are deliberate HOLD. Independent guard remains mandatory.
"""
import hashlib,io,json,re,stat,zipfile

ORDER=('control','candidate','candidate','control')
MACRO='TRIPLEBIT_PRIVATE_INITIAL_BUILD_RESTART_RESERVE'
MACRO_VALUE={'control':0,'candidate':1}
WIRE=0
STABLE='4b7f88dbe75af122e3491b1eb15a2daa6ca31e60'
CURRENT='c488ccf8c06819e51d739878225f368909c0ad56'
PRODUCT_COMMIT='14f009acde023baf305037c68c917692078579de'
PRODUCT_TREE='4892945e33c46126de139b7a8de2fc110feea727'
COMPILE_HEAD='b76ff69154891eb63c16f3e949f3681ecc28d224'
COMPILE_TREE='55622784e249e31297ad9bc9cb0237dfdd26c2b1'
SOURCE_GATE_SHA='f74096007aede18979d1875e5503d28008df08e466149d1888a374d70eee1000'
PLAN_SHA='6b7c758ae332094a2f445bc372a4f5718bf1359c6466f6bf03329ee848261c67'
ORIGINAL_GUARD_PINS_SHA='58a0190340554bb4e12d46a8ad98f3ce176cb38174f0e3ddef4d000ff2da709e'
STABLE_HISTORY_PROOF_SHA='dc29e534e9f85a3111f3da2cf6fa004fef19c0b5c91ae3e2c82baeafc2d1c75d'
PRIOR_J2_HOLD_SHA='38e9fb4b6f13392ab24953402ddc9110cde872996183dc59972b8734db9fcb86'
BRANCH='refs/heads/validation/corpus-uniprot-initial-build-b-protected-abba-v2-20261231'
JOB='corpus-j2-protected-abba'
AUTH_REF='one-fixed-uniprot-initial-build-b-arm-v1'
SCOPE='one fixed sealed UniProt 2026_04 J2 matched resident query arm, 14470954 bytes only; no network/write' # unchanged physical guard scope
PROTOCOL='sealed-memfd-fixed-uniprot-j2-r-d-c-close-g-eof-v1'
BINARY='/bench/fixed-db-input/uniprot-fixed-db'
INTERP='/lib64/ld-linux-x86-64.so.2'
MIB=1<<20
MEMBER_CAP=16*MIB
TOTAL_CAP=32*MIB
LOG_CAP=2_000_000
LIMITS={'as_soft':256*MIB,'as_hard':1024*MIB,'aggregate_rss':1024*MIB,'workspace_min':5*1024*MIB,'tmp_min':2*1024*MIB,'scratch_max':1280*MIB,'output_max':MIB,'deadline_s':180,'quiet_samples':5,'quiet_each_cpu_max_pct':25,'cleanup_reserve_s':5}
SOURCE={r:{'commit':PRODUCT_COMMIT,'tree':PRODUCT_TREE,'leaves':1497,'dirs':54,'canonical_leaf_inventory_sha256':'c217d0bb26469a050d6b8216633d0c7f921c137ad739da26ad7fa8dd5b0f4ae5'} for r in ('control','candidate')}
STABLE_HISTORY_TREE='69bcd04f145dcfdce314ad38c4e72d7542dc3647'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
LOGS={'configure.log','compiler.log','helper-build.log'}
ROLE_FILES=LOGS|{'libtriplebit_core.a','uniprot-version-read','common.o','common.d','common.su','compile_commands.json','link.txt','helper-nm.txt','elf-headers.txt','elf-dynamic.txt','section.json'}|{'dep-'+n.rsplit('/',1)[1]+'.o.d' for n in CORE}
MEMBERS={'manifest.json','SHA256SUMS'}|{r+'/'+n for r in SOURCE for n in ROLE_FILES}

# Static observed pair is not launch authority; independent full raw proof required.
ACTUAL_STATIC_PINS={
  "run": 52971221830,
  "job": 164007427778,
  "artifact_id": 18333121201,
  "zip": {
    "bytes": 6535957,
    "sha256": "794d241b86871fcde3b8052bf891521a953747c7f96d44248e6e690937c1fcf0"
  },
  "independent_raw_proof_sha256": "514fa2578d7f3009062b71efea99221eaade1996fb0cf4836518d5988ef7fc1e",
  "members": {
    "SHA256SUMS": {
      "bytes": 6644,
      "sha256": "ac68558135ccc2adbb91e8bd82917fff96adabedfc83f051aae908104e933b49"
    },
    "candidate/common.d": {
      "bytes": 15246,
      "sha256": "248cd5ed50fd169194fb441ffcf369f70c281296b0d686bdb2b5506e130057b6"
    },
    "candidate/common.o": {
      "bytes": 147384,
      "sha256": "cd51b1cbd5a806c44efe2aeb9fb7701cc7ee65514edcaf9d12547e904f469e16"
    },
    "candidate/common.su": {
      "bytes": 10566,
      "sha256": "d65a49d0f62d4fc4510953edceb2236cfaec82b97c759ee18a31b9c83b29da4d"
    },
    "candidate/compile_commands.json": {
      "bytes": 17101,
      "sha256": "645dd28104c16cf075a11fb22d0425009716b2f473e6d2028ee69694dc0a4682"
    },
    "candidate/compiler.log": {
      "bytes": 19343,
      "sha256": "cb3ba2592f33a7af72d1ff76fa17052d86abc7eb8c0f26f7767ce3852880a498"
    },
    "candidate/configure.log": {
      "bytes": 650,
      "sha256": "38e1c4641967a344da9abe4d5fc1ac628d44ee3ff9ab11a3af1dc97388591fca"
    },
    "candidate/dep-algebra.cpp.o.d": {
      "bytes": 17982,
      "sha256": "9ff801f4f404c66893584f24d559fb330ff9532752d3d560734b4b90ebc863ca"
    },
    "candidate/dep-dataset_backup.cpp.o.d": {
      "bytes": 14892,
      "sha256": "bcabd79c356a8f8605248f098eef3126b73d9990789621cd1bfaf7ac2b398058"
    },
    "candidate/dep-dataset_vacuum.cpp.o.d": {
      "bytes": 16114,
      "sha256": "3ae25fe0712bc6a734b22362b1d5c9dd618460b18932ad511445dffc26350c88"
    },
    "candidate/dep-digest.cpp.o.d": {
      "bytes": 12925,
      "sha256": "c8c83be8656a61e5ff2d61ea96ed34a03fbfb677ec6a75a3f790f027362acd3c"
    },
    "candidate/dep-execution.cpp.o.d": {
      "bytes": 17422,
      "sha256": "067da70b599efaa1fdf6a571acea1566ade375e1c81523740fc8ef288c76bd62"
    },
    "candidate/dep-explore.cpp.o.d": {
      "bytes": 14888,
      "sha256": "9e9051c661f812da9db8be8866d80038b4c45ab612dec53b5acaede3e9aebfba"
    },
    "candidate/dep-hybrid.cpp.o.d": {
      "bytes": 14877,
      "sha256": "25f3422cc198a9c0286a629dd02f66de970c696276d545ebdd3de82e3971238c"
    },
    "candidate/dep-parallel_scan.cpp.o.d": {
      "bytes": 14746,
      "sha256": "a919031e239b0a9b356e8403fccc6433c363df27c3c7387e5d8bd434b5780f3a"
    },
    "candidate/dep-query_workers.cpp.o.d": {
      "bytes": 14271,
      "sha256": "5c658d79b79b63aab88cffde499327aff972c2f04da7cb7bbd08a2ff3bf9b45a"
    },
    "candidate/dep-rdf_value.cpp.o.d": {
      "bytes": 13979,
      "sha256": "6e8cb77dfcce63be8d2a317b10d05d38f9bfd5eec8a051f117ef96dda9cd364f"
    },
    "candidate/dep-regex.cpp.o.d": {
      "bytes": 11768,
      "sha256": "e62938a18f5befa07c1b02dafe07dca690598dfb4d6885dd98b84ce99be48dbb"
    },
    "candidate/dep-scan.cpp.o.d": {
      "bytes": 14677,
      "sha256": "50353d38e6a46b24b37aa9c2555e5a6b72796c1a9fcf5bc4c8fa038852fe693f"
    },
    "candidate/dep-shacl.cpp.o.d": {
      "bytes": 15287,
      "sha256": "c9d6c1121d02dca383790b9aaa2b4e96a8f82f2e78442ee39b8c437125b38819"
    },
    "candidate/dep-snapshot.cpp.o.d": {
      "bytes": 20158,
      "sha256": "2ff434c2eadf84c32c348ef5932f858b61f9c3778d20b79c81ca359c3441e257"
    },
    "candidate/dep-sparql_update.cpp.o.d": {
      "bytes": 15653,
      "sha256": "151a29d7c1af888629d7cbb31b47ba38bf09cf76d1d5667a1144b09abd0e827e"
    },
    "candidate/dep-storage.cpp.o.d": {
      "bytes": 16062,
      "sha256": "e737f33236fd9542e43e9f820c737fb4d1294e91395d25466dac6c8d0b44b6de"
    },
    "candidate/dep-syntax.cpp.o.d": {
      "bytes": 14683,
      "sha256": "8fd96557a492a0b8368ba937af0c9edf961e0be34a256ea7966d6fe4ab58d4c4"
    },
    "candidate/dep-text.cpp.o.d": {
      "bytes": 15969,
      "sha256": "efb4a25b3cefcb26aa7c95f3dead46b03c5eb4c643feb9977bef35e6a7569c7e"
    },
    "candidate/dep-vector.cpp.o.d": {
      "bytes": 16249,
      "sha256": "6bb4975a0d9f6ccc17e3f9a94fa0e5690dd4ea19a4cc7a76a404f821c348baf8"
    },
    "candidate/dep-wal_changes.cpp.o.d": {
      "bytes": 14021,
      "sha256": "f59eb9433185882913f361c4806037812f42b8d2b0f6f1fc384ff90e72044b33"
    },
    "candidate/dep-wal_dictionary.cpp.o.d": {
      "bytes": 14361,
      "sha256": "bd808de196f3c963111f038ea3233a6d950174ffbb894fcc1a6e2265e705848e"
    },
    "candidate/elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "ac2d110dbec5941b5ae9675a57b193c9326784955408dced118a0782bde23838"
    },
    "candidate/elf-headers.txt": {
      "bytes": 3080,
      "sha256": "df36756da69d2d542533ca92b3d23acc1febbfb0e1b3e90c291d68696cab1a2f"
    },
    "candidate/helper-build.log": {
      "bytes": 830,
      "sha256": "f949ce339e5ba541c8dd01e2ead08fd5e3b91dd94db787de7cdd8b4a94bb1137"
    },
    "candidate/helper-nm.txt": {
      "bytes": 2989,
      "sha256": "a96c6df3f17be3019787cf9c207b03e21a250fab2d20d4c11d62b5ea25747163"
    },
    "candidate/libtriplebit_core.a": {
      "bytes": 5385158,
      "sha256": "7821942bd60b96b596c2cae824a7dd7a646d68de140c191ee4fd51eee39b9c01"
    },
    "candidate/link.txt": {
      "bytes": 1311,
      "sha256": "cc8f3885f7f8c65d17cf3139a07e7a0843b5db72510b695bc8b6be122235a6e8"
    },
    "candidate/section.json": {
      "bytes": 18129,
      "sha256": "818c25fce591e2929ea5a6e4ed477ebda224b7e6d3f311115c6463c7c5a41d12"
    },
    "candidate/uniprot-version-read": {
      "bytes": 2858200,
      "sha256": "297f96bc172ae6637d26e855e37c4ae3349a85c66e0eeb7b172300cf02c91741"
    },
    "control/common.d": {
      "bytes": 15246,
      "sha256": "248cd5ed50fd169194fb441ffcf369f70c281296b0d686bdb2b5506e130057b6"
    },
    "control/common.o": {
      "bytes": 147384,
      "sha256": "cd51b1cbd5a806c44efe2aeb9fb7701cc7ee65514edcaf9d12547e904f469e16"
    },
    "control/common.su": {
      "bytes": 10566,
      "sha256": "d65a49d0f62d4fc4510953edceb2236cfaec82b97c759ee18a31b9c83b29da4d"
    },
    "control/compile_commands.json": {
      "bytes": 17101,
      "sha256": "89077a4a7036d306d18b288f7dc131bf0ef723f5c9e90aae5a0dbc3ca3a6db54"
    },
    "control/compiler.log": {
      "bytes": 19343,
      "sha256": "0977e4c7e24c337d16f36c92b463e171287c8d5782072989753ff35376174a5c"
    },
    "control/configure.log": {
      "bytes": 650,
      "sha256": "95d2bbfdc286b7073d4b4840ce2602422b8d921612338197401d0c7d823f023f"
    },
    "control/dep-algebra.cpp.o.d": {
      "bytes": 17982,
      "sha256": "9ff801f4f404c66893584f24d559fb330ff9532752d3d560734b4b90ebc863ca"
    },
    "control/dep-dataset_backup.cpp.o.d": {
      "bytes": 14892,
      "sha256": "bcabd79c356a8f8605248f098eef3126b73d9990789621cd1bfaf7ac2b398058"
    },
    "control/dep-dataset_vacuum.cpp.o.d": {
      "bytes": 16114,
      "sha256": "3ae25fe0712bc6a734b22362b1d5c9dd618460b18932ad511445dffc26350c88"
    },
    "control/dep-digest.cpp.o.d": {
      "bytes": 12925,
      "sha256": "c8c83be8656a61e5ff2d61ea96ed34a03fbfb677ec6a75a3f790f027362acd3c"
    },
    "control/dep-execution.cpp.o.d": {
      "bytes": 17422,
      "sha256": "067da70b599efaa1fdf6a571acea1566ade375e1c81523740fc8ef288c76bd62"
    },
    "control/dep-explore.cpp.o.d": {
      "bytes": 14888,
      "sha256": "9e9051c661f812da9db8be8866d80038b4c45ab612dec53b5acaede3e9aebfba"
    },
    "control/dep-hybrid.cpp.o.d": {
      "bytes": 14877,
      "sha256": "25f3422cc198a9c0286a629dd02f66de970c696276d545ebdd3de82e3971238c"
    },
    "control/dep-parallel_scan.cpp.o.d": {
      "bytes": 14746,
      "sha256": "a919031e239b0a9b356e8403fccc6433c363df27c3c7387e5d8bd434b5780f3a"
    },
    "control/dep-query_workers.cpp.o.d": {
      "bytes": 14271,
      "sha256": "5c658d79b79b63aab88cffde499327aff972c2f04da7cb7bbd08a2ff3bf9b45a"
    },
    "control/dep-rdf_value.cpp.o.d": {
      "bytes": 13979,
      "sha256": "6e8cb77dfcce63be8d2a317b10d05d38f9bfd5eec8a051f117ef96dda9cd364f"
    },
    "control/dep-regex.cpp.o.d": {
      "bytes": 11768,
      "sha256": "e62938a18f5befa07c1b02dafe07dca690598dfb4d6885dd98b84ce99be48dbb"
    },
    "control/dep-scan.cpp.o.d": {
      "bytes": 14677,
      "sha256": "50353d38e6a46b24b37aa9c2555e5a6b72796c1a9fcf5bc4c8fa038852fe693f"
    },
    "control/dep-shacl.cpp.o.d": {
      "bytes": 15287,
      "sha256": "c9d6c1121d02dca383790b9aaa2b4e96a8f82f2e78442ee39b8c437125b38819"
    },
    "control/dep-snapshot.cpp.o.d": {
      "bytes": 20158,
      "sha256": "2ff434c2eadf84c32c348ef5932f858b61f9c3778d20b79c81ca359c3441e257"
    },
    "control/dep-sparql_update.cpp.o.d": {
      "bytes": 15653,
      "sha256": "151a29d7c1af888629d7cbb31b47ba38bf09cf76d1d5667a1144b09abd0e827e"
    },
    "control/dep-storage.cpp.o.d": {
      "bytes": 16062,
      "sha256": "e737f33236fd9542e43e9f820c737fb4d1294e91395d25466dac6c8d0b44b6de"
    },
    "control/dep-syntax.cpp.o.d": {
      "bytes": 14683,
      "sha256": "8fd96557a492a0b8368ba937af0c9edf961e0be34a256ea7966d6fe4ab58d4c4"
    },
    "control/dep-text.cpp.o.d": {
      "bytes": 15969,
      "sha256": "efb4a25b3cefcb26aa7c95f3dead46b03c5eb4c643feb9977bef35e6a7569c7e"
    },
    "control/dep-vector.cpp.o.d": {
      "bytes": 16249,
      "sha256": "6bb4975a0d9f6ccc17e3f9a94fa0e5690dd4ea19a4cc7a76a404f821c348baf8"
    },
    "control/dep-wal_changes.cpp.o.d": {
      "bytes": 14021,
      "sha256": "f59eb9433185882913f361c4806037812f42b8d2b0f6f1fc384ff90e72044b33"
    },
    "control/dep-wal_dictionary.cpp.o.d": {
      "bytes": 14361,
      "sha256": "bd808de196f3c963111f038ea3233a6d950174ffbb894fcc1a6e2265e705848e"
    },
    "control/elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "44545a607df2d359888e4bf33f73c346b81dafe848a5df208faebecc1b4b86b9"
    },
    "control/elf-headers.txt": {
      "bytes": 3080,
      "sha256": "286e6431077a97e5965314bdc888132c7e024d167895335bf504feaa8afa4e37"
    },
    "control/helper-build.log": {
      "bytes": 830,
      "sha256": "72359a7d04a5631d9acb36ea1a2e9cb54a9e59771da5998dd4b48d65a9f0af36"
    },
    "control/helper-nm.txt": {
      "bytes": 2989,
      "sha256": "a96c6df3f17be3019787cf9c207b03e21a250fab2d20d4c11d62b5ea25747163"
    },
    "control/libtriplebit_core.a": {
      "bytes": 5384016,
      "sha256": "2d766d11ab1524fdb1a9eed47aa48be0c1f85b4222e431f46ea86d6c5866fdd5"
    },
    "control/link.txt": {
      "bytes": 1311,
      "sha256": "cc8f3885f7f8c65d17cf3139a07e7a0843b5db72510b695bc8b6be122235a6e8"
    },
    "control/section.json": {
      "bytes": 18129,
      "sha256": "818c25fce591e2929ea5a6e4ed477ebda224b7e6d3f311115c6463c7c5a41d12"
    },
    "control/uniprot-version-read": {
      "bytes": 2858296,
      "sha256": "880e2757f6bd210a76b854ae01900a994744dc8885c416fecc4a670141fd7de0"
    },
    "manifest.json": {
      "bytes": 2887153,
      "sha256": "263dee1aaa9e89541942b8b6c42d9f2e9e5af102ba0d58edd04ba0fc129f8176"
    }
  },
  "binaries": {
    "control": {
      "bytes": 2858296,
      "sha256": "880e2757f6bd210a76b854ae01900a994744dc8885c416fecc4a670141fd7de0"
    },
    "candidate": {
      "bytes": 2858200,
      "sha256": "297f96bc172ae6637d26e855e37c4ae3349a85c66e0eeb7b172300cf02c91741"
    }
  }
}

class Hold(ValueError):pass
def need(x,m):
    if not x:raise Hold(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def shape(v,n=64):return type(v) is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',v) is not None
def integer(v,minimum=1,maximum=TOTAL_CAP):return type(v) is int and minimum<=v<=maximum
def info(b):return {'bytes':len(b),'sha256':sha(b)}
def canonical(x):return (json.dumps(x,sort_keys=True,separators=(',',':'))+'\n').encode('utf-8')
def parse(b,cap=MEMBER_CAP):
    need(type(b) is bytes and 0<len(b)<=cap,'bounded exact JSON bytes')
    def unique(rows):
        d={}
        for k,v in rows:
            need(k not in d,'duplicate JSON key');d[k]=v
        return d
    def no_const(x):raise Hold('invalid JSON constant')
    return json.loads(b,object_pairs_hook=unique,parse_constant=no_const)
def canonical_read(b,cap=MIB):
    x=parse(b,cap);need(b==canonical(x),'canonical immutable record bytes')
    return x
def pin_info(v,cap=MEMBER_CAP):
    return type(v) is dict and set(v)=={'bytes','sha256'} and integer(v['bytes'],maximum=cap) and shape(v['sha256'])
def static_pins(p):
    need(type(p) is dict and set(p)=={'run','job','artifact_id','zip','independent_raw_proof_sha256','members','binaries'},'exact future static pin schema')
    need(all(integer(p[k],maximum=(1<<63)-1) for k in ('run','job','artifact_id')) and pin_info(p['zip'],TOTAL_CAP) and shape(p['independent_raw_proof_sha256']),'exact actual static provider/ZIP/proof pins')
    need(type(p['members']) is dict and set(p['members'])==MEMBERS and all(pin_info(v,LOG_CAP if n.rsplit('/',1)[-1] in LOGS else MEMBER_CAP) for n,v in p['members'].items()) and sum(v['bytes'] for v in p['members'].values())<=TOTAL_CAP,'complete exact bounded successful member pin set')
    need(type(p['binaries']) is dict and set(p['binaries'])==set(SOURCE) and all(p['binaries'][r]==p['members'][r+'/uniprot-version-read'] for r in SOURCE),'role exact binary pins')
    need(p['binaries']['control']['sha256']!=p['binaries']['candidate']['sha256'],'indistinguishable role executable HOLD')
    return p
def runtime_pins(p):
    need(type(p) is dict and set(p)=={'head','tree','source_set_sha256','current_stock_proof_sha256','candidate_source_stock_proof_sha256','candidate_focused_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256'},'exact reviewed runtime/source/stock/live-input pin schema')
    need(shape(p['head'],40) and shape(p['tree'],40) and all(shape(p[k]) for k in ('source_set_sha256','current_stock_proof_sha256','candidate_source_stock_proof_sha256','candidate_focused_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256')),'every future runtime pin complete')
    return p
def _macro_recipe(args,role):
    need(type(args) is list and all(type(v) is str for v in args),'exact raw compiler argv')
    word='-D'+MACRO+'='+str(MACRO_VALUE[role])
    need(args.count(word)==1 and not any(v.startswith('-DTRIPLEBIT_') and v!=word for v in args),'one exact role-specific private build macro only')
    return [v for v in args if v!=word]

def _verify_pair(raw,raw_proof,p):
    need(ACTUAL_STATIC_PINS is not None and p==ACTUAL_STATIC_PINS,'HOLD: actual independent B compiler proof and stock authority not frozen')
    static_pins(p)
    need(type(raw) is bytes and len(raw)==p['zip']['bytes']<=TOTAL_CAP and sha(raw)==p['zip']['sha256'],'exact pinned actual compiler ZIP')
    need(type(raw_proof) is bytes and 0<len(raw_proof)<=MIB and sha(raw_proof)==p['independent_raw_proof_sha256'],'exact independently audited raw proof bytes')
    # The proof identity is bound, not generated by this adapter. Independent
    # verifier must actually validate raw compiler, archive and ordinary stock.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=z.infolist();need(len(rows)==len(MEMBERS) and {i.filename for i in rows}==MEMBERS,'exact no duplicate/foreign successful ZIP member set')
        need(sum(i.file_size for i in rows)<=TOTAL_CAP,'original total uncompressed cap')
        for i in rows:
            n=i.filename
            cap=LOG_CAP if n.rsplit('/',1)[-1] in LOGS else MEMBER_CAP
            need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and integer(i.file_size,maximum=cap) and i.file_size==p['members'][n]['bytes'],'exact regular bounded member before content read')
        fs={i.filename:z.read(i) for i in rows} # zipfile verifies each member CRC
    need(all(info(b)==p['members'][n] for n,b in fs.items()),'every exact actual raw member')
    checks=''.join(sha(fs[n])+'  '+n+'\n' for n in sorted(MEMBERS-{'SHA256SUMS'})).encode('ascii')
    need(fs['SHA256SUMS']==checks,'exact raw canonical successful checksum inventory')
    m=parse(fs['manifest.json'])
    need(m['kind']=='initial-build-B-uniprot-matched-compile-only' and m['target_macro']==MACRO and m['changed_archive_members']==['src/storage/storage.cpp'] and m['head']==COMPILE_HEAD and m['tree']==COMPILE_TREE and m['source_gate_sha256']==SOURCE_GATE_SHA and all(m[k] is False for k in ('native_executed','real_data_used','performance_claim')),'exact independent compiler-only candidate identity/scope')
    for role in SOURCE:
        q=m[role];s=SOURCE[role];stage={k:v for k,v in s.items() if k!='commit'}
        need(q['role']==role and type(q['macro_value']) is int and q['macro_value']==MACRO_VALUE[role] and q['commit']==s['commit'] and q['pre']==q['post']==stage,'complete actual role original source pre/post witness')
        need(set(q['core_objects'])==set(CORE) and len(q['configured_recipes'])==27 and len(q['actual_core_log']['actual_core_driver_rows'])==21 and len(q['actual_core_log']['actual_archive_rows'])==2,'exact actual reviewed 21/27 and archive command inventory')
        need(q['binary']==p['binaries'][role]==info(fs[role+'/uniprot-version-read']) and q['archive']==info(fs[role+'/libtriplebit_core.a']) and q['helper']==info(fs[role+'/common.o']),'exact role ELF, archive and common helper object bytes')
        for _,args in q['configured_recipes'].items(): _macro_recipe(args,role)
        for args in q['actual_core_log']['actual_core_driver_rows']: _macro_recipe(args,role)
        _macro_recipe(q['helper_compile'],role)
    need(fs['control/common.o']==fs['candidate/common.o'] and _macro_recipe(m['control']['helper_compile'],'control')==_macro_recipe(m['candidate']['helper_compile'],'candidate') and m['control']['helper_link']==m['candidate']['helper_link'],'exact common helper object and normalized matched macro recipes')
    return fs

def _check_ci(ci,r):
    need(type(ci) is dict and set(ci)=={'run_id','run_attempt','head_sha','job'} and type(ci['run_id']) is str and re.fullmatch('[1-9][0-9]*',ci['run_id']) and ci['run_attempt']=='1' and ci['head_sha']==r['head'] and ci['job']==JOB,'exact reviewed first dedicated CI coordinate')
    return ci

CONTEXT_FIELDS={'ci','index','source_set_sha256','provider_sha256','transport_receipt_sha256','batch_intent_sha256','previous_arm_normal_sha256','runtime_source_sha256'}
def _coord_binding(raw,observed,p,r):
    need(ACTUAL_STATIC_PINS is not None and p==ACTUAL_STATIC_PINS,'HOLD: exact independently reviewed static role pins absent')
    need(type(observed) is dict and set(observed)==CONTEXT_FIELDS,'expected independently observed context')
    i=observed['index'];need(integer(i,0,3),'exact external arm index')
    ci=_check_ci(observed['ci'],r);role=ORDER[i];s=SOURCE[role];b=p['binaries'][role]
    need(observed['source_set_sha256']==r['source_set_sha256'] and all(shape(observed[k]) for k in ('provider_sha256','transport_receipt_sha256','batch_intent_sha256','runtime_source_sha256')),'bound actual source/provider/transport/intent')
    prev=observed['previous_arm_normal_sha256'];need(prev is None if i==0 else shape(prev),'exact prior normal serial chain')
    want={'kind':'initial-build-arm-coordinate-v1',**observed,'role':role,'wire_mode':WIRE,'macro_name':MACRO,'macro_value':MACRO_VALUE[role],'source_commit':s['commit'],'source_tree':s['tree'],'binary_sha256':b['sha256'],'binary_bytes':b['bytes'],'pair_artifact_sha256':p['zip']['sha256'],'pair_artifact_id':p['artifact_id']}
    need(canonical_read(raw)==want and raw==canonical(want),'exact per-index external role, source/tree/binary/artifact and wire0')
    return want
