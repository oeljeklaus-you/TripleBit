"""Actual provider and safe build-only artifact admission, not native execution."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
SOURCE='1b772639d791ba72836d48390a25620ccc15bcda'
SOURCE_TREE='2b5cf4ce876fe9d52b5717c92473f02557c977fe'
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
ORIGINAL_BUILD='1d33a55803bc9001b9736ddf5424e2a41b096ce7'
ORIGINAL_BUILD_TREE='d614f9fc18b9a586a082d3280bbbfcdd53b2194d'
BUILD='18bb97c67b7e0d3281b547f388580fe544a94796'
BUILD_TREE='39b3b942c50e86e99858389491130c30f96c67c7'
SOURCE_BRANCH='validation/domain-chunk-linux-first-20261230'
BUILD_BRANCH='validation/domain-chunk-buffered-timing-build-20261230'
ORDINARY=52668976839
CORRECT=52668976871
COMPILE=52674439062
ARTIFACT=18208044254
PINS_SHA='385180562a4411dabb1696368464b1123c319bb7dff8ec46bfc2454f12590ad9'
MANIFEST_SHA='54f886dec6eaec7f168e7f19f7ba3954b08c05135fe37c201b67c8b52ae48fb7'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():
    return g.unique_json(g.read_regular(CODE/'dcc-build-pins.json',g.MIB,PINS_SHA))
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'ordinary','correct','build','source-commit','original-build-commit','build-commit','build-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected,skipped):
        row=p[k];r=row['run'];jobs=row['jobs']
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','actual complete exact first attempt')
        by={x['name']:x for x in jobs['jobs']}
        g.need(jobs['total_count']==len(jobs['jobs'])==len(expected)+len(skipped) and set(by)==set(expected)|set(skipped),'exact job names')
        for n,j in by.items():
            good=n in expected
            g.need(j['id']==(expected[n] if good else skipped[n]) and j['run_id']==rid and j['run_attempt']==1 and j['head_sha']==head and j['status']=='completed' and j['conclusion']==('success' if good else 'skipped'),'all required provider job results')
        return by
    run('ordinary',ORDINARY,SOURCE,SOURCE_BRANCH,{'build (ubuntu-latest)':162995326890,'build (macos-latest)':162995326827,'sanitizer':162995326560,'container':162995326865},{'release-artifacts':162995329355,'publish-release':163008379723})
    c=run('correct',CORRECT,SOURCE,SOURCE_BRANCH,{'linux-first':162995326479},{})['linux-first']
    b=run('build',COMPILE,BUILD,BUILD_BRANCH,{'build-only':163013226923},{})['build-only']
    def step(j,n):
        hits=[s for s in j['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step')
        return hits[0]
    for n in ('Admit exact candidate source','Compile diagnostic OFF','Compile diagnostic ON','Independent exact correctness OFF','Independent exact correctness ON','Upload source and correctness receipt only'):step(c,n)
    step(b,'Check exact build-only script and compile no-hook pair (never run)');u=step(b,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,BASE),('original-build-commit',ORIGINAL_BUILD,ORIGINAL_BUILD_TREE,SOURCE),('build-commit',BUILD,BUILD_TREE,ORIGINAL_BUILD)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'actual exact source commit tree and sole parent')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole artifact')
    x=a['artifacts'][0];q=pins()
    g.need(x['id']==ARTIFACT and x['name']=='dcc-buffered-no-hook-build-only-'+BUILD and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==COMPILE and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual artifact and upload')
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
    for k in ('source-commit','original-build-commit','build-commit','build-artifacts'):p[k]=load(k)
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
