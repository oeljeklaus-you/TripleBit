set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git diff --exit-code
# Exact validation lineage: approved product commit and its reviewed test-only
# corrections. Do not accept an arbitrary parent, merge or rewritten base.
validate_lineage() {
  test "$#" = 6 &&
  test "$1" = 7bee7e88b62c9fddb3a21cf190c515ca481ad0c1 &&
  test "$2" = 0c43f4133c6ce06e934a2464871827f71e824ea8 &&
  test "$3" = e01419f130b3c2c2e3b13159e5ff56a137393b26 &&
  test "$4" = 801bcc500dcf2db99b44b593e2ab07b5508f26b7 &&
  test "$5" = 6b8bfcb63486d2f20cbce5890bf52a904cde10d9 &&
  test "$6" = eb818e8a856652a76c95ca561230be81ff55b46d
}
expected_lineage=(
  7bee7e88b62c9fddb3a21cf190c515ca481ad0c1
  0c43f4133c6ce06e934a2464871827f71e824ea8
  e01419f130b3c2c2e3b13159e5ff56a137393b26
  801bcc500dcf2db99b44b593e2ab07b5508f26b7
  6b8bfcb63486d2f20cbce5890bf52a904cde10d9
  eb818e8a856652a76c95ca561230be81ff55b46d
)
validate_lineage "${expected_lineage[@]}"
# Synthetic adverse lineages: every missing/wrong slot and a second
# parent in the raw git parent list must fail exactly, not be normalized.
for i in 0 1 2 3 4 5; do
  bad=("${expected_lineage[@]}")
  bad[$i]=0000000000000000000000000000000000000000
  if validate_lineage "${bad[@]}"; then echo "wrong lineage accepted" >&2; exit 1; fi
done
bad=("${expected_lineage[@]}")
bad[0]=$'7bee7e88b62c9fddb3a21cf190c515ca481ad0c1\n0000000000000000000000000000000000000000'
if validate_lineage "${bad[@]}"; then echo "merge lineage accepted" >&2; exit 1; fi
if validate_lineage "${expected_lineage[@]:0:5}"; then echo "missing lineage accepted" >&2; exit 1; fi
raw_parent() { git cat-file -p "$1" | sed -n 's/^parent //p'; }
raw_tree() { git cat-file -p "$1" | sed -n 's/^tree //p'; }
validate_lineage "$(raw_parent HEAD)" \
  "$(raw_parent 7bee7e88b62c9fddb3a21cf190c515ca481ad0c1)" \
  "$(raw_parent 0c43f4133c6ce06e934a2464871827f71e824ea8)" \
  "$(raw_tree 7bee7e88b62c9fddb3a21cf190c515ca481ad0c1)" \
  "$(raw_tree 0c43f4133c6ce06e934a2464871827f71e824ea8)" \
  "$(raw_tree e01419f130b3c2c2e3b13159e5ff56a137393b26)"
expected_diff=$'M\t.github/workflows/ci.yml\nM\ttests/private_bucket_sharing/bucket_sharing.cpp\nM\ttests/private_bucket_sharing/build_pair.sh\nM\ttests/private_bucket_sharing/sanitizer.sh\nM\ttests/private_bucket_sharing/source-inputs.json'
test "$(git diff-tree --no-commit-id --name-status -r 7bee7e88b62c9fddb3a21cf190c515ca481ad0c1 HEAD | LC_ALL=C sort)" = "$expected_diff"
echo "exact S1 ancestry, ancestor trees and test-only leaf diff: verified"
sha256sum build/triplebit build/libtriplebit_core.a > "$RUNNER_TEMP/bucket-sharing-before.sha256"
find build/CMakeFiles/triplebit_core.dir -type f -name '*.o' -print0 | sort -z | xargs -0 sha256sum > "$RUNNER_TEMP/bucket-sharing-core.sha256"
test "$(wc -l < "$RUNNER_TEMP/bucket-sharing-core.sha256")" = 21
ar t build/libtriplebit_core.a > "$RUNNER_TEMP/bucket-sharing-core-members"
test "$(wc -l < "$RUNNER_TEMP/bucket-sharing-core-members")" = 21
test "$(sort -u "$RUNNER_TEMP/bucket-sharing-core-members" | wc -l)" = 21
cmake -S . -B build -DTRIPLEBIT_PRIVATE_MEMORY_SHARE_BUCKETS=ON
cmake --build build --parallel --target triplebit_bucket_sharing
sha256sum -c "$RUNNER_TEMP/bucket-sharing-before.sha256"
sha256sum -c "$RUNNER_TEMP/bucket-sharing-core.sha256"
ar t build/libtriplebit_core.a | cmp - "$RUNNER_TEMP/bucket-sharing-core-members"
out="$RUNNER_TEMP/triplebit-bucket-sharing"
mkdir "$out"
cp build/triplebit "$out/triplebit-macro-off"
cp build/triplebit_bucket_sharing "$out/triplebit-macro-on"
python3 - "$out" <<'PYCODE'
import hashlib
import json
import os
import pathlib
import shlex
import struct
import subprocess
import sys

build = pathlib.Path("build")
out = pathlib.Path(sys.argv[1])
normal = build / "CMakeFiles/triplebit.dir"
shared = build / "CMakeFiles/triplebit_bucket_sharing.dir"
def flag_map(path):
    return {k.strip(): v.strip() for line in path.read_text().splitlines()
            if line.startswith(("CXX_DEFINES =", "CXX_INCLUDES =", "CXX_FLAGS ="))
            for k, v in [line.split("=", 1)]}
off = flag_map(normal / "flags.make")
on = flag_map(shared / "flags.make")
assert set(off) == set(on) == {"CXX_DEFINES", "CXX_INCLUDES", "CXX_FLAGS"}
assert off["CXX_INCLUDES"] == on["CXX_INCLUDES"]
assert off["CXX_FLAGS"] == on["CXX_FLAGS"]
assert sorted(shlex.split(on["CXX_DEFINES"])) == sorted(
    shlex.split(off["CXX_DEFINES"]) + ["-DTRIPLEBIT_PRIVATE_MEMORY_SHARE_BUCKETS"])
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
def prove_links(build, left, right):
    root = build.resolve(strict=True)
    core = (root / "libtriplebit_core.a").resolve(strict=True)
    assert core.is_relative_to(root) and core.is_file()
    object_marker = "<expected-cli-object>"
    output_marker = "<expected-cli-output>"
    dependency_marker = "-Wl,--dependency-file=<expected-target-link.d>"
    markers = {object_marker, output_marker, dependency_marker}
    def existing_file(token):
        if token.startswith("-"):
            return None
        try:
            p = (root / token).resolve(strict=True)
        except (OSError, RuntimeError):
            return None
        return p if p.is_relative_to(root) and p.is_file() else None
    def same_file(token, expected):
        path = existing_file(token)
        return (path is not None and path.samefile(expected) and
                sha(path) == sha(expected))
    def normalize(tokens, target):
        assert not markers.intersection(tokens), "unexpected proof marker"
        args = list(tokens)
        obj = (root / f"CMakeFiles/{target}.dir/src/cli/main.cpp.o").resolve(strict=True)
        binary = (root / target).resolve(strict=True)
        assert obj.is_relative_to(root) and binary.is_relative_to(root)
        # Match only the actual expected object and output files.
        objects = [i for i, x in enumerate(args) if existing_file(x) == obj]
        assert len(objects) == 1 and args.count("-o") == 1, "CLI object/output count"
        output = args.index("-o") + 1
        assert output < len(args) and same_file(args[output], binary), "wrong CLI output"
        assert objects[0] != output, "CLI object/output overlap"
        args[objects[0]] = object_marker
        args[output] = output_marker
        # CMake may emit a target-specific dependency OUTPUT file.
        # Accept only the exact expected option/path once on each side.
        dependency = f"-Wl,--dependency-file=CMakeFiles/{target}.dir/link.d"
        dep_args = [x for x in args if x.startswith("-Wl,--dependency-file=")]
        assert dep_args in ([], [dependency]), "unexpected dependency output"
        if dep_args:
            args[args.index(dependency)] = dependency_marker
        core_count = sum(existing_file(x) == core for x in args)
        assert core_count >= 1, "common core archive absent"
        return args, core_count
    a, ac = normalize(left, "triplebit")
    b, bc = normalize(right, "triplebit_bucket_sharing")
    assert ac == bc and len(a) == len(b), "link operand multiplicity differs"
    for i, (x, y) in enumerate(zip(a, b)):
        if x == y:
            continue
        # Every other flag/order/count is exact. Only spelling of an
        # existing file inside build may differ, with inode and SHA proof.
        p, q = existing_file(x), existing_file(y)
        assert (p is not None and q is not None and p.samefile(q) and
                sha(p) == sha(q)), f"unmatched linker operand {i}"
    return ac
def safe_tokens(tokens):
    # These are compiler-generated arguments, not credentials.
    # Bound diagnostic size and replace any runner-specific prefixes.
    prefixes = [(os.environ.get("GITHUB_WORKSPACE", ""), "<workspace>"),
                (os.environ.get("RUNNER_TEMP", ""), "<runner-temp>")]
    result = []
    for token in tokens[:128]:
        for prefix, label in prefixes:
            if prefix:
                token = token.replace(prefix, label)
        result.append(token[:512])
    return {"count": len(tokens), "tokens": result}
left = shlex.split((normal / "link.txt").read_text())
right = shlex.split((shared / "link.txt").read_text())
try:
    shared_core_link_count = prove_links(build, left, right)
except Exception:
    print(json.dumps({"normal_link": safe_tokens(left),
                      "shared_link": safe_tokens(right)}, sort_keys=True), flush=True)
    raise
cache = dict(line.split("=", 1) for line in (build / "CMakeCache.txt").read_text().splitlines()
             if line.startswith(("CMAKE_CXX_COMPILER:FILEPATH=", "CMAKE_BUILD_TYPE:STRING=")))
assert cache["CMAKE_BUILD_TYPE:STRING"] == "Release"
compiler = pathlib.Path(cache["CMAKE_CXX_COMPILER:FILEPATH"])
files = {p.name: {"sha256": sha(p), "size": p.stat().st_size}
         for p in (out / "triplebit-macro-off", out / "triplebit-macro-on")}
assert files["triplebit-macro-off"]["sha256"] != files["triplebit-macro-on"]["sha256"]
for name,info in files.items():
    with (out/name).open("rb") as fp: header=fp.read(64)
    assert info["size"] <= 16*1024*1024 and header[:7]==b"\x7fELF\x02\x01\x01"
    assert struct.unpack_from("<H",header,18)[0]==62 # Linux x86-64 ELF
pins=json.loads(pathlib.Path("tests/private_bucket_sharing/source-inputs.json").read_text())
for rel,want in pins["files"].items():
    assert sha(pathlib.Path(rel))==want, rel
assert pins["base"]=="e01419f130b3c2c2e3b13159e5ff56a137393b26"
objpins={line.split("  ",1)[1]:line.split("  ",1)[0] for line in
         (pathlib.Path(os.environ["RUNNER_TEMP"])/"bucket-sharing-core.sha256").read_text().splitlines()}
assert len(objpins)==21
for rel,want in objpins.items():assert sha(pathlib.Path(rel))==want
manifest = {
    "kind": "volatile-bucket-sharing-validation-v1",
    "source": os.environ["GITHUB_SHA"],
    "tree": subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip(),
    "compiler": subprocess.check_output([str(compiler), "--version"], text=True).splitlines()[0],
    "compiler_sha256": sha(compiler),
    "build_type": "Release",
    "core_sha256": sha(build / "libtriplebit_core.a"),
    "core_size": (build / "libtriplebit_core.a").stat().st_size,
    "core_members": (pathlib.Path(os.environ["RUNNER_TEMP"])/"bucket-sharing-core-members").read_text().splitlines(),
    "core_objects": objpins,
    "source_input_sha256": sha(pathlib.Path("tests/private_bucket_sharing/source-inputs.json")),
    "isolated_base": pins["base"],
    "original_e014_baseline_built": False,
    "default_overhead_comparison": "not measured",
    "common_core_link_count": shared_core_link_count,
    "common_cxx_flags": off["CXX_FLAGS"],
    "sharing_extra_define": "TRIPLEBIT_PRIVATE_MEMORY_SHARE_BUCKETS",
    "normal_cli_object_sha256": sha(normal / "src/cli/main.cpp.o"),
    "shared_cli_object_sha256": sha(shared / "src/cli/main.cpp.o"),
    "compile_flags_and_link_inputs_match_except_define_and_cli_object": True,
    "files": files,
}
(out / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
PYCODE
python3 tests/memory_session_protocol.py "$out/triplebit-macro-off" > "$out/macro-off.jsonl"
python3 tests/memory_session_protocol.py "$out/triplebit-macro-on" > "$out/macro-on.jsonl"
python3 - "$out" <<'PYCODE'
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
def normalized(path):
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert records[-1] == {"event": "complete", "pass_": True}
    blank = 0
    for rec in records:
        if rec["event"] == "ready":
            del rec["epoch"]
        elif rec["event"] == "frame":
            del rec["elapsed_ms"]
            # Existing independent wire test checks the only blank-node SELECT
            # for two distinct valid blank identities; random labels differ.
            if (rec["kind"], rec["version"], rec["type"]) == ("Q", 4, "text/tab-separated-values"):
                del rec["sha256"]
                del rec["bytes"]
                blank += 1
    assert blank == 1
    return records
assert normalized(out/"macro-off.jsonl") == normalized(out/"macro-on.jsonl"), "semantic trace mismatch"
print("exact paired protocol semantics (only epoch/timing/blank labels normalized)")
PYCODE
python3 tests/private_bucket_sharing/durable_pair.py "$out/triplebit-macro-off" "$out/triplebit-macro-on" > "$out/durable.txt"
cat "$out/durable.txt"
python3 - "$out" <<'PYCODE'
import pathlib,sys,json
out=pathlib.Path(sys.argv[1])
p=out/"manifest.json"
data=json.loads(p.read_text())
assert (out/"durable.txt").read_text()=="PASS S1 macro-off/on two-way managed checkpoint/WAL/stale/backup/restore exact RDF\n"
data.update({"wire_exact_normalized":True,"durable_cross_arm_exact":True,"performance_executed":False})
p.write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")
PYCODE
(cd "$out"; sha256sum triplebit-macro-off triplebit-macro-on manifest.json macro-off.jsonl macro-on.jsonl durable.txt > SHA256SUMS)
cmake -S . -B build -DTRIPLEBIT_PRIVATE_MEMORY_SHARE_BUCKETS=OFF
sha256sum -c "$RUNNER_TEMP/bucket-sharing-before.sha256"
sha256sum -c "$RUNNER_TEMP/bucket-sharing-core.sha256"
ar t build/libtriplebit_core.a | cmp - "$RUNNER_TEMP/bucket-sharing-core-members"
grep -Fx 'TRIPLEBIT_PRIVATE_MEMORY_SHARE_BUCKETS:BOOL=OFF' build/CMakeCache.txt
git diff --exit-code
