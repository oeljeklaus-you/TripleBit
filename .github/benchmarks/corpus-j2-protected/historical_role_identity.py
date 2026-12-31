"""Pure identity-only sketch for the fixed historical read comparison.

No runner, workflow, subprocess, file/network access or executable entry point.
Unpopulated real pins are deliberate HOLD. Independent guard remains mandatory.
"""
import hashlib,io,json,re,stat,zipfile

ORDER=('old','current','current','old')
WIRE=0
STABLE='4b7f88dbe75af122e3491b1eb15a2daa6ca31e60'
CURRENT='c488ccf8c06819e51d739878225f368909c0ad56'
COMPILE_HEAD='ee7b747a9b0c4475da9958efbc09d398f33475d9'
COMPILE_TREE='6f6f8f5063fa509316e21c94703f5c4870eff41b'
SOURCE_GATE_SHA='9add519996037d5883b31e8fb0ffc2b1037a15aa2d051efc1ac8ec3bccf9fbcf'
PLAN_SHA='eb68ad02e973079f4cfea07dd5abaee239785f4972a110a2ce6a4e78a5423c5b'
ORIGINAL_GUARD_PINS_SHA='58a0190340554bb4e12d46a8ad98f3ce176cb38174f0e3ddef4d000ff2da709e'
STABLE_HISTORY_PROOF_SHA='dc29e534e9f85a3111f3da2cf6fa004fef19c0b5c91ae3e2c82baeafc2d1c75d'
PRIOR_J2_HOLD_SHA='38e9fb4b6f13392ab24953402ddc9110cde872996183dc59972b8734db9fcb86'
BRANCH='refs/heads/validation/corpus-uniprot-historical-version-protected-abba-20261231'
JOB='corpus-j2-protected-abba'
AUTH_REF='one-fixed-uniprot-historical-read-arm-v1'
SCOPE='one fixed sealed UniProt 2026_04 J2 matched resident query arm, 14470954 bytes only; no network/write'
PROTOCOL='sealed-memfd-fixed-uniprot-j2-r-d-c-close-g-eof-v1'
BINARY='/bench/fixed-db-input/uniprot-fixed-db'
INTERP='/lib64/ld-linux-x86-64.so.2'
MIB=1<<20
MEMBER_CAP=16*MIB
TOTAL_CAP=32*MIB
LOG_CAP=2_000_000
LIMITS={'as_soft':256*MIB,'as_hard':1024*MIB,'aggregate_rss':1024*MIB,'workspace_min':5*1024*MIB,'tmp_min':2*1024*MIB,'scratch_max':1280*MIB,'output_max':MIB,'deadline_s':180,'quiet_samples':5,'quiet_each_cpu_max_pct':25,'cleanup_reserve_s':5}
SOURCE={
 'old':{'commit':STABLE,'tree':'69bcd04f145dcfdce314ad38c4e72d7542dc3647','leaves':1221,'dirs':51,'canonical_leaf_inventory_sha256':'91da32186d8bee970fd7ea6222ec7c6c68882dc8f97327e7cbcc4874613adc9b'},
 'current':{'commit':CURRENT,'tree':'109d22dd74be764bb604a05f738b98ec49ecacb1','leaves':1491,'dirs':52,'canonical_leaf_inventory_sha256':'083286e83e16b477b059d1a187cb924add5b6036a4d2ab696aab270591914ba3'}
}
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
LOGS={'configure.log','compiler.log','helper-build.log'}
ROLE_FILES=LOGS|{'libtriplebit_core.a','uniprot-version-read','common.o','common.d','common.su','compile_commands.json','link.txt','helper-nm.txt','elf-headers.txt','elf-dynamic.txt','section.json'}|{'dep-'+n.rsplit('/',1)[1]+'.o.d' for n in CORE}
MEMBERS={'manifest.json','SHA256SUMS'}|{r+'/'+n for r in SOURCE for n in ROLE_FILES}

# DELIBERATELY EMPTY. No command, caller parameter or fallback may supply them.
# Future exact independent source review must populate them as immutable literals
# from actual compiler ZIP, stock receipts, approved runtime source and new
# explicit approval. Even populated, this module is not guard or launch authority.
ACTUAL_STATIC_PINS={
  "run": 52949462140,
  "job": 163935192786,
  "artifact_id": 18323158663,
  "zip": {
    "bytes": 6414688,
    "sha256": "c8561564d519f1fd73bfc042dfd454b6ce2307537c052ac04c58122ac26007ea"
  },
  "independent_raw_proof_sha256": "f8b856aa917ebdcff11b61c56f6809093a0dc0eb9693361afea2c3606452108f",
  "members": {
    "SHA256SUMS": {
      "bytes": 6434,
      "sha256": "3a00f7835a101d4fd4055f74b33ce970b9f345f47c04ea1de09e56dcd20e8f7f"
    },
    "current/common.d": {
      "bytes": 15246,
      "sha256": "248cd5ed50fd169194fb441ffcf369f70c281296b0d686bdb2b5506e130057b6"
    },
    "current/common.o": {
      "bytes": 147384,
      "sha256": "cd51b1cbd5a806c44efe2aeb9fb7701cc7ee65514edcaf9d12547e904f469e16"
    },
    "current/common.su": {
      "bytes": 10566,
      "sha256": "d65a49d0f62d4fc4510953edceb2236cfaec82b97c759ee18a31b9c83b29da4d"
    },
    "current/compile_commands.json": {
      "bytes": 15697,
      "sha256": "ad26634b82c09276bfc120a7be68d78d640f6d3c8b79466b52a78c84af2cea73"
    },
    "current/compiler.log": {
      "bytes": 18251,
      "sha256": "0f2bcc3739ed32d1cb428910315b078afac3057a537509688b22346ba21b6702"
    },
    "current/configure.log": {
      "bytes": 650,
      "sha256": "38e1c4641967a344da9abe4d5fc1ac628d44ee3ff9ab11a3af1dc97388591fca"
    },
    "current/dep-algebra.cpp.o.d": {
      "bytes": 17982,
      "sha256": "9ff801f4f404c66893584f24d559fb330ff9532752d3d560734b4b90ebc863ca"
    },
    "current/dep-dataset_backup.cpp.o.d": {
      "bytes": 14892,
      "sha256": "bcabd79c356a8f8605248f098eef3126b73d9990789621cd1bfaf7ac2b398058"
    },
    "current/dep-dataset_vacuum.cpp.o.d": {
      "bytes": 16114,
      "sha256": "3ae25fe0712bc6a734b22362b1d5c9dd618460b18932ad511445dffc26350c88"
    },
    "current/dep-digest.cpp.o.d": {
      "bytes": 12925,
      "sha256": "c8c83be8656a61e5ff2d61ea96ed34a03fbfb677ec6a75a3f790f027362acd3c"
    },
    "current/dep-execution.cpp.o.d": {
      "bytes": 17422,
      "sha256": "067da70b599efaa1fdf6a571acea1566ade375e1c81523740fc8ef288c76bd62"
    },
    "current/dep-explore.cpp.o.d": {
      "bytes": 14888,
      "sha256": "9e9051c661f812da9db8be8866d80038b4c45ab612dec53b5acaede3e9aebfba"
    },
    "current/dep-hybrid.cpp.o.d": {
      "bytes": 14877,
      "sha256": "25f3422cc198a9c0286a629dd02f66de970c696276d545ebdd3de82e3971238c"
    },
    "current/dep-parallel_scan.cpp.o.d": {
      "bytes": 14746,
      "sha256": "a919031e239b0a9b356e8403fccc6433c363df27c3c7387e5d8bd434b5780f3a"
    },
    "current/dep-query_workers.cpp.o.d": {
      "bytes": 14271,
      "sha256": "5c658d79b79b63aab88cffde499327aff972c2f04da7cb7bbd08a2ff3bf9b45a"
    },
    "current/dep-rdf_value.cpp.o.d": {
      "bytes": 13979,
      "sha256": "6e8cb77dfcce63be8d2a317b10d05d38f9bfd5eec8a051f117ef96dda9cd364f"
    },
    "current/dep-regex.cpp.o.d": {
      "bytes": 11768,
      "sha256": "e62938a18f5befa07c1b02dafe07dca690598dfb4d6885dd98b84ce99be48dbb"
    },
    "current/dep-scan.cpp.o.d": {
      "bytes": 14677,
      "sha256": "50353d38e6a46b24b37aa9c2555e5a6b72796c1a9fcf5bc4c8fa038852fe693f"
    },
    "current/dep-shacl.cpp.o.d": {
      "bytes": 15287,
      "sha256": "c9d6c1121d02dca383790b9aaa2b4e96a8f82f2e78442ee39b8c437125b38819"
    },
    "current/dep-snapshot.cpp.o.d": {
      "bytes": 20158,
      "sha256": "2ff434c2eadf84c32c348ef5932f858b61f9c3778d20b79c81ca359c3441e257"
    },
    "current/dep-sparql_update.cpp.o.d": {
      "bytes": 15653,
      "sha256": "151a29d7c1af888629d7cbb31b47ba38bf09cf76d1d5667a1144b09abd0e827e"
    },
    "current/dep-storage.cpp.o.d": {
      "bytes": 16062,
      "sha256": "e737f33236fd9542e43e9f820c737fb4d1294e91395d25466dac6c8d0b44b6de"
    },
    "current/dep-syntax.cpp.o.d": {
      "bytes": 14683,
      "sha256": "8fd96557a492a0b8368ba937af0c9edf961e0be34a256ea7966d6fe4ab58d4c4"
    },
    "current/dep-text.cpp.o.d": {
      "bytes": 15969,
      "sha256": "efb4a25b3cefcb26aa7c95f3dead46b03c5eb4c643feb9977bef35e6a7569c7e"
    },
    "current/dep-vector.cpp.o.d": {
      "bytes": 16249,
      "sha256": "6bb4975a0d9f6ccc17e3f9a94fa0e5690dd4ea19a4cc7a76a404f821c348baf8"
    },
    "current/dep-wal_changes.cpp.o.d": {
      "bytes": 14021,
      "sha256": "f59eb9433185882913f361c4806037812f42b8d2b0f6f1fc384ff90e72044b33"
    },
    "current/dep-wal_dictionary.cpp.o.d": {
      "bytes": 14361,
      "sha256": "bd808de196f3c963111f038ea3233a6d950174ffbb894fcc1a6e2265e705848e"
    },
    "current/elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "e40b6593c231cc86e9acb5d28412dfab5a4c7f8e34f559661d086b59b6f0a8b5"
    },
    "current/elf-headers.txt": {
      "bytes": 3080,
      "sha256": "b5cc0f92128aae4fe1540ecb37aa2f0a5edfe2bd07037d1452a7c2e248e6b500"
    },
    "current/helper-build.log": {
      "bytes": 778,
      "sha256": "3ed827e37cff0a5337b712149abf555b59c39d83c1f71f0da01d7e8f502a5852"
    },
    "current/helper-nm.txt": {
      "bytes": 2989,
      "sha256": "a96c6df3f17be3019787cf9c207b03e21a250fab2d20d4c11d62b5ea25747163"
    },
    "current/libtriplebit_core.a": {
      "bytes": 5379290,
      "sha256": "e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde"
    },
    "current/link.txt": {
      "bytes": 1311,
      "sha256": "cc8f3885f7f8c65d17cf3139a07e7a0843b5db72510b695bc8b6be122235a6e8"
    },
    "current/section.json": {
      "bytes": 18129,
      "sha256": "818c25fce591e2929ea5a6e4ed477ebda224b7e6d3f311115c6463c7c5a41d12"
    },
    "current/uniprot-version-read": {
      "bytes": 2853360,
      "sha256": "26abb6222f151f425ebf23eb897cd4a619de421b8c433cdc2becbfa071b3e10a"
    },
    "manifest.json": {
      "bytes": 2878105,
      "sha256": "12d897919a774160da1b46bf23463ba57aedcd07205f1d4534b5c2ab624b7bd6"
    },
    "old/common.d": {
      "bytes": 15246,
      "sha256": "248cd5ed50fd169194fb441ffcf369f70c281296b0d686bdb2b5506e130057b6"
    },
    "old/common.o": {
      "bytes": 147384,
      "sha256": "cd51b1cbd5a806c44efe2aeb9fb7701cc7ee65514edcaf9d12547e904f469e16"
    },
    "old/common.su": {
      "bytes": 10566,
      "sha256": "d65a49d0f62d4fc4510953edceb2236cfaec82b97c759ee18a31b9c83b29da4d"
    },
    "old/compile_commands.json": {
      "bytes": 15697,
      "sha256": "ad26634b82c09276bfc120a7be68d78d640f6d3c8b79466b52a78c84af2cea73"
    },
    "old/compiler.log": {
      "bytes": 18251,
      "sha256": "4d032cb02544e7047906068a6f7c03674685e84c6cbdbb3be2807df9b980e907"
    },
    "old/configure.log": {
      "bytes": 650,
      "sha256": "2b502eb0086b78fa470bf3163c132c01a815ccfbe9313c7dd82617c3047b7684"
    },
    "old/dep-algebra.cpp.o.d": {
      "bytes": 17631,
      "sha256": "3826da473589e438c3c2b7de5b3d22953048689928d5e00f33e0bea12ab7b684"
    },
    "old/dep-dataset_backup.cpp.o.d": {
      "bytes": 14892,
      "sha256": "bcabd79c356a8f8605248f098eef3126b73d9990789621cd1bfaf7ac2b398058"
    },
    "old/dep-dataset_vacuum.cpp.o.d": {
      "bytes": 16114,
      "sha256": "3ae25fe0712bc6a734b22362b1d5c9dd618460b18932ad511445dffc26350c88"
    },
    "old/dep-digest.cpp.o.d": {
      "bytes": 12925,
      "sha256": "c8c83be8656a61e5ff2d61ea96ed34a03fbfb677ec6a75a3f790f027362acd3c"
    },
    "old/dep-execution.cpp.o.d": {
      "bytes": 17422,
      "sha256": "067da70b599efaa1fdf6a571acea1566ade375e1c81523740fc8ef288c76bd62"
    },
    "old/dep-explore.cpp.o.d": {
      "bytes": 14888,
      "sha256": "9e9051c661f812da9db8be8866d80038b4c45ab612dec53b5acaede3e9aebfba"
    },
    "old/dep-hybrid.cpp.o.d": {
      "bytes": 14877,
      "sha256": "25f3422cc198a9c0286a629dd02f66de970c696276d545ebdd3de82e3971238c"
    },
    "old/dep-parallel_scan.cpp.o.d": {
      "bytes": 14746,
      "sha256": "a919031e239b0a9b356e8403fccc6433c363df27c3c7387e5d8bd434b5780f3a"
    },
    "old/dep-query_workers.cpp.o.d": {
      "bytes": 14271,
      "sha256": "5c658d79b79b63aab88cffde499327aff972c2f04da7cb7bbd08a2ff3bf9b45a"
    },
    "old/dep-rdf_value.cpp.o.d": {
      "bytes": 13979,
      "sha256": "6e8cb77dfcce63be8d2a317b10d05d38f9bfd5eec8a051f117ef96dda9cd364f"
    },
    "old/dep-regex.cpp.o.d": {
      "bytes": 11768,
      "sha256": "e62938a18f5befa07c1b02dafe07dca690598dfb4d6885dd98b84ce99be48dbb"
    },
    "old/dep-scan.cpp.o.d": {
      "bytes": 14677,
      "sha256": "50353d38e6a46b24b37aa9c2555e5a6b72796c1a9fcf5bc4c8fa038852fe693f"
    },
    "old/dep-shacl.cpp.o.d": {
      "bytes": 15287,
      "sha256": "c9d6c1121d02dca383790b9aaa2b4e96a8f82f2e78442ee39b8c437125b38819"
    },
    "old/dep-snapshot.cpp.o.d": {
      "bytes": 19879,
      "sha256": "93c4ce50d029986a9b080a71929a76e07e20c088057a8a4638fba427d501371d"
    },
    "old/dep-sparql_update.cpp.o.d": {
      "bytes": 15653,
      "sha256": "151a29d7c1af888629d7cbb31b47ba38bf09cf76d1d5667a1144b09abd0e827e"
    },
    "old/dep-storage.cpp.o.d": {
      "bytes": 15871,
      "sha256": "8dafe668c3b3d805e4d1ad38d97e9f7ee39ebab05c644a8920c1bcab1d368a7a"
    },
    "old/dep-syntax.cpp.o.d": {
      "bytes": 14412,
      "sha256": "f1944cf9cf85e9802a4e0e5afbd3bd84d301a1bf90b2f8b92e1186112c825f56"
    },
    "old/dep-text.cpp.o.d": {
      "bytes": 15969,
      "sha256": "efb4a25b3cefcb26aa7c95f3dead46b03c5eb4c643feb9977bef35e6a7569c7e"
    },
    "old/dep-vector.cpp.o.d": {
      "bytes": 16249,
      "sha256": "6bb4975a0d9f6ccc17e3f9a94fa0e5690dd4ea19a4cc7a76a404f821c348baf8"
    },
    "old/dep-wal_changes.cpp.o.d": {
      "bytes": 14021,
      "sha256": "f59eb9433185882913f361c4806037812f42b8d2b0f6f1fc384ff90e72044b33"
    },
    "old/dep-wal_dictionary.cpp.o.d": {
      "bytes": 14361,
      "sha256": "bd808de196f3c963111f038ea3233a6d950174ffbb894fcc1a6e2265e705848e"
    },
    "old/elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "e4667c7c371602a9024a18980e1ea22b7239a7a850dc64f02494f12f87e687a4"
    },
    "old/elf-headers.txt": {
      "bytes": 3080,
      "sha256": "b8da5a2553cf8079cf9c6eceb2d449d20b9bba51dae6411dc7ceabcb5946154c"
    },
    "old/helper-build.log": {
      "bytes": 778,
      "sha256": "3ed827e37cff0a5337b712149abf555b59c39d83c1f71f0da01d7e8f502a5852"
    },
    "old/helper-nm.txt": {
      "bytes": 2989,
      "sha256": "a96c6df3f17be3019787cf9c207b03e21a250fab2d20d4c11d62b5ea25747163"
    },
    "old/libtriplebit_core.a": {
      "bytes": 5133970,
      "sha256": "66f03aa8cdae37f812610206b7d3e28a85888e4371c21d5551e723ce83388e80"
    },
    "old/link.txt": {
      "bytes": 1311,
      "sha256": "cc8f3885f7f8c65d17cf3139a07e7a0843b5db72510b695bc8b6be122235a6e8"
    },
    "old/section.json": {
      "bytes": 18129,
      "sha256": "818c25fce591e2929ea5a6e4ed477ebda224b7e6d3f311115c6463c7c5a41d12"
    },
    "old/uniprot-version-read": {
      "bytes": 2719440,
      "sha256": "3aef3bf3d92e0457bf502db3988fc18b8dc146f796433b823f177e1110b3f0cf"
    }
  },
  "binaries": {
    "old": {
      "bytes": 2719440,
      "sha256": "3aef3bf3d92e0457bf502db3988fc18b8dc146f796433b823f177e1110b3f0cf"
    },
    "current": {
      "bytes": 2853360,
      "sha256": "26abb6222f151f425ebf23eb897cd4a619de421b8c433cdc2becbfa071b3e10a"
    }
  }
}
ACTUAL_RUNTIME_PINS=None
ACTUAL_NEW_REVIEW_SHA=None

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
    need(p['binaries']['old']['sha256']!=p['binaries']['current']['sha256'],'indistinguishable role executable HOLD')
    return p
def runtime_pins(p):
    need(type(p) is dict and set(p)=={'head','tree','source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256'},'exact reviewed runtime/source/stock/live-input pin schema')
    need(shape(p['head'],40) and shape(p['tree'],40) and all(shape(p[k]) for k in ('source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256')),'every future runtime pin complete')
    return p
def ready():
    need(ACTUAL_STATIC_PINS is not None and ACTUAL_RUNTIME_PINS is not None and ACTUAL_NEW_REVIEW_SHA is not None,'HOLD: actual independent static/stock/live-source/new-review pins absent')
    need(shape(ACTUAL_NEW_REVIEW_SHA),'exact new independent review identity')
    return static_pins(ACTUAL_STATIC_PINS),runtime_pins(ACTUAL_RUNTIME_PINS),ACTUAL_NEW_REVIEW_SHA

def _verify_pair(raw,raw_proof,p):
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
    need(m['kind']=='uniprot-historical-version-compile-only' and m['head']==COMPILE_HEAD and m['tree']==COMPILE_TREE and m['source_gate_sha256']==SOURCE_GATE_SHA and all(m[k] is False for k in ('native_executed','real_data_used','performance_claim')),'exact independent compiler-only candidate identity/scope')
    for role in SOURCE:
        q=m[role];s=SOURCE[role];stage={k:v for k,v in s.items() if k!='commit'}
        need(q['role']==role and q['commit']==s['commit'] and q['pre']==q['post']==stage,'complete actual role original source pre/post witness')
        need(set(q['core_objects'])==set(CORE) and len(q['configured_recipes'])==27 and len(q['actual_core_log']['actual_core_driver_rows'])==21 and len(q['actual_core_log']['actual_archive_rows'])==2,'exact actual reviewed 21/27 and archive command inventory')
        need(q['binary']==p['binaries'][role]==info(fs[role+'/uniprot-version-read']) and q['archive']==info(fs[role+'/libtriplebit_core.a']) and q['helper']==info(fs[role+'/common.o']),'exact role ELF, archive and common helper object bytes')
    need(fs['old/common.o']==fs['current/common.o'] and m['old']['helper_compile']==m['current']['helper_compile'] and m['old']['helper_link']==m['current']['helper_link'],'identical raw common helper and recipes')
    return fs

def _review_record(p,r):
    return {'kind':'historical-version-runtime-reviewed-authorization-v1','authorization_ref':AUTH_REF,'branch':BRANCH,'job':JOB,'head':r['head'],'tree':r['tree'],'source_set_sha256':r['source_set_sha256'],'original_guard_pins_sha256':ORIGINAL_GUARD_PINS_SHA,'plan_sha256':PLAN_SHA,'prior_j2_hold_sha256':PRIOR_J2_HOLD_SHA,'stable_history_proof_sha256':STABLE_HISTORY_PROOF_SHA,'current_stock_proof_sha256':r['current_stock_proof_sha256'],'renewed_actual_proof_sha256':r['renewed_actual_proof_sha256'],'provider_set_sha256':r['provider_set_sha256'],'static_proof_sha256':p['independent_raw_proof_sha256'],'pair_artifact_id':p['artifact_id'],'pair_zip':p['zip'],'binary_pins':p['binaries'],'order':list(ORDER),'wire_mode':WIRE,'scope':SCOPE,'one_attempt_per_arm':True}

def _review_binding(raw,p,r,review_sha):
    need(type(raw) is bytes and 0<len(raw)<=MIB and sha(raw)==review_sha,'actual distinct independently reviewed authority record identity')
    need(canonical_read(raw)==_review_record(p,r) and raw==canonical(_review_record(p,r)),'actual new authorization binds fixed source/roles/artifact/stock/renewal/original guard')
    # No authority is issued here. Actual explicit root approval and provider
    # liveness are checked separately before any existing guard invocation.
    return True

def _check_ci(ci,r):
    need(type(ci) is dict and set(ci)=={'run_id','run_attempt','head_sha','job'} and type(ci['run_id']) is str and re.fullmatch('[1-9][0-9]*',ci['run_id']) and ci['run_attempt']=='1' and ci['head_sha']==r['head'] and ci['job']==JOB,'exact reviewed first dedicated CI coordinate')
    return ci

CONTEXT_FIELDS={'ci','index','source_set_sha256','provider_sha256','transport_receipt_sha256','batch_intent_sha256','previous_arm_normal_sha256','runtime_source_sha256'}
def _coord_binding(raw,observed,p,r):
    need(type(observed) is dict and set(observed)==CONTEXT_FIELDS,'expected independently observed context')
    i=observed['index'];need(integer(i,0,3),'exact external arm index')
    ci=_check_ci(observed['ci'],r);role=ORDER[i];s=SOURCE[role];b=p['binaries'][role]
    need(observed['source_set_sha256']==r['source_set_sha256'] and all(shape(observed[k]) for k in ('provider_sha256','transport_receipt_sha256','batch_intent_sha256','runtime_source_sha256')),'bound actual source/provider/transport/intent')
    prev=observed['previous_arm_normal_sha256'];need(prev is None if i==0 else shape(prev),'exact prior normal serial chain')
    want={'kind':'historical-version-arm-coordinate-v1',**observed,'role':role,'wire_mode':WIRE,'source_commit':s['commit'],'source_tree':s['tree'],'binary_sha256':b['sha256'],'binary_bytes':b['bytes'],'pair_artifact_sha256':p['zip']['sha256'],'pair_artifact_id':p['artifact_id']}
    need(canonical_read(raw)==want and raw==canonical(want),'exact per-index external role, source/tree/binary/artifact and wire0')
    return want

def _approval_binding(raw,coord,observed_inode,harmless_sha,expiry_fields,review_sha):
    need(type(observed_inode) is dict and set(observed_inode)=={'path','sha256','size','dev','ino','elf_interp'},'exact independently observed executable inode schema')
    need(observed_inode['path']==BINARY and observed_inode['sha256']==coord['binary_sha256'] and type(observed_inode['size']) is int and observed_inode['size']==coord['binary_bytes'] and type(observed_inode['dev']) is int and observed_inode['dev']>=0 and type(observed_inode['ino']) is int and observed_inode['ino']>0 and observed_inode['elf_interp']==INTERP,'exact role-bound actual inode/path/ELF')
    need(shape(harmless_sha) and type(expiry_fields) is dict and set(expiry_fields)=={'expiry_chain','expiry_chain_sha256','expiry_file_sha256'} and shape(expiry_fields['expiry_chain_sha256']),'independently validated original same-arm harmless and expiry chain inputs')
    need(coord['wire_mode']==0,'always ordinary child wire mode, no ON alias')
    want={'kind':'fixed-uniprot-historical-capability-approval-v1','authorization_ref':AUTH_REF,'authorization_record_sha256':review_sha,'one_attempt':True,'scope':SCOPE,'explicit_root_review':True,'ci':coord['ci'],'source_set_sha256':coord['source_set_sha256'],'provider_sha256':coord['provider_sha256'],'original_same_job_observed_sha256':harmless_sha,'transport_receipt_sha256':coord['transport_receipt_sha256'],'binary':observed_inode,'arm_coordinate':coord,'argv':[BINARY],'protocol':PROTOCOL,'limits':LIMITS,'allocator':'single-arena','negative_handshake_qualified':False,'fixed_real_corpus_db_scope':True,'real_corpus_database_qualified':False,**expiry_fields}
    need(canonical_read(raw)==want and raw==canonical(want),'exact distinct historical approval envelope and immutable role-bound source/provider/inode/expiry')
    return {'coordinate':coord,'approval_sha256':sha(raw),'wire_mode':0,'identity_only':True,'guard_admission':False,'profile_or_performance_claim':False}

# These are pure identity validation APIs. None consume approvals, execute
# product, parse corpus, acquire network, endorse evidence or launch a guard.
def verify_pair(raw,raw_proof):
    p,r,review=ready()
    return _verify_pair(raw,raw_proof,p)

def verify_identity_only(raw_zip,raw_static_proof,new_review_raw,coordinate_raw,observed_context,approval_raw,observed_inode,harmless_sha,expiry_fields):
    p,r,review=ready()
    _review_binding(new_review_raw,p,r,review)
    fs=_verify_pair(raw_zip,raw_static_proof,p)
    coord=_coord_binding(coordinate_raw,observed_context,p,r)
    need(info(fs[coord['role']+'/uniprot-version-read'])==p['binaries'][coord['role']],'actual selected role artifact raw bytes')
    # Existing independently observed live provider, source/guard, transport,
    # same-arm G+EOF, consumed-once and kernel provenance validators required.
    return _approval_binding(approval_raw,coord,observed_inode,harmless_sha,expiry_fields,review)
