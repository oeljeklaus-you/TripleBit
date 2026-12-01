#include "syntax.hpp"
#include "triplebit.hpp"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cstdio>
#include <deque>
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
    explicit Lexer(std::istream& input, bool sparql = false) : input_(input), sparql_(sparql) {}

    std::string next() {
        while (true) {
            while (space(peek())) read();
            if (peek() != '#') break;
            while (peek() != EOF && read() != '\n') {}
        }
        const int lead = read();
        if (lead == EOF) return {};
        std::string token(1, static_cast<char>(lead));
        if (sparql_ && (lead == '!' || lead == '=' || lead == '>' || lead == '&' || lead == '|')) {
            const int next = peek();
            if (next == '=' || ((lead == '&' || lead == '|') && next == lead)) token += static_cast<char>(read());
        } else if (sparql_ && lead == '<' && peek() == '=') {
            token += static_cast<char>(read());
        } else if (lead == '<' && (!sparql_ || iri_ahead())) {
            delimited(token, '>');
        } else if (lead == '"') {
            delimited(token, '"');
            if (peek() == '@') {
                token += static_cast<char>(read());
                const auto start = token.size();
                while (peek() != EOF &&
                       (std::isalnum(static_cast<unsigned char>(peek())) ||
                        peek() == '-')) {
                    token += static_cast<char>(read());
                }
                if (token.size() == start) fail("empty language tag");
            } else if (peek() == '^') {
                token += static_cast<char>(read());
                if (read() != '^') fail("expected ^^datatype");
                token += '^';
                if (peek() == '<') {
                    token += static_cast<char>(read());
                    delimited(token, '>');
                } else if (sparql_) {
                    const auto start = token.size();
                    while (peek() != EOF && !space(peek()) && !punctuation(peek())) {
                        token += static_cast<char>(read());
                    }
                    if (start == token.size()) fail("expected datatype");
                } else fail("expected ^^<datatype>");
            }
        } else if (!punctuation(lead) || (sparql_ && (lead == '+' || lead == '.') &&
                   (std::isdigit(static_cast<unsigned char>(peek())) || (lead == '+' && peek() == '.')))) {
            const bool number = sparql_ &&
                (std::isdigit(static_cast<unsigned char>(lead)) || lead == '+' || lead == '-' || lead == '.');
            while (peek() != EOF && !space(peek()) && peek() != '#') {
                if (number && peek() == '.') {
                    if (token.find('.') != std::string::npos || token.find_first_of("eE") != std::string::npos) break;
                    const auto next = peek(1);
                    if (!std::isdigit(static_cast<unsigned char>(next)) && next != 'e' && next != 'E') break;
                    token += static_cast<char>(read());
                    continue;
                }
                if (number && (peek() == '+' || peek() == '-') &&
                    (token.back() == 'e' || token.back() == 'E')) {
                    token += static_cast<char>(read());
                    continue;
                }
                if (punctuation(peek()) || (sparql_ && (peek() == '<' || peek() == '>' || peek() == '?'))) break;
                if (peek() == '<' || peek() == '"') {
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
    bool punctuation(int ch) const {
        return ch == '.' || ch == '{' || ch == '}' || ch == '*' ||
               (sparql_ && (ch == '(' || ch == ')' || ch == ',' || ch == ';' ||
                            ch == '=' || ch == '!' || ch == '&' || ch == '|' || ch == '/' ||
                            ch == '^' || ch == '+' || ch == '<' || ch == '>'));
    }

    int pull() {
        const int ch = input_.get();
        if (input_.bad() || (input_.fail() && !input_.eof())) fail("input read failed");
        return ch;
    }

    int peek(std::size_t position = 0) {
        while (pending_.size() <= position) {
            const auto ch = pull();
            if (ch == EOF) return EOF;
            pending_.push_back(static_cast<unsigned char>(ch));
        }
        return pending_[position];
    }

    bool iri_ahead() {
        for (std::size_t i = 0;; ++i) {
            const auto ch = peek(i);
            if (ch == '>') return true;
            if (ch == EOF || ch <= ' ' || ch == '<' || ch == '"' || ch == '{' || ch == '}' ||
                ch == '|' || ch == '^' || ch == '`') return false;
        }
    }

    int read() {
        const int ch = pending_.empty() ? pull() : pending_.front();
        if (!pending_.empty()) pending_.pop_front();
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
    std::deque<unsigned char> pending_;
    std::size_t line_ = 1;
    bool sparql_;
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

namespace {

constexpr std::string_view xsd = "http://www.w3.org/2001/XMLSchema#";

std::string numeric_type(std::string_view text) {
    std::size_t i = 0;
    if (!text.empty() && (text.front() == '+' || text.front() == '-')) ++i;
    const auto digits = [&] {
        const auto first = i;
        while (i < text.size() && text[i] >= '0' && text[i] <= '9') ++i;
        return i != first;
    };
    const bool head = digits();
    bool decimal = i < text.size() && text[i] == '.';
    bool fraction = false;
    if (decimal) {
        ++i;
        fraction = digits();
    }
    if (!head && !fraction) return {};
    const bool floating = i < text.size() && (text[i] == 'e' || text[i] == 'E');
    if (floating) {
        ++i;
        if (i < text.size() && (text[i] == '+' || text[i] == '-')) ++i;
        if (!digits()) return {};
    }
    if (i != text.size() || (decimal && !fraction && !floating)) return {};
    return floating ? "double" : decimal ? "decimal" : "integer";
}

class QueryParser {
public:
    explicit QueryParser(std::istream& input) : lexer_(input, true), current_(lexer_.next()) {}

    Query parse() {
        Query query;
        prefixes();
        if (take("ASK")) query.form = Query::Form::Ask;
        else expect("SELECT");
        bool all = false;
        std::unordered_set<std::string> projected;
        if (query.form == Query::Form::Select) {
            query.distinct = take("DISTINCT");
            all = take("*");
            while (!all && (current_.starts_with('?') || current_ == "(")) {
                auto name = current_ == "(" ? aggregate(query) : variable();
                if (!projected.insert(name).second) lexer_.fail("duplicate projected variable");
                query.projection.push_back(std::move(name));
            }
            if (!all && query.projection.empty()) lexer_.fail("expected '*' or a projection");
        }
        take("WHERE");
        auto root = group(0);
        if (take("GROUP")) {
            if (query.form == Query::Form::Ask) lexer_.fail("GROUP BY requires SELECT");
            expect("BY");
            do { query.group_by.push_back(variable()); } while (current_.starts_with('?'));
        }
        if (take("ORDER")) {
            expect("BY");
            do {
                bool descending = false;
                Query::Expression key;
                if ((descending = take("DESC")) || take("ASC")) {
                    expect("(");
                    key = expression();
                    expect(")");
                } else {
                    key = expression();
                }
                query.order.push_back({std::move(key), descending});
            } while (!current_.empty() && !keyword(current_, "LIMIT"));
        }
        if (take("LIMIT")) {
            const auto value = pop();
            std::uint64_t limit = 0;
            const char* end = value.data() + value.size();
            const auto result = std::from_chars(value.data(), end, limit);
            if (result.ec != std::errc{} || result.ptr != end) lexer_.fail("expected unsigned LIMIT");
            query.limit = limit;
        }
        if (!current_.empty()) lexer_.fail("unexpected token " + current_);
        if (all) {
            if (!query.aggregates.empty() || !query.group_by.empty()) lexer_.fail("grouped SELECT requires explicit projections");
            query.projection = names_;
        }
        for (const auto& name : query.projection) {
            const bool alias = std::any_of(query.aggregates.begin(), query.aggregates.end(),
                [&](const auto& item) { return item.alias == name; });
            if (!alias && !seen_.contains(name)) lexer_.fail("unbound projected variable ?" + name);
            if (!alias && (!query.aggregates.empty() || !query.group_by.empty()) &&
                std::find(query.group_by.begin(), query.group_by.end(), name) == query.group_by.end()) {
                lexer_.fail("projection must be grouped or aggregated: ?" + name);
            }
            if (alias && seen_.contains(name)) lexer_.fail("aggregate alias is already in scope: ?" + name);
        }
        const bool simple = root->filters.empty() && query.order.empty() && query.group_by.empty() &&
            query.aggregates.empty() && std::all_of(root->steps.begin(), root->steps.end(), [](const auto& step) {
                return step.kind == Query::Step::Kind::Triple && step.path.empty();
            });
        if (simple) {
            for (auto& step : root->steps) query.patterns.push_back(std::move(step.pattern));
        } else {
            query.group = std::move(root);
        }
        return query;
    }

    std::vector<detail::UpdateOperation> updates() {
        std::vector<detail::UpdateOperation> result;
        while (!current_.empty()) {
            prefixes();
            detail::UpdateOperation op;
            if (take("INSERT")) {
                const bool data = take("DATA");
                op.insert = update_template(!data, true);
                if (!data) op.where = update_where();
            } else if (take("DELETE")) {
                if (take("DATA")) {
                    op.remove = update_template(false, false);
                } else if (take("WHERE")) {
                    reset_variables();
                    const auto root = group(0);
                    op.remove = template_patterns(*root, true);
                    op.where = select_all(std::move(root));
                } else {
                    op.remove = update_template(true, false);
                    if (take("INSERT")) op.insert = update_template(true, true);
                    op.where = update_where();
                }
            } else {
                lexer_.fail("expected INSERT or DELETE update");
            }
            result.push_back(std::move(op));
            if (current_.empty()) break;
            expect(";");
        }
        if (result.empty()) lexer_.fail("expected a SPARQL Update request");
        return result;
    }

private:
    void prefixes() {
        while (take("PREFIX")) {
            const auto name = pop();
            const auto iri = pop();
            if (name.empty() || name.back() != ':' || name.find(':') != name.size() - 1 ||
                iri.size() < 2 || iri.front() != '<' || iri.back() != '>') {
                lexer_.fail("expected PREFIX name: <iri>");
            }
            prefixes_.insert_or_assign(name.substr(0, name.size() - 1), iri.substr(1, iri.size() - 2));
        }
    }

    void reset_variables() {
        names_.clear();
        seen_.clear();
    }

    Query select_all(std::shared_ptr<const Query::Group> root) {
        Query query;
        query.projection = names_;
        if (root->filters.empty() && std::all_of(root->steps.begin(), root->steps.end(), [](const auto& step) {
                return step.kind == Query::Step::Kind::Triple && step.path.empty();
            })) {
            for (const auto& step : root->steps) query.patterns.push_back(step.pattern);
        } else {
            query.group = std::move(root);
        }
        return query;
    }

    Query update_where() {
        expect("WHERE");
        reset_variables();
        auto root = group(0);
        const auto has_graph = [&](auto&& self, const Query::Group& group) -> bool {
            return std::any_of(group.steps.begin(), group.steps.end(), [&](const auto& step) {
                return step.kind == Query::Step::Kind::Graph || (step.group && self(self, *step.group));
            });
        };
        if (has_graph(has_graph, *root)) lexer_.fail("update WHERE supports only the default graph");
        return select_all(std::move(root));
    }

    std::vector<Query::Pattern> template_patterns(const Query::Group& root, bool variables) {
        if (!root.filters.empty()) lexer_.fail("FILTER is only allowed in an update WHERE group");
        std::vector<Query::Pattern> patterns;
        for (const auto& step : root.steps) {
            if (step.kind != Query::Step::Kind::Triple || !step.path.empty()) {
                lexer_.fail("update templates require triples in the default graph");
            }
            for (const auto* item : {&step.pattern.subject, &step.pattern.predicate, &step.pattern.object}) {
                if (!variables && item->variable) lexer_.fail("DATA blocks require ground triple terms");
            }
            const auto valid = [](const Query::Term& term, bool blank, bool literal) {
                return term.variable || term.text.starts_with('<') ||
                       (blank && term.text.starts_with("_:")) || (literal && term.text.starts_with('"'));
            };
            if (!valid(step.pattern.subject, true, false) || !valid(step.pattern.predicate, false, false) ||
                !valid(step.pattern.object, true, true)) lexer_.fail("invalid RDF term in update template");
            patterns.push_back(step.pattern);
        }
        return patterns;
    }

    std::vector<Query::Pattern> update_template(bool variables, bool blank) {
        allow_blank_ = blank;
        auto root = group(0);
        allow_blank_ = false;
        return template_patterns(*root, variables);
    }

    using Expression = Query::Expression;
    using Op = Expression::Op;

    bool is(std::string_view key) { return keyword(current_, key); }
    bool take(std::string_view key) {
        if (!is(key)) return false;
        pop();
        return true;
    }
    void expect(std::string_view key) {
        if (!take(key)) lexer_.fail("expected " + std::string(key) + ", got " + current_);
    }
    std::string pop() {
        auto previous = std::move(current_);
        current_ = lexer_.next();
        return previous;
    }

    std::string variable() {
        const auto name = term(lexer_, pop(), true, false);
        if (!name.variable) lexer_.fail("expected a variable");
        return name.text;
    }

    std::string expand(std::string name) {
        if (name.starts_with('<')) return name;
        const auto separator = name.find(':');
        if (separator == std::string::npos) lexer_.fail("expected a prefixed IRI");
        const auto found = prefixes_.find(name.substr(0, separator));
        if (found == prefixes_.end()) lexer_.fail("undefined prefix in " + name);
        return '<' + found->second + name.substr(separator + 1) + '>';
    }

    Query::Term resolved(std::string token, bool literal, bool predicate = false) {
        if (token == "(" || token == ")" || token == "," || token == ";" || token == "=" ||
            token == "!" || token == "<" || token == ">" || token == "+" || token == "/" || token == "^") {
            lexer_.fail("expected a term");
        }
        auto result = term(lexer_, std::move(token), true, literal);
        auto& value = result.text;
        if (result.variable || value.starts_with('<')) return result;
        if (value.starts_with("_:")) {
            if (!allow_blank_ || predicate || value.size() < 3) lexer_.fail("blank node not allowed here");
            return result;
        }
        if (predicate && value == "a") {
            value = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
        } else if (value.starts_with('"')) {
            const auto datatype = value.rfind("^^");
            if (datatype != std::string::npos && datatype > value.find_last_of('"')) {
                value = value.substr(0, datatype + 2) + expand(value.substr(datatype + 2));
            }
        } else if (literal && (value == "true" || value == "false")) {
            value = '"' + value + "\"^^<" + std::string(xsd) + "boolean>";
        } else if (auto type = literal ? numeric_type(value) : std::string{}; !type.empty()) {
            value = '"' + value + "\"^^<" + std::string(xsd) + type + '>';
        } else if (value.find(':') != std::string::npos) {
            value = expand(value);
        } else {
            lexer_.fail("expected an RDF term, got " + value);
        }
        return result;
    }

    void note(const Query::Term& item) {
        if (item.variable && seen_.insert(item.text).second) names_.push_back(item.text);
    }

    std::shared_ptr<Query::Group> group(std::size_t depth) {
        if (depth >= 128) lexer_.fail("graph pattern nesting limit exceeded");
        expect("{");
        auto result = std::make_shared<Query::Group>();
        while (!take("}")) {
            Query::Step step;
            if (take("FILTER")) {
                result->filters.push_back(expression());
            } else if (take("OPTIONAL")) {
                step.kind = Query::Step::Kind::Optional;
                step.group = group(depth + 1);
                result->steps.push_back(std::move(step));
            } else if (take("GRAPH")) {
                step.kind = Query::Step::Kind::Graph;
                step.graph = resolved(pop(), false);
                if (!step.graph.variable && !step.graph.text.starts_with('<')) lexer_.fail("expected graph IRI");
                note(step.graph);
                step.group = group(depth + 1);
                result->steps.push_back(std::move(step));
            } else if (current_ == "{") {
                step.kind = Query::Step::Kind::Group;
                step.group = group(depth + 1);
                result->steps.push_back(std::move(step));
            } else {
                const auto subject = resolved(pop(), false);
                note(subject);
                for (;;) {
                    step = Query::Step{};
                    step.pattern.subject = subject;
                    const bool inverse = take("^");
                    step.pattern.predicate = resolved(pop(), false, true);
                    if (inverse || current_ == "/" || current_ == "*" || current_ == "+" || current_ == "?") {
                        auto edge = step.pattern.predicate;
                        auto backwards = inverse;
                        for (;;) {
                            if (edge.variable || !edge.text.starts_with('<')) lexer_.fail("expected path predicate IRI");
                            step.path.push_back({std::move(edge.text), backwards});
                            if (step.path.size() > 128) lexer_.fail("property path exceeds 128 edges");
                            if (!take("/")) break;
                            backwards = take("^");
                            edge = resolved(pop(), false, true);
                        }
                        if (current_ == "*" || current_ == "+" || current_ == "?") {
                            if (step.path.size() != 1) lexer_.fail("repetition requires a single path predicate");
                            step.path_repeat = pop()[0];
                        }
                    }
                    note(step.pattern.predicate);
                    do {
                        step.pattern.object = resolved(pop(), true);
                        note(step.pattern.object);
                        result->steps.push_back(step);
                    } while (take(","));
                    if (!take(";")) break;
                    while (take(";")) {}
                    if (current_ == "." || current_ == "}" || current_ == "{" ||
                        is("OPTIONAL") || is("FILTER") || is("GRAPH")) break;
                }
                if (current_ != "." && current_ != "}" && current_ != "{" &&
                    !is("OPTIONAL") && !is("FILTER") && !is("GRAPH")) lexer_.fail("expected '.' or group clause");
            }
            take(".");
        }
        return result;
    }

    Expression expression(unsigned min = 0, unsigned depth = 0) {
        if (depth >= 128) lexer_.fail("expression nesting limit exceeded");
        Expression left = primary(depth);
        unsigned operators = 0;
        for (;;) {
            Op op;
            unsigned precedence;
            if (current_ == "||") { op = Op::Or; precedence = 1; }
            else if (current_ == "&&") { op = Op::And; precedence = 2; }
            else {
                precedence = 3;
                if (current_ == "=") op = Op::Equal;
                else if (current_ == "!=") op = Op::NotEqual;
                else if (current_ == "<") op = Op::Less;
                else if (current_ == "<=") op = Op::LessEqual;
                else if (current_ == ">") op = Op::Greater;
                else if (current_ == ">=") op = Op::GreaterEqual;
                else break;
            }
            if (precedence < min) break;
            if (++operators > 128) lexer_.fail("expression operator limit exceeded");
            pop();
            left = {op, {}, {std::move(left), expression(precedence + 1, depth + 1)}};
        }
        return left;
    }

    Expression primary(unsigned depth) {
        if (take("(")) {
            auto inner = expression(0, depth + 1);
            expect(")");
            return inner;
        }
        if (take("!")) return {Op::Not, {}, {expression(4, depth + 1)}};
        const auto name = pop();
        if (current_ != "(" || name.starts_with('?') || name.starts_with('<')) {
            return {Op::Term, resolved(name, true), {}};
        }
        const std::pair<std::string_view, Op> functions[]{
            {"BOUND", Op::Bound}, {"ISIRI", Op::IsIri}, {"ISURI", Op::IsIri}, {"ISBLANK", Op::IsBlank},
            {"ISLITERAL", Op::IsLiteral}, {"ISNUMERIC", Op::IsNumeric}, {"SAMETERM", Op::SameTerm},
            {"LANG", Op::Lang}, {"DATATYPE", Op::Datatype}, {"STR", Op::Str}, {"LANGMATCHES", Op::LangMatches}
        };
        for (const auto& [key, op] : functions) {
            if (!keyword(name, key)) continue;
            expect("(");
            Expression result{op, {}, {expression(0, depth + 1)}};
            if (op == Op::SameTerm || op == Op::LangMatches) {
                expect(",");
                result.args.push_back(expression(0, depth + 1));
            }
            if (op == Op::Bound && (result.args.front().op != Op::Term || !result.args.front().term.variable)) {
                lexer_.fail("BOUND requires a variable");
            }
            expect(")");
            return result;
        }
        lexer_.fail("unsupported expression function " + name);
    }

    std::string aggregate(Query& query) {
        using Kind = Query::Aggregate::Kind;
        expect("(");
        const auto name = pop();
        const std::pair<std::string_view, Kind> functions[]{
            {"COUNT", Kind::Count}, {"SUM", Kind::Sum}, {"AVG", Kind::Avg}, {"MIN", Kind::Min},
            {"MAX", Kind::Max}, {"SAMPLE", Kind::Sample}, {"GROUP_CONCAT", Kind::GroupConcat}
        };
        for (const auto& [key, kind] : functions) {
            if (!keyword(name, key)) continue;
            Query::Aggregate aggregate{};
            aggregate.kind = kind;
            expect("(");
            aggregate.distinct = take("DISTINCT");
            aggregate.star = take("*");
            if (aggregate.star && kind != Kind::Count) lexer_.fail("only COUNT accepts '*'");
            if (!aggregate.star) aggregate.expression = expression();
            if (kind == Kind::GroupConcat && take(";")) {
                expect("SEPARATOR");
                expect("=");
                const auto separator = pop();
                if (separator.size() < 2 || separator.front() != '"' || separator.back() != '"') {
                    lexer_.fail("expected a plain string separator");
                }
                aggregate.separator = separator.substr(1, separator.size() - 2);
            }
            expect(")");
            expect("AS");
            aggregate.alias = variable();
            expect(")");
            query.aggregates.push_back(std::move(aggregate));
            return query.aggregates.back().alias;
        }
        lexer_.fail("unsupported aggregate " + name);
    }

    bool allow_blank_ = false;
    Lexer lexer_;
    std::string current_;
    std::unordered_map<std::string, std::string> prefixes_;
    std::unordered_set<std::string> seen_;
    std::vector<std::string> names_;
};

}  // namespace

Query parse_query(std::istream& input) { return QueryParser(input).parse(); }

std::vector<detail::UpdateOperation> detail::parse_updates(std::istream& input) {
    return QueryParser(input).updates();
}

}  // namespace triplebit
