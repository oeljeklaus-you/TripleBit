"""Authenticated actual paired input staging; no native execution."""
import argparse,io,json,os,pathlib,stat,zipfile
import recovery_guard as g
import rasp_bundle as b
import rasp_source_ci as source
CODE=pathlib.Path(__file__).resolve().parent
PINS='fec2c06c4c703df65172c227d67b49d1270fa78c91f07fa825a19d6bc0fb322e'
SUMMARY='5ce505af89db065e3945eb1b533131f628308202c781c880df0f2dd2b322bae9'
EVIDENCE='3c28dd0de6bd245088b6046d602a267fc39d1a220a9c765fd9a781bc85c5b802'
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
    m=g.unique_json(g.read_regular(CODE/'source-review/BUILD-ASSEMBLY-MANIFEST.json',g.MIB,'fe10aad5e2f7f7146e3b21a28993a452078e6a378e44267f579e5ef14c1fa174'))
    g.need(len(leaves)==1495 and all(leaves[v['path']]==v['git_blob'] for v in m['files']) and all(leaves[f]==v for f,v in b.PRODUCT_BLOBS.items()),'fresh exact 6 candidate blobs and measured product sources')
    for n,s in b.SOURCE_PINS.items():
        g.read_regular(CODE/'source-review'/pathlib.Path(n).name,g.MIB,s)
    g.need(source.validate(lambda n,h:g.read_regular(CODE/n,g.MIB,h)) is True,'independent actual exact product source CI')
    # Fresh provider recheck semantic exact run/job identity/status/attempt. Do
    # not require byte-identical dynamic metadata from provider at a later time.
    for rid,(branch,head,attempt,_,expected) in source.RUNS.items():
        r=metadata(f'ci-{rid}-run.json');j=metadata(f'ci-{rid}-jobs.json')
        source_commit=metadata(f'ci-{rid}-commit.json');source_tree=metadata(f'ci-{rid}-tree.json')
        source_leaves={v['path']:v['sha'] for v in source_tree['tree'] if v['type']=='blob'}
        g.need(source_commit['sha']==head and source_commit['tree']['sha']==source.TREES[rid] and [p['sha'] for p in source_commit['parents']]==[b.BASE] and source_tree['sha']==source.TREES[rid] and source_tree['truncated'] is False and source_leaves['src/storage/scan.cpp']==source.SCAN,'fresh exact source qualification commit/tree/product blob')
        g.need(r['id']==rid and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==attempt and r['status']=='completed' and r['conclusion']=='success','fresh exact qualified product run')
        rows={x['name']:x for x in j['jobs']};g.need(j['total_count']==len(rows)==len(j['jobs'])==len(expected) and set(rows)==set(expected),'fresh exact required job inventory')
        for k,(id,conclusion) in expected.items():
            x=rows[k];g.need(x['id']==id and x['run_id']==rid and x['head_sha']==head and x['run_attempt']==attempt and x['status']=='completed' and x['conclusion']==conclusion,'fresh exact source job proof')
    raw={mode:g.read_regular(pathlib.Path(path),32*g.MIB,pins['artifacts'][mode]['zip_sha256']) for mode,path in (('off',a.zip_off),('on',a.zip_on))}
    evidence=b.verify_pair(raw,pins,summary)
    g.need(evidence==g.unique_json(g.read_regular(CODE/'verified-pair-evidence.json',g.MIB,EVIDENCE)),'exact previously independently verified pair')
    out=w/'rasp-long-artifacts';out.mkdir(mode=0o700)
    for mode,zraw in raw.items():
        d=out/mode;d.mkdir(mode=0o700)
        g.write_new(d/'artifact.zip',zraw)
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            g.need(set(z.namelist())=={'rasp_long_reader','build-proof.json','SHA256SUMS'} and len(z.infolist())==3,'verified flat ZIP only')
            for i in z.infolist():
                g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1,'known verified regular member')
                g.write_new(d/i.filename,z.read(i))
        (d/'rasp_long_reader').chmod(0o700)
        fd=os.open(d/'rasp_long_reader',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            h,st=g.hash_fd(fd,16*g.MIB);a=pins['artifacts'][mode]
            g.need(h==a['binary_sha256'] and st.st_size==a['binary_size'] and g.elf_interp(fd).rstrip(b'\0')==b'/lib64/ld-linux-x86-64.so.2','exact staged ELF hash size/interpreter')
        finally:os.close(fd)
    print(g.canon({'kind':'rasp-long-actual-runtime-input-verification-v1','source':pins['head'],'pair':pins['pair'],'run':pins['run'],'job':pins['job'],'artifact_ids':{k:v['id'] for k,v in pins['artifacts'].items()},'verified_source_ci':True,'native_execution':False}).decode())
if __name__=='__main__':main()
