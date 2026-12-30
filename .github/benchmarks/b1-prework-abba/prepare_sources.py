"""Materialize exact host-authenticated provider proof and safe artifact ZIPs, no native."""
import argparse,io,json,pathlib,stat,zipfile
import recovery_guard as g
import b1_prework_provider as p
import b1_prework_bundle as b
import b1_prework_source as s
def main():
    a=argparse.ArgumentParser();a.add_argument('--workspace',required=True);a.add_argument('--metadata',required=True);a.add_argument('--zip-off',required=True);a.add_argument('--zip-on',required=True);a.add_argument('--pins-sha256',required=True);x=a.parse_args()
    code=pathlib.Path(__file__).resolve(strict=True).parent;w=pathlib.Path(x.workspace);meta=pathlib.Path(x.metadata)
    g.need(w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink(),'fresh dedicated writable root')
    pins=g.unique_json(g.read_regular(code/'b1-provider.json',g.MIB,x.pins_sha256))
    def load(n):return g.unique_json(g.read_regular(meta/n,8*g.MIB))
    provider={'kind':'b1-prework-actual-provider-proof-v1','ordinary':{'run':load('ordinary-run.json'),'jobs':load('ordinary-jobs.json')},'dedicated':{'run':load('dedicated-run.json'),'jobs':load('dedicated-jobs.json'),'artifacts':load('dedicated-artifacts.json')}}
    g.need(p.verify_provider(provider,pins) is True,'actual authenticated exact provider run/job/artifact proof')
    # The host workflow separately fetches the original/new Git commit records.
    for n,commit,tree,parents in [('base-commit.json',s.BASE,s.BASE_TREE,['e3ef5a175ad26ccf7055786702ad9e749aca8d8c']),('prior-commit.json',s.PRIOR,s.PRIOR_TREE,[s.BASE]),('new-commit.json',s.SOURCE,s.SOURCE_TREE,[s.PRIOR])]:
        c=load(n);g.need(c['sha']==commit and c['tree']['sha']==tree and [v['sha'] for v in c['parents']]==parents,'actual authenticated exact source commit')
    source=w/'b1-source';directory=w/'b1-artifacts';g.need(not source.exists() and not directory.exists(),'fresh exact pair workspace')
    source.mkdir(mode=0o700);directory.mkdir(mode=0o700)
    # Exact source review files staged read-only beside the workflow.
    for n,h in s.PROOF_SHA.items():
        actual=g.read_regular(code/'source-review'/n,g.MIB,h);(source/n).write_bytes(actual)
    inputs=s.validate_source(source);build=g.unique_json(g.read_regular(code/'b1-build-proof.json',g.MIB,pins['build_proof_sha256']));b.validate_build_data(build,pins)
    (source/'provider.json').write_bytes(g.canon(provider)+b'\n')
    for mode,zname in [('off',x.zip_off),('on',x.zip_on)]:
        a=pins['artifacts'][mode];zraw=g.read_regular(pathlib.Path(zname),32*g.MIB,a['zip']);g.need(len(zraw)==a['size'],'actual raw provider ZIP size')
        out=directory/mode;out.mkdir(mode=0o700);(out/'artifact.zip').write_bytes(zraw)
        names={b.NAME:(a['binary'],a['binary_size']),'manifest.json':(a['manifest'],None),'SHA256SUMS':(a['checksums'],None)}
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            g.need(len(z.infolist())==3 and set(z.namelist())==set(names),'exact safe flat ZIP inventory')
            for i in z.infolist():
                h,n=names[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*g.MIB and (n is None or i.file_size==n),'exact safe bounded member')
                raw=z.read(i);g.need(len(raw)==i.file_size and g.sha(raw)==h,'exact actual independently pinned member bytes')
                f=out/i.filename;f.write_bytes(raw);f.chmod(0o500 if i.filename==b.NAME else 0o400)
    r=b.check_pair(directory,inputs,build,pins);g.need(b.oracle()==b.FINAL,'independent exact fixture model')
    print(json.dumps({'kind':'b1-prework-pair-host-verification-v1','source':s.SOURCE,'pair_evidence_sha256':pins['pair'],'provider_sha256':g.sha(g.canon(provider)+b'\n'),'member_pins':r['member_pins'],'product_native_executed':False},sort_keys=True))
if __name__=='__main__':main()
