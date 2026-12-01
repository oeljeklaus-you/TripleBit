#pragma once

#include "common/external_sort.hpp"
#include "storage/graph.hpp"

#include <cstdlib>
#include <streambuf>

namespace triplebit::detail {

// Feed the ordinary RDF builder a triple at a time. Each source has a
// separate blank-node namespace, including its committed WAL overlay.
class DatasetMergeInput final : public std::streambuf {
public:
    DatasetMergeInput(std::span<const Graph* const> sources, std::size_t workspace, std::stop_token stop)
        : sources_(sources), stop_(stop), budget_(workspace, nullptr), line_(&budget_), term_(&budget_) {}

private:
    int_type underflow() override {
        if (stop_.stop_requested()) throw std::runtime_error("query cancelled");
        Triple triple;
        while (source_ < sources_.size()) {
            const auto& graph = *sources_[source_];
            if (!active_) {
                cursor_.reset(graph, {});
                active_ = true;
            }
            if (cursor_.next(triple)) {
                line_.clear();
                for (const auto id : triple) {
                    std::string_view term;
                    if (graph.on_disk()) {
                        graph.read_term(id, term_);
                        term = term_;
                    } else term = graph.term(id);
                    if (term.starts_with("_:")) {
                        line_ += "_:merge";
                        line_ += std::to_string(source_);
                        line_ += '_';
                        term.remove_prefix(2);
                    }
                    line_ += term;
                    line_ += ' ';
                }
                line_ += ".\n";
                setg(line_.data(), line_.data(), line_.data() + line_.size());
                return traits_type::to_int_type(*gptr());
            }
            ++source_;
            active_ = false;
        }
        return traits_type::eof();
    }

    std::span<const Graph* const> sources_;
    std::stop_token stop_;
    Budget budget_;
    std::pmr::string line_, term_;
    Graph::Cursor cursor_;
    std::size_t source_ = 0;
    bool active_ = false;
};

class DatasetMergeDirectory {
public:
    DatasetMergeDirectory() : path_((std::filesystem::temp_directory_path() / "triplebit-dataset-XXXXXX").string()) {
        if (!::mkdtemp(path_.data())) throw std::system_error(errno, std::generic_category(), "create dataset scratch");
    }

    ~DatasetMergeDirectory() {
        std::error_code error;
        std::filesystem::remove_all(path_, error);
    }

    DatasetMergeDirectory(const DatasetMergeDirectory&) = delete;
    DatasetMergeDirectory& operator=(const DatasetMergeDirectory&) = delete;

    std::filesystem::path snapshot() const { return std::filesystem::path(path_) / "merge.tb"; }

private:
    std::string path_;
};

}  // namespace triplebit::detail
