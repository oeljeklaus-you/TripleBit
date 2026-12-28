#pragma once

#include <triplebit.hpp>

#include <array>
#include <functional>
#include <iosfwd>
#include <limits>
#include <map>
#include <span>
#include <stdexcept>
#include <string>

namespace triplebit::detail {

using LexicalTriple = std::array<std::string, 3>;

// Distinguish a valid input term that exceeds a caller's lexer allowance
// from malformed RDF or a storage failure. Preserve the write diagnostic.
class InputTermBudgetExceeded final : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

// Emits one complete lexical triple at a time. The callback consumes it
// during the call and must copy any terms it needs to keep.
void parse_triples(std::istream& input, const std::function<void(const LexicalTriple&)>& emit,
                   std::size_t max_token = std::numeric_limits<std::size_t>::max(),
                   const std::function<std::size_t()>& triple_byte_limit = {});

// For an internal, exact-length WAL batch buffer. An underlying read error
// throws from the buffer; EOF means the batch is fully consumed. Use the
// same lexical grammar and per-triple budget as the general stream parser.
void parse_buffered_wal_triples(std::streambuf& buffer, const std::function<void(const LexicalTriple&)>& emit,
                                const std::function<std::size_t()>& triple_byte_limit);

struct UpdateTemplate {
    std::vector<Query::Pattern> remove;
    std::vector<Query::Pattern> insert;
};

struct UpdateOperation {
    // Keys are the default graph (""), an IRI in angle brackets, or "?variable".
    std::map<std::string, UpdateTemplate, std::less<>> writes;
    std::optional<Query> where;
    std::string read_graph;
    enum class Scope { Graph, Named, All };
    Scope scope = Scope::Graph;
    enum class Action { Modify, Clear, Create, Drop, Add, Copy, Move, Load };
    Action action = Action::Modify;
    bool silent = false;
    bool reads_named = false;
    bool data_clause = false;

    void match_all(const std::string& destination, Store::Edit edit) {
        Query::Pattern all{{true, "s"}, {true, "p"}, {true, "o"}};
        auto& block = writes[destination];
        (edit == Store::Edit::Insert ? block.insert : block.remove).push_back(all);
        where.emplace();
        where->patterns.push_back(std::move(all));
        where->projection = {"s", "p", "o"};
    }
};

enum class UpdateTargets { SingleGraph, Dataset };
std::vector<UpdateOperation> parse_updates(std::istream& input, UpdateTargets targets,
                                         std::size_t workspace = std::numeric_limits<std::size_t>::max());

using UpdateSelect = std::function<void(const std::string&, const Query&, const std::function<void(const Store::Row&)>&)>;
using UpdateApply = std::function<std::uint64_t(const std::string&, std::istream&, Store::Edit)>;
Store::UpdateResult apply_updates(std::span<const UpdateOperation> operations, bool disk,
                                  const UpdateSelect& select, const UpdateApply& apply, UpdateTargets targets,
                                  std::size_t memory_stage_limit = 0);

}  // namespace triplebit::detail
