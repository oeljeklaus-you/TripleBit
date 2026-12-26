"""Actual managed HTTP JSON SUM error semantics through scoped/reused reads."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from http_service import serving
from sum_error_semantics import DATA, CASES, reference_rows

def qualify(binary):
    with TemporaryDirectory(prefix="triplebit-sum-error-http-") as temp:
        db=Path(temp)/"catalog"
        subprocess.run([binary,"dataset-create",db],check=True,capture_output=True)
        subprocess.run([binary,"dataset-update",db,"-"],input=("INSERT DATA { "+DATA+" }").encode(),check=True,capture_output=True)
        original=(db/"HEAD").read_bytes()
        for reuse in (False,True):
            options=dict(dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,dataset_scope_named_reads=True,
                dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse,workers=1)
            with serving(binary,db,False,**options) as url:
                for label,query,columns,expected in CASES:
                    req=Request(url+"/v1/sparql",data=query.encode(),headers={
                        "Content-Type":"application/sparql-query","Accept":"application/sparql-results+json"})
                    with urlopen(req,timeout=30) as response:
                        assert response.status==200 and response.headers.get_content_type()=="application/sparql-results+json"
                        got=reference_rows(response.read(),columns)
                    assert got==expected,(reuse,label,got,expected)
                    assert (db/"HEAD").read_bytes()==original
            print(f"Actual managed HTTP SUM error semantics: {len(CASES)} exact JSON queries, reuse={reuse}",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("binary",type=Path)
    qualify(parser.parse_args().binary.resolve())
