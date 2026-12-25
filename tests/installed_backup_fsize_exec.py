import os, resource, signal, sys
cap=int(sys.argv[1]);resource.setrlimit(resource.RLIMIT_FSIZE,(cap,cap))
signal.signal(signal.SIGXFSZ,signal.SIG_IGN)
# Explicit scoped injection in the backup CLI only, never the driver or service.
if sys.argv[2] != "-":
 os.environ["LD_PRELOAD"]=sys.argv[2]
os.execv(sys.argv[3],sys.argv[3:])
