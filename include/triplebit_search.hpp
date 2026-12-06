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

// Read-only validation against a captured committed catalog. A stale sidecar
// can be inspected but cannot be used to search that catalog.
struct ManagedIndexStatus {
    std::string dataset_version, index_version, graph, predicate;
    std::size_t entries, dimensions;
    bool has_wal_coverage;
    bool current() const { return dataset_version == index_version; }
};

// Verified persisted exact rows and approximate tree for one managed graph.
class ManagedVectorIndex {
public:
    static ManagedVectorIndex build(const std::filesystem::path& dataset, const std::filesystem::path& output,
                                    std::string predicate, std::string graph = {});
    static ManagedVectorIndex refresh(const std::filesystem::path& dataset, const std::filesystem::path& previous,
                                      const std::filesystem::path& output, std::size_t* changed_subjects = nullptr);
    static ManagedIndexStatus status(const std::filesystem::path& dataset, const std::filesystem::path& index);
    static ManagedVectorIndex open(const std::filesystem::path& dataset, const std::filesystem::path& index);
    const VectorIndex& index() const { return index_; }
    const std::string& version() const { return version_; }
    const std::string& graph() const { return graph_; }
    const std::string& predicate() const { return predicate_; }

private:
    friend class ManagedHybridIndex;
    static ManagedVectorIndex open_at(const std::filesystem::path& index, std::optional<std::string_view> version);
    void save(const std::filesystem::path& output) const;
    ManagedVectorIndex(VectorIndex index, std::string version, std::string graph, std::string predicate,
                       std::string coverage)
        : index_(std::move(index)), version_(std::move(version)), graph_(std::move(graph)),
          predicate_(std::move(predicate)), coverage_(std::move(coverage)) {}
    VectorIndex index_;
    std::string version_, graph_, predicate_, coverage_;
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
    static void append(Impl& index, const Store& view, std::string_view predicate,
                       std::string_view subject = {});
    static void update_mean(Impl& index);
    std::shared_ptr<const Impl> index_;
};

// An immutable external text sidecar tied to one managed catalog and graph.
// A stale file is never used for a newer catalog; rebuild to a new path.
class ManagedTextIndex {
public:
    static ManagedTextIndex build(const std::filesystem::path& dataset, const std::filesystem::path& output,
                                  std::string graph = {}, std::string predicate = {});
    static ManagedIndexStatus status(const std::filesystem::path& dataset, const std::filesystem::path& index);
    static ManagedTextIndex open(const std::filesystem::path& dataset, const std::filesystem::path& index);
    // Refresh only subjects in a verified appended WAL suffix; the original
    // file is untouched. The output is a new sidecar for the pinned catalog.
    static ManagedTextIndex refresh(const std::filesystem::path& dataset, const std::filesystem::path& previous,
                                    const std::filesystem::path& output, std::size_t* changed_subjects = nullptr);
    const TextIndex& index() const { return index_; }
    const std::string& version() const { return version_; }
    const std::string& graph() const { return graph_; }
    const std::string& predicate() const { return predicate_; }

private:
    friend class ManagedHybridIndex;
    static ManagedTextIndex open_at(const std::filesystem::path& index, std::optional<std::string_view> version);
    void save(const std::filesystem::path& output) const;
    ManagedTextIndex(TextIndex index, std::string version, std::string graph, std::string predicate, std::string coverage)
        : index_(std::move(index)), version_(std::move(version)), graph_(std::move(graph)),
          predicate_(std::move(predicate)), coverage_(std::move(coverage)) {}
    TextIndex index_;
    std::string version_, graph_, predicate_, coverage_;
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
    friend class ManagedHybridIndex;
    HybridIndex(const Store& view, std::string embedding, VectorIndex vectors, TextIndex text)
        : view_(view), embedding_(std::move(embedding)), vectors_(std::move(vectors)), text_(std::move(text)) {}
    Store view_;
    std::string embedding_;
    VectorIndex vectors_;
    TextIndex text_;
};

// Offsets are zero-based Unicode scalar indices, end exclusive.
struct EvidenceSource {
    std::string state, reason;
    std::optional<std::string> representation, document, revision, quote;
    std::optional<std::size_t> start, end;
};

// One rooted outgoing witness per discovered RDF resource. Indices refer
// to the original statements in the associated hit's graph evidence.
struct EvidencePath {
    std::string target;
    std::vector<std::size_t> edge_indices;
};

struct EvidenceHit {
    HybridHit ranked;
    EvidenceSource source;
    std::vector<EvidencePath> paths;
};

struct EvidenceResult {
    std::string version, graph;
    std::vector<EvidenceHit> hits;
};

// Pins one committed dataset catalog for both sidecars, the eligibility
// query and original RDF evidence. A graph mismatch is an error.
class ManagedHybridIndex {
public:
    static ManagedHybridIndex open(const std::filesystem::path& dataset, const std::filesystem::path& text,
                                    const std::filesystem::path& vectors);
    EvidenceResult retrieve(std::string_view graph, std::string_view text, std::span<const float> vector,
                            const HybridOptions& options = {}) const;
    const HybridIndex& index() const { return index_; }
    const std::string& version() const { return version_; }
    const std::string& graph() const { return graph_; }

private:
    ManagedHybridIndex(HybridIndex index, std::string version, std::string graph)
        : index_(std::move(index)), version_(std::move(version)), graph_(std::move(graph)) {}
    HybridIndex index_;
    std::string version_, graph_;
};

}  // namespace triplebit
