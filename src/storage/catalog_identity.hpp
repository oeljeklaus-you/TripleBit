#pragma once

#include <charconv>
#include <cstdint>
#include <string_view>
#include <system_error>

namespace triplebit::detail {

// On disk, catalog IDs (including receipt history and archive provenance)
// are nonzero 128-bit identities serialized as two canonical uint64 decimals.
inline bool valid_catalog_identity(std::string_view value) noexcept {
    if (value.size() < 3 || value.size() > 41) return false;
    const auto dash = value.find('-');
    if (dash == value.npos) return false;
    const auto parse = [](std::string_view part, std::uint64_t& number) {
        if (part.empty() || part.size() > 20 || (part.size() > 1 && part.front() == '0')) return false;
        const auto result = std::from_chars(part.data(), part.data() + part.size(), number);
        return result.ec == std::errc{} && result.ptr == part.data() + part.size();
    };
    std::uint64_t high = 0, low = 0;
    return parse(value.substr(0, dash), high) && parse(value.substr(dash + 1), low) && (high != 0 || low != 0);
}

} // namespace triplebit::detail
