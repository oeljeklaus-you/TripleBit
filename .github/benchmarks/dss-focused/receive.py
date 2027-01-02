"""Pure DSS role receipt checker; no data access or execution."""
import hashlib,json
CERT_BYTES=58575
CERT_SHA="fe52a365f05c2b827f3a56a7ff871055ea20df3bb29e88e8322efdeb827a6eeb"
RAW_SHA={"off":"ee2b75e69743620c39fae1c40e1fd68d976550803473cd0ad4adf69f2bba9b5c","on":"7a63dedd89b2e10b08b6f318f5ca347c5da20a1646cef5e5ff39eef6fda0a4d3"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def certificate(cert):
    need(type(cert) is bytes and len(cert)==CERT_BYTES and hashlib.sha256(cert).hexdigest()==CERT_SHA,'exact DSS receipt certificate')
    x=json.loads(cert)
    need(type(x) is dict and set(x)=={'off','on'} and all(type(v) is str for v in x.values()),'exact DSS role roster')
    return x
def parse(raw,cert,mode):
    need(type(raw) is bytes and 0<len(raw)<=65536 and type(mode) is str and mode in ('off','on'),'bounded exact role')
    lines=raw.decode('ascii','strict').splitlines(keepends=True)
    need(len(lines)==41 and lines[0]=='DSS_START '+mode+'\n' and lines[-1]=='DSS_TERMINAL 27 12\n','exact DSS case/control count')
    need(sum(x.startswith('DSS_CASE ') for x in lines)==27 and sum(x.startswith('DSS_CONTROL ') for x in lines)==12,'exact DSS typed records')
    expected=certificate(cert)[mode].encode('ascii')
    need(raw==expected,'exact DSS route, old/new graph digest, mask, cancellation receipt')
    return {'mode':mode,'cases':27,'controls':12,'raw_sha256':hashlib.sha256(raw).hexdigest(),'performance_claim':False}
def paired(off,on):
    for mode,value in (('off',off),('on',on)):
        need(type(value) is dict and set(value)=={'mode','cases','controls','raw_sha256','performance_claim'},'exact paired role schema')
        need(type(value['mode']) is str and value['mode']==mode and type(value['cases']) is int and value['cases']==27 and type(value['controls']) is int and value['controls']==12 and type(value['raw_sha256']) is str and value['raw_sha256']==RAW_SHA[mode] and value['performance_claim'] is False,'exact paired roles and raw identities')
    return {'cases':27,'controls':12,'performance_claim':False}
