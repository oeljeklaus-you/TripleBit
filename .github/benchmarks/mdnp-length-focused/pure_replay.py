import sys,json
r={};exec(sys.argv[1],r);cert=sys.argv[2].encode();n=cases=roles=0
for mode in ('off','on'):
 for s2 in (0,1):
  for persist in (0,1):
   total=108 if persist else 103;roles+=1
   raw=r['expected_rows'](cert,mode,s2,persist);assert r['parse'](raw,cert,mode,s2,persist)['cases']==total;cases+=total
   lines=raw.splitlines(keepends=True)
   for i in range(total):
    toks=lines[i].rstrip(b'\n').split(b' ')
    for j in (1,2,3,7,10,11,12,13,14,15,16,17,18):
     bad=toks.copy();bad[j]=b'BOGUS'
     changed=lines.copy();changed[i]=b' '.join(bad)+b'\n'
     try:r['parse'](b''.join(changed),cert,mode,s2,persist)
     except ValueError:n+=1
     else:raise AssertionError('bad raw accepted')
   for altered in (raw[:-1],raw+b'garbage\n',b''.join(lines[:-2])+f'LF_LIFECYCLE 9\nLF_TERMINAL {total}\n'.encode(),b''.join(lines[:5]+lines[6:])):
    try:r['parse'](altered,cert,mode,s2,persist)
    except ValueError:n+=1
    else:raise AssertionError('bad terminal or missing row')
   try:r['parse'](raw,cert,mode,s2,1-persist)
   except ValueError:n+=1
   else:raise AssertionError('persistence scope mixup')
print(json.dumps({'roles':roles,'exact_positive_cases':cases,'tampered_rejects':n,'native':False,'performance_claim':False}))
