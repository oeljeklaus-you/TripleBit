"""Opt-in cold GC size qualification from compacted benchmark fixtures.

Pass an unused output directory, exact CLI, and an existing bench-large-after
directory. Only the new scratch copies are modified.
"""
import hashlib,json,pathlib,shutil,subprocess,sys
root=pathlib.Path(sys.argv[1]).resolve()
bin=pathlib.Path(sys.argv[2]).resolve()
source=pathlib.Path(sys.argv[3]).resolve()
def run(*args):
 p=subprocess.run([bin,*map(str,args)],capture_output=True,timeout=120)
 assert p.returncode==0,(args,p.stderr)
 return p.stdout
def obj(*args):return json.loads(run(*args))
root.mkdir()
for n in (1,64):shutil.copytree(source/f'segments-{n}',root/f'segments-{n}')
live=root/'segments-64'
run('dataset-vacuum',live)
def files():return {x.name:x.stat().st_size for x in live.iterdir() if x.is_file() and not x.is_symlink()}
before=files()
head=(live/'HEAD').read_bytes()
status=obj('dataset-write-receipt-segment-status',live)
token=status['receipt_usage']['version']
rdf_before=hashlib.sha256(run('dataset-export',live,'nquads')).hexdigest()
args=('dataset-vacuum',live,'--expect-version',token,'--reclaim-cold','--verify-before-exclusive')
preview=obj(*args,'--dry-run')
assert files()==before and (live/'HEAD').read_bytes()==head
removed=int(run(*args).decode().split()[1])
after=files()
missing={n:s for n,s in before.items() if n not in after}
assert removed==len(missing)==preview['reclaimable_files']==preview['reclaimable_cold_files']
assert sum(missing.values())==preview['reclaimable_logical_bytes']==preview['reclaimable_cold_logical_bytes']
assert all(n.startswith('cold-receipt-') for n in missing)
assert (live/'HEAD').read_bytes()==head and status==obj('dataset-write-receipt-segment-status',live)
assert hashlib.sha256(run('dataset-export',live,'nquads')).hexdigest()==rdf_before
assert obj(*args,'--dry-run')['reclaimable_cold_files']==0
print(json.dumps({'source': '4096 real historical receipts after 64-to-1 compaction',
                  'before_cold_files':sum(n.startswith('cold-receipt-') for n in before),
                  'after_cold_files':sum(n.startswith('cold-receipt-') for n in after),
                  'preview':preview,'removed':removed,'rdf_sha256':rdf_before},indent=2))
