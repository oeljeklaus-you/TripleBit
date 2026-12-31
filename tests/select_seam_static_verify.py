"""S0 matched static compiler-only evidence. No native product or helper run."""
import argparse,collections,hashlib,json,os,re,shlex,shutil,stat,struct,subprocess
from pathlib import Path

BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BASE_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
PRODUCT_TREE='84ab1666fb7abbdc88716e9945abf5a19d4a199a'
BRANCH='validation/rcc-macro-free-select-seam-s0-static-v2-20261231'
FLOW='.github/workflows/rcc-select-seam-s0-static.yml'
SELF='tests/select_seam_static_verify.py'
PRODUCT={'CMakeLists.txt':'25e829aee460fa374227c2a78760802806fd4087','Makefile':'2d25c72d95b1c00340b8bd5b78bf8425e4c1aa9f','src/query/execution.cpp':'ce0d5de0e4a61b7e0f230bb2b03e5d7a9475a631','src/query/select_dispatch.cpp':'4b99537da2543cd523a0f42d26500ac3e0be3c3f','src/query/select_dispatch.hpp':'43236ef005543898517fad83521d9bbe3b9d0d37'}
OLD={'CMakeLists.txt':'34ee19e6802b36a2e9751f0716960ce46bd51ab9','Makefile':'9cb93b692eba07601417ad96d8c69cdb70fa46ba','src/query/execution.cpp':'d76b593df4deebecb5caa67c85e2342be7d588b1'}
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
NEW_CORE=CORE.copy();NEW_CORE.insert(NEW_CORE.index('src/query/execution.cpp')+1,'src/query/select_dispatch.cpp')
TAIL={'triplebit':'src/cli/main.cpp','triplebit_bench':'tests/benchmark.cpp','triplebit_parallel_bench':'tests/parallel_matrix.cpp','triplebit_vector_bench':'tests/benchmark_vectors.cpp','triplebit_retrieval_bench':'tests/benchmark_retrieval.cpp','triplebit_eager_count_bench':'tests/benchmark_eager_metadata_counts.cpp'}
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
READELF='/usr/bin/x86_64-linux-gnu-readelf'
def obj(target,f):return 'CMakeFiles/'+target+'.dir/'+f+'.o'
def sha(b):return hashlib.sha256(b).hexdigest()
def oid(k,b):return hashlib.sha1(k.encode()+b' '+str(len(b)).encode()+b'\0'+b).hexdigest()
def write(p,x):p.write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n')
def call(*a):return subprocess.check_output(list(map(str,a)))
def git(*a):return call('git',*a)
def leaves(ref):
 out={}
 for entry in git('ls-tree','-r','-z',ref).split(b'\0'):
  if not entry:continue
  meta,path=entry.split(b'\t',1);mode,t,h=meta.decode().split()
  p=path.decode('utf-8','strict')
  assert mode=='100644' and t=='blob' and p not in out and not p.startswith('/') and all(x not in ('','.','..') for x in p.split('/'))
  out[p]=(mode,h)
 return out
def tree(files):
 d={}
 for p,v in files.items():
  r=d
  for n in p.split('/')[:-1]:r=r.setdefault(n,{})
  r[p.split('/')[-1]]=v
 def rec(d):
  out=b''
  for n,v in sorted(d.items(),key=lambda x:x[0].encode()+(b'/' if isinstance(x[1],dict) else b'')):
   m,h=('40000',rec(v)) if isinstance(v,dict) else v
   out+=m.encode()+b' '+n.encode()+b'\0'+bytes.fromhex(h)
  return oid('tree',out)
 return rec(d)
def source(out):
 head=git('rev-parse','HEAD').decode().strip()
 assert head==os.environ['GITHUB_SHA'] and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_JOB']=='compiler-only'
 assert git('rev-list','--parents','-n1','HEAD').decode().strip()==head+' '+BASE
 before=leaves(BASE);after=leaves('HEAD')
 assert len(before)==1491 and tree(before)==BASE_TREE and len(after)==1495
 assert {p:h for p,(m,h) in before.items() if p in OLD}==OLD
 assert {p:h for p,(m,h) in after.items() if p in PRODUCT}==PRODUCT
 assert set(after)-set(before)=={FLOW,SELF}|(set(PRODUCT)-set(OLD)) and set(before)<=set(after)
 assert {p for p in before if before[p]!=after[p]}==set(OLD)
 assert git('diff','--check','HEAD^','HEAD')==b'' and git('status','--porcelain')==b''
 raw_tree=tree(after);assert raw_tree==git('rev-parse','HEAD^{tree}').decode().strip()
 del after[FLOW];del after[SELF]
 assert len(after)==1493 and tree(after)==PRODUCT_TREE
 assert {p:v for p,v in before.items() if p.startswith('.github/workflows/')}=={p:v for p,v in after.items() if p.startswith('.github/workflows/')}
 assert before['include/triplebit.hpp'][1]==after['include/triplebit.hpp'][1]=='9356be6b7a1e97e1f7d1a83572253cb3c1820241'
 write(out/'source.json',{'head':head,'run':os.environ['GITHUB_RUN_ID'],'attempt':1,'parent':BASE,'parent_tree':BASE_TREE,'validation_tree':raw_tree,'product_tree':PRODUCT_TREE,'old_leaves':len(before),'seam_leaves':len(after),'product_pins':PRODUCT,'old_pins':OLD,'validation_only':[FLOW,SELF],'focused_pass_run':52938400576,'focused_receipt_sha256':'e4b2b21b76b8410a2ce143aa6da7929bd9dd8b9a12fe877a48a419b855d129fb','prior_focused_v1_hold_tree':'9de6284fed6d59b408e75ed8e50c8c5c62855eeb','native':False,'performance':False,'RCC':False})
 for mode,items in [('old',before),('seam',after)]:write(out/('source-'+mode+'.json'),items)
def verify_source(src,inventory):
 want=json.loads(inventory.read_text())
 found={}
 for p in src.rglob('*'):
  q=p.relative_to(src).as_posix()
  st=p.lstat();assert not stat.S_ISLNK(st.st_mode)
  if p.is_dir():continue
  assert p.is_file() and stat.S_ISREG(st.st_mode) and not st.st_mode&0o111
  found[q]=['100644',oid('blob',p.read_bytes())]
 assert found==want,('whole exact source tree',len(found),len(want))
 dirs={str(Path(p).parent) for p in want}
 expect=set()
 for d in dirs:
  q=Path(d)
  while q!=Path('.'):
   expect.add(q.as_posix());q=q.parent
 assert {p.relative_to(src).as_posix() for p in src.rglob('*') if p.is_dir()}==expect
 return {'leaves':len(found),'directories':len(expect),'tree':tree(found)}

def actual_kind(a,compiler):
    if not a:return None
    basename=Path(a[0]).name
    if a[0]==compiler or re.fullmatch(r'(?:[\w.-]+-)?(?:g\+\+|c\+\+|gcc|cc|clang\+\+|clang)(?:-\d+)?',basename):
        return 'driver'
    if re.fullmatch(r'(?:[\w.-]+-)?ar(?:-\d+)?',basename):return 'ar'
    if re.fullmatch(r'(?:[\w.-]+-)?ranlib(?:-\d+)?',basename):return 'ranlib'
    return None

def parse_build_log(log,compiler,build,src,targets,selected):
    # Closed grammar from the earlier actual Makefile logs. A line must be one
    # exact direct build recipe, an explicit orchestration production, or a
    # recognized progress/diagnostic production. No generic shell/wrapper or
    # "starts with comment" escape.
    assert Path(build).is_absolute() and Path(build).name=='build' and Path(src).is_absolute() and Path(src).name=='source' and Path(build).parent==Path(src).parent
    root=src
    cmake='/usr/local/bin/cmake'
    make='/usr/bin/gmake'
    allowed_targets=set(targets)|{'triplebit_core'}
    objects=set(selected)
    actual={'driver':[],'ar':[],'ranlib':[]}
    categories={}
    def marked(kind):
        categories[kind]=categories.get(kind,0)+1
    invocation=[cmake,'-E','env','VERBOSE=1',make,'-f','Makefile','-j2','triplebit']
    orchestration={tuple([make,'-f','CMakeFiles/Makefile2','all']),tuple([cmake,'-S'+root,'-B'+build,'--check-build-system','CMakeFiles/Makefile.cmake','0']),tuple([cmake,'-P','CMakeFiles/triplebit_core.dir/cmake_clean_target.cmake'])}
    for target in allowed_targets:
        stem='CMakeFiles/'+target+'.dir'
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',target]))
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',stem+'/all']))
        for suffix in ('depend','build'):
            orchestration.add(tuple([make,'-f',stem+'/build.make',stem+'/'+suffix]))
        orchestration.add(tuple(['cd',build,'&&',cmake,'-E','cmake_depends','Unix Makefiles',root,root,build,build,build+'/'+stem+'/DependInfo.cmake','--color=']))
        orchestration.add(tuple([cmake,'-E','cmake_link_script',stem+'/link.txt','--verbose=1']))
    warnings={
        'tests/post_publish_fsync_fault.cpp':('ignoring return value of ‘ssize_t write(int, const void*, size_t)’ declared with attribute ‘warn_unused_result’ [-Wunused-result]','(void)::write(STDERR_FILENO, diagnostic, sizeof(diagnostic) - 1);'),
        'src/sparql/sparql_update.cpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','std::unique_ptr<std::FILE, decltype(&std::fclose)> file_;'),
        'src/common/external_sort.hpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;'),
        'src/storage/scratch_index_file.hpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','std::unique_ptr<std::FILE, decltype(&std::fclose)> file_{std::tmpfile(), &std::fclose};'),
        'src/storage/snapshot.cpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;'),
        'src/cli/main.cpp':('ignoring return value of ‘ssize_t write(int, const void*, size_t)’ declared with attribute ‘warn_unused_result’ [-Wunused-result]','(void)::write(STDERR_FILENO, line.data(), line.size());')}
    source_paths={x.split('.dir/',1)[1][:-2] for x in objects}|set(warnings)|{'src/query/dataset_merge.hpp'}
    pending=None
    directory_line='Change Dir: '+repr(build)
    for line in log:
        text=line.strip()
        if pending is not None:
            if pending[0]=='source':
                m=re.fullmatch(r'\s*([1-9][0-9]*) \| (.*)',line)
                assert m and int(m.group(1))==pending[1] and m.group(2).strip()==pending[2],('exact warning source excerpt',line)
                pending=('caret',);marked('diagnostic-source');continue
            assert re.fullmatch(r'\s*\| [ ~]*\^[ ~]*',line),('exact diagnostic caret',line)
            pending=None;marked('diagnostic-caret');continue
        if not text:marked('blank');continue
        if line==directory_line:marked('directory');continue
        if line.startswith('Run Build Command(s): '):
            assert shlex.split(line[len('Run Build Command(s): '):])==invocation
            marked('invocation');continue
        m=re.fullmatch(r'gmake\[([123])\]: (Entering|Leaving) directory \'([^\']+)\'',line)
        if m:
            assert m.group(3)==build;marked('make-directory');continue
        m=re.fullmatch(r"gmake\[[23]\]: Nothing to be done for 'CMakeFiles/([a-z0-9_]+)\.dir/build'\.",line)
        if m:
            assert m.group(1) in allowed_targets;marked('make-no-work');continue
        m=re.fullmatch(r'Dependencies file "([^"]+)" is newer than depends file "([^"]+)"\.',line)
        if m:
            obj=m.group(1)
            assert obj.endswith('.d') and obj[:-2] in objects
            stem=obj.split('.dir/',1)[0]+'.dir'
            assert m.group(2)==build+'/'+stem+'/compiler_depend.internal'
            marked('dependency-refresh');continue
        m=re.fullmatch(r'Consolidate compiler generated dependencies of target ([a-z0-9_]+)',line)
        if m:
            assert m.group(1) in allowed_targets;marked('dependency-consolidate');continue
        m=re.fullmatch(r'\[\s*(0|[1-9][0-9]{0,2})%\] (Building CXX object|Linking CXX static library|Linking CXX shared library|Linking CXX executable|Built target) (\S+)',line)
        if m:
            percent,kind,item=m.groups();assert int(percent)<=100
            if kind=='Building CXX object':assert item in objects
            elif kind=='Linking CXX static library':assert item=='libtriplebit_core.a'
            elif kind=='Linking CXX shared library':assert item=='libtriplebit_post_publish_fsync_fault.so'
            elif kind=='Linking CXX executable':assert item in targets
            else:assert item in allowed_targets
            marked('progress');continue
        m=re.fullmatch(r'(?:In file included from | +from )'+re.escape(root)+r'/([a-zA-Z0-9_./-]+):[1-9][0-9]*(?:[:,])',line)
        if m:
            assert m.group(1) in source_paths;marked('diagnostic-include');continue
        if line==root+'/tests/post_publish_fsync_fault.cpp: In function ‘int fsync(int)’:':
            assert 'tests/post_publish_fsync_fault.cpp' in source_paths;marked('diagnostic-function');continue
        if line==root+'/src/cli/main.cpp: In function ‘void {anonymous}::maintenance_progress_line(const std::string&)’:':
            assert 'src/cli/main.cpp' in source_paths;marked('diagnostic-function');continue
        m=re.fullmatch(re.escape(root)+r'/([a-zA-Z0-9_./-]+):([1-9][0-9]*):[1-9][0-9]*: warning: (.+)',line)
        if m:
            path,lineno,message=m.groups()
            assert path in warnings and path in source_paths and message==warnings[path][0],('unknown warning',line)
            pending=('source',int(lineno),warnings[path][1]);marked('diagnostic-warning');continue
        # Anything below is command argv, not a textual diagnostic. Only the
        # exact audited orchestration forms or direct absolute recipes match.
        tokens=shlex.split(line)
        if tuple(tokens) in orchestration:marked('orchestration');continue
        if tokens==[cmake,'-E','cmake_progress_start',build+'/CMakeFiles',build+'//CMakeFiles/progress.marks']:
            marked('orchestration-progress');continue
        if len(tokens)==5 and tokens[:4]==[cmake,'-E','cmake_progress_start',build+'/CMakeFiles']:
            assert re.fullmatch(r'0|[1-9][0-9]{0,2}',tokens[4]) and int(tokens[4])<=100
            marked('orchestration-progress');continue
        kind=actual_kind(tokens,compiler)
        assert kind is not None and tokens[0].startswith('/'),('unrecognized build log line',line)
        actual[kind].append(tokens);marked(kind)
    assert pending is None and categories.get('directory')==categories.get('invocation')==1
    assert sum(categories.values())==len(log)
    return actual,categories

def archive(raw,names):
 assert raw[:8]==b'!<arch>\n'
 out={};i=8;long=None;indexes=0
 while i<len(raw):
  assert i+60<=len(raw)
  h=raw[i:i+60];i+=60
  assert h[-2:]==b'`\n' and re.fullmatch(rb'[0-9]+ *',h[48:58])
  z=int(h[48:58]);assert i+z<=len(raw)
  d=raw[i:i+z];i+=z
  if z%2:assert raw[i:i+1]==b'\n';i+=1
  name=h[:16].decode('ascii').strip()
  if name=='/':indexes+=1;assert indexes==1;continue
  if name=='//':assert long is None;long=d;continue
  if re.fullmatch(r'/[0-9]+',name):
   assert long is not None
   offset=int(name[1:]);assert offset<len(long) and (offset==0 or long[offset-2:offset]==b'/\n')
   end=long.index(b'/\n',offset);name=long[offset:end].decode('ascii')
  else:assert name.endswith('/');name=name[:-1]
  assert name not in out;out[name]=d
 assert i==len(raw) and indexes==1 and list(out)==names
 return out
def elf_symbols(b,want_type):
 assert len(b)>=64
 ident,typ,machine,ver,entry,phoff,shoff,flags,ehsize,phentsize,phnum,shentsize,shnum,shstr=struct.unpack_from('<16sHHIQQQIHHHHHH',b)
 assert ident[:7]==b'\x7fELF\x02\x01\x01' and typ==want_type and machine==62 and ver==1 and ehsize==64 and shentsize==64 and 0<shstr<shnum<0xff00 and 64<=shoff<=len(b)-64*shnum
 h=[struct.unpack_from('<IIQQQQIIQQ',b,shoff+i*64) for i in range(shnum)]
 for s in h:assert s[4]<=len(b) and (s[1]==8 or s[4]+s[5]<=len(b))
 def data(j):
  s=h[j];assert s[1]!=8
  return b[s[4]:s[4]+s[5]]
 def cstr(s,o):assert o<len(s);return s[o:s.index(b'\0',o)].decode('utf-8','strict')
 strs=data(shstr);sym=[i for i,s in enumerate(h) if s[1]==2];assert len(sym)==1
 q=h[sym[0]];assert q[9]==24 and q[5]%24==0 and 0<q[6]<shnum and h[q[6]][1]==3
 strings=data(q[6]);rows=[]
 for no,info,other,ndx,value,size in struct.iter_unpack('<IBBHQQ',data(sym[0])):
  assert ndx<shnum or ndx in (0xfff1,0xfff2)
  if info&15!=2 and ndx!=0:continue
  if ndx and ndx<shnum:
   assert h[ndx][2]&4
   if want_type==1:assert value<=h[ndx][5] and size<=h[ndx][5]-value
  name=cstr(strings,no)
  if not name:continue
  rows.append([name,ndx,value,size,info,other,cstr(strs,h[ndx][0]) if 0<ndx<shnum else ''])
 return rows
def flags(row,src,build,mode):
 assert set(row)=={'directory','file','output','command'} and row['directory']==str(build)
 target,f=row['output'].removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
 assert row['file']==str(src/f)
 incl=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
 want=[COMPILER]+['-I'+i for i in incl]+['-O3','-DNDEBUG','-std=c++20','-o',obj(target,f),'-c',str(src/f)]
 assert shlex.split(row['command'])==want,('configured argv',row)
 return f,want
def cache(build):
 out={}
 for l in (build/'CMakeCache.txt').read_text().splitlines():
  if l.startswith(('#','//')) or '=' not in l or ':' not in l.split('=',1)[0]:continue
  k,v=l.split('=',1);name=k.split(':',1)[0];assert name not in out;out[name]=v
 for name,value in {'CMAKE_BUILD_TYPE':'Release','BUILD_TESTING':'OFF','BUILD_SHARED_LIBS':'OFF','TRIPLEBIT_INSTALL_MEMORY_EXPLORER':'OFF','CMAKE_EXPORT_COMPILE_COMMANDS':'ON','CMAKE_CXX_COMPILER':COMPILER,'CMAKE_AR':AR,'CMAKE_RANLIB':RANLIB,'CMAKE_CXX_FLAGS':'','CMAKE_EXE_LINKER_FLAGS':'','CMAKE_CXX_FLAGS_RELEASE':'-O3 -DNDEBUG'}.items():assert out[name]==value,(name,out.get(name))
 libs=[out['PCRE2_LIBRARY'],out['OPENSSL_CRYPTO_LIBRARY']]
 assert all(re.fullmatch(r'/usr/lib/x86_64-linux-gnu/lib(?:pcre2-8|crypto)\.so',p) for p in libs) and len(set(libs))==2
 return libs
def compact_symbols(archive_syms,final):
 prefix=('_ZNK9triplebit5Store','_ZN9triplebit5Store','_ZN9triplebit6detail21execute_select_legacyE')
 selected={m:[r for r in rs if m in ('execution.cpp.o','select_dispatch.cpp.o') or r[0].startswith(prefix)] for m,rs in archive_syms.items()}
 return {'inventory':{m:{'count':len(rs),'sha256':sha(json.dumps(rs,separators=(',',':')).encode())} for m,rs in archive_syms.items()},
         'archive_selected':selected,'final_selected':[r for r in final if r[0].startswith(prefix)],
         'final_inventory':{'count':len(final),'sha256':sha(json.dumps(final,separators=(',',':')).encode())}}
def mode(name,src,build,out):
 core=CORE if name=='old' else NEW_CORE
 assert name in ('old','seam') and build.name=='build' and src.name=='source' and src.parent==build.parent
 inv=verify_source(src,out.parent/('source-'+name+'.json'))
 assert (out/'configure-pipestatus.txt').read_text()==(out/'build-pipestatus.txt').read_text()=='0\n0\n'
 assert json.loads((out/'configure-argv.json').read_text())==['cmake','-S',str(src),'-B',str(build),'-G','Unix Makefiles','-DCMAKE_BUILD_TYPE=Release','-DBUILD_TESTING=OFF','-DBUILD_SHARED_LIBS=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DCMAKE_CXX_COMPILER='+COMPILER,'-DCMAKE_AR='+AR,'-DCMAKE_RANLIB='+RANLIB,'-DCMAKE_CXX_FLAGS=','-DCMAKE_EXE_LINKER_FLAGS=']
 libs=cache(build)
 cc=json.loads((build/'compile_commands.json').read_text());want_objs=[obj('triplebit_core',f) for f in core]+[obj(t,f) for t,f in TAIL.items()]
 assert [r['output'] for r in cc]==want_objs and len(set(want_objs))==len(want_objs)==len(core)+6
 configured=dict(flags(r,src,build,name) for r in cc)
 selected=[*core,TAIL['triplebit']]
 assert set(configured)==set(core)|set(TAIL.values())
 objects=[obj('triplebit_core',f) for f in core]+[obj('triplebit',TAIL['triplebit'])]
 log=(out/'build.log').read_text().splitlines()
 actual,grammar=parse_build_log(log,COMPILER,str(build),str(src),['triplebit'],set(objects))
 assert len(actual['driver'])==len(selected)+1 and len(actual['ar'])==len(actual['ranlib'])==1
 compile_actual={};link_exec=[]
 for args in actual['driver']:
  assert args[0]==COMPILER
  if '-c' not in args:link_exec.append(args);continue
  f=str(Path(args[args.index('-c')+1]).relative_to(src));assert f in selected and f not in compile_actual
  item=obj('triplebit_core' if f in core else 'triplebit',f)
  k=args.index('-MD');assert k+5==args.index('-o') and args[k:k+5]==['-MD','-MT',item,'-MF',item+'.d']
  assert args[:k]+args[k+5:]==configured[f];compile_actual[f]=configured[f]
 assert set(compile_actual)==set(selected)
 raw_ar=[shlex.split(x) for x in (build/'CMakeFiles/triplebit_core.dir/link.txt').read_text().splitlines()]
 assert raw_ar==[[AR,'qc','libtriplebit_core.a']+[obj('triplebit_core',f) for f in core],[RANLIB,'libtriplebit_core.a']]
 assert actual['ar']==[raw_ar[0]] and actual['ranlib']==[raw_ar[1]]
 cli_link=[shlex.split(x) for x in (build/'CMakeFiles/triplebit.dir/link.txt').read_text().splitlines()]
 assert cli_link==link_exec==[[COMPILER,'-O3','-DNDEBUG','-Wl,--dependency-file=CMakeFiles/triplebit.dir/link.d',obj('triplebit',TAIL['triplebit']),'-o','triplebit','libtriplebit_core.a']+libs]
 actual_files=[p.relative_to(build).as_posix() for p in build.rglob('*.o') if p.is_file() and not p.is_symlink()]
 assert len(actual_files)==len(objects) and set(actual_files)==set(objects)
 raw=(build/'libtriplebit_core.a').read_bytes()
 members=[Path(f).name+'.o' for f in core];ar=archive(raw,members)
 records={}
 for f,member in zip(core,members):
  x=(build/obj('triplebit_core',f)).read_bytes();assert ar[member]==x
  records[f]={'member':member,'bytes':len(x),'sha256':sha(x)}
 deps={}
 for f,item in zip(selected,objects):
  d=(build/(item+'.d')).read_bytes()
  first=d.decode('utf-8','strict').replace('\\\n',' ').splitlines()[0]
  target,inputs=first.split(':',1);assert shlex.split(target)==[item]
  paths=shlex.split(inputs)
  repo=[str(Path(x).relative_to(src)) for x in paths if Path(x).is_relative_to(src)]
  assert f in repo and len(repo)==len(set(repo))
  p=out/'deps'/(f+'.o.d');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(d)
  deps[f]={'repo':sorted(repo),'sha256':sha(d)}
 cli=(build/obj('triplebit',TAIL['triplebit'])).read_bytes();binary=(build/'triplebit').read_bytes()
 syms={member:elf_symbols(x,1) for member,x in ar.items()}
 syms['cli/main.cpp.o']=elf_symbols(cli,1);final=elf_symbols(binary,3)
 dyn=call(READELF,'-d',build/'triplebit').decode();hdr=call(READELF,'-h',build/'triplebit').decode();prog=call(READELF,'-lW',build/'triplebit').decode()
 needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]',dyn)
 assert {'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libc.so.6'}<=set(needed)<={'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libgcc_s.so.1','libc.so.6','libm.so.6','libpthread.so.0'} and len(set(needed))==len(needed)
 assert re.search(r'Class:\s+ELF64',hdr) and re.search(r'Type:\s+DYN',hdr) and 'Advanced Micro Devices X86-64' in hdr and '/lib64/ld-linux-x86-64.so.2' in prog and not re.search(r'\((?:RPATH|RUNPATH)\)',dyn)
 stack=[x.split() for x in prog.splitlines() if x.strip().startswith('GNU_STACK ')];assert len(stack)==1 and stack[0][-2]=='RW'
 for f,x in [('libtriplebit_core.a',raw),('cli-main.o',cli),('triplebit',binary),('compile_commands.json',(build/'compile_commands.json').read_bytes()),('core-link.txt',(build/'CMakeFiles/triplebit_core.dir/link.txt').read_bytes()),('cli-link.txt',(build/'CMakeFiles/triplebit.dir/link.txt').read_bytes()),('elf-dynamic.txt',dyn.encode()),('elf-header.txt',hdr.encode()),('elf-program.txt',prog.encode())]:(out/f).write_bytes(x)
 write(out/'symbols.json',compact_symbols(syms,final))
 write(out/'proof.json',{'source':inv,'configured_count':len(want_objs),'actual_core':len(core),'actual_cli':1,'grammar':grammar,'compile_actual':compile_actual,'archive_links':raw_ar,'cli_link':cli_link,'members':members,'objects':records,'cli_sha256':sha(cli),'binary_sha256':sha(binary),'archive_sha256':sha(raw),'dependencies':deps,'needed':needed,'native':False})
 assert verify_source(src,out.parent/('source-'+name+'.json'))==inv
 print('S0_STATIC_MODE_COMPLETE',name,len(core),len(want_objs),sha(raw),sha(cli),sha(binary))
def compare(root):
 def load(mode):
  p=root/mode;raw=(p/'libtriplebit_core.a').read_bytes();proof=json.loads((p/'proof.json').read_text())
  a=archive(raw,proof['members']);cli=(p/'cli-main.o').read_bytes();binary=(p/'triplebit').read_bytes();receipt=json.loads((p/'symbols.json').read_text());symbols={'archive':{**{k:elf_symbols(v,1) for k,v in a.items()},'cli/main.cpp.o':elf_symbols(cli,1)},'final':elf_symbols(binary,3)}
  assert receipt==compact_symbols(symbols['archive'],symbols['final'])
  return a,cli,binary,symbols,proof
 old,oc,ob,osym,op=load('old');new,nc,nb,nsym,np=load('seam')
 assert list(new)==[Path(f).name+'.o' for f in NEW_CORE] and list(old)==[Path(f).name+'.o' for f in CORE]
 assert set(new)-set(old)=={'select_dispatch.cpp.o'} and set(old)<=set(new)
 changed=[k for k in old if old[k]!=new[k]]
 assert changed==['execution.cpp.o'] and oc==nc and ob!=nb
 assert op['cli_link']==np['cli_link']
 assert set(np['dependencies'])-set(op['dependencies'])=={'src/query/select_dispatch.cpp'}
 for f in op['dependencies']:
  olddeps=set(op['dependencies'][f]['repo']);newdeps=set(np['dependencies'][f]['repo'])
  assert newdeps==(olddeps|{'src/query/select_dispatch.hpp'} if f=='src/query/execution.cpp' else olddeps),(f,olddeps,newdeps)
 assert set(np['dependencies']['src/query/select_dispatch.cpp']['repo'])=={'src/query/select_dispatch.cpp','src/query/select_dispatch.hpp','include/triplebit.hpp'}
 def normalized(proof,f):
  a=proof['compile_actual'][f];root=a[1][2:].removesuffix('/include')
  return [x.replace(root,'<SOURCE>') for x in a]
 assert set(np['compile_actual'])-set(op['compile_actual'])=={'src/query/select_dispatch.cpp'}
 assert all(normalized(op,f)==normalized(np,f) for f in op['compile_actual'])
 prefix=('_ZNK9triplebit5Store','_ZN9triplebit5Store')
 def public(s):
  return sorted((x[0],x[4],x[5]) for _,rs in s['archive'].items() for x in rs if x[1] and x[4]&15==2 and x[4]>>4 in (1,2) and x[0].startswith(prefix))
 assert public(osym)==public(nsym)
 def defs(s,p):return [(m,x) for m,rs in s['archive'].items() for x in rs if x[0].startswith(p) and x[1] and x[4]&15==2 and x[4]>>4 in (1,2)]
 select='_ZNK9triplebit5Store15select_parallelE';thunk='_ZN9triplebit6detail21execute_select_legacyE'
 a,b=defs(osym,select),defs(nsym,select)
 assert len(a)==len(b)==1 and a[0][0]=='execution.cpp.o' and b[0][0]=='select_dispatch.cpp.o' and a[0][1][0]==b[0][1][0]
 t=defs(nsym,thunk)
 assert not defs(osym,thunk) and len(t)==1 and t[0][0]=='execution.cpp.o'
 tn=t[0][1][0]
 assert len([x for x in nsym['archive']['select_dispatch.cpp.o'] if x[0]==tn and x[1]==0])==1
 for s in (osym,nsym):assert len([x for x in s['final'] if x[0]==a[0][1][0] and x[1] and x[4]&15==2])==1
 assert len([x for x in nsym['final'] if x[0]==tn and x[1] and x[4]&15==2])==1
 # Report raw symbol inventory differences only; no blanket machine equivalence.
 def fn(s):return {x[0]:x for x in s['archive']['execution.cpp.o'] if x[1] and x[4]&15==2}
 x,y=fn(osym),fn(nsym)
 assert len(x)==len([r for r in osym['archive']['execution.cpp.o'] if r[1] and r[4]&15==2])
 assert len(y)==len([r for r in nsym['archive']['execution.cpp.o'] if r[1] and r[4]&15==2])
 write(root/'pair-proof.json',{'nonexecution_legacy_core_equal':20,'cli_equal':True,'old_archive_members':21,'new_archive_members':22,'changed_old_members':changed,'added_member':'select_dispatch.cpp.o','public_store_definition_multiset_equal':len(public(osym)),'normalized_compile_args_equal':True,'expected_repo_dependencies_equal_with_private_header_addition':True,'old_select':a[0],'seam_select':b[0],'legacy_thunk':t[0],'execution_old_bytes':len(old['execution.cpp.o']),'execution_seam_bytes':len(new['execution.cpp.o']),'old_execution_symbols':len(x),'new_execution_symbols':len(y),'missing_execution_symbol_names':sorted(set(x)-set(y)),'new_execution_symbol_names':sorted(set(y)-set(x)),'common_size_changes':sorted([(k,x[k][3],y[k][3]) for k in set(x)&set(y) if x[k][3]!=y[k][3]]),'native':False,'performance':False,'old_execution_object_equivalence_claim':False,'inline_closure_equivalence_claim':False,'scope':'S0 static seam only'})
 print('S0_MATCHED_STATIC_SCOPE_PASS NO_NATIVE NO_TIMING LEGACY_EXECUTION_CHANGED')
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('source','pre','mode','compare'));p.add_argument('--out',required=True,type=Path);p.add_argument('--mode',choices=('old','seam'));p.add_argument('--src',type=Path);p.add_argument('--build',type=Path);a=p.parse_args()
 if a.phase=='source':source(a.out)
 elif a.phase=='pre':
  assert a.mode and a.src
  print('SOURCE_PRE',a.mode,verify_source(a.src,a.out/('source-'+a.mode+'.json')))
 elif a.phase=='mode':
  assert a.mode and a.src and a.build
  mode(a.mode,a.src,a.build,a.out)
 else:compare(a.out)
if __name__=='__main__':main()
