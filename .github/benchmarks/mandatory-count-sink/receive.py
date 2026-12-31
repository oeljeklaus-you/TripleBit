"""Closed synthetic role receipt: exact fixture ordinal, scalar, routes and counters."""
def need(ok,msg):
    if not ok:raise ValueError(msg)
def expected():
    rows=[]
    for o in range(4):
        for rev in range(2):
            for name in ('h','a','b'):
                suffix=f'{o}-{rev}-{name}'
                rows.extend([(f'parsed-{suffix}',968,True),(f'direct-{suffix}',968,True)])
    rows.extend([('dense',16384,True),('sparse',128,True),('disjoint',0,True),('stream',2050,True),('equal',968,True),
                 ('star',968,False),('unbound',0,False),('distinct',128,False),('constant',968,False),
                 ('worker2',968,False),('filter',968,False),('limit',968,False),('group',968,False),
                 ('expr',968,False),('optional',968,False),('same-predicate',968,False),('missing',0,False),
                 ('two-common',0,False),('repeated-endpoint',0,False),('disconnected',16384,False),
                 ('fixed-endpoint',8,False),('variable-predicate',1936,False),('distinct-star',968,False),
                 ('values',64,False),('select-distinct',968,False),('order',968,False),('having',968,False),
                 ('threshold-127',127,False),('threshold-2047',128,True),('threshold-2048',128,False),
                 ('dataset-default',968,True),('dataset-detail',968,False),('dataset-named',968,False),
                 ('dataset-from',968,False),('disk',968,False),('analyzed-resident',968,True)])
    return rows
def parse(raw,on):
    need(type(on) is bool,'exact role')
    need(type(raw) is bytes and 0<len(raw)<=65536 and raw.endswith(b'\n'),'exact bounded output')
    lines=raw[:-1].decode('ascii','strict').split('\n')
    cases=expected()
    need(len(lines)==len(cases)+2 and lines[-2:]==['cancel pre 0','done'],'exact case and cancellation receipts')
    result={}
    for line,(name,scalar,candidate) in zip(lines,cases):
        cols=line.split(' ')
        need(len(cols)==17 and cols[:2]==['case',name] and name not in result,'exact case order/label/arity')
        need(all(x.isdecimal() and (x=='0' or not x.startswith('0')) and len(x)<=20 for x in cols[2:]),'canonical unsigned numbers')
        vals=tuple(map(int,cols[2:]))
        need(all(x<2**64 for x in vals),'bounded counter')
        n,plan,profile,star,bgp_sub,bgp_rows,agg_rows,groups,opens,rows,chunks,encoded,disk_reads,disk_hits,batches=vals
        need(n==scalar,'exact independent scalar')
        need(plan==int(on and (candidate or name=='dataset-detail')) and profile==int(on and candidate),'exact physical route')
        need(star==int(name=='star'),'exact existing factorized star disposition')
        if candidate:
            need((bgp_sub,bgp_rows,agg_rows,groups)==(1,scalar,scalar,1),'exact actual top-level/algebra bag count counters')
            need(opens>0 and rows>0 and chunks>0 and encoded>0 and disk_reads==disk_hits==0,'actual resident scan evidence')
            if on:need(batches==0,'no fabricated aggregate batches')
        result[name]=vals
    return result
def verify(off,on):
    a,b=parse(off,False),parse(on,True)
    for name,scalar,candidate in expected():
        # Marker bytes differ only as expressly admitted. Ordinary join physical
        # counters and logical bag count must agree; batch count is intentionally
        # removed only in actual candidate. Detailed profile retains baseline.
        need(a[name][0]==b[name][0] and a[name][3:14]==b[name][3:14],'exact paired physical/logical receipt '+name)
        if not candidate:need(a[name][14]==b[name][14],'unchanged fallback aggregate batches '+name)
    return {'cases':len(a),'candidate':sum(int(x[2]) for x in expected()),'negative':sum(int(not x[2]) for x in expected()),'exact_typed_scalar':True,'exact_paired_physical':True,'pre_cancel':True,'benchmark':False}
