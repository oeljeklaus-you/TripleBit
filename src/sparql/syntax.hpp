#pragma once

#include <triplebit.hpp>

#include <array>
#include <functional>
#include <iosfwd>
#include <limits>
#include <span>
#include <string>

namespace triplebit::detail {

using LexicalTriple = std::array<std::string, 3>;

// Emits one complete lexical triple at a time. The callback consumes it
// during the call and must copy any terms it needs to keep.
void parse_triples(std::istream& input, const std::function<void(const LexicalTriple&)>& emit,
                   std::size_t max_token = std::numeric_limits<std::size_t>::max(),
                   const std::function<std::size_t()>& triple_byte_limit = {});

struct UpdateOperation {
    std::vector<Query::Pattern> remove;
    std::vector<Query::Pattern> insert;
    std::optional<Query> where;
    std::string target_graph;
    // A WHERE reading a different default graph from its template target.
    std::optional<std::string> read_graph;
    enum class Scope { Graph, Named, All };
    Scope scope = Scope::Graph;
    bool silent = false;
};

enum class UpdateTargets { SingleGraph, Dataset };
std::vector<UpdateOperation> parse_updates(std::istream& input, UpdateTargets targets,
                                         std::size_t workspace = std::numeric_limits<std::size_t>::max());

using UpdateSelect = std::function<void(const std::string&, const Query&, const std::function<void(const Store::Row&)>&)>;
using UpdateApply = std::function<std::uint64_t(const std::string&, std::istream&, Store::Edit)>;
Store::UpdateResult apply_updates(std::span<const UpdateOperation> operations, bool disk,
                                  const UpdateSelect& select, const UpdateApply& apply, UpdateTargets targets);

}  // namespace triplebit::detail
