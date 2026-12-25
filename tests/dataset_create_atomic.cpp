#include <triplebit.hpp>
#include "storage/recovery_test.hpp"

#include <cerrno>
#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <sys/wait.h>
#include <unistd.h>

namespace {
using namespace triplebit;
using Stage = detail::RecoveryStage;
namespace fs = std::filesystem;

void require(bool ok, const char* reason) {
    if (!ok) throw std::runtime_error(reason);
}

struct Scratch {
    fs::path root;
    Scratch() {
        auto pattern = (fs::temp_directory_path() / "triplebit-create-XXXXXX").string();
        const auto* created = ::mkdtemp(pattern.data());
        if (!created) throw std::runtime_error("cannot create scratch directory");
        root = created;
    }
    ~Scratch() { std::error_code ignored; fs::remove_all(root, ignored); }
};

Store graph(const char* data) {
    std::istringstream source(data);
    return Store::build(source);
}

Dataset fixture() {
    Dataset data(graph("<urn:def> <urn:p> <urn:o> .\n"));
    data.add_graph("<urn:named>", graph("<urn:named> <urn:p> <urn:o> .\n"));
    data.add_graph("<urn:empty>", Store{});
    return data;
}

bool asks(const fs::path& path, const char* text) {
    std::istringstream query(text);
    return DatasetStore::open(path).ask(parse_query(query));
}

void verify(const fs::path& path) {
    require(DatasetStore::list_graphs(path) == std::vector<std::string>{"", "<urn:empty>", "<urn:named>"},
            "created graph list differs");
    require(DatasetStore::verify(path) == 3 &&
            DatasetStore::verify_graph_with_count(path, "").triples == 1 &&
            DatasetStore::verify_graph_with_count(path, "<urn:named>").triples == 1 &&
            DatasetStore::verify_graph_with_count(path, "<urn:empty>").triples == 0 &&
            asks(path, "ASK { <urn:def> <urn:p> <urn:o> . GRAPH <urn:named> { <urn:named> <urn:p> <urn:o> } }"),
            "created exact graph data differs");
    require(fs::is_regular_file(path / "READERS") && fs::is_regular_file(path / "WRITERS"),
            "atomic create lost permanent coordination files");
}

thread_local Stage crash_boundary;
void crash_hook(Stage stage) {
    if (stage == crash_boundary) ::kill(::getpid(), SIGKILL);
}
void crash_create(const fs::path& path, Stage stage) {
    const auto pid = ::fork();
    require(pid >= 0, "fork create crash");
    if (pid == 0) {
        crash_boundary = stage;
        detail::recovery_test_hook = crash_hook;
        try { DatasetStore::create(path, fixture()); }
        catch (...) { ::_exit(2); }
        ::_exit(3);
    }
    int status = 0;
    pid_t waited;
    do { waited = ::waitpid(pid, &status, 0); } while (waited < 0 && errno == EINTR);
    require(waited == pid && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL,
            "create crash boundary not reached");
}

void interruption(const fs::path& root) {
    auto target = root / "early";
    crash_create(target, Stage::DatasetBeforePublish);
    const bool absent = !fs::exists(target);
    bool retry = false;
    try { DatasetStore::create(target, fixture()); retry = true; }
    catch (const std::system_error& error) {
        std::cout << "same-target retry error: " << error.what() << std::endl;
    }
    std::cout << "Before HEAD publication SIGKILL: absent=" << absent << ", retry=" << retry << std::endl;
    require(absent && retry, "interrupted create exposed incomplete final target or refused a retry");
    verify(target);
    auto staged = root / "staged";
    crash_create(staged, Stage::DatasetPublished);
    require(!fs::exists(staged), "privately completed HEAD became visible before directory publication");
    DatasetStore::create(staged, fixture());
    verify(staged);
    auto late = root / "late";
    crash_create(late, Stage::DatasetCopyPublished);
    verify(late);
    std::cout << "SIGKILL before/after staged HEAD and after durable directory publication passed\n";
}

thread_local std::function<void()> action;
void before_head(Stage stage) {
    if (stage == Stage::DatasetBeforePublish) {
        detail::recovery_test_hook = nullptr;
        action();
    }
}
struct Hook {
    explicit Hook(std::function<void()> run) {
        action = std::move(run);
        detail::recovery_test_hook = before_head;
    }
    ~Hook() { action = {}; detail::recovery_test_hook = nullptr; }
};

std::size_t staged_directories(const fs::path& root) {
    std::size_t total = 0;
    for (const auto& entry : fs::directory_iterator(root))
        if (entry.path().filename().string().starts_with(".triplebit-create-")) ++total;
    return total;
}

void exception_and_collision(const fs::path& root) {
    const auto staged_before = staged_directories(root);
    const auto failed = root / "failed";
    bool refused = false;
    {
        Hook hook([] { throw std::system_error(ENOSPC, std::generic_category(), "injected stage failure"); });
        try { DatasetStore::create(failed, fixture()); }
        catch (const std::system_error& err) { refused = err.code() == std::errc::no_space_on_device; }
    }
    require(refused && !fs::exists(failed) && staged_directories(root) == staged_before,
            "exception must remove only its owned private staging directory, not publish final dataset");
    DatasetStore::create(failed, fixture());
    verify(failed);

    const auto raced = root / "raced";
    std::string winner;
    refused = false;
    {
        Hook hook([&] {
            require(!fs::exists(raced), "competing creator saw partial final path");
            DatasetStore::create(raced, Dataset(graph("<urn:winner> <urn:p> <urn:o> .")));
            winner = DatasetStore::committed_version(raced);
        });
        try { DatasetStore::create(raced, fixture()); }
        catch (const std::system_error& err) { refused = err.code() == std::errc::file_exists; }
    }
    require(refused && !winner.empty() && DatasetStore::committed_version(raced) == winner &&
            DatasetStore::verify(raced) == 1 &&
            DatasetStore::verify_graph_with_count(raced, "").triples == 1 &&
            asks(raced, "ASK { <urn:winner> <urn:p> <urn:o> }") &&
            !asks(raced, "ASK { <urn:def> <urn:p> <urn:o> }") &&
            staged_directories(root) == staged_before,
            "no-clobber publication must keep competing winner and clean only losing stage");

    const auto existing = root / "existing";
    fs::create_directory(existing);
    std::ofstream(existing / "operator-file") << "preserve";
    const auto regular = root / "ordinary";
    std::ofstream(regular) << "preserve";
    const auto symlink = root / "link";
    fs::create_symlink(root / "nonexistent", symlink);
    for (const auto& path : {existing, regular, symlink}) {
        refused = false;
        try { DatasetStore::create(path, fixture()); }
        catch (const std::system_error& err) { refused = err.code() == std::errc::file_exists; }
        require(refused, "must reject pre-existing destination");
    }
    std::string text;
    std::ifstream(existing / "operator-file") >> text;
    require(text == "preserve", "existing directory changed");
    std::ifstream(regular) >> text;
    require(text == "preserve" && fs::is_symlink(symlink) &&
            fs::read_symlink(symlink) == root / "nonexistent" &&
            staged_directories(root) == staged_before, "existing file/link or unrelated private stage changed");
    std::cout << "Injected ENOSPC, exact retry, competing creator and existing file/directory/symlink passed\n";
}
} // namespace

int main() try {
    Scratch scratch;
    interruption(scratch.root);
    exception_and_collision(scratch.root);
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
