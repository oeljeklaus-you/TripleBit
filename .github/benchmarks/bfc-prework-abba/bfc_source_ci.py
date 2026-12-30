"""Exact independently observed BFC focused and full ordinary source gates.
Pinned actual snapshots, immutable source parent/tree/blob; no native or remote execution.
"""
import hashlib,json
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
ALG='0b2dd74ead2a53d43dec62f3633dd375fa025deb'
RUNS={52678779566: ('validation/bfc-focused-linux-20261230', '12ce36f930cbcb58cb0d6d1b58fcd7965090bef9', 1, 'e522295c5a4aa48d15b2e215fdd6cf05bcf573b3ff68bfb02d575d0bfec6ee0f', {'focused-pair': (163027516785, 'success'), 'sanitizer-on': (163027517235, 'success')}), 52680552072: ('validation/bfc-ordinary-off-20261230', '7b48a12e8fba976ea35cd39ed09d9c2face152c3', 1, '22de19a9e7e45d75c163ae3af9ba85f7c833549c6549d2d6cce5f0bee6a7bf80', {'build (ubuntu-latest)': (163033330114, 'success'), 'sanitizer': (163033330432, 'success'), 'build (macos-latest)': (163033330452, 'success'), 'container': (163033330502, 'success'), 'release-artifacts': (163033332171, 'skipped'), 'publish-release': (163052385101, 'skipped')}), 52680525720: ('validation/bfc-ordinary-on-20261230', '8d385638efe67f25824d01c4bced4497fa84f17a', 1, 'cfbc763950de2366edab9a576073da52dd3ea2f1841cf6fb901c8cc39e10a19b', {'container': (163033242539, 'success'), 'sanitizer': (163033242794, 'success'), 'build (ubuntu-latest)': (163033242960, 'success'), 'build (macos-latest)': (163033243029, 'success'), 'release-artifacts': (163033245094, 'skipped'), 'publish-release': (163056343540, 'skipped')})}
TREES={52678779566: '3b3c8f1db8fa24d6ecc999786bfff8af500b87b3', 52680552072: '0293ee6f1ded0edf3e78c4634cab1cf3a91b427a', 52680525720: 'aad0ce4bd8945f74aec184528e93750ed56bcea3'}

def need(b,s):
    if not b:raise ValueError(s)
def validate(read):
    for run_id,(branch,head,attempt,sha,pins) in RUNS.items():
        raw=read(f'bfc-source-ci-{run_id}.json',sha)
        need(hashlib.sha256(raw).hexdigest()==sha,'independent actual source CI qualification bytes')
        v=json.loads(raw);r=v['run'];j=v['jobs'];c=v['commit'];leaf=v['product_tree_leaf']
        need(r['id']==run_id and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==attempt==1 and r['status']=='completed' and r['conclusion']=='success','exact first-attempt successful source run')
        need(c['sha']==head and c['tree']['sha']==TREES[run_id] and [p['sha'] for p in c['parents']]==[BASE] and leaf['path']=='src/query/algebra.cpp' and leaf['type']=='blob' and leaf['sha']==ALG,'exact reviewed source parent/tree/product blob')
        rows={x['name']:x for x in j['jobs']}
        need(j['total_count']==len(j['jobs'])==len(rows)==len(pins) and set(rows)==set(pins),'exact ordinary/focused job inventory')
        for k,(job,conclusion) in pins.items():
            x=rows[k]
            need(x['id']==job and x['run_id']==run_id and x['head_sha']==head and x['run_attempt']==attempt and x['status']=='completed' and x['conclusion']==conclusion,'exact separate source job proof')
    return True
