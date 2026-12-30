"""Actual provider and exact safe build-only pair admission; no native execution."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
SOURCE='49b931925e517376abdf55c60721451a7c943749'
SOURCE_TREE='25ea40339047f125445fe3a0b95788c50a0d545b'
DCC_BASE='b1c21814df7dab46d2af89d500a443af103105c1'
DCC_BASE_TREE='c371306faa143e1dcc27943a094f7004adb3a9cc'
B1_BASE='c488ccf8c06819e51d739878225f368909c0ad56'
DCC_DIAG='972ea5f5e7e3f65bd09b6895b77c28f9b7db85cc'
DCC_DIAG_TREE='1291f93ca2d9277a928408c483c2b0ee4ae93f55'
FULL='678652ef8b2a9ff91dc4fcd216204bd4602c3d41'
FULL_TREE='bb58063608a2ff727e232349d6452b99934765ac'
COMPENSATION='cc34dd82b241fd1481a0781b3353576dffd1ddf0'
COMPENSATION_TREE='13befda089e107404081dbd92f70f73e050ba146'
COMPENSATION_RUN=52708478679
COMPENSATION_JOB=163124591195
COMPENSATION_WORKFLOW=474061691
COMPENSATION_BRANCH='validation/dcc-inline64-mac-off-default-compensation-20261230'
BUILD='de543e51e3d93234d3ede2a10729205ed2a2a2fc'
BUILD_TREE='1df0057388b43e2aca94d58bfbf086c3a2d22a06'
SOURCE_BRANCH='validation/dcc-inline64-linux-first-20261230'
BUILD_BRANCH='validation/dcc-inline64-timing-build-20261230'
ORDINARY=52689135726
DCC_CORRECT=52689858420
FOCUSED=52695953327
FULL_CORRECT=52697653154
COMPILE=52697681339
ARTIFACT=18218393061
PINS_SHA='429a90bfc1e8fc31d7e3164a15045326a9a814c4bcb4cac5af61c7d0c3346ac2'
MANIFEST_SHA='10d920ac8c34861d914636de181ead1a64f2d0913a2cc44455eab93a89012a78'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():
    return g.unique_json(g.read_regular(CODE/'dcc-build-pins.json',g.MIB,PINS_SHA))
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'ordinary','dcc-correct','focused','full','compensation','build','base-commit','dcc-diagnostic-commit','source-commit','full-commit','compensation-commit','build-commit','build-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected,skipped,cancelled=None):
        cancelled={} if cancelled is None else cancelled
        g.need(not (set(expected)&set(cancelled) or set(skipped)&set(cancelled) or set(expected)&set(skipped)),'disjoint exact job outcomes')
        row=p[k];r=row['run'];jobs=row['jobs']
        wf={'ordinary':(435844491,'.github/workflows/ci.yml'),'dcc-correct':(473944341,'.github/workflows/dcc-only-current-b1-diagnostics.yml'),'focused':(473981567,'.github/workflows/dcc-inline64-qualification.yml'),'full':(473991783,'.github/workflows/dcc-inline64-full-nohook.yml'),'compensation':(COMPENSATION_WORKFLOW,'.github/workflows/dcc-inline64-mac-off-default-compensation.yml'),'build':(473991920,'.github/workflows/dcc-inline64-timing-build.yml')}[k]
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
    focused=run('focused',FOCUSED,SOURCE,SOURCE_BRANCH,{"focused (on, off)":163083671228,"focused (on, on)":163083671569,"focused (off, off)":163083671571},{})
    full=run('full',FULL_CORRECT,FULL,'validation/dcc-inline64-full-nohook-20261230',{"full (ubuntu-latest, on, default)":163089209713,"full (macos-latest, off, max)":163089209977,"full (ubuntu-latest, off, max)":163089209994,"full (macos-latest, on, default)":163089210018,"full (ubuntu-latest, off, default)":163089210042,"full (ubuntu-latest, on, max)":163089210063,"full (macos-latest, on, max)":163089210130},{},{'full (macos-latest, off, default)':163089209942})
    comp=run('compensation',COMPENSATION_RUN,COMPENSATION,COMPENSATION_BRANCH,{'mac-off-default':COMPENSATION_JOB},{})['mac-off-default']
    b=run('build',COMPILE,BUILD,BUILD_BRANCH,{'pair':163089298417},{})['pair']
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
        for n in ('Admit exact held DCC source and Inline64 diff','Compile uniform DCC baseline and Inline64 flag','Exact untimed DCC and buffer work qualification','Preserve exact untimed receipts'):step(j,n)
    for name,j in full.items():
        if name=='full (macos-latest, off, default)':continue
        for n in ('Admit exact held DCC Inline64 qualified source','Build exact default/max optional stack, no-hook Inline64 variant','Run full no-hook CTest with exact required optional regressions'):step(j,n)
    for n in ('Admit exact held DCC Inline64 qualified source','Build exact default/max optional stack, no-hook Inline64 variant','Run full no-hook CTest with exact required optional regressions'):step(comp,n)
    g.need([x['name'] for x in b['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Prove exact DCC baseline vs Inline64 pair and compile without executing helper','Upload exact paired executables and build-only proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'] and all(x['status']=='completed' and x['conclusion']=='success' for x in b['steps']),'exact build-only step inventory and all success')
    step(b,'Prove exact DCC baseline vs Inline64 pair and compile without executing helper');u=step(b,'Upload exact paired executables and build-only proof')
    for k,head,tree,parent in [('base-commit',DCC_BASE,DCC_BASE_TREE,B1_BASE),('dcc-diagnostic-commit',DCC_DIAG,DCC_DIAG_TREE,DCC_BASE),('source-commit',SOURCE,SOURCE_TREE,DCC_BASE),('full-commit',FULL,FULL_TREE,SOURCE),('compensation-commit',COMPENSATION,COMPENSATION_TREE,FULL),('build-commit',BUILD,BUILD_TREE,SOURCE)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'actual exact source commit tree and sole parent')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole artifact')
    x=a['artifacts'][0];q=pins()
    g.need(x['id']==ARTIFACT and x['name']=='dcc-inline64-buffered-pair-'+BUILD and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==COMPILE and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual artifact and upload')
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
            g.need(st.st_mode&0o777==(0o500 if i.filename in ('inline64-off','inline64-on') else 0o400),'exact file modes')
    m=g.read_regular(d/'manifest.json',g.MIB,MANIFEST_SHA)
    g.need(m==g.read_regular(CODE/'dcc-build-manifest.json',g.MIB,MANIFEST_SHA),'actual independently reviewed build proof')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('ordinary','dcc-correct','focused','full','compensation','build')}
    for k in ('base-commit','dcc-diagnostic-commit','source-commit','full-commit','compensation-commit','build-commit','build-artifacts'):p[k]=load(k)
    g.need(verify_provider(p) is True,'actual green source qualification and build provider')
    q=pins();raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact archive size')
    d=w/'dcc-artifacts';d.mkdir(mode=0o700)
    (d/'artifact.zip').write_bytes(raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==4 and set(z.namelist())==set(q['members']),'exact safe archive')
        for i in z.infolist():
            m=q['members'][i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=z.read(i);g.need(g.sha(b)==m['sha256'],'exact actual member digest')
            f=d/i.filename;f.write_bytes(b);f.chmod(0o500 if i.filename in ('inline64-off','inline64-on') else 0o400)
    g.need(validate_pair(d) is True,'actual reviewed pair')
    raw=g.canon(p)+b'\n';g.write_new(w/'dcc-provider.json',raw)
    print(g.sha(raw))
if __name__=='__main__':main()
