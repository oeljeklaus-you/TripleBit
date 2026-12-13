#pragma once

#include "storage/graph.hpp"

#include <limits>
#include <span>

namespace triplebit::detail {

struct NamedGraphView {
    std::string_view name;
    const Graph* graph;
};

using RowConsumer = std::function<bool(const Store::Row&)>;

inline std::optional<std::uint64_t> row_window(const Query& query) {
    if (!query.limit || *query.limit > std::numeric_limits<std::uint64_t>::max() - query.offset) {
        return std::nullopt;
    }
    return query.offset + *query.limit;
}

void execute_basic(const Graph& graph, const Query& query, const RowConsumer& consume, std::stop_token stop,
                   QueryProfile::Scan* scans);

struct JoinOperand {
    std::size_t slot;
    Id constant;
    bool variable;
};
using JoinPattern = std::array<JoinOperand, 3>;
// The join calls this only after a row is bound and before starting the next
// scan. Zero denotes an unbound slot; introduced contains just this step's slots.
using JoinGuard = std::function<bool(std::span<const Id>, std::span<const std::size_t>)>;

bool execute_index_join(const Graph& graph, const std::vector<JoinPattern>& patterns, std::size_t slots,
                        const std::function<bool(std::span<const Id>)>& consume, std::stop_token stop,
                        QueryProfile::Scan* probe, const JoinGuard* guard = nullptr);

void execute_algebra(const Graph& graph, const Query& query, const std::function<void(const Store::Row&)>& emit,
                     QueryPlan* plan, QueryProfile* profile, std::stop_token stop,
                     std::span<const NamedGraphView> named = {}, std::size_t workspace = 0,
                     std::size_t workers = 1, bool operator_details = false);

}  // namespace triplebit::detail
