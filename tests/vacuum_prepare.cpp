#include "triplebit.hpp"

#include <algorithm>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <map>
#include <sstream>
#include <stdexcept>
#include <thread>

#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>

namespace {
namespace fs = std::filesystem;
using Store = triplebit::DatasetStore;
using P = Store::VacuumProgress::Phase;
constexpr auto policy = Store::VacuumPolicy::VerifyBeforeExclusiveLocks;

void require(bool ok, const char* explanation) {
    if (!ok) throw std::runtime_error(explanation);
}

struct Temp {
    fs::path path;
    Temp() {
        auto text = (fs::temp_directory_path() / "triplebit-vacuum-XXXXXX").string();
        if (!::mkdtemp(text.data())) throw std::runtime_error("mkdtemp");
        path = text;
    }
    ~Temp() {
        std::error_code ec;
        fs::remove_all(path, ec);
    }
};

std::string bytes(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    require(bool(in), "could not read fixture file");
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

void set_bytes(const fs::path& p, const std::string& content) {
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    require(bool(out.write(content.data(), static_cast<std::streamsize>(content.size()))), "fixture write");
    out.close();
    require(bool(out), "fixture write close");
}

std::map<std::string, std::string> files(const fs::path& path) {
    std::map<std::string, std::string> out;
    for (const auto& file : fs::directory_iterator(path))
        if (file.is_regular_file()) out.emplace(file.path().filename().string(), bytes(file.path()));
    return out;
}

void append(const fs::path& path, const std::string& node) {
    auto txn = Store::begin(path);
    std::istringstream input("INSERT DATA { <urn:" + node + "> <urn:p> <urn:value> }");
    txn.apply_sparql(input);
    require(txn.commit().inserted == 1, "expected one committed triple");
}

bool ask(const triplebit::Dataset& view, const std::string& node) {
    std::istringstream query("ASK { <urn:" + node + "> <urn:p> <urn:value> }");
    return view.ask(triplebit::parse_query(query));
}

std::string new_file(const std::map<std::string, std::string>& baseline,
                     const std::map<std::string, std::string>& now, const std::string& prefix) {
    std::string result;
    for (const auto& item : now) {
        if (!item.first.starts_with(prefix) || baseline.contains(item.first)) continue;
        require(result.empty(), "multiple fixture components");
        result = item.first;
    }
    require(!result.empty(), "missing new fixture component");
    return result;
}

void refuse_corrupt(const fs::path& directory, const fs::path& component) {
    const auto saved = bytes(component);
    auto corrupt = saved;
    require(!corrupt.empty(), "empty corruption fixture");
    corrupt.front() ^= 1;
    set_bytes(component, corrupt);
    const auto state = files(directory);
    bool refused = false, reclaiming = false;
    try {
        Store::vacuum_with_policy(directory, policy, [&](const auto& event) {
            if (event.phase == P::Reclaiming) reclaiming = true;
        });
    } catch (const std::runtime_error&) {
        refused = true;
    }
    require(refused && !reclaiming && files(directory) == state, "corrupt live storage allowed reclamation");
    refused = false;
    try { (void)Store::preview_vacuum(directory, policy); }
    catch (const std::runtime_error&) { refused = true; }
    require(refused && files(directory) == state, "corrupt live storage allowed a preview");
    set_bytes(component, saved);
}

void version_guard(const fs::path& path) {
    Store::create(path, triplebit::Dataset(triplebit::Store{}));
    append(path, "before");
    const auto previous = Store::committed_version(path);
    require(Store::checkpoint(path) == 1, "create obsolete versions for guarded vacuum");
    const auto current = Store::committed_version(path);
    const auto ready = files(path);

    using V = Store::VacuumPolicy;
    for (const auto mode : {V::VerifyUnderExclusiveLocks, V::VerifyBeforeExclusiveLocks}) {
        bool rejected = false, verified_or_reclaimed = false;
        try {
            Store::vacuum_at(path, previous, mode, [&](const auto& p) {
                if (p.phase == P::Verifying || p.phase == P::Reclaiming) verified_or_reclaimed = true;
            });
        } catch (const triplebit::StaleDatasetVersion&) {
            rejected = true;
        }
        require(rejected && !verified_or_reclaimed && ready == files(path),
                "already stale vacuum token must not verify or unlink");
    }

    std::exception_ptr writer_error;
    bool reclaimed = false;
    const auto deferred = Store::vacuum_at(path, current, policy, [&](const auto& event) {
        if (event.phase == P::Reclaiming) reclaimed = true;
        if (event.phase != P::Prepared) return;
        std::thread writer([&] {
            try { append(path, "during"); }
            catch (...) { writer_error = std::current_exception(); }
        });
        writer.join();
    });
    if (writer_error) std::rethrow_exception(writer_error);
    require(deferred.deferred && !deferred.removed_files && !reclaimed, "guarded vacuum must not rebase");
    const auto after = files(path);
    for (const auto& [name, data] : ready)
        if (name != "HEAD") require(after.at(name) == data, "guarded vacuum removed or changed a component");

    const auto latest = Store::committed_version(path);
    require(latest != current, "competing write did not advance catalog");
    const auto preview = Store::preview_vacuum(path, policy, latest);
    require(!preview.deferred && preview.version == latest && preview.reclaimable_files > 0 &&
            preview.reclaimable_logical_bytes > 0 && files(path) == after,
            "preview must not change the dataset");
    bool second_write = false;
    const auto delayed_preview = Store::preview_vacuum(path, policy, latest, [&](const auto& event) {
        if (event.phase != P::Prepared) return;
        std::thread writer([&] {
            try { append(path, "before-preview-lock"); second_write = true; }
            catch (...) { writer_error = std::current_exception(); }
        });
        writer.join();
    });
    if (writer_error) std::rethrow_exception(writer_error);
    require(second_write && delayed_preview.deferred && delayed_preview.version.empty() &&
            delayed_preview.reclaimable_files == 0, "deferred preview must not report stale candidates");
    const auto after_preview = files(path);
    for (const auto& [name, data] : after)
        if (name != "HEAD") require(after_preview.at(name) == data, "preview removed or changed a component");
    const auto cleaned = Store::vacuum_at(path, Store::committed_version(path), policy);
    require(!cleaned.deferred && cleaned.removed_files == preview.reclaimable_files &&
            bytes(path / "HEAD") == after_preview.at("HEAD"),
            "current guarded vacuum must reclaim without changing HEAD");
    const auto live = Store::open(path);
    require(ask(live, "before") && ask(live, "during") && ask(live, "before-preview-lock"),
            "guarded vacuum lost committed RDF");
}

void exercise(const fs::path& path) {
    Store::create(path, triplebit::Dataset(triplebit::Store{}));
    append(path, "across");
    const auto old_files = files(path);
    require(Store::checkpoint(path) == 1, "fixture checkpoint");
    const auto ready = files(path);
    const auto base_file = new_file(old_files, ready, "graph-");
    require(ready.size() > old_files.size(), "expected obsolete files");

    // A real other writer and reader can run inside verification because it
    // holds only a shared pin. The stale plan must never delete files.
    std::exception_ptr child_error;
    bool ran = false, started_reclamation = false;
    const auto stale = Store::vacuum_with_policy(path, policy, [&](const auto& p) {
        if (p.phase == P::Reclaiming) started_reclamation = true;
        if (p.phase != P::Verifying || ran) return;
        ran = true;
        std::thread competing([&] {
            try {
                require(ask(Store::open_disk(path, 8 * 1024 * 1024), "across"), "fresh reader could not read");
                append(path, "new");
            } catch (...) {
                child_error = std::current_exception();
            }
        });
        competing.join();
    });
    if (child_error) std::rethrow_exception(child_error);
    require(ran && stale.deferred && stale.removed_files == 0 && !started_reclamation, "stale prepared plan did not defer");
    const auto after_commit = files(path);
    for (const auto& [name, data] : ready)
        if (name != "HEAD") require(after_commit.at(name) == data, "stale plan deleted or changed a component");
    const auto wal_file = new_file(ready, after_commit, "delta-");

    {
        auto txn = Store::begin(path);
        const auto safe = Store::vacuum_with_policy(path, policy);
        require(safe.deferred && safe.removed_files == 0 && files(path) == after_commit,
                "prepared vacuum interfered with an existing reader pin");
        require(ask(txn.view(), "new"), "reader pin lost its view");
        txn.rollback();
    }

    // Occupy the writer lock only after preparation; final admission may
    // defer, but must not wait for or take over the competing holder.
    int locker = -1;
    const auto busy = Store::vacuum_with_policy(path, policy, [&](const auto& event) {
        if (event.phase != P::Prepared) return;
        locker = ::open(path.c_str(), O_RDONLY | O_DIRECTORY);
        if (locker >= 0 && ::flock(locker, LOCK_EX | LOCK_NB) != 0) {
            ::close(locker);
            locker = -1;
        }
    });
    if (locker >= 0) ::close(locker);
    require(locker >= 0 && busy.deferred && files(path) == after_commit, "busy final writer lock was not respected");

    const auto wal_path = path / wal_file;
    const auto original_wal = bytes(wal_path);
    const auto time = fs::last_write_time(wal_path);
    bool changed = false;
    const auto component_changed = Store::vacuum_with_policy(path, policy, [&](const auto& event) {
        if (event.phase != P::Prepared) return;
        auto fresh = original_wal;
        fresh.front() ^= 1;
        const auto staging = path / "test-wal-substitution";
        set_bytes(staging, fresh);
        fs::last_write_time(staging, time);
        fs::rename(staging, wal_path);
        changed = true;
    });
    require(changed && component_changed.deferred && files(path).size() == after_commit.size(),
            "same-length late WAL replacement was not rejected");
    set_bytes(wal_path, original_wal);
    refuse_corrupt(path, path / base_file);
    refuse_corrupt(path, wal_path);

    // A fully opened disk view owns its descriptors rather than a long-lived
    // reader lock. Keep it open on an older generation across real unlink.
    const auto old = Store::open_disk(path, 8 * 1024 * 1024);
    require(Store::checkpoint(path) == 1, "checkpoint prior to prepared vacuum");
    append(path, "tail");
    const auto final_head = bytes(path / "HEAD");
    Store::VacuumResult competing_cleanup;
    const auto later = Store::vacuum_with_policy(path, policy, [&](const auto& event) {
        if (event.phase != P::Prepared) return;
        std::thread competing([&] {
            try {
                competing_cleanup = Store::vacuum_with_policy(path, policy);
            } catch (...) {
                child_error = std::current_exception();
            }
        });
        competing.join();
    });
    if (child_error) std::rethrow_exception(child_error);
    require(!competing_cleanup.deferred && competing_cleanup.removed_files >= 2 && later.removed_files == 0,
            "competing prepared vacuums did not reclaim only once");
    require(bytes(path / "HEAD") == final_head, "reclamation changed live HEAD");
    require(ask(old, "new") && !ask(old, "tail"), "descriptor-owned old read no longer works");
    const auto live = Store::open_disk(path, 8 * 1024 * 1024);
    std::size_t count = 0;
    live.visit_graphs([&](std::string_view, const triplebit::Store& graph) { count += graph.size(); });
    require(ask(live, "across") && ask(live, "new") && ask(live, "tail") &&
            count == 3, "incorrect reopened RDF");
    require(Store::health(path).wal_segments == 1, "live WAL removed by prepared vacuum");
    const auto repeat = Store::vacuum_with_policy(path, policy);
    require(!repeat.deferred && repeat.removed_files == 0, "unexpected repeated cleanup");
}
} // namespace

int main() {
    try {
        Temp tmp;
        exercise(tmp.path / "managed");
        version_guard(tmp.path / "version_guard");
        std::cout << "Version-pinned vacuum rejects stale generations and preserves concurrent committed RDF\n";
        std::cout << "Prepared vacuum preserves concurrent writes, pinned readers and exact reopen\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
