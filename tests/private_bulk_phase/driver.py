"""CI correctness only. Do not interpret internal phase clocks as benchmark results."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import resource
import struct
import subprocess
import tempfile
import time
import zlib

MIB=1024*1024
PHASES=("setup_ns","parse_occurrence_add_ns","term_sort_id_add_ns","id_restore_lane_adds_ns",
        "so_finish_ns","os_finish_ns","rewind_index_setup_ns","dictionary_write_ns",
        "matrix_posting_add_ns","posting_finish_ns","footer_write_ns","sync_ns","publication_ns")
KEYS=("budget","input_rows","unique_rows",*PHASES,"total_ns")
def need(ok,why):
    if not ok:raise RuntimeError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def trace(stderr,mode,budget,offered,unique):
    stored=f"stored {unique} triples\n".encode()
    if mode=="off" or budget==0:
        need(stderr==stored,"unexpected untraced build stderr")
        return
    lines=stderr.splitlines(keepends=True)
    need(len(lines)==2 and lines[1]==stored,"two exact trace/stored lines")
    fields=lines[0].rstrip(b"\n").decode("ascii").split(" ")
    need(lines[0].endswith(b"\n") and fields[0]=="TB_BULK_PHASE_V1" and len(fields)==1+len(KEYS),"trace shape")
    values={}
    for field,key in zip(fields[1:],KEYS):
        need(field.startswith(key+"="),"trace key order")
        v=field[len(key)+1:]
        need(len(v)<=20 and re.fullmatch(r"0|[1-9][0-9]*",v),"noncanonical phase number")
        values[key]=int(v)
        need(values[key]<2**64,"phase integer bound")
    need((values["budget"],values["input_rows"],values["unique_rows"])==(budget*MIB,offered,unique),"exact trace counts")
    need(values["total_ns"]>0 and sum(values[k] for k in PHASES)==values["total_ns"],"phase sum")
def normalized_snapshot(path,count):
    b=bytearray(path.read_bytes())
    need(10+28+8+4+4+124<=len(b)<=16*MIB and b[:10]==b"TRIPLEBIT\x05" and b[-8:]==b"TBDISK04","snapshot format")
    u32=lambda at:struct.unpack_from("<I",b,at)[0]
    crc=lambda x:zlib.crc32(x)&0xffffffff
    f=len(b)-124
    v=struct.unpack_from("<14Q",b,f)
    end=v[0]
    need(v[1]==count and 54<=end<=f and v[2]==end,"footer bounds/count")
    need(crc(b[f:f+112])==u32(f+112) and crc(b[10:34])==u32(34) and crc(b[:end-4])==u32(end-4),"original CRC")
    expected=end
    for i,width in enumerate((5,1,4,6,3,3)):
        at,n=v[2+2*i:4+2*i]
        stride=width*8+4
        need(at==expected and n<=(f-at)//stride,"section range")
        for j in range(n):
            k=at+j*stride
            need(crc(b[k:k+stride-4])==u32(k+stride-4),"record CRC")
        expected=at+n*stride
    need(expected==f,"exact section end")
    b[10:34]=struct.pack("<QQQ",1,2,3)
    struct.pack_into("<I",b,34,crc(b[10:34]))
    struct.pack_into("<I",b,end-4,crc(b[:end-4]))
    return bytes(b)
def fixture():
    expected=set();offered=[]
    def append(s,p,o):
        row=(s,p,o);offered.append(row);expected.add(row)
    for i in range(2051):
        append(f"<urn:subject:{i%13:02d}>","<urn:p>",f"<urn:object:{i:05d}>")
    for i in range(1050):
        append(f"<urn:incoming:{i:05d}>","<urn:q>","<urn:hub>")
    for o in ('"01"^^<http://www.w3.org/2001/XMLSchema#integer>',
              '"1"^^<http://www.w3.org/2001/XMLSchema#integer>','"plain"','"hello"@en'):
        append("<urn:typed>","<urn:r>",o)
    original=tuple(offered)
    offered.extend(original[::4])
    # Deterministically mix lanes, no random runtime inputs.
    offered=offered[::2]+offered[1::2][::-1]
    need(len(expected)==3105 and len(offered)==3882,"fixture counts")
    return "".join(" ".join(r)+" .\n" for r in offered).encode(),expected
def digest_bag(rows):
    return sha("".join("\t".join(r)+"\n" for r in sorted(rows)).encode())
def inventory(root):
    result={}
    for p in sorted(root.rglob("*")):
        need(not p.is_symlink(),"unexpected symlink")
        if p.is_file():
            need(p.stat().st_size<=16*MIB,"private file bound")
            result[p.relative_to(root).as_posix()]=sha(p.read_bytes())
    return result
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("off",type=Path);ap.add_argument("on",type=Path)
    ap.add_argument("--sanitizer-on-only",action="store_true")
    args=ap.parse_args()
    need(__debug__ and not os.environ.get("PYTHONOPTIMIZE"),"unoptimized Python required")
    bins=[("off",args.off.resolve(strict=True)),("on",args.on.resolve(strict=True))]
    need(all(p.is_file() and os.access(p,os.X_OK) for _,p in bins),"exact CLI path")
    if args.sanitizer_on_only:bins=bins[1:]
    deadline=time.monotonic()+105
    data,expected=fixture()
    offered=data.count(b"\n");extra=("<urn:extra>","<urn:p>","<urn:new>")
    def limits():
        resource.setrlimit(resource.RLIMIT_CPU,(30,31))
        resource.setrlimit(resource.RLIMIT_FSIZE,(16*MIB,16*MIB))
        # ASan shadow mapping is not bounded with RLIMIT_AS. Release only.
        if not args.sanitizer_on_only:resource.setrlimit(resource.RLIMIT_AS,(1024*MIB,1024*MIB))
    with tempfile.TemporaryDirectory(prefix="bulk-correctness-") as tmp:
        work=Path(tmp)
        env={**os.environ,"TMPDIR":tmp}
        def run(bin,*argv,data=b"",failure=False):
            remain=deadline-time.monotonic()
            need(remain>0,"regression wall cap")
            # Native commands inherit the outer CI validator's owned process group.
            with tempfile.TemporaryFile(dir=work) as out,tempfile.TemporaryFile(dir=work) as err:
                r=subprocess.run([str(bin),*map(str,argv)],input=data,stdout=out,stderr=err,
                                 env=env,timeout=min(30,remain),preexec_fn=limits)
                need(out.tell()+err.tell()<=2*MIB,"combined output cap")
                out.seek(0);err.seek(0);o=out.read();e=err.read()
            if failure:
                need(r.returncode==1 and not o and e.startswith(b"triplebit: ") and e.count(b"\n")==1 and
                     b"TB_BULK_PHASE_V1" not in e and b"stored " not in e,
                     "expected one clean failure (no trace): "+repr(e[:512]))
            else:
                need(r.returncode==0,"unexpected CLI exit: "+repr(e[:512]))
            return o,e
        def exact(bin,path,rows,mem):
            o,e=run(bin,"verify",path)
            need(o==f"verified\t{len(rows)} triples\n".encode() and not e,"native verify")
            queries=[
                ("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",rows),
                ("SELECT ?o WHERE { <urn:subject:00> <urn:p> ?o }",{(o,) for s,p,o in rows if (s,p)==("<urn:subject:00>","<urn:p>")}),
                ("SELECT ?s WHERE { ?s <urn:q> <urn:hub> }",{(s,) for s,p,o in rows if (p,o)==("<urn:q>","<urn:hub>")}),
                ("SELECT ?p ?o WHERE { <urn:typed> ?p ?o }",{(p,o) for s,p,o in rows if s=="<urn:typed>"})]
            for query,want in queries:
                o,e=run(bin,"query",path,"-",*(["--memory-mib",str(mem)] if mem else []),data=query.encode())
                want_lines={"\t".join(r).encode() for r in want}
                got=o.splitlines()
                need(not e and len(got)==len(want_lines) and set(got)==want_lines and
                     (not o or o.endswith(b"\n")),"independent exact query bag: "+query)
        norms={}
        for mode,bin in bins:
            for budget in (0,1,8):
                root=work/f"{mode}-{budget}";root.mkdir();path=root/"graph.tb"
                o,e=run(bin,"build","-",path,*(["--memory-mib",str(budget)] if budget else []),data=data)
                need(not o,"build stdout")
                trace(e,mode,budget,offered,len(expected))
                exact(bin,path,expected,budget)
                if budget:
                    norm=normalized_snapshot(path,len(expected))
                    if budget in norms:need(norm==norms[budget],"cross-arm exact snapshot bytes")
                    else:norms[budget]=norm
                    if 1 in norms and 8 in norms:need(norms[1]==norms[8],"cross-budget exact snapshot bytes")
                if budget==1:
                    o,e=run(bin,"insert",path,"-","--memory-mib","1",data=(" ".join(extra)+" .\n").encode())
                    need(not o and e==b"inserted 1 triples\n","WAL append")
                    now=expected|{extra}
                    exact(bin,path,now,1)
                    before=inventory(root)
                    need(any(".wal/" in k for k in before),"committed WAL fixture absent")
                    broken=data[:data.find(b"\n")+1]+b"<urn:truncated>"
                    run(bin,"build","-",path,"--memory-mib","1",data=broken,failure=True)
                    need(inventory(root)==before,"failed build changed old base/WAL")
                    exact(bin,path,now,1)
                    need(inventory(root)==before,"read mutated old base/WAL")
        if not args.sanitizer_on_only:need(len(bins)==2 and set(norms)=={1,8},"complete cross-arm checks")
        print("PASS bulk phase correctness input_sha256="+sha(data)+" exact_rdf_sha256="+digest_bag(expected)+
              " offered="+str(offered)+" unique="+str(len(expected))+
              " normalized_sha256="+sha(norms[1])+" mode="+("sanitizer_on" if args.sanitizer_on_only else "release_pair"),flush=True)
if __name__=="__main__":main()
