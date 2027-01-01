"""Fixed DSDM synthetic private-stage scope. Hard draft: no launch capability."""
SCOPE="Exact ECPP macro absent/on private MemorySession stage synthetic serial accepted operations; no Owner epoch/revision, durable, HTTP, multiwriter claim"
ROLES=("off","on")
ORDER=("off","on","on","off")
GROUPS=(("G0_s2_off_targets",4,7168,4096),("G1_s2_off_controls",6,13312,6144),("G2_s2_off_retained",4,8192,4096),("G2_s2_on_retained",4,8192,4096))
WIRE_GROUPS=(0,1,2,2)
S2_GROUPS=(0,0,0,1)
def wire_group(group):
    if type(group) is not int or not 0<=group<4:raise ValueError("exact fixed group index")
    return WIRE_GROUPS[group]
def s2_group(group):
    wire_group(group)
    return S2_GROUPS[group]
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
    return "0"+str(wire_group(group))
