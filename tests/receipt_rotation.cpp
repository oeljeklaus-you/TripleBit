// NONLAUNCHABLE diagnostic-only source draft; no runtime permission.
#include "triplebit.hpp"
#include "storage/recovery_test.hpp"

#include <chrono>
#include <cerrno>
#include <cstdio>
#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <fcntl.h>
#include <future>
#include <fstream>
#include <iterator>
#include <iostream>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <sys/file.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>

using namespace triplebit;
using detail::RecoveryStage;
namespace fs = std::filesystem;

void require(bool condition, const char* reason) {
    if (!condition) throw std::runtime_error(reason);
}

// Diagnostic-only markers: one best-effort stderr write, no retry, no polling,
// no altered wait flags or result, and errno preserved. Existing 120s CTest
// timeout remains the sole deadline. A marker adds observational overhead;
// this run must never replace the failed stock result or prove a flake.
void diag_bytes(const char* bytes, std::size_t count) noexcept {
    const int saved = errno;
    const auto ignored = ::write(STDERR_FILENO, bytes, count);
    (void)ignored;
    errno = saved;
}
template<std::size_t N>
void diag_phase(const char (&text)[N]) noexcept { diag_bytes(text, N - 1); }

pid_t diag_waitpid(const char* label, pid_t child, int* status, int flags) noexcept {
    const int before_errno = errno;
    char buf[192];
    int n = std::snprintf(buf, sizeof(buf), "ROT_DIAG WAIT_BEGIN %s child=%lld flags=%d\n",
                          label, static_cast<long long>(child), flags);
    if (n > 0 && static_cast<std::size_t>(n) < sizeof(buf)) diag_bytes(buf, static_cast<std::size_t>(n));
    const auto start = std::chrono::steady_clock::now();
    errno = before_errno;
    const auto ret = ::waitpid(child, status, flags);
    const int after_errno = errno;
    const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now() - start).count();
    n = std::snprintf(buf, sizeof(buf),
        "ROT_DIAG WAIT_END %s child=%lld ret=%lld raw_status=%d errno=%d elapsed_ns=%lld\n",
        label, static_cast<long long>(child), static_cast<long long>(ret),
        ret > 0 && status ? *status : -1, ret < 0 ? after_errno : 0,
        static_cast<long long>(elapsed));
    if (n > 0 && static_cast<std::size_t>(n) < sizeof(buf)) diag_bytes(buf, static_cast<std::size_t>(n));
    errno = after_errno;
    return ret;
}

struct Scratch {
    fs::path root;
    Scratch() {
        auto name = (fs::temp_directory_path() / "triplebit-rotation-XXXXXX").string();
        auto* created = ::mkdtemp(name.data());
        if (!created) throw std::runtime_error("cannot create scratch directory");
        root = created;
    }
    ~Scratch() { std::error_code ignored; fs::remove_all(root, ignored); }
};

auto write(const fs::path& live, const std::string& key, const std::string& digest,
           const std::string& text, const std::string& version) {
    std::istringstream input(text);
    return DatasetStore::update_recorded_at(live, input, key, digest, version);
}

bool exists(const fs::path& live, std::string query) {
    std::istringstream input(query);
    return DatasetStore::open(live).ask(parse_query(input));
}

struct Prepared {
    std::string version, archive_id, segment_id;
    fs::path backup, candidate;
};

Prepared prepare(const fs::path& root, const fs::path& live, const std::string& name) {
    const auto version = DatasetStore::committed_version(live);
    const auto backup = root/(name+"-archive");
    const auto candidate = root/(name+"-candidate");
    const auto receipt = DatasetStore::backup_with_archive_id(live, backup, version);
    const auto segment = DatasetStore::stage_write_receipt_segment(
        live, version, backup, receipt.archive_id, candidate);
    return {version, receipt.archive_id, segment.segment_id, backup, candidate};
}

auto rotate(const fs::path& live, const Prepared& input) {
    return DatasetStore::rotate_write_receipts(live, input.version, input.backup,
                                               input.archive_id, input.candidate, input.segment_id);
}

thread_local RecoveryStage target;
void stop_at(RecoveryStage stage){
    if(stage!=target) return;
    // Child-side marker uses only static strings and write before unchanged SIGSTOP.
    switch(stage){
    case RecoveryStage::DatasetReceiptSegmentStaged: diag_phase("ROT_DIAG CHILD_BOUNDARY receipt-staged\n"); break;
    case RecoveryStage::DatasetReceiptCompactionStaged: diag_phase("ROT_DIAG CHILD_BOUNDARY compaction-staged\n"); break;
    case RecoveryStage::DatasetBeforePublish: diag_phase("ROT_DIAG CHILD_BOUNDARY before-publish\n"); break;
    case RecoveryStage::DatasetPublished: diag_phase("ROT_DIAG CHILD_BOUNDARY published\n"); break;
    default: diag_phase("ROT_DIAG CHILD_BOUNDARY other\n"); break;
    }
    ::raise(SIGSTOP);
}

void kill_on(const fs::path& live, const Prepared& input, RecoveryStage stage) {
    const auto child = ::fork();
    require(child >= 0, "fork");
    if (child == 0) {
        target = stage;
        detail::recovery_test_hook=stop_at;
        diag_phase("ROT_DIAG CHILD_ENTER rotate\n");
        try { rotate(live,input); ::_exit(12); }
        catch (...) { ::_exit(13); }
    }
    int status = 0;
    require(diag_waitpid("kill.stop",child,&status,WUNTRACED)==child && WIFSTOPPED(status),"child missed crash boundary");
    require(::kill(child,SIGKILL)==0,"kill");
    require(diag_waitpid("kill.reap",child,&status,0)==child && WIFSIGNALED(status) &&
            WTERMSIG(status)==SIGKILL,"child was not killed");
}

void race(const fs::path& live, const Prepared& input) {
    const auto child = ::fork();
    require(child >= 0,"fork race");
    if (child==0) {
        target=RecoveryStage::DatasetReceiptSegmentStaged;
        detail::recovery_test_hook=stop_at;
        diag_phase("ROT_DIAG CHILD_ENTER rotate\n");
        try { rotate(live,input); ::_exit(12); }
        catch(const StaleDatasetVersion&) { ::_exit(0); }
        catch(...) { ::_exit(13); }
    }
    int status=0;
    require(diag_waitpid("race.stop",child,&status,WUNTRACED)==child && WIFSTOPPED(status),"race boundary not witnessed");
    try {
        std::istringstream insert("INSERT DATA { <urn:race> <urn:p> <urn:o> }");
        diag_phase("ROT_DIAG race-parent-write-begin\n");
        auto tx=DatasetStore::begin(live); tx.apply_sparql(insert); tx.commit();
        diag_phase("ROT_DIAG race-parent-write-end\n");
        const auto current=DatasetStore::write_receipt_usage(live);
        require(current.version!=input.version && current.used==1,"racing write not committed");
    } catch(...) {
        ::kill(child,SIGKILL); diag_waitpid("race.cleanup",child,&status,0); throw;
    }
    require(::kill(child,SIGCONT)==0,"resume");
    require(diag_waitpid("race.resume_reap",child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==0,"did not refuse stale rotation");
    require(DatasetStore::write_receipt_segment_status(live).segment_ids.empty(),"stale rotation bound");
    require(exists(live,"ASK { <urn:race> <urn:p> <urn:o> }"),"racing write lost");
}

void replaced_root(const fs::path& root, const fs::path& live, const Prepared& input) {
    auto held=root/"held-live";
    const auto child=::fork();
    require(child>=0,"fork replacement");
    if(child==0) {
        target=RecoveryStage::DatasetReceiptSegmentStaged;
        detail::recovery_test_hook=stop_at;
        diag_phase("ROT_DIAG CHILD_ENTER rotate\n");
        try { rotate(live,input); ::_exit(12); }
        catch(const std::runtime_error& error) {
            ::_exit(std::string(error.what())=="receipt rotation directory was replaced" ? 0 : 13);
        }
        catch(...) { ::_exit(14); }
    }
    int answer=0;
    require(diag_waitpid("replacement.stop",child,&answer,WUNTRACED)==child && WIFSTOPPED(answer),"replacement boundary not witnessed");
    try {
        diag_phase("ROT_DIAG replacement-copy-begin\n");
        fs::rename(live,held);
        fs::copy(held,live,fs::copy_options::recursive);
        diag_phase("ROT_DIAG replacement-copy-end\n");
        require(DatasetStore::committed_version(live)==input.version,"replacement fixture token mismatch");
    } catch(...) {
        ::kill(child,SIGKILL); diag_waitpid("replacement.cleanup",child,&answer,0); throw;
    }
    require(::kill(child,SIGCONT)==0,"resume replacement");
    require(diag_waitpid("replacement.resume_reap",child,&answer,0)==child && WIFEXITED(answer) && WEXITSTATUS(answer)==0,
            "replacement directory not refused");
    for(const auto& path : {live,held}) {
        auto status=DatasetStore::write_receipt_segment_status(path);
        require(status.segment_ids.empty() && status.usage.used==1 &&
                status.usage.version==input.version,"replacement modified catalog");
    }
    fs::remove_all(live);
    fs::rename(held,live);
}

// Hold the same directory flock as a real publisher. Wait for the actual
// staged boundary in the worker, then stop it while the independent owner
// still holds the lock. Always release before joining, including on failure,
// so a regression cannot hang the test indefinitely.
thread_local std::promise<void>* staged_signal = nullptr;
void signal_staged(RecoveryStage stage) {
    if (stage == target) staged_signal->set_value();
}

template<class Operation>
bool cancel_while_waiting(const fs::path& live, RecoveryStage stage, Operation operation) {
    using namespace std::chrono_literals;
    const int fd = ::open(live.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    require(fd >= 0, "open held publication directory");
    struct Lock {
        int fd;
        ~Lock() { release(); }
        void release() { if (fd >= 0) { ::close(fd); fd = -1; } }
    } lock{fd};
    require(::flock(fd, LOCK_EX) == 0, "hold publication lock");
    std::stop_source source;
    std::promise<void> staged;
    auto reached = staged.get_future();
    auto result = std::async(std::launch::async, [&] {
        target = stage;
        staged_signal = &staged;
        detail::recovery_test_hook = signal_staged;
        try { operation(source.get_token()); }
        catch (const std::runtime_error& e) { return std::string_view(e.what()) == "query cancelled"; }
        return false;
    });
    const bool saw_stage = reached.wait_for(10s) == std::future_status::ready;
    // An already completed operation is not a lock-wait cancellation test.
    const bool waiting = saw_stage && result.wait_for(100ms) == std::future_status::timeout;
    source.request_stop();
    const bool released_while_held = result.wait_for(2s) == std::future_status::ready;
    lock.release();
    const bool cancelled = result.get();
    require(saw_stage && waiting && cancelled, "did not witness staged cancellation");
    return released_while_held;
}

thread_local std::stop_source* published_stop = nullptr;
void stop_after_publish(RecoveryStage stage) {
    if (stage == RecoveryStage::DatasetPublished) published_stop->request_stop();
}

template<class Operation>
auto cancel_after_commit(Operation operation) {
    std::stop_source source;
    published_stop = &source;
    detail::recovery_test_hook = stop_after_publish;
    struct Reset { ~Reset() { detail::recovery_test_hook = nullptr; published_stop = nullptr; } } reset;
    auto result = operation(source.get_token());
    require(source.stop_requested(), "did not witness committed cancellation boundary");
    return result;
}

void cancellation_at_publish_lock(const fs::path& root) {
    const auto live = root / "cancel-live";
    DatasetStore::create(live, Dataset{Store{}});
    DatasetStore::enable_fenced_receipts(live, DatasetStore::committed_version(live));
    const std::string id1(32, '1'), id2(32, '2'), digest(64, 'a');
    const std::string query = "INSERT DATA { <urn:cancel> <urn:p> <urn:o> }";
    const auto receipt = write(live, id1, digest, query, DatasetStore::committed_version(live));
    const auto matches = [&](std::string_view id, const DatasetStore::RecordedWrite& expected) {
        const auto actual = DatasetStore::recorded_write(live, id);
        return actual && actual->digest == expected.digest &&
            actual->previous_version == expected.previous_version &&
            actual->committed_version == expected.committed_version &&
            actual->changes.inserted == expected.changes.inserted &&
            actual->changes.deleted == expected.changes.deleted;
    };
    const auto head_bytes = [&] {
        std::ifstream file(live / "HEAD", std::ios::binary);
        require(static_cast<bool>(file), "read cancellation catalog");
        return std::string(std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>());
    };
    const auto exact_graph = [&] {
        return DatasetStore::verify(live) == 1 &&
            DatasetStore::verify_graph_with_count(live, "").triples == 1 &&
            exists(live, "ASK { <urn:cancel> <urn:p> <urn:o> }");
    };
    const auto first = prepare(root, live, "cancel-first");
    auto head_before = head_bytes();
    auto before = DatasetStore::write_receipt_segment_status(live);
    const bool rotation_cancelled = cancel_while_waiting(live, RecoveryStage::DatasetReceiptSegmentStaged,
        [&](std::stop_token stop) {
            DatasetStore::rotate_write_receipts(live, first.version, first.backup,
                first.archive_id, first.candidate, first.segment_id, stop);
        });
    auto after = DatasetStore::write_receipt_segment_status(live);
    require(after.usage.version == before.usage.version && after.usage.used == 1 &&
            after.segment_ids.empty() && head_bytes() == head_before &&
            matches(id1, receipt) && exact_graph(), "cancelled rotation altered data or receipt capacity");
    // Retry the exact candidate and then publish a second cold generation.
    const auto retried = cancel_after_commit([&](std::stop_token stop) {
        return DatasetStore::rotate_write_receipts(live, first.version, first.backup,
            first.archive_id, first.candidate, first.segment_id, stop);
    });
    require(retried.rotated_receipts == 1 && retried.usage.used == 0, "rotation retry failed");
    const auto second_receipt = write(live, id2, digest, query, DatasetStore::committed_version(live));
    require(rotate(live, prepare(root, live, "cancel-second")).cold_segments == 2, "second rotation failed");
    before = DatasetStore::write_receipt_segment_status(live);
    head_before = head_bytes();
    const bool compaction_cancelled = cancel_while_waiting(live, RecoveryStage::DatasetReceiptCompactionStaged,
        [&](std::stop_token stop) {
            DatasetStore::compact_write_receipt_segments(live, before.usage.version, stop);
        });
    after = DatasetStore::write_receipt_segment_status(live);
    require(after.usage.version == before.usage.version && after.usage.used == 0 &&
            after.segment_ids == before.segment_ids && after.archived_receipts == 2 &&
            head_bytes() == head_before && matches(id1, receipt) &&
            matches(id2, second_receipt) && exact_graph(), "cancelled compaction altered data or receipts");
    const auto compacted = cancel_after_commit([&](std::stop_token stop) {
        return DatasetStore::compact_write_receipt_segments(live, before.usage.version, stop);
    });
    require(compacted.segments_after == 1 && compacted.merged_receipts == 2 && exact_graph(), "compaction retry failed");
    // Vacuum must not be blocked by a leaked reader pin after either cancellation.
    DatasetStore::vacuum(live);
    require(matches(id1, receipt) &&
            matches(id2, second_receipt),
            "retry and vacuum lost an original receipt");
    std::cout << "Cancellation while publication lock held: rotation=" << rotation_cancelled
              << ", compaction=" << compaction_cancelled << std::endl;
    require(rotation_cancelled && compaction_cancelled, "receipt maintenance ignored stop while publication lock held");
}

void verify_limit(const fs::path& root) {
    diag_phase("ROT_DIAG phase-limit-start\n");
    const auto live=root/"limit-live";
    DatasetStore::create(live,Dataset{Store{}});
    DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
    auto id=[](unsigned n) {
        std::ostringstream hex; hex<<std::hex<<std::setw(32)<<std::setfill('0')<<n; return hex.str();
    };
    for(unsigned n=1;n<=65;++n) {
        if(n==1||n==16||n==32||n==48||n==64||n==65) {
            char buf[80]; const int len=std::snprintf(buf,sizeof(buf),"ROT_DIAG limit-rotation-next=%u\n",n);
            if(len>0 && static_cast<std::size_t>(len)<sizeof(buf)) diag_bytes(buf,static_cast<std::size_t>(len));
        }
        const auto before=DatasetStore::committed_version(live);
        write(live,id(n),std::string(64,'a'),"INSERT DATA { <urn:limit> <urn:p> <urn:o> }",before);
        const auto input=prepare(root,live,"limit-"+std::to_string(n));
        if(n<=64) {
            auto result=rotate(live,input);
            require(result.cold_segments==n && result.usage.used==0,"cold segment capacity count");
        } else {
            bool refused=false;
            try { rotate(live,input); } catch(const std::length_error&) { refused=true; }
            auto status=DatasetStore::write_receipt_segment_status(live);
            require(refused && status.segment_ids.size()==64 && status.usage.used==1 &&
                    status.usage.version==input.version,"cold limit modified catalog");
        }
        fs::remove_all(input.candidate);fs::remove_all(input.backup);
    }
    for(unsigned n=1;n<=65;++n)
        require(DatasetStore::recorded_write(live,id(n)).has_value(),"capacity lost a historical receipt");
    std::cout<<"64 cold generations retained; 65th rotation refused without losing the active receipt\n";
    auto status=DatasetStore::write_receipt_segment_status(live);
    require(status.segment_limit==64 && status.archived_receipts==64 &&
            status.entries_per_segment_limit==4096 && status.usage.limit==1024,"capacity status");
    // A cold-segment ceiling is independent of active slots. New recorded
    // IDs are still writable until active quota fills; never silently evict.
    diag_phase("ROT_DIAG limit-fill-active-start\n");
    for(unsigned n=66;n<=1088;++n)
        write(live,id(n),std::string(64,'a'),"INSERT DATA { <urn:limit> <urn:p> <urn:o> }",
              DatasetStore::committed_version(live));
    diag_phase("ROT_DIAG limit-fill-active-end\n");
    status=DatasetStore::write_receipt_segment_status(live);
    require(status.segment_ids.size()==64 && status.usage.used==1024 && status.archived_receipts==64,
            "active and cold capacity counters");
    const auto old=DatasetStore::recorded_write(live,id(1));
    require(old.has_value(),"missing cold at active limit");
    auto replay=write(live,id(1),std::string(64,'a'),"INSERT DATA { <urn:limit> <urn:p> <urn:o> }",old->previous_version);
    require(replay.committed_version==old->committed_version &&
            DatasetStore::committed_version(live)==status.usage.version,"cold replay should succeed at both limits");
    const auto refuse_fresh=[&] {
        const auto prior=DatasetStore::committed_version(live);
        bool rejected=false;
        try { write(live,id(1089),std::string(64,'a'),"INSERT DATA { <urn:limit> <urn:p> <urn:o> }",prior); }
        catch(const std::length_error&) { rejected=true; }
        require(rejected && DatasetStore::committed_version(live)==prior &&
                !DatasetStore::recorded_write(live,id(1089)),"full active quota admitted an ID");
    };
    refuse_fresh();
    // Ordinary graph edits do not consume a recorded-write receipt.
    { auto tx=DatasetStore::begin(live);
      std::istringstream edit("INSERT DATA { <urn:ordinary-at-limit> <urn:p> <urn:o> }");
      tx.apply_sparql(edit); require(tx.commit().inserted==1,"ordinary write at limit"); }
    require(exists(live,"ASK { <urn:ordinary-at-limit> <urn:p> <urn:o> }"),"ordinary write lost");
    status=DatasetStore::write_receipt_segment_status(live);
    require(status.usage.used==1024 && status.archived_receipts==64,"ordinary edit changed quotas");
    const auto compacted=DatasetStore::compact_write_receipt_segments(live,status.usage.version);
    require(compacted.segments_before==64 && compacted.segments_after==1 &&
            compacted.merged_receipts==64 && compacted.usage.used==1024,"capacity compaction");
    refuse_fresh(); // freeing a cold segment slot is not freeing an active slot
    auto resumed=prepare(root,live,"post-compaction");
    require(rotate(live,resumed).cold_segments==2,"rotation did not resume");
    write(live,id(1089),std::string(64,'a'),"INSERT DATA { <urn:limit> <urn:p> <urn:o> }",
          DatasetStore::committed_version(live));
    status=DatasetStore::write_receipt_segment_status(live);
    require(status.archived_receipts==1088 && status.usage.used==1,"post-rotation usage");
    const auto checked=DatasetStore::preflight_write_receipt_rotation(live,status.usage.version);
    require(checked.usage.version==status.usage.version && checked.usage.used==1 &&
            checked.verified_pages==1 && checked.verified_inline==0 &&
            checked.permanent_reader_lock,"post-rotation preflight differs");
    require(DatasetStore::committed_version(live)==status.usage.version,
            "preflight changed the catalog");
    for(unsigned n=1;n<=1089;++n)
        require(DatasetStore::recorded_write(live,id(n)).has_value(),"compaction/rotation lost historical receipt");
    std::cout<<"Both quotas enforced independently; old replay and ordinary writes succeed, new IDs refused only at active limit; compaction/rotation preserved all 1089 receipts\n";
}

void compact_crashes(const fs::path& root) {
    diag_phase("ROT_DIAG phase-compact-crashes-start\n");
    auto live=root/"compact-live";
    DatasetStore::create(live,Dataset{Store{}});
    DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
    const std::string text="INSERT DATA { <urn:compact> <urn:p> <urn:o> }",digest(64,'a');
    std::vector<DatasetStore::RecordedWrite> known;
    for(unsigned n=1;n<=3;++n) {
        known.push_back(write(live,std::string(32,'a'+n),digest,text,DatasetStore::committed_version(live)));
        if(n<3) rotate(live,prepare(root,live,"compact-"+std::to_string(n)));
    }
    auto original=DatasetStore::write_receipt_segment_status(live);
    auto launch=[&](RecoveryStage stage) {
        auto child=::fork();
        require(child>=0,"fork compaction");
        if(child==0) {
            target=stage;
            detail::recovery_test_hook=stop_at;
            diag_phase("ROT_DIAG CHILD_ENTER compaction\n");
            try { DatasetStore::compact_write_receipt_segments(live,original.usage.version); ::_exit(12); }
            catch(const StaleDatasetVersion&) { ::_exit(0); }
            catch(...) { ::_exit(13); }
        }
        int answer=0;
        require(diag_waitpid("compact.stop",child,&answer,WUNTRACED)==child && WIFSTOPPED(answer),"compaction boundary not witnessed");
        return child;
    };
    auto child=launch(RecoveryStage::DatasetReceiptCompactionStaged);
    try {
        known.push_back(write(live,std::string(32,'e'),digest,text,original.usage.version));
    } catch(...) { ::kill(child,SIGKILL);int code;diag_waitpid("compact.cleanup",child,&code,0);throw; }
    int answer=0;
    require(::kill(child,SIGCONT)==0 && diag_waitpid("compact.resume_reap",child,&answer,0)==child &&
            WIFEXITED(answer) && WEXITSTATUS(answer)==0,"compaction stale race");
    original=DatasetStore::write_receipt_segment_status(live);
    require(original.segment_ids.size()==2 && original.usage.used==2,"racing recorded write lost");
    for(auto stage : {RecoveryStage::DatasetReceiptCompactionStaged,RecoveryStage::DatasetBeforePublish,
                      RecoveryStage::DatasetPublished}) {
        child=launch(stage);
        require(::kill(child,SIGKILL)==0 && diag_waitpid("compact.kill_reap",child,&answer,0)==child &&
                WIFSIGNALED(answer) && WTERMSIG(answer)==SIGKILL,"compaction crash");
        auto status=DatasetStore::write_receipt_segment_status(live);
        const bool after=stage==RecoveryStage::DatasetPublished;
        require(status.usage.used==2 && status.segment_ids.size()==(after?1:2) &&
                (status.usage.version!=original.usage.version)==after,"compaction crash catalog outcome");
    }
    auto compacted=DatasetStore::write_receipt_segment_status(live);
    auto unchanged=DatasetStore::compact_write_receipt_segments(live,compacted.usage.version);
    require(unchanged.previous_version==unchanged.usage.version && unchanged.merged_receipts==0 &&
            unchanged.segments_before==1 && unchanged.segments_after==1,"no-op compaction mutated");
    bool stale=false;
    try { DatasetStore::compact_write_receipt_segments(live,original.usage.version); }
    catch(const StaleDatasetVersion&) { stale=true; }
    require(stale,"old compaction token accepted");
    auto backup=root/"compact-portable", restored=root/"compact-restored";
    DatasetStore::vacuum(live);
    DatasetStore::backup(live,backup);
    DatasetStore::restore(backup,restored);
    fs::remove_all(live);fs::remove_all(backup);
    for(unsigned n=0;n<known.size();++n) {
        const auto key=std::string(32,'b'+n);
        auto old=DatasetStore::recorded_write(restored,key);
        require(old && old->committed_version==known[n].committed_version &&
                old->digest==known[n].digest && old->previous_version==known[n].previous_version &&
                old->changes.inserted==known[n].changes.inserted,"compacted portable receipt differs");
    }
    require(exists(restored,"ASK { <urn:compact> <urn:p> <urn:o> }"),"compacted restored RDF differs");
    std::cout<<"Compaction: three SIGKILL boundaries, concurrent recorded write, exact replay bindings, no-op and portable restore passed\n";
}

int main() try {
    diag_phase("ROT_DIAG phase-cancellation-start\n");
    Scratch scratch;
    cancellation_at_publish_lock(scratch.root);
    diag_phase("ROT_DIAG phase-cancellation-end\n");
    auto live=scratch.root/"live";
    DatasetStore::create(live,Dataset{Store{}});
    const auto policy=DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
    const std::string key(32,'a'),digest(64,'b'),query="INSERT DATA { <urn:initial> <urn:p> <urn:o> }";
    const auto receipt=write(live,key,digest,query,policy.usage.version);
    require(receipt.changes.inserted==1,"initial receipt");
    auto first=prepare(scratch.root,live,"first");
    diag_phase("ROT_DIAG phase-race-start\n");
    race(live,first);
    diag_phase("ROT_DIAG phase-race-end\n");
    first=prepare(scratch.root,live,"race-retry");
    diag_phase("ROT_DIAG phase-replacement-start\n");
    replaced_root(scratch.root,live,first);
    diag_phase("ROT_DIAG phase-replacement-end\n");
    for(auto stage : {RecoveryStage::DatasetReceiptSegmentStaged,RecoveryStage::DatasetBeforePublish}) {
        kill_on(live,first,stage);
        auto status=DatasetStore::write_receipt_segment_status(live);
        require(status.segment_ids.empty() && status.usage.used==1 &&
                status.usage.version==first.version,"early kill modified catalog");
        require(DatasetStore::recorded_write(live,key)->digest==digest,"early kill lost receipt");
    }
    kill_on(live,first,RecoveryStage::DatasetPublished);
    diag_phase("ROT_DIAG phase-crash-boundaries-end\n");
    auto published=DatasetStore::write_receipt_segment_status(live);
    require(published.segment_ids==std::vector<std::string>{first.segment_id} &&
            published.usage.used==0 && published.usage.version!=first.version,"late kill missing published catalog");
    bool stale=false;
    try { rotate(live,first); } catch(const StaleDatasetVersion&) { stale=true; }
    require(stale,"lost reply retry was not stale");
    auto replay=write(live,key,digest,query,receipt.previous_version);
    require(replay.committed_version==receipt.committed_version &&
            DatasetStore::committed_version(live)==published.usage.version,"cold replay changed HEAD");
    bool mismatch=false;
    try { write(live,key,std::string(64,'c'),query,published.usage.version); }
    catch(const std::invalid_argument&) { mismatch=true; }
    require(mismatch,"changed payload accepted");
    diag_phase("ROT_DIAG phase-main-vacuum-start\n");
    DatasetStore::vacuum(live);
    diag_phase("ROT_DIAG phase-main-vacuum-end\n");
    require(DatasetStore::write_receipt_segment_status(live).segment_ids==published.segment_ids,"vacuum lost archive");
    const auto next=write(live,std::string(32,'b'),std::string(64,'d'),
        "INSERT DATA { <urn:next> <urn:p> <urn:o> }",published.usage.version);
    const auto second=prepare(scratch.root,live,"second");
    const auto rotated=rotate(live,second);
    require(rotated.rotated_receipts==1 && rotated.cold_segments==2 && rotated.usage.used==0,"second generation failed");
    require(DatasetStore::recorded_write(live,key)->committed_version==receipt.committed_version,"first generation lost");
    require(DatasetStore::recorded_write(live,std::string(32,'b'))->committed_version==next.committed_version,"second generation lost");
    diag_phase("ROT_DIAG phase-main-backup-restore-start\n");
    auto portable=scratch.root/"portable", restored=scratch.root/"restored";
    DatasetStore::backup(live,portable);
    DatasetStore::restore(portable,restored);
    fs::remove_all(live);
    fs::remove_all(portable);
    auto rs=DatasetStore::write_receipt_segment_status(restored);
    require(rs.segment_ids==std::vector<std::string>{first.segment_id,second.segment_id},"restore lost cold refs");
    require(exists(restored,"ASK { <urn:initial> <urn:p> <urn:o> . <urn:race> <urn:p> <urn:o> . <urn:next> <urn:p> <urn:o> }"),"restore RDF differs");
    require(DatasetStore::recorded_write(restored,key)->digest==digest,"restore lost receipt");
    auto historical=scratch.root/"historical";
    DatasetStore::restore(first.backup,historical);
    bool refused=false;
    try { write(historical,std::string(32,'b'),std::string(64,'d'),
                "INSERT DATA { <urn:next> <urn:p> <urn:o> }",next.previous_version); }
    catch(const StaleDatasetVersion&) { refused=true; }
    require(refused && !DatasetStore::recorded_write(historical,std::string(32,'b')),"historical restoration admitted later request");
    std::cout<<"3 real SIGKILL boundaries, one witnessed concurrent write, replaced root refused, cold replay, two generations, portable and historical restore passed\n";
    diag_phase("ROT_DIAG phase-main-backup-restore-end\n");
    verify_limit(scratch.root);
    diag_phase("ROT_DIAG phase-limit-end\n");
    compact_crashes(scratch.root);
    diag_phase("ROT_DIAG phase-compact-crashes-end\n");
    return 0;
} catch(const std::exception& failure) {
    std::cerr<<failure.what()<<'\n';return 1;
}
