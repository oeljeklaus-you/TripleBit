"""Generate only the concrete envelope under reviewed branch workflow scope."""
import pathlib,os,stat
import recovery_guard as g
import prework_guard as h
import benign_probe as normal
import prework_probe as p
import prepare_benign_input as provider
import live_expiry as expiry
LAUNCHER_SHA='aebaf396947a9ed7eb76103daf240a4336c6f88de66295c35366be80de968727'
OBSERVER_SHA='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
def main():
    g.need(os.environ.get("GITHUB_REF")=="refs/heads/validation/kernel-exit-stop-benign-renewal-20270101-v2","exact separately reviewed first-created harmless-only ref")
    expiry.require_live('arm')
    ci=normal.ci_context();g.need(ci['job']=='kernel-exit-stop-benign','exact reviewed isolated benign job')
    w=p.Paths.from_arg('/bench');g.need(p.source_pins(LAUNCHER_SHA) is True and not w.proof.exists() and not w.output.exists() and not w.lock.exists(),'exact source and fresh one-time scope')
    fd=os.open(p.BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        digest,st=g.hash_fd(fd,16*g.MIB);interp=g.elf_interp(fd).rstrip(b'\0').decode('ascii')
        g.need((digest,st.st_size)==provider.MEMBERS['benign_prework'] and stat.S_ISREG(st.st_mode) and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID) and interp=='/lib64/ld-linux-x86-64.so.2','exact actual pinned ELF')
    finally:os.close(fd)
    x={'kind':'benign-prework-kernel-exit-root-approval-v1','one_attempt':True,'authorization_ref':p.AUTH_REF,'scope':p.SCOPE,'ci':ci,'explicit_root_review':True,'base_guard_sha256':p.BASE_SHA,'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':LAUNCHER_SHA,'source_sha256':p.SOURCE_SHA,'build_proof_sha256':provider.MEMBERS['build-proof.json'][0],'binary':{'path':str(p.BINARY),'sha256':digest,'size':st.st_size,'dev':st.st_dev,'ino':st.st_ino,'elf_interp':interp},'build_artifact':{'run_id':provider.RUN,'job_id':provider.JOB,'head_sha':provider.BUILD_HEAD,'job_name':'benign-build-only','artifact_id':provider.ARTIFACT,'zip_sha256':provider.ZIP_SHA,'zip_size':3873},'argv':p.ARGV,'allocator':{'mode':'single-arena','host_libc':'glibc 2.41','child_override':{'GLIBC_TUNABLES':'glibc.malloc.arena_max=1'}},'limits':p.LIMITS,'protocol':h.PREWORK_PROTOCOL,'ordinary_ci_exemption':'benign-prework-only-not-product'}
    raw=g.canon(x)+b'\n';sha=g.sha(raw);g.need(p.approval_schema(raw,sha,LAUNCHER_SHA)==x and p.validate_artifact_zip(w.input,x) is True,'exact approved static artifact and envelope')
    w.proof.mkdir(mode=0o700);g.write_new(w.approval,raw);g.need(g.read_regular(w.approval,g.MIB,sha)==raw,'exact created one-time approval readback')
    print(sha,flush=True)
if __name__=='__main__':main()
