#include <triplebit_search.hpp>
#include "rdf/rdf_value.hpp"
#include "retrieval/index_file.hpp"

#include <algorithm>
#include <bit>
#include <charconv>
#include <cmath>
#include <functional>
#include <mutex>
#include <numeric>
#include <queue>
#include <stdexcept>

namespace triplebit {
namespace {

constexpr std::string_view json_type = "http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON";

void whitespace(std::string_view& input) {
    const auto first = input.find_first_not_of(" \t\n\r");
    input.remove_prefix(first == input.npos ? input.size() : first);
}

bool consume(std::string_view& input, char c) {
    if (input.empty() || input.front() != c) return false;
    input.remove_prefix(1);
    return true;
}

bool digits(std::string_view& input) {
    auto n = input.find_first_not_of("0123456789");
    if (n == input.npos) n = input.size();
    input.remove_prefix(n);
    return n != 0;
}

float component(std::string_view& input) {
    const auto begin = input.data();
    consume(input, '-');
    if (!consume(input, '0') && !digits(input)) throw std::invalid_argument("expected a JSON number");
    if (consume(input, '.') && !digits(input)) throw std::invalid_argument("empty vector fraction");
    if (consume(input, 'e') || consume(input, 'E')) {
        if (!consume(input, '-')) consume(input, '+');
        if (!digits(input)) throw std::invalid_argument("empty vector exponent");
    }
    float value;
    const auto [last, error] = std::from_chars(begin, input.data(), value);
    if (error != std::errc{} || last != input.data() || !std::isfinite(value))
        throw std::invalid_argument("vector component must be a finite float");
    return value;
}

double inverse_norm(std::span<const float> vector) {
    double squared = 0;
    for (const double component : vector) {
        if (!std::isfinite(component)) throw std::invalid_argument("vector component must be finite");
        squared += component * component;
    }
    if (!squared) throw std::invalid_argument("cosine search requires a nonzero vector");
    return 1.0 / std::sqrt(squared);
}

}  // namespace

std::vector<float> parse_vector(std::string_view input) {
    whitespace(input);
    if (!consume(input, '[')) throw std::invalid_argument("expected a JSON vector array");
    std::vector<float> result;
    do {
        whitespace(input);
        result.push_back(component(input));
        whitespace(input);
    } while (consume(input, ','));
    if (!consume(input, ']')) throw std::invalid_argument("expected ',' or ']' in vector");
    whitespace(input);
    if (!input.empty()) throw std::invalid_argument("unexpected text after vector");
    return result;
}

struct VectorIndex::Impl {
    std::size_t width = 0;
    std::vector<std::string> resources;
    std::vector<float> matrix;
    std::vector<double> inverse_norms;

    // IDs sorted by RDF resource, not physical vector order. The layout
    // is derived on open and is never stored in the sidecar.
    std::vector<std::size_t> by_resource;

    std::optional<std::size_t> prepare_lookup() {
        by_resource.resize(resources.size());
        std::iota(by_resource.begin(), by_resource.end(), std::size_t{0});
        std::sort(by_resource.begin(), by_resource.end(),
                  [&](auto a, auto b) { return resources[a] < resources[b]; });
        const auto duplicate = std::adjacent_find(by_resource.begin(), by_resource.end(),
                                                  [&](auto a, auto b) { return resources[a] == resources[b]; });
        if (duplicate != by_resource.end()) return *duplicate;
        return {};
    }

    std::optional<std::size_t> find(std::string_view resource) const {
        const auto it = std::lower_bound(by_resource.begin(), by_resource.end(), resource,
            [&](auto id, std::string_view key) { return resources[id] < key; });
        if (it == by_resource.end() || resources[*it] != resource) return {};
        return *it;
    }

    void append(std::string_view resource, std::span<const float> values, double norm) {
        if (!width) width = values.size();
        if (width != values.size()) throw std::invalid_argument("embedding dimensions differ");
        resources.emplace_back(resource);
        matrix.insert(matrix.end(), values.begin(), values.end());
        inverse_norms.push_back(norm);
    }

    void read(const Store& view, std::string_view predicate, std::string_view subject = {}) {
        Query query;
        const bool all = subject.empty();
        query.patterns.push_back({{all, all ? "resource" : std::string(subject)}, {false, std::string(predicate)},
                                  {true, "embedding"}});
        query.projection = all ? std::vector<std::string>{"resource", "embedding"} : std::vector<std::string>{"embedding"};
        bool found = false;
        view.select(query, [&](const auto& result) {
            if (!all && found) throw std::invalid_argument("multiple embeddings for " + std::string(subject));
            const auto literal = detail::rdf_value(result[all ? 1 : 0]);
            if (literal.datatype != json_type) throw std::invalid_argument("embedding must be an rdf:JSON vector");
            const auto json = detail::unescape(literal.lexical, std::pmr::get_default_resource());
            const auto vector = parse_vector(json);
            append(all ? std::string_view(result[0]) : subject, vector, inverse_norm(vector));
            found = true;
        });
    }

    std::span<const float> row(std::size_t id) const {
        return std::span<const float>(matrix).subspan(id * width, width);
    }

    struct Tree {
        struct Node {
            std::size_t first, end;
            std::size_t left = 0, right = 0, axis = 0;
            double split = 0;
        };
        static constexpr std::size_t leaf_size = 16;
        std::vector<Node> nodes;
        std::vector<std::size_t> ids;

        Tree() = default;
        explicit Tree(const Impl& data) : ids(data.resources.size()) {
            std::iota(ids.begin(), ids.end(), std::size_t{0});
            build(data, 0, ids.size());
        }

        std::size_t build(const Impl& data, std::size_t first, std::size_t end) {
            const auto node = nodes.size();
            nodes.push_back({first, end});
            if (end - first <= leaf_size) {
                // At a partial leaf budget, candidate order must not depend on RDF row order.
                std::sort(ids.begin() + first, ids.begin() + end,
                          [&](auto a, auto b) { return data.resources[a] < data.resources[b]; });
                return node;
            }
            std::size_t axis = 0;
            double widest = -1;
            for (std::size_t dim = 0; dim < data.width; ++dim) {
                double lo = 1, hi = -1;
                for (auto j = first; j < end; ++j) {
                    const double x = data.coordinate(ids[j], dim);
                    lo = std::min(lo, x);
                    hi = std::max(hi, x);
                }
                if (hi - lo > widest) { widest = hi - lo; axis = dim; }
            }
            const auto mid = first + (end - first) / 2;
            std::nth_element(ids.begin() + first, ids.begin() + mid, ids.begin() + end, [&](auto a, auto b) {
                const double x = data.coordinate(a, axis), y = data.coordinate(b, axis);
                return x != y ? x < y : data.resources[a] < data.resources[b];
            });
            const auto split = data.coordinate(ids[mid], axis);
            const auto left = build(data, first, mid);
            const auto right = build(data, mid, end);
            nodes[node] = {first, end, left, right, axis, split};
            return node;
        }

        template<class Visit>
        void search(std::span<const float> query, double scale, std::size_t budget, Visit visit) const {
            using Branch = std::pair<double, std::size_t>;
            std::priority_queue<Branch, std::vector<Branch>, std::greater<Branch>> frontier;
            frontier.emplace(0, 0);
            while (budget && !frontier.empty()) {
                const auto [lower, id] = frontier.top();
                frontier.pop();
                const auto& node = nodes[id];
                if (node.left == 0) {
                    for (auto i = node.first; i < node.end && budget; ++i) {
                        if (visit(ids[i])) --budget;
                    }
                    continue;
                }
                const double delta = query[node.axis] * scale - node.split;
                const bool left = delta < 0;
                frontier.emplace(lower, left ? node.left : node.right);
                frontier.emplace(std::max(lower, delta * delta), left ? node.right : node.left);
            }
        }
    };

    double coordinate(std::size_t id, std::size_t axis) const {
        return matrix[id * width + axis] * inverse_norms[id];
    }

    mutable std::once_flag build_once;
    mutable std::unique_ptr<Tree> tree;
    VectorSearchResult rank(std::span<const float> query, std::size_t limit, std::optional<std::size_t> budget,
                            const std::unordered_set<std::string>* eligible = nullptr) const;

};

VectorIndex::VectorIndex(const Store& view, std::string_view predicate) {
    if (detail::rdf_value(predicate).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("expected an embedding predicate IRI");
    auto index = std::make_shared<Impl>();
    index->read(view, predicate);
    if (const auto duplicate = index->prepare_lookup())
        throw std::invalid_argument("multiple embeddings for " + index->resources[*duplicate]);
    index_ = std::move(index);
}

std::size_t VectorIndex::size() const { return index_->resources.size(); }
std::size_t VectorIndex::dimensions() const { return index_->width; }

VectorSearchResult VectorIndex::nearest(std::span<const float> query, std::size_t limit) const {
    return index_->rank(query, limit, {});
}

VectorSearchResult VectorIndex::nearest_approximate(std::span<const float> query, std::size_t limit,
                                                    std::size_t candidates) const {
    return index_->rank(query, limit, candidates);
}

VectorSearchResult VectorIndex::search_candidates(std::span<const float> query, std::size_t limit, std::size_t budget,
                                                  const std::unordered_set<std::string>* eligible) const {
    return index_->rank(query, limit, budget ? std::optional{budget} : std::nullopt, eligible);
}

VectorSearchResult VectorIndex::Impl::rank(std::span<const float> query, std::size_t limit,
                                          std::optional<std::size_t> budget,
                                          const std::unordered_set<std::string>* eligible) const {
    // Do not walk every vector for sparse graph filters. Broad filters keep
    // the linear scan, since there are too many names to probe individually.
    const bool selective = eligible && eligible->size() <= std::min<std::size_t>(1024, resources.size() / 8);
    std::vector<std::size_t> selected;
    if (selective) {
        selected.reserve(eligible->size());
        for (const auto& name : *eligible) if (const auto id = find(name)) selected.push_back(*id);
    }
    const auto upper_bound = selective ? selected.size() :
                             eligible ? std::min(eligible->size(), resources.size()) : resources.size();
    if (budget && *budget < std::min(limit, upper_bound)) {
        // A SPARQL filter may also select resources without an embedding.
        const auto available = eligible && !selective ? static_cast<std::size_t>(std::count_if(resources.begin(), resources.end(),
            [&](const auto& name) { return eligible->contains(name); })) : upper_bound;
        if (*budget < std::min(limit, available))
            throw std::invalid_argument("candidate budget is smaller than requested hits");
    }
    const auto scale = inverse_norm(query);
    if (!resources.empty() && query.size() != width) throw std::invalid_argument("query vector dimension differs from index");
    VectorSearchResult result;
    if (!limit || !upper_bound) return result;
    struct Candidate { std::size_t id; double score; };
    std::vector<Candidate> heap;
    heap.reserve(std::min(limit, upper_bound));
    const auto better = [&](const Candidate& a, const Candidate& b) {
        if (a.score != b.score) return a.score > b.score;
        return resources[a.id] < resources[b.id];
    };
    const auto score = [&](std::size_t id) {
        const auto vector = row(id);
        double dot = 0;
        for (std::size_t j = 0; j < query.size(); ++j) dot += static_cast<double>(vector[j]) * query[j];
        const Candidate hit{id, std::clamp(dot * scale * inverse_norms[id], -1.0, 1.0)};
        ++result.examined;
        if (heap.size() == limit) {
            if (!better(hit, heap.front())) return true;
            std::pop_heap(heap.begin(), heap.end(), better);
            heap.pop_back();
        }
        heap.push_back(hit);
        std::push_heap(heap.begin(), heap.end(), better);
        return true;
    };
    if (budget && (!eligible || *budget < upper_bound)) {
        std::call_once(build_once, [&] { tree = std::make_unique<Tree>(*this); });
        tree->search(query, scale, *budget, [&](auto id) {
            return (!eligible || eligible->contains(resources[id])) && score(id);
        });
    } else if (selective) {
        for (const auto id : selected) score(id);
    } else {
        for (std::size_t id = 0; id < resources.size(); ++id)
            if (!eligible || eligible->contains(resources[id])) score(id);
    }
    std::sort(heap.begin(), heap.end(), better);
    result.hits.reserve(heap.size());
    for (const auto& hit : heap) result.hits.push_back({resources[hit.id], hit.score});
    return result;
}

namespace {
using namespace index_file;
constexpr std::string_view vector_magic = "TBVECT02";
constexpr std::string_view legacy_vector_magic = "TBVECT01";
constexpr std::size_t max_dimensions = 65536;
static_assert(sizeof(float) == 4 && sizeof(double) == 8 &&
              std::numeric_limits<float>::is_iec559 && std::numeric_limits<double>::is_iec559);

void append_double(std::string& data, double number) {
    const auto bits = std::bit_cast<std::uint64_t>(number);
    append_number(data, static_cast<std::uint32_t>(bits));
    append_number(data, static_cast<std::uint32_t>(bits >> 32));
}

double read_double(IndexInput& input) {
    const auto low = std::uint64_t(input.number());
    return std::bit_cast<double>(low | (std::uint64_t(input.number()) << 32));
}
}  // namespace

ManagedVectorIndex ManagedVectorIndex::build(const std::filesystem::path& dataset, const std::filesystem::path& output,
                                             std::string predicate, std::string graph) {
    predicate = canonical_iri(std::move(predicate));
    graph = canonical_iri(std::move(graph));
    if (predicate.empty()) throw std::invalid_argument("an embedding predicate IRI is required");
    auto [view, version] = DatasetStore::open_versioned_disk(dataset, graph_workspace);
    std::optional<VectorIndex> index;
    view.visit_graphs([&](std::string_view name, const Store& store) {
        if (name == graph) index.emplace(store, predicate);
    });
    if (!index) throw std::invalid_argument("unknown vector index graph");

    auto changes = DatasetStore::retrieval_changes(dataset, graph, predicate, {}, version);
    ManagedVectorIndex result(std::move(*index), std::move(version), std::move(graph), std::move(predicate),
                              std::move(changes.coverage));
    result.save(output);
    return result;
}

void ManagedVectorIndex::save(const std::filesystem::path& output) const {
    const auto& impl = *index_.index_;
    if (impl.width > max_dimensions) throw std::length_error("persisted vector dimension exceeds 65536");
    std::string data(vector_magic);
    append_term(data, version_);
    append_term(data, graph_);
    append_term(data, predicate_);
    append_term(data, coverage_);
    append_number(data, impl.width);
    append_number(data, impl.resources.size());
    for (std::size_t id = 0; id < impl.resources.size(); ++id) {
        append_term(data, impl.resources[id]);
        for (const auto number : impl.row(id)) append_number(data, std::bit_cast<std::uint32_t>(number));
    }
    if (impl.resources.empty()) {
        append_number(data, 0);
    } else {
        std::call_once(impl.build_once, [&] { impl.tree = std::make_unique<VectorIndex::Impl::Tree>(impl); });
        for (const auto id : impl.tree->ids) append_number(data, id);
        append_number(data, impl.tree->nodes.size());
        for (const auto& node : impl.tree->nodes) {
            for (const auto value : {node.first, node.end, node.left, node.right, node.axis}) append_number(data, value);
            append_double(data, node.split);
        }
    }
    data.append(sha256(data));
    publish_index(output, data, "vector");
}

ManagedVectorIndex ManagedVectorIndex::open(const std::filesystem::path& dataset, const std::filesystem::path& path) {
    // Only HEAD is needed for a standalone sidecar read.
    return open_at(path, DatasetStore::committed_version(dataset));
}

ManagedIndexStatus ManagedVectorIndex::status(const std::filesystem::path& dataset, const std::filesystem::path& path) {
    auto version = DatasetStore::committed_version(dataset);
    auto sidecar = open_at(path, {});
    return {std::move(version), std::move(sidecar.version_), std::move(sidecar.graph_), std::move(sidecar.predicate_),
            sidecar.index().size(), sidecar.index().dimensions(), !sidecar.coverage_.empty()};
}

ManagedVectorIndex ManagedVectorIndex::open_at(const std::filesystem::path& path,
                                               std::optional<std::string_view> expected_version) {
    const auto data = read_verified(path, "TBVECT0", "vector");
    if (!data.starts_with(vector_magic) && !data.starts_with(legacy_vector_magic)) invalid_index("vector");
    IndexInput input{std::string_view(data).substr(vector_magic.size()), "vector"};
    auto version = input.term();
    if (expected_version && version != *expected_version)
        throw StaleDatasetVersion("persisted vector index is stale; refresh or rebuild it");
    auto graph = input.term(), predicate = input.term();
    auto coverage = data.starts_with(vector_magic) ? input.term() : std::string{};
    if (data.starts_with(vector_magic) && coverage.empty()) invalid_index("vector");
    if (detail::rdf_value(predicate).kind != detail::RdfKind::Iri) invalid_index("vector");
    auto impl = std::make_shared<VectorIndex::Impl>();
    impl->width = input.number();
    if (impl->width > max_dimensions) invalid_index("vector");
    const auto rows = input.count(4 + 4 * impl->width);
    if (bool(rows) != bool(impl->width)) invalid_index("vector");
    impl->resources.reserve(rows);
    impl->matrix.reserve(rows * impl->width);
    impl->inverse_norms.reserve(rows);
    for (std::size_t i = 0; i < rows; ++i) {
        auto& resource = impl->resources.emplace_back(input.term());
        const auto kind = detail::rdf_value(resource).kind;
        if (kind != detail::RdfKind::Iri && kind != detail::RdfKind::Blank) invalid_index("vector");
        for (std::size_t j = 0; j < impl->width; ++j)
            impl->matrix.push_back(std::bit_cast<float>(static_cast<std::uint32_t>(input.number())));
        try {
            impl->inverse_norms.push_back(inverse_norm(impl->row(i)));
        } catch (const std::invalid_argument&) {
            invalid_index("vector");
        }
    }
    if (rows == 0) {
        if (input.number() != 0) invalid_index("vector");
    } else {
        using Tree = VectorIndex::Impl::Tree;
        auto tree = std::make_unique<Tree>();
        std::vector<bool> permuted(rows);
        tree->ids.reserve(rows);
        for (std::size_t i = 0; i < rows; ++i) {
            const auto id = input.number();
            if (id >= rows || permuted[id]) invalid_index("vector");
            permuted[id] = true;
            tree->ids.push_back(id);
        }
        const auto n = input.count(28);
        if (n == 0 || n > 2 * rows - 1) invalid_index("vector");
        tree->nodes.reserve(n);
        for (std::size_t i = 0; i < n; ++i) {
            tree->nodes.push_back({input.number(), input.number(), input.number(),
                                   input.number(), input.number(), read_double(input)});
        }
        if (tree->nodes[0].first != 0 || tree->nodes[0].end != rows) invalid_index("vector");
        std::vector<bool> referenced(n);
        referenced[0] = true;
        for (std::size_t i = 0; i < n; ++i) {
            const auto& node = tree->nodes[i];
            if (!referenced[i] || node.first >= node.end || node.end > rows || !std::isfinite(node.split))
                invalid_index("vector");
            if (node.end - node.first <= Tree::leaf_size) {
                if (node.left || node.right) invalid_index("vector");
                continue;
            }
            if (node.left <= i || node.right <= i || node.left == node.right ||
                node.left >= n || node.right >= n || node.axis >= impl->width ||
                referenced[node.left] || referenced[node.right]) invalid_index("vector");
            referenced[node.left] = referenced[node.right] = true;
            const auto mid = node.first + (node.end - node.first) / 2;
            const auto& left = tree->nodes[node.left];
            const auto& right = tree->nodes[node.right];
            if (left.first != node.first || left.end != mid || right.first != mid || right.end != node.end)
                invalid_index("vector");
        }
        std::call_once(impl->build_once, [&] { impl->tree = std::move(tree); });
    }
    if (!input.pending.empty() || impl->prepare_lookup()) invalid_index("vector");
    return ManagedVectorIndex(VectorIndex(std::move(impl)), std::move(version), std::move(graph), std::move(predicate),
                              std::move(coverage));
}

ManagedVectorIndex ManagedVectorIndex::refresh(const std::filesystem::path& dataset, const std::filesystem::path& previous,
                                               const std::filesystem::path& output, std::size_t* changed_subjects) {
    auto old = open_at(previous, {});
    if (old.coverage_.empty()) throw StaleDatasetVersion("previous vector index has no WAL coverage; rebuild the index");
    auto changes = DatasetStore::retrieval_changes(dataset, old.graph(), old.predicate(), old.coverage_);
    if (!changes.subjects.empty()) {
        auto [view, version] = DatasetStore::open_versioned_disk(dataset, graph_workspace, changes.version);
        const auto& source = *old.index_.index_;
        auto updated = std::make_shared<VectorIndex::Impl>();
        const std::unordered_set<std::string_view> changed(changes.subjects.begin(), changes.subjects.end());
        updated->resources.reserve(source.resources.size());
        updated->matrix.reserve(source.matrix.size());
        updated->inverse_norms.reserve(source.resources.size());
        for (std::size_t id = 0; id < source.resources.size(); ++id) {
            const auto& resource = source.resources[id];
            if (!changed.contains(resource)) updated->append(resource, source.row(id), source.inverse_norms[id]);
        }
        view.visit_graphs([&](std::string_view graph, const Store& store) {
            if (graph != old.graph()) return;
            for (const auto& subject : changes.subjects) updated->read(store, old.predicate(), subject);
        });
        if (const auto duplicate = updated->prepare_lookup())
            throw std::invalid_argument("multiple embeddings for " + updated->resources[*duplicate]);
        old.index_ = VectorIndex(std::move(updated));
    }
    // An unrelated commit reuses the existing tree. Otherwise save builds a tree over the updated rows.
    old.version_ = std::move(changes.version);
    old.coverage_ = std::move(changes.coverage);
    old.save(output);
    if (changed_subjects) *changed_subjects = changes.subjects.size();
    return old;
}

}  // namespace triplebit
