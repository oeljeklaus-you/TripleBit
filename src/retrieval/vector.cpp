#include <triplebit_search.hpp>
#include "rdf/rdf_value.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <numeric>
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

    std::span<const float> row(std::size_t id) const {
        return std::span<const float>(matrix).subspan(id * width, width);
    }
};

VectorIndex::VectorIndex(const Store& view, std::string_view predicate) {
    if (detail::rdf_value(predicate).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("expected an embedding predicate IRI");
    auto index = std::make_shared<Impl>();
    Query query;
    query.patterns.push_back({{true, "resource"}, {false, std::string(predicate)}, {true, "embedding"}});
    query.projection = {"resource", "embedding"};
    view.select(query, [&](const auto& result) {
        const auto literal = detail::rdf_value(result[1]);
        if (literal.datatype != json_type) throw std::invalid_argument("embedding must be an rdf:JSON vector");
        const auto json = detail::unescape(literal.lexical, std::pmr::get_default_resource());
        const auto vector = parse_vector(json);
        const auto norm = inverse_norm(vector);
        if (!index->width) index->width = vector.size();
        if (index->width != vector.size()) throw std::invalid_argument("embedding dimensions differ");
        index->resources.emplace_back(result[0]);
        index->matrix.insert(index->matrix.end(), vector.begin(), vector.end());
        index->inverse_norms.push_back(norm);
    });
    std::vector<std::size_t> order(index->resources.size());
    std::iota(order.begin(), order.end(), std::size_t{0});
    std::sort(order.begin(), order.end(), [&](auto a, auto b) { return index->resources[a] < index->resources[b]; });
    for (std::size_t i = 1; i < order.size(); ++i) {
        if (index->resources[order[i]] == index->resources[order[i - 1]])
            throw std::invalid_argument("multiple embeddings for " + index->resources[order[i]]);
    }
    index_ = std::move(index);
}

std::size_t VectorIndex::size() const { return index_->resources.size(); }
std::size_t VectorIndex::dimensions() const { return index_->width; }

VectorSearchResult VectorIndex::nearest(std::span<const float> query, std::size_t limit) const {
    const auto scale = inverse_norm(query);
    if (size() && query.size() != dimensions()) throw std::invalid_argument("query vector dimension differs from index");
    VectorSearchResult result;
    if (!limit || !size()) return result;
    struct Candidate { std::size_t id; double score; };
    std::vector<Candidate> heap;
    heap.reserve(std::min(limit, size()));
    const auto better = [&](const Candidate& a, const Candidate& b) {
        if (a.score != b.score) return a.score > b.score;
        return index_->resources[a.id] < index_->resources[b.id];
    };
    for (std::size_t id = 0; id < size(); ++id) {
        const auto row = index_->row(id);
        double dot = 0;
        for (std::size_t j = 0; j < query.size(); ++j) dot += static_cast<double>(row[j]) * query[j];
        const Candidate hit{id, std::clamp(dot * scale * index_->inverse_norms[id], -1.0, 1.0)};
        ++result.examined;
        if (heap.size() == limit) {
            if (!better(hit, heap.front())) continue;
            std::pop_heap(heap.begin(), heap.end(), better);
            heap.pop_back();
        }
        heap.push_back(hit);
        std::push_heap(heap.begin(), heap.end(), better);
    }
    std::sort(heap.begin(), heap.end(), better);
    result.hits.reserve(heap.size());
    for (const auto& hit : heap) result.hits.push_back({index_->resources[hit.id], hit.score});
    return result;
}

}  // namespace triplebit
