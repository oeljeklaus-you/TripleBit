"""Fixed explicit job-to-group binding; no runtime authorization itself."""
GROUPS={'pfr-abba-g1':1,'pfr-abba-g2':2,'pfr-abba-g3':3,'pfr-abba-g4':4}
CALLS={1:1572864,2:1572864,3:1572864,4:1572864}
CLASSES={1:(1,2,9),2:(3,4,10),3:(5,6,11),4:(7,8,12)}
def group_from_ci(ci):
    if type(ci) is not dict or ci.get('job') not in GROUPS or ci.get('run_attempt')!='1':
        raise ValueError('only reviewed exact first-attempt explicit group job')
    return GROUPS[ci['job']]
def selector(group):
    if type(group) is not int or group not in CALLS:raise ValueError('exact fixed group')
    return f'--group={group}'
def scope(group):
    return f'PFR group {group} fixed classes {CLASSES[group]}, exact {CALLS[group]} resident public queries per arm, 64 new 6144/12288-query batch totals and lossless every-query duration frequency each, one caller, public SELECT exact RDF bag, no cross-group aggregates, no HTTP/durable/concurrent claim'
