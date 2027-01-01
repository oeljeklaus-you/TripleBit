#!/usr/bin/env python3
"""HARD pure receipt matcher; no native launch or timing."""
import json,sys
def expected_bytes(doc,role):
    if type(role) is not str or role not in ('off','on'):raise ValueError('role')
    out=[]
    for c in doc[role]:
        out.append('B1DUAL_CASE '+c['label']+' '+str(c['deleted'])+' '+str(c['inserted'])+' '+' '.join(map(str,c['witness']))+'\n')
    out.append('B1DUAL_OK '+str(len(doc[role]))+' 3\n')
    return ''.join(out).encode('ascii')
def verify(raw,doc,role):
    wanted=expected_bytes(doc,role)
    if type(raw) is not bytes or raw!=wanted:raise ValueError('exact canonical byte receipt mismatch')
    return {'role':role,'bytes':len(raw),'cases':len(doc[role]),'retained':3,'timing':False}
if __name__=='__main__':
    raise SystemExit('HARD HOLD: no actual receipt entry')
