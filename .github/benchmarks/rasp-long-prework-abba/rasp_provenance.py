"""Fixed actual RASP source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import rasp_bundle as b
import rasp_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='fec2c06c4c703df65172c227d67b49d1270fa78c91f07fa825a19d6bc0fb322e'
PROVIDER_SHA='a8cff64447af09e99bbe67ab4c6d88926ff9a10c835fc210e721d42a35c3a0ec'
LOG_SHA='d8c27b1a0e58b4f878b4e56c3cd89a0c103a66a08815b9fd31eda3876bd3a49b'
SUMMARY_SHA='5ce505af89db065e3945eb1b533131f628308202c781c880df0f2dd2b322bae9'
EVIDENCE_SHA='3c28dd0de6bd245088b6046d602a267fc39d1a220a9c765fd9a781bc85c5b802'
HEAD='fbd884e42b540c8e69b43726b7967aa932f94826'
PAIR='46a3e50712e29f17cafa7a44391fbe3fe6fbbb1eded714daa17a8171ec7de2a8'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52688302516 and p['job']==163058676927,'exact actual build pair immutable pins')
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
        g.need(m.is_dir() and not m.is_symlink() and {x.name for x in m.iterdir()}=={'artifact.zip','rasp_long_reader','build-proof.json','SHA256SUMS'},'exact staged pair artifact inventory')
        zips[mode]=g.read_regular(m/'artifact.zip',32*g.MIB,a['zip_sha256'])
        files={'rasp_long_reader':g.read_regular(m/'rasp_long_reader',16*g.MIB,a['binary_sha256']),'build-proof.json':g.read_regular(m/'build-proof.json',g.MIB,a['proof_sha256']),'SHA256SUMS':g.read_regular(m/'SHA256SUMS',4096,a['checksums_sha256'])}
        executable=(m/'rasp_long_reader').stat()
        g.need(len(files['rasp_long_reader'])==a['binary_size'] and executable.st_mode&0o111 and not executable.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded executable permissions and size')
        with zipfile.ZipFile(io.BytesIO(zips[mode])) as z:
            g.need(len(z.infolist())==len(files) and set(z.namelist())==set(files),'exact verified raw ZIP inventory')
            for member in z.infolist():
                g.need(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16) and not member.flag_bits&1 and member.file_size==len(files[member.filename]) and z.read(member)==files[member.filename],'exact decoded artifact member')
    e=b.verify_pair(zips,p,summary)
    g.need(e==g.unique_json(g.read_regular(CODE/'verified-pair-evidence.json',g.MIB,EVIDENCE_SHA)),'actual compile-only pair evidence independent readback')
    return True
