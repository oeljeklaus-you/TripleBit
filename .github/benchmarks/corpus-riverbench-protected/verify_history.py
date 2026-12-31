"""Pure historical ON/OFF input and exact actual receipt proof replay; no current authority.
Caller must bind canonical reviewed source dirs/artifact paths in future controller."""
from pathlib import Path
import json,hashlib,subprocess,sys
PINS={
'on':{'raw':'b4df5392bf9cda7e1bd8cac7d715417c0ba427d557d5573d5ec23e1b76385f5c','raw_bytes':1163911,'run':'52878029245','head':'4b02e783cefe4bd781eca72ff2a572fe0d0cfa6d','static':'29d31ae4f2fa27e7ba319be9eca2390941f73e3e589de19d55b72ed417a85119','static_bytes':2806475,'source_set':'dacd0a68d0686485179495490c22baf896543900bf1f2a023e8ec97829c5291f','prior_proof':'d07cf9a7f10fe231085cedba8da6de7a32a0ed911b5fdd9d735ca3202972bc0d'},
'off':{'raw':'990d6c64de6bd2da266299567ab75fea607cfa773554355e43ee007e02865bb4','raw_bytes':1164024,'run':'52881239218','head':'125afa51046ee204972422a5665335362fe02a1d','static':'cb4fa32eb7a5ed420d09ddcff1dce6c256fcaef6ad48b4b03c257283c0abbec7','static_bytes':2809104,'source_set':'2db9471975eec5cfff50d5573dc580fcbeed753cd19afda26e823e09004c5ad5','prior_proof':'06bd6747437f12d921c160eccb078a4196c41793e279698b7a4d7dd26645c8db'}}
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def exact(p,d,size=None):
    p=Path(p);need(p.resolve(strict=True)==p.absolute() and p.is_file() and not p.is_symlink(),'canonical immutable historical input path');b=p.read_bytes();need(sha(b)==d and (size is None or len(b)==size),'exact historical file bytes');return b
def source_pins(root,digest):
    root=Path(root).resolve(strict=True);raw=exact(root/'reviewed-files.sha256',digest);names=[]
    for line in raw.decode('ascii').splitlines():
        h,n=line.split('  ');need(Path(n).name==n,'strict flat source');names.append(n);exact(root/n,h)
    need(names==sorted(set(names)) and set(names)=={p.name for p in root.iterdir()}-{'reviewed-files.sha256','reviewed-paths.txt'},'complete unchanged historical source inventory')
    return root
def verify(mode,root,raw,static,prior):
    need(type(mode) is str and mode in PINS,'fixed one of known historical modes')
    p=PINS[mode];root=source_pins(root,p['source_set']);raw=Path(raw).absolute();static=Path(static).absolute()
    exact(raw,p['raw'],p['raw_bytes']);exact(static,p['static'],p['static_bytes']);pr=json.loads(exact(Path(prior).absolute(),p['prior_proof']))
    # Exact immutable historical verifier derives prior UTC from stored receipts;
    # no current original artifact availability/expiry is fabricated or reused as launch authority.
    proc=subprocess.run([sys.executable,'-B',str(root/'offline_verify.py'),'--zip',str(raw),'--sha256',p['raw'],'--head',p['head'],'--run',p['run'],'--db-zip',str(static)],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,check=True)
    need(proc.stderr==b'' and 0<len(proc.stdout)<=1<<20,'exact pure historical offline proof return')
    v=json.loads(proc.stdout);need(v==pr['offline_verifier'] and v['actual_positive'] is True and v['real_corpus_database_qualified'] is True and v['performance_claim'] is False and v['db_receipt']['ordinal_total']==156897,'exact original actual immutable receipt replay no timing')
    return v
def both(spec):
    need(set(spec)=={'on','off'},'both independent historical proofs')
    v={m:verify(m,*spec[m]) for m in ('on','off')}
    need(v['on']['db_receipt']['classes']==v['off']['db_receipt']['classes'],'actual complete historical ordinal classes match')
    return {'actual_historical_ordinary_and_analyzed_correctness_only':True,'current_launch_authority':False,'on':v['on'],'off':v['off']}
