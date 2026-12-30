"""Exact independently observed RASP focused and full ordinary source gates.
The snapshots and product source identity are pinned; no remote/native execution here.
"""
import hashlib,json
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
SCAN='06e79a018b5dde147d465cafbe5e66164c927742'
RUNS={52675701286: ('validation/rasp-focused-linux-oracle-fix-20261230', 'e7a27fdddec32835dc810eb3e7de849004fd3249', 1, '9cfd3e4873f4d086ca6dda49442910131592af009e764663e445b15cdd6fbd0b', {'focused-pair': (163017354700, 'success'), 'sanitizer-on': (163017355189, 'success')}), 52678134326: ('validation/rasp-ordinary-off-20261230', 'd538adb5151cc7f55c574c9f4a360d8559b97e4c', 1, 'c8978acf5bb4578506ba8acaab4f84bce2dbe2d6995c5d0d488462a06c8867c4', {'sanitizer': (163025376414, 'success'), 'build (macos-latest)': (163025376711, 'success'), 'build (ubuntu-latest)': (163025376761, 'success'), 'container': (163025376848, 'success'), 'release-artifacts': (163025378169, 'skipped'), 'publish-release': (163043025670, 'skipped')}), 52678111323: ('validation/rasp-ordinary-on-20261230', '308048bfc8504229e46aaa2f88b356ad67978e6c', 1, '8eae2b29a27ad07cf70f32b10b502922cea97a175742e2306202d94114225e7c', {'build (macos-latest)': (163025305760, 'success'), 'sanitizer': (163025306053, 'success'), 'build (ubuntu-latest)': (163025306142, 'success'), 'container': (163025306324, 'success'), 'release-artifacts': (163025307918, 'skipped'), 'publish-release': (163034028789, 'skipped')})}
TREES={52675701286: '3c069eb8045382617d53bd6c7a855331bc1bc0fa', 52678134326: 'a9c1536c91df78d1912a27c04cf60c05e803193c', 52678111323: '55fa22006dc0114a897703d85c2b2add0f0d8762'}

def need(b,s):
    if not b:raise ValueError(s)
def validate(read):
    for run_id,(branch,head,attempt,sha,pins) in RUNS.items():
        raw=read(f'rasp-source-ci-{run_id}.json',sha)
        need(hashlib.sha256(raw).hexdigest()==sha,'independent actual source CI qualification bytes')
        v=json.loads(raw);r=v['run'];j=v['jobs'];c=v['commit'];leaf=v['product_tree_leaf']
        need(r['id']==run_id and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==attempt==1 and r['status']=='completed' and r['conclusion']=='success','exact first-attempt successful source run')
        need(c['sha']==head and c['tree']['sha']==TREES[run_id] and [p['sha'] for p in c['parents']]==[BASE] and leaf['path']=='src/storage/scan.cpp' and leaf['type']=='blob' and leaf['sha']==SCAN,'exact reviewed source parent/tree/product blob')
        rows={x['name']:x for x in j['jobs']}
        need(j['total_count']==len(j['jobs'])==len(rows)==len(pins) and set(rows)==set(pins),'exact ordinary/focused job inventory')
        for k,(job,conclusion) in pins.items():
            x=rows[k]
            need(x['id']==job and x['run_id']==run_id and x['head_sha']==head and x['run_attempt']==attempt and x['status']=='completed' and x['conclusion']==conclusion,'exact separate source job proof')
    return True
