#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <istream>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace tripbit {

namespace detail { class Graph; }

using Id = std::uint32_t;
using Pair = std::pair<Id, Id>;

struct Query {
    enum class Form { Select, Ask };
    struct Term {
        bool variable;
        std::string text;
    };
    struct Pattern {
        Term subject, predicate, object;
    };
    std::vector<Pattern> patterns;
    std::vector<std::string> projection;
    bool distinct = false;
    std::optional<std::uint64_t> limit;
    Form form = Form::Select;
};

Query parse_query(std::istream& input);

// Immutable after construction. The ordinary read API runs on the calling thread.
class Store {
public:
    using Row = std::vector<std::string_view>;

    Store();

    static Store build(std::istream& triples);
    static Store open(const std::filesystem::path& path);
    void save(const std::filesystem::path& path) const;
    enum class Edit { Insert, Delete };
    static std::uint64_t edit_snapshot(const std::filesystem::path& path,
                                       std::istream& triples, Edit edit);
    struct UpdateResult {
        std::uint64_t deleted = 0;
        std::uint64_t inserted = 0;
    };
    static UpdateResult update_snapshot(const std::filesystem::path& path,
                                        std::istream& deletions, std::istream& insertions);

    // The row container is reused. Its views borrow strings from the queried graph.
    void select(const Query& query, const std::function<void(const Row&)>& emit) const;
    // Workers decode eligible scans. The callback runs on the calling thread.
    static constexpr std::size_t max_query_workers = 64;
    void select_parallel(const Query& query, const std::function<void(const Row&)>& emit,
                         std::size_t workers) const;
    bool ask(const Query& query) const;
    std::uint64_t size() const;

private:
    explicit Store(std::shared_ptr<const detail::Graph> graph);

    std::shared_ptr<const detail::Graph> graph_;
};

}  // namespace tripbit
