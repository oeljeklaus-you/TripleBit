#include "rdf/rdf_value.hpp"
#include "syntax.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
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

    std::uint64_t apply(Store::Transaction& transaction, Store::Edit edit) {
        if (file_) {
            if (file_->empty()) return 0;
            file_->rewind();
            std::istream triples(&*file_);
            return transaction.apply(triples, edit);
        }
        if (memory_.tellp() == 0) return 0;
        std::istringstream triples(std::move(memory_).str());
        return transaction.apply(triples, edit);
    }

private:
    std::unique_ptr<TemporaryTriples> file_;
    std::ostream file_output_{nullptr};
    std::ostringstream memory_;
};

void instantiate(const std::vector<Query::Pattern>& patterns, const std::vector<std::string>& columns,
                 const Store::Row& row, std::string_view blank_scope, std::ostream& output) {
    for (const auto& pattern : patterns) {
        const std::array terms{&pattern.subject, &pattern.predicate, &pattern.object};
        std::array<std::string_view, 3> values{};
        bool valid = true;
        for (std::size_t i = 0; i < terms.size(); ++i) {
            const auto& term = *terms[i];
            if (term.variable) {
                const auto at = std::find(columns.begin(), columns.end(), term.text);
                if (at != columns.end()) values[i] = row[at - columns.begin()];
            } else {
                values[i] = term.text;
            }
            using detail::RdfKind;
            const auto kind = detail::rdf_value(values[i]).kind;
            if (kind == RdfKind::Invalid || (i == 0 && kind != RdfKind::Iri && kind != RdfKind::Blank) ||
                (i == 1 && kind != RdfKind::Iri)) {
                // Instantiating an unbound or invalid template triple skips it.
                valid = false;
                break;
            }
        }
        if (!valid) continue;
        for (std::size_t i = 0; i < values.size(); ++i) {
            if (i != 0) output << ' ';
            if (!terms[i]->variable && values[i].starts_with("_:")) {
                output << "_:" << blank_scope << values[i].substr(2);
            } else {
                output << values[i];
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

Store::UpdateResult detail::apply_updates(Store::Transaction& transaction, const std::vector<UpdateOperation>& operations,
                                         bool disk, const UpdateSelect& select) {
    Store::UpdateResult result;
    std::optional<std::string> prefix;
    std::uint64_t sequence = 0;
    for (const auto& operation : operations) {
        StagedTriples removals(disk && !operation.remove.empty()), insertions(disk && !operation.insert.empty());
        const bool blanks = std::any_of(operation.insert.begin(), operation.insert.end(), [](const auto& pattern) {
            return pattern.subject.text.starts_with("_:") || pattern.object.text.starts_with("_:");
        });
        if (blanks && !prefix) prefix = new_blank_scope();
        const std::vector<std::string> empty;
        const auto& columns = operation.where ? operation.where->projection : empty;
        const auto stage = [&](const Store::Row& row) {
            std::string scope;
            if (blanks) {
                if (sequence == std::numeric_limits<std::uint64_t>::max()) throw std::length_error("blank node scope exhausted");
                scope = *prefix + std::to_string(++sequence) + '_';
            }
            instantiate(operation.remove, columns, row, {}, removals.output());
            instantiate(operation.insert, columns, row, scope, insertions.output());
        };
        if (operation.where) select(*operation.where, stage);
        else stage({});
        result.deleted += removals.apply(transaction, Store::Edit::Delete);
        result.inserted += insertions.apply(transaction, Store::Edit::Insert);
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
