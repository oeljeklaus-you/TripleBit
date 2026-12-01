#include "syntax.hpp"
#include "query/blank_scope.hpp"
#include "triple_template.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <map>
#include <limits>
#include <memory>
#include <random>
#include <sstream>
#include <stdexcept>
#include <streambuf>

namespace triplebit {
namespace {

class TemporaryTriples final : public std::streambuf {
public:
    TemporaryTriples() : file_(std::tmpfile(), &std::fclose) {
        if (!file_ || std::setvbuf(file_.get(), write_buffer_.data(), _IOFBF, write_buffer_.size()) != 0) {
            throw std::runtime_error("cannot create SPARQL Update staging file");
        }
    }

    bool empty() const { return empty_; }

    void rewind() {
        if (std::fflush(file_.get()) != 0 || std::fseek(file_.get(), 0, SEEK_SET) != 0) {
            throw std::runtime_error("cannot rewind SPARQL Update staging file");
        }
    }

private:
    std::streamsize xsputn(const char* data, std::streamsize size) override {
        const auto written = std::fwrite(data, 1, static_cast<std::size_t>(size), file_.get());
        if (written) empty_ = false;
        return static_cast<std::streamsize>(written);
    }

    int_type overflow(int_type ch) override {
        if (traits_type::eq_int_type(ch, traits_type::eof())) return traits_type::not_eof(ch);
        const char byte = traits_type::to_char_type(ch);
        return xsputn(&byte, 1) == 1 ? ch : traits_type::eof();
    }

    int_type underflow() override {
        if (gptr() != egptr()) return traits_type::to_int_type(*gptr());
        const auto size = std::fread(read_buffer_.data(), 1, read_buffer_.size(), file_.get());
        if (std::ferror(file_.get())) throw std::runtime_error("cannot read SPARQL Update staging file");
        if (size == 0) return traits_type::eof();
        setg(read_buffer_.data(), read_buffer_.data(), read_buffer_.data() + size);
        return traits_type::to_int_type(*gptr());
    }

    std::array<char, 4096> write_buffer_, read_buffer_;
    std::unique_ptr<std::FILE, decltype(&std::fclose)> file_;
    bool empty_ = true;
};

class StagedTriples {
public:
    explicit StagedTriples(bool disk) {
        if (disk) {
            file_ = std::make_unique<TemporaryTriples>();
            file_output_.rdbuf(file_.get());
        }
    }

    std::ostream& output() { return file_ ? file_output_ : memory_; }

    std::uint64_t apply(const detail::UpdateApply& write, const std::string& graph, Store::Edit edit) {
        if (file_) {
            if (file_->empty()) return 0;
            file_->rewind();
            std::istream triples(&*file_);
            return write(graph, triples, edit);
        }
        if (memory_.tellp() == 0) return 0;
        std::istringstream triples(std::move(memory_).str());
        return write(graph, triples, edit);
    }

private:
    std::unique_ptr<TemporaryTriples> file_;
    std::ostream file_output_{nullptr};
    std::ostringstream memory_;
};

// A USING query can return the write graph through its default and named
// views. Only bindings originating there address an existing local blank.
class UpdateBlankOrigins {
public:
    UpdateBlankOrigins(const detail::UpdateOperation& op, std::string_view graph, detail::UpdateTargets targets,
                      std::span<const std::string_view> active_named)
        : dataset_(op.where && (op.action == detail::UpdateOperation::Action::Load || op.read_graph != graph || op.where->has_dataset_clause() || !active_named.empty())) {
        if (!dataset_ || targets != detail::UpdateTargets::Dataset || op.action == detail::UpdateOperation::Action::Load) return;
        if (!op.where->has_dataset_clause()) {
            if (op.read_graph == graph) local_.emplace_back(detail::default_blank_scope);
            for (std::size_t i = 0; i < active_named.size(); ++i) {
                if (active_named[i] == graph) local_.push_back(detail::named_blank_scope(i));
            }
            return;
        }
        const auto& query = *op.where;
        for (std::size_t i = 0; i < query.from_graphs.size(); ++i) {
            if (query.from_graphs[i] != graph) continue;
            std::string prefix(query.from_named.empty() ? std::string_view{} : detail::default_blank_scope);
            if (query.from_graphs.size() > 1) prefix += detail::merged_blank_scope(i);
            local_.push_back(std::move(prefix));
        }
        for (std::size_t i = 0; i < query.from_named.size(); ++i) {
            if (query.from_named[i] == graph) local_.push_back(detail::named_blank_scope(i));
        }
    }

    bool has_foreign_bindings() const { return dataset_; }

    std::optional<std::string_view> local_label(std::string_view term) const {
        const auto label = term.substr(2);
        if (!dataset_) return label;
        for (const auto& prefix : local_) {
            if (label.starts_with(prefix)) return label.substr(prefix.size());
        }
        return std::nullopt;
    }

private:
    bool dataset_;
    std::vector<std::string> local_;
};

void instantiate(const std::vector<Query::Pattern>& patterns, const std::vector<std::string>& columns,
                 const Store::Row& row, std::string_view blank_scope, std::ostream& output,
                 const UpdateBlankOrigins& origins, std::string_view imported_scope = {},
                 std::map<std::string_view, std::string_view>* blank_targets = nullptr, std::string_view graph = {}) {
    for (const auto& pattern : patterns) {
        const auto values = detail::instantiate_triple(pattern, columns, row);
        if (!values) continue;
        if (imported_scope.empty() && std::any_of(values->begin(), values->end(), [&](std::string_view value) {
                return value.starts_with("_:") && !origins.local_label(value);
            })) continue;
        const std::array terms{&pattern.subject, &pattern.predicate, &pattern.object};
        for (std::size_t i = 0; i < values->size(); ++i) {
            auto value = (*values)[i];
            if (i != 0) output << ' ';
            if (!terms[i]->variable && value.starts_with("_:")) {
                if (blank_targets) {
                    const auto [target, fresh] = blank_targets->try_emplace(value, graph);
                    if (!fresh && target->second != graph)
                        throw std::invalid_argument("blank label shared across target graphs");
                }
                output << "_:" << blank_scope << value.substr(2);
            } else if (value.starts_with("_:")) {
                if (const auto label = origins.local_label(value)) output << "_:" << *label;
                else output << "_:" << imported_scope << value.substr(2);
            } else {
                output << value;
            }
        }
        output << " .\n";
    }
    if (!output) throw std::runtime_error("cannot stage SPARQL Update triples");
}

std::string new_blank_scope() {
    std::random_device random;
    std::ostringstream text;
    text << "update" << std::hex;
    for (int i = 0; i < 4; ++i) text << random() << '_';
    return text.str();
}

}  // namespace

Store::UpdateResult detail::apply_updates(std::span<const UpdateOperation> operations, bool disk,
                                         const UpdateSelect& select, const UpdateApply& apply, UpdateTargets targets,
                                         std::span<const std::string_view> active_named) {
    Store::UpdateResult result;
    struct Stage {
        Stage(bool disk, const UpdateTemplate& block, UpdateBlankOrigins origins)
            : removals(disk && !block.remove.empty()), insertions(disk && !block.insert.empty()),
              origins(std::move(origins)) {}
        StagedTriples removals, insertions;
        UpdateBlankOrigins origins;
        std::string imported;
    };
    struct Route {
        const std::string& graph;
        const UpdateTemplate& block;
        Stage* fixed;
        std::size_t column;
    };
    for (const auto& op : operations) {
        const std::vector<std::string> empty;
        const auto& columns = op.where ? op.where->projection : empty;
        std::map<std::string, Stage, std::less<>> stages;
        const auto stage_for = [&](std::string_view graph, const UpdateTemplate& block) -> Stage& {
            auto pos = stages.find(graph);
            if (pos == stages.end())
                pos = stages.try_emplace(std::string(graph), disk, block,
                                         UpdateBlankOrigins(op, graph, targets, active_named)).first;
            return pos->second;
        };
        bool blanks = false, dynamic = false;
        std::vector<Route> routes;
        routes.reserve(op.writes.size());
        for (const auto& [graph, block] : op.writes) {
            if (graph.starts_with('?')) {
                const auto name = std::string_view(graph).substr(1);
                const auto it = std::find(columns.begin(), columns.end(), name);
                if (it == columns.end()) continue;  // Unbound graph variables produce no quads.
                dynamic = true;
                routes.push_back({graph, block, nullptr, static_cast<std::size_t>(it - columns.begin())});
            } else {
                routes.push_back({graph, block, &stage_for(graph, block), 0});
            }
            blanks |= std::any_of(block.insert.begin(), block.insert.end(), [](const auto& pattern) {
                return pattern.subject.text.starts_with("_:") || pattern.object.text.starts_with("_:");
            });
        }
        const auto prefix = blanks ? new_blank_scope() : std::string{};
        std::uint64_t sequence = 0;
        const auto stage_row = [&](const Store::Row& row) {
            std::string scope;
            if (blanks) {
                if (sequence == std::numeric_limits<std::uint64_t>::max()) throw std::length_error("blank node scope exhausted");
                scope = prefix + std::to_string(++sequence) + '_';
            }
            std::map<std::string_view, std::string_view> blank_targets;
            for (const auto& route : routes) {
                std::string_view graph = route.graph;
                auto* stage = route.fixed;
                if (!stage) {
                    graph = row[route.column];
                    if (rdf_value(graph).kind != RdfKind::Iri) continue;
                    stage = &stage_for(graph, route.block);
                }
                if (stage->origins.has_foreign_bindings() && !route.block.insert.empty() && stage->imported.empty())
                    stage->imported = new_blank_scope();
                instantiate(route.block.remove, columns, row, {}, stage->removals.output(), stage->origins);
                instantiate(route.block.insert, columns, row, scope, stage->insertions.output(), stage->origins,
                            stage->imported, blanks && dynamic ? &blank_targets : nullptr, graph);
            }
        };
        if (op.where) select(op.read_graph, *op.where, stage_row);
        else stage_row({});
        // The solution set precedes every write, and all deletes precede inserts.
        for (auto& [graph, stage] : stages) result.deleted += stage.removals.apply(apply, graph, Store::Edit::Delete);
        for (auto& [graph, stage] : stages) result.inserted += stage.insertions.apply(apply, graph, Store::Edit::Insert);
    }
    return result;
}

Store::UpdateResult Store::sparql_update(const std::filesystem::path& path, std::istream& request,
                                        std::size_t memory_budget) {
    auto transaction = memory_budget ? begin_disk(path, memory_budget) : begin(path);
    transaction.apply_sparql(request);
    return transaction.commit();
}

}  // namespace triplebit
