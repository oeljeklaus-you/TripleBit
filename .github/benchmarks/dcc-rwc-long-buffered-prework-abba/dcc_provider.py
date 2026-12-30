"""Actual provider and exact safe build-only pair admission; no native execution."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
SOURCE='aaec1ddbdfbbd976b852dbd34bd2728e3d2923ff'
SOURCE_TREE='aa7898c4607d6c49b89fc268bac9e40a75c60b88'
DCC_BASE='b1c21814df7dab46d2af89d500a443af103105c1'
DCC_BASE_TREE='c371306faa143e1dcc27943a094f7004adb3a9cc'
B1_BASE='c488ccf8c06819e51d739878225f368909c0ad56'
DCC_DIAG='972ea5f5e7e3f65bd09b6895b77c28f9b7db85cc'
DCC_DIAG_TREE='1291f93ca2d9277a928408c483c2b0ee4ae93f55'
FULL='5dbdee09aa4b6a6e41290214a4c156887b599fd1'
FULL_TREE='9e6840c0ae62a3d95ebe767f9c198f6bc61499e7'
COMPENSATION='c8e0dc490e36f5895c804971370faccc1052e245'
COMPENSATION_TREE='b811d32a48dcc8269384266d4816d0d59e5d0737'
COMPENSATION_RUN=52731949181
COMPENSATION_WORKFLOW=474206828
COMPENSATION_BRANCH='validation/dcc-residual-witness-mac-max-comp-20261230'
SHORT_BUILD='ee0786aada219ddec386cad622f2e52c4dc1357d'
SHORT_BUILD_TREE='bd0627e05a2794b517c91d5ce85ff1ebec70a603'
SHORT_COMPILE=52736506601
SHORT_BUILD_BRANCH='validation/dcc-rwc-timing-build-20261230'
BUILD='d40012995cf9696303c62bbd2aa7bd2090996192'
BUILD_TREE='670be1c5dfca5d4df25e293c8e0643f5cbe02034'
SOURCE_BRANCH='validation/dcc-residual-witness-linux-first-20261230'
BUILD_BRANCH='validation/dcc-rwc-long-timing-build-20261230'
ORDINARY=52689135726
DCC_CORRECT=52689858420
FOCUSED=52718729618
FULL_CORRECT=52721398522
COMPILE=52742482533
ARTIFACT=18238280176
PINS_SHA='0514d87c385b5491727b1f82693d59c0ba047f758b4ae1c8a31c41096d3173bf'
MANIFEST_SHA='a436f18669fcf68ec1bce2b55e4fa5c87b88c370f8be196cb694deeeef766531'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():
    return g.unique_json(g.read_regular(CODE/'dcc-build-pins.json',g.MIB,PINS_SHA))
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'ordinary','dcc-correct','focused','full','compensation','short-build','build','base-commit','dcc-diagnostic-commit','source-commit','full-commit','compensation-commit','short-build-commit','build-commit','build-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected,skipped,cancelled=None):
        cancelled={} if cancelled is None else cancelled
        g.need(not (set(expected)&set(cancelled) or set(skipped)&set(cancelled) or set(expected)&set(skipped)),'disjoint exact job outcomes')
        row=p[k];r=row['run'];jobs=row['jobs']
        wf={'ordinary':(435844491,'.github/workflows/ci.yml'),'dcc-correct':(473944341,'.github/workflows/dcc-only-current-b1-diagnostics.yml'),'focused':(474125493,'.github/workflows/dcc-residual-witness-qualification.yml'),'full':(474143581,'.github/workflows/dcc-residual-witness-full-nohook.yml'),'compensation':(COMPENSATION_WORKFLOW,'.github/workflows/dcc-residual-witness-mac-max-comp.yml'),'short-build':(474237100,'.github/workflows/dcc-rwc-timing-build.yml'),'build':(474237100,'.github/workflows/dcc-rwc-timing-build.yml')}[k]
        g.need(r['workflow_id']==wf[0] and r['path']==wf[1] and r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']==('failure' if cancelled else 'success'),'actual complete exact first attempt including original failure')
        by={x['name']:x for x in jobs['jobs']}
        g.need(jobs['total_count']==len(jobs['jobs'])==len(by)==len(expected)+len(skipped)+len(cancelled) and set(by)==set(expected)|set(skipped)|set(cancelled),'exact job names')
        for n,j in by.items():
            good=n in expected
            missing=n in cancelled
            g.need(j['id']==(expected[n] if good else cancelled[n] if missing else skipped[n]) and j['run_id']==rid and j['run_attempt']==1 and j['head_sha']==head and j['status']=='completed' and j['conclusion']==('success' if good else 'cancelled' if missing else 'skipped'),'all required provider job results')
            if missing:g.need(j.get('steps') in (None,[]),'original cancelled job had no native step evidence')
        return by
    ordinary=run('ordinary',ORDINARY,DCC_BASE,'validation/dcc-only-current-b1-main-20261230',{'build (ubuntu-latest)':163061420415,'build (macos-latest)':163061420472,'sanitizer':163061420090,'container':163061420599},{'release-artifacts':163061422180,'publish-release':163073171546})
    original=run('dcc-correct',DCC_CORRECT,DCC_DIAG,'validation/dcc-only-current-b1-diagnostics-20261230',{'full-maximum (ubuntu-latest, off)':163063777407,'full-maximum (macos-latest, on)':163063777657,'focused (max, on, off)':163063777678,'focused (endpoint, on, off)':163063777684,'focused (b1, on, off)':163063777713,'focused (frozen, off, off)':163063777730,'full-maximum (ubuntu-latest, on)':163063777734,'focused (frozen, on, off)':163063777745,'full-maximum (macos-latest, off)':163063777769,'focused (default, on, off)':163063777802,'focused (default, off, off)':163063777838,'focused (max, off, on)':163063777886,'focused (endpoint, off, off)':163063777911,'focused (max, off, off)':163063777920,'focused (max, on, on)':163063778010,'focused (b1, off, off)':163063778018},{})
    focused=run('focused',FOCUSED,SOURCE,SOURCE_BRANCH,{"focused (on, on, on)":163158828128,"focused (on, on, off)":163158828524,"focused (off, on, off)":163158828657,"focused (on, off, off)":163158828730},{})
    full=run('full',FULL_CORRECT,FULL,'validation/dcc-residual-witness-full-nohook-20261230',{"full (ubuntu-latest, on, max)":163167842457,"full (ubuntu-latest, on, default)":163167842934,"full (ubuntu-latest, off, default)":163167842948,"full (ubuntu-latest, off, max)":163167842999,"full (macos-latest, off, default)":163167843247,"full (macos-latest, on, default)":163167842909},{},{"full (macos-latest, on, max)":163167843015,"full (macos-latest, off, max)":163167843077})
    comp=run('compensation',COMPENSATION_RUN,COMPENSATION,COMPENSATION_BRANCH,{"full (macos-latest, on, max)":163203417491,"full (macos-latest, off, max)":163203418248},{})
    short=run('short-build',SHORT_COMPILE,SHORT_BUILD,SHORT_BUILD_BRANCH,{'pair':163218857938},{})['pair']
    b=run('build',COMPILE,BUILD,BUILD_BRANCH,{'pair':163238911324},{})['pair']
    def step(j,n):
        hits=[s for s in j['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step')
        return hits[0]
    for name in ('build (ubuntu-latest)','build (macos-latest)'):step(ordinary[name],'Run ctest --test-dir build --output-on-failure')
    step(ordinary['sanitizer'],'Run make test CXX=clang++ CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"')
    for name,j in original.items():
        step(j,'Admit exact clean DCC-only current-main source')
        if name.startswith('focused ('):
            for n in ('Build exact uniform DCC and optional-stack diagnostics','Run exact five DCC and generation regressions'):step(j,n)
        else:
            for n in ('Build maximum optional stack, exact default/no-hook DCC variant','Run full CTest with exact required optional regressions'):step(j,n)
    for j in focused.values():
        for n in ('Admit exact held DCC source and residual witness diff','Compile exact uniform DCC residual diagnostics','Exact untimed residual witness and bag correctness','Preserve exact untimed receipts'):step(j,n)
    for name,j in full.items():
        if name in ('full (macos-latest, on, max)','full (macos-latest, off, max)'):continue
        for n in ('Admit exact held DCC Residual Witness qualified source','Build exact default/max optional stack, no-hook Residual Witness variant','Run full no-hook CTest with exact required optional regressions'):step(j,n)
    for j in comp.values():
        for n in ('Admit exact held DCC Residual Witness qualified source','Build exact default/max optional stack, no-hook Residual Witness variant','Run full no-hook CTest with exact required optional regressions'):step(j,n)
    for j in (short,b):
        g.need([x['name'] for x in j['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Prove exact DCC baseline vs RWC pair and compile without executing helper','Upload exact paired executables and build-only proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'] and all(x['status']=='completed' and x['conclusion']=='success' for x in j['steps']),'exact build-only step inventory and all success')
    step(short,'Prove exact DCC baseline vs RWC pair and compile without executing helper');step(short,'Upload exact paired executables and build-only proof')
    step(b,'Prove exact DCC baseline vs RWC pair and compile without executing helper');u=step(b,'Upload exact paired executables and build-only proof')
    for k,head,tree,parent in [('base-commit',DCC_BASE,DCC_BASE_TREE,B1_BASE),('dcc-diagnostic-commit',DCC_DIAG,DCC_DIAG_TREE,DCC_BASE),('source-commit',SOURCE,SOURCE_TREE,DCC_BASE),('full-commit',FULL,FULL_TREE,SOURCE),('compensation-commit',COMPENSATION,COMPENSATION_TREE,FULL),('short-build-commit',SHORT_BUILD,SHORT_BUILD_TREE,SOURCE),('build-commit',BUILD,BUILD_TREE,SHORT_BUILD)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'actual exact source commit tree and sole parent')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole artifact')
    x=a['artifacts'][0];q=pins()
    g.need(x['id']==ARTIFACT and x['name']=='dcc-rwc-long-buffered-pair-'+BUILD and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==COMPILE and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual artifact and upload')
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
            g.need(st.st_mode&0o777==(0o500 if i.filename in ('rwc-off','rwc-on') else 0o400),'exact file modes')
    m=g.read_regular(d/'manifest.json',g.MIB,MANIFEST_SHA)
    g.need(m==g.read_regular(CODE/'dcc-build-manifest.json',g.MIB,MANIFEST_SHA),'actual independently reviewed build proof')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('ordinary','dcc-correct','focused','full','compensation','short-build','build')}
    for k in ('base-commit','dcc-diagnostic-commit','source-commit','full-commit','compensation-commit','short-build-commit','build-commit','build-artifacts'):p[k]=load(k)
    g.need(verify_provider(p) is True,'actual green source qualification and build provider')
    q=pins();raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact archive size')
    d=w/'dcc-artifacts';d.mkdir(mode=0o700)
    (d/'artifact.zip').write_bytes(raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==4 and set(z.namelist())==set(q['members']),'exact safe archive')
        for i in z.infolist():
            m=q['members'][i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=z.read(i);g.need(g.sha(b)==m['sha256'],'exact actual member digest')
            f=d/i.filename;f.write_bytes(b);f.chmod(0o500 if i.filename in ('rwc-off','rwc-on') else 0o400)
    g.need(validate_pair(d) is True,'actual reviewed pair')
    raw=g.canon(p)+b'\n';g.write_new(w/'dcc-provider.json',raw)
    print(g.sha(raw))
if __name__=='__main__':main()
