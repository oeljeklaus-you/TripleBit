"""Pure exact static/observed identities for the historical COUNT comparison.

No authority issuer, runner, subprocess, file/network access or executable entry point.
The external reviewed first-ref workflow and physical guard remain mandatory.
Detached approval verification is deliberately absent: actual receipts use the
reviewed source-context/one-attempt envelope, not a fabricated approval hash.
"""
import hashlib,io,json,re,stat,zipfile

ORDER=('control','candidate','candidate','control')
SINK_MACRO='TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK'
SINK_MODE={'control':0,'candidate':1}
WIRE=0
STABLE='4b7f88dbe75af122e3491b1eb15a2daa6ca31e60'
CURRENT='c488ccf8c06819e51d739878225f368909c0ad56'
COMPILE_HEAD='30af855673c105e9a142fa717fb37f3e21bc546d'
COMPILE_TREE='05e06c23abdb89e4d6596eb93d96af2e8ce4be70'
DIAGNOSTIC_SOURCE=CURRENT
DIAGNOSTIC_TREE='e3694cd03f4761e475f2ffd9981afa12ca1d9826'
PRODUCER_MANIFEST_SHA='0d37b254830d4534e76af6b1bd5b61abfddf767d067a7001196ef759a86aade1'
SECOND_STATIC_PROOF_SHA='516391ae4f8115ef14bd56d37b5cdf955800f303497eae3c891e033a19110154'
PRIMARY_PROJECTION_SHA='e3a02fe8829d11d6ecc820603448eedf467c3b98b8939d5cd6ac55fb6b2db1ef'
SECOND_PROJECTION_SHA='037ee355da729cf64b08b49eb7c4241897899d1efd7e54b40bcaa30f3cb1facb'
PRIOR_SCAN_HOLD_PROJECTION_SHA='53d2a6c14db4e38cd1c742b0cf70243f7afd76bdab7c2910076d3602de33cc8a'
PRIOR_HISTORICAL_COUNT_HOLD_SHA='63544c34b4742016e4b94f3b636dc10fc50db8b1604a374633896e1c3ea19f9b'
SOURCE_GATE_SHA='c9d6c036114c545ea9b9d008615804ea738ffeb13942771e7e5e9ad1b306efb5'
PLAN_SHA='f244d572ecdcea355ef1139f2e10e73ef14201a2569ccaf6e6aa0b44232c96e1'
ORIGINAL_GUARD_PINS_SHA='58a0190340554bb4e12d46a8ad98f3ce176cb38174f0e3ddef4d000ff2da709e'
STABLE_HISTORY_PROOF_SHA='dc29e534e9f85a3111f3da2cf6fa004fef19c0b5c91ae3e2c82baeafc2d1c75d'
PRIOR_J2_HOLD_SHA='38e9fb4b6f13392ab24953402ddc9110cde872996183dc59972b8734db9fcb86'
BRANCH='refs/heads/validation/corpus-uniprot-mandatory-count-sink-expanded-protected-abba-20270101'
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
ROLE_FOLDER={'control':'off','candidate':'on'}
SOURCE={r:{'commit':COMPILE_HEAD,'tree':COMPILE_TREE,'leaves':1491,'dirs':52,'canonical_leaf_inventory_sha256':'ec82b988c5b3ff2d6fb8fdb83573112d304935267d00469fcacb08a29b15b533'} for r in ORDER}
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
ROLE_FILES={'compiler.log','libtriplebit_core.a','role.json','count-link.log','uniprot-count-expanded','count-elf-headers.txt','count-elf-dynamic.txt','count-nm.txt'}|{n.rsplit('/',1)[1]+'.o.d' for n in CORE}
COMMON_FILES={'common.o','common.d','common.su','helper-nm.txt','section.json','helper-dependencies.json','helper-build.log'}
MEMBERS={'manifest.json','SHA256SUMS'}|{r+'/'+n for r in ROLE_FOLDER.values() for n in ROLE_FILES}|{'common/'+n for n in COMMON_FILES}
def member_cap(n):return LOG_CAP if n=='SHA256SUMS' or n.rsplit('/',1)[-1].endswith(('.log','.txt','.json','.d','.su')) else MEMBER_CAP

# Exact independently reviewed raw compiler artifact. Static identity only;
# it cannot grant runtime or network permission.
ACTUAL_STATIC_PINS={
  "run": 53035203332,
  "job": 164221035165,
  "artifact_id": 18358369376,
  "zip": {
    "bytes": 6477311,
    "sha256": "13e624ae7e4b9fb1ff10e081e5b6f2ce78e257dbf5318d1c1f3bad480b59d0d7"
  },
  "independent_raw_proof_sha256": "35eb2303132ad7cbd1c0d7c156594691280c69647fab7a751eddf0f929b67ca7",
  "members": {
    "SHA256SUMS": {
      "bytes": 5735,
      "sha256": "e3ceba15b734e4ee8441a9fff86851d08104dffb815c565f0898189fbdc0712e"
    },
    "common/common.d": {
      "bytes": 15269,
      "sha256": "e28dff01094f19601c9dc3a65f95b610397562e4b14ba1ccd016f5cf232f6ac1"
    },
    "common/common.o": {
      "bytes": 161792,
      "sha256": "cdb273892fcd87a0e4583c83734f003bc32251c99c83e623bdbbaff6c59c9eb0"
    },
    "common/common.su": {
      "bytes": 11629,
      "sha256": "d5b9014d03419ab2616fde9c7392ca19189856d29dbe31b65edce00e9811c9c2"
    },
    "common/helper-build.log": {
      "bytes": 441,
      "sha256": "19588cf734dae2216b7cf819fa61f849e0d1fa9d16bc60cb4eea070000935365"
    },
    "common/helper-dependencies.json": {
      "bytes": 53733,
      "sha256": "0e92e0bdee3189fe9b3c01ad904f5fa530b88075e5c1e46ddf6150c0c3351093"
    },
    "common/helper-nm.txt": {
      "bytes": 3162,
      "sha256": "e2c86b0abaf78f2ac15c45fa21d9183175e5fc6ac69feae32670c08b3da605a1"
    },
    "common/section.json": {
      "bytes": 17288,
      "sha256": "6d9f7754cc22b4778a55737b4ac2fab55b591c95f4174f4141eae774b340787d"
    },
    "manifest.json": {
      "bytes": 18712,
      "sha256": "0d37b254830d4534e76af6b1bd5b61abfddf767d067a7001196ef759a86aade1"
    },
    "off/algebra.cpp.o.d": {
      "bytes": 17901,
      "sha256": "b380bf6b53a55dbbc666a55e4bdf9d933c0df9adb650992175b8cc42d7c387cb"
    },
    "off/compiler.log": {
      "bytes": 13955,
      "sha256": "c0f201f70e1809154f52d3ff339986f80e1a8a309df9cf782f8d928793b161a3"
    },
    "off/count-elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "adcd5c207e51187b02dae8ffb57a32d7ce201a361fe74b7e2db1d4199b6dde4c"
    },
    "off/count-elf-headers.txt": {
      "bytes": 3080,
      "sha256": "26e2fb3b5e3a4f1c76ea003ea7fb377b7f68a37f0ffa7827aeec6df8fb8f02b8"
    },
    "off/count-link.log": {
      "bytes": 390,
      "sha256": "79efe14c3952617e965919fb9c67d21d3ccc76d5d2529f3067202dab386a9ea4"
    },
    "off/count-nm.txt": {
      "bytes": 519736,
      "sha256": "11f69427f9bbaf1dc13249e6f3587b78e9823125a32d8bafe07cec57225dae0b"
    },
    "off/dataset_backup.cpp.o.d": {
      "bytes": 14885,
      "sha256": "f4da7e74fb9b86fca7dc924c1bc2f227dc0e2eb8698117e63a6b01ffe27a632a"
    },
    "off/dataset_vacuum.cpp.o.d": {
      "bytes": 16087,
      "sha256": "77e1b7e84f7dc32b98e6781b8d10ed1b5a20c321aa4b412b3b0821d84e5c575b"
    },
    "off/digest.cpp.o.d": {
      "bytes": 12930,
      "sha256": "ee8c3bc4dd2cf1cc6039cc97ba0672d8a92bb243b2b8545c87353124c1c1567d"
    },
    "off/execution.cpp.o.d": {
      "bytes": 17361,
      "sha256": "bbf5a1f68c2e48c98c4ce8ef06b1adbfe66054acd5d84fd15626eee76b7b12f3"
    },
    "off/explore.cpp.o.d": {
      "bytes": 14859,
      "sha256": "595a034a7bb6581dae0f59750b6221502a58fe840b8ade89b0c18fbd0bb4eae5"
    },
    "off/hybrid.cpp.o.d": {
      "bytes": 14864,
      "sha256": "1804924f3727de96bce9b133821dd728fc8ad36b5b77f6498fcd76d9faf535d9"
    },
    "off/libtriplebit_core.a": {
      "bytes": 5379290,
      "sha256": "e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde"
    },
    "off/parallel_scan.cpp.o.d": {
      "bytes": 14712,
      "sha256": "89e2b2db5b1e7c764ef610ad07b6a69ab416239ca4524d36b28c7becc1c71b91"
    },
    "off/query_workers.cpp.o.d": {
      "bytes": 14261,
      "sha256": "817352c165f450db2f0685d17ab5e5429fc7917c48a4b2fdec867701c72877e5"
    },
    "off/rdf_value.cpp.o.d": {
      "bytes": 13980,
      "sha256": "61b78b261f2b2ad5f5bf847e847e105ce0af286f1e96db4dfdc62811e77c0e2b"
    },
    "off/regex.cpp.o.d": {
      "bytes": 11773,
      "sha256": "e3413c210f99e096ceb4bd581274f9475d94b068b04f81b96e3fe5d768dec3c2"
    },
    "off/role.json": {
      "bytes": 814635,
      "sha256": "15619c69ca9d1f9e068b4fd2b51358a36e01fb7c84b9bb1f54177e2f3229a837"
    },
    "off/scan.cpp.o.d": {
      "bytes": 14646,
      "sha256": "b077e9946f04d91e1e649ee0305815dec62b7b842ac1e6b15fdbd5a366e513e2"
    },
    "off/shacl.cpp.o.d": {
      "bytes": 15284,
      "sha256": "3f7c887beaa593ae3b7f9a542eac3c537efb624518dec630c47bc76f11f5451e"
    },
    "off/snapshot.cpp.o.d": {
      "bytes": 20063,
      "sha256": "ba4a7c1651d60a53db31d5058c9063a4c1d0df0fddba1d6c398b10c2a321257f"
    },
    "off/sparql_update.cpp.o.d": {
      "bytes": 15639,
      "sha256": "e28b71b0231f72e9120220c48b984a9cdcd8f3bc4a7b4ab7f0c38578499b33bf"
    },
    "off/storage.cpp.o.d": {
      "bytes": 16027,
      "sha256": "29c1b0b1f03a9c30cb5086b3cc7e4aaca1979cba6aca4ccb7b9b2272396aee9e"
    },
    "off/syntax.cpp.o.d": {
      "bytes": 14657,
      "sha256": "4ad3196809f77c8d93918fa05d2ed1c09e2fcc1cbdf1f198900adc921b283d4f"
    },
    "off/text.cpp.o.d": {
      "bytes": 15956,
      "sha256": "4ea8caa3e243bea8c6a9a2906720d1be9b90ca49a3a528f39e4bf239e4e9896d"
    },
    "off/uniprot-count-expanded": {
      "bytes": 2863224,
      "sha256": "49985f4e4af4c282b6dba3630192c884b30d45b5922ef2469b3242628af798aa"
    },
    "off/vector.cpp.o.d": {
      "bytes": 16236,
      "sha256": "42a984800fcb734c257d4f892dbc28ba91ec3a8823f612272a4b1935e5f92ed2"
    },
    "off/wal_changes.cpp.o.d": {
      "bytes": 14014,
      "sha256": "5ed1ab43749b0d1c378bc5a47328c1ea845a9cfe36ee9b2943774eaaac19eaaa"
    },
    "off/wal_dictionary.cpp.o.d": {
      "bytes": 14354,
      "sha256": "e8df4865a9f377dafdc4bf2d542b82387c1b54b8c82cc2b8448924b4c901844c"
    },
    "on/algebra.cpp.o.d": {
      "bytes": 17901,
      "sha256": "b380bf6b53a55dbbc666a55e4bdf9d933c0df9adb650992175b8cc42d7c387cb"
    },
    "on/compiler.log": {
      "bytes": 13955,
      "sha256": "8f1a1aef0b2b40c5d01ebd4d16c96d8271df3fc1afd80dcb051bf0eb827bd502"
    },
    "on/count-elf-dynamic.txt": {
      "bytes": 1826,
      "sha256": "26b4e30511fef7c18ad9c6b93fda395f575abde47e6bf237f1a41bc421a10eb8"
    },
    "on/count-elf-headers.txt": {
      "bytes": 3080,
      "sha256": "b878fd09cdca814a8900e6726a65aaf7ef69da960a6d7486157c2a347ca30989"
    },
    "on/count-link.log": {
      "bytes": 390,
      "sha256": "79efe14c3952617e965919fb9c67d21d3ccc76d5d2529f3067202dab386a9ea4"
    },
    "on/count-nm.txt": {
      "bytes": 521763,
      "sha256": "999d730dab068a06617bf72bbe6ecb12ee8e90b15f9420d2611d645ac5f412c2"
    },
    "on/dataset_backup.cpp.o.d": {
      "bytes": 14885,
      "sha256": "f4da7e74fb9b86fca7dc924c1bc2f227dc0e2eb8698117e63a6b01ffe27a632a"
    },
    "on/dataset_vacuum.cpp.o.d": {
      "bytes": 16087,
      "sha256": "77e1b7e84f7dc32b98e6781b8d10ed1b5a20c321aa4b412b3b0821d84e5c575b"
    },
    "on/digest.cpp.o.d": {
      "bytes": 12930,
      "sha256": "ee8c3bc4dd2cf1cc6039cc97ba0672d8a92bb243b2b8545c87353124c1c1567d"
    },
    "on/execution.cpp.o.d": {
      "bytes": 17361,
      "sha256": "bbf5a1f68c2e48c98c4ce8ef06b1adbfe66054acd5d84fd15626eee76b7b12f3"
    },
    "on/explore.cpp.o.d": {
      "bytes": 14859,
      "sha256": "595a034a7bb6581dae0f59750b6221502a58fe840b8ade89b0c18fbd0bb4eae5"
    },
    "on/hybrid.cpp.o.d": {
      "bytes": 14864,
      "sha256": "1804924f3727de96bce9b133821dd728fc8ad36b5b77f6498fcd76d9faf535d9"
    },
    "on/libtriplebit_core.a": {
      "bytes": 5395914,
      "sha256": "c57852256abd67fedb28d48342eba78d51f68dc174ab2f518c375069b162f901"
    },
    "on/parallel_scan.cpp.o.d": {
      "bytes": 14712,
      "sha256": "89e2b2db5b1e7c764ef610ad07b6a69ab416239ca4524d36b28c7becc1c71b91"
    },
    "on/query_workers.cpp.o.d": {
      "bytes": 14261,
      "sha256": "817352c165f450db2f0685d17ab5e5429fc7917c48a4b2fdec867701c72877e5"
    },
    "on/rdf_value.cpp.o.d": {
      "bytes": 13980,
      "sha256": "61b78b261f2b2ad5f5bf847e847e105ce0af286f1e96db4dfdc62811e77c0e2b"
    },
    "on/regex.cpp.o.d": {
      "bytes": 11773,
      "sha256": "e3413c210f99e096ceb4bd581274f9475d94b068b04f81b96e3fe5d768dec3c2"
    },
    "on/role.json": {
      "bytes": 814635,
      "sha256": "fd1cbaee11d651a15c92f727bb536813b557e78a8ffc242d9cbd48b4216137d6"
    },
    "on/scan.cpp.o.d": {
      "bytes": 14646,
      "sha256": "b077e9946f04d91e1e649ee0305815dec62b7b842ac1e6b15fdbd5a366e513e2"
    },
    "on/shacl.cpp.o.d": {
      "bytes": 15284,
      "sha256": "3f7c887beaa593ae3b7f9a542eac3c537efb624518dec630c47bc76f11f5451e"
    },
    "on/snapshot.cpp.o.d": {
      "bytes": 20063,
      "sha256": "ba4a7c1651d60a53db31d5058c9063a4c1d0df0fddba1d6c398b10c2a321257f"
    },
    "on/sparql_update.cpp.o.d": {
      "bytes": 15639,
      "sha256": "e28b71b0231f72e9120220c48b984a9cdcd8f3bc4a7b4ab7f0c38578499b33bf"
    },
    "on/storage.cpp.o.d": {
      "bytes": 16027,
      "sha256": "29c1b0b1f03a9c30cb5086b3cc7e4aaca1979cba6aca4ccb7b9b2272396aee9e"
    },
    "on/syntax.cpp.o.d": {
      "bytes": 14657,
      "sha256": "4ad3196809f77c8d93918fa05d2ed1c09e2fcc1cbdf1f198900adc921b283d4f"
    },
    "on/text.cpp.o.d": {
      "bytes": 15956,
      "sha256": "4ea8caa3e243bea8c6a9a2906720d1be9b90ca49a3a528f39e4bf239e4e9896d"
    },
    "on/uniprot-count-expanded": {
      "bytes": 2873584,
      "sha256": "1e00210f202eda0d4d6cfd3b85ab811adce35be481ce0b7fa13accde1da69a17"
    },
    "on/vector.cpp.o.d": {
      "bytes": 16236,
      "sha256": "42a984800fcb734c257d4f892dbc28ba91ec3a8823f612272a4b1935e5f92ed2"
    },
    "on/wal_changes.cpp.o.d": {
      "bytes": 14014,
      "sha256": "5ed1ab43749b0d1c378bc5a47328c1ea845a9cfe36ee9b2943774eaaac19eaaa"
    },
    "on/wal_dictionary.cpp.o.d": {
      "bytes": 14354,
      "sha256": "e8df4865a9f377dafdc4bf2d542b82387c1b54b8c82cc2b8448924b4c901844c"
    }
  },
  "binaries": {
    "control": {
      "bytes": 2863224,
      "sha256": "49985f4e4af4c282b6dba3630192c884b30d45b5922ef2469b3242628af798aa"
    },
    "candidate": {
      "bytes": 2873584,
      "sha256": "1e00210f202eda0d4d6cfd3b85ab811adce35be481ce0b7fa13accde1da69a17"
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
    def finite_float(token):
        value=float(token);need(value==value and value not in (float('inf'),float('-inf')),'finite JSON number');return value
    return json.loads(b.decode('utf-8','strict'),object_pairs_hook=unique,parse_constant=no_const,parse_float=finite_float)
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
    need(type(p['binaries']) is dict and set(p['binaries'])==set(SOURCE) and all(p['binaries'][r]==p['members'][ROLE_FOLDER[r]+'/uniprot-count-expanded'] for r in SOURCE),'role exact binary pins')
    need(p['binaries']['control']['sha256']!=p['binaries']['candidate']['sha256'],'indistinguishable role executable HOLD')
    return p
def runtime_pins(p):
    need(type(p) is dict and set(p)=={'head','tree','source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256'},'exact reviewed runtime/source/stock/live-input pin schema')
    need(shape(p['head'],40) and shape(p['tree'],40) and all(shape(p[k]) for k in ('source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256')),'every future runtime pin complete')
    return p
def _verify_pair(raw,raw_proof,second_raw,p):
    static_pins(p)
    need(type(raw) is bytes and len(raw)==p['zip']['bytes']<=TOTAL_CAP and sha(raw)==p['zip']['sha256'],'exact pinned actual expanded compiler ZIP')
    need(type(raw_proof) is bytes and 0<len(raw_proof)<=MIB and sha(raw_proof)==PRIMARY_PROJECTION_SHA,'exact first independent static projection')
    need(type(second_raw) is bytes and 0<len(second_raw)<=MIB and sha(second_raw)==SECOND_PROJECTION_SHA,'exact second independent static projection')
    first=parse(raw_proof);second=parse(second_raw)
    need(first['primary_raw_proof']['sha256']==p['independent_raw_proof_sha256'] and first['second_raw_proof']['sha256']==SECOND_STATIC_PROOF_SHA and second['raw']['sha256']==SECOND_STATIC_PROOF_SHA and first['stock'] is None,'exact prior dual static only; stock absent in hard source')
    need(first['zip']==second['zip']==p['zip'] and first['artifact']==second['artifact']==p['artifact_id'] and first['raw_members']==second['members']==67 and first['raw_bytes']==second['raw_bytes']==20150022,'exact actual compiler proof identities')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=z.infolist();need(len(rows)==len(MEMBERS)==67 and {i.filename for i in rows}==MEMBERS,'exact no duplicate/foreign successful ZIP member set')
        need(sum(i.file_size for i in rows)==20150022<=TOTAL_CAP,'original total uncompressed cap')
        for i in rows:
            n=i.filename;cap=member_cap(n)
            need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and integer(i.file_size,maximum=cap) and i.file_size==p['members'][n]['bytes'],'exact regular bounded member')
        fs={i.filename:z.read(i) for i in rows}
    need(all(info(b)==p['members'][n] for n,b in fs.items()),'every exact actual raw member')
    checks=''.join(sha(fs[n])+'  '+n+'\n' for n in sorted(MEMBERS-{'SHA256SUMS'})).encode('ascii')
    need(fs['SHA256SUMS']==checks and sha(fs['manifest.json'])==PRODUCER_MANIFEST_SHA,'exact successful checksum inventory and manifest')
    producer=parse(fs['manifest.json'])
    need(producer['head']==COMPILE_HEAD and producer['parent']==CURRENT and all(producer[k] is False for k in ('native','real_data_used','timing','performance_claim')) and producer['helper']['executed'] is False and producer['helper']['same_helper_once'] is True and producer['helper']['schema']=='TBCNT003','static producer only, no generated helper execution')
    need(info(fs['common/common.o'])==first['helper']==second['helper']==producer['helper']['common'],'exact common expanded helper')
    for role in SOURCE:
        folder=ROLE_FOLDER[role];r=parse(fs[folder+'/role.json']);stage={'leaves':1491,'dirs':52,'digest':SOURCE[role]['canonical_leaf_inventory_sha256']}
        need(type(r['mode']) is int and r['mode']==SINK_MODE[role] and r['source']==stage and set(r['objects'])==set(CORE) and len(r['recipes'])==23,'exact source and role compile receipts')
        flags=[v for row in r['recipes'] for v in row if v.startswith('-D'+SINK_MACRO)]
        need(flags==['-D'+SINK_MACRO+'='+str(SINK_MODE[role])]*21,'uniform 21 core definitions exact role')
        need(info(fs[folder+'/libtriplebit_core.a'])==r['archive']==second['archives'][role] and producer['helper']['roles'][folder]['binary']==p['binaries'][role] and producer['helper']['roles'][folder]['helper']==first['helper'],'exact role archive, ELF and common helper identity')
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
