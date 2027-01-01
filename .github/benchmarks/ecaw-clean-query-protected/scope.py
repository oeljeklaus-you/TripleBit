"""Fixed ECAW primary17 synthetic resident query scope. Hard draft: no launch capability."""
SCOPE="Exact clean ECAW primary17 resident Store query synthetic read-only pre-parsed callback queries; no disk HTTP corpus SQL planner or global graph DB claim"
ROLES=("off","on")
ORDER=("off","on","on","off")
GROUPS=(("G0_dense_targets",4,53248,4096),("G1_boundary_controls",4,131072,4096),("G2_shape_controls",4,122880,4096),("G3_short_and_streamed_controls",5,131072,5120))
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
