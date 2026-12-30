"""Exact bounded synthetic data and receipts for PSDC-A1; no native execution."""
import hashlib,json,math,re,sys
SHAPES={'multi':(8,1089),'small':(8,32),'single':(1,8712)}
MODES=('write','read1','read8')
MARKER='SG_WORKLOAD_READY_V1'
COUNT=128
def need(x,msg):
    if not x:raise RuntimeError(msg)
def digest(data):
    return hashlib.sha256(data).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def init(shape):
    preds,per=SHAPES[shape]
    rows={(p,i,i) for p in range(preds) for i in range(per)}
    rows.remove((preds-1,per-1,per-1));rows.add((preds-1,per-1,0))
    return tuple(sorted(rows))
def final_write(shape):
    preds,per=SHAPES[shape];rows=set(init(shape))
    for i in range(COUNT):
        p,j=(i//16,i%16) if shape=='small' else (0,i)
        old,new=(p,j,j),(p,j,j+1)
        need(old in rows and new not in rows,'exact edit oracle')
        rows.remove(old);rows.add(new)
    return tuple(sorted(rows))
def row_text(rows):return ''.join(f'{p} {s} {o}\n' for p,s,o in rows).encode()
def allbits(count):
    return (b'\xff'*(count//8)+(bytes([(1<<(count%8))-1]) if count%8 else b'')).hex() or '-'
def read_witness(shape,i,rows):
    preds,per=SHAPES[shape];p,j=i%preds,(i*7)%per
    if i<32:return 'ask',int((p,j,(j+2)%per if i%2 else j) in rows),'-'
    if i<64:kind='subject';n=sum(pp==p and ss==j for pp,ss,_ in rows)
    elif i<96:kind='object';n=sum(pp==p and oo==j for pp,_,oo in rows)
    elif i<112:kind='predicate';n=sum(pp==p for pp,_,_ in rows)
    else:kind='full';n=len(rows)
    return kind,n,allbits(n)
def expected(shape):
    p,n=SHAPES[shape];old=init(shape);fresh=final_write(shape);base=(len(old)+63)//64
    return {'shape':shape,'predicates':p,'rows_per':n,'rows':len(old),'seed_revision':base,'warm_revision':base+1,
            'old_rdf_numeric_sha256':digest(row_text(old)),'write_final_numeric_sha256':digest(row_text(fresh)),
            'write_accepted_ids':list(range(COUNT)),'read_witnesses':[list(read_witness(shape,i,old)) for i in range(COUNT)]}
def exact_int(s,maximum=2**64-1):
    need(bool(re.fullmatch('0|[1-9][0-9]{0,19}',s)),'integer token');n=int(s);need(n<=maximum,'integer range');return n
def parse_lines(data,shape,op,compiled):
    need(shape in SHAPES and op in MODES and compiled in ('off','on'),'fixed workload')
    need(len(data)<=1024*1024 and data.endswith(b'\n'),'bounded exact output')
    lines=data.decode('ascii').splitlines()
    need(lines and lines[0]==MARKER,'prework marker')
    header=lines[1].split(' ');p,n=SHAPES[shape];old=init(shape);base=(len(old)+63)//64;warm=base+1
    need(len(header)==12 and header[:8]==['A1_V1',compiled,shape,op,str(p),str(n),str(base),str(warm)],'header')
    epoch=[exact_int(x,2**32-1) for x in header[8:]]
    lat=[]
    if op=='write':
        for i,record in enumerate(lines[2:2+COUNT]):
            words=record.split(' ')
            need(len(words)==8 and words[:3]==['W',str(i),'accepted'],'write accepted ID')
            latency=exact_int(words[3]);need(latency>0,'latency')
            need(words[4:]==[str(warm+i),str(warm+i+1),'1','1'],'exact write receipt chain')
            lat.append(latency)
        def band(label,start,wanted):
            subset=lines[start:start+len(wanted)]
            need(len(subset)==len(wanted),'row count')
            observed=[]
            for text in subset:
                words=text.split(' ');need(len(words)==4 and words[0]==label,'row label')
                observed.append(tuple(exact_int(x) for x in words[1:]))
            need(tuple(observed)==wanted,'exact ordered actual RDF bag')
            return start+len(wanted)
        end=band('OLD',2+COUNT,old);end=band('FINAL',end,final_write(shape))
        words=lines[end].split(' ');need(len(words)==4 and words[:2]==['PASS_WRITE',str(COUNT)] and words[3]==str(warm+COUNT),'write terminal')
        wall=exact_int(words[2]);need(len(lat)==COUNT and 0<sum(lat)<=wall and end+1==len(lines),'wall/terminal')
        return {'shape':shape,'op':op,'compiled':compiled,'epoch':epoch,'wall_ns':wall,'latency_ns':lat,
                'accepted_ids':list(range(COUNT)),'exact_old_rdf':digest(row_text(old)),
                'exact_final_rdf':digest(row_text(final_write(shape)))}
    workers=1 if op=='read1' else 8
    grouped={}
    for i,record in enumerate(lines[2:2+COUNT]):
        words=record.split(' ');kind,n_,bits=read_witness(shape,i,old)
        need(len(words)==6 and words[:3]==['R',str(i),kind],'read ID/family')
        latency=exact_int(words[3]);need(latency>0,'read latency')
        need(words[4:]==[str(n_),bits],'read callback exact oracle output')
        lat.append(latency);grouped.setdefault(kind,[]).append(latency)
    end=2+COUNT
    for actual,wanted in zip(lines[end:end+len(old)],old):
        need(actual=='FINAL '+' '.join(map(str,wanted)),'read-only actual RDF')
    end+=len(old);words=lines[end].split(' ')
    need(len(words)==4 and words[:3]==['PASS_READ',str(workers),str(COUNT)],'read terminal')
    wall=exact_int(words[3]);need(len(lat)==COUNT and 0<max(lat)<=wall and sum(lat)<=workers*wall and end+1==len(lines),'read wall/terminal')
    return {'shape':shape,'op':op,'compiled':compiled,'epoch':epoch,'wall_ns':wall,'latency_ns':lat,
            'families':grouped,'read_ids':list(range(COUNT)),'exact_final_rdf':digest(row_text(old))}
def static_output(shape,op,compiled):
    # Synthetic parser-only unit control; never recognized as actual CI proof.
    p,n=SHAPES[shape];old=init(shape);base=(len(old)+63)//64;warm=base+1
    lines=[MARKER,f'A1_V1 {compiled} {shape} {op} {p} {n} {base} {warm} 0 0 0 0']
    if op=='write':
        lines += [f'W {i} accepted 100 {warm+i} {warm+i+1} 1 1' for i in range(COUNT)]
        lines += [f'OLD {p} {s} {o}' for p,s,o in old]
        lines += [f'FINAL {p} {s} {o}' for p,s,o in final_write(shape)]
        lines.append(f'PASS_WRITE {COUNT} {COUNT*100} {warm+COUNT}')
    else:
        for i in range(COUNT):
            kind,n_,bits=read_witness(shape,i,old);lines.append(f'R {i} {kind} 100 {n_} {bits}')
        lines += [f'FINAL {p} {s} {o}' for p,s,o in old]
        lines.append(f'PASS_READ {1 if op=="read1" else 8} {COUNT} {COUNT*100}')
    return ('\n'.join(lines)+'\n').encode()
def selftest():
    ok=bad=0;maxbytes=0
    for shape in SHAPES:
        for op in MODES:
            for compiled in ('off','on'):
                data=static_output(shape,op,compiled);parse_lines(data,shape,op,compiled)
                maxbytes=max(maxbytes,len(data));ok+=1
                for modified in (data+b'unexpected\n',data.replace(b'SG_WORKLOAD_READY_V1',b'wrong',1),
                                 data.replace(b' 100 ',b' 0 ',1),data.replace(b'FINAL 0 ',b'FINAL 99 ',1)):
                    try:parse_lines(modified,shape,op,compiled)
                    except (RuntimeError,IndexError,ValueError):bad+=1
                    else:raise RuntimeError('accepted invalid output')
    return {'static_parser_cases':ok,'rejected_mutations':bad,'largest_mock_output_bytes':maxbytes,
            'shape_expected_sha256':{shape:digest(canonical(expected(shape))) for shape in SHAPES}}
if __name__=='__main__':
    need(len(sys.argv)==1,'static model only')
    print(json.dumps(selftest(),sort_keys=True,separators=(',',':')))
