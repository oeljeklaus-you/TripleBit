#include <triplebit_search.hpp>
#include "rdf/rdf_value.hpp"

#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>

#include <algorithm>
#include <cmath>
#include <cerrno>
#include <fcntl.h>
#include <fstream>
#include <limits>
#include <system_error>
#include <unistd.h>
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
    Query query;
    const Query::Term property = predicate.empty() ? Query::Term{true, "property"} : Query::Term{false, std::string(predicate)};
    query.patterns.push_back({{true, "resource"}, property, {true, "text"}});
    query.projection = {"resource", "text"};
    if (predicate.empty()) query.projection.push_back("property");
    double total_length = 0;
    view.select(query, [&](const auto& row) {
        const auto term = detail::rdf_value(row[1]);
        if (term.kind != detail::RdfKind::String && term.kind != detail::RdfKind::Language) return;
        const auto plain = detail::unescape(term.lexical, std::pmr::get_default_resource());
        std::unordered_map<std::string, std::size_t> counts;
        std::size_t length = 0;
        tokenize(plain, [&](std::string token) { ++length; ++counts[std::move(token)]; });
        if (!length) return;
        const auto id = index->docs.size();
        index->docs.push_back({std::string(row[0]), std::string(predicate.empty() ? row[2] : predicate),
                               std::string(row[1]), language_range(term.language), length});
        total_length += length;
        for (const auto& [token, frequency] : counts) index->postings[token].push_back({id, frequency});
    });
    if (!index->docs.empty()) index->mean_length = total_length / index->docs.size();
    index_ = std::move(index);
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
constexpr std::string_view index_magic = "TBTEXT01";
constexpr std::size_t checksum_size = 64;
constexpr std::size_t file_limit = 512 * 1024 * 1024;
constexpr std::size_t graph_workspace = 1U << 20;

std::string sha256(std::string_view bytes) {
    const auto value = detail::digest("SHA256", bytes, std::pmr::get_default_resource());
    if (!value || value->size() != checksum_size + 2) throw std::runtime_error("could not hash text index");
    return std::string(value->data() + 1, checksum_size);
}

[[noreturn]] void invalid_index() {
    throw std::runtime_error("invalid persisted text index; rebuild it");
}

void append_bytes(std::string& data, std::string_view value) {
    if (value.size() > file_limit - checksum_size - data.size())
        throw std::length_error("persisted text index exceeds 512 MiB");
    data.append(value);
}

void append_number(std::string& data, std::size_t value) {
    if (value > std::numeric_limits<std::uint32_t>::max())
        throw std::length_error("persisted text index integer exceeds 32 bits");
    std::array<char, 4> raw{};
    for (unsigned i = 0; i < raw.size(); ++i) raw[i] = static_cast<char>((value >> (i * 8)) & 0xff);
    append_bytes(data, std::string_view(raw.data(), raw.size()));
}

void append_term(std::string& data, std::string_view term) {
    append_number(data, term.size());
    append_bytes(data, term);
}

struct IndexInput {
    std::string_view pending;

    std::size_t number() {
        if (pending.size() < 4) invalid_index();
        std::uint32_t value = 0;
        for (unsigned i = 0; i < 4; ++i) value |= std::uint32_t(static_cast<unsigned char>(pending[i])) << (i * 8);
        pending.remove_prefix(4);
        return value;
    }

    std::string term() {
        const auto size = number();
        if (size > pending.size()) invalid_index();
        std::string result(pending.substr(0, size));
        pending.remove_prefix(size);
        return result;
    }

    std::size_t count(std::size_t minimum_record_size) {
        const auto n = number();
        if (n > pending.size() / minimum_record_size) invalid_index();
        return n;
    }
};

std::string canonical_iri(std::string term) {
    if (term.empty()) return term;
    if (detail::rdf_value(term).kind != detail::RdfKind::Iri)
        throw std::invalid_argument("expected a text index graph or predicate IRI");
    auto canonical = detail::canonical_term(term);
    return canonical ? std::move(*canonical) : std::move(term);
}

[[noreturn]] void index_io(const char* what) {
    throw std::system_error(errno, std::generic_category(), what);
}

// Stage next to the destination, then atomically create a new name without
// changing an existing file. The directory and file are synced separately.
void publish_index(const std::filesystem::path& path, std::string_view bytes) {
    const auto destination = std::filesystem::absolute(path);
    const auto parent = destination.parent_path();
    auto temp = (parent / ".triplebit-text-XXXXXX").string();
    const int directory = ::open(parent.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (directory < 0) index_io("open text index parent");
    int output = -1;
    bool staged = false;
    try {
        output = ::mkstemp(temp.data());
        if (output < 0) index_io("stage text index");
        staged = true;
        while (!bytes.empty()) {
            const auto count = ::write(output, bytes.data(), bytes.size());
            if (count < 0 && errno == EINTR) continue;
            if (count < 0) index_io("write text index");
            if (count == 0) throw std::runtime_error("short write to text index");
            bytes.remove_prefix(static_cast<std::size_t>(count));
        }
        if (::fsync(output) != 0) index_io("sync text index");
        if (::close(std::exchange(output, -1)) != 0) index_io("close text index");
        if (::link(temp.c_str(), destination.c_str()) != 0) index_io("publish new text index");
        if (::unlink(temp.c_str()) != 0) index_io("remove staged text index");
        staged = false;
        if (::fsync(directory) != 0) index_io("sync text index directory");
    } catch (...) {
        if (output >= 0) ::close(output);
        if (staged) ::unlink(temp.c_str());
        ::close(directory);
        throw;
    }
    ::close(directory);
}
} // namespace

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

    const auto& impl = *index->index_;
    std::string data(index_magic);
    append_term(data, version);
    append_term(data, graph);
    append_term(data, predicate);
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
    publish_index(output, data);
    return ManagedTextIndex(std::move(*index), std::move(version), std::move(graph), std::move(predicate));
}

ManagedTextIndex ManagedTextIndex::open(const std::filesystem::path& dataset, const std::filesystem::path& path) {
    // Capturing only HEAD is sufficient: the verified immutable sidecar owns
    // the terms and postings. A concurrent later commit cannot mutate it.
    const auto expected_version = DatasetStore::committed_version(dataset);
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    if (!file) throw std::runtime_error("could not open persisted text index");
    const auto size = file.tellg();
    if (size < static_cast<std::streamoff>(index_magic.size() + checksum_size) ||
        size > static_cast<std::streamoff>(file_limit)) invalid_index();
    std::string data(static_cast<std::size_t>(size), '\0');
    file.seekg(0);
    if (!file.read(data.data(), static_cast<std::streamsize>(size))) invalid_index();
    auto content = std::string_view(data).substr(0, data.size() - checksum_size);
    if (!content.starts_with(index_magic) || sha256(content) != std::string_view(data).substr(content.size())) invalid_index();
    IndexInput input{content.substr(index_magic.size())};
    auto version = input.term();
    if (version != expected_version) throw StaleDatasetVersion("persisted text index is stale; rebuild it");
    auto graph = input.term(), predicate = input.term();
    auto impl = std::make_shared<TextIndex::Impl>();
    const auto doc_count = input.count(20);
    impl->docs.reserve(doc_count);
    double total_length = 0;
    for (std::size_t i = 0; i < doc_count; ++i) {
        auto resource = input.term(), property = input.term(), literal = input.term(), lang = input.term();
        const auto length = input.number();
        if (!length || (!predicate.empty() && property != predicate)) invalid_index();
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
        if (!added || it->first.empty()) invalid_index();
        const auto post_count = input.count(8);
        if (!post_count || post_count > doc_count) invalid_index();
        auto& postings = it->second;
        postings.reserve(post_count);
        for (std::size_t j = 0; j < post_count; ++j) {
            const auto id = input.number(), frequency = input.number();
            if (id >= doc_count || !frequency || frequency > remaining[id] ||
                (!postings.empty() && id <= postings.back().id)) invalid_index();
            remaining[id] -= frequency;
            postings.push_back({id, frequency});
        }
    }
    if (!input.pending.empty() || std::any_of(remaining.begin(), remaining.end(), [](auto count) { return count != 0; }))
        invalid_index();
    return ManagedTextIndex(TextIndex(std::move(impl)), std::move(version), std::move(graph), std::move(predicate));
}

}  // namespace triplebit
