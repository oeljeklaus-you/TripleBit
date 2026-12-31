"""Source-only exact pair archive validator, no execution or download."""
import json,io,zipfile,stat,hashlib,pathlib
PROOF_SHA='5b3a20ca5c23f1ac2fba670bf2523b99c8f37bc06b576cc81aa4560a0549ca93'
ZIP_SHA='630601dc5c3175c343205c93333ad16a34a478ce2834da19f6f0512d2d9b3899'
ZIP_SIZE=4065772
MEMBER_CAP=16<<20
TOTAL_CAP=32<<20
ORDER=('off','on','on','off')
PINS={'off':{'bytes':2857632,'sha256':'91e3b976aa3ac0079e2429639d33c31b0f1d2f7bab96c14131e6fef02ed4e65d'},'on':{'bytes':2857632,'sha256':'5581706ac4dac4ff9c548c67b55f479f5c3145492a962125671240e5d201d5d0'}}
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(b):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError('duplicate JSON key')
            d[k]=v
        return d
    return json.loads(b,object_pairs_hook=unique)
def verify_pair(raw,proof_raw):
    need(type(raw) is bytes and len(raw)==ZIP_SIZE<=TOTAL_CAP and sha(raw)==ZIP_SHA,'exact actual independently audited pair ZIP')
    need(type(proof_raw) is bytes and sha(proof_raw)==PROOF_SHA,'exact prior static compact proof')
    p=parse(proof_raw)
    need(p['actual_compile_pass'] is True and p['actual_no_data_native_timing'] is True and p['actual_db_timing'] is False and p['performance_claim'] is False and p['artifact']==18296017388 and p['run']==52884046906 and p['job']==163719565200 and p['head']=='35bfcb98f7ec0dd3f3c5e9bea2ffef2c7cb122d2' and p['tree']=='a59886bb88a07579fc851edd401c6621018f1869' and p['archive_identical_prior_actual_both'] is True and p['mode_recipe_only_delta'] is True and p['archive_members']==p['actual_core_commands']==21 and p['configured_exact']==27,'exact prior actual compile-only evidence')
    members=p['members'];need(len(members)==23,'exact member inventory')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();need(len(infos)==23 and set(z.namelist())==set(members) and sum(i.file_size for i in infos)<=TOTAL_CAP and z.testzip() is None,'bounded actual pair inventory/CRC')
        fs={}
        for i in infos:
            n=i.filename;need(pathlib.PurePosixPath(n).name==n and not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<i.file_size<=MEMBER_CAP,'safe exact flat compiler member')
            b=z.read(i);need(members[n]=={'bytes':len(b),'sha256':sha(b)},'exact all pinned members');fs[n]=b
    need(fs['SHA256SUMS']==''.join(sha(fs[n])+'  '+n+'\n' for n in sorted(set(fs)-{'SHA256SUMS'})).encode(),'exact canonical member checksum')
    m=parse(fs['manifest.json']);need(sha(fs['manifest.json'])==p['manifest_sha256'] and m['kind']=='fixed-uniprot-j2-pair-compile-only-v1' and m['head']==p['head'] and m['tree']==p['tree'] and m['parent']==p['parent'] and m['parent_tree']==p['parent_tree'] and m['source_sha256']==p['source_sha256'] and m['source_pins']==p['source_pins'] and m['archive']==p['archive'] and all(m[k] is False for k in ('native_executed','real_data_used','performance_claim')),'exact compile-only manifest/pins/flags')
    for name in ('off','on'):
        binary=fs['uniprot-j2-'+name];need(PINS[name]==m['pair'][name]['binary']==p['pair'][name]['binary']=={'bytes':len(binary),'sha256':sha(binary)},'exact one per-mode actual binary')
        need(m['pair'][name]['mode']==int(name=='on'),'exact mode recipe')
    return fs
def select_fixed_arm(index,raw,proof_raw):
    need(type(index) is int and 0<=index<4,'fixed ABBA arm only')
    mode=ORDER[index];fs=verify_pair(raw,proof_raw)
    return {'index':index,'mode':mode,'binary_sha256':PINS[mode]['sha256'],'binary_bytes':PINS[mode]['bytes'],'binary':fs['uniprot-j2-'+mode]}
