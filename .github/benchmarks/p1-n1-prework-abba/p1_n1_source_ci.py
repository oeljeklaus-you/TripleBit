"""Exact independently observed actual product main qualification runs. No provider access."""
import hashlib,json
from pathlib import Path
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
# Each independent actual required job ID, status, attempt. Main optional combo
# was second attempt; first-attempt validation at the identical exact commit passed.
RUNS={
 52659913920:('validation/p1-combo-20261230',1,'0c738c3f36b7450c7f5ac97b25e290abf0f85e9e311826c95728a6084ee6bfb0',{'container':(162965355057,'success'),'build (ubuntu-latest)':(162965355374,'success'),'sanitizer':(162965355450,'success'),'build (macos-latest)':(162965355550,'success'),'release-artifacts':(162965357282,'skipped'),'publish-release':(162978783779,'skipped')}),
 52659913965:('validation/p1-combo-20261230',1,'4b1ad299001adb8e43db3776b9b6b28c00bf8fd93bc18d7f5b16c6f4227b39d4',{'combo-on (macos-latest)':(162965355756,'success'),'combo-sanitizer':(162965356035,'success'),'combo-on (ubuntu-latest)':(162965356138,'success')}),
 52664137664:('main',1,'6e16b30bd3e694f6b24af6f8eb4ffdc947568d0b0555d447a68e0a5c79e3c1a9',{'sanitizer':(162979454993,'success'),'build (macos-latest)':(162979455312,'success'),'build (ubuntu-latest)':(162979455348,'success'),'container':(162979455396,'success'),'release-artifacts':(162979455408,'success'),'publish-release':(162990252686,'skipped')}),
 52664137536:('main',2,'5cc1b86c872e1a8b860c5203b5cfd73fc288ddcd147ef1056c37505be3d95a24',{'combo-on (macos-latest)':(162986653434,'success'),'combo-on (ubuntu-latest)':(162986656021,'success'),'combo-sanitizer':(162986726596,'success')})}
def need(b,s):
    if not b:raise ValueError(s)
def validate(read):
    for run_id,(branch,attempt,sha,pins) in RUNS.items():
        raw=read(f'p1-n1-source-ci-{run_id}.json',sha)
        need(hashlib.sha256(raw).hexdigest()==sha,'independent actual product qualification bytes')
        v=json.loads(raw);r=v['run'];j=v['jobs']
        need(r['id']==run_id and r['head_sha']==BASE and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==attempt and r['status']=='completed' and r['conclusion']=='success','actual exact product run')
        rows={x['name']:x for x in j['jobs']}
        need(j['total_count']==len(j['jobs'])==len(rows)==len(pins) and set(rows)==set(pins),'exact ordinary/optional job inventory')
        for k,(job,conclusion) in pins.items():
            x=rows[k]
            need(x['id']==job and x['run_id']==run_id and x['head_sha']==BASE and x['run_attempt']==attempt and x['status']=='completed' and x['conclusion']==conclusion,'actual exact separate job proof')
    return True
