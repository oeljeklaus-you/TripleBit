"""Fixed actual BFC source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import bfc_bundle as b
import bfc_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='f940209fd145da7d20a731f1d3503884b3456efb9b2e56f9f5e074e1a83af707'
PROVIDER_SHA='40ebc21c07bf7ab7bc01569d3b70153cc0512eb0fcb93d43018d7f72394c88aa'
LOG_SHA='cbe343a9141ada0e5d60c0178ed13df1f86bfd24f4561b97ff4842c3e5024f73'
SUMMARY_SHA='3700ee9f08254c58cdf4f4e73ec0a5a31d05fdc8c148b062962bccdd4012160a'
EVIDENCE_SHA='0fbb11179245aea76c391dc6a5df46c69876124070e0743b07290442b66415ff'
HEAD='52d377fd25b892405fd94dbee268cf5590edd3d6'
PAIR='f05fa322228f284cd06a3b1faff7cc8f9957a05f80524953b0d29937ed60e897'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52691038238 and p['job']==163067642451,'exact actual build pair immutable pins')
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
        g.need(m.is_dir() and not m.is_symlink() and {x.name for x in m.iterdir()}=={'artifact.zip','bfc_long_counter','build-proof.json','SHA256SUMS'},'exact staged pair artifact inventory')
        zips[mode]=g.read_regular(m/'artifact.zip',32*g.MIB,a['zip_sha256'])
        files={'bfc_long_counter':g.read_regular(m/'bfc_long_counter',16*g.MIB,a['binary_sha256']),'build-proof.json':g.read_regular(m/'build-proof.json',g.MIB,a['proof_sha256']),'SHA256SUMS':g.read_regular(m/'SHA256SUMS',4096,a['checksums_sha256'])}
        executable=(m/'bfc_long_counter').stat()
        g.need(len(files['bfc_long_counter'])==a['binary_size'] and executable.st_mode&0o111 and not executable.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded executable permissions and size')
        with zipfile.ZipFile(io.BytesIO(zips[mode])) as z:
            g.need(len(z.infolist())==len(files) and set(z.namelist())==set(files),'exact verified raw ZIP inventory')
            for member in z.infolist():
                g.need(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16) and not member.flag_bits&1 and member.file_size==len(files[member.filename]) and z.read(member)==files[member.filename],'exact decoded artifact member')
    e=b.verify_pair(zips,p,summary)
    g.need(e==g.unique_json(g.read_regular(CODE/'verified-pair-evidence.json',g.MIB,EVIDENCE_SHA)),'actual compile-only pair evidence independent readback')
    return True
