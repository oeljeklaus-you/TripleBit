"""Pure exact static/observed identities for the historical COUNT comparison.

No authority issuer, runner, subprocess, file/network access or executable entry point.
The external reviewed first-ref workflow and physical guard remain mandatory.
Detached approval verification is deliberately absent: actual receipts use the
reviewed source-context/one-attempt envelope, not a fabricated approval hash.
"""
import hashlib,io,json,re,stat,zipfile

ORDER=('control','legacy','legacy','control')
SCAN_MACRO='TRIPLEBIT_PRIVATE_COUNT_CONTROL_LEGACY_SCAN_DECODE'
SCAN_MODE={'control':None,'legacy':1}
WIRE=0
STABLE='4b7f88dbe75af122e3491b1eb15a2daa6ca31e60'
CURRENT='c488ccf8c06819e51d739878225f368909c0ad56'
COMPILE_HEAD='324c8e412bf25822f796ce5cd9394025b520b57b'
COMPILE_TREE='322a1245ad54595e5b92f8403cf634dddc858929'
DIAGNOSTIC_SOURCE='ba1c7d7fccf711f5288a2fb2e1644a5335de4ed7'
DIAGNOSTIC_TREE='5cc1d1e24c87cb13bc996e84ad4dffdc13188724'
PRODUCER_MANIFEST_SHA='f272157961c1988deaa89f9cd1671bac8c21d6fbd237daad20b59e4d3ce36c75'
SECOND_STATIC_PROOF_SHA='b0480cb65a85e3d50c72da669b491e50c280d258ed7b98c5b5582900916e080f'
PRIOR_HISTORICAL_COUNT_HOLD_SHA='63544c34b4742016e4b94f3b636dc10fc50db8b1604a374633896e1c3ea19f9b'
SOURCE_GATE_SHA='c9d6c036114c545ea9b9d008615804ea738ffeb13942771e7e5e9ad1b306efb5'
PLAN_SHA='fadfe67fc8d6e53bc6f07c5036bba3ea26c0949cdaa6325a618e6546d7a97611'
ORIGINAL_GUARD_PINS_SHA='58a0190340554bb4e12d46a8ad98f3ce176cb38174f0e3ddef4d000ff2da709e'
STABLE_HISTORY_PROOF_SHA='dc29e534e9f85a3111f3da2cf6fa004fef19c0b5c91ae3e2c82baeafc2d1c75d'
PRIOR_J2_HOLD_SHA='38e9fb4b6f13392ab24953402ddc9110cde872996183dc59972b8734db9fcb86'
BRANCH='refs/heads/validation/corpus-uniprot-scan-count-diagnostic-protected-abba-v2-20261231'
JOB='corpus-j2-protected-abba'
AUTH_REF='one-fixed-uniprot-scan-count-diagnostic-arm-v1'
SCOPE='one fixed sealed UniProt 2026_04 historical COUNT matched resident query arm, 14470954 bytes only; no network/write'
PROTOCOL='sealed-memfd-fixed-uniprot-count-r-d-c-close-g-eof-v1'
BINARY='/bench/fixed-db-input/uniprot-fixed-db'
INTERP='/lib64/ld-linux-x86-64.so.2'
MIB=1<<20
MEMBER_CAP=16*MIB
TOTAL_CAP=32*MIB
LOG_CAP=2_000_000
LIMITS={'as_soft':256*MIB,'as_hard':1024*MIB,'aggregate_rss':1024*MIB,'workspace_min':5*1024*MIB,'tmp_min':2*1024*MIB,'scratch_max':1280*MIB,'output_max':MIB,'deadline_s':180,'quiet_samples':5,'quiet_each_cpu_max_pct':25,'cleanup_reserve_s':5}
SOURCE={r:{'commit':DIAGNOSTIC_SOURCE,'tree':DIAGNOSTIC_TREE,'leaves':1493,'dirs':54,'canonical_leaf_inventory_sha256':'ca04a2641e2313bc8d83c9e52a113d922bf9455fc823fb0c06f733b628da98fc'} for r in ORDER}
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
ROLE_FILES={'compiler.log','libtriplebit_core.a','entry.o','entry.o.d','ordinary','elf-headers.txt','elf-dynamic.txt','role.json','count-link.log','uniprot-count-path','count-elf-headers.txt','count-elf-dynamic.txt'}|{n.rsplit('/',1)[1]+'.o.d' for n in CORE}
COMMON_FILES={'common.o','common.d','common.su','helper-nm.txt','section.json','helper-dependencies.json','helper-build.log'}
MEMBERS={'manifest.json','SHA256SUMS'}|{r+'/'+n for r in SOURCE for n in ROLE_FILES}|{'common/'+n for n in COMMON_FILES}
def member_cap(n):return LOG_CAP if n=='SHA256SUMS' or n.rsplit('/',1)[-1].endswith(('.log','.txt','.json','.d','.su')) else MEMBER_CAP

# Exact independently reviewed raw compiler artifact. Static identity only;
# it cannot grant runtime or network permission.
ACTUAL_STATIC_PINS={
  "run": 52986035311,
  "job": 164056682559,
  "artifact_id": 18337638505,
  "zip": {
    "bytes": 10113022,
    "sha256": "36e3c2615be138c9adfd619ee4e0359a4858ae00dffc89567d2fe03ca74f279b"
  },
  "independent_raw_proof_sha256": "4b30ecddd2e53bd312819410781798d0c201f71f1e1f8cf2d1b8e01f666fc879",
  "members": {
    "SHA256SUMS": {
      "bytes": 6639,
      "sha256": "21ca44c4270a8dc6a3b95604bb5bc7a02a6ef72eb334c284b3e87a693a701ba0"
    },
    "common/common.d": {
      "bytes": 15244,
      "sha256": "329e031407f4f54c0fb49d41ab72adf991a4e23bd6341f1c0d1c6ba4eab54375"
    },
    "common/common.o": {
      "bytes": 131216,
      "sha256": "b8076da7bcd4582f6ca4e0338f5611a6b72034521335e459756fe88660618e4b"
    },
    "common/common.su": {
      "bytes": 10020,
      "sha256": "7a46b3500cfb8f39bcc68560fb4badfec354988a9693ab47bc21d9d5a4fb7cc3"
    },
    "common/helper-build.log": {
      "bytes": 409,
      "sha256": "ab9f2860b48dc74e6e9a428eafde3cfe802f19fcb0553b8d91077738e6b992c5"
    },
    "common/helper-dependencies.json": {
      "bytes": 53715,
      "sha256": "12ef85fe3862623d25bca4aeedbbb05de7a54dcad4bdbfceb3107c1e9ef7f0a5"
    },
    "common/helper-nm.txt": {
      "bytes": 3180,
      "sha256": "5e531fe5a9f6babe7c7a688b2e9a3419f4ceda0ac447847cfd40c651e0f2b112"
    },
    "common/section.json": {
      "bytes": 18524,
      "sha256": "d8b7893c09ebb8e9f4b35989c7c51ebb5a5ab76d235d66d59a34844af81773db"
    },
    "control/algebra.cpp.o.d": {
      "bytes": 18237,
      "sha256": "3890e6ae67d0b678aee80cec98330eba6c7f5dc12534429434f5db243cd3bb07"
    },
    "control/compiler.log": {
      "bytes": 16329,
      "sha256": "1b8a21dabf5733a55eaa688792652225854d421c3acc413f5822c3ddf3b23106"
    },
    "control/count-elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "f4b33703a5f6b90ce9b87ef079fe40bd62ddf4cf82a0972e101b344168be9de3"
    },
    "control/count-elf-headers.txt": {
      "bytes": 3080,
      "sha256": "c1c00c53297b2dad16f735b1f682baca2484a987e6a474153466250a05f6c147"
    },
    "control/count-link.log": {
      "bytes": 365,
      "sha256": "47337f7d5fe024f218c6b1176045796ae766608fcecf92b1e97d5e9d5c3892ed"
    },
    "control/dataset_backup.cpp.o.d": {
      "bytes": 14955,
      "sha256": "033975f01b3e299a7fc969b9e633f46f11fb6f1eb9515b965caab660820f982f"
    },
    "control/dataset_vacuum.cpp.o.d": {
      "bytes": 16227,
      "sha256": "f24dd8dddba2cb88bd4eaa2abecca0e67a0687c944dfbac11dd598b1f5f2bf57"
    },
    "control/digest.cpp.o.d": {
      "bytes": 12972,
      "sha256": "35a555b50a71ec743c12d2bd9f4a97c9859b9982f72cb931a753cf257dbad4f3"
    },
    "control/elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "bc96582a0f3c9efd9c64148c525623b6d82caadb4b8c789e7526165f933814cc"
    },
    "control/elf-headers.txt": {
      "bytes": 3080,
      "sha256": "2d883629d2eaed63ff95774ac289f38c1309023406e15983c9079b7dc2456783"
    },
    "control/entry.o": {
      "bytes": 1390272,
      "sha256": "6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9"
    },
    "control/entry.o.d": {
      "bytes": 19231,
      "sha256": "c3589e3c08ed9cf71bd4bf25deb2381a1619e6397d988bf9a2ed3a22d4426ca4"
    },
    "control/execution.cpp.o.d": {
      "bytes": 17627,
      "sha256": "d062a732a1b2f1eef1a579e55bd41eb70de55a42701cbd7e9ab5f9c92f131370"
    },
    "control/explore.cpp.o.d": {
      "bytes": 15013,
      "sha256": "908688a5b363a9ade18a783ef11b349a6692c820c85d14519352b562eb51c46b"
    },
    "control/hybrid.cpp.o.d": {
      "bytes": 14948,
      "sha256": "4749c6be7bef94a1765552e3e2a4fd1fc1a5d9c1ecbfce22ee579f610f3923f4"
    },
    "control/libtriplebit_core.a": {
      "bytes": 5379290,
      "sha256": "e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde"
    },
    "control/ordinary": {
      "bytes": 3878872,
      "sha256": "a35b59ae2a87b69b07e48f9c14f381762e1120fc13cd0d9a2953e9c4feca89c7"
    },
    "control/parallel_scan.cpp.o.d": {
      "bytes": 14852,
      "sha256": "2414ed8afe374ae2fb6a0e70963aac857cbcc3e65c84ef316adf5f93768229a0"
    },
    "control/query_workers.cpp.o.d": {
      "bytes": 14317,
      "sha256": "ce61366ade7f1cf79ea6ba7b34a692be2082e99d88e936f5e6e7fd543c62c201"
    },
    "control/rdf_value.cpp.o.d": {
      "bytes": 14036,
      "sha256": "331d4a4c994bd8b02457bb7194232c424efda469656968c7cb50709497378192"
    },
    "control/regex.cpp.o.d": {
      "bytes": 11815,
      "sha256": "f5dd2cce98e3e7d348e8d8f8fd84c22e430b653267008bfbdf0a6105e0c747ee"
    },
    "control/role.json": {
      "bytes": 859453,
      "sha256": "cb9420eb7b7f750168ccb2679c0ed4b2b0eed801137744bc74a7c7430a281fdd"
    },
    "control/scan.cpp.o.d": {
      "bytes": 14800,
      "sha256": "7c9ab22c8b3d3893d21260bdf86c8ec1a61baaeb5dd8ca8cce5c6b5d6f7be99c"
    },
    "control/shacl.cpp.o.d": {
      "bytes": 15354,
      "sha256": "841ce693e0ceaab8388c6c9f3aadafaa78c9b3a406358b8215639a1fdd509434"
    },
    "control/snapshot.cpp.o.d": {
      "bytes": 20441,
      "sha256": "32a2ab144f421ec339d3493ab425a5f3c3e7fa3d929fb49a870d0c2891786b32"
    },
    "control/sparql_update.cpp.o.d": {
      "bytes": 15737,
      "sha256": "1463ad47d575be30e8b50670f03f83e81d8c2027fd897a22f228df33468a7d15"
    },
    "control/storage.cpp.o.d": {
      "bytes": 16195,
      "sha256": "c1562c8ae9706d01e0c35915c39d4f19296b9d6b56845109382dc537d109efca"
    },
    "control/syntax.cpp.o.d": {
      "bytes": 14797,
      "sha256": "08f17fdb363831fd7658a80884127b8a687337be26592ec5af211d430891daf2"
    },
    "control/text.cpp.o.d": {
      "bytes": 16040,
      "sha256": "e4d6a0c1b4491d187b4a47fc334398579c396d8f02790c60f7427aea2307d2c6"
    },
    "control/uniprot-count-path": {
      "bytes": 2840576,
      "sha256": "71b5fb9f598b750d18b4a3178aeedf0caa18fbc807d6c7aad0c61ad0dff12bd1"
    },
    "control/vector.cpp.o.d": {
      "bytes": 16320,
      "sha256": "28de4beb98c1f082e0edfd07d493a9e63bf3c927d02a3026a01bc2c44a7a264e"
    },
    "control/wal_changes.cpp.o.d": {
      "bytes": 14084,
      "sha256": "c103c23906882bc636a778fb769ee1a16e7967f001525c3d162b1a8256c66cf0"
    },
    "control/wal_dictionary.cpp.o.d": {
      "bytes": 14424,
      "sha256": "7c4b2b12855d02284bb5448b0fe7c90f4ec1d11d8f1afd3fd23f890f16c0e33e"
    },
    "legacy/algebra.cpp.o.d": {
      "bytes": 18237,
      "sha256": "3890e6ae67d0b678aee80cec98330eba6c7f5dc12534429434f5db243cd3bb07"
    },
    "legacy/compiler.log": {
      "bytes": 16384,
      "sha256": "9c2a6fabb0652248b1f0f0de7369c0216291c5c96c32639663741f69a301056b"
    },
    "legacy/count-elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "ab99b5e8138f9cdc7ec578165afd45b51d9786af6df99b229a8169c532309941"
    },
    "legacy/count-elf-headers.txt": {
      "bytes": 3080,
      "sha256": "56e978ebab4e57409abd2b8d67afbc6d6f19555f62839eb94c702d1789dcb335"
    },
    "legacy/count-link.log": {
      "bytes": 365,
      "sha256": "47337f7d5fe024f218c6b1176045796ae766608fcecf92b1e97d5e9d5c3892ed"
    },
    "legacy/dataset_backup.cpp.o.d": {
      "bytes": 14955,
      "sha256": "033975f01b3e299a7fc969b9e633f46f11fb6f1eb9515b965caab660820f982f"
    },
    "legacy/dataset_vacuum.cpp.o.d": {
      "bytes": 16227,
      "sha256": "f24dd8dddba2cb88bd4eaa2abecca0e67a0687c944dfbac11dd598b1f5f2bf57"
    },
    "legacy/digest.cpp.o.d": {
      "bytes": 12972,
      "sha256": "35a555b50a71ec743c12d2bd9f4a97c9859b9982f72cb931a753cf257dbad4f3"
    },
    "legacy/elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "005ffa6e44d8c17dadc01de08726a1dc23d0caaff8fb854a679f425accea4722"
    },
    "legacy/elf-headers.txt": {
      "bytes": 3080,
      "sha256": "776a250d4789720a330ebbd2ff4f54e3e7bfda74a56fd0e2443709297e9b0642"
    },
    "legacy/entry.o": {
      "bytes": 1390272,
      "sha256": "6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9"
    },
    "legacy/entry.o.d": {
      "bytes": 19231,
      "sha256": "c3589e3c08ed9cf71bd4bf25deb2381a1619e6397d988bf9a2ed3a22d4426ca4"
    },
    "legacy/execution.cpp.o.d": {
      "bytes": 17627,
      "sha256": "d062a732a1b2f1eef1a579e55bd41eb70de55a42701cbd7e9ab5f9c92f131370"
    },
    "legacy/explore.cpp.o.d": {
      "bytes": 15013,
      "sha256": "908688a5b363a9ade18a783ef11b349a6692c820c85d14519352b562eb51c46b"
    },
    "legacy/hybrid.cpp.o.d": {
      "bytes": 14948,
      "sha256": "4749c6be7bef94a1765552e3e2a4fd1fc1a5d9c1ecbfce22ee579f610f3923f4"
    },
    "legacy/libtriplebit_core.a": {
      "bytes": 5379242,
      "sha256": "76a29e5179fd9c7f7069ce9b1e066c6095e82159de45c9584ad70518c7ba3fcc"
    },
    "legacy/ordinary": {
      "bytes": 3878872,
      "sha256": "5e9fb946b8f02521a39c3f61b2be4702969a0d57d79506bcb14366e2d7a1418c"
    },
    "legacy/parallel_scan.cpp.o.d": {
      "bytes": 14852,
      "sha256": "2414ed8afe374ae2fb6a0e70963aac857cbcc3e65c84ef316adf5f93768229a0"
    },
    "legacy/query_workers.cpp.o.d": {
      "bytes": 14317,
      "sha256": "ce61366ade7f1cf79ea6ba7b34a692be2082e99d88e936f5e6e7fd543c62c201"
    },
    "legacy/rdf_value.cpp.o.d": {
      "bytes": 14036,
      "sha256": "331d4a4c994bd8b02457bb7194232c424efda469656968c7cb50709497378192"
    },
    "legacy/regex.cpp.o.d": {
      "bytes": 11815,
      "sha256": "f5dd2cce98e3e7d348e8d8f8fd84c22e430b653267008bfbdf0a6105e0c747ee"
    },
    "legacy/role.json": {
      "bytes": 859507,
      "sha256": "d7011ac2cdc9542e0ee560a6e12156334f13e982eeec2bad4f4ef6ea88c6ec4f"
    },
    "legacy/scan.cpp.o.d": {
      "bytes": 14800,
      "sha256": "7c9ab22c8b3d3893d21260bdf86c8ec1a61baaeb5dd8ca8cce5c6b5d6f7be99c"
    },
    "legacy/shacl.cpp.o.d": {
      "bytes": 15354,
      "sha256": "841ce693e0ceaab8388c6c9f3aadafaa78c9b3a406358b8215639a1fdd509434"
    },
    "legacy/snapshot.cpp.o.d": {
      "bytes": 20441,
      "sha256": "32a2ab144f421ec339d3493ab425a5f3c3e7fa3d929fb49a870d0c2891786b32"
    },
    "legacy/sparql_update.cpp.o.d": {
      "bytes": 15737,
      "sha256": "1463ad47d575be30e8b50670f03f83e81d8c2027fd897a22f228df33468a7d15"
    },
    "legacy/storage.cpp.o.d": {
      "bytes": 16195,
      "sha256": "c1562c8ae9706d01e0c35915c39d4f19296b9d6b56845109382dc537d109efca"
    },
    "legacy/syntax.cpp.o.d": {
      "bytes": 14797,
      "sha256": "08f17fdb363831fd7658a80884127b8a687337be26592ec5af211d430891daf2"
    },
    "legacy/text.cpp.o.d": {
      "bytes": 16040,
      "sha256": "e4d6a0c1b4491d187b4a47fc334398579c396d8f02790c60f7427aea2307d2c6"
    },
    "legacy/uniprot-count-path": {
      "bytes": 2840576,
      "sha256": "eaccd6dfe192c428451d68faa8e9e4cfb452d6fddc1cf766179ebb933f40e7a2"
    },
    "legacy/vector.cpp.o.d": {
      "bytes": 16320,
      "sha256": "28de4beb98c1f082e0edfd07d493a9e63bf3c927d02a3026a01bc2c44a7a264e"
    },
    "legacy/wal_changes.cpp.o.d": {
      "bytes": 14084,
      "sha256": "c103c23906882bc636a778fb769ee1a16e7967f001525c3d162b1a8256c66cf0"
    },
    "legacy/wal_dictionary.cpp.o.d": {
      "bytes": 14424,
      "sha256": "7c4b2b12855d02284bb5448b0fe7c90f4ec1d11d8f1afd3fd23f890f16c0e33e"
    },
    "manifest.json": {
      "bytes": 11871,
      "sha256": "f272157961c1988deaa89f9cd1671bac8c21d6fbd237daad20b59e4d3ce36c75"
    }
  },
  "binaries": {
    "control": {
      "bytes": 2840576,
      "sha256": "71b5fb9f598b750d18b4a3178aeedf0caa18fbc807d6c7aad0c61ad0dff12bd1"
    },
    "legacy": {
      "bytes": 2840576,
      "sha256": "eaccd6dfe192c428451d68faa8e9e4cfb452d6fddc1cf766179ebb933f40e7a2"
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
    need(p==ACTUAL_STATIC_PINS,'only exact frozen independently reviewed static pin set')
    need(type(p) is dict and set(p)=={'run','job','artifact_id','zip','independent_raw_proof_sha256','members','binaries'},'exact future static pin schema')
    need(all(integer(p[k],maximum=(1<<63)-1) for k in ('run','job','artifact_id')) and pin_info(p['zip'],TOTAL_CAP) and shape(p['independent_raw_proof_sha256']),'exact actual static provider/ZIP/proof pins')
    need(type(p['members']) is dict and set(p['members'])==MEMBERS and all(pin_info(v,member_cap(n)) for n,v in p['members'].items()) and sum(v['bytes'] for v in p['members'].values())<=TOTAL_CAP,'complete exact bounded successful member pin set')
    need(type(p['binaries']) is dict and set(p['binaries'])==set(SOURCE) and all(p['binaries'][r]==p['members'][r+'/uniprot-count-path'] for r in SOURCE),'role exact binary pins')
    need(p['binaries']['control']['sha256']!=p['binaries']['legacy']['sha256'],'indistinguishable role executable HOLD')
    return p
def runtime_pins(p):
    need(type(p) is dict and set(p)=={'head','tree','source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256'},'exact reviewed runtime/source/stock/live-input pin schema')
    need(shape(p['head'],40) and shape(p['tree'],40) and all(shape(p[k]) for k in ('source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256')),'every future runtime pin complete')
    return p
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
            cap=member_cap(n)
            need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and integer(i.file_size,maximum=cap) and i.file_size==p['members'][n]['bytes'],'exact regular bounded member before content read')
        fs={i.filename:z.read(i) for i in rows} # zipfile verifies each member CRC
    need(all(info(b)==p['members'][n] for n,b in fs.items()),'every exact actual raw member')
    checks=''.join(sha(fs[n])+'  '+n+'\n' for n in sorted(MEMBERS-{'SHA256SUMS'})).encode('ascii')
    need(fs['SHA256SUMS']==checks,'exact raw canonical successful checksum inventory')
    evidence=parse(raw_proof)
    need(evidence['run']==p['run'] and evidence['job']==p['job'] and evidence['head']==COMPILE_HEAD and evidence['tree']==COMPILE_TREE and evidence['parent']==DIAGNOSTIC_SOURCE and evidence['actual']['members']==p['members'] and evidence['actual']['artifact']==p['zip'] and len(evidence['provider']['artifacts'])==1 and evidence['provider']['artifacts'][0]['id']==p['artifact_id'] and evidence['provider']['artifacts'][0]['digest']=='sha256:'+p['zip']['sha256'],'exact independent actual producer and member proof')
    need(sha(fs['manifest.json'])==PRODUCER_MANIFEST_SHA,'exact actual raw producer manifest')
    m=parse(fs['manifest.json'])
    need(m['kind']=='count-control-scan-uniprot-compile-only' and m['head']==COMPILE_HEAD and m['parent']==DIAGNOSTIC_SOURCE and all(m[k] is False for k in ('native','real_data_used','performance_claim')),'exact compiler-only candidate identity and no native/data/timing')
    q=m['helper'];need(q['previous_current_exact'] is True and q['same_helper_once'] is True and q['deps_sha256']=='b095a79d1d91f18b9a8afecc4cea96b5cc40511d3fe1f9833a3d31b35c9a9b17','actual common helper and previous current identity')
    helper=info(fs['common/common.o'])
    need(helper=={'bytes':131216,'sha256':'b8076da7bcd4582f6ca4e0338f5611a6b72034521335e459756fe88660618e4b'},'exact prior common raw helper')
    for role in SOURCE:
        r=q['roles'][role];prior=m['pins']['roles'][role];s=SOURCE[role]
        stage={'leaves':s['leaves'],'dirs':s['dirs'],'digest':s['canonical_leaf_inventory_sha256']}
        need(q['source']==stage and prior['source']==stage,'same exact static source for both roles')
        need(r['binary']==p['binaries'][role]==info(fs[role+'/uniprot-count-path']) and r['archive']==prior['archive']==info(fs[role+'/libtriplebit_core.a']) and r['helper']==helper and r['profile_defined_once'] is True,'exact linked role ELF, archive and common object')
        receipt=parse(fs[role+'/role.json'])
        need(type(receipt['mode']) is (type(None) if role=='control' else int) and receipt['mode']==SCAN_MODE[role] and receipt['source_before']==receipt['source_after']==stage and set(receipt['objects'])==set(CORE) and len(receipt['recipes'])==25,'exact source and physical compile macro role')
        macro_flags=[z for row in receipt['recipes'] for z in row if z.startswith('-D'+SCAN_MACRO)]
        need(macro_flags==([] if role=='control' else ['-D'+SCAN_MACRO+'=1']) and (role=='control' or any(row for row in receipt['recipes'] if '-D'+SCAN_MACRO+'=1' in row and '/src/storage/scan.cpp' in row[row.index('-c')+1])),'sole scan TU diagnostic definition, not wire alias')
    need(q['roles']['control']['link']==q['roles']['legacy']['link'] and p['binaries']['control']=={'bytes':2840576,'sha256':'71b5fb9f598b750d18b4a3178aeedf0caa18fbc807d6c7aad0c61ad0dff12bd1'},'exact historical current control ELF and same link recipe')
    return fs

def _check_ci(ci,r):
    need(type(ci) is dict and set(ci)=={'run_id','run_attempt','head_sha','job'} and type(ci['run_id']) is str and re.fullmatch('[1-9][0-9]*',ci['run_id']) and ci['run_attempt']=='1' and ci['head_sha']==r['head'] and ci['job']==JOB,'exact reviewed first dedicated CI coordinate')
    return ci

CONTEXT_FIELDS={'ci','index','source_set_sha256','provider_sha256','transport_receipt_sha256','batch_intent_sha256','previous_arm_normal_sha256','runtime_source_sha256'}
def _coord_binding(raw,observed,p,r):
    static_pins(p)
    need(type(observed) is dict and set(observed)==CONTEXT_FIELDS,'expected independently observed context')
    i=observed['index'];need(integer(i,0,3),'exact external arm index')
    ci=_check_ci(observed['ci'],r);role=ORDER[i];s=SOURCE[role];b=p['binaries'][role]
    need(observed['source_set_sha256']==r['source_set_sha256'] and all(shape(observed[k]) for k in ('provider_sha256','transport_receipt_sha256','batch_intent_sha256','runtime_source_sha256')),'bound actual source/provider/transport/intent')
    prev=observed['previous_arm_normal_sha256'];need(prev is None if i==0 else shape(prev),'exact prior normal serial chain')
    want={'kind':'scan-count-diagnostic-arm-coordinate-v1',**observed,'role':role,'wire_mode':WIRE,'scan_macro_mode':SCAN_MODE[role],'source_commit':s['commit'],'source_tree':s['tree'],'binary_sha256':b['sha256'],'binary_bytes':b['bytes'],'pair_artifact_sha256':p['zip']['sha256'],'pair_artifact_id':p['artifact_id']}
    need(canonical_read(raw)==want and raw==canonical(want),'exact per-index external role, source/tree/binary/artifact and wire0')
    return want
