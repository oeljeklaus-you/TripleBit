#include "storage/receipt_archive.hpp"

#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <sys/wait.h>
#include <signal.h>
#include <poll.h>

namespace {
namespace cold = triplebit::detail::receipt_archive;
namespace page = triplebit::detail::receipt_page;
namespace fs = std::filesystem;

void require(bool ok, const char* reason) {
    if (!ok) throw std::logic_error(reason);
}
template<class F> void reject(F&& call, const char* reason) {
    try { call(); }
    catch (const std::runtime_error&) { return; }
    throw std::logic_error(reason);
}
struct Temp {
    fs::path path;
    Temp() {
        auto name = (fs::temp_directory_path() / "triplebit-receipt-archive-XXXXXX").string();
        if (!::mkdtemp(name.data())) throw std::runtime_error("mkdtemp");
        path = name;
    }
    ~Temp() { std::error_code ignored; fs::remove_all(path, ignored); }
};
std::string id(unsigned n) {
    std::ostringstream s;
    s << std::hex << std::setw(32) << std::setfill('0') << n;
    return s.str();
}
page::Entry entry(unsigned n) {
    return {id(n), {std::string(64, "0123456789abcdef"[n % 16]), "18446744073709551615-40",
                    "18446744073709551615-41", {n, UINT64_MAX - n}}};
}
void expect(const fs::path& root, std::string_view digest, unsigned n) {
    const auto value = cold::lookup(root, digest, id(n));
    require(value && cold::equal(*value, entry(n).receipt), "wrong receipt");
}
std::string contents(const fs::path& path) {
    std::ifstream in(path, std::ios::binary);
    return std::string(std::istreambuf_iterator<char>(in), {});
}
void write(const fs::path& path, std::string_view bytes) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.write(bytes.data(), bytes.size());
    if (!out) throw std::runtime_error("fixture write failed");
}
}

int main() {
    Temp temp;
    // The exact packed representation must distinguish either nibble,
    // both halves and the extrema, and detect an identical full ID.
    cold::VerifiedIds packed(6);
    for (auto key : {std::string(32,'0'), std::string(31,'0')+"1",
                     std::string(16,'0')+"1"+std::string(15,'0'),
                     std::string(1,'1')+std::string(31,'0'), std::string(32,'f')}) packed.add(key);
    require(packed.size()==5 && packed.unique(), "packed IDs must remain exact");
    packed.add(std::string(32,'f'));
    require(!packed.unique(), "duplicate max ID not detected");
    reject([&] { packed.add(std::string(32,'0')); }, "packed verifier exceeded bound");
    cold::VerifiedIds invalid_ids(1);
    reject([&] { invalid_ids.add(std::string(32,'G')); }, "noncanonical hex accepted");
    reject([&] { invalid_ids.add(std::string(31,'0')); }, "short ID accepted");
    std::stop_source stopped; stopped.request_stop();
    reject([&] { (void)packed.unique(stopped.get_token()); }, "cancelled ID proof accepted");
    std::vector<page::Entry> rows, second;
    for (unsigned n = 0; n < cold::max_entries; ++n) {
        rows.push_back(entry(n*2)); // gaps must not become observed.
        second.push_back(entry(n*2+1)); // overlapping ranges, disjoint IDs.
    }
    std::string digest = cold::stage(temp.path, "9-1", rows);
    const auto m = cold::read_manifest(temp.path, digest);
    require(m.pages.size() == 128 && m.count == 4096 && m.source_version == "9-1", "bad manifest");
    // Reopening every leaf and first/last and internal negative points.
    cold::verify_exact(temp.path, digest, "9-1", rows);
    for (unsigned n = 0; n < rows.size(); ++n) {
        expect(temp.path, digest, n*2);
        require(!cold::lookup(temp.path, digest, id(n*2+1)), "gap treated as receipt");
    }
    const auto count_objects = [&] { return std::distance(fs::directory_iterator(temp.path), fs::directory_iterator()); };
    const auto count = count_objects();
    for (const std::string_view invalid_source : {"0-0", "0001-2", "18446744073709551616-1", "1-18446744073709551616"}) {
        reject([&] { (void)cold::stage(temp.path, invalid_source, std::span<const page::Entry>(rows.data(), 1)); },
               "invalid cold source identity published");
        auto malformed = m;
        malformed.source_version = invalid_source;
        reject([&] { (void)cold::seal_manifest(malformed); }, "invalid cold source identity sealed");
        // Rehash a malformed source version rather than relying on the old
        // checksum to detect a damaged manifest.
        std::string forged(cold::magic);
        triplebit::index_file::append_term(forged, invalid_source);
        triplebit::index_file::append_number(forged, m.count);
        triplebit::index_file::append_number(forged, m.pages.size());
        for (const auto& p : m.pages) {
            forged.append(p.first).append(p.last).append(p.checksum);
            triplebit::index_file::append_number(forged, p.count);
        }
        const auto checksum = triplebit::index_file::sha256(forged);
        forged.append(checksum);
        reject([&] { (void)cold::open_manifest(forged, checksum); }, "invalid cold source identity read");
    }
    require(cold::stage(temp.path, "9-1", rows) == digest && count_objects() == count,
            "same segment did not reuse immutable objects");
    const auto other_version = cold::stage(temp.path, "9-2", rows);
    require(other_version != digest && count_objects() == count+1, "source version not bound or leaves duplicated");
    reject([&] { cold::verify_exact(temp.path, digest, "9-2", rows); }, "stale source version accepted");
    const auto second_digest = cold::stage(temp.path, "10-1", second);
    cold::verify_exact(temp.path, second_digest, "10-1", second);
    std::vector<std::string> pair{digest, second_digest};
    require(cold::verify_disjoint(temp.path, pair) == 8192, "disjoint proof count differs");
    for (unsigned n : {0U, 1U, 4095U, 4096U, 8191U}) {
        const auto value = cold::lookup_segments(temp.path, pair, id(n));
        require(value && cold::equal(*value, entry(n).receipt), "wrong multi-segment lookup");
    }
    require(!cold::lookup_segments(temp.path, pair, id(8192)), "false receipt outside segments");
    auto same_id = rows;
    same_id.front().receipt.digest = std::string(64, 'f');
    const auto conflict = cold::stage(temp.path, "10-2", same_id);
    std::vector<std::string> conflicting{digest, conflict}, duplicated{digest, other_version},
        repeated{digest, digest};
    reject([&] { (void)cold::lookup_segments(temp.path, conflicting, id(0)); }, "changed ID admitted");
    reject([&] { (void)cold::verify_disjoint(temp.path, conflicting); }, "cross-segment changed binding accepted");
    reject([&] { (void)cold::verify_disjoint(temp.path, duplicated); }, "cross-segment identical binding accepted");
    reject([&] { (void)cold::lookup_segments(temp.path, duplicated, id(0)); }, "duplicate binding admitted");
    reject([&] { (void)cold::lookup_segments(temp.path, repeated, id(999999)); }, "duplicate segment admitted");
    reject([&] { cold::verify_exact(temp.path, digest, "9-1", same_id); }, "same count changed digest accepted");
    auto changed = rows;
    changed.back().receipt.changes.inserted--;
    reject([&] { cold::verify_exact(temp.path, digest, "9-1", changed); }, "same count changed changes accepted");
    changed = rows;
    changed.back().receipt.committed_version = "9-3";
    reject([&] { cold::verify_exact(temp.path, digest, "9-1", changed); }, "same count changed version accepted");
    reject([&] { cold::verify_exact(temp.path, digest, "9-1", second); }, "same count different ID accepted");
    changed = rows; std::swap(changed[32], changed[33]);
    const auto prior_count = count_objects();
    reject([&] { (void)cold::stage(temp.path, "11-1", changed); }, "unsorted inputs accepted");
    changed = rows; changed[32] = changed[31];
    reject([&] { (void)cold::stage(temp.path, "11-1", changed); }, "duplicate input accepted");
    changed = rows; changed.push_back(entry(8193));
    reject([&] { (void)cold::stage(temp.path, "11-1", changed); }, "oversize input accepted");
    require(prior_count == count_objects(), "invalid input published files");

    // Interrupted staging: leaf files are durable independently. An existing
    // leaf from a previous attempt can be reused but corruption must fail closed.
    const auto first = cold::leaf_path(temp.path, m.pages.front().checksum);
    const auto saved = contents(first);
    const auto first_backup = first.string()+".hold";
    fs::rename(first, first_backup);
    reject([&] { cold::verify_exact(temp.path, digest, "9-1", rows); }, "missing leaf accepted");
    reject([&] { (void)cold::verify_disjoint(temp.path, pair); }, "missing unrelated component accepted");
    reject([&] { (void)cold::lookup(temp.path, digest, id(0)); }, "missing leaf treated as absent");
    fs::create_symlink(first_backup, first);
    reject([&] { (void)cold::lookup(temp.path, digest, id(0)); }, "leaf symlink followed");
    fs::remove(first); fs::rename(first_backup, first);
    const auto alternate = contents(cold::leaf_path(temp.path, cold::read_manifest(temp.path, second_digest).pages.front().checksum));
    write(first, alternate);
    reject([&] { cold::verify_exact(temp.path, digest, "9-1", rows); }, "substituted valid leaf accepted");
    reject([&] { (void)cold::stage(temp.path, "9-1", rows); }, "stage adopted invalid existing leaf");
    require(contents(first) == alternate, "stage silently overwrote bad content");
    write(first, saved);
    const auto manifest = cold::manifest_path(temp.path, digest);
    const auto manifest_bytes = contents(manifest);
    const auto manifest_backup = manifest.string()+".hold";
    fs::rename(manifest, manifest_backup);
    fs::create_symlink(manifest_backup, manifest);
    reject([&] { (void)cold::lookup(temp.path, digest, id(1)); }, "manifest symlink followed");
    fs::remove(manifest); fs::rename(manifest_backup, manifest);
    // Anchored multi-segment lookup still verifies the later manifest
    // even after a hit in the first one, including missing and symlink files.
    const auto later_manifest = cold::manifest_path(temp.path, second_digest);
    const auto later_backup = later_manifest.string()+".hold";
    fs::rename(later_manifest, later_backup);
    reject([&] { (void)cold::lookup_segments(temp.path, pair, id(0)); }, "hit skipped missing later manifest");
    fs::create_symlink(later_backup, later_manifest);
    reject([&] { (void)cold::lookup_segments(temp.path, pair, id(0)); }, "hit followed later manifest symlink");
    fs::remove(later_manifest); fs::rename(later_backup, later_manifest);
    write(manifest, contents(cold::manifest_path(temp.path, other_version)));
    reject([&] { (void)cold::lookup(temp.path, digest, id(0)); }, "valid wrong manifest accepted under old digest");
    write(manifest, manifest_bytes.substr(0, manifest_bytes.size()-1));
    reject([&] { (void)cold::read_manifest(temp.path, digest); }, "truncated manifest accepted");
    write(manifest, manifest_bytes);
    // Rehash a structurally invalid final reference so the sparse parser
    // cannot pass merely by rejecting the old digest. A lookup in the
    // first leaf and an absent lookup must both validate the final ref.
    const auto body_size = manifest_bytes.size() - triplebit::index_file::checksum_size;
    const auto final_ref = body_size - cold::ref_bytes;
    auto forged = manifest_bytes.substr(0, body_size);
    forged[final_ref + 64] = 'G'; // invalid hex in unrelated leaf binding
    const auto forged_digest = triplebit::index_file::sha256(forged);
    forged.append(forged_digest);
    write(cold::manifest_path(temp.path, forged_digest), forged);
    reject([&] { (void)cold::read_manifest(temp.path, forged_digest); }, "forged invalid manifest accepted");
    reject([&] { (void)cold::lookup(temp.path, forged_digest, id(0)); }, "early hit skipped invalid final ref");
    reject([&] { (void)cold::lookup(temp.path, forged_digest, id(999999)); }, "absent lookup skipped invalid final ref");
    std::vector<std::string> invalid_later{digest, forged_digest};
    reject([&] { (void)cold::lookup_segments(temp.path, invalid_later, id(0)); }, "hit skipped invalid later segment");

    auto malformed = m; malformed.pages[1].first = malformed.pages[0].last;
    reject([&] { (void)cold::seal_manifest(malformed); }, "overlapping range accepted");
    // Create a syntactically valid but dishonest range with a fresh checksum:
    // exact verification must not trust claimed first/last without reading leaves.
    malformed = m; malformed.pages[0].first = id(1);
    const auto dishonest = cold::seal_manifest(malformed);
    cold::create_or_reuse(cold::manifest_path(temp.path, dishonest.checksum), dishonest.bytes, "test");
    reject([&] { cold::verify_exact(temp.path, dishonest.checksum, "9-1", rows); }, "false range accepted");
    // Cancellation cannot create an authority or remove existing state.
    std::stop_source stop; stop.request_stop();
    reject([&] { (void)cold::stage(temp.path, "20-1", rows, stop.get_token()); }, "cancelled staging accepted");
    cold::verify_exact(temp.path, digest, "9-1", rows);
    cold::verify_exact(temp.path, second_digest, "10-1", second);
    // Deterministic real SIGKILL after the 64th durable leaf but before the
    // manifest is published. No segment identity is returned. Restart stages
    // the same rows, reuses those immutable objects and finishes verification.
    Temp crash;
    int signal_pipe[2];
    require(::pipe(signal_pipe) == 0, "pipe");
    const pid_t child = ::fork();
    require(child >= 0, "fork");
    if (child == 0) {
        ::close(signal_pipe[0]);
        try {
            (void)cold::stage(crash.path, "9-1", rows, {}, [&](std::size_t n) {
                if (n != 64) return;
                const char ready = 'x';
                if (::write(signal_pipe[1], &ready, 1) != 1) ::_exit(2);
                for (;;) ::pause();
            });
        } catch (...) { ::_exit(3); }
        ::_exit(4);
    }
    ::close(signal_pipe[1]);
    pollfd pfd{signal_pipe[0], POLLIN, 0};
    const int ready = ::poll(&pfd, 1, 15000);
    char token = 0;
    const bool reached = ready > 0 && ::read(signal_pipe[0], &token, 1) == 1 && token == 'x';
    ::close(signal_pipe[0]);
    ::kill(child, SIGKILL);
    int status = 0;
    require(::waitpid(child, &status, 0) == child && reached && WIFSIGNALED(status) &&
        WTERMSIG(status) == SIGKILL, "did not kill staging at known boundary");
    std::size_t leaf_count = 0;
    for (const auto& object : fs::directory_iterator(crash.path)) {
        require(object.path().filename().string().starts_with("cold-receipt-leaf-"),
                "interrupted attempt published a manifest");
        ++leaf_count;
    }
    require(leaf_count == 64, "wrong interrupted leaf count");
    const auto recovered = cold::stage(crash.path, "9-1", rows);
    require(recovered == digest, "interrupted stage recovered a different identity");
    cold::verify_exact(crash.path, recovered, "9-1", rows);
    std::cout << "SIGKILL after 64 synced leaves; restart reused content and verified all 4096 rows\n";
    std::cout << "PASS 4096+4096 cold receipt rows, all point hits/gaps, disjoint generation reads, duplicate and changed-ID rejection, corruption, source version and immutable retry\n";
}
