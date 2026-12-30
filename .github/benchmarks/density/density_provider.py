"""Host authenticated source/artifact admission and immutable readback. No native."""
import argparse,io,os,pathlib,stat,zipfile
import recovery_guard as g
import benign_probe as benign
import prior_kernel as prior
CODE=pathlib.Path(__file__).resolve(strict=True).parent
RUN=52800314195
JOB=163435816324
HEAD='1dfbe38138f57048a71b82499a21a41f2d9564bf'
TREE='e61581d2b697f6a8b3473bbb7047bd569e5157f3'
PARENT='c488ccf8c06819e51d739878225f368909c0ad56'
ART=18261297551
ZIP_SHA='5aa115f4288adfc168579628602b5533e2c6808d01662c57c080be954ecf832c'
ZIP_SIZE=1151780
MEMBERS={'density-correctness':{'sha256':'fcf51573637dc20d00635d226b1094153c5b4f036ed8411cd22985357f49adf7','size':2823056},'manifest.json':{'sha256':'07d7b55990170065b0f02d83c671fceee641a4421fb19a0658e73e774d8a65a6','size':45644},'parser-proof.json':{'sha256':'69e2c18f2fdab98c9dd25156e1e6068314130630b5222740af09820417f90961','size':1602},'SHA256SUMS':{'sha256':'1ec808aed7a2b346e0cce7353472630742bd6087bbb312c61dc6cc8b41867b5b','size':250}}
SOURCE_JOBS_SHA='8d410363e4c8a3861bfd0b2fe1d1aea7283e7ba1d7072f7f23bec4719fa10d69'
PROOF_SHA='0ac2df5843b87887a6a8963664bad67768614b2c3095a21eec92c7b4763506b9'
RUNS=(52688103636,52688103675,52688103733,RUN,52681428756)
def class_from_context(ci):
    raw=os.environ.get('DENSITY_CLASS')
    g.need(benign.valid_ci(ci) and ci['job']=='density' and type(raw) is str and raw in tuple(str(x) for x in range(8)),'exact matrix class and job')
    return int(raw)
def host_identity():
    # Only the authenticated artifact host phase, before Docker. This is
    # correlation metadata, never evidence of a confined runtime or approval.
    ci={'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'head_sha':os.environ.get('GITHUB_SHA'),'job':os.environ.get('GITHUB_JOB')}
    g.need(os.environ.get('GITHUB_ACTIONS')=='true' and benign.valid_ci(ci) and ci['job']=='density','exact host first-attempt CI identity')
    return ci
def class_id():
    # All product admission remains inside the original strict runtime check.
    return class_from_context(benign.ci_context())
def binary_pin(bundle,mode,plan):
    g.need(type(bundle) is int and 0<=bundle<8 and mode=='BASE' and plan['classes']==list(range(8)) and plan['mode']=='BASE' and plan['artifact_sha256']==ZIP_SHA,'fixed graph/base executable')
    return MEMBERS['density-correctness']
def check_archive(raw):
    g.need(len(raw)==ZIP_SIZE and g.sha(raw)==ZIP_SHA,'exact actual compile artifact')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(MEMBERS)==4 and set(z.namelist())==set(MEMBERS) and z.testzip() is None,'exact safe flat ZIP and CRC')
        data={}
        for i in z.infolist():
            m=MEMBERS[i.filename];g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.file_size==m['size'],'safe exact regular ZIP member')
            b=z.read(i);g.need(len(b)==m['size'] and g.sha(b)==m['sha256'],'exact member digest');data[i.filename]=b
    g.need(data['SHA256SUMS']==''.join(g.sha(data[n])+'  '+n+'\n' for n in sorted(set(MEMBERS)-{'SHA256SUMS'})).encode(),'exact canonical member checksums')
    m=g.unique_json(data['manifest.json']);p=g.unique_json(g.read_regular(CODE/'actual-build-proof.json',g.MIB,PROOF_SHA))
    g.need(m['head']==HEAD and m['tree']==TREE and m['parent']==PARENT and m['parent_tree']=='109d22dd74be764bb604a05f738b98ec49ecacb1' and m['actual_core_byte_identity'] is True and m['native_product_or_helper_executed'] is False and m['performance_or_resource_measured'] is False,'actual unchanged baseline compiled source')
    g.need(p['artifact_id']==ART and p['zip_sha256']==ZIP_SHA and p['artifact_manifest_sha256']==g.sha(data['manifest.json']) and p['helper_sha256']==g.sha(data['density-correctness']) and p['core_objects']==21 and p['configured_tus']==[27,28] and p['forbidden_direct_symbols']==[] and p['native_helper_executed'] is False and p['resource_measured'] is False and p['performance_measured'] is False,'independent actual raw proof')
    a,b=m['base'],m['with_helper'];g.need(a['core_objects']==b['core_objects'] and len(a['core_objects'])==21 and a['core_archive_sha256']==b['core_archive_sha256']==p['core_archive_sha256']=='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde','exact previously checked unchanged core archive and objects')
    g.need(data['density-correctness'][:6]==b'\x7fELF\x02\x01' and data['density-correctness'][18:20]==b'>\0','exact Linux x86-64 ELF')
    return data
def verify_packet(v,ci,cls):
    # Pure exact packet equality, not runtime admission. Callers supply either
    # authenticated host correlation or strict actual confined CI identity.
    pins=g.unique_json(g.read_regular(CODE/'source-jobs.json',g.MIB,SOURCE_JOBS_SHA))
    g.need(set(v)=={'kind','ci','class','runs','artifacts','commits'} and v['kind']=='density-authenticated-provider-v1' and benign.valid_ci(ci) and ci['job']=='density' and type(cls) is int and 0<=cls<8 and v['ci']==ci and type(v['class']) is int and v['class']==cls and v['runs']==pins and set(v['runs'])=={str(x) for x in RUNS},'actual fixed provider/CI class and exact prior jobs')
    commits=v['commits'];g.need(commits=={'base':{'head':PARENT,'tree':'109d22dd74be764bb604a05f738b98ec49ecacb1','parents':['0e58d233a9469933db5e0aff179f9ef7f19d9efb']},'build':{'head':HEAD,'tree':TREE,'parents':[PARENT]},'kernel':{'head':'5d3d3e7f4203b77970ab885345fab9d8764ec265','tree':'b7cbb21775b383e33b8b669407f86ec1c389033d','parents':['0e58d233a9469933db5e0aff179f9ef7f19d9efb']}},'exact source lineage')
    g.need(v['artifacts']=={'build':{'id':ART,'name':'density-correctness-build-only-'+HEAD,'size':ZIP_SIZE,'digest':'sha256:'+ZIP_SHA,'expires':'2026-12-31T17:17:08Z','expired':False,'run':RUN,'head':HEAD,'branch':'validation/density-correctness-build-only-20261231'},'kernel':{'id':18210983345,'name':'kernel-exit-stop-benign-qualification-5d3d3e7f4203b77970ab885345fab9d8764ec265-52681428756','size':9483,'digest':'sha256:772e0b2a19cf29ab38bb6107f3bc0a38a70d3f49f08601b1829014a1852a014a','expires':'2027-01-06T04:46:14Z','expired':False,'run':52681428756,'head':'5d3d3e7f4203b77970ab885345fab9d8764ec265','branch':'validation/kernel-exit-stop-benign-20261230'}},'exact live artifact metadata no substitute')
    return True
def verify_provider(v):
    # The sole runtime entry, independently rechecks unchanged actual UID/GID,
    # NoNewPrivs, capability absence, network namespace and first-attempt CI.
    ci=benign.ci_context()
    return verify_packet(v,ci,class_from_context(ci))
def validate_artifact(w,materialize=False):
    inp=w/'density-input';out=w/'density-artifacts'
    g.need(inp.resolve(strict=True)==inp and not inp.is_symlink() and {x.name for x in inp.iterdir()}=={'artifact.zip'},'exact immutable compile input')
    data=check_archive(g.read_regular(inp/'artifact.zip',16*g.MIB,ZIP_SHA))
    if materialize:
        g.need(not out.exists() and not out.is_symlink(),'fresh binary path')
        out.mkdir(mode=0o700)
        for n,b in data.items():g.write_new(out/n,b);(out/n).chmod(0o500 if n=='density-correctness' else 0o400)
    g.need(out.resolve(strict=True)==out and not out.is_symlink() and {x.name for x in out.iterdir()}==set(MEMBERS),'exact materialized artifact inventory')
    for n,p in MEMBERS.items():
        f=out/n;g.need(g.read_regular(f,8*g.MIB,p['sha256'])==data[n] and f.stat().st_mode&0o777==(0o500 if n=='density-correctness' else 0o400),'exact retained artifact')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace).resolve(strict=True);meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/n,8*g.MIB))
    ci=host_identity();cls=class_from_context(ci)
    out={'kind':'density-authenticated-provider-v1','ci':ci,'class':cls,'runs':{},'artifacts':{},'commits':{}}
    for run in RUNS:
        r=load(f'{run}-run.json');j=load(f'{run}-jobs.json')
        g.need(r['id']==run and j['total_count']==len(j['jobs']),'exact complete actual run/jobs')
        out['runs'][str(run)]={'runs':{'run':r['id'],'workflow':r['workflow_id'],'path':r['path'],'head':r['head_sha'],'branch':r['head_branch'],'event':r['event'],'attempt':r['run_attempt'],'status':r['status'],'conclusion':r['conclusion']},'jobs':[{'id':x['id'],'name':x['name'],'status':x['status'],'conclusion':x['conclusion'],'steps':[[s['name'],s['status'],s['conclusion'],s['number']] for s in x['steps']]} for x in j['jobs']]}
        g.need(all(x['run_id']==run and x['head_sha']==r['head_sha'] for x in j['jobs']),'exact provider job lineage')
    for k in ('base','build','kernel'):
        c=load(k+'-commit.json');out['commits'][k]={'head':c['sha'],'tree':c['tree']['sha'],'parents':[x['sha'] for x in c['parents']]}
    for k in ('build','kernel'):
        ar=load(k+'-artifacts.json');g.need(ar['total_count']==len(ar['artifacts'])==1,'exact sole prior artifact')
        x=ar['artifacts'][0];out['artifacts'][k]={'id':x['id'],'name':x['name'],'size':x['size_in_bytes'],'digest':x['digest'],'expires':x['expires_at'],'expired':x['expired'],'run':x['workflow_run']['id'],'head':x['workflow_run']['head_sha'],'branch':x['workflow_run']['head_branch']}
    g.need(verify_packet(out,ci,cls) is True and prior.verify_kernel_qualification(pathlib.Path(a.kernel_zip)) is True,'actual prior provider and kernel qualification')
    raw=g.read_regular(pathlib.Path(a.zip),16*g.MIB,ZIP_SHA);check_archive(raw)
    for n in ('density-provider','density-input'):
        p=w/n;g.need(not p.exists() and not p.is_symlink(),'fresh host artifact root');p.mkdir(mode=0o700)
    packet=g.canon(out)+b'\n';g.write_new(w/'density-provider/provider.json',packet)
    g.write_new(w/'density-provider/kernel-qualification.zip',g.read_regular(pathlib.Path(a.kernel_zip),g.MIB))
    g.write_new(w/'density-input/artifact.zip',raw);(w/'density-input/artifact.zip').chmod(0o400)
    print(g.sha(packet),flush=True)
if __name__=='__main__':main()
