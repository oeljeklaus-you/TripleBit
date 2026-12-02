#include <triplebit_search.hpp>
#include "rdf/rdf_value.hpp"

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

}  // namespace triplebit
