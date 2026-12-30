"""Authenticated actual paired input staging; no native execution."""
import argparse,io,json,os,pathlib,stat,zipfile
import recovery_guard as g
import p1_n1_bundle as b
import p1_n1_source_ci as source
CODE=pathlib.Path(__file__).resolve().parent
PINS='2f05c327f603ccefb0e91187c5734cb1cab58a459ce7bc790589d914e34e054c'
SUMMARY='de12550511ca9a3d7d9eea16f031a62c1a984037dc8eaf6a33628e03ca18d8a4'
EVIDENCE='c7fd6ca199048ba5a0e43de1917f8b30135cf67a5c7adcad561628a1b4c7cdd4'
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
    m=g.unique_json(g.read_regular(CODE/'source-review/BUILD-ASSEMBLY-MANIFEST.json',g.MIB,'f36e1bb6558fca577787b6f6af3a5a82c82d85264d2f4f3bc19749f7fa739558'))
    g.need(len(leaves)==1495 and all(leaves[f]==v['git_blob'] for f,v in m['files'].items()) and all(leaves[f]==v for f,v in b.PRODUCT_BLOBS.items()),'fresh exact 5 candidate blobs and measured product sources')
    for n,s in b.SOURCE_PINS.items():
        g.read_regular(CODE/'source-review'/pathlib.Path(n).name,g.MIB,s)
    g.need(source.validate(lambda n,h:g.read_regular(CODE/n,g.MIB,h)) is True,'independent actual exact product source CI')
    # Fresh provider recheck semantic exact run/job identity/status/attempt. Do
    # not require byte-identical dynamic metadata from provider at a later time.
    for rid,(branch,attempt,_,expected) in source.RUNS.items():
        r=metadata(f'ci-{rid}-run.json');j=metadata(f'ci-{rid}-jobs.json')
        g.need(r['id']==rid and r['head_sha']==b.BASE and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==attempt and r['status']=='completed' and r['conclusion']=='success','fresh exact qualified product run')
        rows={x['name']:x for x in j['jobs']};g.need(j['total_count']==len(rows)==len(j['jobs'])==len(expected) and set(rows)==set(expected),'fresh exact required job inventory')
        for k,(id,conclusion) in expected.items():
            x=rows[k];g.need(x['id']==id and x['run_id']==rid and x['head_sha']==b.BASE and x['run_attempt']==attempt and x['status']=='completed' and x['conclusion']==conclusion,'fresh exact source job proof')
    raw={mode:g.read_regular(pathlib.Path(path),32*g.MIB,pins['artifacts'][mode]['zip_sha256']) for mode,path in (('off',a.zip_off),('on',a.zip_on))}
    evidence=b.verify_pair(raw,pins,summary)
    g.need(evidence==g.unique_json(g.read_regular(CODE/'verified-pair-evidence.json',g.MIB,EVIDENCE)),'exact previously independently verified pair')
    out=w/'p1-n1-artifacts';out.mkdir(mode=0o700)
    for mode,zraw in raw.items():
        d=out/mode;d.mkdir(mode=0o700)
        g.write_new(d/'artifact.zip',zraw)
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            g.need(set(z.namelist())=={'p1_n1','build-proof.json','SHA256SUMS'} and len(z.infolist())==3,'verified flat ZIP only')
            for i in z.infolist():
                g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1,'known verified regular member')
                g.write_new(d/i.filename,z.read(i))
        (d/'p1_n1').chmod(0o700)
        fd=os.open(d/'p1_n1',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            h,st=g.hash_fd(fd,16*g.MIB);a=pins['artifacts'][mode]
            g.need(h==a['binary_sha256'] and st.st_size==a['binary_size'] and g.elf_interp(fd).rstrip(b'\0')==b'/lib64/ld-linux-x86-64.so.2','exact staged ELF hash size/interpreter')
        finally:os.close(fd)
    print(g.canon({'kind':'p1-n1-actual-runtime-input-verification-v1','source':pins['head'],'pair':pins['pair'],'run':pins['run'],'job':pins['job'],'artifact_ids':{k:v['id'] for k,v in pins['artifacts'].items()},'verified_source_ci':True,'native_execution':False}).decode())
if __name__=='__main__':main()
