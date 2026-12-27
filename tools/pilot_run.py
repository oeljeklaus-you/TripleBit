"""Explicit, bounded source-checkout synthetic v1 pilot. No customer data or existing catalog."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import secrets
import signal
import subprocess
import sys
from time import monotonic

from pilot_input import (Bundle, Invalid, decode_json, preflight, validate, read_file,
                         open_directory, relative, tokens, check_query, iri_token, rdf_lines, SEGMENT, HEX40, HEX64)
# Reuse the qualified synthetic smoke's guarded local transport and exact oracle
# helpers. This experimental operator command is source-checkout only.
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from pilot_input_smoke import (Failure, Guard, Smoke, need, sha, reread, private_scratch,
                               private_service_source, host_profile, MIB, WALL_S, RSS_CAP, DISK_CAP, VERSION)

MAX_REFS=64
MAX_CALLS=64
MAX_EPOCHS=4
MAX_GRAPHS=4
FREE=5*1024*MIB
TMP_FREE=2*1024*MIB


class SmallBundle(Bundle):
    def ref(self,value,field,maximum,role):
        need(self.references<MAX_REFS,"runner reference budget")
        need(type(value) is dict and type(value.get('bytes')) is int and
             0<=value['bytes']<=MIB and self.referenced_bytes+value['bytes']<=8*MIB,"runner input byte budget")
        return super().ref(value,field,min(maximum,MIB),role)


def strict_data(body,form,graphs):
    """Restrict to explicit ground triple tokens in fixed roster; original bytes are sent."""
    check_query(body,form,None,'runner DATA')
    ts=tokens(body,'runner DATA');i=3;n=len(ts);seen=0
    def records(end):
        nonlocal i,seen
        count=0
        while i<n and ts[i]!=end and ts[i].upper()!='GRAPH':
            start=i
            need(i+3<n and iri_token(ts[i]) and iri_token(ts[i+1]),'runner DATA requires ground subject/predicate')
            i+=2;obj=ts[i];need(iri_token(obj) or obj.startswith('"'),'runner DATA requires ground object');i+=1
            if obj.startswith('"') and i<n and ts[i]=='@':
                i+=2
            elif obj.startswith('"') and i+1<n and ts[i:i+2]==['^','^']:
                i+=3
            need(i<n and ts[i]=='.','runner DATA requires explicit triple terminator')
            # Validate the isolated record with the same lexical RDF envelope.
            raw=(' '.join(ts[start:i])+' .\n').encode('utf-8')
            rdf_lines(raw,1,'runner DATA record');i+=1;count+=1;seen+=1
            need(seen<=10000,'runner DATA row cap')
        return count
    while i<n-1:
        if ts[i].upper()=='GRAPH':
            need(i+2<n and iri_token(ts[i+1]) and ts[i+1][1:-1] in graphs and ts[i+2]=='{','runner DATA graph outside fixed roster')
            i+=3;need(records('}')>0 and i<n-1 and ts[i]=='}','runner DATA graph block malformed');i+=1
        else:
            need(None in graphs and records('}')>0,'runner DATA default block malformed')
    need(i==n-1 and ts[i]=='}' and seen>0,'runner DATA malformed')


def reviewed_bundle(manifest,manifest_sha,source_sha,binary_sha,dest):
    need(HEX64.fullmatch(manifest_sha) is not None and HEX40.fullmatch(source_sha) is not None and HEX64.fullmatch(binary_sha) is not None,'explicit independent pins required')
    p=Path(manifest);need('..' not in p.parts and SEGMENT.fullmatch(p.name) is not None and p.name=='pilot.json','runner requires pilot.json without traversal')
    fd=open_directory(p.parent)
    try:
        st=os.fstat(fd);need(st.st_uid==os.geteuid() and not st.st_mode&0o077,'owner-only input required')
        raw,_=read_file(fd,[p.name],MIB,'reviewed manifest',expected_sha=manifest_sha)
        doc=decode_json(raw,'reviewed manifest')
        # Classification is a caller assertion, not detection of actual data.
        need(type(doc) is dict and type(doc.get('metadata')) is dict and doc['metadata'].get('classification')=='synthetic','only caller-reviewed fictional synthetic data allowed')
        need(doc.get('artifact')=={'source_revision':source_sha,'native_sha256':binary_sha,'distribution':'source'},'manifest artifact differs from independent pins')
        bundle=SmallBundle(fd,p.name);summary=validate(doc,bundle);summary['manifest_sha256']=manifest_sha
        e=doc['execution'];h=doc['host'];t=doc['targets']
        need(h['os']=='linux' and h['architecture']=='x86_64' and h['sdk']=='http','runner host profile unsupported')
        # This first implementation intentionally uses the existing fixed,
        # bounded loopback service profile and serial read groups.
        need((e['workers'],e['queue'],e['graph_memory_mib'],e['request_timeout_ms'])==(2,1,8,10000),'runner requires reviewed 2/1/8MiB/10s service profile')
        need(e['response_max_bytes']<=MIB and e['request_max_count']<=MAX_CALLS and summary['planned_requests']<=MAX_CALLS and len(doc['epochs'])<=MAX_EPOCHS and summary['graph_count']<=MAX_GRAPHS,'runner operation envelope exceeded')
        need(t['unexpected_error_max_ppm']==0,'runner requires zero unexpected errors')
        need(all(r['concurrency']==1 for epoch in doc['epochs'] for r in epoch['reads']),'runner first profile is serial reads only')
        need(all(s['nquads']['rows']<=10000 for s in [doc['initial'],*(epoch['state'] for epoch in doc['epochs'])]),'runner RDF row cap')
        graphs={x['graph'] for x in doc['initial']['graphs']}
        for epoch in doc['epochs']:
            w=epoch['write']
            if w is not None:
                ref=w['request'];body,_=read_file(fd,relative(ref['path'],'DATA'),MIB,'DATA',ref['bytes'],ref['sha256'])
                strict_data(body,w['form'],graphs)
        dest.mkdir(mode=0o700)
        with (dest/'pilot.json').open('xb') as f:f.write(raw)
        for name,(n,digest,_) in bundle.files.items():
            parts=relative(name,'runner copy');data,_=read_file(fd,parts,MIB,'runner copy',n,digest)
            target=dest.joinpath(*parts);target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:f.write(data)
    finally:os.close(fd)
    need(preflight(dest/'pilot.json')==summary,'private copied manifest differs')
    return doc,summary


def verify_input_source(manifest,expected_sha,doc):
    p=Path(manifest);fd=open_directory(p.parent)
    try:
        raw,_=read_file(fd,[p.name],MIB,'original manifest',expected_sha=expected_sha)
        need(decode_json(raw,'original manifest')==doc,'original manifest changed')
        check=SmallBundle(fd,p.name);validate(doc,check)
    finally:os.close(fd)


def artifact_bytes(path,expected):
    p=Path(path);need('..' not in p.parts,'native path traversal refused')
    fd=open_directory(p.parent)
    try:return read_file(fd,[p.name],16*MIB,'reviewed artifact',expected_sha=expected)[0]
    finally:os.close(fd)


def source_identity(expected):
    def git(*a):return subprocess.check_output(['git','-C',str(ROOT),*a],timeout=5)
    need(git('rev-parse','HEAD').decode().strip()==expected,'reviewed source revision mismatch')
    need(not git('status','--porcelain','--','src','include','python','Makefile'),'native/service working tree changed')


class Pilot(Smoke):
    def __init__(self,g,bundle,doc,summary):
        super().__init__(g,bundle,doc,summary);self.receipts={};self.cut=None
    def receipt_inventory(self,db,version,expected):
        usage=self.g.cli('dataset-write-receipts',db,parse=True)
        need(usage['version']==version and usage['used']==len(expected),'receipt usage differs')
        page=self.g.cli('dataset-write-receipt-list',db,'--limit','100','--expect-version',version,parse=True)
        need(page['scope']=='active_receipts' and page['receipt_usage']==usage and page['next_after'] is None and
             page['receipts']==[expected[k] for k in sorted(expected)],'exact receipt inventory differs')
    def state(self,db,state,version,receipts,label):
        self.verify(db,state,version,len(receipts),label)
        self.receipt_inventory(db,version,receipts)
    def read_group(self,port,read,label,measure=True):
        # Explicit finite serial workload: no pending sibling operations after failure.
        for _ in range(read['warmups']):self.read(port,read)
        timings=[]
        for _ in range(read['repetitions']):timings.append(self.read(port,read))
        if measure:self.read_timings[read['id']]=timings
        self.g.record('reads_exact',label=label,case=read['id'],mode=read['oracle']['mode'],warmups=read['warmups'],measured=len(timings),wire_ns=timings)
    def write(self,port,w,version):
        body=reread(self.bundle,w['request']);strict_data(body,w['form'],self.roster(self.doc['initial']))
        ident=secrets.token_hex(16);need(ident not in self.receipts,'receipt ID collision')
        self.g.record('original_write_fence',request_id=ident,previous_version=version,body_sha256=sha(body))
        try:
            status,_,raw,ns=self.request(port,'POST','/v1/recorded-sparql','write',body,
                {'Content-Type':'application/sparql-update','X-TripleBit-Write-ID':ident,'X-TripleBit-Write-Expect-Version':version})
            need(status==204 and not raw,'write not acknowledged')
            s,_,raw,_=self.request(port,'GET','/v1/write-receipts/'+ident,'write')
            data=decode_json(raw,'receipt')
            need(s==200 and set(data)=={'status','request_id','previous_version','committed_version','inserted','deleted'} and
                 data['status']=='committed' and data['request_id']==ident and data['previous_version']==version and
                 isinstance(data['committed_version'],str) and VERSION.fullmatch(data['committed_version']) and data['committed_version']!=version and
                 type(data['inserted']) is int and type(data['deleted']) is int and
                 (data['inserted'],data['deleted'])==(w['expected_inserted'],w['expected_deleted']),'exact receipt differs')
        except BaseException:
            self.g.record('write_outcome_not_qualified',request_id=ident,action='stop_without_retry')
            raise
        self.receipts[ident]=data;self.writes.append(ns);self.g.record('receipt_exact',receipt=data,wire_ns=ns)
        return data['committed_version']
    def backup_cut(self,state,version):
        need(self.cut is None,'duplicate backup cut')
        cut_time=monotonic()
        b=self.g.cli('dataset-backup',self.db,self.backup,'--expect-version',version,'--with-archive-id',parse=True)
        need(b['status']=='backed_up' and b['source_version']==version and b['graphs']==len(state['graphs']) and isinstance(b['archive_id'],str) and VERSION.fullmatch(b['archive_id']),'backup receipt mismatch')
        archive=b['archive_id'];checked=self.g.cli('dataset-backup-verify',self.backup,'--expect-archive-id',archive,'--with-receipt-usage','--with-graph-counts',parse=True)
        need(checked['status']=='verified' and checked['archive_id']==archive and checked['graphs']==len(state['graphs']) and
             checked['receipt_usage_after_restore']['used']==len(self.receipts) and self.roster({'graphs':checked['graph_counts']})==self.roster(state),'backup verify mismatch')
        self.cut=(version,archive,state,dict(self.receipts),cut_time)
    def execute(self):
        initial=self.doc['initial'];self.g.cli('dataset-create',self.db)
        named=[x['graph'] for x in initial['graphs'] if x['graph'] is not None]
        if named:self.g.cli('dataset-update',self.db,'-',body='; '.join('CREATE GRAPH <'+x+'>' for x in named).encode())
        script=[]
        for i,row in enumerate(initial['graphs']):
            if row['file'] is not None:
                # Fixed safe generated path, never an arbitrary manifest path in a native script.
                file=self.g.work/f'graph-{i}.nt';body=reread(self.bundle,row['file'])
                with file.open('xb') as f:f.write(body)
                script.append('INSERT '+('DEFAULT' if row['graph'] is None else '<'+row['graph']+'>')+' '+file.name)
        if script:self.g.cli('dataset-transaction',self.db,'-','--graph-memory-mib','8',body=('BEGIN GRAPH EDITS\n'+'\n'.join(script)+'\nCOMMIT\n').encode())
        version=self.info(self.db)['version'];policy=self.g.cli('dataset-write-receipt-policy',self.db,'--require-fenced','--expect-version',version,parse=True)
        need(policy['require_fenced_receipts'] is True and policy['receipt_usage']['used']==0,'fenced policy failed')
        version=policy['receipt_usage']['version'];self.state(self.db,initial,version,{},'initial')
        cut_label=self.doc['recovery']['backup_after_epoch']
        if cut_label=='initial':self.backup_cut(initial,version)
        with self.server(self.db,version) as port:
            self.readiness(port,initial,version,0)
            for epoch in self.doc['epochs']:
                if epoch['write'] is not None:version=self.write(port,epoch['write'],version)
                self.state(self.db,epoch['state'],version,self.receipts,'epoch-'+epoch['id'])
                for read in epoch['reads']:self.read_group(port,read,epoch['id'])
                if epoch['id']==cut_label:self.backup_cut(epoch['state'],version)
            final_state=self.doc['epochs'][-1]['state'];self.readiness(port,final_state,version,len(self.receipts))
        need(self.cut is not None,'missing backup cut');cv,archive,state,cut_receipts,cut_time=self.cut
        later=monotonic();started=monotonic();restored=self.g.cli('dataset-restore',self.backup,self.restore,'--expect-archive-id',archive,'--with-receipt','--with-receipt-usage',parse=True)
        rv=restored['restored_version'];need(restored['status']=='restored' and restored['archive_id']==archive and restored['graphs']==len(state['graphs']) and restored['receipt_usage_after_restore']['used']==len(cut_receipts) and VERSION.fullmatch(rv) and rv not in (cv,version),'restore receipt mismatch')
        self.state(self.restore,state,rv,cut_receipts,'restored')
        with self.server(self.restore,rv) as port:
            self.readiness(port,state,rv,len(cut_receipts))
            # Exact list already excludes future IDs; independently verify the
            # public receipt lookup on all retained and later IDs.
            for ident,expected in self.receipts.items():
                s,_,raw,_=self.request(port,'GET','/v1/write-receipts/'+ident,'write');data=decode_json(raw,'restored receipt')
                need((s==200 and data==expected) if ident in cut_receipts else (s==404 and data['code']=='receipt_not_observed'),'restore receipt lookup differs')
        rto=(monotonic()-started)*1000
        self.state(self.db,final_state,version,self.receipts,'original-final')
        self.g.record('recovery_observed',selected_backup_version=cv,restored_version=rv,final_version=version,
                      acknowledged_receipts_after_cut_absent=len(self.receipts)-len(cut_receipts),backup_cut_age_ms=(later-cut_time)*1000,restore_to_verified_ready_ms=rto)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute-synthetic',action='store_true',required=True);p.add_argument('--manifest',required=True,type=Path)
    p.add_argument('--expect-manifest-sha256',required=True);p.add_argument('--binary',required=True,type=Path)
    p.add_argument('--expect-binary-sha256',required=True);p.add_argument('--expect-source',required=True)
    p.add_argument('--scratch',required=True,type=Path);p.add_argument('--run-name',required=True)
    a=p.parse_args();need(a.execute_synthetic and SEGMENT.fullmatch(a.run_name) and a.run_name not in ('.','..'),'safe new run name required')
    started=monotonic()
    def alarm(*_):raise TimeoutError('synthetic pilot hard wall deadline')
    signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,WALL_S)
    try:run(a,started)
    finally:signal.setitimer(signal.ITIMER_REAL,0)


def run(a,started):
    scratch=private_scratch(a.scratch);need(shutil.disk_usage(scratch).free>=FREE and shutil.disk_usage('/tmp').free>=TMP_FREE,'workspace and tmp floors required')
    need(HEX64.fullmatch(a.expect_binary_sha256) is not None,'explicit native SHA required')
    native=artifact_bytes(a.binary,a.expect_binary_sha256)
    host,prlimit=host_profile(scratch);work=scratch/a.run_name;work.mkdir(mode=0o700)
    bundle=work/'input';doc,summary=reviewed_bundle(a.manifest,a.expect_manifest_sha256,a.expect_source,a.expect_binary_sha256,bundle)
    target=doc['host'];need(all(target[k]==host[k] for k in ('os','architecture','filesystem','sdk')) and all(target[k]<=host[k] for k in ('cpu_count','ram_mib','disk_free_mib')),'host declaration exceeds actual profile')
    source_identity(a.expect_source)
    with (work/'native').open('xb') as f:f.write(native)
    (work/'native').chmod(0o500);need(sha((work/'native').read_bytes())==a.expect_binary_sha256,'private artifact changed')
    archive_sha=private_service_source(work,a.expect_source)
    t=doc['targets'];wall=min(WALL_S,t['wall_max_ms']/1000)
    left=wall-(monotonic()-started);need(left>0,'pilot setup exhausted wall budget')
    signal.setitimer(signal.ITIMER_REAL,left)
    fd=os.open(work/'report.jsonl',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        with os.fdopen(fd,'w') as output:
            g=Guard(work,output,prlimit,started,expected_sha=a.expect_binary_sha256,wall_s=wall,rss_cap=min(RSS_CAP,t['sampled_rss_max_mib']*MIB),disk_cap=min(DISK_CAP,t['private_disk_max_mib']*MIB),free_floor=FREE,tmp_floor=TMP_FREE)
            try:
                g.record('setup',classification='caller_asserted_synthetic',artifact=doc['artifact'],manifest_sha256=a.expect_manifest_sha256,service_archive_sha256=archive_sha,host=host)
                g.env['TMPDIR']=str(work)
                pilot=Pilot(g,bundle,doc,summary);pilot.execute();need(preflight(bundle/'pilot.json')==summary,'private bundle changed')
                verify_input_source(a.manifest,a.expect_manifest_sha256,doc)
                g.record('observations',read_samples={k:len(v) for k,v in pilot.read_timings.items()},write_samples=len(pilot.writes),interpretation='synthetic exact correctness only; latency/target qualification not performed')
            except BaseException as error:
                g.record('failed',exception=type(error).__name__,action='stop_without_retry');raise
            finally:
                signal.setitimer(signal.ITIMER_REAL,0);g.finish()
            g.record('complete',status='synthetic_correctness_only',exact=True,application_acceptance=False)
    finally:signal.setitimer(signal.ITIMER_REAL,0)
    print('Synthetic pilot exact; no application qualification')


if __name__=='__main__':main()
