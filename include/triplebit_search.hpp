#pragma once

#include <triplebit.hpp>

#include <span>
#include <unordered_set>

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
    friend class HybridIndex;
    friend class ManagedVectorIndex;
    VectorSearchResult search_candidates(std::span<const float> query, std::size_t limit, std::size_t budget,
                                         const std::unordered_set<std::string>* eligible) const;
    struct Impl;
    explicit VectorIndex(std::shared_ptr<const Impl> index) : index_(std::move(index)) {}
    std::shared_ptr<const Impl> index_;
};

// Verified persisted exact rows and approximate tree for one managed graph.
class ManagedVectorIndex {
public:
    static ManagedVectorIndex build(const std::filesystem::path& dataset, const std::filesystem::path& output,
                                    std::string predicate, std::string graph = {});
    static ManagedVectorIndex open(const std::filesystem::path& dataset, const std::filesystem::path& index);
    const VectorIndex& index() const { return index_; }
    const std::string& version() const { return version_; }
    const std::string& graph() const { return graph_; }
    const std::string& predicate() const { return predicate_; }

private:
    ManagedVectorIndex(VectorIndex index, std::string version, std::string graph, std::string predicate)
        : index_(std::move(index)), version_(std::move(version)), graph_(std::move(graph)), predicate_(std::move(predicate)) {}
    VectorIndex index_;
    std::string version_, graph_, predicate_;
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
    friend class HybridIndex;
    TextSearchResult rank(std::string_view query, std::size_t limit, std::string_view language, bool unique,
                          const std::unordered_set<std::string>* eligible = nullptr) const;
public:
    explicit TextIndex(const Store& view, std::string_view predicate = {});
    std::size_t size() const;
    TextSearchResult search(std::string_view query, std::size_t limit,
                            std::string_view language = {}) const;
    // Return the highest-scoring statement per distinct resource.
    TextSearchResult search_resources(std::string_view query, std::size_t limit,
                                      std::string_view language = {}) const;

private:
    friend class ManagedTextIndex;
    struct Impl;
    explicit TextIndex(std::shared_ptr<const Impl> index) : index_(std::move(index)) {}
    std::shared_ptr<const Impl> index_;
};

// An immutable external text sidecar tied to one managed catalog and graph.
// A stale file is never used for a newer catalog; rebuild to a new path.
class ManagedTextIndex {
public:
    static ManagedTextIndex build(const std::filesystem::path& dataset, const std::filesystem::path& output,
                                  std::string graph = {}, std::string predicate = {});
    static ManagedTextIndex open(const std::filesystem::path& dataset, const std::filesystem::path& index);
    const TextIndex& index() const { return index_; }
    const std::string& version() const { return version_; }
    const std::string& graph() const { return graph_; }
    const std::string& predicate() const { return predicate_; }

private:
    ManagedTextIndex(TextIndex index, std::string version, std::string graph, std::string predicate)
        : index_(std::move(index)), version_(std::move(version)), graph_(std::move(graph)), predicate_(std::move(predicate)) {}
    TextIndex index_;
    std::string version_, graph_, predicate_;
};

struct GraphEvidence {
    std::string subject, predicate, object;
    std::size_t depth;
};

struct HybridOptions {
    std::size_t limit = 10, candidates = 32, vector_budget = 0;
    std::size_t depth = 1, edges = 16;
    std::string language, expand_predicate;
    const Query* filter = nullptr;
};

struct HybridHit {
    std::string resource;
    double score = 0, cosine = 0;
    std::size_t text_rank = 0, vector_rank = 0;
    std::optional<TextHit> text;
    std::optional<GraphEvidence> embedding;
    std::vector<GraphEvidence> graph;
};

class HybridIndex {
public:
    HybridIndex(const Store& view, std::string embedding_predicate, std::string_view text_predicate = {});
    std::vector<HybridHit> search(std::string_view text, std::span<const float> vector,
                                  const HybridOptions& options = {}) const;
private:
    Store view_;
    std::string embedding_;
    VectorIndex vectors_;
    TextIndex text_;
};

}  // namespace triplebit
