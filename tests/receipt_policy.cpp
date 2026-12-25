#include "triplebit.hpp"
#include "storage/recovery_test.hpp"
#include <functional>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <filesystem>
#include <sstream>
#include <iostream>
using namespace triplebit;
void require(bool ok) { if (!ok) throw std::runtime_error("receipt policy condition failed"); }
namespace {
using Stage = detail::RecoveryStage;
constexpr std::size_t workspace = 1024 * 1024;
const std::string request_id(32, 'd'), digest(64, 'b'), other_digest(64, 'c');
const std::string seed_id(32, 'a');
const std::string initial = "INSERT DATA { <urn:seed> <urn:p> <urn:o> }";
const std::string pending = "INSERT DATA { <urn:pending> <urn:p> <urn:o> }";
const std::string competing = "INSERT DATA { <urn:competing> <urn:p> <urn:o> }";

std::string head_bytes(const std::filesystem::path& root) {
    std::ifstream file(root / "HEAD", std::ios::binary);
    require(static_cast<bool>(file));
    return {std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>()};
}

bool ask(const std::filesystem::path& root, std::string_view triple) {
    std::istringstream query("ASK { " + std::string(triple) + " }");
    return DatasetStore::open(root).ask(parse_query(query));
}

bool matches(const DatasetStore::RecordedWrite& actual, const DatasetStore::RecordedWrite& expected) {
    return actual.digest == expected.digest && actual.previous_version == expected.previous_version &&
           actual.committed_version == expected.committed_version &&
           actual.changes.inserted == expected.changes.inserted &&
           actual.changes.deleted == expected.changes.deleted;
}

thread_local std::function<void()> competing_write;
thread_local bool bounded_hook = true;
thread_local unsigned lookups = 0;
void race_hook(Stage stage) {
    // Bounded DATA races after both WAL and replacement receipt page/HEAD
    // staged. For eager DATA, the second (transaction-pinned) lookup is
    // after admission, without HEAD's shared lock from the first lookup.
    const bool trigger = bounded_hook ? stage == Stage::DatasetRecordedHeadStaged :
        stage == Stage::DatasetReceiptLookupComplete && ++lookups == 2;
    if (trigger) {
        detail::recovery_test_hook = nullptr;
        competing_write();
    }
}

struct Hook {
    explicit Hook(bool bounded, std::function<void()> action) {
        competing_write = std::move(action);
        bounded_hook = bounded;
        lookups = 0;
        detail::recovery_test_hook = race_hook;
    }
    ~Hook() {
        detail::recovery_test_hook = nullptr;
        competing_write = {};
    }
};

enum class Outcome { Stale, Conflict, Replay, Mismatch, Wrong };

bool authoritative_fence_race(const std::filesystem::path& root, bool bounded,
                               bool fenced, bool protected_policy, Outcome expected,
                               bool same_id = false, bool same_digest = false) {
    DatasetStore::create(root, Dataset{Store{}});
    if (protected_policy)
        DatasetStore::enable_fenced_receipts(root, DatasetStore::committed_version(root));
    auto submit = [&](const std::string& text, std::string_view id, std::string_view token,
                      std::string_view fingerprint = digest) {
        std::istringstream body(text);
        if (fenced)
            return DatasetStore::update_recorded_at(root, body, id, fingerprint, token, {}, bounded ? workspace : 0);
        return DatasetStore::update_recorded(root, body, id, fingerprint, {}, bounded ? workspace : 0);
    };
    const auto seed = submit(initial, seed_id, DatasetStore::committed_version(root));
    const auto original = DatasetStore::committed_version(root);
    std::string competing_head;
    std::optional<DatasetStore::RecordedWrite> competing_receipt, observed;
    Outcome result = Outcome::Wrong;
    {
        Hook hook(bounded, [&] {
            // A real independent local, uncoordinated transaction bypasses
            // the recorded API's writer queue but still publishes normally.
            auto tx = DatasetStore::begin(root);
            std::istringstream body(same_id && same_digest ? pending : competing);
            tx.apply_sparql(body);
            if (same_id)
                competing_receipt = tx.commit_recorded(request_id, same_digest ? digest : other_digest);
            else
                require(tx.commit().inserted == 1);
            competing_head = head_bytes(root);
        });
        try {
            observed = submit(pending, request_id, original);
            result = Outcome::Replay;
        } catch (const StaleDatasetVersion& e) {
            if (std::string_view(e.what()) == "recorded write catalog version is stale") result = Outcome::Stale;
        } catch (const RecordedWriteIdConflict&) {
            result = Outcome::Mismatch;
        } catch (const std::runtime_error& e) {
            if (std::string_view(e.what()) == "dataset transaction conflict: head changed after begin") result = Outcome::Conflict;
        }
    }
    // Exact prepublication outcome and the independent writer's catalog.
    require(!competing_head.empty() && head_bytes(root) == competing_head &&
            DatasetStore::committed_version(root) != original && DatasetStore::verify(root) == 1 &&
            DatasetStore::verify_graph_with_count(root, "").triples == 2 &&
            ask(root, "<urn:seed> <urn:p> <urn:o>") &&
            ask(root, same_id && same_digest ? "<urn:pending> <urn:p> <urn:o>" :
                                             "<urn:competing> <urn:p> <urn:o>"));
    const auto saved_seed = DatasetStore::recorded_write(root, seed_id);
    require(saved_seed && matches(*saved_seed, seed));
    const auto saved = DatasetStore::recorded_write(root, request_id);
    if (same_id) {
        require(saved && competing_receipt && matches(*saved, *competing_receipt));
        if (same_digest) require(observed && matches(*observed, *saved));
        else require(!observed && !ask(root, "<urn:pending> <urn:p> <urn:o>"));
    } else {
        require(!saved && !ask(root, "<urn:pending> <urn:p> <urn:o>"));
        // An explicitly stale replay remains rejected with the same
        // diagnostic; a deliberately reviewed new version and new ID work.
        if (fenced) {
            bool refused = false;
            try { submit(pending, request_id, original); }
            catch (const StaleDatasetVersion& e) {
                refused = std::string_view(e.what()) == "recorded write catalog version is stale";
            }
            require(refused && head_bytes(root) == competing_head);
        }
        const std::string fresh_id(32, 'e');
        const auto refreshed = submit(pending, fresh_id, DatasetStore::committed_version(root));
        require(refreshed.changes.inserted == 1 && DatasetStore::verify_graph_with_count(root, "").triples == 3);
        const auto before_replay = head_bytes(root);
        const auto replay = submit(pending, fresh_id, refreshed.previous_version);
        require(matches(replay, refreshed) && head_bytes(root) == before_replay);
    }
    DatasetStore::vacuum(root);
    require(DatasetStore::verify(root) == 1);
    std::cout << root.filename().string() << ": expected=" << static_cast<int>(expected)
              << ", actual=" << static_cast<int>(result) << std::endl;
    return result == expected;
}
} // namespace

int main(int argc,char** argv) {
    require(argc == 2);
    const std::filesystem::path p(argv[1]);
    DatasetStore::create(p, Dataset{Store{}});
    auto tx=DatasetStore::begin(p);
    std::istringstream update("INSERT DATA { <urn:pending> <urn:p> <urn:o> }");
    tx.apply_sparql(update);
    auto old=DatasetStore::write_receipt_policy(p);
    auto promoted=DatasetStore::enable_fenced_receipts(p,old.usage.version);
    require(promoted.require_fenced_receipts);
    bool rejected=false;
    try { tx.commit_recorded(std::string(32,'a'),std::string(64,'b')); }
    catch(const std::invalid_argument& e) {
        rejected=std::string(e.what())=="recorded writes require the original catalog version";
    }
    require(rejected && DatasetStore::write_receipt_usage(p).version==promoted.usage.version);
    require(!DatasetStore::recorded_write(p,std::string(32,'a')));
    std::istringstream allowed("INSERT DATA { <urn:fenced> <urn:p> <urn:o> }");
    auto receipt=DatasetStore::update_recorded_at(p,allowed,std::string(32,'a'),std::string(64,'b'),promoted.usage.version);
    require(receipt.changes.inserted==1);
    std::cout<<"Native pre-activation transaction rejected after policy commit; fenced write succeeds\n";
    const auto parent = p.parent_path();
    bool outcomes = authoritative_fence_race(parent / "bounded-fenced", true, true, true, Outcome::Stale);
    outcomes &= authoritative_fence_race(parent / "eager-fenced", false, true, true, Outcome::Stale);
    outcomes &= authoritative_fence_race(parent / "bounded-unfenced", true, false, false, Outcome::Conflict);
    // Explicit fences also work on an unprotected catalog, where a local
    // transaction can commit a competing receipt without the coordinator.
    outcomes &= authoritative_fence_race(parent / "same-receipt", true, true, false, Outcome::Replay, true, true);
    outcomes &= authoritative_fence_race(parent / "different-receipt", true, true, false, Outcome::Mismatch, true, false);
    require(outcomes);
}
