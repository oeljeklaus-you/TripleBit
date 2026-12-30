"""Fixed actual BRA source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import bra_bundle as b
import bra_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='39ac29e3f62b6412d9281eeecd938e8c7fc7b011038fd523e0decffa9ae0da70'
PROVIDER_SHA='32c59c685697e26a7553fa95320038faa751ec99d7ce3e8951b26d06fdb70335'
LOG_SHA='7dce99f741526e31c7161628759a09cbce47e86251b647e96d0df11e3bfe7ac1'
SUMMARY_SHA='6e7a07a1a951f934562a5dfefc751acd7b5c63bd62a35bfb0a31f7281ac73ad4'
HEAD='a1b7b31d6555f0efcac52409ecb86638b4bed472'
PAIR='f994b3efa8c0f6925fc8f543f4fc163449c4322cf749b4a317f7931e11a29046'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52716520797 and p['job']==163151449161,'exact actual build pair immutable pins')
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
        g.need(m.is_dir() and not m.is_symlink() and {x.name for x in m.iterdir()}=={'artifact.zip','bra_counter','build-proof.json','SHA256SUMS'},'exact staged pair artifact inventory')
        zips[mode]=g.read_regular(m/'artifact.zip',32*g.MIB,a['zip_sha256'])
        files={'bra_counter':g.read_regular(m/'bra_counter',16*g.MIB,a['binary_sha256']),'build-proof.json':g.read_regular(m/'build-proof.json',g.MIB,a['proof_sha256']),'SHA256SUMS':g.read_regular(m/'SHA256SUMS',4096,a['checksums_sha256'])}
        executable=(m/'bra_counter').stat()
        g.need(len(files['bra_counter'])==a['binary_size'] and executable.st_mode&0o111 and not executable.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded executable permissions and size')
        with zipfile.ZipFile(io.BytesIO(zips[mode])) as z:
            g.need(len(z.infolist())==len(files) and set(z.namelist())==set(files),'exact verified raw ZIP inventory')
            for member in z.infolist():
                g.need(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16) and not member.flag_bits&1 and member.file_size==len(files[member.filename]) and z.read(member)==files[member.filename],'exact decoded artifact member')
    e=b.verify_pair(zips,p,summary)
    g.need(g.sha(g.canon(e))==PAIR,'actual exact canonical pair evidence digest from the original separately verified ZIPs')
    return True
