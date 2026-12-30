"""Provider semantic verification. Only independently reviewed actual run/ZIP/job pins."""
import recovery_guard as g
import b1_prework_source as s
ORDINARY=52666848516;DEDICATED=52666848529
BRANCH='validation/b1-block-pair-prework-20261230'
ORDINARY_REQUIRED={'build (ubuntu-latest)','build (macos-latest)','sanitizer','container'}
ORDINARY_SKIPPED={'release-artifacts','publish-release'}
DEDICATED_REQUIRED={'correctness','sanitizer','product-on (ubuntu-latest)','product-on (macos-latest)','pair-build-only'}
def verify_provider(p,pins):
    g.need(type(p) is dict and set(p)=={'kind','ordinary','dedicated'} and p['kind']=='b1-prework-actual-provider-proof-v1','exact new provider record schema; no old retry/cancel exemption')
    def run(record,run_id,expected,skipped,pinned):
        r=record['run'];jobs=record['jobs']
        g.need(r['id']==run_id and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==s.SOURCE and r['head_branch']==BRANCH and r['status']=='completed' and r['conclusion']=='success','actual exact new all-green first-attempt provider run')
        g.need(jobs['total_count']==len(jobs['jobs'])==len(expected)+len(skipped),'all provider jobs exact')
        byname={x['name']:x for x in jobs['jobs']}
        g.need(set(byname)==expected|skipped and set(pinned)==(set(byname)-({'publish-release'} if 'publish-release' in skipped and 'publish-release' not in pinned else set())),'exact unfiltered job inventory')
        for n,j in byname.items():
            good=n in expected;g.need((j['id']==pinned[n] if n in pinned else n=='publish-release' and n in skipped and type(j['id']) is int and j['id']>0) and j['run_id']==run_id and j['run_attempt']==1 and j['head_sha']==s.SOURCE and j['status']=='completed' and j['conclusion']==('success' if good else 'skipped') and (bool(j['steps']) if good else not j['steps']),'exact required job result')
        return byname
    run(p['ordinary'],ORDINARY,ORDINARY_REQUIRED,ORDINARY_SKIPPED,pins['ordinary_jobs'])
    d=run(p['dedicated'],DEDICATED,DEDICATED_REQUIRED,set(),pins['dedicated_jobs'])
    def step(job,name):
        a=[x for x in d[job]['steps'] if x['name']==name]
        g.need(len(a)==1 and a[0]['status']=='completed' and a[0]['conclusion']=='success','actual exact successful qualification step')
        return a[0]
    step('correctness','Verify exact pre-work-only source and control models')
    step('correctness','Test OFF and ON with private friend overlay and cross-mode durable roundtrip')
    for n in ('product-on (ubuntu-latest)','product-on (macos-latest)'):step(n,'Qualify exact frozen ON plus B1 ON without friend overlay')
    step('sanitizer','Test exact B1 ON friend fixture with ASan UBSan LSan')
    step('pair-build-only','Build and prove exact OFF ON short512 pre-work pair only (no execution)')
    ar=p['dedicated']['artifacts'];g.need(ar['total_count']==len(ar['artifacts'])==2,'exact paired artifact provider inventory')
    byid={x['id']:x for x in ar['artifacts']};A=pins['artifacts']
    g.need(set(A)=={'off','on'} and set(byid)=={v['id'] for v in A.values()},'exact new two artifact IDs')
    for mode,a in A.items():
        x=byid[a['id']];up=step('pair-build-only',f'Upload {mode.upper()} build-only binary and proof')
        g.need(x['name']==f'b1-block-pair-short512-prework-{mode}-{s.SOURCE}' and x['size_in_bytes']==a['size'] and x['digest']=='sha256:'+a['zip'] and x['expired'] is False and x['created_at']==x['updated_at']==a['created'] and x['expires_at']==a['expires'],'actual exact new provider ZIP pin')
        g.need(x['workflow_run']=={'id':DEDICATED,'repository_id':1478038091,'head_repository_id':1478038091,'head_branch':BRANCH,'head_sha':s.SOURCE},'actual exact new run/source artifact identity')
        # Provider upload and artifact timestamps must be in the exact pair job.
        g.need(up['started_at']<=x['created_at']<=up['completed_at'],'actual exact upload chronology')
    return True
