#include <triplebit_search.hpp>
#include "rdf/rdf_value.hpp"
#include "retrieval/index_file.hpp"

#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <tuple>
#include <unordered_map>

namespace triplebit {
namespace {

using Code = std::unique_ptr<pcre2_code, decltype(&pcre2_code_free)>;
using Match = std::unique_ptr<pcre2_match_data, decltype(&pcre2_match_data_free)>;

const Code& token_pattern() {
    static const Code code = [] {
        // One ideographic or kana scalar, or a run of letters, marks and numbers.
        constexpr auto pattern = R"(([\p{Han}\p{Hiragana}\p{Katakana}])|(?:(?![\p{Han}\p{Hiragana}\p{Katakana}])[\p{L}\p{N}\p{M}])+)";
        int error;
        PCRE2_SIZE offset;
        Code result(pcre2_compile(reinterpret_cast<PCRE2_SPTR>(pattern), PCRE2_ZERO_TERMINATED,
                                  PCRE2_UTF | PCRE2_UCP, &error, &offset, nullptr), pcre2_code_free);
        if (!result) throw std::runtime_error("cannot compile Unicode token pattern");
        return result;
    }();
    return code;
}

template<class Emit>
void tokenize(std::string_view raw, Emit emit) {
    auto text = detail::unicode_case(raw, false, std::pmr::get_default_resource());
    if (!text) throw std::invalid_argument("search text must be UTF-8");
    const auto& code = token_pattern();
    Match data(pcre2_match_data_create_from_pattern(code.get(), nullptr), pcre2_match_data_free);
    if (!data) throw std::bad_alloc();
    std::string_view previous;
    std::size_t at = 0, prior_end = 0;
    while (at < text->size()) {
        const auto matched = pcre2_match(code.get(), reinterpret_cast<PCRE2_SPTR>(text->data()), text->size(),
                                         at, PCRE2_NO_UTF_CHECK, data.get(), nullptr);
        if (matched == PCRE2_ERROR_NOMATCH) break;
        if (matched < 0) throw std::runtime_error("Unicode tokenization failed");
        const auto* span = pcre2_get_ovector_pointer(data.get());
        const auto token = std::string_view(*text).substr(span[0], span[1] - span[0]);
        emit(std::string(token));
        if (matched == 2) {
            if (!previous.empty() && prior_end == span[0]) emit(std::string(previous) + std::string(token));
            previous = token;
        } else previous = {};
        at = prior_end = span[1];
    }
}

std::string language_range(std::string_view input) {
    std::string result;
    for (const char c : input) {
        if (c >= 'A' && c <= 'Z') result += static_cast<char>(c - 'A' + 'a');
        else result += c;
    }
    return result;
}

bool has_language(std::string_view tag, std::string_view range) {
    if (range.empty() || (range == "*" && !tag.empty())) return true;
    return tag == range || (tag.size() > range.size() && tag.starts_with(range) && tag[range.size()] == '-');
}

}  // namespace

struct TextIndex::Impl {
    struct Document {
        std::string resource, predicate, literal, language;
        std::size_t length;
    };
    struct Posting { std::size_t id, frequency; };
    std::vector<Document> docs;
    std::unordered_map<std::string, std::vector<Posting>> postings;
    double mean_length = 0;
};

TextIndex::TextIndex(const Store& view, std::string_view predicate) {
    if (!predicate.empty() && detail::rdf_value(predicate).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("expected a text predicate IRI");
    auto index = std::make_shared<Impl>();
    append(*index, view, predicate);
    update_mean(*index);
    index_ = std::move(index);
}

void TextIndex::append(Impl& index, const Store& view, std::string_view predicate, std::string_view subject) {
    Query query;
    const Query::Term property = predicate.empty() ? Query::Term{true, "property"} : Query::Term{false, std::string(predicate)};
    const Query::Term resource = subject.empty() ? Query::Term{true, "resource"} : Query::Term{false, std::string(subject)};
    query.patterns.push_back({resource, property, {true, "text"}});
    if (subject.empty()) query.projection.push_back("resource");
    query.projection.push_back("text");
    if (predicate.empty()) query.projection.push_back("property");
    const auto value_column = subject.empty() ? std::size_t{1} : std::size_t{0};
    view.select(query, [&](const auto& row) {
        const auto term = detail::rdf_value(row[value_column]);
        if (term.kind != detail::RdfKind::String && term.kind != detail::RdfKind::Language) return;
        const auto plain = detail::unescape(term.lexical, std::pmr::get_default_resource());
        std::unordered_map<std::string, std::size_t> counts;
        std::size_t length = 0;
        tokenize(plain, [&](std::string token) { ++length; ++counts[std::move(token)]; });
        if (!length) return;
        const auto id = index.docs.size();
        index.docs.push_back({std::string(subject.empty() ? row[0] : subject),
                              std::string(predicate.empty() ? row[value_column + 1] : predicate),
                              std::string(row[value_column]), language_range(term.language), length});
        for (const auto& [token, frequency] : counts) index.postings[token].push_back({id, frequency});
    });
}

void TextIndex::update_mean(Impl& index) {
    double total_length = 0;
    for (const auto& doc : index.docs) total_length += doc.length;
    index.mean_length = index.docs.empty() ? 0 : total_length / index.docs.size();
}

std::size_t TextIndex::size() const { return index_->docs.size(); }

TextSearchResult TextIndex::search(std::string_view query, std::size_t limit, std::string_view language) const {
    return rank(query, limit, language, false);
}

TextSearchResult TextIndex::search_resources(std::string_view query, std::size_t limit, std::string_view language) const {
    return rank(query, limit, language, true);
}

TextSearchResult TextIndex::rank(std::string_view query, std::size_t limit, std::string_view language, bool unique,
                                 const std::unordered_set<std::string>* eligible) const {
    TextSearchResult result;
    if (!limit || !size()) return result;
    std::vector<std::string> words;
    tokenize(query, [&](std::string token) { words.push_back(std::move(token)); });
    std::sort(words.begin(), words.end());
    words.erase(std::unique(words.begin(), words.end()), words.end());
    const auto range = language_range(language);
    std::unordered_map<std::size_t, double> scores;
    constexpr double k1 = 1.2, b = 0.75;
    for (const auto& word : words) {
        const auto found = index_->postings.find(word);
        if (found == index_->postings.end()) continue;
        const double df = found->second.size();
        const double idf = std::log1p((size() - df + 0.5) / (df + 0.5));
        for (const auto& posting : found->second) {
            const auto& doc = index_->docs[posting.id];
            if (!has_language(doc.language, range) || (eligible && !eligible->contains(doc.resource))) continue;
            const auto normalizer = k1 * (1 - b + b * doc.length / index_->mean_length);
            scores[posting.id] += idf * posting.frequency * (k1 + 1) / (posting.frequency + normalizer);
        }
    }
    const auto better = [&](const auto& a, const auto& b) {
        if (a.second != b.second) return a.second > b.second;
        const auto& x = index_->docs[a.first];
        const auto& y = index_->docs[b.first];
        return std::tie(x.resource, x.predicate, x.literal) < std::tie(y.resource, y.predicate, y.literal);
    };
    using Entry = std::pair<std::size_t, double>;
    std::vector<Entry> ranking;
    if (unique) {
        std::unordered_map<std::string_view, Entry> best;
        for (const auto& entry : scores) {
            auto [it, inserted] = best.emplace(index_->docs[entry.first].resource, entry);
            if (!inserted && better(entry, it->second)) it->second = entry;
        }
        ranking.reserve(best.size());
        for (const auto& item : best) ranking.push_back(item.second);
    } else ranking.assign(scores.begin(), scores.end());
    result.matched = ranking.size();
    const auto n = std::min(limit, ranking.size());
    std::partial_sort(ranking.begin(), ranking.begin() + n, ranking.end(), better);
    for (std::size_t i = 0; i < n; ++i) {
        const auto& [id, score] = ranking[i];
        const auto& doc = index_->docs[id];
        result.hits.push_back({doc.resource, doc.predicate, doc.literal, score});
    }
    return result;
}

namespace {
using namespace index_file;
constexpr std::string_view index_magic = "TBTEXT02";
constexpr std::string_view legacy_index_magic = "TBTEXT01";
}  // namespace

ManagedTextIndex ManagedTextIndex::build(const std::filesystem::path& dataset, const std::filesystem::path& output,
                                         std::string graph, std::string predicate) {
    graph = canonical_iri(std::move(graph));
    predicate = canonical_iri(std::move(predicate));
    auto [view, version] = DatasetStore::open_versioned_disk(dataset, graph_workspace);
    std::optional<TextIndex> index;
    view.visit_graphs([&](std::string_view name, const Store& store) {
        if (name == graph) index.emplace(store, predicate);
    });
    if (!index) throw std::invalid_argument("unknown text index graph");

    auto changes = DatasetStore::retrieval_changes(dataset, graph, predicate, {}, version);
    ManagedTextIndex result(std::move(*index), std::move(version), std::move(graph), std::move(predicate),
                            std::move(changes.coverage));
    result.save(output);
    return result;
}

void ManagedTextIndex::save(const std::filesystem::path& output) const {
    const auto& impl = *index_.index_;
    std::string data(index_magic);
    append_term(data, version_);
    append_term(data, graph_);
    append_term(data, predicate_);
    append_term(data, coverage_);
    append_number(data, impl.docs.size());
    for (const auto& doc : impl.docs) {
        append_term(data, doc.resource);
        append_term(data, doc.predicate);
        append_term(data, doc.literal);
        append_term(data, doc.language);
        append_number(data, doc.length);
    }
    using Word = decltype(impl.postings)::value_type;
    std::vector<const Word*> words;
    words.reserve(impl.postings.size());
    for (const auto& entry : impl.postings) words.push_back(&entry);
    std::sort(words.begin(), words.end(), [](const Word* a, const Word* b) { return a->first < b->first; });
    append_number(data, words.size());
    for (const auto* entry : words) {
        const auto& [word, postings] = *entry;
        append_term(data, word);
        append_number(data, postings.size());
        for (const auto& [id, frequency] : postings) {
            append_number(data, id);
            append_number(data, frequency);
        }
    }
    const auto hash = sha256(data);
    data.append(hash);
    publish_index(output, data, "text");
}

ManagedTextIndex ManagedTextIndex::open(const std::filesystem::path& dataset, const std::filesystem::path& path) {
    // Only HEAD is needed for a standalone sidecar read.
    return open_at(path, DatasetStore::committed_version(dataset));
}

ManagedIndexStatus ManagedTextIndex::status(const std::filesystem::path& dataset, const std::filesystem::path& path) {
    auto version = DatasetStore::committed_version(dataset);
    auto sidecar = open_at(path, {});
    return {std::move(version), std::move(sidecar.version_), std::move(sidecar.graph_), std::move(sidecar.predicate_),
            sidecar.index().size(), 0, !sidecar.coverage_.empty()};
}

ManagedTextIndex ManagedTextIndex::open_at(const std::filesystem::path& path,
                                           std::optional<std::string_view> expected_version) {
    const auto data = read_verified(path, "TBTEXT0", "text");
    if (!data.starts_with(index_magic) && !data.starts_with(legacy_index_magic)) invalid_index("text");
    IndexInput input{std::string_view(data).substr(index_magic.size()), "text"};
    auto version = input.term();
    if (expected_version && version != *expected_version)
        throw StaleDatasetVersion("persisted text index is stale; refresh or rebuild it");
    auto graph = input.term(), predicate = input.term();
    auto coverage = data.starts_with(index_magic) ? input.term() : std::string{};
    if (data.starts_with(index_magic) && coverage.empty()) invalid_index("text");
    auto impl = std::make_shared<TextIndex::Impl>();
    const auto doc_count = input.count(20);
    impl->docs.reserve(doc_count);
    double total_length = 0;
    for (std::size_t i = 0; i < doc_count; ++i) {
        auto resource = input.term(), property = input.term(), literal = input.term(), lang = input.term();
        const auto length = input.number();
        if (!length || (!predicate.empty() && property != predicate)) invalid_index("text");
        total_length += length;
        impl->docs.push_back({std::move(resource), std::move(property), std::move(literal), std::move(lang), length});
    }
    if (doc_count) impl->mean_length = total_length / doc_count;
    std::vector<std::size_t> remaining;
    remaining.reserve(doc_count);
    for (const auto& doc : impl->docs) remaining.push_back(doc.length);
    const auto word_count = input.count(8);
    for (std::size_t i = 0; i < word_count; ++i) {
        auto word = input.term();
        auto [it, added] = impl->postings.try_emplace(std::move(word));
        if (!added || it->first.empty()) invalid_index("text");
        const auto post_count = input.count(8);
        if (!post_count || post_count > doc_count) invalid_index("text");
        auto& postings = it->second;
        postings.reserve(post_count);
        for (std::size_t j = 0; j < post_count; ++j) {
            const auto id = input.number(), frequency = input.number();
            if (id >= doc_count || !frequency || frequency > remaining[id] ||
                (!postings.empty() && id <= postings.back().id)) invalid_index("text");
            remaining[id] -= frequency;
            postings.push_back({id, frequency});
        }
    }
    if (!input.pending.empty() || std::any_of(remaining.begin(), remaining.end(), [](auto count) { return count != 0; }))
        invalid_index("text");
    return ManagedTextIndex(TextIndex(std::move(impl)), std::move(version), std::move(graph), std::move(predicate),
                            std::move(coverage));
}

ManagedTextIndex ManagedTextIndex::refresh(const std::filesystem::path& dataset, const std::filesystem::path& previous,
                                           const std::filesystem::path& output, std::size_t* changed_subjects) {
    auto old = open_at(previous, {});
    if (old.coverage_.empty()) throw StaleDatasetVersion("previous text index has no WAL coverage; rebuild the index");
    auto changes = DatasetStore::retrieval_changes(dataset, old.graph(), old.predicate(), old.coverage_);
    if (changes.subjects.empty()) {
        // The verified prefix proves this graph's indexed statements did not change.
        old.version_ = std::move(changes.version);
        old.coverage_ = std::move(changes.coverage);
        old.save(output);
        if (changed_subjects) *changed_subjects = 0;
        return old;
    }

    auto [view, version] = DatasetStore::open_versioned_disk(dataset, graph_workspace, changes.version);
    const auto& source = *old.index_.index_;
    auto updated = std::make_shared<TextIndex::Impl>();
    const auto deleted = std::numeric_limits<std::size_t>::max();
    std::vector<std::size_t> remap(source.docs.size(), deleted);
    const std::unordered_set<std::string_view> changed(changes.subjects.begin(), changes.subjects.end());
    for (std::size_t id = 0; id < source.docs.size(); ++id) {
        const auto& record = source.docs[id];
        if (changed.contains(record.resource)) continue;
        remap[id] = updated->docs.size();
        updated->docs.push_back(record);
    }
    for (const auto& [term, postings] : source.postings) {
        std::vector<TextIndex::Impl::Posting> retained;
        for (const auto& [id, count] : postings) {
            if (remap[id] != deleted) retained.push_back({remap[id], count});
        }
        if (!retained.empty()) updated->postings.emplace(term, std::move(retained));
    }
    view.visit_graphs([&](std::string_view graph, const Store& store) {
        if (graph != old.graph()) return;
        for (const auto& subject : changes.subjects) TextIndex::append(*updated, store, old.predicate(), subject);
    });
    TextIndex::update_mean(*updated);
    ManagedTextIndex result(TextIndex(std::move(updated)), std::move(version), std::move(old.graph_),
                            std::move(old.predicate_), std::move(changes.coverage));
    result.save(output);
    if (changed_subjects) *changed_subjects = changes.subjects.size();
    return result;
}

}  // namespace triplebit
