#!/usr/bin/env python3
"""Build-policy qualification only: configure/dry-run/marker, no product execution."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

FEATURES = ("S2", "P1", "B1")
MACROS = ("TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY",
          "TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA",
          "TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION")
STACKS = {
    "default": (False, False, False),
    "s2": (True, False, False),
    "s2-p1": (True, True, False),
    "s2-b1": (True, False, True),
    "all": (True, True, True),
    "p1-only": (False, True, False),
}
CORE = set("""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp
src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp
src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp
src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp
src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split())


def need(ok, msg):
    if not ok:
        raise AssertionError(msg)


def env():
    result = os.environ.copy()
    # This is an exact build-policy test, not a test of an inherited user
    # compiler flag. Explicit variants supply the intended flags below.
    for key in ("CXXFLAGS", "CPPFLAGS", "CFLAGS", "MAKEFLAGS", "MFLAGS",
                "MAKEOVERRIDES", "TRIPLEBIT_VOLATILE_S2",
                "TRIPLEBIT_VOLATILE_P1", "TRIPLEBIT_VOLATILE_B1"):
        result.pop(key, None)
    return result


def run(root, args, *, rejected=False, expected_error=None):
    r = subprocess.run(args, cwd=root, env=env(), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, timeout=120, check=False)
    if rejected:
        need(r.returncode != 0 and (expected_error is None or expected_error in r.stdout),
             f"expected configuration rejection {args!r}: {r.stdout[-4000:]}")
    else:
        need(r.returncode == 0, f"configuration failed {args!r}: {r.stdout[-4000:]}")
    return r.stdout


def expected_macros(bits):
    return {m for m, enabled in zip(MACROS, bits) if enabled}


def option_args(bits):
    return [f"TRIPLEBIT_VOLATILE_{f}={'ON' if b else 'OFF'}"
            for f, b in zip(FEATURES, bits)]


def legacy_flags(bits):
    return " ".join(f"-D{m}=1" for m, b in zip(MACROS, bits) if b)


def policy_line(bits, mode):
    return ("mode=" + mode + " " +
            " ".join(f"{f}={'ON' if b else 'OFF'}" for f, b in zip(FEATURES, bits)) + "\n")


def verify_flags(args, expected, label):
    present = []
    for token in args:
        if token.startswith("-U") and token[2:].split("=", 1)[0] in MACROS:
            raise AssertionError(f"controlled undefinition: {label}")
        if token.startswith("-D") and token[2:].split("=", 1)[0] in MACROS:
            macro, sep, value = token[2:].partition("=")
            need(not sep or value == "1", f"ambiguous private macro {token}")
            present.append(macro)
    need(len(present) == len(set(present)) and set(present) == expected,
         f"nonuniform features {label}: {present} vs {expected}")


def normalized_signature(root, build, commands):
    # Preserve order within every actual compiler command; replace only the
    # two expected absolute root prefixes so baseline paths can differ.
    def norm(token):
        for path, marker in sorted(((str(root), "<SOURCE>"), (str(build), "<BUILD>")),
                                   key=lambda x: -len(x[0])):
            token = token.replace(path, marker)
        return token
    return sorted(tuple(norm(arg) for arg in args) for args in commands)


def cmake_commands(build):
    return [row.get("arguments") or shlex.split(row["command"])
            for row in json.loads((build / "compile_commands.json").read_text())]


def make_commands(raw):
    return [shlex.split(line) for line in raw.splitlines() if " -MMD -MP -c " in line]


def baseline_compare(baseline, candidate, tmp):
    old_cmake = tmp / "baseline-cmake"
    new_cmake = tmp / "cmake-default"
    run(baseline, ["cmake", "-S", str(baseline), "-B", str(old_cmake),
                   "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_TESTING=ON",
                   "-DBUILD_SHARED_LIBS=OFF", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"])
    need(normalized_signature(baseline, old_cmake, cmake_commands(old_cmake)) ==
         normalized_signature(candidate, new_cmake, cmake_commands(new_cmake)),
         "default CMake compiler commands changed")
    old_make = tmp / "baseline-make"
    new_make = tmp / "make-default"
    old_raw = run(baseline, ["make", f"BUILD={old_make}", "-n", "all", "test"])
    new_raw = run(candidate, ["make", f"BUILD={new_make}", "-n", "all", "test"])
    need(normalized_signature(baseline, old_make, make_commands(old_raw)) ==
         normalized_signature(candidate, new_make, make_commands(new_raw)),
         "default Make compiler commands changed")
    print("Exact default compiler command inventory matches unchanged baseline after path normalization")


def cmake_check(root, build, bits, settings, mode):
    run(root, ["cmake", "-S", str(root), "-B", str(build),
               "-DCMAKE_BUILD_TYPE=Release", "-DBUILD_TESTING=ON",
               "-DBUILD_SHARED_LIBS=OFF", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
               *["-D" + s for s in settings]])
    need((build / "triplebit-volatile-policy.txt").read_text() == policy_line(bits, mode),
         "exact CMake policy report")
    commands = json.loads((build / "compile_commands.json").read_text())
    expected = expected_macros(bits)
    core, scalar, cli, tests = [], [], [], []
    for row in commands:
        args = row.get("arguments") or shlex.split(row["command"])
        verify_flags(args, expected, row["file"])
        file = Path(row["file"])
        if not file.is_absolute():
            file = Path(row["directory"]) / file
        rel = file.resolve().relative_to(root).as_posix()
        if any("CMakeFiles/triplebit_core.dir/" in arg for arg in args):
            core.append(rel)
        if any("CMakeFiles/triplebit_swar_decode_scalar_test.dir/" in arg for arg in args):
            scalar.append(rel)
        if any("CMakeFiles/triplebit.dir/" in arg for arg in args):
            cli.append(rel)
        if any("CMakeFiles/triplebit_frozen_dictionary_test.dir/" in arg for arg in args):
            tests.append(rel)
    need(len(core) == len(CORE) and set(core) == CORE, "exact CMake core TUs")
    need(sorted(scalar) == ["src/storage/storage.cpp", "tests/swar_decode.cpp"],
         "exact CMake alternate scalar TUs")
    need(cli == ["src/cli/main.cpp"] and tests == ["tests/frozen_dictionary.cpp"],
         "exact CMake CLI/frozen TUs")


def make_check(root, build, bits, settings, mode):
    cmd = ["make", f"BUILD={build}", *settings]
    raw = run(root, [*cmd, "-n", "all", "test"])
    expected = expected_macros(bits)
    core, scalar, cli, frozen = [], [], [], []
    for line in raw.splitlines():
        if " -MMD -MP -c " not in line:
            continue
        args = shlex.split(line)
        verify_flags(args, expected, line)
        src = args[args.index("-c") + 1]
        dst = args[args.index("-o") + 1]
        if dst.endswith("/storage_scalar.o") or dst.endswith("/swar_decode_scalar.o"):
            scalar.append(src)
        elif src in CORE:
            core.append(src)
        elif src == "src/cli/main.cpp":
            cli.append(src)
        elif src == "tests/frozen_dictionary.cpp":
            frozen.append(src)
    need(len(core) == len(CORE) and set(core) == CORE, "exact Make core TUs")
    need(sorted(scalar) == ["src/storage/storage.cpp", "tests/swar_decode.cpp"],
         "exact Make alternate scalar TUs")
    need(cli == ["src/cli/main.cpp"] and frozen == ["tests/frozen_dictionary.cpp"],
         "exact Make CLI/frozen TUs")
    # The only real Make execution here is its own metadata stamp target.
    stamp = build / ".triplebit-volatile-policy"
    run(root, [*cmd, str(stamp)])
    need(stamp.read_text() == policy_line(bits, mode), "exact Make policy report")
    run(root, [*cmd, str(stamp)])
    need(stamp.read_text() == policy_line(bits, mode), "same stamp remains compatible")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--baseline", type=Path, required=True)
    args = parser.parse_args()
    root = args.source.resolve(strict=True)
    baseline = args.baseline.resolve(strict=True)
    need(root != baseline, "independent baseline source")
    with tempfile.TemporaryDirectory(prefix="triplebit-policy-") as work:
        tmp = Path(work)
        for name, bits in STACKS.items():
            settings = [] if name == "default" else option_args(bits)
            cmake_check(root, tmp / ("cmake-" + name), bits, settings, "options")
            make_check(root, tmp / ("make-" + name), bits, settings, "options")
        baseline_compare(baseline, root, tmp)
        for name, bits in STACKS.items():
            if not any(bits):
                continue
            flags = legacy_flags(bits)
            cmake_check(root, tmp / ("cmake-legacy-" + name), bits,
                        ["CMAKE_CXX_FLAGS=" + flags], "legacy")
            make_check(root, tmp / ("make-legacy-" + name), bits,
                       ["CXXFLAGS=-O2 -std=c++20 " + flags], "legacy")
        bad = [
            (["TRIPLEBIT_VOLATILE_B1=ON"], [], "requires volatile S2"),
            (["TRIPLEBIT_VOLATILE_S2=0"], [], "must be AUTO, ON or OFF"),
            (["TRIPLEBIT_VOLATILE_S2=ON"], ["-D" + MACROS[0]], "Do not mix legacy"),
            ([], ["-D" + MACROS[0] + "=0"], "Ambiguous legacy"),
            ([], ["-D" + MACROS[0], "-D" + MACROS[0] + "=1"], "Duplicate"),
            ([], ["-D", MACROS[0]], "Ambiguous legacy"),
            ([], ["-U" + MACROS[0]], "Ambiguous legacy"),
            ([], ["-D" + MACROS[2]], "requires volatile S2"),
        ]
        for i, (settings, flags, reason) in enumerate(bad):
            raw = ["CMAKE_CXX_FLAGS=" + " ".join(flags)] if flags else []
            run(root, ["cmake", "-S", str(root), "-B", str(tmp / f"cmake-bad-{i}"),
                       *["-D" + s for s in settings + raw]],
                rejected=True, expected_error=reason)
            raw = ["CXXFLAGS=-O2 " + " ".join(flags)] if flags else []
            run(root, ["make", f"BUILD={tmp / f'make-bad-{i}'}", *settings, *raw, "-n", "all"],
                rejected=True, expected_error=reason)
        run(root, ["cmake", "-S", str(root), "-B", str(tmp / "cmake-config-macro"),
                   "-DCMAKE_CXX_FLAGS_RELEASE=-D" + MACROS[0]],
            rejected=True, expected_error="configuration-specific")
        stale = tmp / "make-default"
        stamp = stale / ".triplebit-volatile-policy"
        before = stamp.read_bytes()
        run(root, ["make", f"BUILD={stale}", "TRIPLEBIT_VOLATILE_S2=ON", str(stamp)],
            rejected=True, expected_error="Volatile feature policy changed")
        need(stamp.read_bytes() == before, "incompatible stamp unchanged")
        unmarked = tmp / "unmarked"
        unmarked.mkdir()
        (unmarked / "old.o").write_bytes(b"not a real object")
        run(root, ["make", f"BUILD={unmarked}", str(unmarked / ".triplebit-volatile-policy")],
            rejected=True, expected_error="Unmarked build objects")
        need((unmarked / "old.o").read_bytes() == b"not a real object", "unmarked object not deleted")
        symlink = tmp / "symlink"
        symlink.mkdir()
        target = tmp / "existing-file"
        target.write_text("not a policy")
        (symlink / ".triplebit-volatile-policy").symlink_to(target)
        run(root, ["make", f"BUILD={symlink}", str(symlink / ".triplebit-volatile-policy")],
            rejected=True, expected_error="Refusing symlink policy stamp")
        need(target.read_text() == "not a policy", "symlink target not modified")
        print("PASS default OFF, five explicit stacks, five legacy stacks, uniform CMake/Make TUs, invalid policies and stale stamp; no product executable run")


if __name__ == "__main__":
    main()
