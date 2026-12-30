"""Fixed actual BFC source/build verifier for reviewed future adapter; no native launch."""
import pathlib,stat
import recovery_guard as g
import bfc_bundle as b
import bfc_source_ci as s
CODE=pathlib.Path('/bench-code')
PINS_SHA='3cf4e2a9017a904513342553b525156e06289b08d3fed5061b18f0c4681ff2ae'
PROVIDER_SHA='19ab16d68ea3f27d4c81f25c274185f622febe58a3a10328216af584bb435b06'
LOG_SHA='ee4f75e4006a23f34ec7fb5b2239f5f2aed7bb6d8bee1fc1664a968a5d37f978'
SUMMARY_SHA='7f9207eea7d02069ab0d6ccce11179d9b9026dc3170b833306f2df2fd12f46f3'
EVIDENCE_SHA='7816d45c987c32d5cb9862c7bdee52856ad1e5f043f15c92f2859451f43f87ca'
HEAD='55e3f6a0b8f83ad2990ca1f722098c205251e0ef'
PAIR='9db2368bec42b44bba58af790e33f32c76cbd5c9b00921d8db0e5cecfe3aa66b'
def pins():
    p=g.unique_json(g.read_regular(CODE/'actual-pins.json',g.MIB,PINS_SHA))
    g.need(p['head']==HEAD and p['tree']==b.CANDIDATE_TREE and p['pair']==PAIR and p['compiler_log_sha256']==LOG_SHA and p['run']==52679983928 and p['job']==163031468902,'exact actual build pair immutable pins')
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
        g.need(m.is_dir() and not m.is_symlink() and {x.name for x in m.iterdir()}=={'artifact.zip','bfc_counter','build-proof.json','SHA256SUMS'},'exact staged pair artifact inventory')
        zips[mode]=g.read_regular(m/'artifact.zip',32*g.MIB,a['zip_sha256'])
        files={'bfc_counter':g.read_regular(m/'bfc_counter',16*g.MIB,a['binary_sha256']),'build-proof.json':g.read_regular(m/'build-proof.json',g.MIB,a['proof_sha256']),'SHA256SUMS':g.read_regular(m/'SHA256SUMS',4096,a['checksums_sha256'])}
        executable=(m/'bfc_counter').stat()
        g.need(len(files['bfc_counter'])==a['binary_size'] and executable.st_mode&0o111 and not executable.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded executable permissions and size')
        with zipfile.ZipFile(io.BytesIO(zips[mode])) as z:
            g.need(len(z.infolist())==len(files) and set(z.namelist())==set(files),'exact verified raw ZIP inventory')
            for member in z.infolist():
                g.need(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16) and not member.flag_bits&1 and member.file_size==len(files[member.filename]) and z.read(member)==files[member.filename],'exact decoded artifact member')
    e=b.verify_pair(zips,p,summary)
    g.need(e==g.unique_json(g.read_regular(CODE/'verified-pair-evidence.json',g.MIB,EVIDENCE_SHA)),'actual compile-only pair evidence independent readback')
    return True
