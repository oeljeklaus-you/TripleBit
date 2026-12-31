"""Fixed GitHub actual metadata/raw artifact staging. Invoked only by exact CI workflow."""
from pathlib import Path
import os,sys,subprocess
import live_authority as live,expiry_chain as expiry,recovery_guard as g,corpus_provider as provider
def main():
    import historical_external_review as external
    external.require_authenticated_review()
    g.need(len(sys.argv)==1,'fixed host provider')
    base=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    work=base/'j2-protected-batch';meta=base/'j2-provider-meta';raw=base/'j2-provider-raw'
    for x in (work,meta,raw):x.mkdir(mode=0o700)
    api='https://api.github.com/repos/oeljeklaus-you/TripleBit';token=os.environ['GH_TOKEN']
    def fetch(url,p,cap):
        g.need(not p.exists() and not p.is_symlink(),'exclusive exact fixed provider destination')
        result=subprocess.run(['curl','--fail','--silent','--show-error','--location','--proto','=https','--proto-redir','=https','--header','Authorization: Bearer '+token,'--header','Accept: application/vnd.github+json','--header','X-GitHub-Api-Version: 2022-11-28','--max-time','120','--max-filesize',str(cap),url,'-o',str(p)],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        g.need(type(result.returncode) is int,'exact provider process return code')
        g.need(result.returncode==0,'authenticated fixed provider request failed, curl status '+str(result.returncode))
        g.need(p.stat().st_size<=cap,'exact provider cap')
    expiry.record(work,'expiry-host-before-fetch.json')
    pins=live.pins()
    for k,v in pins.items():
        rid=v['run']['id'];head=v['commit']['sha']
        runroot=f'/actions/runs/{rid}'
        getroot=runroot
        if k=='current_stock_original_attempt':
            g.need(rid==52971221723,'exact matched stock original attempt only')
            getroot=runroot+'/attempts/1'
        fields=[('run',getroot),('jobs',getroot+'/jobs?per_page=100'),('artifacts',runroot+'/artifacts?per_page=100'),('commit',f'/git/commits/{head}')]
        if k=='current_stock':
            g.need(rid==52971221723,'exact matched latest stock attempt only')
            fields += [('attempt2_run',runroot+'/attempts/2'),('attempt2_jobs',runroot+'/attempts/2/jobs?per_page=100')]
        for name,url in fields:
            fetch(api+url,meta/(k+'-'+name+'.json'),g.MIB)
    m={k:{n:g.unique_json(g.read_regular(meta/(k+'-'+n+'.json'),g.MIB)) for n in (('run','jobs','artifacts','commit','attempt2_run','attempt2_jobs') if k=='current_stock' else ('run','jobs','artifacts','commit'))} for k in pins}
    live.verify_meta(m);expiry.record(work,'expiry-host-before-zips.json')
    for k in ('renewed_build','renewed_kernel','pair','on_actual','off_actual','on_static','off_static'):
        v=pins[k]['artifacts'][0];expiry.record(work,'expiry-host-before-'+k.replace('_','-')+'-zip.json')
        fetch(api+f"/actions/artifacts/{v['id']}/zip",raw/(k+'.zip'),v['size_in_bytes'])
        g.need(len(g.read_regular(raw/(k+'.zip'),v['size_in_bytes'],v['digest'].split(':')[1]))==v['size_in_bytes'],'exact raw ZIP readback')
    d=meta/'renewed_build';d.mkdir(mode=0o700)
    for n in ('run','jobs','artifacts','commit'):expiry.write_immutable(d/(n+'.json'),g.read_regular(meta/('renewed_build-'+n+'.json'),g.MIB))
    for k in ('on','off'):
        v=pins[k+'_actual']['commit'];p=base/('j2-history-'+k);p.mkdir(mode=0o700)
        z=subprocess.run(['git','rev-parse',v['sha']+'^{tree}'],capture_output=True,check=True)
        g.need(z.stdout.decode().strip()==v['tree'],'exact historical source tree')
        # git archive from exact trusted locally checked out immutable commit; no data acquisition.
        arc=base/('j2-history-'+k+'.tar')
        subprocess.run(['git','archive','--format=tar','-o',str(arc),v['sha'],'.github/benchmarks/corpus-input-benign-qualify','.github/benchmarks/corpus-wrong-final-grant','.github/benchmarks/corpus-dc-tiny-qualify','.github/benchmarks/corpus-real-dc-qualify','.github/benchmarks/corpus-uniprot-db-qualify'],check=True)
        subprocess.run(['tar','--extract','--file',str(arc),'--directory',str(p),'--no-same-owner','--no-same-permissions'],check=True);arc.unlink()
    h=provider.prepare_host(raw,meta,work/'corpus-provider.json',base/'j2-history-on/.github/benchmarks/corpus-uniprot-db-qualify',base/'j2-history-off/.github/benchmarks/corpus-uniprot-db-qualify')
    expiry.write_immutable(work/'corpus-provider-sha.txt',(h+'\n').encode());expiry.record(work,'expiry-host-after-provider.json')
if __name__=='__main__':main()
