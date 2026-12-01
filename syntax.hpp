#pragma once

#include "triplebit.hpp"

#include <array>
#include <functional>
#include <iosfwd>
#include <string>

namespace triplebit::detail {

using LexicalTriple = std::array<std::string, 3>;

// Emits one complete lexical triple at a time. The callback consumes it
// during the call and must copy any terms it needs to keep.
void parse_triples(std::istream& input, const std::function<void(const LexicalTriple&)>& emit);

struct UpdateOperation {
    std::vector<Query::Pattern> remove;
    std::vector<Query::Pattern> insert;
    std::optional<Query> where;
};

std::vector<UpdateOperation> parse_updates(std::istream& input);

}  // namespace triplebit::detail
