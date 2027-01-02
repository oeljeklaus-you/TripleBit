"""Matched clean SIGA eager compiler-only evidence. No generated executable is started."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,math,os,re,resource,shutil,signal,stat,subprocess,sys,time,shlex
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/siga-eager-isolated-clean-compile-20270102\",\"folder\":\".github/benchmarks/siga-eager-clean-qualify-static\",\"workflow\":\".github/workflows/siga-eager-isolated-clean-compile.yml\",\"compiler_path\":\".github/benchmarks/siga-eager-clean-qualify-static/compile.py\",\"helper_path\":\".github/benchmarks/siga-eager-clean-qualify-static/focus.cpp\",\"adapter\":\".github/benchmarks/siga-eager-clean-qualify-static/static.py\",\"macro\":\"TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS\",\"product\":[{\"path\":\"src/storage/graph.hpp\",\"old_blob\":\"597cec6b4f2e830e7920150bee26806b444e2dd9\",\"new_blob\":\"35aa2ccd9c2bd76144112eb1beee0d8e8115b778\",\"old_sha256\":\"a30c454dc9b82301d02719a9e8a908835155853516f985628eadfea17386850c\",\"new_sha256\":\"d187e0c068d810a8c78fc6a973a84ffe9371589b258f70e1eb1e59b329714e3b\"},{\"path\":\"src/storage/storage.cpp\",\"old_blob\":\"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d\",\"new_blob\":\"08f3fd882fba3a7b9acdc689595e6a9ffbd3281f\",\"old_sha256\":\"9bb4b3986080a9176af5838309e03a7299c0ddeafccaddb26612fc39f3138a5c\",\"new_sha256\":\"0c8342cbe14ce7bd882ef5f5971a4473f2242efddb5b7ba8d022e77bc260f9cf\"},{\"path\":\"src/storage/snapshot.cpp\",\"old_blob\":\"fc8329302a1c93db32e651ebcd4153dcadd6b75b\",\"new_blob\":\"414518f293aeea5f0e9dd314e3e12afc05ab83ec\",\"old_sha256\":\"3aa0eb6106861dce613b93e5c7b69165634447b9966fd994439815e16be4d8ac\",\"new_sha256\":\"161e343d5560740b46289ce4603b583b90c26ddf3fa296dcf90d30c2b389df59\"}],\"compiler_source\":{\"sha256\":\"c446da063bb61ef6fd239e837db7f60a17ded8e065e39629a6cad2cf7c194844\",\"bytes\":11548},\"helper_source\":{\"sha256\":\"b5a8379b122b8acac233a3a339e30db230bbdbe6a50d0a2c2de96af9754072f9\",\"bytes\":11329},\"receiver_path\":\".github/benchmarks/siga-eager-clean-qualify-static/qualify_receiver.py\",\"receiver_source\":{\"sha256\":\"4a1b4a4f1177195480ca2b893363befa6152b76b8b8001d94704b38bdd1704e3\",\"bytes\":2280},\"codegen_path\":\".github/benchmarks/siga-eager-clean-qualify-static/generic_codegen_gate.py\",\"codegen_source\":{\"bytes\":38694,\"sha256\":\"4bf4b7b2b2d21f5fee57995b25ffd9c8a07cec5b92f15cf3c3195b32c959a5bb\"}}")
PRIOR_CORE=json.loads("{\"head\":\"854f062a9dab50d2c4a1ee5e8146d0a1c3e6602c\",\"tree\":\"4bf398d36a0ea1cb22eb2a06c276639f28eb4dd8\",\"run\":53246654803,\"job\":164894170335,\"artifact\":18443554919,\"zip_sha256\":\"a8733b6a655764fa98f33f5a170795ca19a29f25f08546ba02cd7d8c2ff3fe02\",\"roles\":{\"off\":{\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"objects\":{\"src/query/algebra.cpp\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"src/query/execution.cpp\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"src/query/explore.cpp\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"src/query/parallel/parallel_scan.cpp\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"src/query/parallel/query_workers.cpp\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"src/rdf/digest.cpp\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"src/rdf/rdf_value.cpp\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"src/rdf/regex.cpp\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"src/rdf/shacl.cpp\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"src/retrieval/hybrid.cpp\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"src/retrieval/text.cpp\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"src/retrieval/vector.cpp\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"src/sparql/sparql_update.cpp\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"src/sparql/syntax.cpp\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"src/storage/dataset_backup.cpp\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"src/storage/dataset_vacuum.cpp\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"src/storage/scan.cpp\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"src/storage/snapshot.cpp\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"src/storage/storage.cpp\":{\"bytes\":152048,\"sha256\":\"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3\"},\"src/storage/wal_changes.cpp\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"src/storage/wal_dictionary.cpp\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}}},\"on\":{\"archive\":{\"bytes\":5418224,\"sha256\":\"f7c199c6aa47719fbda977e69e4fa3d901da3b1560ac36273f8ab199d0b6420d\"},\"objects\":{\"src/query/algebra.cpp\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"src/query/execution.cpp\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"src/query/explore.cpp\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"src/query/parallel/parallel_scan.cpp\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"src/query/parallel/query_workers.cpp\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"src/rdf/digest.cpp\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"src/rdf/rdf_value.cpp\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"src/rdf/regex.cpp\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"src/rdf/shacl.cpp\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"src/retrieval/hybrid.cpp\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"src/retrieval/text.cpp\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"src/retrieval/vector.cpp\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"src/sparql/sparql_update.cpp\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"src/sparql/syntax.cpp\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"src/storage/dataset_backup.cpp\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"src/storage/dataset_vacuum.cpp\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"src/storage/scan.cpp\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"src/storage/snapshot.cpp\":{\"bytes\":1806128,\"sha256\":\"8fc457d6a67b0059190ecbfa29d21cdce8a602aa0de302752268781c86f7b8bc\"},\"src/storage/storage.cpp\":{\"bytes\":179816,\"sha256\":\"1fa57a33fb736a3127820489fdd9f8a4c2c998f0283c4be4914f9a89ed443d52\"},\"src/storage/wal_changes.cpp\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"src/storage/wal_dictionary.cpp\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}}}}}")
PRIOR_DUAL=json.loads("{\"head\":\"c22732da2b9e047fe93e2a0dcb059a336bab3bca\",\"tree\":\"67bdf76e85aca71ebff680bd58eddb40d0e9f4f9\",\"run\":53253748695,\"job\":164916736159,\"artifact\":18446824075,\"zip\":{\"bytes\":6323407,\"sha256\":\"7bb01d2406ae72d88af5b243376e7430e0d6ae915ecc3d279781b63e04138ff9\",\"crc_members\":63,\"sha_members\":62,\"static_including_identity_bytes\":19026045,\"small_root_bytes\":6590},\"roles\":{\"off\":{\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"entry\":{\"bytes\":91864,\"sha256\":\"ff2b480c17f0b622f65cc71b438902939fbbe1f7d5924fca3d36b98570f64e2a\"},\"binary\":{\"bytes\":2807472,\"sha256\":\"a5b2d1f52745208c440edd2276e3640fee8d1ca6ad08dc7bad5ba3daa2ed36ea\"},\"role_json\":{\"bytes\":847127,\"sha256\":\"d59e2aad5e8e42a35aa254b168be2fbba0fbc107675dbc9afce67544ac911fce\"}},\"on\":{\"archive\":{\"bytes\":5418224,\"sha256\":\"f7c199c6aa47719fbda977e69e4fa3d901da3b1560ac36273f8ab199d0b6420d\"},\"entry\":{\"bytes\":91864,\"sha256\":\"5d370203064c89eccb34b2bb2b5989c68fbc234c6bdd6d2a29065b6ad797b7f3\"},\"binary\":{\"bytes\":2827648,\"sha256\":\"624a5c3a37d4bc52819c0cf586c6b134ca31db2ae053afad2d2324e19cc17c3f\"},\"role_json\":{\"bytes\":848381,\"sha256\":\"63fab343897d68ea7853e28a583744a001e6e42a575c237660ac999a9b51bdf3\"}}}}")
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
CAP=65536;TOTAL=1024*1024
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def raw(p,cap=CAP,empty=False):
    before=p.lstat();n=before.st_size
    need(stat.S_ISREG(before.st_mode) and (0 if empty else 1)<=n<=cap,'bounded regular file')
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        opened=os.fstat(fd);need(stat.S_ISREG(opened.st_mode) and (opened.st_dev,opened.st_ino,opened.st_size)==(before.st_dev,before.st_ino,n),'same regular file')
        with os.fdopen(fd,'rb',closefd=False) as f:b=f.read(n+1)
        after=os.fstat(fd);need(len(b)==n and after.st_size==n and after.st_mtime_ns==opened.st_mtime_ns,'exact stable bounded bytes');return b
    finally:os.close(fd)
def info(b):return {'bytes':len(b),'sha256':sha(b)}
def exact(p,pin,cap=CAP):
    b=raw(p,cap);need(info(b)==pin,'exact pinned raw bytes '+p.name);return b
def git(repo,*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=90)
def record_json(p,x):p.write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n')
def no_duplicate_json(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,'duplicate JSON key');out[k]=v
    return out
def strict_json(raw):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000,'bounded raw JSON')
    def bad(_):raise ValueError('nonfinite JSON')
    def finite(v):
        x=float(v);need(math.isfinite(x),'finite JSON number');return x
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=no_duplicate_json,parse_constant=bad,parse_float=finite)
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def event_identity(event,head):
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'strict first created push flags')
    need(event.get('before')=='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+PINS['branch'],'strict zero-before exact ref and after')
def fixed_git_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and os.environ.get('GITHUB_JOB')=='static','exact first clean static source')
    event=strict_json(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000))
    event_identity(event,head)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    additions={PINS[k] for k in ('adapter','workflow','helper_path','compiler_path','receiver_path','codegen_path')}
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in additions}|{'M\t'+p['path'] for p in PINS['product']} and len(paths)==9 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact three product plus six static additions')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    for name in ('compiler','helper','receiver','codegen'):
        exact(repo/PINS[name+'_path'],PINS[name+'_source'],2_000_000)
    for product in PINS['product']:
        candidate=raw(repo/product['path'],2_000_000)
        old=git(repo,'show',BASE+':'+product['path'])
        need(sha(candidate)==product['new_sha256'] and sha(old)==product['old_sha256'],'exact clean product source hashes')
        need(b'TRIPLEBIT_TEST_SIGA_EAGER' not in candidate and b'siga_eager_test' not in candidate,'test witness never in product')
        need(git(repo,'rev-parse','HEAD:'+product['path']).decode().strip()==product['new_blob'] and git(repo,'rev-parse',BASE+':'+product['path']).decode().strip()==product['old_blob'],'exact clean git blobs')
    return head
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity '+path)
CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_RECEIPTS={'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE_NAMES}
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json'}
def exact_compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1),'exact role macro mode')
    want=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DNDEBUG']
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/NDEBUG defines')
    return True
def role_delta(a,b):
    same=[p for p in CORE_NAMES if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE_NAMES if p not in same]
    allowed={p for p in CORE_NAMES if set(a['objects'][p]['dependencies']['repo']) & {x['path'] for x in PINS['product']}}
    need(set(changed)=={'src/storage/storage.cpp','src/storage/snapshot.cpp'} and set(changed)<=allowed,'exact storage/snapshot-only core role delta')
    return same,changed
def verify_prior_core(records):
    # Old dual-entry compiler-only archive and all prior 21 raw core object
    # pins. New product OFF is exact prior; new ON permits exactly storage
    # and snapshot changes, never an exception for another object.
    changed={'src/storage/storage.cpp','src/storage/snapshot.cpp'}
    for name,rec in records.items():
        prior=PRIOR_CORE["roles"][name];dual=PRIOR_DUAL["roles"][name]
        need(set(rec["objects"])==set(prior["objects"])==set(CORE_NAMES),"prior exact 21 core roster")
        need(canon({k:rec['entry'][k] for k in ('bytes','sha256')})==canon(dual['entry']),"prior exact same dual-entry helper "+name)
        if name=="off":
            need(canon(rec["archive"])==canon(prior["archive"])==canon(dual["archive"]) and canon(rec['binary'])==canon(dual['binary']),"exact prior OFF archive and ELF")
        else:
            need(canon(rec["archive"])!=canon(prior["archive"]),"new ON archive, not previous product")
        for p in CORE_NAMES:
            same=canon({k:rec["objects"][p][k] for k in ("bytes","sha256")})==canon(prior["objects"][p])
            need(same==(name=="off" or p not in changed),"exact prior/new expected core object "+name+" "+p)
    return True
def verify_roles(m,records,root):
    a,b=records['off'],records['on']
    need(a['mode']==0 and b['mode']==1 and len(a['objects'])==len(b['objects'])==21,'exact role inventory')
    need(a['clean_source']==b['clean_source'] and a['source_before']==a['source_after']==b['source_before']==b['source_after'],'exact uniform clean source')
    need(a['clean_source']['leaves']==1497 and a['clean_source']['dirs']==54,'exact source inventory')
    same,changed=role_delta(a,b)
    verify_prior_core(records)
    need(a['entry']['file']==b['entry']['file']=='focus.o' and canon(a['entry']['dependencies'])==canon(b['entry']['dependencies']) and a['entry']['sha256']!=b['entry']['sha256'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct exact role helper objects and equal dependency receipts')
    for name,rec in records.items():
        need(len(rec['recipes'])==25,'fixed 21 core + archive + helper + link recipes')
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==22 and all(exact_compile_defines(x,rec['mode']) for x in lines),'uniform all22 exact role macros')
        for f,pin in [('libtriplebit_core.a',rec['archive']),('focus',rec['binary']),('focus.o',{k:rec['entry'][k] for k in ('bytes','sha256')})]:
            exact(root/name/f,pin,m.MEMBER)
    return {'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(m.read(root/k/'role.json',m.LOG))} for k,v in records.items()},'both_verified_no_native':True}
def archive(raw):
    need(type(raw) is bytes and 8<len(raw)<=16*1024*1024 and raw[:8]==b'!<arch>\n','exact ar')
    i=8;strings=None;symbols=False;out={}
    while i<len(raw):
        need(i+60<=len(raw),'bounded ar header')
        h=raw[i:i+60];need(h[58:60]==b'`\n' and h[48:58].strip().isdigit(),'canonical ar header')
        n=int(h[48:58]);end=i+60+n;need(n>0 and end+n%2<=len(raw) and (not n%2 or raw[end:end+1]==b'\n'),'bounded ar member')
        key=h[:16].decode('ascii').strip();b=raw[i+60:end];i=end+n%2
        if key=='/':need(not symbols and not out and strings is None,'one symbol table first');symbols=True;continue
        if key=='//':need(symbols and strings is None and not out,'one long-name table');strings=b;continue
        if key.startswith('/'):
            need(strings is not None and key[1:].isdigit(),'valid long-name reference');a=int(key[1:]);z=strings.find(b'/\n',a);need(0<=a<z and (a==0 or strings[a-2:a]==b'/\n'),'bounded long-name start');key=strings[a:z].decode('ascii')
        else:
            need(key.endswith('/'),'short ar name');key=key[:-1]
        need(key not in out and re.fullmatch('[A-Za-z0-9_]+\\.cpp\\.o',key) is not None,'unique ordinary archive object')
        out[key]=b
    need(i==len(raw) and symbols and len(out)==21,'closed archive')
    return out
def dep_receipt(raw,owner,obj,projected,work,system_read):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000 and raw.endswith(b'\n'),'exact bounded dependency bytes')
    text=raw.decode('utf-8','strict').replace('\\\n',' ')
    lhs,sep,rhs=text.partition(':');need(sep==':' and shlex.split(lhs)==[str(work/'build'/obj)],'exact owning dependency target')
    src=work/'source';names=shlex.split(rhs)
    need(names and all(p.startswith('/') for p in names),'absolute dependency paths')
    repo={};system={};seen=set()
    for name in names:
        need(name.startswith((str(src)+'/', '/usr/include/', '/usr/lib/')),'exact raw dependency root')
        q=Path(os.path.normpath(name))
        if q.is_relative_to(src):
            p=q.relative_to(src).as_posix();need(p in projected and p not in repo,'unique exact projected repo dependency')
            repo[p]=projected[p];key=str(q)
        else:
            need(str(q).startswith(('/usr/include/','/usr/lib/')),'ordinary lexical system dependency')
            key,digest=system_read(q)
            need(key.startswith(('/usr/include/','/usr/lib/')) and key not in system and re.fullmatch('[0-9a-f]{64}',digest),'unique exact live system dependency')
            system[key]=digest
        need(key not in seen,'unique resolved dependency');seen.add(key)
    need(owner in repo,'exact mandatory source dependency')
    return {'repo':repo,'system':system,'sha256':sha(raw)}
def log_commands(raw,commands):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000 and raw.endswith(b'\n'),'exact bounded complete compiler log')
    lines=raw.decode('utf-8','strict').splitlines()
    starts=tuple(p+' ' for p in (GXX,AR,RANLIB))
    observed=[line for line in lines if line.startswith(starts)]
    need(observed==[shlex.join(q) for q in commands] and len(observed)==25,'exact 25 recorded commands once in order')

def source_receipt(project,dirs):
    payload=b''.join(('100644 '+project[p]+'\t'+p+'\0').encode() for p in sorted(project))
    return {'leaves':len(project),'dirs':len(dirs),'digest':sha(payload)}
def static_context(repo,m,head,work,output):
    # Independent current checked-out Git identity, never derived from packet.
    tree=git(repo,'rev-parse',head+'^{tree}').decode().strip()
    original,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(len(original)==1497 and len(dirs)==54 and all(original[p['path']]==p['new_blob'] for p in PINS['product']),'exact current clean source inventory')
    projected=dict(original)
    def system_read(q):
        actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
        return str(actual),sha(m.read(actual,empty=True))
    def elf_read(name,binary,header,dynamic):
        path=output/'compiler'/name/'focus'
        need(info(m.read(path))==info(binary),'exact raw ELF file before metadata replay')
        actual,hd,dyn,needed=m.elf(path,path.parent)
        need(canon(actual)==canon(info(binary)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic,'exact fixed readelf metadata for raw binary')
        return needed
    return {'head':head,'tree':tree,'clean':source_receipt(original,dirs),'projected':projected,'work':work,'system_read':system_read,'elf_read':elf_read}
def expected_commands(work,mode):
    src=work/'source';build=work/'build'
    flags=(['-D'+PINS['macro']+'=1'] if mode else [])+['-O3','-DNDEBUG','-std=c++20']
    def compile_cmd(p,obj):
        return [GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
    objects=[build/(Path(p).name+'.o') for p in CORE_NAMES]
    archive=build/'libtriplebit_core.a';entry=build/'focus.o';exe=build/'focus'
    return [compile_cmd(p,obj) for p,obj in zip(CORE_NAMES,objects)]+[[AR,'qc',str(archive),*[str(x) for x in objects]],[RANLIB,str(archive)],compile_cmd(PINS['helper_path'],entry),[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(exe),str(archive),*LINK_LIBS]]
def static_raw_role(files,name,mode,role,context):
    f=lambda k:files['compiler/'+name+'/'+k]
    need(type(role) is dict and set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and role['phase']=='clean-static' and type(role['mode']) is int and role['mode']==mode,'exact typed static role')
    need(canon(role['clean_source'])==canon(context['clean']) and canon(role['source_before'])==canon(context['clean']) and canon(role['source_after'])==canon(context['clean']),'external exact current clean source inventory')
    commands=expected_commands(context['work'],mode)
    need(canon(role['recipes'])==canon(commands) and len(commands)==25,'exact independently reconstructed argv')
    log_commands(f('compiler.log'),commands)
    ar=archive(f('libtriplebit_core.a'));need(list(ar)==[Path(p).name+'.o' for p in CORE_NAMES],'exact raw archive member order')
    need(type(role['objects']) is dict and set(role['objects'])==set(CORE_NAMES),'exact core names')
    for owner,obj in list(role['objects'].items())+[(PINS['helper_path'],role['entry'])]:
        member='focus.o' if owner==PINS['helper_path'] else Path(owner).name+'.o'
        need(type(obj) is dict and set(obj)=={'file','bytes','sha256','dependencies'} and obj['file']==member,'exact object receipt schema')
        body=f('focus.o') if owner==PINS['helper_path'] else ar[member]
        need(body[:4]==b'\x7fELF' and canon({k:obj[k] for k in ('bytes','sha256')})==canon(info(body)),'exact typed raw member object binding')
        expected=dep_receipt(f(member+'.d'),owner,member,context['projected'],context['work'],context['system_read'])
        need(canon(obj['dependencies'])==canon(expected),'exact raw dependency closure and source blobs')
    need(canon(role['archive'])==canon(info(f('libtriplebit_core.a'))) and canon(role['binary'])==canon(info(f('focus'))),'typed whole archive and ELF pins')
    needed=context['elf_read'](name,f('focus'),f('elf-headers.txt'),f('elf-dynamic.txt'))
    need(canon(needed)==canon(role['needed'])==canon(EXPECTED_NEEDED),'exact raw ELF witnesses and fixed dependency names')
GXX='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
LINK_LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
EXPECTED_NEEDED=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']

def collect(path,complete=False,checksums=False):
    need(stat.S_ISDIR(path.lstat().st_mode),'exact output directory')
    want={'source.json','compiler','identity.json'}
    if complete:want|={'summary.json','cleanup.json'}
    if checksums:want.add('SHA256SUMS')
    need({p.name for p in path.iterdir()}==want,'exact evidence root inventory')
    files={};small=large=0
    for p in sorted(path.iterdir()):
        if p.name=='compiler':
            need(stat.S_ISDIR(p.lstat().st_mode) and {q.name for q in p.iterdir()}=={'off','on'},'exact compiler dirs')
            for role in p.iterdir():
                need(stat.S_ISDIR(role.lstat().st_mode) and {q.name for q in role.iterdir()}==CORE_RECEIPTS,'exact static evidence closure')
                for q in role.iterdir():
                    data=raw(q,2_000_000 if q.name.endswith(('.log','.txt','.d','.json')) else 16*1024*1024)
                    files[q.relative_to(path).as_posix()]=data;large+=len(data)
        else:
            big=p.name=='identity.json';data=raw(p,2_000_000 if big else CAP)
            files[p.name]=data
            if big:large+=len(data)
            else:small+=len(data)
    need(small<=TOTAL and large<=32*1024*1024,'original static and evidence bounds')
    need(len(files)==(63 if complete and checksums else 62 if complete else 60),'exact static member count')
    return files
def source_record(head,tree):
    return {'head':head,'parent':BASE,'tree':tree,'macro':PINS['macro'],'helper':PINS['helper_source'],'external_codegen_gate':PINS['codegen_source'],'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+PINS['branch']},'benchmark':False,'native_started':False}
def validate(files,context,m,out,complete=False,checksums=False):
    need(canon(strict_json(files['source.json']))==canon(source_record(context['head'],context['tree'])),'exact source identity')
    records={}
    for name,mode in (('off',0),('on',1)):
        role=strict_json(files['compiler/'+name+'/role.json'])
        static_raw_role(files,name,mode,role,context);records[name]=role
    expected=verify_roles(m,records,out/'compiler')
    need(canon(strict_json(files['identity.json']))==canon(expected),'exact static role identity')
    need(all(canon(records['off']['objects'][p]['dependencies'])==canon(records['on']['objects'][p]['dependencies']) for p in CORE_NAMES),'exact same core dependency receipts')
    if complete:
        need(canon(strict_json(files['summary.json']))==canon({'status':'PASS_CLEAN_MATCHED_STATIC_ONLY','native_started':False,'benchmark':False,'timing':False,'role_count':2}),'strict static-only summary')
        need(canon(strict_json(files['cleanup.json']))==canon({'static_rebuild_complete':True,'native_group_started':False,'work_absent':True}),'strict static-only cleanup')
        if checksums:
            expected_sums=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode()
            need(files['SHA256SUMS']==expected_sums,'exact full checksums')
def setup():
    repo=Path.cwd().resolve();head=fixed_git_identity(repo)
    m=load_module(repo/PINS['compiler_path'],'exact_clean_compiler')
    need(m.BASE==BASE and m.TREE==TREE and m.CONF['macro']==PINS['macro'] and m.CONF['helper']==PINS['helper_path'] and m.CORE==CORE_NAMES,'exact clean compiler config')
    tools(m);runner=Path(os.environ['RUNNER_TEMP']).resolve()
    return repo,head,m,runner/'siga-eager-clean-static-work',runner/'siga-eager-clean-static-evidence'
def main():
    repo,head,m,work,out=setup()
    need(not work.exists() and not out.exists(),'fresh private paths')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);compiler_root=out/'compiler';compiler_root.mkdir()
    record_json(out/'source.json',source_record(head,git(repo,'rev-parse','HEAD^{tree}').decode().strip()))
    static_complete=False
    try:
        records={}
        for name,mode in (('off',0),('on',1)):
            target=compiler_root/name;target.mkdir()
            records[name]=m.role(repo,head,mode,'clean-static',work,target)
        record_json(out/'identity.json',verify_roles(m,records,compiler_root))
        context=static_context(repo,m,head,work,out)
        validate(collect(out),context,m,out)
        tools(m);need(fixed_git_identity(repo)==head,'exact post source')
        static_complete=True
    finally:
        if static_complete:
            need(not any(work.iterdir()),'exact compiler role work closure')
            work.rmdir()
            record_json(out/'cleanup.json',{'static_rebuild_complete':True,'native_group_started':False,'work_absent':not work.exists()})
        else:
            record_json(out/'cleanup.json',{'static_rebuild_complete':False,'native_group_started':False,'scratch_retained':True,'work_absent':not work.exists()})
    record_json(out/'summary.json',{'status':'PASS_CLEAN_MATCHED_STATIC_ONLY','native_started':False,'benchmark':False,'timing':False,'role_count':2})
    files=collect(out,True);validate(files,context,m,out,True)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    validate(collect(out,True,True),context,m,out,True,True)
if __name__=='__main__':
    if sys.argv==[sys.argv[0]]:main()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        repo,head,m,work,out=setup()
        need(Path(sys.argv[2])==out and not work.exists(),'exact current closed output and work absent')
        context=static_context(repo,m,head,work,out)
        validate(collect(out,True,True),context,m,out,True,True)
    else:raise SystemExit('fixed static argv')
