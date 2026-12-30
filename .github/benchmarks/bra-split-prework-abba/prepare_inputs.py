"""Authenticated actual paired input staging; no native execution."""
import argparse,io,json,os,pathlib,stat,zipfile
import recovery_guard as g
import bra_bundle as b
import bra_source_ci as source
CODE=pathlib.Path(__file__).resolve().parent
PINS='39ac29e3f62b6412d9281eeecd938e8c7fc7b011038fd523e0decffa9ae0da70'
SUMMARY='6e7a07a1a951f934562a5dfefc751acd7b5c63bd62a35bfb0a31f7281ac73ad4'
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
    m=g.unique_json(g.read_regular(CODE/'source-review/BUILD-ASSEMBLY-MANIFEST.json',g.MIB,'f8c78e880394d5134eaacef904e8493aa5b2fdfaf3ae7c2f83af8553f0ccd77f'))
    g.need(len(leaves)==1495 and all(leaves[v['path']]==v['git_blob'] for v in m['files']) and all(leaves[f]==v for f,v in b.PRODUCT_BLOBS.items()),'fresh exact 6 candidate blobs and measured product sources')
    for n,s in b.SOURCE_PINS.items():
        g.read_regular(CODE/'source-review'/pathlib.Path(n).name,g.MIB,s)
    g.need(source.validate(lambda n,h:g.read_regular(CODE/n,g.MIB,h)) is True,'independent actual exact product source CI')
    # Fresh provider recheck semantic exact run/job identity/status/attempt. Do
    # not require byte-identical dynamic metadata from provider at a later time.
    for rid in source.RUNS:
        r=metadata(f'ci-{rid}-run.json');j=metadata(f'ci-{rid}-jobs.json')
        source_commit=metadata(f'ci-{rid}-commit.json');source_tree=metadata(f'ci-{rid}-tree.json')
        g.need(source_tree['sha']==source.RUNS[rid][4] and source_tree['truncated'] is False,'fresh exact qualification tree')
        leaves={v['path']:v for v in source_tree['tree'] if v['type']=='blob'}
        g.need(source.provider(int(rid),r,j,source_commit,leaves['src/query/algebra.cpp'],leaves.get('.github/workflows/bra-mac-compensation.yml')) is True,'fresh exact source qualification including original cancelled Mac and substitute success')
    raw={mode:g.read_regular(pathlib.Path(path),32*g.MIB,pins['artifacts'][mode]['zip_sha256']) for mode,path in (('off',a.zip_off),('on',a.zip_on))}
    evidence=b.verify_pair(raw,pins,summary)
    g.need(g.sha(g.canon(evidence))==pins['pair'],'exact canonical pair digest from authenticated original ZIPs, previously independently verified')
    out=w/'bra-artifacts';out.mkdir(mode=0o700)
    for mode,zraw in raw.items():
        d=out/mode;d.mkdir(mode=0o700)
        g.write_new(d/'artifact.zip',zraw)
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            g.need(set(z.namelist())=={'bra_counter','build-proof.json','SHA256SUMS'} and len(z.infolist())==3,'verified flat ZIP only')
            for i in z.infolist():
                g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1,'known verified regular member')
                g.write_new(d/i.filename,z.read(i))
        (d/'bra_counter').chmod(0o700)
        fd=os.open(d/'bra_counter',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            h,st=g.hash_fd(fd,16*g.MIB);a=pins['artifacts'][mode]
            g.need(h==a['binary_sha256'] and st.st_size==a['binary_size'] and g.elf_interp(fd).rstrip(b'\0')==b'/lib64/ld-linux-x86-64.so.2','exact staged ELF hash size/interpreter')
        finally:os.close(fd)
    print(g.canon({'kind':'bra-actual-runtime-input-verification-v1','source':pins['head'],'pair':pins['pair'],'run':pins['run'],'job':pins['job'],'artifact_ids':{k:v['id'] for k,v in pins['artifacts'].items()},'verified_source_ci':True,'native_execution':False}).decode())
if __name__=='__main__':main()
