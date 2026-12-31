"""Read-only bounded receipt artifact gate. Never upload corpus or binary bytes."""
import os,pathlib,stat
import recovery_guard as g
import expiry_chain as expiry
import river_offline_verify as offline
import historical_external_review as external

def allowed():
    root={'corpus-provider.json','corpus-provider-sha.txt',external.NAME,'transport-receipt.json','opaque-owner.json','batch-intent.json','transport-cleanup.json','batch-observed.json'}|{n for n,_ in expiry.PRE[:12]}
    arm=offline.required_receipts()|{'container.stdout','container.stderr','container-return.json','independent-arm-verification.json'}
    leaves=root|{'arm'+str(i)+'/'+n for i in range(1) for n in arm}
    dirs={p.as_posix() for n in leaves for p in pathlib.PurePosixPath(n).parents if p!=pathlib.PurePosixPath('.')}
    return leaves,dirs

def inspect(root):
    g.need(stat.S_ISDIR(root.lstat().st_mode),'actual ordinary receipt artifact root')
    allowed_leaves,allowed_dirs=allowed();seen=set();total=0
    def fail(error):raise error
    for directory,dirs,files in os.walk(root,followlinks=False,onerror=fail):
        for n in dirs:
            p=pathlib.Path(directory)/n;r=p.relative_to(root).as_posix()
            g.need(r in allowed_dirs and stat.S_ISDIR(p.lstat().st_mode),'only exact ordinary receipt directories, no symlink')
        for n in files:
            p=pathlib.Path(directory)/n;r=p.relative_to(root).as_posix();a=p.lstat()
            g.need(r in allowed_leaves and r not in seen and stat.S_ISREG(a.st_mode) and stat.S_IMODE(a.st_mode)==0o400 and 0<=a.st_size<=g.MIB,'only exact immutable bounded receipt file, no corpus or payload')
            seen.add(r);total+=a.st_size
            g.need(total<=g.SCRATCH_MAX,'original conservative retained workspace cap')
    g.need(bool(seen),'at least one bounded receipt, no empty artifact')
    return len(seen),total

if __name__=='__main__':
    import sys
    g.need(len(sys.argv)==1,'fixed evidence artifact gate only')
    root=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'j2-raw-evidence'
    count,total=inspect(root);print('BOUNDED_RIVERBENCH_TYPED_RECEIPTS_ONLY',count,total)
