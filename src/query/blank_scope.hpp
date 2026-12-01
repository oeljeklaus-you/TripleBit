#pragma once

#include <cstddef>
#include <string>
#include <string_view>

namespace triplebit::detail {

// Scopes precede the original label (after "_:") on bindings exposed by a
// dataset query. Named graph positions follow the query's active graph list.
inline constexpr std::string_view default_blank_scope = "g0_";

inline std::string named_blank_scope(std::size_t index) {
    return "g" + std::to_string(index + 1) + "_";
}

inline std::string merged_blank_scope(std::size_t index) {
    return "merge" + std::to_string(index) + "_";
}

}  // namespace triplebit::detail
