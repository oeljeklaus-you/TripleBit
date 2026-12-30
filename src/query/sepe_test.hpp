#pragma once
#ifdef TRIPLEBIT_TEST_SEPE
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <utility>
namespace triplebit::detail {
enum class SepeStage { Enter, Reject, Small, HighSlot, Admission, Dense, Inspect, Accept, Degree, Done };
struct SepeObservation {
    SepeStage stage;
    std::size_t i = 0, j = 0, slot = 0;
    std::uint64_t a = 0, b = 0;
};
using SepeObserver = void(*)(const SepeObservation&);
inline thread_local SepeObserver sepe_observer = nullptr;
inline void observe_sepe(const SepeObservation& event) {
    if (sepe_observer) sepe_observer(event);
}
struct SepeMaskProof {
    bool admitted = false;
    std::array<std::uint32_t, 32> masks{};
};
SepeMaskProof sepe_test_masks(std::span<const std::pair<std::size_t, std::size_t>> slots);
}
#endif
