"""Fixed data transport constants and pure bounded streaming decoder. No network or file access."""
import hashlib,zlib,struct
HOST='aws-open-data-uniprot-rdf.s3.eu-west-3.amazonaws.com'
PATH='/2026-04/supporting/diseases.nt.gz'
URL='https://'+HOST+PATH
HEADERS={'content-type':'application/gzip; charset=UTF-8','content-length':'1256175','etag':'"8a7a1d4eb9152fe589fa4e4e532be332"','x-amz-version-id':'mUFDuX95LjPL6dUtv4c5n1kON5z4cvkf','x-amz-checksum-crc64nvme':'/w0jFaPxQN0=','x-amz-checksum-type':'FULL_OBJECT','last-modified':'Tue, 15 Dec 2026 18:43:20 GMT'}
COMPRESSED_SIZE=1256175
COMPRESSED_SHA='8b31ac1aa6fcde16aedddaf1ef8668a30972dc6af94bc93318f3da1f58b8cf2f'
RAW_SIZE=14470954
RAW_SHA='8d3572ccb85c21ba5916ec224b9717c1cff08f43876ebd441c74d106be93e01b'
RAW_LF=98643
CRC32=0xe0466212
CHUNK=65536
MAX_STEPS=512
def need(z,m):
    if not z:raise ValueError(m)
def check_headers(status,headers):
    need(type(status) is int and status==200,'one fixed official HTTPS 200 only')
    found={}
    for k,v in headers:
        k=k.lower();need(isinstance(v,str) and '\r' not in v and '\n' not in v,'exact header values')
        if k in HEADERS or k in ('content-encoding','transfer-encoding'):
            need(k not in found,'no duplicate relevant header')
            found[k]=v
    need(all(found.get(k)==v for k,v in HEADERS.items()) and 'transfer-encoding' not in found and found.get('content-encoding','identity')=='identity','exact official metadata and identity framing')
    return found
def decode(parts,emit,tick,*,compressed_size=COMPRESSED_SIZE,compressed_sha=COMPRESSED_SHA,raw_size=RAW_SIZE,raw_sha=RAW_SHA,lf=RAW_LF,crc=CRC32):
    """Source-bound caller uses defaults only. Every part/output bounded.
    Optional parameters only for independent pure synthetic tests, never exposed by runtime adapter."""
    z=zlib.decompressobj(31);ch=hashlib.sha256();rh=hashlib.sha256();c=n=l=steps=reads=writes=0;last=None;tail=b''
    def step():
        nonlocal steps
        steps+=1;need(steps<=MAX_STEPS,'fixed total codec progress bound');tick()
    def out(b):
        nonlocal n,l,last,writes
        need(len(b)<=CHUNK and n+len(b)<=raw_size,'strict raw cap before sink')
        if not b:return
        n+=len(b);l+=b.count(b'\n');rh.update(b);last=b[-1]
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
    need(len(tail)==8 and struct.unpack('<II',tail)==(crc,raw_size),'exact gzip trailer CRC/ISIZE')
    return {'compressed_bytes':c,'compressed_sha256':ch.hexdigest(),'raw_bytes':n,'raw_sha256':rh.hexdigest(),'lf':l,'last_byte':last,'crc32':f'{crc:08x}','isize':raw_size,'read_chunks':reads,'write_chunks':writes,'steps':steps,'single_member':True}
