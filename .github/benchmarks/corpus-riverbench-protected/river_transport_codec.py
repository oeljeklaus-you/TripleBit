"""SOURCE HOLD: pure fixed RiverBench streaming codec, no OS/network/data execution.
Original chunk/progress bounds unchanged. Actual CRC bound by host exact compressed identity,
independently checked against raw zlib.crc32 and gzip trailer inside same original guard.
"""
import hashlib,zlib,struct,re
COMPRESSED_SIZE=435531
COMPRESSED_SHA='bdc094136837378c6ae106be57b0e324986f1373f45565e5e8e1bdef6776ce7f'
RAW_SIZE=20343535
RAW_SHA='c59cdd427a869ad4708ed069214b75d6285ad39db976994626a1fab1f154aad7'
RAW_LF=82424
CHUNK=65536
MAX_STEPS=512
RAW_CHUNKS=(RAW_SIZE+CHUNK-1)//CHUNK
COMPRESSED_CHUNKS=(COMPRESSED_SIZE+CHUNK-1)//CHUNK
def need(z,m):
    if not z:raise ValueError(m)
def _decode(parts,emit,tick,*,compressed_size,compressed_sha,raw_size,raw_sha,lf,crc):
    """Pure internal model. Runtime adapter must call fixed_decode with exact bound reference; no externally configurable input scope."""
    z=zlib.decompressobj(31);ch=hashlib.sha256();rh=hashlib.sha256();c=n=l=steps=reads=writes=0;last=None;tail=b'';rawcrc=0
    def step():
        nonlocal steps
        steps+=1;need(steps<=MAX_STEPS,'fixed total codec progress bound');tick()
    def out(b):
        nonlocal n,l,last,writes,rawcrc
        need(len(b)<=CHUNK and n+len(b)<=raw_size,'strict raw cap before sink')
        if not b:return
        n+=len(b);l+=b.count(b'\n');rh.update(b);rawcrc=zlib.crc32(b,rawcrc);last=b[-1]
        need(l<=lf,'raw LF upper bound')
        emit(b);writes+=1
    for part in parts:
        reads+=1;need(part and len(part)<=CHUNK and c+len(part)<=compressed_size and not z.eof,'compressed cap or trailing bytes')
        c+=len(part);ch.update(part);tail=(tail+part)[-8:];buf=part;step()
        while buf:
            before=len(buf);v=z.decompress(buf,CHUNK)
            need(not z.unused_data,'no concatenated member or trailing gzip bytes')
            out(v);buf=z.unconsumed_tail
            need(not buf or len(buf)<before or bool(v),'bounded progress')
            step()
    # Drain any bounded internal output at exact end of input; no new input,
    # no progress means truncated/incomplete member, not a retry.
    while not z.eof and not z.unconsumed_tail:
        v=z.decompress(b'',CHUNK);need(bool(v) or z.eof,'incomplete gzip or no final drain progress');out(v);step()
    need(z.eof and not z.unused_data and not z.unconsumed_tail,'exact single complete gzip member')
    need(c==compressed_size and ch.hexdigest()==compressed_sha and n==raw_size and rh.hexdigest()==raw_sha and l==lf and last==10,'exact compressed+raw SHA/count/LF')
    need(len(tail)==8 and struct.unpack('<II',tail)==(crc,raw_size) and rawcrc==crc,'exact gzip trailer/independent raw CRC/ISIZE')
    return {'compressed_bytes':c,'compressed_sha256':ch.hexdigest(),'raw_bytes':n,'raw_sha256':rh.hexdigest(),'lf':l,'last_byte':last,'crc32':f'{crc:08x}','isize':raw_size,'read_chunks':reads,'write_chunks':writes,'steps':steps,'single_member':True}

def fixed_decode(parts,emit,tick,reference):
    # Reference record is independently validated by reviewed host adapter before
    # invoking this; this module alone cannot confer authority.
    need(type(reference) is dict and set(reference)=={'compressed_sha256','compressed_bytes','raw_sha256','raw_bytes','raw_lf','crc32'} and reference['compressed_sha256']==COMPRESSED_SHA and type(reference['compressed_bytes']) is int and reference['compressed_bytes']==COMPRESSED_SIZE and reference['raw_sha256']==RAW_SHA and type(reference['raw_bytes']) is int and reference['raw_bytes']==RAW_SIZE and type(reference['raw_lf']) is int and reference['raw_lf']==RAW_LF and type(reference['crc32']) is str and re.fullmatch(r'[0-9a-f]{8}',reference['crc32']),'exact independently bound host transport reference')
    result=_decode(parts,emit,tick,compressed_size=COMPRESSED_SIZE,compressed_sha=COMPRESSED_SHA,raw_size=RAW_SIZE,raw_sha=RAW_SHA,lf=RAW_LF,crc=int(reference['crc32'],16))
    need(result['read_chunks']==COMPRESSED_CHUNKS and RAW_CHUNKS<=result['write_chunks']<=MAX_STEPS and result['write_chunks']+result['read_chunks']<=result['steps']<=MAX_STEPS,'exact fixed count, original codec steps')
    return result
# No main, transport call, file open or native.
