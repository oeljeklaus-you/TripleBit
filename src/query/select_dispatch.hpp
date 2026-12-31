#pragma once

#include "triplebit.hpp"

namespace triplebit::detail {

void execute_select_legacy(const Graph& graph, const Query& query,
                           const std::function<void(const Store::Row&)>& emit,
                           std::size_t workers, const std::stop_token& cancellation);

}  // namespace triplebit::detail
