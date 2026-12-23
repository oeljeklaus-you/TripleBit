// Exact read-only receipt point lookups against one real paged catalog.
// Build the same driver against each candidate core; setup once per pair.
#include <triplebit.hpp>
#include <algorithm>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>

namespace {
using namespace triplebit;
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;
constexpr unsigned entries = 256, samples = 4096;
std::string key(unsigned n) {
    std::ostringstream s;
    s << std::hex << std::setw(32) << std::setfill('0') << n;
    return s.str();
}
void require(bool ok, const char* what) {
    if (!ok) throw std::runtime_error(what);
}
bool equal(const DatasetStore::RecordedWrite& a, const DatasetStore::RecordedWrite& b) {
    return a.digest == b.digest && a.previous_version == b.previous_version &&
        a.committed_version == b.committed_version &&
        a.changes.deleted == b.changes.deleted && a.changes.inserted == b.changes.inserted;
}
void setup(const fs::path& root) {
    require(!fs::exists(root), "fixture path must not exist");
    fs::create_directories(root);
    const auto db = root / "db";
    DatasetStore::create(db, Dataset(Store{}));
    std::ofstream manifest(root / "receipts.tsv");
    require(bool(manifest), "open fixture manifest");
    const std::string digest(64, 'a');
    for (unsigned i = 0; i < entries; ++i) {
        auto tx = DatasetStore::begin(db);
        const auto receipt = tx.commit_recorded(key(2*i+2), digest);
        manifest << receipt.digest << '\t' << receipt.previous_version << '\t'
                 << receipt.committed_version << '\t' << receipt.changes.deleted
                 << '\t' << receipt.changes.inserted << '\n';
    }
    manifest.close();
    require(bool(manifest), "write fixture manifest");
}
void run(const fs::path& root) {
    const auto db = root / "db";
    std::ifstream manifest(root / "receipts.tsv");
    std::vector<DatasetStore::RecordedWrite> expected;
    DatasetStore::RecordedWrite value;
    while (manifest >> value.digest >> value.previous_version >> value.committed_version
                    >> value.changes.deleted >> value.changes.inserted)
        expected.push_back(value);
    require(expected.size() == entries, "wrong fixture count");
    const auto before = DatasetStore::write_receipt_usage(db);
    require(before.used == entries, "wrong live count");
    for (unsigned i = 0; i < entries; ++i) {
        const auto r = DatasetStore::recorded_write(db, key(2*i+2));
        require(r && equal(*r,expected[i]), "fixture differs");
    }
    std::vector<double> known, gap;
    known.reserve(samples); gap.reserve(samples);
    for (unsigned i = 0; i < samples; ++i) {
        const auto j = (i*61) % (entries-1);
        for (unsigned k=0; k<2; ++k) {
            const bool hit = (i+k)%2 == 0;
            const auto id = key(2*j+2+(hit?0:1));
            const auto start = Clock::now();
            const auto observed = DatasetStore::recorded_write(db, id);
            const double us = std::chrono::duration<double,std::micro>(Clock::now()-start).count();
            if (hit) {
                require(observed && equal(*observed,expected[j]), "hit differs");
                known.push_back(us);
            } else {
                require(!observed, "gap unexpectedly found");
                gap.push_back(us);
            }
        }
    }
    const auto after = DatasetStore::write_receipt_usage(db);
    require(before.version == after.version && before.used == after.used && before.limit == after.limit,
            "read-only point lookup changed catalog");
    auto report = [](const char* field, std::vector<double>& timings) {
        std::sort(timings.begin(),timings.end());
        std::cout << '"' << field << "\":{\"p50_us\":" << timings[(timings.size()-1)/2]
                  << ",\"p95_us\":" << timings[(timings.size()*95+99)/100-1] << '}';
    };
    std::cout << "{\"entries\":" << entries << ",\"samples_per_kind\":" << samples << ',';
    report("hit",known);std::cout<<',';report("gap",gap);std::cout<<"}\n";
}
}
int main(int argc, char** argv) {
    try {
        if (argc!=3) throw std::invalid_argument("usage: benchmark --setup|--bench FIXTURE");
        std::string_view mode(argv[1]);
        if(mode=="--setup") setup(argv[2]);
        else if(mode=="--bench") run(argv[2]);
        else throw std::invalid_argument("invalid benchmark mode");
    } catch (const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
