"""Fixed MDNP same-binary untimed qualification scope, no launch capability."""
SCOPE="MDNP exact same-qualified-binary correctness only; original four-arm ABBA per separate S2 state; no timing"
ROLES=("off","on")
ORDER=("off","on","on","off")
GROUPS=(("S2_absent",20,40,10),("S2_on",20,40,10))
S2_GROUPS=(0,1)
def wire_group(group):
    if type(group) is not int or group not in (0,1):raise ValueError("exact separate S2 group")
    return group
def s2_group(group):
    return wire_group(group)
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
    return "--qualify"
