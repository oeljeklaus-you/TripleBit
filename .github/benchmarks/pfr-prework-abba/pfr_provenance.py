"""Fixed actual PFR source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import pfr_bundle as b
import pfr_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='3e0c60b2aef07a1160b8a34af9d27967171f803135719bef17742b60dcee56b7'
PROVIDER_SHA='22292970931f9a7cdfc8a3ad50081c4c333d0b83456147de9a5101a843f194e5'
LOG_SHA='5c9081492f3ce3ee88a1020b0e67823f99a94b1ce6b07129aae33574423e69b7'
SUMMARY_SHA='de3b9be2dbfb9239f4104d47209f76ccdb9103dbe0fcb1f77944e02596636701'
HEAD='5e431f50ee5cadde1f61f389645dc0f96370132b'
PAIR='8476e1ffd376a8ac389b13a4c2444ae2ef1c34053f90bae27492cb9e9f02eaa0'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52735248458 and p['job']==163214585056,'exact actual build pair immutable pins')
    return p
def verify_source():
    g.need(s.validate(lambda n,h:g.read_regular(CODE/n,g.MIB,h)) is True,'exact source ordinary and optional CTS gate')
    return True
def verify_bundle(directory):
    d=pathlib.Path(directory);p=pins()
    g.need(d.is_dir() and not d.is_symlink() and d.resolve(strict=True)==d and {x.name for x in d.iterdir()}=={'off','on'},'exact isolated fixed pair input')
    provider=g.unique_json(g.read_regular(CODE/'provider.json',g.MIB,PROVIDER_SHA))
    log=g.read_regular(CODE/'compiler.log',g.MIB,LOG_SHA)
    summary=g.unique_json(g.read_regular(CODE/'actual-compiler-summary.json',g.MIB,SUMMARY_SHA))
    rows=[g.unique_json(x.split('Z ',1)[1].encode()) for x in log.decode().splitlines() if '"pair_evidence_sha256"' in x and '"native_execution":false' in x]
    g.need(rows==[summary] and b.exact_provider(provider['run'],provider['jobs'],provider['artifacts'],p) is True,'actual independent compiler log and exact provider')
    zips={}
    import zipfile,io
    for mode,a in p['artifacts'].items():
        m=d/mode
        g.need(m.is_dir() and not m.is_symlink() and {x.name for x in m.iterdir()}=={'artifact.zip','pfr_counter','build-proof.json','SHA256SUMS'},'exact staged pair artifact inventory')
        zips[mode]=g.read_regular(m/'artifact.zip',32*g.MIB,a['zip_sha256'])
        files={'pfr_counter':g.read_regular(m/'pfr_counter',16*g.MIB,a['binary_sha256']),'build-proof.json':g.read_regular(m/'build-proof.json',g.MIB,a['proof_sha256']),'SHA256SUMS':g.read_regular(m/'SHA256SUMS',4096,a['checksums_sha256'])}
        executable=(m/'pfr_counter').stat()
        g.need(len(files['pfr_counter'])==a['binary_size'] and executable.st_mode&0o111 and not executable.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded executable permissions and size')
        with zipfile.ZipFile(io.BytesIO(zips[mode])) as z:
            g.need(len(z.infolist())==len(files) and set(z.namelist())==set(files),'exact verified raw ZIP inventory')
            for member in z.infolist():
                g.need(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16) and not member.flag_bits&1 and member.file_size==len(files[member.filename]) and z.read(member)==files[member.filename],'exact decoded artifact member')
    e=b.verify_pair(zips,p,summary)
    g.need(g.sha(g.canon(e))==PAIR,'actual exact canonical pair evidence digest from the original separately verified ZIPs')
    return True
