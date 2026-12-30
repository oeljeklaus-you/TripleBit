"""Static CI input preparation. No native benchmark or network access."""
from __future__ import annotations
import argparse, hashlib, io, json, os, pathlib, stat, subprocess, zipfile
ROOT=pathlib.Path(__file__).resolve(strict=True).parent
MIB=1024**2
def need(x,msg):
    if not x: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
B='1c937500c0a47107cddea98dbf7bafb86a2f3a6b'
B1='15e5c979dc1fb4e18b0238903ed5572051a0ef30'
P1='e1eb44d4a9df05af3882a1a103f7188e8d06052c'
PP='9dfe055ae2db635b867db5486682832396f606ec'
NAME='triplebit_w0_concurrent_benchmark'
COMMON={'w0_writer.cpp':'ebef87b17e50e4d8e63e677bd4ce867844bbfd516ba8c176dd2b5bf701874cec','generate_fixture.py':'ecf686f2f4399b571dbe3427af19f3d116d7993c403f67cd1d5d10a0ac0dd1d1','memory_graph_set.hpp':'00e8d8c2c75c3ad5e2f3cfb4ae6447084f99609bd892e8849c86904a480bffed'}
LANES={
 'p1':{'commits':[B,PP,P1],'prefix':'tests/private_p1_endpoint/','lineage':'d9b91cda5b7a9e85ac07a93ee96a25d034a0c7160b70007e06992fad9c068260','hashes':{**COMMON,'qualify.py':'10c96ebf27fa114f0d2f228de973808881996dca20b561668ce115061b8061b2','inputs.json':'588184ab093223368335631760971f51e9d28d1d91b8afdbf13a4c30894d2c4f'},'extra':{'provider.json':'p1-provider.json'},'artifacts':{'off':(2940639,'f6ac6aa4696bfd366960a9204836048cd4717b9b5848e476fde86f6ce31b5332'),'on':(2949217,'116d0830974d2de3e2f5880093bbce95d6d2bb2630a6f5b2ee5b8b6ff962b1fd')},'members':(NAME,'triplebit','manifest.json','SHA256SUMS')},
 'b1':{'commits':[B,B1],'prefix':'tests/private_b1_block_pair/','lineage':'cb378e8b6dd75cc7baa17d3699bfc379af8bc33c34962a425cad839a3e98b30d','hashes':{**COMMON,'qualify.py':'03584e49e5dd19b994e0a79d622ef380f075aa7b4458caadb594546540029308','inputs.json':'62dd3be5bfd6e08b9ec9e53806a1daad815d98cad2cebaa26f40e37fb668f57f'},'workflow':('.github/workflows/b1-block-pair-validation.yml','1be2d3dbaa6969de0c3057a1909e14b6499765edc989dbdb3f80176fc974d1c9'),'extra':{'provider.json':'b1-provider.json','build-proof.json':'b1-build-proof.json','admission.json':'b1-admission.json'},'artifacts':{'off':(1245903,'d82e651a7a3127030c86cd4767803afb3011ceff751e0c213022465974ac6f58'),'on':(1257835,'37717a9fbc7e3de15bc493a818226f043f291a74abd2c2af98fa0b3bf5e544f3')},'members':(NAME,'manifest.json','SHA256SUMS')}
}
def write(path,raw,mode=0o444):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f: f.write(raw);f.flush();os.fsync(f.fileno())
    os.chmod(path,mode)
    return sha(raw)
def read(path,max_size):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno());need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=max_size,'bounded regular file')
        b=f.read(max_size+1);after=os.fstat(f.fileno())
        need(len(b)==st.st_size and (after.st_size,after.st_ino,after.st_dev,after.st_mtime_ns,after.st_ctime_ns)==(st.st_size,st.st_ino,st.st_dev,st.st_mtime_ns,st.st_ctime_ns),'stable file bytes')
        return b
def git(repo,*args):
    cmd=['git','-C',str(repo),'--no-pager',*args]
    r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=15)
    need(len(r.stdout)<=MIB and not r.stderr,'bounded clean git read');return r.stdout
def lineage(repo,lane):
    records=[]
    for c in LANES[lane]['commits']:
        raw=git(repo,'cat-file','-p',c)
        headers=raw.split(b'\n\n',1)[0].splitlines()
        tree=[x[5:].decode('ascii') for x in headers if x.startswith(b'tree ')]
        parents=[x[7:].decode('ascii') for x in headers if x.startswith(b'parent ')]
        need(len(tree)==1,'exact git commit tree')
        rows=[]
        ls=git(repo,'ls-tree','-r','-z',c)
        need(ls.endswith(b'\0'),'complete leaf inventory')
        for row in ls[:-1].split(b'\0'):
            mat,name=row.split(b'\t',1);mode,kind,blob=mat.decode('ascii').split(' ')
            need(kind=='blob' and mode in ('100644','100755'),'exact regular public leaf')
            rows.append([name.decode('utf-8'),mode,blob])
        records.append({'commit':c,'tree':tree[0],'parents':parents,'leaves':sorted(rows,key=lambda x:x[0])})
    payload={'kind':f'{lane}-actual-source-lineage-v1','commits':records}
    return (json.dumps(payload,separators=(',',':'),ensure_ascii=True)+'\n').encode()
def stage_sources(repo,work,lane):
    p=LANES[lane];source=work/(lane+'-source');source.mkdir(mode=0o700)
    raw=lineage(repo,lane);need(sha(raw)==p['lineage'],'exact previously authenticated source tree inventory');write(source/'lineage.json',raw)
    for n,h in p['hashes'].items():
        b=git(repo,'cat-file','blob',p['commits'][-1]+':'+p['prefix']+n);need(sha(b)==h,'exact immutable source '+n);write(source/n,b)
    b=git(repo,'cat-file','blob',B+':CMakeLists.txt');need(sha(b)=='aa0f262f684d3a4b1c7a7507f5f9868930d160101839397d640b4e3970e1fb21','exact base CMake');write(source/'base-CMakeLists.txt',b)
    if 'workflow' in p:
        path,h=p['workflow'];b=git(repo,'cat-file','blob',p['commits'][-1]+':'+path);need(sha(b)==h,'exact historical workflow');write(source/'workflow.yml',b)
    for n,f in p['extra'].items():write(source/n,read(ROOT/f,MIB))
def unpack(work,lane):
    spec=LANES[lane];pair=work/(lane+'-artifacts')
    need(pair.resolve(strict=True)==pair and set(x.name for x in pair.iterdir())=={'off','on'},'exact pair root')
    for mode,(size,digest) in spec['artifacts'].items():
        d=pair/mode;need(d.resolve(strict=True)==d and {x.name for x in d.iterdir()}=={'artifact.zip'},'fresh exact ZIP input only')
        raw=read(d/'artifact.zip',32*MIB);need(len(raw)==size and sha(raw)==digest,'exact authenticated provider ZIP')
        files={}
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            need(len(z.infolist())==len(spec['members']) and set(z.namelist())==set(spec['members']),'exact flat ZIP inventory')
            for i in z.infolist():
                need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*MIB,'bounded regular ZIP member')
                data=z.read(i);need(len(data)==i.file_size,'exact member size');files[i.filename]=data
        order=[n for n in spec['members'] if n!='SHA256SUMS']
        need(files['SHA256SUMS']==''.join(f'{sha(files[n])}  {n}\n' for n in order).encode(),'exact checksum inventory')
        need(files[NAME][:6]==b'\x7fELF\x02\x01' and files[NAME][18:20]==b'>\0','x86-64 ELF header')
        for n,data in files.items():write(d/n,data,0o555 if n in (NAME,'triplebit') else 0o444)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--checkout',required=True);ap.add_argument('--workspace',required=True);ap.add_argument('--lane',choices=sorted(LANES),required=True);x=ap.parse_args()
    repo=pathlib.Path(x.checkout).resolve(strict=True);work=pathlib.Path(x.workspace).resolve(strict=True)
    need(repo!=work and not repo.is_relative_to(work) and not work.is_relative_to(repo),'disjoint static input and dedicated scratch roots')
    need(repo.is_dir() and work.is_dir(),'actual directories')
    stage_sources(repo,work,x.lane);unpack(work,x.lane)
    print(json.dumps({'kind':'static-artifact-inputs-prepared-v1','lane':x.lane,'product_native_executed':False,'source_lineage_sha256':LANES[x.lane]['lineage'],'zip_sha256':{k:v[1] for k,v in LANES[x.lane]['artifacts'].items()}},sort_keys=True))
if __name__=='__main__':main()
