#pragma once

#include "graph.hpp"

#include <span>

namespace triplebit::detail {

struct NamedGraphView {
    std::string_view name;
    const Graph* graph;
};

void execute_algebra(const Graph& graph, const Query& query, const std::function<void(const Store::Row&)>& emit,
                     QueryPlan* plan, QueryProfile* profile, std::stop_token stop,
                     std::span<const NamedGraphView> named = {});

}  // namespace triplebit::detail
