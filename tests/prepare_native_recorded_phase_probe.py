"""Generate one private CLI copy; never edit the product source tree."""
import argparse
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SHA = "bbb869836f5a8f2970f6d18c6e34382d58266e16fa14ea271c88ada902c4664b"


def once(source, old, new):
    assert source.count(old) == 1
    return source.replace(old, new, 1)


def generate():
    original = (ROOT / "src/cli/main.cpp").read_bytes()
    assert sha256(original).hexdigest() == SOURCE_SHA
    source = original.decode("utf-8")
    source = once(source, '#include "worker_deadline.hpp"',
                  '#include "worker_deadline.hpp"\n#include "native_recorded_phase_probe.hpp"')
    source = once(source,
        '                     std::uint64_t recorded_min_free_bytes = 0) {\n    if (!options.memory)',
        '                     std::uint64_t recorded_min_free_bytes = 0) {\n'
        '    const auto private_worker_entry = private_recorded_phase::now();\n    if (!options.memory)')
    source = once(source,
        '        if (!std::cin.read(body.data(), body.size())) throw std::runtime_error("truncated worker frame");\n        try {',
        '        if (!std::cin.read(body.data(), body.size())) throw std::runtime_error("truncated worker frame");\n'
        '        const auto private_frame_ready = private_recorded_phase::now();\n        try {')
    old = '''            } else if (recorded && recorded_min_free_bytes) {
                triplebit::DatasetStore::update_recorded_with_reserve(
                    path, request, key, digest, fenced ? std::string_view(version) : std::string_view{},
                    options.timeout, bounded_data_writes ? options.memory : 0, recorded_min_free_bytes);
            } else if (fenced) {
                triplebit::DatasetStore::update_recorded_at(path, request, key, digest, version, options.timeout,
                                                           bounded_data_writes ? options.memory : 0);
            } else if (recorded) {
                triplebit::DatasetStore::update_recorded(path, request, key, digest, options.timeout,
                                                        bounded_data_writes ? options.memory : 0);
'''
    new = '''            } else if (recorded) {
                private_recorded_phase::Trace private_trace(private_worker_entry, private_frame_ready);
                if (recorded_min_free_bytes) {
                    triplebit::DatasetStore::update_recorded_with_reserve(
                        path, request, key, digest, fenced ? std::string_view(version) : std::string_view{},
                        options.timeout, bounded_data_writes ? options.memory : 0, recorded_min_free_bytes);
                } else if (fenced) {
                    triplebit::DatasetStore::update_recorded_at(path, request, key, digest, version, options.timeout,
                                                               bounded_data_writes ? options.memory : 0);
                } else {
                    triplebit::DatasetStore::update_recorded(path, request, key, digest, options.timeout,
                                                            bounded_data_writes ? options.memory : 0);
                }
                private_trace.complete();
'''
    return once(source, old, new)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    with a.output.open("x") as f:
        f.write(generate())


if __name__ == "__main__":
    main()
