"""Pure four-arm exact Degree acceptance; raw parsing only, no execution."""
import long_receipt_oracle as receipt
def need(ok,msg):
    if not ok:raise ValueError(msg)
def evaluate(raws):
    need(type(raws) is list and len(raws)==4,'all four complete guarded ABBA raw receipts')
    arms=[receipt.parse(raw,mode) for raw,mode in zip(raws,('off','on','on','off'))]
    need(all(len(a['classes'])==6 and all(c['sum_timed_ns']>=100_000_000 for c in a['classes']) for a in arms),'all classes 100ms in all four arms')
    pairs=[]
    for ai,bi in ((0,1),(3,2)):
        rows=[]
        for a,b in zip(arms[ai]['classes'],arms[bi]['classes']):
            need(a['class']==b['class'] and a['bag_sha256']==b['bag_sha256'] and a['samples']==b['samples'] and a['warmups']==b['warmups'],'same exact tested class/bag/count')
            dq=b['timed_qps']/a['timed_qps']-1
            d95=b['p95_ns']/a['p95_ns']-1
            d99=b['p99_ns']/a['p99_ns']-1
            gate=(dq>=.10 and d95<=-.10 and d99<=.05) if a['class']<2 else (dq>=-.05 and d95<=.05 and d99<=.05)
            rows.append({'class':a['class'],'qps_delta':dq,'p95_delta':d95,'p99_delta':d99,'gate':gate})
        pairs.append({'off_arm':ai,'on_arm':bi,'classes':rows})
    return {'pairs':pairs,'all_pass':all(c['gate'] for p in pairs for c in p['classes']),'arms':arms}
