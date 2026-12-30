"""Prepare fixed harmless cat metadata after external input-gate scope approval.
No native process launched and no proof fabricated.
"""
from __future__ import annotations
import argparse,os,pathlib,stat
import recovery_guard as g
import benign_input_probe as b
import benign_probe as common
import echo_protocol as echo

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--workspace',required=True);p.add_argument('--authorization-ref',required=True);p.add_argument('--source-pins-json',required=True)
    args=p.parse_args();paths=b.Paths.from_arg(args.workspace)
    pins=b.check_sources(g.unique_json(args.source_pins_json))
    g.need(pathlib.Path(__file__).resolve(strict=True)==pathlib.Path('/bench-code/prepare_input_probe_approval.py') and args.authorization_ref==b.AUTHORIZATION_REF,'external exact distinct input qualification scope')
    ci=common.ci_context();out_sha=b.output_probe(paths,pins,ci)
    g.need(not any(x.exists() or x.is_symlink() for x in (paths.proof,paths.output,paths.lock,paths.observed)),'fresh one-attempt input probe inventory')
    g.need(b.BINARY.resolve(strict=True)==b.BINARY and not b.BINARY.is_symlink(),'fixed cat')
    fd=os.open(b.BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        h,st=g.hash_fd(fd,16*g.MIB)
        g.need(stat.S_ISREG(st.st_mode) and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'actual regular executable identity')
        interp=g.elf_interp(fd).rstrip(b'\0').decode('ascii')
        g.need(os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','actual glibc version')
        g.allocator_env(os.environ,b.ALLOCATOR,'glibc 2.41')
    finally:os.close(fd)
    c=echo.EchoCell()
    x={'kind':'benign-input-gate-root-approval-v1','authorization_ref':args.authorization_ref,'scope':b.SCOPE,'one_attempt':True,'explicit_root_review':True,'ordinary_ci_exemption':'benign-input-probe-only-not-product','ci':ci,'sources':pins,'output_probe_sha256':out_sha,'binary':{'path':str(b.BINARY),'sha256':h,'size':st.st_size,'dev':st.st_dev,'ino':st.st_ino,'elf_interp':interp},'argv':b.ARGV,'allocator':{'mode':b.ALLOCATOR,'host_libc':'glibc 2.41','child_override':{'GLIBC_TUNABLES':'glibc.malloc.arena_max=1'}},'limits':b.LIMITS,'input':{'cell':c.name,'sha256':c.sha256,'bytes':len(c.stream)}}
    raw=g.canon(x)+b'\n';sha=g.sha(raw)
    g.need(b.approval_schema(raw,sha,pins)==x,'exact reviewed fixed approval schema')
    paths.proof.mkdir(mode=0o700);g.write_new(paths.approval,raw);g.need(g.read_regular(paths.approval,g.MIB,sha)==raw,'exact approval readback')
    print(sha,flush=True)
if __name__=='__main__':main()
