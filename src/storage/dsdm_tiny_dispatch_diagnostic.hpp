#pragma once
// Validation-only fixed trace; never part of clean product.
#include <array>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
namespace triplebit::detail::dsdm_tiny_focused {
struct Callback {
    std::uint64_t before{}, after{}, changed{};
    bool stage{}, insertion{};
};
struct Trace {
    std::array<Callback,8> callbacks{};
    std::size_t count{};
    void push(Callback row) {
        if (count >= callbacks.size()) throw std::logic_error("tiny route trace capacity");
        callbacks[count++] = row;
    }
};
inline thread_local Trace* active = nullptr;
} // namespace triplebit::detail::dsdm_tiny_focused
