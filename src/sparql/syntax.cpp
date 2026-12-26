#include "syntax.hpp"
#include "grouped_exists.hpp"
#include "group_key_exists.hpp"
#include "aggregate_exists.hpp"
#include "iri_reference.hpp"
#include "names.hpp"
#include "rdf/rdf_value.hpp"
#include <triplebit.hpp>

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cstdio>
#include <deque>
#include <stdexcept>
#include <streambuf>
#include <unordered_map>
#include <unordered_set>

namespace triplebit {
namespace {

bool space(int ch) {
    return ch != EOF && std::isspace(static_cast<unsigned char>(ch));
}

class Lexer {
public:
    explicit Lexer(std::istream& input, bool sparql = false,
                   std::size_t max_token = std::numeric_limits<std::size_t>::max(),
                   std::size_t update_workspace = std::numeric_limits<std::size_t>::max())
        : input_(&input), sparql_(sparql), max_token_(max_token), update_workspace_(update_workspace) {}

    explicit Lexer(std::streambuf& bounded_wal)
        : bounded_wal_(&bounded_wal), sparql_(false), max_token_(std::numeric_limits<std::size_t>::max()),
          update_workspace_(std::numeric_limits<std::size_t>::max()) {}

    std::string next(std::size_t limit) {
        max_token_ = limit;
        return next();
    }

    std::string next() {
        while (true) {
            while (space(peek())) read();
            if (peek() != '#') break;
            while (peek() != EOF && read() != '\n') {}
        }
        int lead = read();
        if (sparql_ && lead == '$') lead = '?';
        if (lead == EOF) return {};
        std::string token;
        append(token, lead);
        if (sparql_ && (lead == '!' || lead == '=' || lead == '>' || lead == '&' || lead == '|')) {
            const int next = peek();
            if (next == '=' || ((lead == '&' || lead == '|') && next == lead)) append(token, read());
        } else if (sparql_ && lead == '<' && peek() == '=') {
            append(token, read());
        } else if (lead == '<' && (!sparql_ || iri_ahead())) {
            delimited(token, '>');
        } else if (lead == '"' || (sparql_ && lead == '\'')) {
            if (sparql_) quoted_string(token, lead);
            else delimited(token, '"');
            if (peek() == '@') {
                append(token, read());
                const auto start = token.size();
                while (peek() != EOF &&
                       (std::isalnum(static_cast<unsigned char>(peek())) ||
                        peek() == '-')) {
                    append(token, read());
                }
                if (token.size() == start) fail("empty language tag");
            } else if (peek() == '^') {
                append(token, read());
                if (read() != '^') fail("expected ^^datatype");
                append(token, '^');
                if (peek() == '<') {
                    append(token, read());
                    delimited(token, '>');
                } else if (sparql_) {
                    const auto start = token.size();
                    while (peek() != EOF && !space(peek()) && peek() != '#') {
                        if (name_piece(token)) continue;
                        if (punctuation(peek()) && peek() != '-') break;
                        append(token, read());
                    }
                    if (start == token.size()) fail("expected datatype");
                } else fail("expected ^^<datatype>");
            }
        } else if (!punctuation(lead) || (sparql_ && (lead == '+' || lead == '-' || lead == '.') &&
                   (std::isdigit(static_cast<unsigned char>(peek())) ||
                    (lead != '.' && peek() == '.' && std::isdigit(static_cast<unsigned char>(peek(1))))))) {
            const bool number = sparql_ &&
                (std::isdigit(static_cast<unsigned char>(lead)) || lead == '+' || lead == '-' || lead == '.');
            while (peek() != EOF && !space(peek()) && peek() != '#') {
                if (sparql_ && !number && lead != '?' && name_piece(token)) continue;
                if (number && peek() == '.') {
                    if (token.find('.') != std::string::npos || token.find_first_of("eE") != std::string::npos) break;
                    const auto next = peek(1);
                    if (!std::isdigit(static_cast<unsigned char>(next)) && next != 'e' && next != 'E') break;
                    append(token, read());
                    continue;
                }
                if (number && (peek() == '+' || peek() == '-') &&
                    (token.back() == 'e' || token.back() == 'E')) {
                    append(token, read());
                    continue;
                }
                if (sparql_ && !number && lead != '?' && peek() == '-') {
                    append(token, read());
                    continue;
                }
                if (punctuation(peek()) || (sparql_ && (peek() == '<' || peek() == '>' || peek() == '?'))) break;
                if (peek() == '<' || peek() == '"') {
                    fail("expected a term separator");
                }
                append(token, read());
            }
        }
        return token;
    }

    [[noreturn]] void fail(const std::string& message) const {
        throw std::runtime_error("line " + std::to_string(line_) + ": " + message);
    }

    void charge_update(std::size_t units, std::size_t bytes_per_unit = 1) {
        if (update_workspace_ == std::numeric_limits<std::size_t>::max()) return;
        if (units > update_workspace_ / bytes_per_unit) fail("SPARQL Update request exceeds its parser workspace");
        update_workspace_ -= units * bytes_per_unit;
    }

private:
    void append(std::string& token, int ch) const {
        if (token.size() == max_token_)
            throw detail::InputTermBudgetExceeded("line " + std::to_string(line_) +
                                                  ": disk write memory budget exceeded by input term");
        token += static_cast<char>(ch);
    }

    bool name_piece(std::string& token) {
        if (peek() == '\\') {
            append(token, read());
            if (peek() == EOF) fail("incomplete prefixed name escape");
            append(token, read());
            return true;
        }
        if (peek() != '.') return false;
        std::size_t n = 1;
        while (peek(n) == '.') ++n;
        const int next = peek(n);
        if (next < 0 || !(next >= 128 || std::isalnum(static_cast<unsigned char>(next)) ||
            next == '-' || next == '_' || next == ':' || next == '%' || next == '\\')) return false;
        while (n--) append(token, read());
        return true;
    }

    bool punctuation(int ch) const {
        return ch == '.' || ch == '{' || ch == '}' || ch == '*' ||
               (sparql_ && (ch == '(' || ch == ')' || ch == '[' || ch == ']' || ch == ',' || ch == ';' ||
                            ch == '=' || ch == '!' || ch == '&' || ch == '|' || ch == '/' ||
                            ch == '^' || ch == '+' || ch == '-' || ch == '<' || ch == '>'));
    }

    int pull() {
        // The internal WAL streambuf is already length-delimited. Its
        // read failures throw; do not construct an istream sentry per byte.
        if (bounded_wal_) return bounded_wal_->sbumpc();
        const int ch = input_->get();
        if (input_->bad() || (input_->fail() && !input_->eof())) fail("input read failed");
        // Budget token storage, syntax nodes and transient copies conservatively.
        if (ch != EOF) charge_update(1, 64);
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

    void quoted_string(std::string& token, int quote) {
        const bool long_form = peek() == quote && peek(1) == quote;
        if (long_form) { read(); read(); }
        token.front() = '"';  // Normalize the delimiter for RDF dictionary lookup.
        for (;;) {
            const int ch = read();
            if (ch == EOF || (!long_form && (ch == '\n' || ch == '\r'))) fail("unterminated string");
            if (ch == quote && (!long_form || (peek() == quote && peek(1) == quote))) {
                if (long_form) { read(); read(); }
                append(token, '"');
                return;
            }
            if (ch == '\\') {
                const int escaped = read();
                if (escaped == '\'') { append(token, '\''); continue; }
                if (escaped == EOF || std::string_view("tbnrf\"\\uU").find(escaped) == std::string_view::npos)
                    fail("invalid string escape");
                append(token, '\\');
                append(token, escaped);
                if (escaped == 'u' || escaped == 'U') {
                    unsigned cp = 0;
                    for (int i = 0; i < (escaped == 'u' ? 4 : 8); ++i) {
                        const int hex = read();
                        if (hex == EOF || !std::isxdigit(static_cast<unsigned char>(hex))) fail("invalid Unicode escape");
                        cp = cp * 16 + (hex <= '9' ? hex - '0' : (hex | 32) - 'a' + 10);
                        append(token, hex);
                    }
                    if (cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) fail("invalid Unicode scalar");
                }
            } else if (ch == '\n' || ch == '\r' || ch == '\t' || ch == '"') {
                append(token, '\\');
                append(token, ch == '\n' ? 'n' : ch == '\r' ? 'r' : ch == '\t' ? 't' : '"');
            } else append(token, ch);
        }
    }

    void delimited(std::string& token, int end) {
        while (true) {
            const int ch = read();
            if (ch == EOF || ch == '\n' || ch == '\r') fail("unterminated term");
            append(token, ch);
            if (ch == end) return;
            if (ch == '\\') {
                const int escaped = read();
                if (escaped == EOF || escaped == '\n' || escaped == '\r') {
                    fail("unterminated escape");
                }
                append(token, escaped);
            }
        }
    }

    std::istream* input_ = nullptr;
    std::streambuf* bounded_wal_ = nullptr;
    std::deque<unsigned char> pending_;
    std::size_t line_ = 1;
    bool sparql_;
    std::size_t max_token_;
    std::size_t update_workspace_;
};

bool keyword(std::string_view token, std::string_view word) {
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
        if (!allow_variable || !detail::valid_name(std::string_view(token).substr(1), detail::NameKind::Variable)) {
            lexer.fail("invalid variable " + token);
        }
        return {true, token.substr(1)};
    }
    if (!allow_literal && token.front() == '"') lexer.fail("literal is only allowed as object");
    return {false, std::move(token)};
}

void parse_lexical_triples(Lexer& lexer, const std::function<void(const detail::LexicalTriple&)>& emit,
                           std::size_t max_token, const std::function<std::size_t()>& triple_byte_limit) {
    for (;;) {
        auto available = triple_byte_limit ? triple_byte_limit() : std::numeric_limits<std::size_t>::max();
        const auto next = [&] {
            auto token = lexer.next(std::min(max_token, available));
            available -= token.size();
            return token;
        };
        auto subject = next();
        if (subject.empty()) return;
        const detail::LexicalTriple triple{
            term(lexer, std::move(subject), false, false).text,
            term(lexer, next(), false, false).text,
            term(lexer, next(), false, true).text
        };
        if (next() != ".") lexer.fail("expected '.' after triple");
        emit(triple);
    }
}

}  // namespace

void detail::parse_triples(std::istream& input, const std::function<void(const LexicalTriple&)>& emit,
                           std::size_t max_token, const std::function<std::size_t()>& triple_byte_limit) {
    Lexer lexer(input, false, max_token);
    parse_lexical_triples(lexer, emit, max_token, triple_byte_limit);
}

void detail::parse_buffered_wal_triples(std::streambuf& buffer, const std::function<void(const LexicalTriple&)>& emit,
                                       const std::function<std::size_t()>& triple_byte_limit) {
    Lexer lexer(buffer);
    parse_lexical_triples(lexer, emit, std::numeric_limits<std::size_t>::max(), triple_byte_limit);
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
    explicit QueryParser(std::istream& input, std::size_t update_workspace = std::numeric_limits<std::size_t>::max())
        : lexer_(input, true, std::numeric_limits<std::size_t>::max(), update_workspace), current_(lexer_.next()) {}

    Query parse() {
        prologue();
        return query_body(0);
    }

    Query query_body(std::size_t depth) {
        Query query;
        const bool nested = depth != 0;
        const auto at_end = [&] { return nested ? is("}") : current_.empty(); };
        bool construct_short = false;
        bool describe_all = false;
        std::unordered_set<std::string> projected;
        if (take("ASK")) query.form = Query::Form::Ask;
        else if (take("CONSTRUCT")) {
            query.form = Query::Form::Construct;
            construct_short = is("WHERE") || is("FROM");
            if (!construct_short) query.construct_template = parse_template(true, true);
            reset_variables();
        } else if (take("DESCRIBE")) {
            query.form = Query::Form::Describe;
            describe_all = take("*");
            while (!describe_all && (current_.starts_with('?') || current_.starts_with('<') ||
                                    current_.find(':') != std::string::npos)) {
                auto target = resolved(pop(), false);
                if (target.variable) {
                    if (projected.insert(target.text).second) query.projection.push_back(std::move(target.text));
                } else {
                    if (!target.text.starts_with('<')) lexer_.fail("expected DESCRIBE IRI");
                    query.describe_iris.push_back(std::move(target.text));
                }
            }
            if (!describe_all && query.projection.empty() && query.describe_iris.empty()) {
                lexer_.fail("expected DESCRIBE resource, variable or '*'");
            }
        } else expect("SELECT");
        bool all = false;
        if (query.form == Query::Form::Select) {
            // Full projected-row deduplication is permitted for SELECT REDUCED.
            query.distinct = take("DISTINCT") || take("REDUCED");
            all = take("*");
            while (!all && (current_.starts_with('?') || current_ == "(")) {
                auto name = current_ == "(" ? select_expression(query, depth) : variable();
                if (!projected.insert(name).second) lexer_.fail("duplicate projected variable");
                query.projection.push_back(std::move(name));
            }
            if (!all && query.projection.empty()) lexer_.fail("expected '*' or a projection");
        }
        if (!nested) dataset_clauses(query, "FROM");
        const bool where = take("WHERE");
        if (construct_short && !where) lexer_.fail("expected WHERE after CONSTRUCT dataset");
        auto root = query.form != Query::Form::Describe || where || current_ == "{"
            ? group(depth) : std::make_shared<Query::Group>();
        if (construct_short) {
            query.construct_template = template_patterns(*root, true);
            for (auto& pattern : query.construct_template) {
                for (auto* term : {&pattern.subject, &pattern.object}) {
                    if (term->variable && term->text.starts_with("@blank:"))
                        *term = {false, "_:tbgen_" + term->text.substr(7)};
                }
            }
        }
        if (take("GROUP")) {
            expect("BY");
            do group_key(query, depth); while (!at_end() && !is("HAVING") && !is("ORDER") &&
                                        !is("LIMIT") && !is("OFFSET") && !is("VALUES"));
        }
        const bool group_key_exists = std::any_of(query.group_expressions.begin(), query.group_expressions.end(),
            [](const auto& item) { return detail::group_key_has_witness(item.expression); });
        if (take("HAVING")) {
            do {
                const auto outer = std::exchange(exists_depth_, query.form == Query::Form::Select
                    ? std::optional<std::size_t>(depth + 1) : std::nullopt);
                query.having.push_back(primary(0, &query));
                exists_depth_ = outer;
            } while (!at_end() && !is("ORDER") && !is("LIMIT") && !is("OFFSET") && !is("VALUES"));
        }
        if (take("ORDER")) {
            expect("BY");
            do {
                bool descending = false;
                Query::Expression key;
                const auto outer = std::exchange(exists_depth_, query.form == Query::Form::Select
                    ? std::optional<std::size_t>(depth + 1) : std::nullopt);
                if ((descending = take("DESC")) || take("ASC")) {
                    expect("(");
                    key = expression(0, 0, &query);
                    expect(")");
                } else {
                    key = expression(0, 0, &query);
                }
                exists_depth_ = outer;
                query.order.push_back({std::move(key), descending});
            } while (!at_end() && !is("LIMIT") && !is("OFFSET") && !is("VALUES"));
        }
        bool has_offset = false;
        while (is("LIMIT") || is("OFFSET")) {
            if (take("LIMIT")) {
                if (query.limit) lexer_.fail("duplicate LIMIT");
                query.limit = unsigned_modifier("LIMIT");
            } else {
                pop();
                if (has_offset) lexer_.fail("duplicate OFFSET");
                has_offset = true;
                query.offset = unsigned_modifier("OFFSET");
            }
        }
        if (take("VALUES")) query.trailing_values = inline_data(true);
        if (!at_end()) lexer_.fail("unexpected token " + current_);
        const bool grouped = !query.aggregates.empty() || !query.group_by.empty() || !query.group_expressions.empty();
        const auto has_exists = [](auto&& self, const Expression& expr) -> bool {
            return expr.pattern || std::any_of(expr.args.begin(), expr.args.end(),
                [&](const auto& arg) { return self(self, arg); });
        };
        if ((!grouped || query.form != Query::Form::Select) &&
            std::any_of(query.having.begin(), query.having.end(),
                [&](const auto& item) { return has_exists(has_exists, item); }))
            lexer_.fail("EXISTS in HAVING requires grouped or aggregate SELECT");
        const bool projection_exists = std::any_of(query.select_expressions.begin(), query.select_expressions.end(),
            [&](const auto& item) { return has_exists(has_exists, item.expression); });
        if (projection_exists && ((!grouped && !query.having.empty()) ||
            (grouped && !detail::grouped_projection_exists_scope(query))))
            lexer_.fail("grouped SELECT EXISTS projection requires group keys or preceding SELECT aliases in plain triple/GRAPH witnesses");
        const bool order_exists = std::any_of(query.order.begin(), query.order.end(),
            [&](const auto& item) { return has_exists(has_exists, item.expression); });
        if (order_exists && ((!grouped && !query.having.empty()) ||
            (grouped && !detail::grouped_order_exists_scope(query))))
            lexer_.fail("grouped SELECT EXISTS ordering requires group keys or SELECT aliases in plain triple/GRAPH witnesses");
        const auto group_variable = [&](std::string_view name) {
            if (query.trailing_values) {
                const auto& columns = query.trailing_values->columns;
                if (std::find(columns.begin(), columns.end(), name) != columns.end()) return true;
            }
            return std::find(query.group_by.begin(), query.group_by.end(), name) != query.group_by.end() ||
                   std::any_of(query.group_expressions.begin(), query.group_expressions.end(),
                               [&](const auto& item) { return item.alias == name; });
        };
        if (all) {
            if (grouped) lexer_.fail("grouped SELECT requires explicit projections");
            query.projection = names_;
        }
        if (describe_all) query.projection = names_;
        if (query.form == Query::Form::Construct) {
            for (const auto& pattern : query.construct_template) {
                for (const auto* term : {&pattern.subject, &pattern.predicate, &pattern.object}) {
                    if (term->variable && projected.insert(term->text).second) query.projection.push_back(term->text);
                }
            }
        }
        std::unordered_set<std::string> aliases;
        for (const auto& item : query.select_expressions) {
            if (seen_.contains(item.alias)) lexer_.fail("SELECT alias is already in scope: ?" + item.alias);
            if (grouped) {
                const auto check = [&](auto&& self, const Query::Expression& value) -> void {
                    if (value.op == Op::Term && value.term.variable) {
                        const auto& name = value.term.text;
                        if (!name.starts_with('@') && !group_variable(name) && !aliases.contains(name)) {
                            lexer_.fail("SELECT expression needs a group key or aggregate: ?" + name);
                        }
                    }
                    for (const auto& child : value.args) self(self, child);
                };
                check(check, item.expression);
            }
            aliases.insert(item.alias);
        }
        if (!query.returns_graph()) {
            for (const auto& name : query.projection) {
                const bool alias = aliases.contains(name);
                if (!alias && grouped && !group_variable(name)) {
                    lexer_.fail("projection must be grouped or aggregated: ?" + name);
                }
            }
        }
        const bool projected_in_scope = std::all_of(query.projection.begin(), query.projection.end(),
                                                   [&](const auto& name) { return seen_.contains(name); });
        const bool simple = projected_in_scope && root->filters.empty() && query.order.empty() && !grouped &&
            query.having.empty() && !query.trailing_values && query.select_expressions.empty() &&
            std::all_of(root->steps.begin(), root->steps.end(), [](const auto& step) {
                return step.kind == Query::Step::Kind::Triple && !step.has_path();
            });
        if (simple && !nested) {
            for (auto& step : root->steps) query.patterns.push_back(std::move(step.pattern));
        } else {
            query.group = std::move(root);
        }
        if (group_key_exists && (!query.group || !detail::group_key_exists_scope(query, *query.group)))
            lexer_.fail("GROUP BY EXISTS requires one fresh aliased direct witness of nonempty plain triples/fixed IRI GRAPH");
        return query;
    }

    std::vector<detail::UpdateOperation> updates(detail::UpdateTargets targets) {
        std::vector<detail::UpdateOperation> result;
        std::unordered_set<std::string> data_labels;
        while (!current_.empty()) {
            lexer_.charge_update(sizeof(detail::UpdateOperation), 4);
            prologue();
            if (current_.empty()) break;
            pattern_labels_.clear();
            detail::UpdateOperation op;
            if (take("WITH")) {
                op.read_graph = dataset_iri("WITH");
                if (!is("DELETE") && !is("INSERT")) lexer_.fail("WITH requires DELETE or INSERT templates");
            }
            if (targets == detail::UpdateTargets::Dataset && take("LOAD")) {
                op.action = detail::UpdateOperation::Action::Load;
                op.silent = take("SILENT");
                op.read_graph = dataset_iri("LOAD");
                std::string destination;
                if (take("INTO")) {
                    expect("GRAPH");
                    destination = dataset_iri("LOAD INTO GRAPH");
                }
                op.match_all(destination, Store::Edit::Insert);
            } else if (targets == detail::UpdateTargets::Dataset && take("CREATE")) {
                op.action = detail::UpdateOperation::Action::Create;
                op.silent = take("SILENT");
                expect("GRAPH");
                op.writes.try_emplace(dataset_iri("CREATE GRAPH"));
            } else if (is("CLEAR") || is("DROP")) {
                const bool clear = take("CLEAR");
                if (!clear) expect("DROP");
                op.action = detail::UpdateOperation::Action::Clear;
                op.silent = take("SILENT");
                if (targets == detail::UpdateTargets::Dataset && (is("NAMED") || is("ALL"))) {
                    op.scope = is("NAMED") ? detail::UpdateOperation::Scope::Named : detail::UpdateOperation::Scope::All;
                    pop();
                } else if (!take("DEFAULT")) {
                    if (!clear && targets == detail::UpdateTargets::SingleGraph) lexer_.fail("DROP currently requires DEFAULT");
                    expect("GRAPH");
                    op.read_graph = dataset_iri(clear ? "CLEAR GRAPH" : "DROP GRAPH");
                }
                if (!clear && (op.scope != detail::UpdateOperation::Scope::Graph || !op.read_graph.empty()))
                    op.action = detail::UpdateOperation::Action::Drop;
                op.match_all(op.read_graph, Store::Edit::Delete);
            } else if (targets == detail::UpdateTargets::Dataset && (is("ADD") || is("COPY") || is("MOVE"))) {
                using Action = detail::UpdateOperation::Action;
                if (take("ADD")) op.action = Action::Add;
                else if (take("COPY")) op.action = Action::Copy;
                else { expect("MOVE"); op.action = Action::Move; }
                op.silent = take("SILENT");
                const auto operand = [&]() -> std::string {
                    if (take("DEFAULT")) return {};
                    take("GRAPH");
                    return dataset_iri("graph transfer");
                };
                op.read_graph = operand();
                expect("TO");
                op.match_all(operand(), Store::Edit::Insert);
            } else if (is("INSERT") || is("DELETE")) {
                const bool insert = take("INSERT");
                if (!insert) expect("DELETE");
                if (take("DATA")) {
                    if (!op.read_graph.empty()) lexer_.fail("WITH requires a WHERE clause");
                    op.data_clause = true;
                    parse_update_template(op, targets, false, insert);
                    if (insert) {
                        std::unordered_set<std::string> current_labels;
                        for (const auto& [graph, block] : op.writes) {
                            for (const auto& pattern : block.insert) {
                                for (const auto* term : {&pattern.subject, &pattern.object}) {
                                    if (!term->text.starts_with("_:")) continue;
                                    if (data_labels.contains(term->text))
                                        lexer_.fail("blank label reused across INSERT DATA operations");
                                    current_labels.insert(term->text);
                                }
                            }
                        }
                        data_labels.merge(current_labels);
                    }
                } else if (!insert && take("WHERE")) {
                    if (!op.read_graph.empty()) lexer_.fail("WITH requires DELETE or INSERT templates");
                    reset_variables();
                    saw_graph_ = false;
                    blank_mode_ = BlankMode::Forbid;
                    auto root = group(0);
                    blank_mode_ = BlankMode::Match;
                    collect_update_template(op, targets, true, false, *root);
                    if (targets == detail::UpdateTargets::Dataset) {
                        op.reads_named = saw_graph_;
                        op.where = select_all(std::move(root));
                    } else {
                        op.where.emplace();
                        if (!op.writes.empty()) {
                            const auto& [graph, block] = *op.writes.begin();
                            op.read_graph = graph;
                            op.where->patterns = block.remove;
                        }
                        op.where->projection = names_;
                    }
                } else {
                    parse_update_template(op, targets, true, insert);
                    if (!insert && take("INSERT")) parse_update_template(op, targets, true, true);
                    op.where = update_where(targets, op.reads_named);
                }
            } else {
                lexer_.fail("expected INSERT, DELETE, CLEAR or DROP DEFAULT");
            }
            if (op.writes.empty()) op.writes.emplace(op.read_graph, detail::UpdateTemplate{});
            if (targets == detail::UpdateTargets::SingleGraph && op.where && !op.where->has_dataset_clause() &&
                op.writes.begin()->first != op.read_graph && (op.where->group || !op.where->patterns.empty()))
                lexer_.fail("WHERE reads a different graph than the write target; specify USING");
            result.push_back(std::move(op));
            if (current_.empty()) break;
            expect(";");
        }
        return result;
    }

private:
    void group_key(Query& query, std::size_t depth) {
        if (current_.starts_with('?')) {
            query.group_by.push_back(variable());
            return;
        }
        const bool parenthesized = take("(");
        const auto outer = std::exchange(exists_depth_, parenthesized && query.form == Query::Form::Select
            ? std::optional<std::size_t>(depth + 1) : std::nullopt);
        auto key = parenthesized ? expression() : primary(0, nullptr);
        exists_depth_ = outer;
        if (parenthesized && take("AS")) {
            auto alias = variable();
            if (seen_.contains(alias)) lexer_.fail("GROUP BY alias is already in scope: ?" + alias);
            note(alias);
            query.group_expressions.push_back({std::move(key), std::move(alias)});
        } else if (parenthesized && key.op == Op::Term && key.term.variable) {
            query.group_by.push_back(std::move(key.term.text));
        } else {
            if (!parenthesized && key.op == Op::Term) lexer_.fail("expected a GROUP BY variable or expression");
            query.group_expressions.push_back({std::move(key), {}});
        }
        if (parenthesized) expect(")");
    }

    std::uint64_t unsigned_modifier(std::string_view name) {
        const auto value = pop();
        std::uint64_t number = 0;
        const auto* end = value.data() + value.size();
        const auto result = std::from_chars(value.data(), end, number);
        if (result.ec != std::errc{} || result.ptr != end) lexer_.fail("expected unsigned " + std::string(name));
        return number;
    }

    void prologue() {
        while (is("BASE") || is("PREFIX")) {
            if (take("BASE")) {
                const auto iri = iri_token(pop());
                const auto value = std::string_view(iri).substr(1, iri.size() - 2);
                if (detail::iri_scheme(value).empty()) lexer_.fail("BASE requires an absolute IRI or a preceding BASE");
                base_ = value;
                continue;
            }
            expect("PREFIX");
            const auto name = pop();
            const auto iri = iri_token(pop());
            if (name.empty() || name.back() != ':' || name.find(':') != name.size() - 1 ||
                iri.size() < 2 || iri.front() != '<' || iri.back() != '>') {
                lexer_.fail("expected PREFIX name: <iri>");
            }
            if (!detail::valid_name(std::string_view(name).substr(0, name.size() - 1), detail::NameKind::Prefix))
                lexer_.fail("invalid prefix name");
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
                return step.kind == Query::Step::Kind::Triple && !step.has_path();
            })) {
            for (const auto& step : root->steps) query.patterns.push_back(step.pattern);
        } else {
            query.group = std::move(root);
        }
        return query;
    }

    std::string dataset_iri(std::string_view keyword) {
        auto graph = resolved(pop(), false);
        if (graph.variable || !graph.text.starts_with('<') || !graph.text.ends_with('>')) {
            lexer_.fail("expected graph IRI after " + std::string(keyword));
        }
        return std::move(graph.text);
    }

    void dataset_clauses(Query& query, std::string_view keyword) {
        while (take(keyword)) {
            const bool named = take("NAMED");
            auto graph = dataset_iri(keyword);
            auto& sources = named ? query.from_named : query.from_graphs;
            if (std::find(sources.begin(), sources.end(), graph) == sources.end()) {
                sources.push_back(std::move(graph));
            }
        }
    }

    Query update_where(detail::UpdateTargets targets, bool& reads_named) {
        Query dataset;
        dataset_clauses(dataset, "USING");
        expect("WHERE");
        reset_variables();
        saw_graph_ = false;
        default_update_graph_ = targets == detail::UpdateTargets::SingleGraph && !dataset.has_dataset_clause();
        auto root = group(0);
        reads_named = saw_graph_ && !dataset.has_dataset_clause();
        default_update_graph_ = false;
        auto query = select_all(std::move(root));
        query.from_graphs = std::move(dataset.from_graphs);
        query.from_named = std::move(dataset.from_named);
        return query;
    }

    void validate_template_triple(const Query::Step& step, bool variables) {
        if (step.kind != Query::Step::Kind::Triple || step.has_path()) {
            lexer_.fail("templates require triples without GRAPH or property paths");
        }
        for (const auto* item : {&step.pattern.subject, &step.pattern.predicate, &step.pattern.object}) {
            if (!variables && item->variable) lexer_.fail("DATA blocks require ground triple terms");
        }
        const auto valid = [](const Query::Term& term, bool blank, bool literal) {
            return term.variable || term.text.starts_with('<') ||
                   (blank && term.text.starts_with("_:")) || (literal && term.text.starts_with('"'));
        };
        if (!valid(step.pattern.subject, true, false) || !valid(step.pattern.predicate, false, false) ||
            !valid(step.pattern.object, true, true)) lexer_.fail("invalid RDF term in triple template");
    }

    std::vector<Query::Pattern> template_patterns(const Query::Group& root, bool variables) {
        if (!root.filters.empty()) lexer_.fail("FILTER is not allowed in a triple template");
        std::vector<Query::Pattern> patterns;
        for (const auto& step : root.steps) {
            validate_template_triple(step, variables);
            patterns.push_back(step.pattern);
        }
        return patterns;
    }

    void visit_update_template(const Query::Group& root, bool variables, bool variable_graphs, std::string_view fallback,
                               const auto& select_target, const auto& append) {
        if (!root.filters.empty()) lexer_.fail("FILTER is not allowed in a triple template");
        const auto visit = [&](const Query::Step& step) {
            validate_template_triple(step, variables);
            append(step.pattern);
        };
        for (const auto& step : root.steps) {
            if (step.kind != Query::Step::Kind::Graph) {
                select_target(fallback);
                visit(step);
                continue;
            }
            if (step.graph.variable && !variable_graphs) lexer_.fail("write GRAPH requires a fixed IRI");
            if (!step.group->filters.empty()) lexer_.fail("FILTER is not allowed in a triple template");
            if (step.graph.variable) select_target("?" + step.graph.text);
            else select_target(step.graph.text);
            for (const auto& triple : step.group->steps) visit(triple);
        }
    }

    void parse_update_template(detail::UpdateOperation& op, detail::UpdateTargets mode, bool variables, bool insert) {
        blank_mode_ = insert ? BlankMode::Template : BlankMode::Forbid;
        const auto root = group(0);
        blank_mode_ = BlankMode::Match;
        collect_update_template(op, mode, variables, insert, *root);
    }

    void collect_update_template(detail::UpdateOperation& op, detail::UpdateTargets mode, bool variables,
                                 bool insert, const Query::Group& root) {
        detail::UpdateTemplate* selected = nullptr;
        visit_update_template(root, variables, variables && mode == detail::UpdateTargets::Dataset, op.read_graph, [&](std::string_view graph) {
            auto found = op.writes.find(graph);
            if (found == op.writes.end()) {
                if (!op.writes.empty() && mode == detail::UpdateTargets::SingleGraph)
                    lexer_.fail("update templates must write to one graph");
                lexer_.charge_update(sizeof(detail::UpdateTemplate) + graph.size(), 2);
                found = op.writes.try_emplace(std::string(graph)).first;
            }
            selected = &found->second;
        }, [&](const Query::Pattern& pattern) {
            (insert ? selected->insert : selected->remove).push_back(pattern);
        });
    }

    std::vector<Query::Pattern> parse_template(bool variables, bool blank) {
        blank_mode_ = blank ? BlankMode::Template : BlankMode::Forbid;
        auto root = group(0);
        blank_mode_ = BlankMode::Match;
        return template_patterns(*root, variables);
    }

    using Expression = Query::Expression;
    using Op = Expression::Op;
    using Path = Query::Step::PathExpression;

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

    std::string iri_token(std::string iri) {
        if (iri.size() < 2 || !iri.starts_with('<') || !iri.ends_with('>')) lexer_.fail("expected IRI in angle brackets");
        if (auto canonical = detail::canonical_term(iri)) iri = std::move(*canonical);
        const auto reference = std::string_view(iri).substr(1, iri.size() - 2);
        if (!base_.empty() && detail::iri_scheme(reference).empty()) {
            lexer_.charge_update(base_.size(), 32);
            return '<' + detail::resolve_relative_iri(base_, reference) + '>';
        }
        return iri;
    }

    std::string expand(std::string name) {
        if (name.starts_with('<')) return iri_token(std::move(name));
        const auto separator = name.find(':');
        if (separator == std::string::npos) lexer_.fail("expected a prefixed IRI");
        const auto found = prefixes_.find(name.substr(0, separator));
        if (found == prefixes_.end()) lexer_.fail("undefined prefix in " + name);
        lexer_.charge_update(found->second.size(), 32);
        auto local = detail::local_name(std::string_view(name).substr(separator + 1));
        if (!local) lexer_.fail("invalid local part in prefixed name");
        return '<' + found->second + *local + '>';
    }

    Query::Term resolved(std::string token, bool literal, bool predicate = false) {
        if (token == "(" || token == ")" || token == "," || token == ";" || token == "=" ||
            token == "!" || token == "<" || token == ">" || token == "+" || token == "-" || token == "/" || token == "^") {
            lexer_.fail("expected a term");
        }
        auto result = term(lexer_, std::move(token), true, literal);
        auto& value = result.text;
        if (result.variable) return result;
        if (value.starts_with('<')) {
            value = iri_token(std::move(value));
            return result;
        }
        if (value.starts_with("_:")) {
            if (blank_mode_ != BlankMode::Template || predicate || !detail::valid_name(std::string_view(value).substr(2), detail::NameKind::Blank)) lexer_.fail("blank node not allowed here");
            // Reserve generated template labels while keeping explicit labels injective.
            if (value.starts_with("_:tbgen_")) value.insert(8, "user_");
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
        if (auto normalized = detail::canonical_term(value)) value = std::move(*normalized);
        return result;
    }

    void note(std::string_view name) {
        if (seen_.emplace(name).second) names_.emplace_back(name);
    }

    void count_path_node(unsigned& nodes) {
        if (++nodes > 256) lexer_.fail("property path operator limit exceeded");
    }

    std::string path_iri() {
        auto predicate = resolved(pop(), false, true);
        if (predicate.variable || !predicate.text.starts_with('<')) lexer_.fail("expected path predicate IRI");
        return std::move(predicate.text);
    }

    Path path_element(unsigned depth, unsigned& nodes) {
        const bool inverse = take("^");
        Path atom(Path::Kind::Predicate);
        if (take("(")) {
            atom = path_list(Path::Kind::Alternative, depth + 1, nodes);
            expect(")");
        } else if (take("!")) {
            atom.kind = Path::Kind::Negated;
            count_path_node(nodes);
            const bool grouped = take("(");
            if (!grouped || !take(")")) {
                do {
                    const bool reverse = take("^");
                    count_path_node(nodes);
                    atom.excluded.push_back({path_iri(), reverse});
                } while (grouped && take("|"));
                if (grouped) expect(")");
            }
        } else {
            count_path_node(nodes);
            atom.predicate = path_iri();
        }
        if (current_ == "*" || current_ == "+" || current_ == "?") {
            const auto modifier = pop();
            Path repeated(modifier == "*" ? Path::Kind::Star :
                          modifier == "+" ? Path::Kind::Plus : Path::Kind::Optional);
            count_path_node(nodes);
            repeated.children.push_back(std::move(atom));
            atom = std::move(repeated);
        }
        if (!inverse) return atom;
        Path reversed(Path::Kind::Inverse);
        count_path_node(nodes);
        reversed.children.push_back(std::move(atom));
        return reversed;
    }

    Path path_list(Path::Kind kind, unsigned depth, unsigned& nodes) {
        if (depth >= 128) lexer_.fail("property path nesting limit exceeded");
        const bool alternative = kind == Path::Kind::Alternative;
        const auto element = [&] {
            return alternative ? path_list(Path::Kind::Sequence, depth, nodes) : path_element(depth, nodes);
        };
        auto first = element();
        const auto delimiter = alternative ? "|" : "/";
        if (!take(delimiter)) return first;
        Path list(kind);
        count_path_node(nodes);
        list.children.push_back(std::move(first));
        do list.children.push_back(element()); while (take(delimiter));
        return list;
    }

    std::shared_ptr<const Query::Step::InlineData> inline_data(bool visible) {
        auto table = std::make_shared<Query::Step::InlineData>();
        const bool tuples = take("(");
        std::unordered_set<std::string> columns;
        const auto read_column = [&] {
            auto name = variable();
            if (!columns.insert(name).second) lexer_.fail("duplicate VALUES column");
            if (visible) note(name);
            table->columns.push_back(std::move(name));
        };
        if (tuples) {
            while (!take(")")) read_column();
        } else {
            read_column();
        }
        expect("{");
        while (!take("}")) {
            if (tuples) expect("(");
            auto& row = table->rows.emplace_back();
            row.reserve(table->columns.size());
            for (std::size_t i = 0; i < table->columns.size(); ++i) {
                if (take("UNDEF")) {
                    row.emplace_back();
                } else {
                    auto value = resolved(pop(), true);
                    if (value.variable || value.text.starts_with("_:")) lexer_.fail("expected a VALUES term or UNDEF");
                    row.emplace_back(std::move(value.text));
                }
            }
            if (tuples) expect(")");
        }
        return table;
    }

    bool group_clause() {
        return current_ == "{" || is("OPTIONAL") || is("FILTER") ||
               is("GRAPH") || is("MINUS") || is("VALUES") || is("BIND");
    }

    using Scope = std::unordered_set<std::string>;

    Query::Term new_blank(Query::Group& group) {
        if (blank_mode_ == BlankMode::Forbid) lexer_.fail("blank node not allowed in a DELETE template");
        const auto id = std::to_string(++blank_serial_);
        const bool match = blank_mode_ == BlankMode::Match;
        Query::Term term{match, match ? "@blank:" + id : "_:tbgen_" + id};
        group.has_anonymous |= match;
        return term;
    }

    Query::Term pattern_node(Query::Group& group, Scope& scope, bool visible, std::size_t depth) {
        if (blank_mode_ == BlankMode::Match && current_.starts_with("_:")) {
            const auto label = pop();
            if (!detail::valid_name(std::string_view(label).substr(2), detail::NameKind::Blank))
                lexer_.fail("invalid blank node label");
            auto [where, fresh] = pattern_labels_.try_emplace(label, active_bgp_, blank_serial_ + 1);
            if (fresh) ++blank_serial_;
            if (where->second.first != active_bgp_) lexer_.fail("blank node label reused in another basic graph pattern");
            group.has_anonymous = true;
            return {true, "@blank:" + std::to_string(where->second.second)};
        }
        if (depth >= 128) lexer_.fail("triple node nesting limit exceeded");
        if (take("(")) {
            const Query::Term nil{false, "<http://www.w3.org/1999/02/22-rdf-syntax-ns#nil>"};
            if (take(")")) return nil;
            auto head = new_blank(group), cell = head;
            for (;;) {
                Query::Step first;
                first.pattern = {cell, {false, "<http://www.w3.org/1999/02/22-rdf-syntax-ns#first>"},
                                 pattern_node(group, scope, visible, depth + 1)};
                group.steps.push_back(std::move(first));
                const bool last = take(")");
                auto next = last ? nil : new_blank(group);
                Query::Step rest;
                rest.pattern = {cell, {false, "<http://www.w3.org/1999/02/22-rdf-syntax-ns#rest>"}, next};
                group.steps.push_back(std::move(rest));
                lexer_.charge_update(2 * sizeof(Query::Step), 4);
                if (last) return head;
                cell = std::move(next);
            }
        }
        if (!take("[")) {
            auto term = resolved(pop(), true);
            if (term.variable) {
                scope.insert(term.text);
                if (visible) note(term.text);
            }
            return term;
        }
        auto term = new_blank(group);
        if (!take("]")) {
            property_list(group, term, scope, visible, depth + 1);
            expect("]");
        }
        return term;
    }

    void property_list(Query::Group& group, const Query::Term& subject, Scope& scope, bool visible,
                       std::size_t depth) {
        for (;;) {
            Query::Step step;
            step.pattern.subject = subject;
            if (current_.starts_with('?') && current_ != "?") {
                step.pattern.predicate = resolved(pop(), false, true);
                scope.insert(step.pattern.predicate.text);
                if (visible) note(step.pattern.predicate.text);
            } else {
                const bool parenthesized = current_ == "(";
                unsigned nodes = 0;
                auto path = path_list(Path::Kind::Alternative, 0, nodes);
                if (path.kind == Path::Kind::Predicate && !parenthesized) {
                    step.pattern.predicate = {false, std::move(path.predicate)};
                } else {
                    step.path_expression = std::make_shared<Path>(std::move(path));
                }
            }
            if (!step.has_path() && subject.text.starts_with('"')) lexer_.fail("literal triple subject");
            do {
                step.pattern.object = pattern_node(group, scope, visible, depth);
                // Shorthand may copy the same long subject and predicate many times.
                lexer_.charge_update(sizeof(Query::Step), 4);
                lexer_.charge_update(step.pattern.subject.text.size(), 8);
                lexer_.charge_update(step.pattern.predicate.text.size(), 8);
                group.steps.push_back(step);
            } while (take(","));
            if (!take(";")) break;
            while (take(";")) {}
            if (current_ == "." || current_ == "}" || current_ == "]" || group_clause()) break;
        }
    }

    std::shared_ptr<Query::Group> group(std::size_t depth, bool visible = true, Scope* enclosing = nullptr) {
        if (depth >= 128) lexer_.fail("graph pattern nesting limit exceeded");
        lexer_.charge_update(sizeof(Query::Group) + sizeof(Query::Step), 4);
        expect("{");
        auto result = std::make_shared<Query::Group>();
        Scope scope;
        const auto declare = [&](const Query::Term& term) {
            if (!term.variable) return;
            scope.insert(term.text);
            if (visible) note(term.text);
        };
        if (is("SELECT")) {
            auto outer_names = std::exchange(names_, {});
            auto outer_seen = std::exchange(seen_, {});
            const auto outer_exists = std::exchange(exists_depth_, std::nullopt);
            Query::Step step;
            step.kind = Query::Step::Kind::Subquery;
            step.subquery = std::make_shared<Query>(query_body(depth + 1));
            expect("}");
            names_ = std::move(outer_names);
            seen_ = std::move(outer_seen);
            exists_depth_ = outer_exists;
            for (const auto& column : step.subquery->projection) {
                if (enclosing) enclosing->insert(column);
                if (visible) note(column);
            }
            result->steps.push_back(std::move(step));
            return result;
        }
        auto bgp = ++bgp_serial_;
        while (!take("}")) {
            if (group_clause() && !is("FILTER")) bgp = ++bgp_serial_;
            active_bgp_ = bgp;
            Query::Step step;
            if (take("FILTER")) {
                const auto outer = std::exchange(exists_depth_, depth + 1);
                result->filters.push_back(expression());
                exists_depth_ = outer;
            } else if (take("OPTIONAL")) {
                step.kind = Query::Step::Kind::Optional;
                step.group = group(depth + 1, visible, &scope);
                result->steps.push_back(std::move(step));
            } else if (take("MINUS")) {
                step.kind = Query::Step::Kind::Minus;
                step.group = group(depth + 1, false);
                result->steps.push_back(std::move(step));
            } else if (take("VALUES")) {
                step.kind = Query::Step::Kind::Values;
                step.values = inline_data(visible);
                scope.insert(step.values->columns.begin(), step.values->columns.end());
                result->steps.push_back(std::move(step));
            } else if (take("BIND")) {
                step.kind = Query::Step::Kind::Bind;
                expect("(");
                const auto outer = std::exchange(exists_depth_, depth + 1);
                step.assignment = expression();
                exists_depth_ = outer;
                expect("AS");
                step.target = variable();
                expect(")");
                if (!scope.insert(step.target).second) lexer_.fail("BIND target is already in scope: ?" + step.target);
                if (visible) note(step.target);
                result->steps.push_back(std::move(step));
            } else if (take("GRAPH")) {
                saw_graph_ = true;
                if (default_update_graph_) lexer_.fail("update WHERE supports only the default graph");
                step.kind = Query::Step::Kind::Graph;
                step.graph = resolved(pop(), false);
                if (!step.graph.variable && !step.graph.text.starts_with('<')) lexer_.fail("expected graph IRI");
                declare(step.graph);
                step.group = group(depth + 1, visible, &scope);
                result->steps.push_back(std::move(step));
            } else if (current_ == "{") {
                auto first = group(depth + 1, visible, &scope);
                if (take("UNION")) {
                    step.kind = Query::Step::Kind::Union;
                    step.branches.push_back(std::move(first));
                    do step.branches.push_back(group(depth + 1, visible, &scope)); while (take("UNION"));
                } else {
                    step.kind = Query::Step::Kind::Group;
                    step.group = std::move(first);
                }
                result->steps.push_back(std::move(step));
            } else {
                const auto before = result->steps.size();
                auto subject = pattern_node(*result, scope, visible, depth);
                // A nonempty property list is already a complete triples block.
                if (before == result->steps.size() || (current_ != "." && current_ != "}" && !group_clause()))
                    property_list(*result, subject, scope, visible, depth);
                if (current_ != "." && current_ != "}" && !group_clause()) lexer_.fail("expected '.' or group clause");
            }
            take(".");
        }
        if (enclosing) enclosing->merge(scope);
        return result;
    }

    Expression expression(unsigned min = 0, unsigned depth = 0, Query* aggregate_query = nullptr) {
        if (depth >= 128) lexer_.fail("expression nesting limit exceeded");
        Expression left = primary(depth, aggregate_query);
        unsigned operators = 0;
        for (;;) {
            Op op;
            unsigned precedence;
            const bool signed_number = current_.size() > 1 && (current_.front() == '+' || current_.front() == '-') &&
                                       (current_[1] == '.' || std::isdigit(static_cast<unsigned char>(current_[1])));
            if (current_ == "||") { op = Op::Or; precedence = 1; }
            else if (current_ == "&&") { op = Op::And; precedence = 2; }
            else if (current_ == "+" || current_ == "-" || signed_number) {
                op = current_.front() == '+' ? Op::Add : Op::Subtract;
                precedence = 4;
            } else if (current_ == "*" || current_ == "/") {
                op = current_ == "*" ? Op::Multiply : Op::Divide;
                precedence = 5;
            }
            else {
                precedence = 3;
                if (current_ == "=") op = Op::Equal;
                else if (current_ == "!=") op = Op::NotEqual;
                else if (current_ == "<") op = Op::Less;
                else if (current_ == "<=") op = Op::LessEqual;
                else if (current_ == ">") op = Op::Greater;
                else if (current_ == ">=") op = Op::GreaterEqual;
                else if (is("IN")) op = Op::In;
                else if (is("NOT")) op = Op::NotIn;
                else break;
            }
            if (precedence < min) break;
            if (++operators > 128) lexer_.fail("expression operator limit exceeded");
            // SPARQL also allows a signed numeric token as an additive operator
            // followed by its unsigned value, as in ?x-2 or 1+2*3.
            if (signed_number) current_.erase(0, 1);
            else pop();
            if (op == Op::In || op == Op::NotIn) {
                if (op == Op::NotIn) expect("IN");
                expect("(");
                Expression list{op, {}, {std::move(left)}};
                if (!take(")")) {
                    do list.args.push_back(expression(0, depth + 1, aggregate_query)); while (take(","));
                    expect(")");
                }
                left = std::move(list);
            } else {
                left = {op, {}, {std::move(left), expression(precedence + 1, depth + 1, aggregate_query)}};
            }
        }
        return left;
    }

    Expression primary(unsigned depth, Query* aggregate_query) {
        if (is("EXISTS") || is("NOT")) {
            if (!exists_depth_) lexer_.fail("EXISTS is currently supported in FILTER, BIND and documented SELECT projection, GROUP BY, HAVING, ordering and conditional aggregate profiles");
            const auto op = take("NOT") ? Op::NotExists : Op::Exists;
            expect("EXISTS");
            const auto graph_depth = std::exchange(exists_depth_, std::nullopt);
            auto pattern = group(*graph_depth, false);
            exists_depth_ = graph_depth;
            return {op, {}, {}, std::move(pattern)};
        }
        if (take("(")) {
            auto inner = expression(0, depth + 1, aggregate_query);
            expect(")");
            return inner;
        }
        if (current_ == "!" || current_ == "+" || current_ == "-") {
            const auto name = pop();
            const auto op = name == "!" ? Op::Not : name == "+" ? Op::Positive : Op::Negative;
            return {op, {}, {expression(6, depth + 1, aggregate_query)}};
        }
        const auto name = pop();
        if (current_ != "(" || name.starts_with('?')) {
            return {Op::Term, resolved(name, true), {}};
        }
        if (aggregate_query) {
            if (const auto kind = aggregate_kind(name)) {
                auto result = aggregate_call(*kind);
                result.hidden = true;
                result.alias = "@aggregate:" + std::to_string(aggregate_query->aggregates.size());
                auto alias = result.alias;
                aggregate_query->aggregates.push_back(std::move(result));
                return {Op::Term, {true, std::move(alias)}, {}};
            }
        }
        struct Function { std::string_view name; Op op; unsigned arity; };
        const Function functions[]{
            {"BOUND", Op::Bound, 1}, {"ISIRI", Op::IsIri, 1}, {"ISURI", Op::IsIri, 1}, {"ISBLANK", Op::IsBlank, 1},
            {"ISLITERAL", Op::IsLiteral, 1}, {"ISNUMERIC", Op::IsNumeric, 1}, {"SAMETERM", Op::SameTerm, 2},
            {"LANG", Op::Lang, 1}, {"DATATYPE", Op::Datatype, 1}, {"STR", Op::Str, 1}, {"LANGMATCHES", Op::LangMatches, 2},
            {"IF", Op::If, 3}, {"COALESCE", Op::Coalesce, 0}, {"CONCAT", Op::Concat, 0},
            {"REGEX", Op::Regex, 0}, {"REPLACE", Op::Replace, 0},
            {"NOW", Op::Now, 0}, {"RAND", Op::Rand, 0}, {"BNODE", Op::BNode, 0},
            {"UUID", Op::Uuid, 0}, {"STRUUID", Op::StrUuid, 0},
            {"YEAR", Op::DatePart, 1}, {"MONTH", Op::DatePart, 1}, {"DAY", Op::DatePart, 1},
            {"HOURS", Op::DatePart, 1}, {"MINUTES", Op::DatePart, 1}, {"SECONDS", Op::DatePart, 1},
            {"TIMEZONE", Op::DatePart, 1}, {"TZ", Op::DatePart, 1}, {"IRI", Op::Iri, 1}, {"URI", Op::Iri, 1},
            {"MD5", Op::Digest, 1}, {"SHA1", Op::Digest, 1}, {"SHA256", Op::Digest, 1},
            {"SHA384", Op::Digest, 1}, {"SHA512", Op::Digest, 1}, {"STRDT", Op::StrDt, 2}, {"STRLANG", Op::StrLang, 2}, {"SUBSTR", Op::Substr, 0},
            {"ENCODE_FOR_URI", Op::EncodeForUri, 1}, {"ABS", Op::Abs, 1}, {"CEIL", Op::Ceil, 1},
            {"FLOOR", Op::Floor, 1}, {"ROUND", Op::Round, 1}, {"LCASE", Op::LCase, 1}, {"UCASE", Op::UCase, 1},
            {"STRLEN", Op::StrLen, 1}, {"STRSTARTS", Op::StrStarts, 2}, {"STRENDS", Op::StrEnds, 2},
            {"CONTAINS", Op::Contains, 2}, {"STRBEFORE", Op::StrBefore, 2}, {"STRAFTER", Op::StrAfter, 2}
        };
        for (const auto& [key, op, arity] : functions) {
            if (!keyword(name, key)) continue;
            expect("(");
            Expression result{op, {}, {}};
            if (op == Op::Digest || op == Op::DatePart) result.term.text = key;
            if (op == Op::Iri) result.term.text = base_;
            if (!take(")")) {
                do result.args.push_back(expression(0, depth + 1, aggregate_query)); while (take(","));
                expect(")");
            }
            if (arity && result.args.size() != arity) lexer_.fail(name + " requires " + std::to_string(arity) + " arguments");
            if ((op == Op::Now || op == Op::Rand || op == Op::Uuid || op == Op::StrUuid) && !result.args.empty())
                lexer_.fail(name + " takes no arguments");
            if (op == Op::BNode && result.args.size() > 1) lexer_.fail("BNODE takes zero or one argument");
            if ((op == Op::Substr || op == Op::Regex) && (result.args.size() < 2 || result.args.size() > 3))
                lexer_.fail(name + " requires two or three arguments");
            if (op == Op::Replace && (result.args.size() < 3 || result.args.size() > 4))
                lexer_.fail("REPLACE requires three or four arguments");
            if (op == Op::Bound && (result.args.front().op != Op::Term || !result.args.front().term.variable)) {
                lexer_.fail("BOUND requires a variable");
            }
            return result;
        }
        if (name.starts_with('<') || name.find(':') != std::string::npos) {
            Expression call{Op::Extension, resolved(name, false), {}};
            expect("(");
            if (!take(")")) {
                do call.args.push_back(expression(0, depth + 1, aggregate_query)); while (take(","));
                expect(")");
            }
            return call;
        }
        lexer_.fail("unsupported expression function " + name);
    }

    static std::optional<Query::Aggregate::Kind> aggregate_kind(std::string_view name) {
        using Kind = Query::Aggregate::Kind;
        const std::pair<std::string_view, Kind> functions[]{
            {"COUNT", Kind::Count}, {"SUM", Kind::Sum}, {"AVG", Kind::Avg}, {"MIN", Kind::Min},
            {"MAX", Kind::Max}, {"SAMPLE", Kind::Sample}, {"GROUP_CONCAT", Kind::GroupConcat}
        };
        for (const auto& [key, kind] : functions) {
            if (keyword(name, key)) return kind;
        }
        return std::nullopt;
    }

    Query::Aggregate aggregate_call(Query::Aggregate::Kind kind) {
        using Kind = Query::Aggregate::Kind;
        Query::Aggregate aggregate{};
        aggregate.kind = kind;
        expect("(");
        aggregate.distinct = take("DISTINCT");
        aggregate.star = take("*");
        if (aggregate.star && kind != Kind::Count) lexer_.fail("only COUNT accepts '*'");
        if (!aggregate.star) {
            // Only SELECT-level expression contexts set exists_depth_ here.
            // Keep the graph-pattern parser disabled for other aggregates,
            // then validate the complete narrow IF witness argument shape.
            const bool witness_candidate = !aggregate.distinct &&
                (kind == Kind::Count || kind == Kind::Sum);
            const auto outer = std::exchange(exists_depth_, witness_candidate ? exists_depth_ : std::nullopt);
            aggregate.expression = expression();
            exists_depth_ = outer;
            if (detail::aggregate_expression_has_pattern(aggregate.expression) &&
                !detail::conditional_exists_aggregate(aggregate))
                lexer_.fail("EXISTS aggregate argument requires non-DISTINCT COUNT/SUM IF(EXISTS or NOT EXISTS, term, term) with plain triple/GRAPH witness");
        }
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
        return aggregate;
    }

    std::string select_expression(Query& query, std::size_t depth) {
        expect("(");
        const auto outer = std::exchange(exists_depth_, depth + 1);
        auto result = expression(0, 0, &query);
        exists_depth_ = outer;
        expect("AS");
        auto alias = variable();
        expect(")");
        query.select_expressions.push_back({std::move(result), alias});
        return alias;
    }

    enum class BlankMode { Match, Template, Forbid };
    BlankMode blank_mode_ = BlankMode::Match;
    std::size_t blank_serial_ = 0;
    std::size_t bgp_serial_ = 0, active_bgp_ = 0;
    std::unordered_map<std::string, std::pair<std::size_t, std::size_t>> pattern_labels_;
    bool default_update_graph_ = false;
    bool saw_graph_ = false;
    std::optional<std::size_t> exists_depth_;
    Lexer lexer_;
    std::string current_;
    std::string base_;
    std::unordered_map<std::string, std::string> prefixes_;
    std::unordered_set<std::string> seen_;
    std::vector<std::string> names_;
};

}  // namespace

Query parse_query(std::istream& input) { return QueryParser(input).parse(); }

std::vector<detail::UpdateOperation> detail::parse_updates(std::istream& input, UpdateTargets targets, std::size_t workspace) {
    return QueryParser(input, workspace).updates(targets);
}

}  // namespace triplebit
