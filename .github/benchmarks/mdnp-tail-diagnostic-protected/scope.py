"""One exact old/new ON tail attribution group; no separate performance qualification."""
SCOPE="Exact MDNP old ON vs eligibility-isolated new ON, S2 absent, three fixed serial stage controls; diagnostic only, no throughput or merge claim"
ROLES=("old","new")
ORDER=("old","new","new","old")
GROUPS=(("G0_tail_diagnostic",3,73728,3072),)
WIRE_GROUPS=(0,)
S2_GROUPS=(0,)
def wire_group(group):
    if type(group) is not int or group!=0:raise ValueError("one exact diagnostic group")
    return 0
def s2_group(group):
    wire_group(group)
    return 0
PAIRS=((0,1),(3,2))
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
    wire_group(group)
    return "d0"
