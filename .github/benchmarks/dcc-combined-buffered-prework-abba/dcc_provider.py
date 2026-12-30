"""Actual provider and safe build-only artifact admission, not native execution."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
SOURCE='95cf445c08372fdc112e3509e359bb1f613ec011'
SOURCE_TREE='bd1712144bf0121f7c9b29d1037a457aa04e27ed'
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
DIAGNOSTIC='736b13e195a85200999d856921a8232d01556d56'
DIAGNOSTIC_TREE='c264e97f251588b2ae056ab5426f7039c13e09dd'
BUILD='b102e054cd9d320e6118bde37a7e621073902ab8'
BUILD_TREE='5792091241354abdff4ebd913e8689f2b6f983c5'
SOURCE_BRANCH='validation/domain-degree-chunk-combined-integration-20261230'
BUILD_BRANCH='validation/domain-degree-chunk-combined-build-20261230'
ORDINARY=52683585801
CORRECT=52684791258
COMPILE=52684402531
ARTIFACT=18213991049
PINS_SHA='56986bca62e5ac6d6b519af001075f15927af54666a3cf077792f5c296214cc7'
MANIFEST_SHA='5d2f02861be73f45fa0ba2f851c0fefac2e9e705a298eaf16c33981bf01f6fac'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():
    return g.unique_json(g.read_regular(CODE/'dcc-build-pins.json',g.MIB,PINS_SHA))
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'ordinary','correct','build','source-commit','diagnostic-commit','build-commit','build-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected,skipped):
        row=p[k];r=row['run'];jobs=row['jobs']
        wf={'ordinary':(435844491,'.github/workflows/ci.yml'),'correct':(473911627,'.github/workflows/domain-combined-diagnostics.yml'),'build':(473913788,'.github/workflows/domain-combined-timing-build.yml')}[k]
        g.need(r['workflow_id']==wf[0] and r['path']==wf[1] and r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','actual complete exact first attempt')
        by={x['name']:x for x in jobs['jobs']}
        g.need(jobs['total_count']==len(jobs['jobs'])==len(by)==len(expected)+len(skipped) and set(by)==set(expected)|set(skipped),'exact job names')
        for n,j in by.items():
            good=n in expected
            g.need(j['id']==(expected[n] if good else skipped[n]) and j['run_id']==rid and j['run_attempt']==1 and j['head_sha']==head and j['status']=='completed' and j['conclusion']==('success' if good else 'skipped'),'all required provider job results')
        return by
    ordinary=run('ordinary',ORDINARY,SOURCE,SOURCE_BRANCH,{'build (ubuntu-latest)':163043275741,'build (macos-latest)':163043275725,'sanitizer':163043275804,'container':163043275447},{'release-artifacts':163043277099,'publish-release':163053942349})
    c=run('correct',CORRECT,DIAGNOSTIC,'validation/domain-degree-chunk-combined-diagnostics-tu-fix-20261230',{'combined-focused (off, off, off)':163047218241,'combined-focused (on, on, on)':163047218505,'combined-focused (off, on, off)':163047218526,'combined-focused (on, off, off)':163047218549,'combined-focused (on, on, off)':163047218571},{})
    b=run('build',COMPILE,BUILD,BUILD_BRANCH,{'pair':163045962255},{})['pair']
    def step(j,n):
        hits=[s for s in j['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step')
        return hits[0]
    for name in ('build (ubuntu-latest)','build (macos-latest)'):step(ordinary[name],'Run ctest --test-dir build --output-on-failure')
    step(ordinary['sanitizer'],'Run make test CXX=clang++ CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"')
    for j in c.values():
        for n in ('Admit exact clean combined source and diagnostic-only branch','Build exact uniform diagnostic policy and verify compile definitions','Exact degree plus DCC regression with branch-specific counters'):step(j,n)
    g.need([x['name'] for x in b['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Prove exact pair and compile both helpers without executing them','Upload exact paired executables and build proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'] and all(x['status']=='completed' and x['conclusion']=='success' for x in b['steps']),'exact build-only step inventory and all success')
    step(b,'Prove exact pair and compile both helpers without executing them');u=step(b,'Upload exact paired executables and build proof')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,BASE),('diagnostic-commit',DIAGNOSTIC,DIAGNOSTIC_TREE,SOURCE),('build-commit',BUILD,BUILD_TREE,SOURCE)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'actual exact source commit tree and sole parent')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole artifact')
    x=a['artifacts'][0];q=pins()
    g.need(x['id']==ARTIFACT and x['name']=='domain-combined-pair-'+BUILD and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==COMPILE and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual artifact and upload')
    return True
def validate_pair(directory):
    d=pathlib.Path(directory);q=pins();expected=q['members'];g.need({x.name for x in d.iterdir()}==set(expected)|{'artifact.zip'},'exact pair inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact provider ZIP size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(expected)==6 and set(z.namelist())==set(expected),'exact flat bounded archive')
        for i in z.infolist():
            m=expected[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=g.read_regular(d/i.filename,16*g.MIB,m['sha256']);g.need(b==z.read(i),'exact retained artifact member')
            st=(d/i.filename).stat()
            g.need(st.st_mode&0o777==(0o500 if i.filename in ('dcc-off','dcc-on') else 0o400),'exact file modes')
    m=g.read_regular(d/'manifest.json',g.MIB,MANIFEST_SHA)
    g.need(m==g.read_regular(CODE/'dcc-build-manifest.json',g.MIB,MANIFEST_SHA),'actual independently reviewed build proof')
    g.need((d/'degree-off').stat().st_mode&0o777==0o400 and (d/'degree-on').stat().st_mode&0o777==0o400,'degree members verified but never executable in DCC lane')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('ordinary','correct','build')}
    for k in ('source-commit','diagnostic-commit','build-commit','build-artifacts'):p[k]=load(k)
    g.need(verify_provider(p) is True,'actual green source qualification and build provider')
    q=pins();raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact archive size')
    d=w/'dcc-artifacts';d.mkdir(mode=0o700)
    (d/'artifact.zip').write_bytes(raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==6 and set(z.namelist())==set(q['members']),'exact safe archive')
        for i in z.infolist():
            m=q['members'][i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=z.read(i);g.need(g.sha(b)==m['sha256'],'exact actual member digest')
            f=d/i.filename;f.write_bytes(b);f.chmod(0o500 if i.filename in ('dcc-off','dcc-on') else 0o400)
    g.need(validate_pair(d) is True,'actual reviewed pair')
    raw=g.canon(p)+b'\n';g.write_new(w/'dcc-provider.json',raw)
    print(g.sha(raw))
if __name__=='__main__':main()
