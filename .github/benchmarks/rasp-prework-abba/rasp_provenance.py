"""Fixed actual RASP source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import rasp_bundle as b
import rasp_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='796c1cc400c388056d91909ffd3b0fa90118d0b05f3cb6cb11e4b0fc77b02ec4'
PROVIDER_SHA='3395713719206a0d9643f2f0c618d4c1b51816bdba407b279ba223b772b8ba0f'
LOG_SHA='49b942e9377ec97f9b57bc1239fd7d4e99ccd50b2b63e02fcf9e2cc5409ac7bb'
SUMMARY_SHA='1c58ce0cd979bfc0e9e2e5d3bab9cc27d6063d69d493d8310a6d353ba353aa78'
EVIDENCE_SHA='47dcb19bd8e64b58212c0768a66217dba9ad7d48abb6da0b2acfe3584054799b'
HEAD='d5412321e219238be666982fb858563f7bd9a394'
PAIR='71b033c38963e023513c8e09c8de97a13215ce98ac8b4f3109672452288fe728'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52677007041 and p['job']==163021659815,'exact actual build pair immutable pins')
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
        g.need(m.is_dir() and not m.is_symlink() and {x.name for x in m.iterdir()}=={'artifact.zip','rasp_reader','build-proof.json','SHA256SUMS'},'exact staged pair artifact inventory')
        zips[mode]=g.read_regular(m/'artifact.zip',32*g.MIB,a['zip_sha256'])
        files={'rasp_reader':g.read_regular(m/'rasp_reader',16*g.MIB,a['binary_sha256']),'build-proof.json':g.read_regular(m/'build-proof.json',g.MIB,a['proof_sha256']),'SHA256SUMS':g.read_regular(m/'SHA256SUMS',4096,a['checksums_sha256'])}
        executable=(m/'rasp_reader').stat()
        g.need(len(files['rasp_reader'])==a['binary_size'] and executable.st_mode&0o111 and not executable.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded executable permissions and size')
        with zipfile.ZipFile(io.BytesIO(zips[mode])) as z:
            g.need(len(z.infolist())==len(files) and set(z.namelist())==set(files),'exact verified raw ZIP inventory')
            for member in z.infolist():
                g.need(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16) and not member.flag_bits&1 and member.file_size==len(files[member.filename]) and z.read(member)==files[member.filename],'exact decoded artifact member')
    e=b.verify_pair(zips,p,summary)
    g.need(e==g.unique_json(g.read_regular(CODE/'verified-pair-evidence.json',g.MIB,EVIDENCE_SHA)),'actual compile-only pair evidence independent readback')
    return True
