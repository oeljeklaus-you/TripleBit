"""Model-only qualifier controls. Never launch compiler/native program."""
import json
import os
import subprocess
import sys
from pathlib import Path
import runpy
import tempfile
m=runpy.run_path(str(Path(__file__).with_name("qualify.py")))
g=m["compile_control"].__globals__
def reject(fn):
    try:fn()
    except RuntimeError:return
    raise AssertionError("mutant accepted")
def arrange(src,build,compiler,mode,db,links=True):
    helper=g["WRITER"];target=g["W0"]
    build.mkdir();(build/"CMakeFiles"/(target+".dir")/"tests/w0_benchmark").mkdir(parents=True)
    (build/"libtriplebit_core.a").write_bytes(b"model")
    (build/target).write_bytes(b"model")
    (build/"CMakeFiles"/(target+".dir")/(helper+".o")).write_bytes(b"model")
    (build/"compile_commands.json").write_text(json.dumps(db))
    args=[str(compiler)]+([g["MACRO"]] if mode=="on" else [])+["-O3","-DNDEBUG",
         "CMakeFiles/"+target+".dir/"+helper+".o","-o",target,"libtriplebit_core.a"]
    (build/"CMakeFiles"/(target+".dir")/"link.txt").write_text(" ".join(args))
with tempfile.TemporaryDirectory(prefix="frozen-source-model-") as td:
    root=Path(td);src=root/"source";src.mkdir();compiler=root/"fake-cxx";compiler.write_bytes(b"never executed")
    expected=set(g["CORE"])|g["BENCH"]|{"src/cli/main.cpp",g["WRITER"]}
    assert len(expected)==28
    for n in expected:
        p=src/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("// inert source model\n")
    def db(build,mode):
        return [{"file":str(src/n),"directory":str(build),"command":" ".join(
          [str(compiler)]+([g["MACRO"]] if mode=="on" else [])+
          ["-I"+str(src/"include"),"-O3","-DNDEBUG","-std=c++20","-c",str(src/n),"-o","o/"+n+".o"])}
          for n in sorted(expected)]
    results={};links={};builds={}
    for mode in ("off","on"):
        b=root/mode;builds[mode]=b;d=db(b,mode);arrange(src,b,compiler,mode,d)
        results[mode]=g["compile_control"](src,b,mode,compiler,g["WRITER"])
        links[mode]=g["link_control"](b,g["W0"],g["WRITER"],mode)
    assert results["off"]==results["on"] and links["off"]==links["on"]
    b=builds["on"];p=b/"compile_commands.json"
    good=db(b,"on")
    for mutate in ("missing-macro","extra-macro","wrong-flag","duplicate-tu","missing-tu"):
        d=json.loads(json.dumps(good))
        if mutate=="missing-macro":d[0]["command"]=d[0]["command"].replace(g["MACRO"],"")
        elif mutate=="extra-macro":d[0]["command"]+=" "+g["MACRO"]
        elif mutate=="wrong-flag":d[0]["command"]=d[0]["command"].replace("-O3","-O2")
        elif mutate=="duplicate-tu":d.append(d[0])
        else:d.pop()
        p.write_text(json.dumps(d));reject(lambda:g["compile_control"](src,b,"on",compiler,g["WRITER"]))
    p.write_text(json.dumps(good));assert g["compile_control"](src,b,"on",compiler,g["WRITER"])==results["on"]
    p=b/"CMakeFiles"/(g["W0"]+".dir")/"link.txt";good=p.read_text()
    for bad in (good.replace(g["MACRO"],""),good+" libtriplebit_core.a",good.replace("-o "+g["W0"],"-o libtriplebit_core.a")):
        p.write_text(bad);reject(lambda:g["link_control"](b,g["W0"],g["WRITER"],"on"))
    p.write_text(good);assert g["link_control"](b,g["W0"],g["WRITER"],"on")==links["on"]
with tempfile.TemporaryDirectory(prefix="frozen-readonly-source-model-") as td:
    temp=Path(td).resolve();src=temp/"source";src.mkdir();f=src/"mod.py";f.write_text("value=17\n")
    before=g["leaves"](src);mode=f.stat().st_mode&0o777;root_mode=src.stat().st_mode&0o777
    oldtemp=os.environ.get("RUNNER_TEMP");os.environ["RUNNER_TEMP"]=str(temp)
    try:
        # Exactly the failure mechanism: -I ignores inherited Python env.
        cmd=[sys.executable,"-I","-c","import sys; sys.path.insert(0,sys.argv[1]); import mod; assert mod.value==17",str(src)]
        with g["read_only_source"](src):
            assert not os.access(src,os.W_OK) and not os.access(f,os.W_OK)
            subprocess.run(cmd,check=True,timeout=10,env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"})
            assert not list(src.rglob("*.pyc"))
            g["prove_source_unchanged"](src,before,"model protected source")
        assert (f.stat().st_mode&0o777)==mode and (src.stat().st_mode&0o777)==root_mode
        g["prove_source_unchanged"](src,before,"model restored permissions")
        try:
            with g["read_only_source"](src):
                assert not os.access(f,os.W_OK)
                raise ValueError("synthetic test failure")
        except ValueError:pass
        assert (f.stat().st_mode&0o777)==mode and (src.stat().st_mode&0o777)==root_mode
        g["prove_source_unchanged"](src,before,"model restored permissions after exception")
        # Test additions, removals and byte modifications all fail closed.
        extra=src/"unexpected";extra.write_bytes(b"x")
        reject(lambda:g["prove_source_unchanged"](src,before,"model addition"));extra.unlink()
        original=f.read_bytes();f.write_bytes(b"drift")
        reject(lambda:g["prove_source_unchanged"](src,before,"model change"));f.write_bytes(original)
        f.unlink();reject(lambda:g["prove_source_unchanged"](src,before,"model removal"));f.write_bytes(original)
        g["prove_source_unchanged"](src,before,"model restored source")
    finally:
        if oldtemp is None:os.environ.pop("RUNNER_TEMP",None)
        else:os.environ["RUNNER_TEMP"]=oldtemp
print("PASS model-only exact macro control: compile OFF/ON 2 positive, 5 rejected; link 2 positive, 3 rejected; protected isolated Python import and exact full-tree gate 3 rejected. No native/compiler.")
