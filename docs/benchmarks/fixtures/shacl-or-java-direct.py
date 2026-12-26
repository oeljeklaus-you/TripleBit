"""Run the canonical Java fixture sequence with direct, pinned JDK compilation.

This environment lacks Maven and the standalone javac executable.
The existing JDK compiler module builds source/target 17, pinned local
Jackson/JUnit jars and a fresh JAR; no Maven or Java17 API-check claim.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, inspect, os, subprocess, sys, zipfile

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "tests"), str(root / "python")]
import java_sdk

deps = root.parent / "TripleBit-java-deps-pinned"
jackson = [deps / name for name in ("jackson-annotations-2.17.2.jar",
            "jackson-core-2.17.2.jar", "jackson-databind-2.17.2.jar")]
junit = deps / "junit-platform-console-standalone-6.0.3.jar"
for dep in [*jackson, junit]:
    assert hashlib.sha256(dep.read_bytes()).hexdigest() == dep.with_suffix(".jar.sha256").read_text().split()[0]
cp = os.pathsep.join(map(str, jackson))

def direct_build(writer, reader, disk_reader, classpath, sdk):
    target = sdk / "target"
    main = target / "classes"; test = target / "test-classes"
    main.mkdir(parents=True, exist_ok=True); test.mkdir(parents=True, exist_ok=True)
    flags = ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17"]
    main_sources = sorted((sdk/"src/main/java").rglob("*.java"))
    test_sources = sorted((sdk/"src/test/java").rglob("*.java"))
    subprocess.run([*flags,"-cp",cp,"-d",str(main), *map(str,main_sources)], check=True)
    subprocess.run([*flags,"-cp",os.pathsep.join([str(main),cp,str(junit)]),"-d",str(test),
                    *map(str,test_sources)], check=True)
    subprocess.run(["java",f"-Dtriplebit.writable={writer}",f"-Dtriplebit.readonly={reader}",
        f"-Dtriplebit.diskReadonly={disk_reader}","-jar",str(junit),"execute",
        "--class-path",os.pathsep.join([str(main),str(test),cp]),"--scan-class-path"],check=True)
    artifact=target/"triplebit-client-0.14.0.jar"
    with zipfile.ZipFile(artifact,"w",zipfile.ZIP_DEFLATED) as out:
        out.writestr("META-INF/MANIFEST.MF","Manifest-Version: 1.0\r\n\r\n")
        for path in sorted(main.rglob("*.class")):
            out.write(path,str(path.relative_to(main)))
    classpath.write_text(cp)
    print("Direct JDK packaged SDK", hashlib.sha256(artifact.read_bytes()).hexdigest(), flush=True)

# Preserve all actual service fixtures and sequencing in the repository
# entry point, replacing only the unavailable Maven build invocation.
source=inspect.getsource(java_sdk.run)
start=source.index('            subprocess.run(["mvn",')
end=source.index('\n\n        # Only the digest',start)
source=source[:start]+"            direct_build(writer, reader, disk_reader, classpath, sdk)"+source[end:]
java_sdk.__dict__["direct_build"]=direct_build
exec(source,java_sdk.__dict__)
with TemporaryDirectory(prefix="shacl-or-javac-adapter-") as tmp:
    helper=Path(tmp)/"javac"
    helper.write_text('''#!/bin/sh
if [ "$1" = "--release" ] && [ "$2" = "17" ]; then
  shift 2
  exec java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 "$@"
fi
exec java -m jdk.compiler/com.sun.tools.javac.Main "$@"
''')
    helper.chmod(0o700)
    os.environ["PATH"]=str(helper.parent)+os.pathsep+os.environ["PATH"]
    java_sdk.run(str((root/"build/triplebit").resolve()))
