#include "syntax.hpp"
#include "triplebit.hpp"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cstdio>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>

namespace triplebit {
namespace {

bool space(int ch) {
    return ch != EOF && std::isspace(static_cast<unsigned char>(ch));
}

class Lexer {
public:
    explicit Lexer(std::istream& input) : input_(input) {}

    std::string next() {
        while (true) {
            while (space(input_.peek())) read();
            if (input_.peek() != '#') break;
            while (input_.peek() != EOF && read() != '\n') {}
        }
        const int lead = read();
        if (lead == EOF) return {};
        std::string token(1, static_cast<char>(lead));
        if (lead == '<') {
            delimited(token, '>');
        } else if (lead == '"') {
            delimited(token, '"');
            if (input_.peek() == '@') {
                token += static_cast<char>(read());
                const auto start = token.size();
                while (input_.peek() != EOF &&
                       (std::isalnum(static_cast<unsigned char>(input_.peek())) ||
                        input_.peek() == '-')) {
                    token += static_cast<char>(read());
                }
                if (token.size() == start) fail("empty language tag");
            } else if (input_.peek() == '^') {
                token += static_cast<char>(read());
                if (read() != '^' || read() != '<') fail("expected ^^<datatype>");
                token += "^<";
                delimited(token, '>');
            }
        } else if (!punctuation(lead)) {
            while (input_.peek() != EOF && !space(input_.peek()) &&
                   !punctuation(input_.peek()) && input_.peek() != '#') {
                if (input_.peek() == '<' || input_.peek() == '"') {
                    fail("expected a term separator");
                }
                token += static_cast<char>(read());
            }
        }
        return token;
    }

    [[noreturn]] void fail(const std::string& message) const {
        throw std::runtime_error("line " + std::to_string(line_) + ": " + message);
    }

private:
    static bool punctuation(int ch) {
        return ch == '.' || ch == '{' || ch == '}' || ch == '*';
    }

    int read() {
        const int ch = input_.get();
        if (input_.bad() || (input_.fail() && !input_.eof())) fail("input read failed");
        if (ch == '\n') ++line_;
        return ch;
    }

    void delimited(std::string& token, int end) {
        while (true) {
            const int ch = read();
            if (ch == EOF || ch == '\n' || ch == '\r') fail("unterminated term");
            token += static_cast<char>(ch);
            if (ch == end) return;
            if (ch == '\\') {
                const int escaped = read();
                if (escaped == EOF || escaped == '\n' || escaped == '\r') {
                    fail("unterminated escape");
                }
                token += static_cast<char>(escaped);
            }
        }
    }

    std::istream& input_;
    std::size_t line_ = 1;
};

bool keyword(const std::string& token, std::string_view word) {
    return token.size() == word.size() &&
           std::equal(token.begin(), token.end(), word.begin(), [](unsigned char a, char b) {
               return std::toupper(a) == b;
           });
}

Query::Term term(Lexer& lexer, std::string token, bool allow_variable, bool allow_literal) {
    if (token.empty() || token == "." || token == "{" || token == "}" || token == "*") {
        lexer.fail("expected a term");
    }
    if (token.front() == '?') {
        if (!allow_variable || token.size() == 1 ||
            !std::all_of(token.begin() + 1, token.end(), [](unsigned char ch) {
                return std::isalnum(ch) || ch == '_';
            })) {
            lexer.fail("invalid variable " + token);
        }
        return {true, token.substr(1)};
    }
    if (!allow_literal && token.front() == '"') lexer.fail("literal is only allowed as object");
    return {false, std::move(token)};
}

}  // namespace

void detail::parse_triples(std::istream& input, const std::function<void(const LexicalTriple&)>& emit) {
    Lexer lexer(input);
    for (auto token = lexer.next(); !token.empty(); token = lexer.next()) {
        const LexicalTriple triple{
            term(lexer, std::move(token), false, false).text,
            term(lexer, lexer.next(), false, false).text,
            term(lexer, lexer.next(), false, true).text
        };
        if (lexer.next() != ".") lexer.fail("expected '.' after triple");
        emit(triple);
    }
}

Query parse_query(std::istream& input) {
    Lexer lexer(input);
    Query query;
    std::unordered_map<std::string, std::string> prefixes;
    auto token = lexer.next();
    while (keyword(token, "PREFIX")) {
        const auto name = lexer.next();
        const auto iri = lexer.next();
        if (name.empty() || name.back() != ':' || name.find(':') != name.size() - 1 ||
            iri.size() < 2 || iri.front() != '<' || iri.back() != '>') {
            lexer.fail("expected PREFIX name: <iri>");
        }
        prefixes.insert_or_assign(name.substr(0, name.size() - 1), iri.substr(1, iri.size() - 2));
        token = lexer.next();
    }
    if (keyword(token, "ASK")) query.form = Query::Form::Ask;
    else if (!keyword(token, "SELECT")) lexer.fail("expected SELECT or ASK");
    token = lexer.next();
    bool all = false;
    if (query.form == Query::Form::Select) {
        if (keyword(token, "DISTINCT")) {
            query.distinct = true;
            token = lexer.next();
        }
        all = token == "*";
        if (all) token = lexer.next();
        std::unordered_set<std::string> projected;
        while (!all && !token.empty() && token.front() == '?') {
            auto variable = term(lexer, std::move(token), true, false);
            if (!projected.insert(variable.text).second) lexer.fail("duplicate projected variable");
            query.projection.push_back(std::move(variable.text));
            token = lexer.next();
        }
        if (!all && query.projection.empty()) lexer.fail("expected '*' or a projected variable");
    }
    if (keyword(token, "WHERE")) token = lexer.next();
    if (token != "{") lexer.fail("expected '{'");
    const auto resolve = [&](Query::Term& item, bool predicate) {
        if (item.variable) return;
        if (predicate && item.text == "a") {
            item.text = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
            return;
        }
        if (item.text.starts_with('<') || item.text.starts_with('"')) return;
        if (item.text.starts_with("_:")) lexer.fail("blank nodes in queries are unsupported");
        const auto separator = item.text.find(':');
        if (separator == std::string::npos) return;
        const auto found = prefixes.find(item.text.substr(0, separator));
        if (found == prefixes.end()) lexer.fail("undefined prefix in " + item.text);
        item.text = '<' + found->second + item.text.substr(separator + 1) + '>';
    };
    std::unordered_set<std::string> seen;
    token = lexer.next();
    while (token != "}") {
        Query::Pattern pattern{
            term(lexer, std::move(token), true, false),
            term(lexer, lexer.next(), true, false),
            term(lexer, lexer.next(), true, true)
        };
        resolve(pattern.subject, false);
        resolve(pattern.predicate, true);
        resolve(pattern.object, false);
        for (const auto* item : {&pattern.subject, &pattern.predicate, &pattern.object}) {
            if (item->variable && seen.insert(item->text).second && all) {
                query.projection.push_back(item->text);
            }
        }
        query.patterns.push_back(std::move(pattern));
        token = lexer.next();
        if (token == "}") break;
        if (token != ".") lexer.fail("expected '.' or '}'");
        token = lexer.next();
    }
    for (const auto& name : query.projection) {
        if (!seen.count(name)) lexer.fail("unbound projected variable ?" + name);
    }
    token = lexer.next();
    if (keyword(token, "LIMIT")) {
        token = lexer.next();
        std::uint64_t limit = 0;
        const char* end = token.data() + token.size();
        const auto result = std::from_chars(token.data(), end, limit);
        if (result.ec != std::errc{} || result.ptr != end) lexer.fail("expected unsigned LIMIT");
        query.limit = limit;
        token = lexer.next();
    }
    if (!token.empty()) lexer.fail("unexpected token " + token);
    return query;
}

}  // namespace triplebit
