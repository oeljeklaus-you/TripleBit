"""Independent control-only cohort using exact immutable original WPR RDF oracle."""
import copy
import wprd_resident_model as baseline
COUNTS={0:(655360,327680),3:(131072,32768),4:(65536,16384),5:(65536,32768),6:(131072,65536),7:(65536,32768),8:(262144,65536),9:(131072,16384)}
GROUPS={0:[0],3:[3,4],4:[5,6],5:[7,8],6:[9]}
GAMMA_EXTRA_BITS=1465000
CAP=1048576
S=175000000000
def model():
 assert 16*S*1000**3 < GAMMA_EXTRA_BITS**2*2718*693**2
 old=baseline.model()
 cases=copy.deepcopy(old['cases'])
 for c,(e,s) in COUNTS.items():
  assert not cases[c]['primary'] and e>=cases[c]['explain_calls'] and s>=cases[c]['select_calls']
  cases[c]['explain_calls']=e;cases[c]['select_calls']=s
 groups=[]
 for g,ids in GROUPS.items():
  assert ids==old['groups'][g]['cases']
  n=sum(sum(COUNTS[c]) for c in ids)
  cap=32768+sum((2*n+GAMMA_EXTRA_BITS+7)//8 for c in ids for n in COUNTS[c])
  assert cap<=CAP
  groups.append(dict(id=g,cases=ids,calls=n,wire_worst=cap))
 assert sum(g['calls'] for g in groups)==2097152 and set(COUNTS)==set(c for ids in GROUPS.values() for c in ids)
 assert 1 not in GROUPS and 2 not in GROUPS
 return dict(kind='wprd-control-only-exact-gamma-v1',cases=cases,groups=groups,api=['EXPLAIN','SELECT'],warmups_per_api=128,floor_ns=100000000,adverse_max_pct=5,gamma_extra_bits=GAMMA_EXTRA_BITS,max_call_ns=10000000000,arm_clock_bound_ns=S,wire_cap=CAP,raw_count='complete exact sorted duration multiset (no chronology); binary canonical gamma gaps and counts; true direct wall separately',native=False)
