#include "triplebit.hpp"
#include "storage/recovery_test.hpp"
#include <openssl/evp.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <future>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace fs = std::filesystem;
using D = triplebit::DatasetStore;
using Clock = std::chrono::steady_clock;
using Phase = D::DatasetCopyProgress::Phase;
using Stage = triplebit::detail::RecoveryStage;
constexpr std::size_t workspace = 8 * 1024 * 1024;
constexpr std::size_t checkpoint_workspace = 32 * 1024 * 1024;
constexpr std::uint64_t mib = 1024 * 1024;
constexpr std::string_view fixture_marker_prefix =
    "triplebit-managed-backup-soak-private-v1\n"
    "811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d\n";

void check(bool okay, const std::string& detail) {
    if (!okay) throw std::runtime_error(detail);
}
double elapsed(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}
void report(const std::string& name, Clock::time_point start, unsigned count = 0) {
    struct rusage usage{};
    check(!getrusage(RUSAGE_SELF, &usage), "getrusage");
    const auto seconds = elapsed(start);
    std::cout << "phase=" << name << " seconds=" << seconds
              << " commits=" << count << " process_hwm_kib=" << usage.ru_maxrss;
    if (count && seconds > 0) std::cout << " observed_commits_per_second=" << count / seconds;
    std::cout << std::endl;
}
std::string read(const fs::path& path) {
    std::ifstream f(path, std::ios::binary);
    check(bool(f), "cannot read " + path.string());
    return {std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>()};
}
class Digest {
    EVP_MD_CTX* ctx_ = EVP_MD_CTX_new();
public:
    Digest() { check(ctx_ && EVP_DigestInit_ex(ctx_, EVP_sha256(), nullptr) == 1, "SHA256 init"); }
    ~Digest() { EVP_MD_CTX_free(ctx_); }
    void update(const char* bytes, std::size_t n) {
        check(EVP_DigestUpdate(ctx_, bytes, n) == 1, "SHA256 update");
    }
    std::string finish() {
        std::array<unsigned char, 32> bytes{};
        unsigned n = 0;
        check(EVP_DigestFinal_ex(ctx_, bytes.data(), &n) == 1 && n == bytes.size(), "SHA256 finish");
        std::ostringstream s;
        for (auto b : bytes) s << std::hex << std::setfill('0') << std::setw(2) << unsigned(b);
        return s.str();
    }
};
std::string digest(std::string_view bytes) {
    Digest result;
    result.update(bytes.data(), bytes.size());
    return result.finish();
}
std::map<std::string, std::string> manifest(const fs::path& root) {
    std::map<std::string, std::string> result;
    std::array<char, 64 * 1024> buffer{};
    for (const auto& entry : fs::directory_iterator(root)) {
        if (entry.symlink_status().type() != fs::file_type::regular) continue;
        std::ifstream f(entry.path(), std::ios::binary);
        check(bool(f), "manifest file");
        Digest sum;
        while (f) {
            f.read(buffer.data(), buffer.size());
            sum.update(buffer.data(), static_cast<std::size_t>(f.gcount()));
        }
        check(f.eof(), "manifest read");
        result.emplace(entry.path().filename().string(), sum.finish());
    }
    return result;
}
void storage(const fs::path& scratch, const std::string& phase) {
    const auto free = fs::space(scratch).available;
    std::uint64_t files = 0;
    for (const auto& entry : fs::recursive_directory_iterator(scratch)) {
        if (entry.symlink_status().type() == fs::file_type::regular)
            files += entry.file_size();
    }
    std::cout << "phase=" << phase << " fixture_regular_bytes=" << files
              << " available_bytes=" << free << std::endl;
    check(free >= 1024 * mib, "less than 1GiB disk headroom");
    check(files < 2500 * mib, "private fixture files exceeded 2.5GiB ceiling");
}
void no_stage(const fs::path& work, const fs::path& target) {
    check(!fs::exists(target), "copy unexpectedly published " + target.string());
    for (const auto& entry : fs::directory_iterator(work))
        check(!entry.path().filename().string().starts_with(".triplebit-copy-"), "private stage left behind");
}
std::string key(unsigned i) {
    std::ostringstream s;
    s << std::hex << std::setw(32) << std::setfill('0') << i + 1;
    return s.str();
}
std::string row(unsigned i) {
    return "<urn:tb-backup-soak:s:" + std::to_string(i) + "> <urn:tb-backup-soak:p> \"soak\" .";
}
std::string body(unsigned i) { return "INSERT DATA { " + row(i) + " }"; }
bool equal(const D::RecordedWrite& a, const D::RecordedWrite& b) {
    return a.digest == b.digest && a.previous_version == b.previous_version &&
        a.committed_version == b.committed_version &&
        a.changes.inserted == b.changes.inserted && a.changes.deleted == b.changes.deleted;
}
struct Entry {
    unsigned number;
    std::string key, digest, request;
    D::RecordedWrite receipt;
};
Entry submit(const fs::path& live, unsigned i) {
    const auto id = key(i), text = body(i), version = D::committed_version(live);
    // The trusted native API receives the caller's digest. Bind it to this
    // exact operation, request ID and original catalog version.
    const auto hash = digest(id + ":" + version + ":" + text);
    std::istringstream request(text);
    auto result = D::update_recorded_at(live, request, id, hash, version, {}, workspace);
    check(result.previous_version == version && result.committed_version != version &&
          result.digest == hash && result.changes.inserted == 1 && !result.changes.deleted,
          "recorded insert exact result");
    return {i, id, hash, text, result};
}
void replay(const fs::path& live, const Entry& e) {
    const auto version = D::committed_version(live);
    std::istringstream request(e.request);
    const auto result = D::update_recorded_at(live, request, e.key, e.digest,
        e.receipt.previous_version, {}, workspace);
    check(equal(result, e.receipt) && D::committed_version(live) == version, "exact receipt replay");
}
void match(const std::optional<D::RecordedWrite>& got, const Entry& expected) {
    check(got && equal(*got, expected.receipt), "exact receipt lookup " + expected.key);
}
void append_range(const fs::path& live, std::vector<Entry>& entries, unsigned first, unsigned n) {
    for (unsigned i = first; i < first+n; ++i) {
        entries.push_back(submit(live, i));
        if (i % 10 == 0) replay(live, entries.back());
    }
}
void expect_failure(const std::string& label, std::string_view expected, const auto& f) {
    try { f(); }
    catch (const std::exception& e) {
        check(std::string_view(e.what()).find(expected) != std::string_view::npos,
              "wrong refusal for " + label + ": " + e.what());
        std::cout << "refused=" << label << " diagnostic=" << e.what() << std::endl;
        return;
    }
    throw std::runtime_error("unexpected success " + label);
}
char flip(const fs::path& file, std::uint64_t offset, std::optional<char> restore = {}) {
    std::fstream f(file, std::ios::binary | std::ios::in | std::ios::out);
    check(bool(f), "open private corruption fixture");
    f.seekg(offset);
    char ch{};
    check(bool(f.get(ch)), "read private corruption byte");
    f.seekp(offset);
    f.put(restore.value_or(char(static_cast<unsigned char>(ch) ^ 1)));
    f.flush();
    check(bool(f), "write private corruption byte");
    return ch;
}

static std::promise<void>* scan_started;
static bool signaled;
static std::stop_source* cancellation;
static bool saw_chunk;
struct HookReset { ~HookReset() { triplebit::detail::recovery_test_hook = nullptr; } };

int main(int argc, char** argv) {
    try {
        check(argc == 2, "usage: managed_backup_soak <private-work-dir>");
        const auto work = fs::canonical(argv[1]);
        const auto live = work / "source";
        const auto first_archive = work / "rotation-archive";
        const auto segment = work / "rotation-segment";
        const auto archive = work / "pinned-archive";
        const auto restored = work / "restored";
        const auto bad_target = work / "must-not-publish";
        // The wrapper makes a fresh clone and verifies its exact known
        // synthetic RDF hash before this marker is created. Never accept
        // arbitrary direct use against an ordinary managed dataset.
        struct stat directory_info{}, marker_info{};
        check(::lstat(work.c_str(), &directory_info) == 0 && S_ISDIR(directory_info.st_mode) &&
              directory_info.st_uid == ::geteuid() && (directory_info.st_mode & 077) == 0,
              "require owned private work directory");
        const auto marker = work / ".triplebit-soak-private-fixture";
        check(::lstat(marker.c_str(), &marker_info) == 0 && S_ISREG(marker_info.st_mode) &&
              marker_info.st_uid == ::geteuid() && marker_info.st_nlink == 1 &&
              marker_info.st_size > 0 && marker_info.st_size < 256,
              "require verified private synthetic fixture marker from wrapper");
        const auto marked = read(marker);
        check(marked.starts_with(fixture_marker_prefix),
              "require verified private synthetic fixture hash from wrapper");
        check(fs::symlink_status(live).type() == fs::file_type::directory &&
              fs::canonical(live).parent_path() == work, "require private source directory");
        check(marked == std::string(fixture_marker_prefix) + D::committed_version(live) + "\n",
              "private synthetic fixture catalog changed since verification");
        for (const auto& target : {first_archive, segment, archive, restored, bad_target})
            check(fs::symlink_status(target).type() == fs::file_type::not_found,
                  "refuse pre-existing private test output " + target.string());
        struct rlimit cap{};
        check(!getrlimit(RLIMIT_AS, &cap) && cap.rlim_cur == 128*mib && cap.rlim_max == 128*mib,
              "require unchanged 128MiB RLIMIT_AS soft and hard");
        std::cout << "address_space_limit_bytes=" << cap.rlim_cur << std::endl;
        storage(work, "initial-storage");
        const auto start = Clock::now();
        const auto base = D::verify_graph_with_count(live, "");
        check(base.triples == 1000002 && D::health(live).wal_segments == 0 && D::list_graphs(live).size() == 1,
              "expected exact one-million checkpoint seed");
        const auto policy = D::enable_fenced_receipts(live, base.version);
        check(policy.require_fenced_receipts && policy.usage.used == 0, "fresh fenced receipt policy");
        report("initial-verification-and-policy", start);
        std::vector<Entry> early, active, later;
        auto t = Clock::now();
        append_range(live, early, 0, 40);
        report("early-recorded-writes", t, 40);

        // Rotate a verified exact active receipt set before the pinned soak.
        const auto v1 = D::committed_version(live);
        t = Clock::now();
        const auto a1 = D::backup_with_archive_id(live, first_archive, v1);
        check(a1.source_version == v1 && D::verify_backup_inventory(first_archive, a1.archive_id).usage.used == 40,
              "first exact archive");
        for (const auto& e : early) match(D::backup_recorded_write(first_archive, a1.archive_id, e.key), e);
        const auto archive1_manifest = manifest(first_archive);
        const auto staged = D::stage_write_receipt_segment(live, v1, first_archive, a1.archive_id, segment);
        const auto segment_manifest = manifest(segment);
        const auto rotated = D::rotate_write_receipts(live, v1, first_archive, a1.archive_id,
            segment, staged.segment_id);
        check(rotated.rotated_receipts == 40 && rotated.usage.used == 0 && rotated.cold_segments == 1,
              "exact active-to-cold rotation");
        for (const auto& e : early) match(D::recorded_write(live, e.key), e);
        check(manifest(first_archive) == archive1_manifest && manifest(segment) == segment_manifest,
              "rotation archive and candidate unchanged");
        check(D::write_receipt_segment_status(live).archived_receipts == 40, "verified live cold binding");
        storage(work, "rotation-peak");
        // These were created by the test in a fresh private work directory;
        // the committed cold copy is already verified in the live catalog.
        fs::remove_all(first_archive);
        fs::remove_all(segment);
        report("first-backup-and-rotation", t);

        t = Clock::now();
        append_range(live, active, 40, 40);
        const auto pin = D::committed_version(live);
        check(D::health(live).wal_segments == 80 && D::write_receipt_usage(live).used == 40,
              "80 committed WAL segments, 40 active and 40 cold receipts before pin");
        report("active-recorded-writes", t, 40);

        // Start the actual writer only after the pinned backup enters full
        // snapshot verification, and await it while GraphCopied still holds
        // the source reader pin. No sleep-based lock races.
        std::promise<void> scan;
        auto scan_future = scan.get_future();
        scan_started = &scan;
        signaled = false;
        bool writer_completed = false;
        bool deferred = false;
        std::future<void> writer;
        std::exception_ptr failure;
        std::vector<Phase> phases;
        std::stop_source unused;
        t = Clock::now();
        D::BackupArchiveReceipt pinned;
        {
            HookReset reset;
            triplebit::detail::recovery_test_hook = [](Stage stage) {
                if (stage == Stage::SnapshotIndexVerifyBatch && !signaled) {
                    signaled = true;
                    scan_started->set_value();
                }
            };
            pinned = D::backup_with_archive_id(live, archive, pin, [&](const auto& event) {
                phases.push_back(event.phase);
                try {
                    if (event.phase == Phase::Started) {
                        check(!fs::exists(archive), "archive visible too early");
                        writer = std::async(std::launch::async, [&] {
                            check(scan_future.wait_for(std::chrono::seconds(60)) == std::future_status::ready,
                                  "backup did not enter snapshot proof");
                            auto write_start = Clock::now();
                            append_range(live, later, 80, 40);
                            report("during-pinned-backup-recorded-writes", write_start, 40);
                            auto checkpoint_start = Clock::now();
                            check(D::checkpoint(live, checkpoint_workspace) == 1 &&
                                  D::health(live).wal_segments == 0, "bounded live checkpoint retires old WAL");
                            const auto vacuum = D::vacuum_with_policy(
                                live, D::VacuumPolicy::VerifyBeforeExclusiveLocks);
                            deferred = vacuum.deferred && vacuum.removed_files == 0;
                            check(deferred, "vacuum must defer while original backup reader is pinned");
                            report("during-pinned-backup-checkpoint-and-vacuum", checkpoint_start);
                        });
                    }
                    if (event.phase == Phase::GraphCopied) {
                        check(signaled && writer.valid(), "backup did not signal verified graph scan");
                        writer.get();
                        writer_completed = true;
                    }
                } catch (...) { failure = std::current_exception(); }
            }, unused.get_token());
        }
        if (writer.valid()) {
            if (!signaled) { signaled = true; scan.set_value(); }
            writer.get();
        }
        if (failure) std::rethrow_exception(failure);
        scan_started = nullptr;
        check(writer_completed && deferred && signaled &&
              phases == std::vector<Phase>{Phase::Started, Phase::GraphCopied, Phase::Publishing, Phase::Complete} &&
              pinned.source_version == pin && D::committed_version(live) != pin,
              "pinned backup published exact reviewed generation despite live commits");
        report("pinned-backup-with-concurrent-writer", t);
        const auto archived = D::verify_backup_inventory(archive, pinned.archive_id);
        check(archived.graphs.size() == 1 && archived.graphs[0].triples == base.triples + 80 &&
              archived.usage.used == 40, "pinned RDF and active receipt count");
        for (const auto& e : early) match(D::backup_recorded_write(archive, pinned.archive_id, e.key), e);
        for (const auto& e : active) match(D::backup_recorded_write(archive, pinned.archive_id, e.key), e);
        for (const auto& e : later) {
            check(!D::backup_recorded_write(archive, pinned.archive_id, e.key), "future receipt leaked into pinned archive");
            match(D::recorded_write(live, e.key), e);
        }
        check(D::verify_graph_with_count(live, "").triples == base.triples + 120, "exact live post-pin count");
        storage(work, "pinned-checkpoint-peak-before-reclamation");
        const auto reclaimed = D::vacuum_with_policy(live, D::VacuumPolicy::VerifyBeforeExclusiveLocks);
        check(!reclaimed.deferred && reclaimed.removed_files > 0, "retired components reclaimable after pin release");
        std::cout << "reclaimed_private_components=" << reclaimed.removed_files << std::endl;
        const auto archived_before = manifest(archive);
        const auto live_before = manifest(live);
        expect_failure("incomplete-live-receipt-archive", "archive receipt count differs from pinned catalog", [&] {
            (void)D::preflight_write_receipt_archive(live, D::committed_version(live), archive, pinned.archive_id);
        });
        check(manifest(live) == live_before && manifest(archive) == archived_before, "failed preflight no mutation");

        t = Clock::now();
        const auto restored_receipt = D::restore_with_receipt(archive, restored, pinned.archive_id);
        check(restored_receipt.restored_version != pinned.source_version &&
              restored_receipt.restored_version != D::committed_version(live) &&
              D::verify_graph_with_count(restored, "", restored_receipt.restored_version).triples == base.triples + 80,
              "restored pinned exact count and fresh catalog");
        const auto status = D::write_receipt_segment_status(restored);
        check(status.archived_receipts == 40 && status.usage.used == 40 &&
              status.segment_ids == std::vector<std::string>{staged.segment_id}, "restored exact cold+active binding");
        const auto pre_admission = manifest(restored);
        check(!pre_admission.contains("HTTP-WRITER"), "fresh restore has no coordinated write sentinel");
        for (const auto& e : early) { match(D::recorded_write(restored, e.key), e); replay(restored, e); }
        for (const auto& e : active) { match(D::recorded_write(restored, e.key), e); replay(restored, e); }
        for (const auto& e : later) check(!D::recorded_write(restored, e.key), "restored future receipt");
        check(manifest(restored) == pre_admission, "80 exact historical replays make no file changes");
        bool stale = false;
        try {
            const auto& e = later.front();
            std::istringstream request(e.request);
            (void)D::update_recorded_at(restored, request, e.key, e.digest, e.receipt.previous_version, {}, workspace);
        } catch (const triplebit::StaleDatasetVersion&) { stale = true; }
        check(stale, "missing post-pin receipt at original fence must be stale");
        // Existing coordinated-admission contract: the first fresh attempt
        // creates only an empty HTTP-WRITER lock file even when the fence
        // refuses. Prove every other byte and catalog identity unchanged;
        // later attempts must not make even this metadata change.
        const auto restored_before = manifest(restored);
        auto without_sentinel = restored_before;
        check(without_sentinel.contains("HTTP-WRITER") &&
              fs::file_size(restored/"HTTP-WRITER") == 0 &&
              without_sentinel.at("HTTP-WRITER") == digest(""),
              "first stale attempt creates sole empty admission sentinel");
        without_sentinel.erase("HTTP-WRITER");
        check(without_sentinel == pre_admission &&
              D::committed_version(restored) == restored_receipt.restored_version,
              "stale attempt changed a file other than empty admission sentinel");
        std::cout << "typed stale; sole empty HTTP-WRITER sentinel, every other byte unchanged" << std::endl;
        bool conflict = false;
        try {
            const auto& e = early.front();
            std::istringstream request(e.request);
            (void)D::update_recorded_at(restored, request, e.key, digest("conflicting-input"), e.receipt.previous_version, {}, workspace);
        } catch (const triplebit::RecordedWriteIdConflict&) { conflict = true; }
        check(conflict && manifest(restored) == restored_before && manifest(archive) == archived_before,
              "typed ID conflict, stable post-admission restore and source archive");
        std::cout << "typed ID conflict; exact restore and archive unchanged" << std::endl;
        report("restore-and-80-exact-replays", t);
        storage(work, "restore-peak");

        // After the full checkpoint, produce a fresh active WAL and cancel
        // at the first actually merged output chunk.
        later.push_back(submit(live, 120));
        check(D::health(live).wal_segments == 1, "fresh single active WAL");
        const auto live_final = D::committed_version(live);
        const auto final_before = manifest(live);
        std::stop_source cancel;
        cancellation = &cancel;
        saw_chunk = false;
        bool cancelled = false;
        {
            HookReset reset;
            triplebit::detail::recovery_test_hook = [](Stage stage) {
                if (stage == Stage::DatasetCopyWalCheckpoint) { saw_chunk = true; cancellation->request_stop(); }
            };
            try { (void)D::backup_with_archive_id(live, bad_target, live_final, {}, cancel.get_token()); }
            catch (const std::runtime_error& e) { cancelled = std::string_view(e.what()) == "query cancelled"; }
        }
        cancellation = nullptr;
        check(cancelled && saw_chunk && cancel.stop_requested(), "copy cancelled during real private checkpoint output");
        no_stage(work, bad_target);
        check(manifest(live) == final_before, "cancelled copy exact source");

        const auto head = read(live / "HEAD");
        std::vector<fs::path> wals;
        for (const auto& entry : fs::directory_iterator(live))
            if (entry.path().extension() == ".txn" && head.find(entry.path().filename().string()) != std::string::npos)
                wals.push_back(entry.path());
        check(wals.size() == 1, "exact active WAL path from private HEAD");
        const auto wal = wals.front();
        const auto wal_offset = fs::file_size(wal) - 1;
        const auto prior = flip(wal, wal_offset);
        try {
            const auto damaged = manifest(live);
            expect_failure("active-wal-checksum", "checksum mismatch", [&] { (void)D::backup_with_archive_id(live, bad_target, live_final); });
            no_stage(work, bad_target);
            check(manifest(live) == damaged, "corrupt active WAL untouched by refusal");
        } catch (...) { flip(wal, wal_offset, prior); throw; }
        flip(wal, wal_offset, prior);
        check(manifest(live) == final_before, "original WAL bytes restored");

        std::vector<fs::path> components;
        for (const auto& entry : fs::directory_iterator(archive))
            if (entry.path().extension() == ".tb") components.push_back(entry.path());
        check(components.size() == 1, "single archived component");
        const auto graph = components.front();
        std::uint64_t base_end = 0;
        {
            // v5's checked footer begins 124 bytes before EOF. Damage only
            // the sequential payload checksum, not catalog identity/layout.
            const auto size = fs::file_size(graph);
            check(size > 124, "large archive");
            std::ifstream f(graph, std::ios::binary);
            f.seekg(size - 124);
            for (unsigned i = 0; i < 8; ++i) {
                char byte{};
                check(bool(f.get(byte)), "read archive footer offset");
                base_end |= std::uint64_t(static_cast<unsigned char>(byte)) << (8*i);
            }
            check(base_end >= 4 && base_end < size - 124, "archive sequential payload range");
        }
        const auto offset = base_end - 1;
        const auto original = flip(graph, offset);
        try {
            const auto damaged = manifest(archive);
            expect_failure("archive-component-checksum", "checksum mismatch", [&] {
                (void)D::restore_with_receipt(archive, bad_target, pinned.archive_id);
            });
            no_stage(work, bad_target);
            check(manifest(archive) == damaged, "corrupt archive untouched by refusal");
        } catch (...) { flip(graph, offset, original); throw; }
        flip(graph, offset, original);
        check(manifest(archive) == archived_before && manifest(restored) == restored_before,
              "archive restored to exact bytes, prior restored target unchanged");
        check(D::verify_graph_with_count(live, "", live_final).triples == base.triples + 121,
              "exact final live count after corruption/cancellation");
        for (const auto& e : early) match(D::recorded_write(live, e.key), e);
        for (const auto& e : active) match(D::recorded_write(live, e.key), e);
        for (const auto& e : later) match(D::recorded_write(live, e.key), e);
        report("cancellation-corruption-and-final-verification", t);
        std::ofstream model(work / "pinned-additions.nq");
        for (unsigned i=0; i<80; ++i) model << row(i) << '\n';
        std::ofstream final_model(work / "live-additions.nq");
        for (unsigned i=0; i<121; ++i) final_model << row(i) << '\n';
        std::ofstream tokens(work / "tokens.txt");
        tokens << base.version << '\n' << restored_receipt.restored_version << '\n' << live_final << '\n';
        model.close(); final_model.close(); tokens.close();
        check(bool(model) && bool(final_model) && bool(tokens), "write exact model evidence");
        std::cout << "pinned_triples=" << base.triples+80 << " live_triples=" << base.triples+121
                  << " archived_receipts=80 live_receipts=121" << std::endl;
        report("complete-native-soak", start);
        storage(work, "final-storage");
        return 0;
    } catch (const std::exception& e) { std::cerr << "soak: " << e.what() << std::endl; return 1; }
}
