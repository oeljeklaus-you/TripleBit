"""Pure immutable source extraction for the actual private AST memo bridge."""
import argparse,hashlib,pathlib,json
H=hashlib.sha256
MAIN='b2110a9ddce51d455af896dc9033922828ccba30a9a5eb1024d1e4b012bd4f95'
HEADERS={'old':'20bb4613678558c6a78b5b5e9af040abcad4c3b84b5ff6450379697da1727e0b','candidate':'5e4446745f48d539b1891f11138854bddd500ada98ac0183d1371c70b5ea4ee2'}
SLICES={
 'scope':(b'bool memory_query_group(const triplebit::Query::Group& group);',b'\nvoid memory_session(',1820,'d1ddf3761413690e697e0821c9fe0361e0b3805c4334f0c631e75e017a9d9138'),
 'lookup':(b'                    const auto* query = ast_memo->lookup(body);',b'                    // Exactly the same current Store',446,'263b5a81c58a4fcd34ecf9750022015e91d23c224457e1b939bceaa354b9d2a8'),
 'admit':(b'                if (parsed) ast_memo->accept(std::move(*parsed));\n',b'                if (prepared_stop.stop_requested()',66,'12ae651bf73162a52f9caa266c270337ad2adf47bb063976d32e3bd54ca40e90'),
 'off_parse':(b'                    const auto query = triplebit::parse_query(request);\n',b'                    if (!memory_query_allowed(query))',72,'55404e56c2cdb87022223534fa514da1ff536f938ff92a96d8e0bdef4d4ee9f6'),
 'preclear':(b"        if (ast_memo && (header[0] != 'Q' || size > ast_memo->max_key_bytes)) ast_memo->clear();\n",b'#endif',97,'852f906025b34b413f9a5b3a0c6e4cf83824c1ebd54937c317e0eeac7cd5ec00'),
}
def extract(raw,header,mode):
 assert H(raw).hexdigest()==MAIN and H(header).hexdigest()==HEADERS[mode]
 out={}
 for key,(a,b,n,h) in SLICES.items():
  assert raw.count(a)==1
  i=raw.index(a);j=raw.index(b,i+len(a))
  value=raw[i:j];assert len(value)==n and H(value).hexdigest()==h
  out[key+'.inc']=value
 return out
def main():
 p=argparse.ArgumentParser();p.add_argument('--mode',choices=['old','candidate'],required=True);p.add_argument('--root',required=True,type=pathlib.Path);p.add_argument('--out',required=True,type=pathlib.Path);a=p.parse_args()
 out=extract((a.root/'src/cli/main.cpp').read_bytes(),(a.root/'src/cli/volatile_query_ast.hpp').read_bytes(),a.mode)
 a.out.mkdir(mode=0o700);rec={}
 for k,b in out.items():
  with (a.out/k).open('xb') as f:f.write(b)
  assert (a.out/k).read_bytes()==b;rec[k]={'bytes':len(b),'sha256':H(b).hexdigest()}
 print(json.dumps(rec,sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
