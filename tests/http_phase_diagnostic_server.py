"""Private diagnostic wrapper around the exact production HTTP server.

One serial synthetic request at a time. No route, queue, encoding or
protocol change. Stage records go to stderr only after successful/failed
handler return; compare their sums with the same request, not previous
workload p50 differences. Do not run with real credentials or workloads.
"""
import json
import sys
import threading
import time

from triplebit_http import server

lock=threading.Lock()
active=None
connections={}

def now():
    return time.perf_counter_ns()

def add(name,elapsed):
    with lock:
        if active is not None:
            active[name]=active.get(name,0)+elapsed

def mark(**fields):
    with lock:
        if active is not None:
            active.update(fields)

def wrap_timed(owner,name,field):
    original=getattr(owner,name)
    def timed(*args,**kwargs):
        started=now()
        try:
            return original(*args,**kwargs)
        finally:
            add(field,now()-started)
    setattr(owner,name,timed)

original_process=server.Endpoint.process_request
def process(self,request,address):
    with lock:
        connections[id(request)]={"accepted":now()}
    return original_process(self,request,address)
server.Endpoint.process_request=process

original_connection=server.Endpoint._handle_connection
def connection(self,request,address):
    with lock:
        connections[id(request)]["started"]=now()
    try:
        return original_connection(self,request,address)
    finally:
        with lock:
            connections.pop(id(request),None)
server.Endpoint._handle_connection=connection

original_sparql=server.Handler.sparql_execute
def sparql(self,*args,**kwargs):
    global active
    started=now()
    request_id=self.headers.get("X-TripleBit-Query-ID")
    with lock:
        assert active is None,"diagnostic requires one serial SPARQL request"
        accepted=connections[id(self.connection)]
        active={"request_id":request_id,"accepted_to_sparql_ns":started-accepted["accepted"],
            "handler_queue_ns":accepted["started"]-accepted["accepted"],
            "header_body_admission_ns":started-accepted["started"]}
    try:
        return original_sparql(self,*args,**kwargs)
    finally:
        ended=now()
        with lock:
            entry=active
            entry["sparql_total_ns"]=ended-started
            active=None
        # Single os-level write per trace line is desirable when native
        # stderr is inherited into the same server log.
        import os
        os.write(2,("TB_HTTP_PHASE "+json.dumps(entry,separators=(",",":"))+"\n").encode())
server.Handler.sparql_execute=sparql

original_execute=server.Endpoint.execute
def execute(self,*args,**kwargs):
    started=now()
    mark(execute_started=started)
    try:
        return original_execute(self,*args,**kwargs)
    finally:
        add("execute_ns",now()-started)
server.Endpoint.execute=execute

original_dispatch=server.Endpoint._dispatch
def dispatch(self,*args,**kwargs):
    started=now()
    with lock:
        if active is not None:
            active["execute_to_dispatch_ns"]=started-active["execute_started"]
    try:
        return original_dispatch(self,*args,**kwargs)
    finally:
        add("dispatch_ns",now()-started)
server.Endpoint._dispatch=dispatch

original_protocol=server.Endpoint._execute
def protocol(self,*args,**kwargs):
    owner=threading.get_ident()
    before=self._children.get(owner)
    started=now()
    try:
        return original_protocol(self,*args,**kwargs)
    finally:
        after=self._children.get(owner)
        add("protocol_ns",now()-started)
        mark(child_pid=after.pid if after is not None else None,
             child_created=int(after is not before),engine_owner=owner)
server.Endpoint._execute=protocol

original_tmp=server.tempfile.TemporaryFile
def temporary_file(*args,**kwargs):
    started=now()
    try:
        return original_tmp(*args,**kwargs)
    finally:
        add("temp_create_ns",now()-started)
        add("temp_creates",1)
server.tempfile.TemporaryFile=temporary_file

wrap_timed(server,"preferred_type","negotiation_ns")
wrap_timed(server,"encode_bindings","json_encode_ns")
wrap_timed(server.shutil,"copyfileobj","response_copy_ns")
wrap_timed(server.Handler,"reply","reply_headers_ns")

if __name__=="__main__":
    server.main()
