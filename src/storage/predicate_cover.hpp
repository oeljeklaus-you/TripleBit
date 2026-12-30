#pragma once

#include <triplebit.hpp>

#include <cstdint>
#include <span>
#include <stdexcept>
#include <stop_token>

namespace triplebit::detail {

// Presence only for trusted, sealed Posting bytes and sorted, unique,
// nonzero required IDs. No count array or rank calculation is needed.
// Group arithmetic is wide: a requested Id is at most UINT32_MAX, and
// every code advances at most 63 groups. We return as soon as all requests
// are consumed or a required bit is absent, so no addition can wrap even
// while approaching the largest representable predicate.
inline bool compressed_predicate_cover(std::uint64_t group,
                                       std::span<const std::uint8_t> bits,
                                       std::span<const Id> required,
                                       std::stop_token stop) {
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    if (required.empty()) return true;
    if (required.front() / 7U < group) return false;
    std::size_t next = 0;
    for (const unsigned code : bits) {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
        if (code < 0x80U) {
            while (next < required.size() && required[next] / 7U == group) {
                if (!(code & (1U << (required[next] % 7U)))) return false;
                ++next;
            }
            ++group;
        } else {
            const auto run = code & 0x3fU;
            if (!run) throw std::logic_error("invalid sealed posting fill");
            const auto end = group + run;
            if (required[next] / 7U < end) {
                if (!(code & 0x40U)) return false;
                do { ++next; } while (next < required.size() && required[next] / 7U < end);
            }
            group = end;
        }
        if (next == required.size()) return true;
    }
    return false;
}

}  // namespace triplebit::detail
