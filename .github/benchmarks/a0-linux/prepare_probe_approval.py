"""Create the exact run-specific approval record after external CI authorization.

This tool only reads fixed source/binary metadata; it never starts a process.
The caller must independently pin the reviewed sources and approved scope before
invocation. It cannot grant authorization or produce a qualification result.
"""
from __future__ import annotations
import argparse, os, pathlib, stat
import benign_probe as b
import recovery_guard as g

def main():
    p=argparse.ArgumentParser(description='Prepare exact authorized fixed sleep3 metadata, no execution')
    p.add_argument('--workspace',required=True)
    p.add_argument('--authorization-ref',required=True)
    p.add_argument('--guard-sha256',required=True)
    p.add_argument('--launcher-sha256',required=True)
    a=p.parse_args();paths=b.Paths.from_arg(a.workspace)
    source=pathlib.Path(__file__).resolve(strict=True)
    g.need(source==pathlib.Path('/bench-code/prepare_probe_approval.py') and pathlib.Path(g.__file__).resolve(strict=True)==source.with_name('recovery_guard.py') and pathlib.Path(b.__file__).resolve(strict=True)==source.with_name('benign_probe.py'),'exact sibling source paths')
    g.need(os.statvfs(source.parent).f_flag&os.ST_RDONLY,'actual read-only source mount')
    g.need(a.authorization_ref==b.AUTHORIZATION_REF and a.guard_sha256==b.GUARD_SHA and g.shape(a.launcher_sha256),'explicit externally reviewed probe scope/source pins')
    g.read_regular(pathlib.Path(g.__file__),g.MIB,a.guard_sha256)
    g.read_regular(pathlib.Path(b.__file__),g.MIB,a.launcher_sha256)
    ci=b.ci_context()
    g.need(not paths.proof.exists() and not paths.proof.is_symlink() and not paths.output.exists() and not paths.output.is_symlink() and not paths.lock.exists() and not paths.lock.is_symlink() and not (paths.workspace/'gate-probe-observed.json').exists(),'fresh approval inventory')
    g.need(b.BINARY.resolve(strict=True)==b.BINARY and not b.BINARY.is_symlink(),'fixed non-symlink benign path')
    fd=os.open(b.BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        h,st=g.hash_fd(fd,16*g.MIB)
        g.need(stat.S_ISREG(st.st_mode) and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'actual regular executable')
        interp=g.elf_interp(fd).rstrip(b'\0').decode('ascii')
        g.need(os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','exact glibc version')
        g.allocator_env(os.environ,b.ALLOCATOR,'glibc 2.41')
    finally:os.close(fd)
    x={'kind':'benign-gate-only-root-approval-v1','scope':b.SCOPE,'one_attempt':True,'authorization_ref':a.authorization_ref,'ci':ci,'explicit_root_review':True,'guard_sha256':a.guard_sha256,'launcher_sha256':a.launcher_sha256,'ordinary_ci_exemption':'benign-probe-only-not-product','binary':{'path':str(b.BINARY),'sha256':h,'size':st.st_size,'dev':st.st_dev,'ino':st.st_ino,'elf_interp':interp},'argv':list(b.ARGV),'allocator':{'mode':b.ALLOCATOR,'host_libc':'glibc 2.41','child_override':{'GLIBC_TUNABLES':'glibc.malloc.arena_max=1'}},'limits':b.LIMITS}
    raw=g.canon(x)+b'\n';digest=g.sha(raw)
    g.need(b.approval_schema(raw,digest,a.launcher_sha256)==x,'exact public approval schema')
    paths.proof.mkdir(mode=0o700)
    g.write_new(paths.approval,raw)
    g.need(g.read_regular(paths.approval,g.MIB,digest)==raw,'exact approval record readback')
    print(digest,flush=True)

if __name__=='__main__':main()
