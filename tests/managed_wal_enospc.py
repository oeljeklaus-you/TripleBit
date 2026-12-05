"""Real disk-full recovery for compacting managed WALs, on a dedicated 8 MiB tmpfs."""
from pathlib import Path
import os, sys, subprocess as sp
from managed_enospc import check_volume, fill
binary, volume = (Path(arg).resolve() for arg in sys.argv[1:])
check_volume(volume)
db=volume/'store'
filler=volume/'filler'
def run(args,s=None,expected=0):
 p=sp.run([binary,*args],input=s,text=True,capture_output=True,timeout=30)
 assert p.returncode==expected,(p.stdout,p.stderr)
 return p
run(['dataset-create',db])
run(['dataset-update',db,'-'],'CREATE GRAPH <urn:other>')
for i in (1,2):
 run(['dataset-update',db,'-'],
     f'INSERT DATA {{ <urn:{i}> <urn:p> <urn:o> GRAPH <urn:other> {{ <urn:{i}> <urn:p> <urn:o> }} }}')
head=(db/'HEAD').read_bytes()
expected=sorted(run(['dataset-export',db,'nquads']).stdout.splitlines())
files=set(db.iterdir())
assert len(expected)==4
fill(volume,filler)
if os.environ.get('ONE_PAGE'):
    filler_size=filler.stat().st_size
    page=os.statvfs(volume).f_frsize
    os.truncate(filler,filler_size-page)
    assert os.statvfs(volume).f_bavail==1
failed=run(['dataset-checkpoint',db,'--wal-only','--memory-mib','1'],expected=1)
assert 'No space left on device' in failed.stderr and not failed.stdout
assert head==(db/'HEAD').read_bytes()
assert sorted(run(['dataset-export',db,'nquads']).stdout.splitlines())==expected
assert files==set(db.iterdir())
filler.unlink()
assert run(['dataset-checkpoint',db,'--wal-only','--memory-mib','1']).stdout=='compacted WAL\t2 graphs\n'
assert sorted(run(['dataset-export',db,'nquads']).stdout.splitlines())==expected
assert run(['dataset-verify',db]).stdout=='verified\t2 graphs\n'
print('real ENOSPC left exact HEAD/contents; freed space, compacted both WAL chains, verified reopen')
