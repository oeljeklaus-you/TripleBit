#include <triplebit.hpp>
#include "storage/recovery_test.hpp"

#include <algorithm>
#include <cerrno>
#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <sys/wait.h>
#include <unistd.h>

namespace {
using namespace triplebit;
using detail::RecoveryStage;
using Rows = std::vector<std::vector<std::string>>;
constexpr std::size_t workspace = 4 * 1024 * 1024;

struct FixtureDirectory {
    FixtureDirectory() {
        auto pattern = (std::filesystem::temp_directory_path() / "triplebit-recovery-XXXXXX").string();
        const char* dirname = ::mkdtemp(pattern.data());
        if (!dirname) throw std::runtime_error("cannot create recovery fixture directory");
        path = dirname;
    }
    ~FixtureDirectory() {
        std::error_code error;
        std::filesystem::remove_all(path, error);
    }
    std::filesystem::path path;
};

void check(bool passed, const std::string& label) {
    if (!passed) throw std::runtime_error(label);
}

void crash_at(RecoveryStage target, const auto& operation) {
    const auto pid = ::fork();
    if (pid < 0) throw std::runtime_error("cannot start recovery fixture worker");
    if (!pid) {
        static const auto failure_point = target;
        detail::recovery_test_hook = [](RecoveryStage observed) {
            if (observed == failure_point) ::kill(::getpid(), SIGKILL);
        };
        try { operation(); }
        catch (...) { ::_exit(2); }
        ::_exit(3);
    }
    int status = 0;
    pid_t waited;
    do { waited = ::waitpid(pid, &status, 0); } while (waited < 0 && errno == EINTR);
    check(waited == pid && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL,
          "child stopped at requested durable publication boundary, status " + std::to_string(status));
}

Rows rows(const Dataset& dataset, const char* text) {
    std::istringstream input(text);
    Rows out;
    dataset.select(parse_query(input), [&](const auto& row) { out.emplace_back(row.begin(), row.end()); });
    std::sort(out.begin(), out.end());
    return out;
}

std::string literal(unsigned number) {
    return "\"00" + std::to_string(number) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
}

void run() {
    const FixtureDirectory tmp;
    const auto path = tmp.path / "dataset";
    Dataset initial(Store{});
    initial.add_graph("<urn:items>", Store{});
    initial.add_graph("<urn:empty>", Store{});
    DatasetStore::create(path, initial);

    const auto publish = [&](std::string text) {
        auto tx = DatasetStore::begin(path);
        std::istringstream request(std::move(text));
        tx.apply_sparql(request);
        tx.commit();
    };
    publish("PREFIX : <urn:> INSERT DATA { "
            "_:shared :label \"Café\"@fr . :item :revision " + literal(0) +
            " GRAPH :items { _:shared :belongs :item . :item :revision " + literal(0) + " } }");
    DatasetStore::checkpoint(path, workspace);

    // Learn only the system's opaque blank identifier; all other terms and graph names
    // in the expected result come from the fixture, not the tested recovery path.
    const auto id = rows(DatasetStore::open(path), "SELECT ?s { ?s <urn:label> \"Café\"@fr }");
    check(id.size() == 1 && id.front().front().starts_with("_:"), "expected the shared blank node");
    const auto blank = id.front().front();
    const auto verify = [&](unsigned number, const std::string& step) {
        const std::vector<std::string> graphs{"", "<urn:empty>", "<urn:items>"};
        const auto head = DatasetStore::committed_version(path);
        check(DatasetStore::list_graphs(path) == graphs, step + ": exact committed graph names");
        check(DatasetStore::verify(path) == graphs.size(), step + ": verify data and indexes");
        check(DatasetStore::committed_version(path) == head, step + ": verify did not publish");
        Rows default_rdf{{blank, "<urn:label>", "\"Café\"@fr"}, {"<urn:item>", "<urn:revision>", literal(number)}};
        Rows named_rdf{{"<urn:items>", blank, "<urn:belongs>", "<urn:item>"},
                       {"<urn:items>", "<urn:item>", "<urn:revision>", literal(number)}};
        std::sort(default_rdf.begin(), default_rdf.end());
        std::sort(named_rdf.begin(), named_rdf.end());
        const auto compare = [&](const Dataset& view, const char* mode) {
            auto phase = step + ": " + mode;
            check(rows(view, "SELECT ?s ?p ?o { ?s ?p ?o }") == default_rdf, phase + " default RDF");
            check(rows(view, "SELECT ?g ?s ?p ?o { GRAPH ?g { ?s ?p ?o } }") == named_rdf, phase + " named RDF");
            check(rows(view, "SELECT ?g { GRAPH ?g {} }") == Rows{{"<urn:empty>"}, {"<urn:items>"}}, phase + " graph inventory");
        };
        compare(DatasetStore::open(path), "eager");
        compare(DatasetStore::open_disk(path, workspace), "disk index");
    };
    verify(0, "foundation");
    for (unsigned round = 1; round <= 3; ++round) {
        const auto label = "round " + std::to_string(round);
        const auto change = [&] {
            const auto pair = [&](unsigned n) {
                const auto statement = " :item :revision " + literal(n);
                return statement + " GRAPH :items {" + statement + " }";
            };
            publish("PREFIX : <urn:> DELETE DATA {" + pair(round - 1) + " }; INSERT DATA {" + pair(round) + " }");
        };
        const auto old_head = DatasetStore::committed_version(path);
        crash_at(RecoveryStage::DatasetBeforePublish, change);
        check(DatasetStore::committed_version(path) == old_head, label + ": uncommitted catalog stays invisible");
        verify(round - 1, label + " before commit");
        crash_at(RecoveryStage::DatasetPublished, change);
        check(DatasetStore::committed_version(path) != old_head, label + ": catalog was published");
        verify(round, label + " after commit");

        const auto checkpoint = [&] { DatasetStore::checkpoint(path, workspace); };
        const bool after_publish = round % 2 == 0;
        crash_at(after_publish ? RecoveryStage::DatasetPublished : RecoveryStage::DatasetBeforePublish, checkpoint);
        check(DatasetStore::health(path).wal_segments == (after_publish ? 0 : 2), label + ": checkpoint boundary");
        verify(round, label + " interrupted checkpoint");
        check(DatasetStore::checkpoint(path, workspace) == (after_publish ? 0 : 2), label + ": checkpoint was restartable");
        DatasetStore::vacuum(path);
        verify(round, label + " after maintenance");
    }
}
}  // namespace

int main() {
    try { run(); }
    catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    std::cout << "Repeated managed recovery: 3 rounds, 9 interruptions, whole dataset verified\n";
}
