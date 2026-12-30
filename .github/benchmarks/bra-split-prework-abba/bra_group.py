"""Fixed explicit job-to-group binding; no runtime authorization itself."""
GROUPS={'bra-abba-g1':1,'bra-abba-g2':2,'bra-abba-g3':3,'bra-abba-g4':4}
CALLS={1:90112,2:589824,3:139264,4:139264}
CLASSES={1:(1,5,6,12),2:(2,9,10,11,13),3:(3,7),4:(4,8)}
def group_from_ci(ci):
    if type(ci) is not dict or ci.get('job') not in GROUPS or ci.get('run_attempt')!='1':
        raise ValueError('only reviewed exact first-attempt explicit group job')
    return GROUPS[ci['job']]
def selector(group):
    if type(group) is not int or group not in CALLS:raise ValueError('exact fixed group')
    return f'--group={group}'
def scope(group):
    return f'BRA group {group} fixed classes {CLASSES[group]}, exact {CALLS[group]} resident public queries per arm, 64 batch totals and lossless every-query duration frequency each, one caller, alternating P*/P+, no cross-group aggregates, no HTTP/durable/concurrent claim'
