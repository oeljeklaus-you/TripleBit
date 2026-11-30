#pragma once

#include <array>
#include <functional>
#include <iosfwd>
#include <string>

namespace tripbit::detail {

using LexicalTriple = std::array<std::string, 3>;

// Emits one complete lexical triple at a time. The callback consumes it
// during the call and must copy any terms it needs to keep.
void parse_triples(std::istream& input, const std::function<void(const LexicalTriple&)>& emit);

}  // namespace tripbit::detail
