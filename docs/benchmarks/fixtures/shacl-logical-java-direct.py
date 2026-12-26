"""Focused actual packaged shacl fixture (direct JDK; not Maven/API release check)."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, os, subprocess, sys, zipfile
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tests'),str(root/'python')]
from java_sdk import shacl_report
deps=root.parent/'TripleBit-java-deps-pinned'
jackson=[deps/n for n in ('jackson-annotations-2.17.2.jar','jackson-core-2.17.2.jar','jackson-databind-2.17.2.jar')]
junit=deps/'junit-platform-console-standalone-6.0.3.jar'
for f in [*jackson,junit]:
    assert hashlib.sha256(f.read_bytes()).hexdigest()==f.with_suffix('.jar.sha256').read_text().split()[0]
cp=os.pathsep.join(map(str,jackson))
sdk=root/'sdk/java'
with TemporaryDirectory(prefix='tb-logical-java-') as tmp:
    work=Path(tmp); classes=work/'classes'; classes.mkdir()
    subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-cp',cp,'-d',str(classes),*map(str,sorted((sdk/'src/main/java').rglob('*.java')))],check=True,timeout=120)
    tests=work/'test-classes'; tests.mkdir()
    unit_src=sdk/'src/test/java/org/triplebit/sdk/ShaclReportTest.java'
    subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-cp',
                    os.pathsep.join((str(classes),cp,str(junit))),'-d',str(tests),str(unit_src)],check=True,timeout=120)
    subprocess.run(['java','-jar',str(junit),'execute','--class-path',os.pathsep.join((str(classes),str(tests),cp)),
                    '--select-class','org.triplebit.sdk.ShaclReportTest'],check=True,timeout=60)
    artifact=work/'triplebit-client-0.14.0.jar'
    with zipfile.ZipFile(artifact,'w',zipfile.ZIP_DEFLATED) as out:
        out.writestr('META-INF/MANIFEST.MF','Manifest-Version: 1.0\r\n\r\n')
        for name in ('LICENSE','NOTICE'): out.write(root/name,'META-INF/'+name)
        for path in sorted(classes.rglob('*.class')): out.write(path,str(path.relative_to(classes)))
    with zipfile.ZipFile(artifact) as z:
        for name in ('LICENSE','NOTICE'):
            assert z.namelist().count('META-INF/'+name)==1
            assert z.read('META-INF/'+name)==(root/name).read_bytes()
    print('Direct JDK artifact',hashlib.sha256(artifact.read_bytes()).hexdigest(),'exact LICENSE and NOTICE; Maven unavailable',flush=True)
    shacl_report(str(root/'build/triplebit'),work,os.pathsep.join((str(artifact),cp)),sdk)
