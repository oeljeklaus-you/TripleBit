"""Exact read-only provider metadata projection; no native or artifact execution."""
import hashlib,json,pathlib,sys
PROVIDER_SHA='0a35cfcf85637748c2af425a83c4a9f64a730f46224f75f5a4685ba495ad71ae'
SOURCE='fa3a76797cdbb11f03817574ab6b3059dac4e541'
TREE='bf12f2018fb9ede2e9e12b1dafc928a4375340e3'
PARENT='b9ee076100a59df7f84007b4ece8507df6d12b1d'
BASE='1c937500c0a47107cddea98dbf7bafb86a2f3a6b'
BASE_TREE='05b8a6bf2f61db42254b8cb7415eeef635c61b64'
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def load(path,expected=None):
    with open(path,'rb') as f:
        raw=f.read(8*1024**2+1)
    need(0<len(raw)<=8*1024**2,'bounded provider metadata')
    need(expected is None or hashlib.sha256(raw).hexdigest()==expected,'exact reviewed provider proof hash')
    def hook(pairs):
        out={}
        for k,v in pairs:
            need(k not in out,'duplicate provider key');out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=hook)
def project(actual,expected):
    if type(expected) is dict:
        return type(actual) is dict and all(k in actual and project(actual[k],v) for k,v in expected.items())
    if type(expected) is list:
        return type(actual) is list and len(actual)==len(expected) and all(project(a,e) for a,e in zip(actual,expected))
    return type(actual) is type(expected) and actual==expected
def check_rows(actual,expected,key):
    need(type(actual) is dict and type(actual.get('total_count')) is int and actual['total_count']==len(expected),'exact provider list count')
    rows=actual.get(key);need(type(rows) is list and len(rows)==len(expected),'complete provider list')
    need(all(type(row) is dict and type(row.get('id')) is int for row in rows),'canonical provider IDs')
    table={r['id']:r for r in rows}
    need(len(table)==len(rows) and set(table)=={r['id'] for r in expected},'exact listed provider IDs')
    for e in expected:need(project(table[e['id']],e),'exact provider row '+str(e['id']))
def verify(p,d):
    x=load(p,PROVIDER_SHA);d=pathlib.Path(d)
    need(x['kind']=='a0-actual-public-ci-and-artifact-proof-v1','reviewed A0 provider scope')
    for lane in ('ordinary','dedicated'):
        need(project(load(d/(lane+'-run.json')),x[lane]['run']),'exact terminal source run')
        check_rows(load(d/(lane+'-jobs.json')),x[lane]['jobs'],'jobs')
        if lane=='dedicated':check_rows(load(d/'dedicated-artifacts.json'),x[lane]['artifacts'],'artifacts')
    need(project(load(d/'source-commit.json'),{'sha':SOURCE,'tree':{'sha':TREE},'parents':[{'sha':PARENT}]}),'exact qualified source commit/tree/direct parent')
    need(project(load(d/'base-commit.json'),{'sha':BASE,'tree':{'sha':BASE_TREE}}),'exact pinned product base tree')
if __name__=='__main__':
    verify(sys.argv[1],sys.argv[2]);print('A0 exact prior ordinary/dedicated CI and qualified original artifact association verified')
