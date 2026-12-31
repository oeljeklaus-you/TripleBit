"""Exact posting-run memo synthetic focused correctness source. No benchmark or corpus."""
if not __debug__:
    raise RuntimeError("Python optimization forbidden")
import hashlib,importlib.util,json,os,re,resource,shutil,signal,stat,subprocess,sys,time
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/stage-posting-run-memo-focused-correctness-20261231\",\"adapter\":\".github/benchmarks/stage-posting-run-memo/focused_correctness.py\",\"workflow\":\".github/workflows/stage-posting-run-memo-focused-correctness.yml\",\"static_head\":\"6d331738ceb86304323e2bbdea02f3054a862356\",\"static_tree\":\"0dbb3d7fa8c972d3c61169436f8210c59a008f6b\",\"static_branch\":\"validation/stage-posting-run-memo-matched-compile-only-20261231\",\"product_base\":\"c488ccf8c06819e51d739878225f368909c0ad56\",\"macro\":\"TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO\",\"compiler_path\":\".github/benchmarks/stage-posting-run-memo/compile.py\",\"helper_path\":\"tests/stage_posting_run_memo.cpp\",\"expected_path\":\".github/benchmarks/stage-posting-run-memo/expected.txt\",\"verifier_path\":\".github/benchmarks/stage-posting-run-memo/verify_focus.py\",\"compiler_source\":{\"sha256\":\"fc1bc46373d84f0837f35c911b058c8d07c993d8f060257508b48e458afdbf96\",\"bytes\":35235},\"helper_source\":{\"sha256\":\"e4feba6505e5a6a2cbaa63238d787ea73325e184c84476e63cdb41d76e298f48\",\"bytes\":11433},\"expected_source\":{\"sha256\":\"f495af1c7e9e17e31b884bc0cef8fe3910b98f48e9887396ef395d4ca5eb8e57\",\"bytes\":2474},\"verifier_source\":{\"sha256\":\"faa3fd638f9d78cb3948a51312a6bcde04be53659660e1d231b5a58a97976ec2\",\"bytes\":3275},\"candidate_compiler_run\":52984243116,\"static_source_manifest_sha256\":\"ede50f97e8d16bd0869af2bab031be8e9336070880a394a38ac58ac702677d9d\",\"candidate_artifacts\":{\"zero\":{\"artifact_id\":18337094130,\"zip\":{\"bytes\":10273222,\"sha256\":\"e249285f1fc6a4d1e1424269c5674c304b63aeb82aa35a211d75f45b329046bb\"}},\"matched\":{\"artifact_id\":18337258087,\"zip\":{\"bytes\":10273857,\"sha256\":\"91c36f09053c74f05a48632a22031e2b5b92d158b34d67a25e3f9f380f2f3093\"}},\"default\":{\"artifact_id\":18337564432,\"zip\":{\"bytes\":10273390,\"sha256\":\"7278a2930d1736926051b9ef2a27f0a8e697a75fa4aefa5a75cf486e3fbdaa31\"}}},\"independent_static_proof\":{\"run\":52984243116,\"scope\":\"compiler-only; no native or timing\",\"head\":\"6d331738ceb86304323e2bbdea02f3054a862356\",\"tree\":\"0dbb3d7fa8c972d3c61169436f8210c59a008f6b\",\"monotone\":{\"sha256\":\"9c2909873ef1c47020d2a4343648e45fae99752141d36b2a0f914a8d48d2e641\"},\"rcc\":{\"sha256\":\"0c0d383d7eaf4269effd00c211237bb4158cfa018184d88a829157bfa4613436\",\"manifest_field_typo_correction\":{\"sha256\":\"74c30c03948222f8e49b9ceb752a5b116b069f3bf8eebae09282dc75628cf8e1\",\"correct\":\"ede50f97e8d16bd0869af2bab031be8e9336070880a394a38ac58ac702677d9d\"}}},\"independent_stock_proof\":{\"run\":52984243015,\"sha256\":\"607619a4865ac1fa714aa11ad4f2e748ef1c81b26e9dc62f331b48b92945f9f0\",\"head\":\"6d331738ceb86304323e2bbdea02f3054a862356\",\"tree\":\"0dbb3d7fa8c972d3c61169436f8210c59a008f6b\",\"success_jobs\":[164050670447,164050670744,164050670859,164050670884],\"skipped_release_jobs\":[164050672505,164059881738],\"artifact_count\":0},\"roles\":{\"off\":{\"files\":{\"algebra.cpp.o.d\":{\"bytes\":18093,\"sha256\":\"73e8811c1d7c3141c660c27c659858fde4af0f5768de3083ac92d656eb53ffcc\"},\"cli-elf-dynamic.txt\":{\"bytes\":1826,\"sha256\":\"bc96582a0f3c9efd9c64148c525623b6d82caadb4b8c789e7526165f933814cc\"},\"cli-elf-headers.txt\":{\"bytes\":3080,\"sha256\":\"2d883629d2eaed63ff95774ac289f38c1309023406e15983c9079b7dc2456783\"},\"cli.o\":{\"bytes\":1390272,\"sha256\":\"6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9\"},\"cli.o.d\":{\"bytes\":19157,\"sha256\":\"58a07ef2ae3170c86c234b3e5bcec854aa79586a01029830d00d86a72642eed7\"},\"compiler.log\":{\"bytes\":17250,\"sha256\":\"698dae8108636ab67d79e81c82dd187b9463c9276fd05a41aaea97f29cf01367\"},\"dataset_backup.cpp.o.d\":{\"bytes\":14925,\"sha256\":\"9bf8e1786ec1818687cac1d1eeb13278cb2ad596a1c6e87b72b450a0a5095983\"},\"dataset_vacuum.cpp.o.d\":{\"bytes\":16167,\"sha256\":\"40b0367b326bcc30c41b19e16ac77e4f297329461ac063cea208872cf11c2c33\"},\"digest.cpp.o.d\":{\"bytes\":12954,\"sha256\":\"43289f34b566cf4422b1e329e9ed049988b931f66b346daff6cba3d5c9ece4b2\"},\"execution.cpp.o.d\":{\"bytes\":17513,\"sha256\":\"1bd024be013bb1bbfca9e0fdfab97e0211fdf4b86cb47c8c35b719a969383062\"},\"explore.cpp.o.d\":{\"bytes\":14947,\"sha256\":\"ae9c22750e2ce864373634fb8cde12052c9403de15feef3960d5809efa41aee6\"},\"focus\":{\"bytes\":2850512,\"sha256\":\"96bf336ca44002e59708fe4801c27e8718b3557998809dea1254fd9b1f3e9b87\"},\"focus-elf-dynamic.txt\":{\"bytes\":1826,\"sha256\":\"42fb4927c4395b726b804941fc2d44738a6cae9c6ea8fc6be6663bac77a61571\"},\"focus-elf-headers.txt\":{\"bytes\":3080,\"sha256\":\"5e69e99151365345068d4e9b1b1724ff41344014cb49337f50477930e1ce8620\"},\"focus.o\":{\"bytes\":159784,\"sha256\":\"d452bff0510227b3ebbeb7c2b9dae5c4e5514cec52a2a2ea7f0c920266e1113f\"},\"focus.o.d\":{\"bytes\":13939,\"sha256\":\"c53000aaf1e4544dabaee9fb37d2751aa09d352cb71254096428406735d36015\"},\"hybrid.cpp.o.d\":{\"bytes\":14912,\"sha256\":\"ed2165baf7bd5d6bbcae58cb39daad4e1a8bc7bb9b6f818211284361bce48bb7\"},\"libtriplebit_core.a\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"ordinary\":{\"bytes\":3878872,\"sha256\":\"a35b59ae2a87b69b07e48f9c14f381762e1120fc13cd0d9a2953e9c4feca89c7\"},\"parallel_scan.cpp.o.d\":{\"bytes\":14792,\"sha256\":\"aac340df36583dddf1e90ac06404aa0c55669b539a5ae70941ba800d7efc66d2\"},\"query_workers.cpp.o.d\":{\"bytes\":14293,\"sha256\":\"15853e5f17af7cdf2fbbdc37df0d4a2ec5ee986de58db7b064feadef9883d7c8\"},\"rdf_value.cpp.o.d\":{\"bytes\":14012,\"sha256\":\"aa2972455bf81c7ff109dc22e37494da2f8119f50b0a7b701048ff5ac2728883\"},\"role.json\":{\"bytes\":1247026,\"sha256\":\"f280efaaa983216728e917f97a70b47212b799d0ac7a8abe6f1375e3bc23b82f\"},\"regex.cpp.o.d\":{\"bytes\":11797,\"sha256\":\"99343f77e13489417f6be3afc872bab565710a67b27ba444dbe75bcb1ca02501\"},\"scan.cpp.o.d\":{\"bytes\":14734,\"sha256\":\"41824d2669579bb617945f15cc1e4ec5ac0696df04cb22c473897d9cfe3c6c73\"},\"shacl.cpp.o.d\":{\"bytes\":15324,\"sha256\":\"3533e1665e61351efe15cb59d96f11d0bc2ab8989e98606bb39581ca96097792\"},\"snapshot.cpp.o.d\":{\"bytes\":20279,\"sha256\":\"136c1eff776d01cc69a19d34cf193ebd6343f30b0e7ba119d227cb8cc48d3de0\"},\"sparql_update.cpp.o.d\":{\"bytes\":15695,\"sha256\":\"e13b351bc533c7698667901115856bd294fd951100ff3bbaa0702bd5070c5b18\"},\"storage.cpp.o.d\":{\"bytes\":16123,\"sha256\":\"33a60568c5fc0c934941c61f9a5289f234c02c18ef3fad2d50b6edddb1dc5fec\"},\"syntax.cpp.o.d\":{\"bytes\":14737,\"sha256\":\"a0506709177c9ca34f8b94a3956555c69ddacb68c1aca6695105fb046d5ab635\"},\"text.cpp.o.d\":{\"bytes\":16004,\"sha256\":\"858116c1965178eaed035275adcef478adc046de77ed096e001fbb0f0373c21f\"},\"vector.cpp.o.d\":{\"bytes\":16284,\"sha256\":\"8e869af38399d0ca9de3942c4ca6bf8ec6ddd2583be4b2cc6bdd6920cb4f79cf\"},\"wal_changes.cpp.o.d\":{\"bytes\":14054,\"sha256\":\"c021b33d73333b0bb75c1bc0808323875273cfd85160dcd35649b9d251b1891b\"},\"wal_dictionary.cpp.o.d\":{\"bytes\":14394,\"sha256\":\"a45f38baf142844c3e4ba27104f5b1f02061cfc4096d37a087a5bb8b6ec185fb\"}},\"binary\":{\"bytes\":2850512,\"sha256\":\"96bf336ca44002e59708fe4801c27e8718b3557998809dea1254fd9b1f3e9b87\"}},\"on\":{\"files\":{\"algebra.cpp.o.d\":{\"bytes\":18093,\"sha256\":\"73e8811c1d7c3141c660c27c659858fde4af0f5768de3083ac92d656eb53ffcc\"},\"cli-elf-dynamic.txt\":{\"bytes\":1826,\"sha256\":\"52dab2728599463c379957ab4430ecbc3dddd011844ecdf25852e6406c661f62\"},\"cli-elf-headers.txt\":{\"bytes\":3080,\"sha256\":\"59c16d76ecb091b86b17c90894273610734f6d86a8d696b24d21a525a9d1cee6\"},\"cli.o\":{\"bytes\":1390272,\"sha256\":\"6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9\"},\"cli.o.d\":{\"bytes\":19157,\"sha256\":\"58a07ef2ae3170c86c234b3e5bcec854aa79586a01029830d00d86a72642eed7\"},\"compiler.log\":{\"bytes\":17250,\"sha256\":\"887504d26570833d0232a111348e3ab6d8be24828f08447e6903d2189b095afa\"},\"dataset_backup.cpp.o.d\":{\"bytes\":14925,\"sha256\":\"9bf8e1786ec1818687cac1d1eeb13278cb2ad596a1c6e87b72b450a0a5095983\"},\"dataset_vacuum.cpp.o.d\":{\"bytes\":16167,\"sha256\":\"40b0367b326bcc30c41b19e16ac77e4f297329461ac063cea208872cf11c2c33\"},\"digest.cpp.o.d\":{\"bytes\":12954,\"sha256\":\"43289f34b566cf4422b1e329e9ed049988b931f66b346daff6cba3d5c9ece4b2\"},\"execution.cpp.o.d\":{\"bytes\":17513,\"sha256\":\"1bd024be013bb1bbfca9e0fdfab97e0211fdf4b86cb47c8c35b719a969383062\"},\"explore.cpp.o.d\":{\"bytes\":14947,\"sha256\":\"ae9c22750e2ce864373634fb8cde12052c9403de15feef3960d5809efa41aee6\"},\"focus\":{\"bytes\":2850616,\"sha256\":\"3fda15557953244940d90b032ccb2ead4def596d30f5f2e06d305d2d863a428a\"},\"focus-elf-dynamic.txt\":{\"bytes\":1826,\"sha256\":\"eccedbef151a2019713d41436d39cc641e297e1c95541113a10d8b44ad6b2fea\"},\"focus-elf-headers.txt\":{\"bytes\":3080,\"sha256\":\"ab69a4037f7225f3b382d676ff81887b4d4b2fc41d983cdfc619892139c15bad\"},\"focus.o\":{\"bytes\":159784,\"sha256\":\"d452bff0510227b3ebbeb7c2b9dae5c4e5514cec52a2a2ea7f0c920266e1113f\"},\"hybrid.cpp.o.d\":{\"bytes\":14912,\"sha256\":\"ed2165baf7bd5d6bbcae58cb39daad4e1a8bc7bb9b6f818211284361bce48bb7\"},\"focus.o.d\":{\"bytes\":13939,\"sha256\":\"c53000aaf1e4544dabaee9fb37d2751aa09d352cb71254096428406735d36015\"},\"libtriplebit_core.a\":{\"bytes\":5380454,\"sha256\":\"3760ca17ddfab121ea5db75179d3d9a81d00cca7a69f564889771d3f2415cde7\"},\"ordinary\":{\"bytes\":3878976,\"sha256\":\"03e81c7ccc2bb8d8544668f4f217e6bf164603530e3b04570b4de8d958241a40\"},\"parallel_scan.cpp.o.d\":{\"bytes\":14792,\"sha256\":\"aac340df36583dddf1e90ac06404aa0c55669b539a5ae70941ba800d7efc66d2\"},\"query_workers.cpp.o.d\":{\"bytes\":14293,\"sha256\":\"15853e5f17af7cdf2fbbdc37df0d4a2ec5ee986de58db7b064feadef9883d7c8\"},\"rdf_value.cpp.o.d\":{\"bytes\":14012,\"sha256\":\"aa2972455bf81c7ff109dc22e37494da2f8119f50b0a7b701048ff5ac2728883\"},\"regex.cpp.o.d\":{\"bytes\":11797,\"sha256\":\"99343f77e13489417f6be3afc872bab565710a67b27ba444dbe75bcb1ca02501\"},\"role.json\":{\"bytes\":1247026,\"sha256\":\"2fdb76e1360dd8e933aa98466455623c4f1f553869eba44b1c19979d22bc66e1\"},\"scan.cpp.o.d\":{\"bytes\":14734,\"sha256\":\"41824d2669579bb617945f15cc1e4ec5ac0696df04cb22c473897d9cfe3c6c73\"},\"shacl.cpp.o.d\":{\"bytes\":15324,\"sha256\":\"3533e1665e61351efe15cb59d96f11d0bc2ab8989e98606bb39581ca96097792\"},\"sparql_update.cpp.o.d\":{\"bytes\":15695,\"sha256\":\"e13b351bc533c7698667901115856bd294fd951100ff3bbaa0702bd5070c5b18\"},\"snapshot.cpp.o.d\":{\"bytes\":20279,\"sha256\":\"136c1eff776d01cc69a19d34cf193ebd6343f30b0e7ba119d227cb8cc48d3de0\"},\"storage.cpp.o.d\":{\"bytes\":16123,\"sha256\":\"33a60568c5fc0c934941c61f9a5289f234c02c18ef3fad2d50b6edddb1dc5fec\"},\"syntax.cpp.o.d\":{\"bytes\":14737,\"sha256\":\"a0506709177c9ca34f8b94a3956555c69ddacb68c1aca6695105fb046d5ab635\"},\"text.cpp.o.d\":{\"bytes\":16004,\"sha256\":\"858116c1965178eaed035275adcef478adc046de77ed096e001fbb0f0373c21f\"},\"vector.cpp.o.d\":{\"bytes\":16284,\"sha256\":\"8e869af38399d0ca9de3942c4ca6bf8ec6ddd2583be4b2cc6bdd6920cb4f79cf\"},\"wal_changes.cpp.o.d\":{\"bytes\":14054,\"sha256\":\"c021b33d73333b0bb75c1bc0808323875273cfd85160dcd35649b9d251b1891b\"},\"wal_dictionary.cpp.o.d\":{\"bytes\":14394,\"sha256\":\"a45f38baf142844c3e4ba27104f5b1f02061cfc4096d37a087a5bb8b6ec185fb\"}},\"binary\":{\"bytes\":2850616,\"sha256\":\"3fda15557953244940d90b032ccb2ead4def596d30f5f2e06d305d2d863a428a\"}}}}")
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
def fixed_git_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first focused source')
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==PINS['static_head'] and git(repo,'rev-parse',PINS['static_head']+'^{tree}').decode().strip()==PINS['static_tree'],'exact static sole parent')
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in (PINS['adapter'],PINS['workflow'])} and len(paths)==2 and git(repo,'status','--porcelain')==b'','exact two validation additions')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    need(git(repo,'diff','--check','HEAD^','HEAD')==b'','exact source whitespace')
    for p in (PINS['compiler_path'],PINS['helper_path'],PINS['expected_path'],PINS['verifier_path']):
        need(git(repo,'show','HEAD^:'+p)==raw(repo/p,16*1024*1024),'exact inherited source bytes '+p)
    return head
def load_static(repo):
    p=repo/PINS['compiler_path'];exact(p,PINS['compiler_source'],CAP)
    spec=importlib.util.spec_from_file_location('fixed_prior_static_compiler',p);need(spec is not None and spec.loader is not None,'fixed prior static compiler module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    need(m.CONF['macro']==PINS['macro'] and m.BASE==PINS['product_base'] and m.CONF['branch']==PINS['static_branch'],'exact inherited compiler config')
    for tool,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(tool).resolve(strict=True)))==h,'exact pinned compiler/library '+tool)
    return m
def verify_role(m,result,path,pins):
    # All 34 files per role (including raw .d closure and actual compiler log)
    # must match the independently reviewed prior matched artifact exactly.
    need(set(pins['files'])==m.ROLE_FILES and set(q.name for q in path.iterdir())==m.ROLE_FILES,'complete exact 34-member role inventory')
    observed={}
    for name,pin in pins['files'].items():
        observed[name]=info(exact(path/name,pin,m.LOG if name.endswith(('.log','.txt','.d','.json')) else m.MEMBER))
    need(result['source_commit']==PINS['static_head'] and result['phase']=='matched' and result['source_before']==result['source_after'] and len(result['objects'])==21,'exact prior source/archive closure')
    need(result['focus']['binary']==pins['binary'],'exact helper ELF identity')
    return observed
def load_verifier(repo):
    p=repo/PINS['verifier_path'];exact(p,PINS['verifier_source'])
    spec=importlib.util.spec_from_file_location('fixed_prior_receipt_verifier',p)
    need(spec is not None and spec.loader is not None,'exact verifier module')
    v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
    need(v.selftest()['frames']==60,'exact pure verifier')
    return v
def native_env(path):
    return {'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','HOME':str(path),'TMPDIR':str(path)}
def limit_argv():return ['/usr/bin/prlimit','--as=268435456:1073741824','--fsize=65536:65536','--']
def cap_witness(out):
    inherited={}
    for key,kind,wanted in (('as',resource.RLIMIT_AS,(268435456,1073741824)),('fsize',resource.RLIMIT_FSIZE,(65536,65536))):
        actual=resource.getrlimit(kind)
        need(all(a==resource.RLIM_INFINITY or a>=b for a,b in zip(actual,wanted)),'never raise inherited soft/hard resource limit')
        inherited[key]={'inherited':list(actual),'requested':list(wanted)}
    record_json(out/'inherited-limits.json',inherited)
    limits=subprocess.check_output(limit_argv()+['/bin/cat','/proc/self/limits'],cwd=out,env=native_env(out),timeout=10)
    need(len(limits)<=CAP and re.search(rb'^Max address space +268435456 +1073741824 +bytes',limits,re.M) and re.search(rb'^Max file size +65536 +65536 +bytes',limits,re.M),'actual AS/fsize witness')
    (out/'actual-process-limits.txt').write_bytes(limits)
    lines=[]
    for n in ('memory.max','memory.swap.max','cpu.max','pids.max'):
        p=Path('/sys/fs/cgroup')/n
        if p.is_file():
            with p.open('rb') as f:b=f.read(129)
            need(0<len(b)<=128 and re.fullmatch(rb'[0-9a-z ]+\n',b),'bounded actual cgroup token')
        else:b=b'unavailable\n'
        lines.append(n.encode()+b'='+b)
    (out/'observed-cgroup.txt').write_bytes(b''.join(lines))
def resource_ok(data):
    txt=data.decode('utf-8','strict')
    rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): ([0-9]+)\s*$',txt,re.M)
    exits=re.findall(r'^\s*Exit status: ([0-9]+)\s*$',txt,re.M)
    need(len(rss)==len(exits)==1 and 0<int(rss[0])<=1048576 and exits==['0'],'exact positive resource/exit receipt')
    return int(rss[0])
def check_result(stdout,stderr,expected,code,resource):
    need(code==0 and stdout==expected and not stderr,'exact focused receipt and exit')
    return resource_ok(resource)
def terminal_unreaped(pid):
    # WNOWAIT retains the child PID and its session/group identity until final reap.
    info=os.waitid(os.P_PID,pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
    need(info is None or (info.si_pid==pid and info.si_code in (os.CLD_EXITED,os.CLD_KILLED,os.CLD_DUMPED)),'exact unreaped terminal child identity')
    return info is not None
def owned_group(pid):
    terminal_unreaped(pid) # ChildProcessError if ownership has been lost.
    need(os.getpgid(pid)==pid and os.getsid(pid)==pid,'exact own unreaped session/group')
def group_members(pid,deadline):
    owned_group(pid)
    members=set();leader=False;seen=0
    with os.scandir('/proc') as processes:
        for p in processes:
            if not p.name.isascii() or not p.name.isdigit():continue
            seen+=1
            need(seen<=4096 and time.monotonic()<deadline,'bounded process-group verification')
            q=Path('/proc')/p.name/'stat'
            try:
                # Read only minimal process stat fields for group/session identity.
                with q.open('rb') as f:data=f.read(4097)
            except (FileNotFoundError,ProcessLookupError):continue
            need(0<len(data)<=4096,'bounded process stat')
            close=data.rfind(b')')
            need(close>0 and data.startswith(p.name.encode()+b' ('),'exact process stat PID')
            fields=data[close+1:].split()
            need(len(fields)>=4 and fields[2].isdigit() and fields[3].isdigit(),'exact group/session stat fields')
            # Never silently ignore a process in our session that changed groups.
            if int(fields[3])==pid:need(int(fields[2])==pid,'unexpected alternate group in owned session')
            if int(fields[2])!=pid:continue
            need(int(fields[3])==pid,'same owned session')
            if int(p.name)==pid:leader=True
            else:members.add(int(p.name))
    need(leader and time.monotonic()<deadline,'unreaped group leader still present within deadline')
    return members
def signal_owned(pid,sig,deadline):
    owned_group(pid)
    need(time.monotonic()<deadline,'fixed cleanup deadline after group ownership check')
    os.killpg(pid,sig)
def wait_body(pid,deadline):
    owned_group(pid)
    while time.monotonic()<deadline:
        if terminal_unreaped(pid):return time.monotonic()<=deadline
        time.sleep(min(0.02,max(0,deadline-time.monotonic())))
    return False
def group_state(pid,deadline):
    try:return terminal_unreaped(pid),group_members(pid,deadline)
    except (ValueError,OSError):return None,None
def group_done(st):return st[0] is True and st[1]==set()
def await_group(pid,deadline):
    while time.monotonic()<deadline:
        st=group_state(pid,deadline)
        if group_done(st):return st
        if st==(None,None):return st
        time.sleep(min(0.02,max(0,deadline-time.monotonic())))
    return None,None
def cleanup_group(child,body_ok,deadline):
    pid=child.pid
    receipt={'pid':pid,'body_completed':body_ok,'term_sent':False,'kill_sent':False,'initial_survivors':None,'leader_reaped':False,'absence_verified':False,'status':'HOLD'}
    code=None
    try:
        owned_group(pid)
        st=group_state(pid,deadline)
        if st[1] is not None:receipt['initial_survivors']=len(st[1])
        # Even a wrapper that exits 0 with surviving descendants is not a pass.
        hold=not body_ok or not group_done(st)
        if not group_done(st):
            # Both signals target only the still-owned, unreaped child session.
            need(time.monotonic()<deadline,'cleanup deadline before TERM')
            signal_owned(pid,signal.SIGTERM,deadline);receipt['term_sent']=True
            st=await_group(pid,min(deadline,time.monotonic()+2))
            if not group_done(st):
                need(time.monotonic()<deadline,'cleanup deadline before KILL')
                signal_owned(pid,signal.SIGKILL,deadline);receipt['kill_sent']=True
                st=await_group(pid,deadline)
        need(group_done(st) and time.monotonic()<deadline,'owned group members unverified at fixed deadline')
        # Only reap after positively observing the leader terminal and no other group members.
        code=child.wait(timeout=max(0,deadline-time.monotonic()));receipt['leader_reaped']=True
        try:os.killpg(pid,0)
        except ProcessLookupError:receipt['absence_verified']=True
        else:raise RuntimeError('group absence unverified after reap; no signal to possibly reused PID')
        need(time.monotonic()<=deadline,'fixed total watchdog deadline')
        if not hold:receipt['status']='CLEAN'
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        receipt['error']=type(exc).__name__+': '+str(exc)
    return code,receipt
def preserve_first(first,cleanup):
    if first is not None:raise first from cleanup
    raise cleanup
def final_role_receipt(out,receipt,deadline):
    if time.monotonic()>deadline:
        receipt['status']='HOLD';receipt['error']='fixed total watchdog deadline before raw receipt'
        record_json(out/'receipt.json',receipt)
        raise ValueError('focused raw receipt deadline HOLD')
    record_json(out/'receipt.json',receipt)
    if time.monotonic()>deadline:
        receipt['status']='HOLD';receipt['error']='fixed total watchdog deadline during raw receipt'
        record_json(out/'receipt.json',receipt)
        raise ValueError('focused raw receipt deadline HOLD')
def run_role(binary,pin,expected,out,m,custody,verifier):
    out.mkdir();cap_witness(out)
    need(stat.S_IMODE(binary.lstat().st_mode)==0o644,'private copied static ELF mode')
    exact(binary,pin,m.MEMBER);binary.chmod(0o500)
    need(stat.S_IMODE(binary.lstat().st_mode)==0o500,'exact private execute mode')
    exact(binary,pin,m.MEMBER)
    # Eligible synthetic-only focused policy, not the protected real-corpus G+EOF protocol.
    argv=['/usr/bin/timeout','--signal=TERM','--kill-after=5s','175s','/usr/bin/time','-v','-o',str(out/'resource.txt'),*limit_argv(),str(binary)]
    with (out/'stdout').open('xb') as stdout,(out/'stderr').open('xb') as stderr:
        started=time.monotonic()
        child=subprocess.Popen(argv,cwd=out,env=native_env(out),stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
        custody['native_started']=True
        custody['absence_verified']=False
        body_ok=False
        first_error=None
        try:body_ok=wait_body(child.pid,started+175)
        except BaseException as exc:first_error=exc
        finally:
            try:
                code,group=cleanup_group(child,body_ok,started+180)
                custody['absence_verified']=group['absence_verified']
                if first_error is not None:group['first_error']=type(first_error).__name__+': '+str(first_error)
                record_json(out/'process-group-cleanup.json',group)
                if time.monotonic()>started+180:
                    group['status']='HOLD';group['error']='fixed total watchdog deadline during receipt'
                    record_json(out/'process-group-cleanup.json',group)
            except BaseException as cleanup_error:
                preserve_first(first_error,cleanup_error)
        if first_error is not None:raise first_error
        need(group['status']=='CLEAN' and group['absence_verified'] and code is not None,'focused group cleanup HOLD')
    (out/'exit-status.txt').write_text(str(code)+'\n')
    exact(binary,pin,m.MEMBER)
    (out/'binary-after.sha256').write_text(pin['sha256']+'\n')
    stdout_bytes=raw(out/'stdout',CAP,True);stderr_bytes=raw(out/'stderr',CAP,True)
    rss=check_result(stdout_bytes,stderr_bytes,expected,code,raw(out/'resource.txt'))
    verified=verifier.verify(stdout_bytes,stderr_bytes,code)
    need(verified['frames']==60 and verified['scenes']==11 and verified['stdout_sha256']==sha(expected),'exact synthetic frame count')
    final_role_receipt(out,{'binary':pin,'stdout':info(expected),'verification':verified,'exit':0,'max_rss_kib':rss,'resource_only':True,'benchmark':False,'argv_count':0,'status':'PASS_FOCUSED_CORRECTNESS_ONLY'},started+180)
def artifact_gate(path):
    need(stat.S_ISDIR(path.lstat().st_mode),'ordinary evidence root')
    allowed={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json'}
    top={'source.json','identity.json','cleanup.json','summary.json','SHA256SUMS'}
    files={};total=0
    for p in path.iterdir():
        st=p.lstat()
        if stat.S_ISDIR(st.st_mode):
            need(p.name in {'off','on'},'exact role directory')
            for q in p.iterdir():
                need(q.name in allowed,'exact receipt file name')
                b=raw(q,CAP,True);files[q.relative_to(path).as_posix()]=b;total+=len(b)
        else:
            need(p.name in top,'exact root receipt name')
            b=raw(p,CAP,True);files[p.name]=b;total+=len(b)
    need(total<=TOTAL and len(files)<=len(top)+2*len(allowed),'bounded focused receipts')
    return files
def group_models():
    from unittest.mock import Mock,patch
    from types import SimpleNamespace
    # Pure mock state transitions only: no signals, processes, /proc or files.
    with patch.object(os,'waitid',return_value=None):assert not terminal_unreaped(20)
    with patch.object(os,'waitid',return_value=SimpleNamespace(si_pid=20,si_code=os.CLD_EXITED)),patch.object(os,'getpgid',return_value=20),patch.object(os,'getsid',return_value=20):
        assert terminal_unreaped(20);owned_group(20)
    for bad in (SimpleNamespace(si_pid=21,si_code=os.CLD_EXITED),SimpleNamespace(si_pid=20,si_code=os.CLD_STOPPED)):
        with patch.object(os,'waitid',return_value=bad):
            try:terminal_unreaped(20)
            except ValueError:pass
            else:raise AssertionError('unowned/nonterminal waitid accepted')
    with patch.object(os,'waitid',return_value=None),patch.object(os,'getpgid',return_value=20),patch.object(os,'getsid',return_value=21):
        try:owned_group(20)
        except ValueError:pass
        else:raise AssertionError('foreign session accepted')
    cases=[
      ('normal',True,(True,set()),[],[],True,'CLEAN',True),
      ('term-survivor',True,(True,{21}),[(True,set())],[signal.SIGTERM],True,'HOLD',True),
      ('kill-survivor',True,(True,{21}),[(True,{21}),(True,set())],[signal.SIGTERM,signal.SIGKILL],True,'HOLD',True),
      ('body-timeout',False,(False,{21}),[(False,{21}),(True,set())],[signal.SIGTERM,signal.SIGKILL],True,'HOLD',True),
      ('proc-unavailable',True,(None,None),[(None,None),(None,None)],[signal.SIGTERM,signal.SIGKILL],False,'HOLD',False),
      ('possible-reused-pgid',True,(True,set()),[],[],False,'HOLD',True),
    ]
    for name,body,initial,after,signals,absent,status,reaped in cases:
        child=Mock();child.pid=20;child.wait.return_value=0
        with patch.dict(globals(),{'owned_group':Mock(),'group_state':Mock(return_value=initial),'await_group':Mock(side_effect=after),'signal_owned':Mock()}):
            with patch.object(time,'monotonic',return_value=100),patch.object(os,'killpg',side_effect=ProcessLookupError if absent else None) as signal0:
                code,receipt=cleanup_group(child,body,180)
                assert receipt['status']==status and receipt['absence_verified']==absent and receipt['leader_reaped']==reaped,name
                assert [c.args for c in globals()['signal_owned'].call_args_list]==[(20,z,180) for z in signals],name
                assert child.wait.call_count==int(reaped),name
                assert signal0.call_count==int(reaped),name
                if reaped:signal0.assert_called_once_with(20,0)
    child=Mock();child.pid=20
    with patch.dict(globals(),{'owned_group':Mock(side_effect=ValueError('unowned')),'signal_owned':Mock()}),patch.object(os,'killpg') as group:
        _,r=cleanup_group(child,True,180)
        assert not r['absence_verified'] and not r['leader_reaped'] and r['status']=='HOLD'
        globals()['signal_owned'].assert_not_called();group.assert_not_called();child.wait.assert_not_called()
    child=Mock();child.pid=20
    with patch.dict(globals(),{'owned_group':Mock(),'group_state':Mock(return_value=(False,{21})),'signal_owned':Mock()}),patch.object(time,'monotonic',return_value=180):
        _,r=cleanup_group(child,False,180)
        assert r['status']=='HOLD' and not r['absence_verified'] and not r['leader_reaped'];globals()['signal_owned'].assert_not_called()
    for limits in (((268435455,1073741824),(65536,65536)),((268435456,1073741823),(65536,65536)),((268435456,1073741824),(65535,65536)),((268435456,1073741824),(65536,65535))):
        with patch.object(resource,'getrlimit',side_effect=limits),patch.object(subprocess,'check_output') as run:
            try:cap_witness(Mock())
            except ValueError:pass
            else:raise AssertionError('inherited limit raised')
            run.assert_not_called()
    import io
    def proc_model(records,expected=None):
        names=[SimpleNamespace(name=str(p)) for p in records]
        scan=Mock();scan.__enter__=Mock(return_value=iter(names));scan.__exit__=Mock(return_value=False)
        def opener(path,*args):
            value=records[int(path.parent.name)]
            if isinstance(value,Exception):raise value
            return io.BytesIO(value)
        with patch.dict(globals(),{'owned_group':Mock()}),patch.object(os,'scandir',return_value=scan),patch.object(Path,'open',opener),patch.object(time,'monotonic',return_value=100):
            if expected is not None:assert group_members(20,180)==expected
            else:
                try:group_members(20,180)
                except (ValueError,OSError):pass
                else:raise AssertionError('unsafe group inventory accepted')
    leader=b'20 (wrapper name) Z 1 20 20 0 0\n'
    proc_model({20:leader,21:b'21 (descendant ) name) S 20 20 20 0 0\n',22:b'22 (unrelated) S 1 22 22 0 0\n',23:FileNotFoundError()}, {21})
    proc_model({20:leader,21:b'21 (invalid session) S 20 20 999 0 0\n'})
    proc_model({20:leader,21:b'21 (alternate own group) S 20 21 20 0 0\n'})
    proc_model({20:leader,21:PermissionError()})
    proc_model({21:b'21 (orphan) S 20 20 20 0 0\n'})
    proc_model({20:leader,21:b'bad stat'})
    # Positive WNOWAIT observation crossing body deadline is not body completion.
    for times,good in (([174.9,175.0],True),([174.9,175.1],False)):
        with patch.dict(globals(),{'owned_group':Mock(),'terminal_unreaped':Mock(return_value=True)}),patch.object(time,'monotonic',side_effect=times):
            assert wait_body(20,175)==good
    with patch.dict(globals(),{'owned_group':Mock()}),patch.object(time,'monotonic',return_value=179),patch.object(os,'killpg') as kill:
        signal_owned(20,signal.SIGTERM,180);kill.assert_called_once_with(20,signal.SIGTERM)
    with patch.dict(globals(),{'owned_group':Mock()}),patch.object(time,'monotonic',return_value=180),patch.object(os,'killpg') as kill:
        try:signal_owned(20,signal.SIGTERM,180)
        except ValueError:pass
        else:raise AssertionError('post-ownership deadline signal accepted')
        kill.assert_not_called()
    first=RuntimeError('first wait error');second=OSError('cleanup receipt write error')
    try:preserve_first(first,second)
    except RuntimeError as caught:assert caught is first and caught.__cause__ is second
    else:raise AssertionError('first failure masked')
    try:preserve_first(None,second)
    except OSError as caught:assert caught is second
    else:raise AssertionError('cleanup failure swallowed')
    for times,good in (([179,179.5],True),([181],False),([179,181],False)):
        writes=[]
        with patch.dict(globals(),{'record_json':Mock(side_effect=lambda p,r:writes.append(dict(r)))}),patch.object(time,'monotonic',side_effect=times):
            try:final_role_receipt(Path('/unused'),{'status':'PASS_FOCUSED_CORRECTNESS_ONLY'},180)
            except ValueError:assert not good and writes[-1]['status']=='HOLD'
            else:assert good and writes[-1]['status']=='PASS_FOCUSED_CORRECTNESS_ONLY'
    print('pure owned group eight states, waitid/session two positives/three rejects, proc inventory one positive/five rejects, inherited AS/fsize no-raise four rejects, body observation boundary one positive/one reject, post-ownership deadline one positive/one reject, first error two cases, final raw deadline one positive/two rejects; no process or native')
def selftest():
    group_models()
    res=b'Maximum resident set size (kbytes): 100\nExit status: 0\n'
    assert check_result(b'abc\n',b'',b'abc\n',0,res)==100
    for args in ((b'abc\nX',b'',b'abc\n',0,res),(b'abc\n',b'x',b'abc\n',0,res),(b'abc\n',b'',b'abc\n',1,res),(b'abc\n',b'',b'abc\n',0,res.replace(b'100',b'1048577')),(b'abc\n',b'',b'abc\n',0,res+b'Exit status: 0\n')):
        try:check_result(*args)
        except ValueError:pass
        else:raise AssertionError('invalid receipt accepted')
    print('pure focus receipt one positive/five rejects; no compiler/native')
def main():
    # Exact independent static and ordinary stock authority must be present.
    need(PINS['independent_static_proof'] is not None and PINS['independent_static_proof']['rcc']['manifest_field_typo_correction'] is not None and PINS['independent_stock_proof'] is not None,'HOLD missing independent exact raw/static and ordinary stock proof')
    repo=Path.cwd().resolve();head=fixed_git_identity(repo);m=load_static(repo);verifier=load_verifier(repo)
    expected=exact(repo/PINS['expected_path'],PINS['expected_source'])
    need(expected==verifier.expected_stdout(),'exact independently reviewed canonical receipt')
    helper=exact(repo/PINS['helper_path'],PINS['helper_source'])
    runner=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    # Previous exact matched archive records embed this fixed compile path.
    work=runner/'posting-run-memo-static-work';static=runner/'posting-run-memo-static-matched';out=runner/'posting-run-memo-focused'
    need(not any(p.exists() for p in (work,static,out)),'fresh exact private paths')
    work.mkdir(mode=0o700);static.mkdir(mode=0o700);out.mkdir(mode=0o700)
    record_json(out/'source.json',{'head':head,'static_head':PINS['static_head'],'static_tree':PINS['static_tree'],'proofs':[PINS['independent_static_proof'],PINS['independent_stock_proof']],'macro':PINS['macro'],'helper':PINS['helper_source'],'expected':PINS['expected_source'],'verifier':PINS['verifier_source'],'benchmark':False})
    custody={'absence_verified':True,'native_started':False}
    static_rebuild_complete=False
    try:
        (work/'focus.cpp').write_bytes(helper)
        result={};same_job_raw={}
        for name,mode in (('off',0),('on',1)):
            target=static/name;target.mkdir()
            result[name]=m.role(repo,PINS['static_head'],mode,'matched',work,target)
            need(type(result[name]['mode']) is int and result[name]['mode']==mode,'exact raw mode')
            same_job_raw[name]=verify_role(m,result[name],target,PINS['roles'][name])
        need(m.compare_roles(result['off'],result['on'],'matched')['status']=='PASS_STATIC_ONLY','fresh same-job exact matched closure')
        m.artifact_gate(static,'matched')
        # Every product ELF/archive and every compiler/dependency receipt verified
        # before either synthetic helper can execute.
        need(PINS['roles']['off']['binary']!=PINS['roles']['on']['binary'],'distinct macro0/1 helper ELFs')
        static_rebuild_complete=True
        record_json(out/'identity.json',{'off':PINS['roles']['off']['binary'],'on':PINS['roles']['on']['binary'],'all_21_core_each':True,'all_34_raw_files_each':True,'both_verified_before_either_native':True,'same_job':True,'raw_file_pins':same_job_raw})
        for name in ('off','on'):
            run_role(static/name/'focus',PINS['roles'][name]['binary'],expected,out/name,m,custody,verifier)
        for tool,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(tool).resolve(strict=True)))==h,'exact compiler/library post identity')
    finally:
        if static_rebuild_complete and custody['absence_verified']:
            try:
                for p in (work,static):
                    if p.exists():shutil.rmtree(p)
            finally:
                record_json(out/'cleanup.json',{'static_rebuild_complete':True,'native_group_started':custody['native_started'],'process_group_absence_verified':True,'work_absent':not work.exists(),'static_absent':not static.exists()})
            need(not work.exists() and not static.exists(),'exact private build/executable cleanup')
        else:
            record_json(out/'cleanup.json',{'static_rebuild_complete':static_rebuild_complete,'native_group_started':custody['native_started'],'process_group_absence_verified':custody['absence_verified'] if custody['native_started'] else None,'scratch_retained':True,'work_absent':not work.exists(),'static_absent':not static.exists()})
            if sys.exc_info()[0] is None:raise RuntimeError('static rebuild incomplete or owned process group absence unverified; scratch retained')
    record_json(out/'summary.json',{'status':'PASS_FOCUSED_CORRECTNESS_ONLY','off_on_exact':True,'frames_per_role':60,'benchmark':False,'cleanup_verified':True})
    files=artifact_gate(out)
    need(set(files)==({'source.json','identity.json','cleanup.json','summary.json'}|{n+'/'+p for n in ('off','on') for p in ('inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json')}),'exact complete successful receipts')
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    artifact_gate(out)
if __name__=='__main__':
    if sys.argv==[sys.argv[0],'--selftest']:selftest()
    elif sys.argv==[sys.argv[0],'--artifact-gate']:
        root=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
        artifact_gate(root/'posting-run-memo-focused')
    elif sys.argv==[sys.argv[0]]:main()
    else:raise SystemExit('fixed focused argv')
