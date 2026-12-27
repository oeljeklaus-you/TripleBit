"""Actual managed HTTP JSON and public Python SDK TSV AVG error semantics."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen
from http_service import serving
from avg_error_semantics import CASES,DATA,json_rows,equivalent


def qualify(binary):
    from triplebit_http import Client,Table
    with TemporaryDirectory(prefix="triplebit-avg-error-http-") as temp:
        db=Path(temp)/"catalog"
        subprocess.run([binary,"dataset-create",db],check=True,capture_output=True)
        subprocess.run([binary,"dataset-update",db,"-"],input=("INSERT DATA { "+DATA+" }").encode(),check=True,capture_output=True)
        original=(db/"HEAD").read_bytes()
        for reuse in (False,True):
            options=dict(dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,dataset_scope_named_reads=True,
                         dataset_reuse_default_reads=reuse,dataset_reuse_named_reads=reuse,workers=1)
            with serving(binary,db,False,**options) as url:
                client=Client(url)
                for c in CASES:
                    req=Request(url+"/v1/sparql",data=c["query"].encode(),headers={
                        "Content-Type":"application/sparql-query","Accept":"application/sparql-results+json"})
                    with urlopen(req,timeout=30) as response:
                        assert response.status==200 and response.headers.get_content_type()=="application/sparql-results+json"
                        got=json_rows(response.read(),c["columns"])
                    assert equivalent(got,c["strict11"]),(reuse,c["label"],got,c["strict11"])
                    table=client.query(c["query"])
                    assert isinstance(table,Table) and table.columns==tuple(c["columns"])
                    rows=[[("" if v is None else v) for v in row] for row in table.rows]
                    assert equivalent(rows,c["strict11"]),(reuse,c["label"],rows,c["strict11"])
                    assert (db/"HEAD").read_bytes()==original
            print(f"Actual managed HTTP AVG: {len(CASES)} exact JSON and {len(CASES)} Python SDK TSV queries, reuse={reuse}",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("binary",type=Path)
    qualify(parser.parse_args().binary.resolve())
