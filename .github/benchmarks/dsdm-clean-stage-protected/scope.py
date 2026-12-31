"""Fixed DSDM synthetic private-stage scope. Hard draft: no launch capability."""
SCOPE="Exact tiny dispatch isolated both-ON DSDM private MemorySession stage synthetic serial accepted operations; no Owner epoch/revision, durable, HTTP, multiwriter claim"
ROLES=("baseline","candidate")
ORDER=("baseline","candidate","candidate","baseline")
GROUPS=(("G1_mid_targets",5,9216,5120),("G2_upper_targets",3,3072,3072),("G3_upper_controls",3,3072,3072),("G4_short_controls",7,346112,7168))
PAIRS=((0,1),(3,2))
FLOOR_NS=100000000
AS_SOFT=268435456
AS_HARD=1073741824
AGG_RSS_MAX=1073741824
OUTPUT_MAX=1048576
SCRATCH_MAX=1342177280
WORK_MIN=5368709120
TMP_MIN=2147483648
ARM_NS=180000000000
BODY_NS=175000000000
BATCH_NS=720000000000
NATIVE_AUTHORITY=None
UINT64_MAX=(1<<64)-1
def u64_ns(x):
    return type(x) is int and 0<=x<=UINT64_MAX
def group_argv(group):
    if type(group) is not int or not 0<=group<4:raise ValueError("exact fixed group index")
    return "0"+str(group)
