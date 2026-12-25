"""Bounded refusal drain: exact response, late write, input cap, lifetime,
capacity, shutdown and real Endpoint connection-admission isolation."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from urllib.request import Request, urlopen

from triplebit_http.refusal_drain import (
    BUSY_RESPONSE, CAPACITY, DEADLINE_SECONDS, MAX_DRAIN_BYTES, RefusalDrain)
from triplebit_http.server import Endpoint


def until(predicate,seconds=1):
    deadline=monotonic()+seconds
    while not predicate():
        assert monotonic()<deadline,"condition not reached"
        sleep(.002)


def read_response(sock):
    sock.settimeout(2)
    parts=[]
    while chunk:=sock.recv(4096):
        parts.append(chunk)
    return b"".join(parts)


def socketpair():
    a,b=socket.socketpair()
    b.settimeout(2)
    return a,b


def unit():
    drain=RefusalDrain()
    released=[]
    original=drain._release
    def observe(state,active):
        if not state.released:
            released.append((state.drained,state.written,monotonic()-state.deadline+DEADLINE_SECONDS))
        return original(state,active)
    drain._release=observe
    pairs=[]
    resume=Event()
    try:
        def pair():
            sockets=socketpair()
            pairs.append(sockets)
            return sockets

        # Complete 503/FIN arrives before the client sends late POST
        # bytes. Its other half remains readable briefly.
        server,client=pair()
        assert drain.offer(server)
        assert read_response(client)==BUSY_RESPONSE
        client.sendall(b"late request body")
        client.shutdown(socket.SHUT_WR)
        until(lambda:server.fileno()==-1)
        assert released[-1][:2]==(len(b"late request body"),len(BUSY_RESPONSE))

        # Truncated request followed by EOF is just discarded.
        server,client=pair()
        client.sendall(b"POST /v1/spar")
        client.shutdown(socket.SHUT_WR)
        assert drain.offer(server)
        assert read_response(client)==BUSY_RESPONSE
        until(lambda:server.fileno()==-1)
        assert released[-1][0]==len(b"POST /v1/spar")

        # Input byte cap: exact count observed from actual socket
        # receives, never more than the fixed 64 KiB.
        server,client=pair()
        assert drain.offer(server)
        assert read_response(client)==BUSY_RESPONSE
        client.sendall(b"x"*MAX_DRAIN_BYTES)
        until(lambda:server.fileno()==-1)
        assert released[-1][0]==MAX_DRAIN_BYTES,released[-1]

        # No body or peer EOF: absolute monotonic lifetime still frees
        # the slot, despite the client keeping its write side open.
        server,client=pair()
        assert drain.offer(server)
        assert read_response(client)==BUSY_RESPONSE
        until(lambda:server.fileno()==-1)
        assert released[-1][0]==0
        # Allow scheduler observation slack, but code uses the hard
        # monotonic deadline, not an inactivity-reset timer.
        assert DEADLINE_SECONDS-.005 <= released[-1][2] < .5,released[-1]

        # Fixed capacity includes all active AND queued descriptors.
        burst=[pair() for _ in range(CAPACITY+1)]
        # Test-only selector scheduling pause: guarantee all 16 offers
        # remain pending while the 17th is tried. Do not rely on the
        # scheduler filling the cap within a 100ms timing window.
        entered=Event()
        register=drain._register_pending
        def pause_register(active):
            entered.set()
            assert resume.wait(2)
            register(active)
        drain._register_pending=pause_register
        drain._wake()
        assert entered.wait(1)
        for server,client in burst[:CAPACITY]:
            assert drain.offer(server)
        assert not drain.offer(burst[-1][0])
        # Overflow never transfers ownership.
        assert burst[-1][0].fileno()!=-1
        # Shutdown must stop and release retained/queued sockets.
        began=monotonic()
        resume.set()
        drain.close()
        assert monotonic()-began<1
        assert not drain._thread.is_alive()
        assert all(server.fileno()==-1 for server,_ in burst[:CAPACITY])
        assert burst[-1][0].fileno()!=-1
        assert drain._pending.empty()
        assert all(n<=MAX_DRAIN_BYTES for n,_,_ in released)
        assert not drain.offer(burst[-1][0])
        print("socketpair exact 503, late/truncated body, 64 KiB cap, 100ms deadline, capacity and shutdown")
    finally:
        resume.set()
        drain.close()
        for a,b in pairs:
            a.close();b.close()


def actual_endpoint(binary,root):
    snapshot=root/"fixture.tb"
    subprocess.run([binary,"build","-",snapshot],input=b'<urn:s> <urn:p> <urn:o> .\n',check=True)
    service=Endpoint(binary,snapshot,workers=1,queue_size=0,request_header_timeout_ms=2000)
    thread=Thread(target=service.serve_forever,kwargs={"poll_interval":.01})
    thread.start()
    host=("127.0.0.1",service.server_port)
    holders=[]; rejected=[]
    drain=service._refusal_drain
    assert drain is not None

    def connect():
        sock=socket.create_connection(host,timeout=2)
        rejected.append(sock)
        return sock

    try:
        # Real connection slots occupied by incomplete headers. Do not
        # take engine admission slots or add worker capacity.
        for _ in range(3):  # workers + queue + 2
            sock=socket.create_connection(host,timeout=2)
            holders.append(sock)
            sock.sendall(b"POST /v1/sparql")
        until(lambda:service._slots._value==0,.8)
        # The early refusal path sends its exact original compact 503.
        late=connect()
        assert read_response(late)==BUSY_RESPONSE
        late.sendall(b" late headers\r\n\r\nbody")
        late.shutdown(socket.SHUT_WR)
        late.close()
        truncated=connect()
        truncated.sendall(b"POST /v1/sparql\r\n")
        truncated.shutdown(socket.SHUT_WR)
        assert read_response(truncated)==BUSY_RESPONSE
        truncated.close()
        until(lambda:drain._slots._value==CAPACITY)
        # Real early refusal with a large declared body and a slow/idle
        # peer. The independent discard cap/deadline release the drain
        # capacity without reading/executing a SPARQL operation.
        large=connect()
        assert read_response(large)==BUSY_RESPONSE
        large.sendall(b"X"*MAX_DRAIN_BYTES)
        until(lambda:drain._slots._value==CAPACITY)
        large.close()
        idle=connect()
        assert read_response(idle)==BUSY_RESPONSE
        until(lambda:drain._slots._value==CAPACITY)
        idle.close()
        # No handler or engine created for rejected sockets.
        assert not service._children
        # Separate real overload burst and a client retaining its write
        # side: read half-close remains bounded. Overflow may early
        # close; no attempt to retry or silently enlarge queue.
        burst=[connect() for _ in range(CAPACITY+4)]
        complete=0
        for sock in burst:
            try:
                response=read_response(sock)
                if response==BUSY_RESPONSE:
                    complete+=1
                else:
                    assert not response or BUSY_RESPONSE.startswith(response)
            except (ConnectionResetError,BrokenPipeError):
                pass
        assert complete>0
        # The one drain thread plus bounded cap are independent of the
        # request/engine slots. Hold peers open, then release original
        # admitted header holders and confirm a fresh query succeeds.
        for sock in holders:
            sock.close()
        holders.clear()
        until(lambda:service._slots._value==3,2)
        req=Request(f"http://127.0.0.1:{host[1]}/v1/sparql",data=b"ASK { <urn:s> <urn:p> <urn:o> }",
                    headers={"Content-Type":"application/sparql-query"})
        with urlopen(req,timeout=3) as response:
            assert response.status==200 and json.load(response)["boolean"] is True
        assert len(service._children)==1
        print(f"real endpoint bounded early refusal: {complete}/{len(burst)} complete burst 503; fresh read exact")
    finally:
        for sock in holders+rejected:
            sock.close()
        service.shutdown()
        thread.join(timeout=2)
        began=monotonic()
        service.server_close()
        assert monotonic()-began<2 and not drain._thread.is_alive()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    a=p.parse_args()
    unit()
    with TemporaryDirectory(prefix="tb-refusal-drain-test-") as tmp:
        actual_endpoint(a.binary.resolve(),Path(tmp))
