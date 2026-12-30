"""Fixed actual PFR source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import pfr_bundle as b
import pfr_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='6bc5c282690cbf0fd02b0f7ac24e2ce4a949a88c9f6f951678ccbdd179a2dca7'
PROVIDER_SHA='270516fb0f8665c4333ef1c687a85e46557e3833a064d597ad1568192369d56a'
LOG_SHA='1464e8a02f1c0ab82e912b685ec5b93de2ab4a6d7846d4afb2a10270d9377dcb'
SUMMARY_SHA='a545eae113198a03f527bddd899ff6776a7fd1f086878f62788ec340ed63904f'
HEAD='3dd4938222380cac29d873da165212c8a6e3ed4f'
PAIR='e1305bb2574d5617ddd21d74ce312627172498806c057f7ff8b669f9732ebec2'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52728352122 and p['job']==163191261232,'exact actual build pair immutable pins')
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
