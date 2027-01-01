"""Fixed DSDM synthetic private-stage scope. Hard draft: no launch capability."""
SCOPE="Exact clean B1 dual posting W private MemorySession stage synthetic serial accepted operations; B1 and S2 fixed ON, MCS OFF, dual macro absent/1; no Owner epoch/revision, durable, HTTP, multiwriter claim"
ROLES=("off","on")
ORDER=("off","on","on","off")
GROUPS=(("WA",4,4096,2048),("WB",4,11264,2048))
PAIRS=((0,1),(3,2))
FLOOR_NS=100000000
AS_SOFT=268435456
AS_HARD=1073741824
AGG_RSS_MAX=1073741824
OUTPUT_MAX=1048576 # unchanged per metadata/artifact receipt, not native wire
NATIVE_OUTPUT_MAX=65536
FSIZE_SOFT=65536
FSIZE_HARD=65536
SCRATCH_MAX=1342177280
WORK_MIN=5368709120
TMP_MIN=2147483648
ARM_NS=180000000000
BODY_NS=175000000000
BATCH_NS=720000000000
GROUP_BRANCHES=('validation/b1-dual-posting-w-clean-protected-wa-20270101', 'validation/b1-dual-posting-w-clean-protected-wb-20270101')
NATIVE_AUTHORITY=None
UINT64_MAX=(1<<64)-1
def u64_ns(x):
    return type(x) is int and 0<=x<=UINT64_MAX
def group_argv(group):
    raise RuntimeError("HARD: B1 W native helpers are compiled for a fixed group and accept no arguments")
