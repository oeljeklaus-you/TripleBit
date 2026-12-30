"""Actual provider and safe build-only artifact admission, not native execution."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
SOURCE='b1c21814df7dab46d2af89d500a443af103105c1'
SOURCE_TREE='c371306faa143e1dcc27943a094f7004adb3a9cc'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
DIAGNOSTIC='972ea5f5e7e3f65bd09b6895b77c28f9b7db85cc'
DIAGNOSTIC_TREE='1291f93ca2d9277a928408c483c2b0ee4ae93f55'
BUILD='5f4a6e1cde1542ebd6537d70296a81121792325f'
BUILD_TREE='5b3df9a516c37f64eefdc3c430ce89e73ccab918'
SOURCE_BRANCH='validation/dcc-only-current-b1-main-20261230'
BUILD_BRANCH='validation/dcc-only-current-b1-timing-build-20261230'
ORDINARY=52689135726
CORRECT=52689858420
COMPILE=52689878529
ARTIFACT=18215701411
PINS_SHA='003d24ffa168fcbe9f1c9640c88082156dcaf2a6b2c547ae5d38db27e9b53f81'
MANIFEST_SHA='fe071592d494c43c09e36c2ccb9e28624d834312b9f07293d1b61b4e5a067882'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():
    return g.unique_json(g.read_regular(CODE/'dcc-build-pins.json',g.MIB,PINS_SHA))
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'ordinary','correct','build','source-commit','diagnostic-commit','build-commit','build-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected,skipped):
        row=p[k];r=row['run'];jobs=row['jobs']
        wf={'ordinary':(435844491,'.github/workflows/ci.yml'),'correct':(473944341,'.github/workflows/dcc-only-current-b1-diagnostics.yml'),'build':(473944442,'.github/workflows/dcc-only-current-b1-timing-build.yml')}[k]
        g.need(r['workflow_id']==wf[0] and r['path']==wf[1] and r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','actual complete exact first attempt')
        by={x['name']:x for x in jobs['jobs']}
        g.need(jobs['total_count']==len(jobs['jobs'])==len(by)==len(expected)+len(skipped) and set(by)==set(expected)|set(skipped),'exact job names')
        for n,j in by.items():
            good=n in expected
            g.need(j['id']==(expected[n] if good else skipped[n]) and j['run_id']==rid and j['run_attempt']==1 and j['head_sha']==head and j['status']=='completed' and j['conclusion']==('success' if good else 'skipped'),'all required provider job results')
        return by
    ordinary=run('ordinary',ORDINARY,SOURCE,SOURCE_BRANCH,{'build (ubuntu-latest)':163061420415,'build (macos-latest)':163061420472,'sanitizer':163061420090,'container':163061420599},{'release-artifacts':163061422180,'publish-release':163073171546})
    c=run('correct',CORRECT,DIAGNOSTIC,'validation/dcc-only-current-b1-diagnostics-20261230',{'full-maximum (ubuntu-latest, off)':163063777407,'full-maximum (macos-latest, on)':163063777657,'focused (max, on, off)':163063777678,'focused (endpoint, on, off)':163063777684,'focused (b1, on, off)':163063777713,'focused (frozen, off, off)':163063777730,'full-maximum (ubuntu-latest, on)':163063777734,'focused (frozen, on, off)':163063777745,'full-maximum (macos-latest, off)':163063777769,'focused (default, on, off)':163063777802,'focused (default, off, off)':163063777838,'focused (max, off, on)':163063777886,'focused (endpoint, off, off)':163063777911,'focused (max, off, off)':163063777920,'focused (max, on, on)':163063778010,'focused (b1, off, off)':163063778018},{})
    b=run('build',COMPILE,BUILD,BUILD_BRANCH,{'pair':163063843417},{})['pair']
    def step(j,n):
        hits=[s for s in j['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step')
        return hits[0]
    for name in ('build (ubuntu-latest)','build (macos-latest)'):step(ordinary[name],'Run ctest --test-dir build --output-on-failure')
    step(ordinary['sanitizer'],'Run make test CXX=clang++ CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"')
    for name,j in c.items():
        step(j,'Admit exact clean DCC-only current-main source')
        if name.startswith('focused ('):
            for n in ('Build exact uniform DCC and optional-stack diagnostics','Run exact five DCC and generation regressions'):step(j,n)
        else:
            for n in ('Build maximum optional stack, exact default/no-hook DCC variant','Run full CTest with exact required optional regressions'):step(j,n)
    g.need([x['name'] for x in b['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Prove exact DCC-only pair and compile without executing helper','Upload exact paired executables and build-only proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'] and all(x['status']=='completed' and x['conclusion']=='success' for x in b['steps']),'exact build-only step inventory and all success')
    step(b,'Prove exact DCC-only pair and compile without executing helper');u=step(b,'Upload exact paired executables and build-only proof')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,BASE),('diagnostic-commit',DIAGNOSTIC,DIAGNOSTIC_TREE,SOURCE),('build-commit',BUILD,BUILD_TREE,SOURCE)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'actual exact source commit tree and sole parent')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole artifact')
    x=a['artifacts'][0];q=pins()
    g.need(x['id']==ARTIFACT and x['name']=='dcc-only-buffered-pair-'+BUILD and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==COMPILE and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual artifact and upload')
    return True
def validate_pair(directory):
    d=pathlib.Path(directory);q=pins();expected=q['members'];g.need({x.name for x in d.iterdir()}==set(expected)|{'artifact.zip'},'exact pair inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact provider ZIP size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(expected)==4 and set(z.namelist())==set(expected),'exact flat bounded archive')
        for i in z.infolist():
            m=expected[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=g.read_regular(d/i.filename,16*g.MIB,m['sha256']);g.need(b==z.read(i),'exact retained artifact member')
            st=(d/i.filename).stat()
            g.need(st.st_mode&0o777==(0o500 if i.filename in ('dcc-off','dcc-on') else 0o400),'exact file modes')
    m=g.read_regular(d/'manifest.json',g.MIB,MANIFEST_SHA)
    g.need(m==g.read_regular(CODE/'dcc-build-manifest.json',g.MIB,MANIFEST_SHA),'actual independently reviewed build proof')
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
        g.need(len(z.infolist())==4 and set(z.namelist())==set(q['members']),'exact safe archive')
        for i in z.infolist():
            m=q['members'][i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=z.read(i);g.need(g.sha(b)==m['sha256'],'exact actual member digest')
            f=d/i.filename;f.write_bytes(b);f.chmod(0o500 if i.filename in ('dcc-off','dcc-on') else 0o400)
    g.need(validate_pair(d) is True,'actual reviewed pair')
    raw=g.canon(p)+b'\n';g.write_new(w/'dcc-provider.json',raw)
    print(g.sha(raw))
if __name__=='__main__':main()
