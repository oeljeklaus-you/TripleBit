#include "select_dispatch.hpp"

namespace triplebit {

void Store::select_parallel(const Query& query, const std::function<void(const Row&)>& emit,
                            std::size_t workers, std::stop_token cancellation) const {
    if (query.form != Query::Form::Select) throw std::invalid_argument("expected a SELECT query");
    if (workers == 0 || workers > Store::max_query_workers) {
        throw std::invalid_argument("thread count must be in 1..64");
    }
    const auto graph = graph_;  // Keep the graph alive across callbacks.
    detail::execute_select_legacy(*graph, query, emit, workers, cancellation);
}

}  // namespace triplebit
