"""Synthetic pure model only, never invokes guard or launches process."""
import copy,json,stat
import fsize_receipt as q
def check():
    raw=q.expected_stdout();assert len(raw)==774481 and q.receipt(raw,b'')['verified'] is True
    ident={'pid':13,'sid':13,'pgid':13,'start':10,'dev':1,'ino':2}
    fd={'0':[16,20,stat.S_IFIFO,0],'1':[16,21,stat.S_IFIFO,0],'2':[16,22,stat.S_IFIFO,0]}
    six={**fd,'5':[1,2,stat.S_IFREG,524288],'6':[16,23,stat.S_IFIFO,524288],'7':[16,24,stat.S_IFIFO,524288]}
    ready=q.canon({'ready':True,'identity':ident,'limits':q.AS,'fsize_inherited':[-1,-1],'fsize_limits':[65536,65536]})+b'\n'
    line='Limit                     Soft Limit           Hard Limit           Units\nMax file size             65536                65536                bytes\nMax address space         268435456            1073741824           bytes\n'
    def obs(phase,f,time):
        return {'phase':phase,'identity':ident,'fd_map':f,'raw_proc_limits':line,'as':q.AS,'fsize':[65536,65536],'elapsed_s':time}
    d={'result':q.receipt(raw,b''),'positive_preexec':{'identity':ident,'expected_fds':six,'observed_fds':six,'ready_frame_sha256':q.sha(ready)},'positive_exec':{'identity':ident,'expected_fds':fd,'observed_fds':fd},'positive_prework':{'marker_elapsed_s':6.,'grant_elapsed_s':7.},'ptrace_attach':{'elapsed_s':3.,'preexec_ack_elapsed_s':4.},'ptrace_exit_stop':{'identity':ident,'proc_fds':fd,'wait_elapsed_s':9.,'elapsed_s':10.},'fsize_pipe':{'revision':q.REVISION,'parent_inherited':[-1,-1],'parent_final':[-1,-1],'child_ready_ascii':ready.decode(),'observations':[obs('preexec',six,2.),obs('postexec',fd,6.5),obs('exit-stop',fd,9.5)]}}
    assert q.verify(d,raw,b'',b'') is True
    rejects=0
    def reject(fn):
        nonlocal rejects
        try:fn()
        except (ValueError,TypeError,KeyError):rejects+=1
        else:raise AssertionError('unsafe model accepted')
    for pair in ([65535,-1],[-1,65535],[65536,65535],[65537,65536],[False,-1],[65536.0,-1],[65536],[-1,65536]):
        reject(lambda pair=pair:q.inherited_ok(pair))
    for v in ([65536,65536],[65536,-1],[-1,-1],[65537,65537]):assert q.inherited_ok(v)
    for r in (raw[:-1],raw+b'A',raw[:100]+b'!'+raw[101:],raw[:65536],raw[:1]+b'\0'+raw[2:],b'A'*1048577):
        reject(lambda r=r:q.receipt(r,b''))
    reject(lambda:q.receipt(raw,b'x'))
    for mut in (line.replace('65536','65535',1),line.replace('65536                65536','65536                65537'),line.replace('bytes','kB',1),line+'Max file size 65536 65536 bytes\n',line.replace('Max file size','Max fake file size'),line.replace('268435456','268435455'),line[:-1],line+'\0'):
        reject(lambda mut=mut:q.raw_limits(mut))
    for m in ({'fsize_limits':[65535,65536]},{'fsize_limits':[65536,65537]},{'fsize_inherited':[65535,-1]},{'limits':[False,1073741824]},{'ready':1}):
        x=json.loads(ready);x.update(m)
        reject(lambda x=x:q.ready(q.canon(x)+b'\n',[-1,-1]))
    reject(lambda:q.ready(ready.replace(b'"ready":true',b'"ready":true,"ready":true'),[-1,-1]))
    for i in range(3):
        for key,val in [('phase','wrong'),('fsize',[65535,65536]),('as',[0,1073741824]),('elapsed_s',175),('raw_proc_limits',line.replace('65536','65535',1)),('identity',{**ident,'pid':14}),('fd_map',{**fd,'1':[1,2,stat.S_IFREG,0]})]:
            x=copy.deepcopy(d);x['fsize_pipe']['observations'][i][key]=val
            reject(lambda x=x:q.verify(x,raw,b'',b''))
    for key,val in [('revision','old'),('parent_final',[65536,65536]),('observations',[]),('child_ready_ascii','bad')]:
        x=copy.deepcopy(d);x['fsize_pipe'][key]=val;reject(lambda x=x:q.verify(x,raw,b'',b''))
    x=copy.deepcopy(d);del x['fsize_pipe'];reject(lambda:q.verify(x,raw,b'',b''))
    x=copy.deepcopy(d);x['result']['verified']=1;reject(lambda:q.verify(x,raw,b'',b''))
    reject(lambda:q.verify(d,raw,b'',b'x'))
    print(json.dumps({'model_only':True,'benign_bytes':len(raw),'benign_sha256':q.sha(raw),'positive':1,'negative_rejects':rejects,'native':False,'performance':False},sort_keys=True))
if __name__=='__main__':check()
