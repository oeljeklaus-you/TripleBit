"""Static exact archive validation. No native launch or provider admission."""
import io,hashlib,json,re,stat,zipfile
from pathlib import Path
def sha(x):return hashlib.sha256(x).hexdigest()
def need(v,why):
    if not v:raise ValueError(why)
NAME='triplebit_physical_v1a_pair_bench'
MODES=('off','on')
MEMBERS={'pair.json'}|{m+'/'+f for m in MODES for f in ('SHA256SUMS','manifest.json',NAME,'execution-machine.txt','execution-symbols.txt')}
def validate(raw,plan):
    a=plan['artifact']
    need(type(raw) is bytes and 0<len(raw)<=32*1024**2 and len(raw)==a['size'] and sha(raw)==a['sha256'],'exact live provider archive size and hash')
    need(set(plan['files'])==MEMBERS,'exact 11 pinned files')
    out={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(MEMBERS) and set(z.namelist())==MEMBERS,'exact safe archive inventory')
        for i in z.infolist():
            pin=plan['files'][i.filename]
            need(not i.is_dir() and stat.S_ISREG(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*1024**2 and i.file_size==pin['size'],'exact regular bounded member')
            b=z.read(i);need(len(b)==pin['size'] and sha(b)==pin['sha256'],'exact raw member')
            if not i.filename.endswith(('execution-symbols.txt','execution-machine.txt')):
                out[i.filename]=b
    pair=json.loads(out['pair.json'])
    need(pair['source']==plan['source'] and pair['runtime_executed'] is False and pair['previous_off_core_exact'] is True and pair['differing_core_objects']==['src/query/execution.cpp'],'exact build-only pair')
    modes={}
    for m in MODES:
        pre=m+'/'
        manifest=out[pre+'manifest.json'];bin_=out[pre+NAME];a=json.loads(manifest);modes[m]=a
        need(a['source']==pair['source'] and pair[m+'_manifest_sha256']==sha(manifest) and a['mode']==m and a['runtime_executed'] is False and a['previous_off_core_exact'] is True and a['binary_sha256']==sha(bin_) and a['binary_bytes']==len(bin_),'exact pinned binary/manifest')
        need(bin_[:6]==b'\x7fELF\x02\x01' and bin_[18:20]==b'>\0','actual x86_64 ELF')
        need(a['execution_object_static']=={'symbols':plan['files'][pre+'execution-symbols.txt']['sha256'],'machine':plan['files'][pre+'execution-machine.txt']['sha256']},'exact static machine proof')
        need(out[pre+'SHA256SUMS']==''.join(plan['files'][pre+name]['sha256']+'  '+name+'\n' for name in ('manifest.json',NAME,'execution-symbols.txt','execution-machine.txt')).encode(),'all exact checksums')
    off,on=modes['off'],modes['on']
    for key in ('source','compiler_version','compiler_sha256','archiver_sha256','ranlib_sha256','core_archive_links','helper_repo_dependencies','compile_controls','link_controls','helper_object_sha256','needed_libraries','elf_header'):
        need(off[key]==on[key],'pair same '+key)
    need(len(off['core_object_sha256'])==len(on['core_object_sha256'])==21 and set(off['core_object_sha256'])==set(on['core_object_sha256']) and {k for k in off['core_object_sha256'] if off['core_object_sha256'][k]!=on['core_object_sha256'][k]}=={'src/query/execution.cpp'},'only execution object differs')
    need(off['feature_sources']==[] and len(on['feature_sources'])==21 and set(on['feature_sources'])==set(on['core_object_sha256']),'uniform mode-only feature')
    need(off['archive_sha256']=='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde' and on['archive_sha256']=='4472b0fdfbfce4af0227af8b88f1f18bc3a7feee3e31524dc32e93392e7dc4b2' and off['compiler_sha256']=='1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769','actual exact previous core/archive/compiler')
    # Return materializable bounded small subset: static tapes verified from ZIP,
    # but never copied into native input and not retained in memory.
    return out
