"""Authenticated actual paired input staging; no native execution."""
import argparse,io,json,os,pathlib,stat,zipfile
import recovery_guard as g
import pfr_bundle as b
import pfr_source_ci as source
CODE=pathlib.Path(__file__).resolve().parent
PINS='3e0c60b2aef07a1160b8a34af9d27967171f803135719bef17742b60dcee56b7'
SUMMARY='de3b9be2dbfb9239f4104d47209f76ccdb9103dbe0fcb1f77944e02596636701'
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--metadata',required=True);p.add_argument('--zip-off',required=True);p.add_argument('--zip-on',required=True);a=p.parse_args()
    w=pathlib.Path(a.workspace).resolve(strict=True);md=pathlib.Path(a.metadata).resolve(strict=True)
    g.need(w.is_dir() and not w.is_symlink() and not list(w.iterdir()),'fresh dedicated pair workspace')
    pins=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS))
    summary=g.unique_json(g.read_regular(CODE/'actual-compiler-summary.json',g.MIB,SUMMARY))
    def metadata(n):return g.unique_json(g.read_regular(md/n,8*g.MIB))
    run,jobs,artifacts,commit=(metadata(n) for n in ('run.json','jobs.json','artifacts.json','commit.json'))
    g.need(b.exact_provider(run,jobs,artifacts,pins) is True and commit['sha']==pins['head'] and commit['tree']['sha']==b.CANDIDATE_TREE and [j['sha'] for j in commit['parents']]==[b.BASE],'fresh actual exact compiled provider + sole main parent')
    tree=metadata('tree.json');g.need(tree['sha']==b.CANDIDATE_TREE and tree['truncated'] is False,'exact tree provider')
    leaves={e['path']:e['sha'] for e in tree['tree'] if e['type']=='blob'}
    m=g.unique_json(g.read_regular(CODE/'source-review/BUILD-ASSEMBLY-MANIFEST.json',g.MIB,'88ad60ac876e2339b3d0c1d9a8b1f5f5b9edde740a170906e1dcf44d53b0b048'))
    g.need(len(leaves)==1495 and all(leaves[v['path']]==v['git_blob'] for v in m['files']) and all(leaves[f]==v for f,v in b.PRODUCT_BLOBS.items()),'fresh exact 9 candidate blobs and measured product sources')
    for n,s in b.SOURCE_PINS.items():
        g.read_regular(CODE/'source-review'/pathlib.Path(n).name,g.MIB,s)
    correction=g.unique_json(g.read_regular(CODE/'source-review/VALIDATOR-CORRECTION-MANIFEST.json',g.MIB,'d3bd2cae36ca42f04fc5375ef02252bcf25749a3a01d34e5472981ffcab5b6da'))
    g.need(correction['corrected_receipt_sha256']==b.fixture()['prior_hold']['validator_corrected_receipt_sha256'] and correction['original_runtime_run']==52733814330,'exact narrow original validator correction')
    g.read_regular(CODE/'source-review/validator-correction.patch',g.MIB,correction['patch_sha256'])
    prior=g.unique_json(g.read_regular(CODE/'prior-hold-summary.json',g.MIB,'4eadaad6981d789295167a48070f767ed306f8027297535259257e7d08b117b4'))
    g.need(prior['run']==52733814330 and prior['no_retroactive_completion_or_ratios'] is True and prior['groups']['3']['completed_arms']==prior['groups']['4']['completed_arms']==0,'original actual HOLD retained')
    g.need(source.validate(lambda n,h:g.read_regular(CODE/n,g.MIB,h)) is True,'independent actual exact product source CI')
    # Fresh provider recheck semantic exact run/job identity/status/attempt. Do
    # not require byte-identical dynamic metadata from provider at a later time.
    saved=g.unique_json(g.read_regular(CODE/'pfr-source-runs.json',g.MIB,source.RUNS_SHA))
    for rid in source.RUNS:
        r=metadata(f'ci-{rid}-run.json');j=metadata(f'ci-{rid}-jobs.json')
        source_commit=metadata(f'ci-{rid}-commit.json');source_tree=metadata(f'ci-{rid}-tree.json')
        g.need(source.provider(int(rid),r,j,source_commit,source_tree,saved[rid]) is True,'fresh exact source qualification including original cancelled Mac and substitute success')
    raw={mode:g.read_regular(pathlib.Path(path),32*g.MIB,pins['artifacts'][mode]['zip_sha256']) for mode,path in (('off',a.zip_off),('on',a.zip_on))}
    evidence=b.verify_pair(raw,pins,summary)
    g.need(g.sha(g.canon(evidence))==pins['pair'],'exact canonical pair digest from authenticated original ZIPs, previously independently verified')
    out=w/'pfr-artifacts';out.mkdir(mode=0o700)
    for mode,zraw in raw.items():
        d=out/mode;d.mkdir(mode=0o700)
        g.write_new(d/'artifact.zip',zraw)
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            g.need(set(z.namelist())=={'pfr_counter','build-proof.json','SHA256SUMS'} and len(z.infolist())==3,'verified flat ZIP only')
            for i in z.infolist():
                g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1,'known verified regular member')
                g.write_new(d/i.filename,z.read(i))
        (d/'pfr_counter').chmod(0o700)
        fd=os.open(d/'pfr_counter',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            h,st=g.hash_fd(fd,16*g.MIB);a=pins['artifacts'][mode]
            g.need(h==a['binary_sha256'] and st.st_size==a['binary_size'] and g.elf_interp(fd).rstrip(b'\0')==b'/lib64/ld-linux-x86-64.so.2','exact staged ELF hash size/interpreter')
        finally:os.close(fd)
    print(g.canon({'kind':'pfr-actual-runtime-input-verification-v1','source':pins['head'],'pair':pins['pair'],'run':pins['run'],'job':pins['job'],'artifact_ids':{k:v['id'] for k,v in pins['artifacts'].items()},'verified_source_ci':True,'native_execution':False}).decode())
if __name__=='__main__':main()
