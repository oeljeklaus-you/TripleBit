#pragma once

#include <triplebit.hpp>

#include <span>

namespace triplebit {

struct RetrievalHit {
    std::string resource;
    double score;
};

struct VectorSearchResult {
    std::vector<RetrievalHit> hits;
    std::size_t examined = 0;
};

// JSON arrays use finite numbers and cosine search requires a nonzero norm.
std::vector<float> parse_vector(std::string_view json);

class VectorIndex {
public:
    // The embedding predicate identifies one rdf:JSON vector per resource.
    VectorIndex(const Store& view, std::string_view predicate);
    std::size_t size() const;
    std::size_t dimensions() const;
    VectorSearchResult nearest(std::span<const float> query, std::size_t limit) const;
    VectorSearchResult nearest_approximate(std::span<const float> query, std::size_t limit,
                                           std::size_t candidates) const;

private:
    struct Impl;
    std::shared_ptr<const Impl> index_;
};

struct TextHit {
    std::string resource, predicate, literal;
    double score;
};

struct TextSearchResult {
    std::vector<TextHit> hits;
    std::size_t matched = 0;
};

class TextIndex {
public:
    explicit TextIndex(const Store& view, std::string_view predicate = {});
    std::size_t size() const;
    TextSearchResult search(std::string_view query, std::size_t limit,
                            std::string_view language = {}) const;

private:
    struct Impl;
    std::shared_ptr<const Impl> index_;
};

}  // namespace triplebit
