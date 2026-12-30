"""Fixed actual P1-N1 source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import p1_n1_bundle as b
import p1_n1_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='2f05c327f603ccefb0e91187c5734cb1cab58a459ce7bc790589d914e34e054c'
PROVIDER_SHA='a62e8cf9c91defca75fee31732ae6e892e0f8f58d0281514d894bdc1e47dcba2'
LOG_SHA='79075ac351cd3789564cf24fe39fdd6409946ea7fd3cb25d0916e972ddf370a6'
SUMMARY_SHA='de12550511ca9a3d7d9eea16f031a62c1a984037dc8eaf6a33628e03ca18d8a4'
EVIDENCE_SHA='c7fd6ca199048ba5a0e43de1917f8b30135cf67a5c7adcad561628a1b4c7cdd4'
HEAD='76492a850b68e526b9fd3bd8842e0f6c8803aab0'
PAIR='d180999cb0e69ab1c4bd1bf39703039557a8b81942bacdfed781c12e0dab7cfc'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52671070882 and p['job']==163002257335,'exact actual build pair immutable pins')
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
        g.need(m.is_dir() and not m.is_symlink() and {x.name for x in m.iterdir()}=={'artifact.zip','p1_n1','build-proof.json','SHA256SUMS'},'exact staged pair artifact inventory')
        zips[mode]=g.read_regular(m/'artifact.zip',32*g.MIB,a['zip_sha256'])
        files={'p1_n1':g.read_regular(m/'p1_n1',16*g.MIB,a['binary_sha256']),'build-proof.json':g.read_regular(m/'build-proof.json',g.MIB,a['proof_sha256']),'SHA256SUMS':g.read_regular(m/'SHA256SUMS',4096,a['checksums_sha256'])}
        executable=(m/'p1_n1').stat()
        g.need(len(files['p1_n1'])==a['binary_size'] and executable.st_mode&0o111 and not executable.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded executable permissions and size')
        with zipfile.ZipFile(io.BytesIO(zips[mode])) as z:
            g.need(len(z.infolist())==len(files) and set(z.namelist())==set(files),'exact verified raw ZIP inventory')
            for member in z.infolist():
                g.need(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16) and not member.flag_bits&1 and member.file_size==len(files[member.filename]) and z.read(member)==files[member.filename],'exact decoded artifact member')
    e=b.verify_pair(zips,p,summary)
    g.need(e==g.unique_json(g.read_regular(CODE/'verified-pair-evidence.json',g.MIB,EVIDENCE_SHA)),'actual compile-only pair evidence independent readback')
    return True
