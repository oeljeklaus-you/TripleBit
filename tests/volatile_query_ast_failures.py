"""Fixed private worker correctness only. No timing or RLIMIT-exhaustion claim."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
from volatile_query_ast_protocol import Q, INSERT, ROW, EMPTY, query, update, frames

TIMEOUT = Q + ' #ast-test-timeout\n'
BAD_ALLOC = Q + ' #ast-test-bad-alloc\n'
LIMIT = 1 << 20

def parse(raw, records):
    # Same exact framing as the prior wire oracle, plus the explicitly
    # whitelisted underscore-bearing MEMORY_LIMIT error token.
    ready, tail = raw.split(b'\n', 1)
    assert re.fullmatch(rb'READY volatile-v1 [0-9a-f]{32} 134217728', ready)
    out = []
    for kind, text, ver, ok, media, payload, admit in records:
        h, tail = tail.split(b'\n', 1)
        m = re.fullmatch(rb'(OK|ERR) (0|[1-9][0-9]*) ([a-zA-Z0-9/+-]+|MEMORY_LIMIT) (0|[1-9][0-9]*)', h)
        assert m and int(m[2]) == ver and (m[1] == b'OK') == ok and m[3].decode() == media
        n = int(m[4])
        assert 0 <= n <= 16*LIMIT and len(tail) >= n
        body, tail = tail[:n], tail[n:]
        assert payload is not None and body == payload
        out.append((h,body))
    assert tail == b''
    return out

def call(binary, cwd, data, cache):
    argv = [str(binary), 'memory-session', '--address-space-mib', '128', '--timeout-ms', '5000']
    if cache:
        argv.append('--reuse-small-query-ast')
    cwd.mkdir()
    env = {**os.environ, "TMPDIR": str(cwd), "TMP": str(cwd), "TEMP": str(cwd)}
    result = subprocess.run(argv, input=data, capture_output=True, cwd=cwd, env=env, timeout=25)
    assert len(result.stdout) < 65536 and not list(cwd.iterdir())
    return result

def exact_counts(result, counts):
    assert result.stderr == ('VOLATILE_AST_EXACT ' + ' '.join(map(str, counts)) + '\n').encode()

def hit_fault(binary, root, raw, type_, payload, diag):
    # Graph version1 is established before the first exact cache key. Fault
    # response has no partial result, and the next two queries must return the
    # same current graph row; the diagnostic proves reparse and then hit.
    regular = [update(1, INSERT, b'{"deleted":0,"inserted":1}\n')] + [query(raw,1,ROW,True)]*4
    expected = regular.copy()
    if diag:
        expected[2] = query(raw,1,payload,False,type_,False)
    base = call(binary, root/'base', frames(regular), False)
    assert base.returncode == 0 and base.stderr == b''
    base_wire = parse(base.stdout, regular)
    cached = call(binary, root/'memo', frames(regular), True)
    assert cached.returncode == 0
    wire = parse(cached.stdout, expected)
    if diag:
        exact_counts(cached, (4,2,2,2,1))
        assert wire[:2] == base_wire[:2] and wire[3:] == base_wire[3:]
    else:
        assert cached.stderr == b'' and wire == base_wire

def exact_size(n):
    # Parser sees the same flat SELECT and comment; raw key length alone varies.
    return Q + ' #' + 'x' * (n-len(Q)-3) + '\n'

def boundaries(binary, root, diag):
    small, large = exact_size(1024), exact_size(1025)
    assert len(small.encode()) == 1024 and len(large.encode()) == 1025
    records = [query(raw,0,EMPTY,len(raw)==1024) for raw in (small,small,large,large,small,small)]
    base = call(binary, root/'base', frames(records), False)
    cached = call(binary, root/'memo', frames(records), True)
    assert base.returncode == cached.returncode == 0 and base.stderr == b''
    assert parse(base.stdout,records) == parse(cached.stdout,records)
    if diag:
        exact_counts(cached, (6,2,4,2,1))
    else:
        assert cached.stderr == b''

def fatal_oversize(binary, root):
    record = [query(Q,0,EMPTY,True)]
    # Header is invalid before any body or request admission; fatal, no second
    # response, no clean-EOF diagnostic. Do not allocate/read the oversized body.
    wire = frames(record) + f'Q {LIMIT+1}\n'.encode()
    for cache in (False,True):
        r = call(binary, root/('memo' if cache else 'base'), wire, cache)
        assert r.returncode == 1
        parse(r.stdout, record)
        assert r.stderr == b'triplebit: invalid memory-session request size\n'

def main():
    binary = pathlib.Path(sys.argv[1]).resolve(strict=True)
    mode = sys.argv[2]
    assert mode in ('on','diag')
    diag = mode == 'diag'
    with tempfile.TemporaryDirectory(prefix='triplebit-ast-failure-') as t:
        root = pathlib.Path(t)
        for name in ('timeout','badalloc','boundaries','fatal'):
            (root/name).mkdir()
        hit_fault(binary, root/'timeout', TIMEOUT, 'REQUEST', b'query timed out', diag)
        hit_fault(binary, root/'badalloc', BAD_ALLOC, 'MEMORY_LIMIT', b'', diag)
        boundaries(binary, root/'boundaries', diag)
        fatal_oversize(binary, root/'fatal')
    if diag:
        print('VOLATILE_AST_ACTUAL_FAILURE cancellation=1 memory_exception_injection=1 recovered=4 hit_counts=4,2,2,2,1')
    else:
        print('VOLATILE_AST_NOHOOK_FAILURE_SENTINELS_PLAIN')
    print('VOLATILE_AST_OVERSIZE_EXACT key1024=admitted key1025=bypass frame1048577=fatal' if diag else 'VOLATILE_AST_OVERSIZE_WIRE_EXACT')
    print('VOLATILE_AST_FAILURES_EXACT_PASS')
if __name__ == '__main__':
    main()
