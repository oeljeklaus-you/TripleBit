#include "storage/receipt_page.hpp"

#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>

namespace {
namespace page = triplebit::detail::receipt_page;
namespace fs = std::filesystem;
using triplebit::index_file::sha256;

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
        auto name = (fs::temp_directory_path() / "triplebit-receipt-pages-XXXXXX").string();
        if (!::mkdtemp(name.data())) throw std::runtime_error("mkdtemp");
        path = name;
    }
    ~Temp() {
        std::error_code ignored;
        fs::remove_all(path, ignored);
    }
};

std::string id(unsigned n) {
    std::ostringstream s;
    s << std::hex << std::setw(32) << std::setfill('0') << n;
    return s.str();
}

page::Entry entry(unsigned n) {
    using limit = std::numeric_limits<std::uint64_t>;
    return {id(n), {std::string(64, "0123456789abcdef"[n % 16]), "18446744073709551615-40",
                    "18446744073709551615-41", {n, limit::max() - n}}};
}

void expect(unsigned n, const std::vector<page::Entry>& rows) {
    const auto actual = page::find(rows, id(n));
    const auto expected = entry(n).receipt;
    require(actual && actual->digest == expected.digest && actual->previous_version == expected.previous_version &&
        actual->committed_version == expected.committed_version && actual->changes.deleted == expected.changes.deleted &&
        actual->changes.inserted == expected.changes.inserted, "receipt differs after reopen");
}
} // namespace

int main() {
    Temp temp;
    std::vector<std::string> old_witnesses, expanded_witnesses;
    constexpr unsigned total = 2048;
    for (unsigned start = 0; start < total; start += page::capacity) {
        std::vector<page::Entry> leaf;
        for (unsigned i = start; i < start + page::capacity; ++i) leaf.push_back(entry(i));
        const auto name = temp.path / ("leaf-" + std::to_string(start));
        auto digest = page::publish(name, leaf);
        if (start < 1024) old_witnesses.push_back(digest);
        expanded_witnesses.push_back(std::move(digest));
    }

    // Two immutable histories may share leaf references. These vectors are
    // fixture witnesses, not a catalog manifest or a production backup.
    for (const auto& history : {old_witnesses, expanded_witnesses}) {
        for (unsigned i = 0; i < history.size(); ++i) {
            const auto start = static_cast<unsigned>(i * page::capacity);
            const auto name = temp.path / ("leaf-" + std::to_string(start));
            const auto reopened = page::load(name, history[i]);
            require(reopened.size() == page::capacity, "leaf count changed");
            for (unsigned j = start; j < start + page::capacity; ++j) expect(j, reopened);
            require(!page::find(reopened, id(start + page::capacity)), "made up an entry outside the leaf");
        }
    }

    const auto first = temp.path / "leaf-0";
    const auto last = temp.path / "leaf-2016";
    const auto small = page::seal({entry(0)});
    reject([&] { page::publish(first, {entry(5000)}); }, "overwrote an immutable name");
    expect(0, page::load(first, old_witnesses.front()));
    reject([&] { page::load(last, old_witnesses.front()); }, "accepted another valid leaf under old checksum");
    reject([&] { page::load(temp.path / "missing", old_witnesses.front()); }, "missing leaf treated as empty");
    fs::create_symlink(first, temp.path / "alias");
    reject([&] { page::load(temp.path / "alias", old_witnesses.front()); }, "followed a link");
    reject([&] { page::load(temp.path, old_witnesses.front()); }, "accepted directory");
    reject([&] { page::open(small.bytes.substr(0, small.bytes.size() - 1), small.checksum); }, "accepted truncated file");
    auto corrupt = small.bytes;
    corrupt[page::magic.size() + 1] = 'f';
    reject([&] { page::open(corrupt, small.checksum); }, "accepted altered leaf");
    reject([&] { page::seal({}); }, "accepted empty leaf");
    reject([&] { page::seal({entry(1), entry(1)}); }, "accepted duplicate receipt ID");
    reject([&] { page::seal({entry(2), entry(1)}); }, "accepted unsorted receipt IDs");
    std::vector<page::Entry> overflow;
    for (unsigned i = 0; i <= page::capacity; ++i) overflow.push_back(entry(i));
    reject([&] { page::seal(overflow); }, "accepted over-capacity leaf");
    auto malformed = small.bytes.substr(0, small.bytes.size() - small.checksum.size());
    malformed[page::magic.size()] = static_cast<char>(page::capacity + 1);
    auto checksum = sha256(malformed);
    reject([&] { page::open(malformed + checksum, checksum); }, "parser accepted oversized count");
    malformed[page::magic.size()] = 1;
    malformed[page::magic.size() + 1 + 32 + 64] = static_cast<char>(255);
    checksum = sha256(malformed);
    reject([&] { page::open(malformed + checksum, checksum); }, "parser accepted oversized version");
    auto oversized = temp.path / "oversized";
    std::ofstream(oversized, std::ios::binary) << std::string(page::file_limit + 1, '0');
    reject([&] { page::load(oversized, small.checksum); }, "accepted oversized file");
    std::cout << "Receipt leaves: 2,048 entries reopen, older shared leaves intact, malformed/absent leaves fail closed\n";
}
