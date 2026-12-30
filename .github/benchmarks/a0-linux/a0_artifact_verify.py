"""Strict source-specific A0 artifact verification/extraction, no native."""
import argparse,hashlib,json,os,pathlib,re,stat,zipfile
SOURCE="fa3a76797cdbb11f03817574ab6b3059dac4e541"
TREE="bf12f2018fb9ede2e9e12b1dafc928a4375340e3"
PARENT="b9ee076100a59df7f84007b4ece8507df6d12b1d"
BASE="1c937500c0a47107cddea98dbf7bafb86a2f3a6b"
BASE_TREE="05b8a6bf2f61db42254b8cb7415eeef635c61b64"
BRANCH="validation/a0-adaptive-point-1c937500"
RUN=52521187927;JOB=162509722663;ARTIFACT=18147690290
ZIP_SIZE=2483913
ZIP_SHA="f56d9058fce96815a264c3feedc00b382daef23a402f7f89fb6356d7e282c873"
NAME="a0-release-owner-pair-"+SOURCE
CORE="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp
src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp
src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp
src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
FILES={"a0-worker-off","a0-worker-on","fixture.py"}
def need(x,msg):
    if not x:raise RuntimeError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def hex64(x):return isinstance(x,str) and re.fullmatch("[0-9a-f]{64}",x) is not None
def smoke(mode):
    d=(mode.upper()+" "+" ".join(["0"]*15)+"\n").encode()
    r=[("U",1,1,b"2 0\n"),("Q",1,1,b"<urn:a>\t<urn:b>\n"),("A",1,1,b"TRUE\n"),("U",1,1,b"0 0\n"),
       ("D",1,1,d),("U",2,1,b"0 1\n"),("Q",2,0,b""),("A",2,1,b"FALSE\n"),("D",2,1,d)]
    return [{"kind":k,"seq":i,"version":v,"rows":n,"sha256":digest(b),"bytes":len(b)} for i,(k,v,n,b) in enumerate(r)]
def verify_manifest(m,files):
    need(m["kind"]=="a0-release-owner-pair-v1" and m["source"]==SOURCE and m["tree"]==TREE and
         m["parent"]==PARENT and m["base_commit"]==BASE and m["base_tree"]==BASE_TREE,"exact ancestry")
    need(m["branch"]=="refs/heads/"+BRANCH and m["run_id"]==RUN and m["same_source_macro_off_on"] is True and
         m["swar_default_both"] is True and m["timed_benchmark_executed"] is False,"same-source flags/no timing")
    need(m["core_tus"]==21 and m["compiler"]["cxx_standard"]=="202002L" and hex64(m["compiler"]["sha256"]),"compiler ABI")
    need(set(m["files"])==FILES,"manifest inventory")
    for n,p in m["files"].items():need(p=={"size":len(files[n]),"sha256":digest(files[n])},"member "+n)
    need(digest(files["fixture.py"])=="955be1afb797aa3ab94ba397d13ce352b0677846da9c278e076500ce7bf3dfdb","original 2048 model, not positive 1024")
    need(set(m["proof"])=={"off","on"},"pair inventory")
    a,b=(m["proof"][v] for v in ("off","on"))
    need(a["compile_db"]==b["compile_db"] and a["link_tokens"]==b["link_tokens"],"exact normalized TU/link")
    for p in (a,b):
        need(p["core_members"]==[pathlib.Path(s).name+".o" for s in CORE],"core order")
        need(set(p["core_objects"])==set(CORE) and all(map(hex64,p["core_objects"].values())) and hex64(p["core_sha256"]),"core hashes")
        need(sum(t.endswith("libtriplebit_core.a") for t in p["link_tokens"])==1,"one linked core")
        d=p["compile_db"]
        for src in CORE+["tests/private_adaptive_point_worker.cpp"]:
            need(sum(k.split("|",1)[0]==src for k in d)==1,"configured core/worker "+src)
        for k,x in d.items():
            need(hex64(x["sha256"]) and re.fullmatch("[0-9a-f]{40}",x["blob"]) is not None,"TU source hash")
            need(not any("TRIPLEBIT_FORCE_SCALAR_ID_DECODE" in t or "TRIPLEBIT_PRIVATE_SWAR_ID_DECODE" in t or
                         "TRIPLEBIT_PRIVATE_ADAPTIVE_POINT_INDEX" in t for t in x["tokens"]),"normalized exact macro")
        for src,blob,sha256 in [
            ("src/query/execution.cpp","dd2ee6d3f328aecbeb56ccf6e05b3cc8b2229d45","3ebe070fa2ffa0a2152909ff65dc2293443fa03d16c3078c122379571cbb4bf1"),
            ("tests/private_adaptive_point_worker.cpp","30593a5cad21d28783f97db44b878e48b2f41e53","950b97cc391bfb833a867fe237069ab63e9c5fff55986256e93651df037e7ad8")]:
            x=next(v for k,v in d.items() if k.startswith(src+"|"))
            need(x["blob"]==blob and x["sha256"]==sha256,"exact source "+src)
    for mode in ("off","on"):
        h=files["a0-worker-"+mode][:20];need(h[:6]==b"\x7fELF\x02\x01" and h[18:20]==b">\0","ELF64 x86_64")
        need(m["semantic_smoke"][mode]==smoke(mode),"independent exact semantic smoke "+mode)
    need(files["a0-worker-off"]!=files["a0-worker-on"],"distinct pair")
def inspect(path):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size==ZIP_SIZE and sha(path)==ZIP_SHA,"provider ZIP")
    with zipfile.ZipFile(path) as z:
        infos=z.infolist();names=FILES|{"manifest.json","SHA256SUMS"}
        need(len(infos)==len(names) and set(z.namelist())==names,"exact ZIP inventory")
        need(sum(i.file_size for i in infos)<=64*1024**2,"expansion bound")
        need(all(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and 0<i.file_size<=16*1024**2 for i in infos),"member bounds")
        files={i.filename:z.read(i) for i in infos}
    m=json.loads(files["manifest.json"]);verify_manifest(m,files)
    expect="".join(f"{digest(files[n])}  {n}\n" for n in sorted(set(files)-{"SHA256SUMS"})).encode()
    need(files["SHA256SUMS"]==expect,"canonical checksums")
    return files,m
def verify_extracted(art):
    f,m=inspect(art/"artifact.zip")
    need(set(p.name for p in art.iterdir())==set(f)|{"artifact.zip"},"exact extraction inventory")
    for n,b in f.items():
        p=art/n;need(p.is_file() and not p.is_symlink() and p.stat().st_size==len(b) and sha(p)==digest(b),"extracted identity "+n)
        if n.startswith("a0-worker-"):need(os.access(p,os.X_OK),"executable")
    return m
def main():
    a=argparse.ArgumentParser();a.add_argument("--zip",type=pathlib.Path,required=True);a.add_argument("--output",type=pathlib.Path,required=True);x=a.parse_args()
    need(not x.output.exists() and not x.output.is_symlink(),"fresh output")
    f,m=inspect(x.zip);x.output.mkdir(mode=0o700)
    for n,b in {**f,"artifact.zip":x.zip.read_bytes()}.items():
        p=x.output/n
        with p.open("xb") as out:out.write(b)
        p.chmod(0o500 if n.startswith("a0-worker-") else 0o400)
    need(verify_extracted(x.output)==m,"verified extraction")
    print(json.dumps({"artifact_id":ARTIFACT,"source":SOURCE,"zip_sha256":ZIP_SHA,"manifest_sha256":sha(x.output/"manifest.json"),
        "members":m["files"],"semantic_smoke":m["semantic_smoke"]},sort_keys=True))
if __name__=="__main__":main()
