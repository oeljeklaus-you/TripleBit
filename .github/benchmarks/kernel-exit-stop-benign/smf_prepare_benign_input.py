"""Exact actual SMF harmless compiler-only provider admission. No execution."""
import argparse,hashlib,json,os,pathlib,stat,zipfile,io
import smf_live_expiry as expiry
import recovery_guard as g
BUILD_HEAD='34912333e02a265b7117ac435d5e81493a4db27a'
BUILD_BRANCH='validation/stable-maps-benign-compile-fortify-20261231'
BUILD_TREE='db87d183dd6b0cd229dddee9227fc51da7735ac5'
BUILD_PARENT='fdf23ca1f47cf5587d9e5362fd5e660e7456ddac'
RUN=52895378612
JOB=163757161418
ARTIFACT=18301048586
ZIP_SHA='903e8f0d822e82e9629e4b6017b15289dc3a310eab6a68ab728c7be1d6c5d5d4'
ZIP_SIZE=7393
MEMBERS={k:tuple(v) for k,v in json.loads("{\"SHA256SUMS\":[\"d19172f6bf69d9d6883940a3110d9c7f4d9f4d254481c0cb85b2d6fce4dcded9\",318],\"benign_prework\":[\"5432d7b304c2bf1f851ba327c68e6ddb0aa1d65cfc5fb1452b854b362850b14e\",17072],\"build-proof.json\":[\"5bedbd28aaa378e46ddd6e481d88a5a8f3f1f530e97c06a01ced43307bf70337\",2107],\"elf.txt\":[\"537bf8180455d236d4579f1d0658212d580554ef4de2c398fe743ce05ec5bd8d\",4636],\"undefined.txt\":[\"ff54816352c8365ceb2968796b4cebe176506cfc3099907cadcc7c50864bd0a6\",966]}").items()}
EXPECTED_BUILD=json.loads("{\"benchmark_executed\":false,\"binary\":{\"sha256\":\"5432d7b304c2bf1f851ba327c68e6ddb0aa1d65cfc5fb1452b854b362850b14e\",\"size\":17072},\"ci\":{\"head_sha\":\"34912333e02a265b7117ac435d5e81493a4db27a\",\"job\":\"benign-build-only\",\"run_attempt\":\"1\",\"run_id\":\"52895378612\"},\"compiler\":{\"sha256\":\"fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b\",\"version\":\"x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0\"},\"flags\":[\"-O2\",\"-std=c++20\",\"-Wall\",\"-Wextra\",\"-Werror\",\"-fno-lto\"],\"kind\":\"stable-maps-benign-build-only-v1\",\"native_executed\":false,\"product_native_executed\":false,\"protocol\":\"b1-main-entry-grant-eof-v1\",\"scope\":\"stable-maps-fd3-harmless-v1\",\"source_sha256\":\"21aa98d3521bba7732500a254f6ecf4fe2da7a8621eb6b4e4f82607cb72c516e\",\"static\":{\"elf.txt\":{\"argv\":[\"-W\",\"-h\",\"-l\",\"-d\"],\"sha256\":\"537bf8180455d236d4579f1d0658212d580554ef4de2c398fe743ce05ec5bd8d\",\"size\":4636,\"tool_sha256\":\"e8d39917de83c420a1ae34bd61dcbcc57249cb006b1151ea907387e4124a372c\",\"tool_version\":\"GNU readelf (GNU Binutils for Ubuntu) 2.46\"},\"undefined.txt\":{\"argv\":[\"-D\",\"-u\"],\"sha256\":\"ff54816352c8365ceb2968796b4cebe176506cfc3099907cadcc7c50864bd0a6\",\"size\":966,\"tool_sha256\":\"dcff0833163565369df70c02d2c6f90f16795da819c5b50783c2982b3873c644\",\"tool_version\":\"GNU nm (GNU Binutils for Ubuntu) 2.46\"}},\"undefined_symbols\":[\"_Exit\",\"_ITM_deregisterTMCloneTable\",\"_ITM_registerTMCloneTable\",\"_Unwind_Resume\",\"_ZSt20__throw_system_errori\",\"__cxa_begin_catch\",\"__cxa_end_catch\",\"__cxa_finalize\",\"__errno_location\",\"__gmon_start__\",\"__gxx_personality_v0\",\"__libc_start_main\",\"__read_chk\",\"__stack_chk_fail\",\"fcntl\",\"lseek\",\"nanosleep\",\"open\",\"pthread_mutex_lock\",\"pthread_mutex_unlock\",\"read\",\"write\"]}")
BUILD_ARTIFACT={'run_id':RUN,'job_id':JOB,'head_sha':BUILD_HEAD,'job_name':'benign-build-only','artifact_id':ARTIFACT,'zip_sha256':ZIP_SHA,'zip_size':ZIP_SIZE}
CHECKSUM_MEMBERS=('benign_prework','build-proof.json','elf.txt','undefined.txt')
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def verify_metadata(run,jobs,arts,commit):
    need(run['id']==RUN and run['workflow_id']==475188086 and run['path']=='.github/workflows/stable-maps-benign-compile-fortify.yml' and run['head_sha']==BUILD_HEAD and run['head_branch']==BUILD_BRANCH and run['event']=='push' and run['run_attempt']==1 and run['status']=='completed' and run['conclusion']=='success','exact actual corrected first compiler-only run')
    need(jobs['total_count']==len(jobs['jobs'])==1,'sole exact build job')
    j=jobs['jobs'][0];need(j['id']==JOB and j['run_id']==RUN and j['run_attempt']==1 and j['head_sha']==BUILD_HEAD and j['name']=='benign-build-only' and j['status']=='completed' and j['conclusion']=='success' and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'actual exact successful compiler-only job')
    need([s['name'] for s in j['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Build fixed harmless source only, never execute','Upload static artifact only (no native run)','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact reviewed six compile-only steps')
    need(arts['total_count']==len(arts['artifacts'])==1,'sole actual compiler artifact')
    x=arts['artifacts'][0];u=j['steps'][3]
    need(x['id']==ARTIFACT and x['name']=='stable-maps-benign-build-only-'+BUILD_HEAD and x['size_in_bytes']==ZIP_SIZE and x['digest']=='sha256:'+ZIP_SHA and x['expired'] is False and x['created_at']==expiry.CREATED_UTC and x['expires_at']==expiry.EXPIRES_UTC and x['workflow_run']['id']==RUN and x['workflow_run']['head_sha']==BUILD_HEAD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual compile artifact identity and upload chronology')
    need(commit['sha']==BUILD_HEAD and commit['tree']['sha']==BUILD_TREE and [p['sha'] for p in commit['parents']]==[BUILD_PARENT],'exact corrected compile-only parent/tree')
    return True
def validate_payload(raw,files=None):
    need(type(raw) is bytes and len(raw)==ZIP_SIZE and sha(raw)==ZIP_SHA,'exact pinned raw static package')
    data={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(MEMBERS)==5 and set(z.namelist())==set(MEMBERS) and z.testzip() is None,'exact 5 flat CRC archive members')
        for i in z.infolist():
            digest,size=MEMBERS[i.filename];need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==size,'exact safe member')
            b=z.read(i);need(len(b)==size and sha(b)==digest,'exact independently audited member bytes');data[i.filename]=b
    need(data['SHA256SUMS']==''.join(f'{MEMBERS[n][0]}  {n}\n' for n in CHECKSUM_MEMBERS).encode(),'exact canonical four checksums')
    proof=g.unique_json(data['build-proof.json']);need(proof==EXPECTED_BUILD and proof['native_executed'] is False and proof['product_native_executed'] is False and proof['benchmark_executed'] is False and data['build-proof.json']==(json.dumps(proof,sort_keys=True,indent=2)+'\n').encode(),'exact actual audited compiler proof')
    need(files is None or files==data,'exact retained static input bytes')
    return data
def verification():
    return {'kind':'smf-benign-compile-only-provider-verification-v1','run_id':RUN,'job_id':JOB,'artifact_id':ARTIFACT,'head_sha':BUILD_HEAD,'zip_sha256':ZIP_SHA,'zip_size':ZIP_SIZE,'members':MEMBERS,'product_native_executed':False,'native_executed':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);a=p.parse_args();meta=pathlib.Path(a.metadata);w=pathlib.Path(a.workspace)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),g.MIB))
    need(verify_metadata(load('run'),load('jobs'),load('artifacts'),load('commit')) is True,'actual provider')
    expiry.require_live('batch')
    raw=g.read_regular(pathlib.Path(a.zip),g.MIB,ZIP_SHA);data=validate_payload(raw)
    out=w/'prework-benign-input';need(w.resolve(strict=True)==w and w.is_dir() and not out.exists() and not out.is_symlink(),'fresh exact static input');out.mkdir(mode=0o700)
    for n,b in {**data,'artifact.zip':raw}.items():
        target=out/n;g.write_new(target,b);target.chmod(0o500 if n=='benign_prework' else 0o400)
        need(g.read_regular(target,g.MIB)==b,'exact retained readback')
    expiry.require_live('batch')
    print(json.dumps(verification(),sort_keys=True),flush=True)
if __name__=='__main__':main()
