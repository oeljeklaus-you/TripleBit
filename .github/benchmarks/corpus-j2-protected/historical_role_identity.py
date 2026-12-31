"""Pure exact static/observed identities for the historical COUNT comparison.

No authority issuer, runner, subprocess, file/network access or executable entry point.
The external reviewed first-ref workflow and physical guard remain mandatory.
Detached approval verification is deliberately absent: actual receipts use the
reviewed source-context/one-attempt envelope, not a fabricated approval hash.
"""
import hashlib,io,json,re,stat,zipfile

ORDER=('control','candidate','candidate','control')
SINK_MACRO='TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK'
SINK_MODE={'control':None,'candidate':1}
WIRE=0
STABLE='4b7f88dbe75af122e3491b1eb15a2daa6ca31e60'
CURRENT='c488ccf8c06819e51d739878225f368909c0ad56'
COMPILE_HEAD='b8450eecf840dc03b2d32d60a13a5a6580c1e7fe'
COMPILE_TREE='4d6a175d170834182b71737321de1eba86a2ac7d'
DIAGNOSTIC_SOURCE='6f609384cd3b3f972b6132eb16f86cc57f5aa775'
DIAGNOSTIC_TREE='2304a5d4f9b65b828fa2886e8bc5fddf6444acf6'
PRODUCER_MANIFEST_SHA='0bf24fa65c14c5348b3cd9baa312dd63bcfcf83b1893bd66fdde55928b7152ab'
SECOND_STATIC_PROOF_SHA='623e777d85f6acae98af59814647274f2121ccf2035fdd2db77bf10ee3f88b28'
PRIMARY_PROJECTION_SHA='cf7cb66057c85c55dee1504d2b458a974de79b89d0b7c9b82fe79b767d0717fa'
SECOND_PROJECTION_SHA='b07feb19a75b71a152351051351c778073b67f96052c25d50a6f156ccc81141c'
PRIOR_SCAN_HOLD_PROJECTION_SHA='53d2a6c14db4e38cd1c742b0cf70243f7afd76bdab7c2910076d3602de33cc8a'
PRIOR_HISTORICAL_COUNT_HOLD_SHA='63544c34b4742016e4b94f3b636dc10fc50db8b1604a374633896e1c3ea19f9b'
SOURCE_GATE_SHA='c9d6c036114c545ea9b9d008615804ea738ffeb13942771e7e5e9ad1b306efb5'
PLAN_SHA='fadfe67fc8d6e53bc6f07c5036bba3ea26c0949cdaa6325a618e6546d7a97611'
ORIGINAL_GUARD_PINS_SHA='58a0190340554bb4e12d46a8ad98f3ce176cb38174f0e3ddef4d000ff2da709e'
STABLE_HISTORY_PROOF_SHA='dc29e534e9f85a3111f3da2cf6fa004fef19c0b5c91ae3e2c82baeafc2d1c75d'
PRIOR_J2_HOLD_SHA='38e9fb4b6f13392ab24953402ddc9110cde872996183dc59972b8734db9fcb86'
BRANCH='refs/heads/validation/corpus-uniprot-mandatory-count-sink-protected-abba-20270101'
JOB='corpus-j2-protected-abba'
AUTH_REF='one-fixed-uniprot-mandatory-count-sink-arm-v1'
SCOPE='one fixed sealed UniProt 2026_04 historical COUNT matched resident query arm, 14470954 bytes only; no network/write'
PROTOCOL='sealed-memfd-fixed-uniprot-count-r-d-c-close-g-eof-v1'
BINARY='/bench/fixed-db-input/uniprot-fixed-db'
INTERP='/lib64/ld-linux-x86-64.so.2'
MIB=1<<20
MEMBER_CAP=16*MIB
TOTAL_CAP=32*MIB
LOG_CAP=2_000_000
LIMITS={'as_soft':256*MIB,'as_hard':1024*MIB,'aggregate_rss':1024*MIB,'workspace_min':5*1024*MIB,'tmp_min':2*1024*MIB,'scratch_max':1280*MIB,'output_max':MIB,'deadline_s':180,'quiet_samples':5,'quiet_each_cpu_max_pct':25,'cleanup_reserve_s':5}
SOURCE={r:{'commit':DIAGNOSTIC_SOURCE,'tree':DIAGNOSTIC_TREE,'leaves':1496,'dirs':54,'canonical_leaf_inventory_sha256':'311340af9d1ccdc94262d7e89a2f3823e14f4cb298aad89033763e08cde11c8b'} for r in ORDER}
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
ROLE_FILES={'compiler.log','libtriplebit_core.a','entry.o','entry.o.d','ordinary','elf-headers.txt','elf-dynamic.txt','role.json','count-link.log','uniprot-count-path','count-elf-headers.txt','count-elf-dynamic.txt'}|{n.rsplit('/',1)[1]+'.o.d' for n in CORE}
COMMON_FILES={'common.o','common.d','common.su','helper-nm.txt','section.json','helper-dependencies.json','helper-build.log'}
MEMBERS={'manifest.json','SHA256SUMS'}|{r+'/'+n for r in SOURCE for n in ROLE_FILES}|{'common/'+n for n in COMMON_FILES}
def member_cap(n):return LOG_CAP if n=='SHA256SUMS' or n.rsplit('/',1)[-1].endswith(('.log','.txt','.json','.d','.su')) else MEMBER_CAP

# Exact independently reviewed raw compiler artifact. Static identity only;
# it cannot grant runtime or network permission.
ACTUAL_STATIC_PINS={
  "run": 53011195026,
  "job": 164141179815,
  "artifact_id": 18348817233,
  "zip": {
    "bytes": 10131945,
    "sha256": "3a32a41ca33ba82a1a5df9f78dfadb4e59c3e257d5fa9e331b3e4eea021df3be"
  },
  "independent_raw_proof_sha256": "3a746aa8ad20508656f82e1dbafc2ff901c95cb7d3e299affea90d94d9af5c82",
  "members": {
    "SHA256SUMS": {
      "bytes": 6738,
      "sha256": "0b47b2488a438afbde657916acc750f6fae614eb81e3a4f460a5aa10c82d9907"
    },
    "candidate/algebra.cpp.o.d": {
      "bytes": 18237,
      "sha256": "3890e6ae67d0b678aee80cec98330eba6c7f5dc12534429434f5db243cd3bb07"
    },
    "candidate/compiler.log": {
      "bytes": 16372,
      "sha256": "5d0389c87d40b397f0de7b863847734e79acdc57ef11ad5797cd4f3df2684412"
    },
    "candidate/count-elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "9bf037e5302689e62e20c540b2f2398572eac09de070e420a8104c030cb41956"
    },
    "candidate/count-elf-headers.txt": {
      "bytes": 3080,
      "sha256": "cf1b0e652fce243997f73778226168b1407202bdd234e09e0371e12e91f9753a"
    },
    "candidate/count-link.log": {
      "bytes": 365,
      "sha256": "47337f7d5fe024f218c6b1176045796ae766608fcecf92b1e97d5e9d5c3892ed"
    },
    "candidate/dataset_backup.cpp.o.d": {
      "bytes": 14955,
      "sha256": "033975f01b3e299a7fc969b9e633f46f11fb6f1eb9515b965caab660820f982f"
    },
    "candidate/dataset_vacuum.cpp.o.d": {
      "bytes": 16227,
      "sha256": "f24dd8dddba2cb88bd4eaa2abecca0e67a0687c944dfbac11dd598b1f5f2bf57"
    },
    "candidate/digest.cpp.o.d": {
      "bytes": 12972,
      "sha256": "35a555b50a71ec743c12d2bd9f4a97c9859b9982f72cb931a753cf257dbad4f3"
    },
    "candidate/elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "69e182e6a9c9d84b01cb3658bf6797f69cdd28782b6bc9c11d57ecb7083603a3"
    },
    "candidate/elf-headers.txt": {
      "bytes": 3080,
      "sha256": "9c45c38ba91e8be0cd0807904ffafb666dcbe7e285d8d65c202a74f3bda5d955"
    },
    "candidate/entry.o": {
      "bytes": 1390272,
      "sha256": "6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9"
    },
    "candidate/entry.o.d": {
      "bytes": 19231,
      "sha256": "c3589e3c08ed9cf71bd4bf25deb2381a1619e6397d988bf9a2ed3a22d4426ca4"
    },
    "candidate/execution.cpp.o.d": {
      "bytes": 17627,
      "sha256": "d062a732a1b2f1eef1a579e55bd41eb70de55a42701cbd7e9ab5f9c92f131370"
    },
    "candidate/explore.cpp.o.d": {
      "bytes": 15013,
      "sha256": "908688a5b363a9ade18a783ef11b349a6692c820c85d14519352b562eb51c46b"
    },
    "candidate/hybrid.cpp.o.d": {
      "bytes": 14948,
      "sha256": "4749c6be7bef94a1765552e3e2a4fd1fc1a5d9c1ecbfce22ee579f610f3923f4"
    },
    "candidate/libtriplebit_core.a": {
      "bytes": 5395914,
      "sha256": "c57852256abd67fedb28d48342eba78d51f68dc174ab2f518c375069b162f901"
    },
    "candidate/ordinary": {
      "bytes": 3889232,
      "sha256": "711da97f5c2b0262e011214a7ae5b5d2eaeac6acd89a8d95e89deac7d8e200aa"
    },
    "candidate/parallel_scan.cpp.o.d": {
      "bytes": 14852,
      "sha256": "2414ed8afe374ae2fb6a0e70963aac857cbcc3e65c84ef316adf5f93768229a0"
    },
    "candidate/query_workers.cpp.o.d": {
      "bytes": 14317,
      "sha256": "ce61366ade7f1cf79ea6ba7b34a692be2082e99d88e936f5e6e7fd543c62c201"
    },
    "candidate/rdf_value.cpp.o.d": {
      "bytes": 14036,
      "sha256": "331d4a4c994bd8b02457bb7194232c424efda469656968c7cb50709497378192"
    },
    "candidate/regex.cpp.o.d": {
      "bytes": 11815,
      "sha256": "f5dd2cce98e3e7d348e8d8f8fd84c22e430b653267008bfbdf0a6105e0c747ee"
    },
    "candidate/role.json": {
      "bytes": 859495,
      "sha256": "d73df4a9585c209912276e42d7251afd233b017d9430e3c7e07e19dd409baf78"
    },
    "candidate/scan.cpp.o.d": {
      "bytes": 14800,
      "sha256": "7c9ab22c8b3d3893d21260bdf86c8ec1a61baaeb5dd8ca8cce5c6b5d6f7be99c"
    },
    "candidate/shacl.cpp.o.d": {
      "bytes": 15354,
      "sha256": "841ce693e0ceaab8388c6c9f3aadafaa78c9b3a406358b8215639a1fdd509434"
    },
    "candidate/sparql_update.cpp.o.d": {
      "bytes": 15737,
      "sha256": "1463ad47d575be30e8b50670f03f83e81d8c2027fd897a22f228df33468a7d15"
    },
    "candidate/snapshot.cpp.o.d": {
      "bytes": 20441,
      "sha256": "32a2ab144f421ec339d3493ab425a5f3c3e7fa3d929fb49a870d0c2891786b32"
    },
    "candidate/storage.cpp.o.d": {
      "bytes": 16195,
      "sha256": "c1562c8ae9706d01e0c35915c39d4f19296b9d6b56845109382dc537d109efca"
    },
    "candidate/syntax.cpp.o.d": {
      "bytes": 14797,
      "sha256": "08f17fdb363831fd7658a80884127b8a687337be26592ec5af211d430891daf2"
    },
    "candidate/text.cpp.o.d": {
      "bytes": 16040,
      "sha256": "e4d6a0c1b4491d187b4a47fc334398579c396d8f02790c60f7427aea2307d2c6"
    },
    "candidate/uniprot-count-path": {
      "bytes": 2855032,
      "sha256": "851dc59cf5064fb427bb4f75defc486f7561fc2ce8844b976dbbfde072d4470c"
    },
    "candidate/vector.cpp.o.d": {
      "bytes": 16320,
      "sha256": "28de4beb98c1f082e0edfd07d493a9e63bf3c927d02a3026a01bc2c44a7a264e"
    },
    "candidate/wal_changes.cpp.o.d": {
      "bytes": 14084,
      "sha256": "c103c23906882bc636a778fb769ee1a16e7967f001525c3d162b1a8256c66cf0"
    },
    "candidate/wal_dictionary.cpp.o.d": {
      "bytes": 14424,
      "sha256": "7c4b2b12855d02284bb5448b0fe7c90f4ec1d11d8f1afd3fd23f890f16c0e33e"
    },
    "common/common.d": {
      "bytes": 15244,
      "sha256": "329e031407f4f54c0fb49d41ab72adf991a4e23bd6341f1c0d1c6ba4eab54375"
    },
    "common/common.o": {
      "bytes": 132080,
      "sha256": "4a3b72f8c775ffd457f1560d37f0a4d7a1f9fa019ad2979952049befb07b07aa"
    },
    "common/common.su": {
      "bytes": 10029,
      "sha256": "3433ec217e9d41633e338222a4573c00122aa02849338c065194d43a9e764279"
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
      "sha256": "1a2aa787abf1d404f2d2e416ef0c7f185cd79c1c3e343be8538de33e976e200e"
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
      "sha256": "94f9ce263b90d723b3c1aff7492bede3de6da0d635a6bfc3073eb21aafb59653"
    },
    "control/count-elf-headers.txt": {
      "bytes": 3080,
      "sha256": "b05aa3936b9b46b38dff9d1da1d181eb598ee30c222c03ce0c7e844c4aa500f5"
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
      "sha256": "273249221b2982a877a46bf084c261a8c4cf1d3111113eb0c481b4c80fbdddd9"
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
      "sha256": "fade86a9102b1d3b702cde7f03759fcccddb64c4b8382df8a95128c38116c6c8"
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
    "manifest.json": {
      "bytes": 14620,
      "sha256": "0bf24fa65c14c5348b3cd9baa312dd63bcfcf83b1893bd66fdde55928b7152ab"
    }
  },
  "binaries": {
    "control": {
      "bytes": 2840576,
      "sha256": "fade86a9102b1d3b702cde7f03759fcccddb64c4b8382df8a95128c38116c6c8"
    },
    "candidate": {
      "bytes": 2855032,
      "sha256": "851dc59cf5064fb427bb4f75defc486f7561fc2ce8844b976dbbfde072d4470c"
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
    need(p['binaries']['control']['sha256']!=p['binaries']['candidate']['sha256'],'indistinguishable role executable HOLD')
    return p
def runtime_pins(p):
    need(type(p) is dict and set(p)=={'head','tree','source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256'},'exact reviewed runtime/source/stock/live-input pin schema')
    need(shape(p['head'],40) and shape(p['tree'],40) and all(shape(p[k]) for k in ('source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256')),'every future runtime pin complete')
    return p
def _verify_pair(raw,raw_proof,second_raw,p):
    static_pins(p)
    need(type(raw) is bytes and len(raw)==p['zip']['bytes']<=TOTAL_CAP and sha(raw)==p['zip']['sha256'],'exact pinned actual compiler ZIP')
    need(type(raw_proof) is bytes and 0<len(raw_proof)<=MIB and sha(raw_proof)==PRIMARY_PROJECTION_SHA,'exact independently audited raw proof bytes')
    need(type(second_raw) is bytes and 0<len(second_raw)<=MIB and sha(second_raw)==SECOND_PROJECTION_SHA,'exact independent second raw proof bytes')
    second=parse(second_raw)
    need(second['kind']=='mandatory-count-sink-independent-second-static-proof-projection-v1' and second['raw_proof_sha256']==SECOND_STATIC_PROOF_SHA and second['raw_proof_bytes']==17653 and second['review_status']=='PASS_COMPILER_ONLY_NO_RUNTIME_NO_PERFORMANCE' and second['member_map_sha256']==sha(json.dumps(p['members'],sort_keys=True,separators=(',',':')).encode('ascii')) and second['run']==p['run'] and second['job']==p['job'] and second['head']==COMPILE_HEAD and second['tree']==COMPILE_TREE and second['parent']==DIAGNOSTIC_SOURCE and second['artifact']==p['artifact_id'] and second['zip']==p['zip'] and second['members']==75 and second['total_uncompressed_bytes']==29730846 and second['checksums_sha256']==p['members']['SHA256SUMS']['sha256'] and second['raw_manifest_sha256']==PRODUCER_MANIFEST_SHA and second['only_changed_core_object']=='algebra.cpp.o' and second['all_other_20_objects_identical'] is True and all(second[k] is False for k in ('native','data','timing')),'exact second independent public projection')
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
    need(evidence['kind']=='mandatory-count-sink-independent-static-proof-projection-v1' and evidence['raw_proof_sha256']==p['independent_raw_proof_sha256'] and evidence['raw_proof_bytes']==19829 and evidence['review_status']=='ACTUAL_RAW_MATCHED_COMPILER_PASS_ONLY_STOCK_PENDING_NO_RUNTIME' and evidence['member_map_raw_sha256']=='3517a3e4191c0723b3ef81bd01da7ffa6511e4e10843faeaf2e21987163d5b08' and evidence['run']==p['run'] and evidence['job']==p['job'] and evidence['head']==COMPILE_HEAD and evidence['tree']==COMPILE_TREE and evidence['parent']==DIAGNOSTIC_SOURCE and evidence['artifact']==p['artifact_id'] and evidence['zip']==p['zip'] and evidence['total_uncompressed_bytes']==29730846 and evidence['members']==75 and evidence['checksums_sha256']==p['members']['SHA256SUMS']['sha256'] and evidence['raw_manifest']==p['members']['manifest.json'] and evidence['core_changed']==['algebra.cpp.o'] and all(evidence[k] is False for k in ('native','data','timing')),'exact independent first public static projection')
    need(sha(fs['manifest.json'])==PRODUCER_MANIFEST_SHA,'exact compiler manifest')
    need(info(fs['common/common.o'])=={'bytes':132080,'sha256':'4a3b72f8c775ffd457f1560d37f0a4d7a1f9fa019ad2979952049befb07b07aa'},'exact common matched helper')
    for role in SOURCE:
        s=SOURCE[role];stage={'leaves':s['leaves'],'dirs':s['dirs'],'digest':s['canonical_leaf_inventory_sha256']}
        receipt=parse(fs[role+'/role.json'])
        need(type(receipt['mode']) is (type(None) if role=='control' else int) and receipt['mode']==SINK_MODE[role] and receipt['source_before']==receipt['source_after']==stage and set(receipt['objects'])==set(CORE) and len(receipt['recipes'])==25,'exact role source and compile receipt')
        flags=[z for row in receipt['recipes'] for z in row if z.startswith('-D'+SINK_MACRO)]
        need(flags==([] if role=='control' else ['-D'+SINK_MACRO+'=1']) and (role=='control' or any(row for row in receipt['recipes'] if '-D'+SINK_MACRO+'=1' in row and '/src/query/algebra.cpp' in row[row.index('-c')+1])),'sole algebra TU candidate definition')
    need(evidence['helper']==p['members']['common/common.o'] and all(evidence['roles'][r]['archive']==p['members'][r+'/libtriplebit_core.a'] and evidence['roles'][r]['elf']==p['binaries'][r] for r in SOURCE),'exact role archives and common helper projection')
    need(second['control_archive']==p['members']['control/libtriplebit_core.a'] and second['candidate_archive']==p['members']['candidate/libtriplebit_core.a'],'second raw archive projection')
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
    want={'kind':'mandatory-count-sink-arm-coordinate-v1',**observed,'role':role,'wire_mode':WIRE,'sink_macro_mode':SINK_MODE[role],'source_commit':s['commit'],'source_tree':s['tree'],'binary_sha256':b['sha256'],'binary_bytes':b['bytes'],'pair_artifact_sha256':p['zip']['sha256'],'pair_artifact_id':p['artifact_id']}
    need(canonical_read(raw)==want and raw==canonical(want),'exact per-index external role, source/tree/binary/artifact and wire0')
    return want
