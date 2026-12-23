// Compare exact read-only rotation preflight against one real paged catalog.
// Setup with the baseline; benchmark the same immutable fixture in both builds.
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
constexpr unsigned entries = 1024, samples = 240;
void require(bool ok, const char* what) { if (!ok) throw std::runtime_error(what); }
std::string id(unsigned n) {
    std::ostringstream out;
    out << std::hex << std::setw(32) << std::setfill('0') << n;
    return out.str();
}
void setup(const fs::path& root) {
    require(!fs::exists(root), "fixture already exists");
    fs::create_directories(root);
    const auto db = root / "db";
    DatasetStore::create(db, Dataset(Store{}));
    std::ofstream records(root / "receipts.tsv");
    for (unsigned i = 0; i < entries; ++i) {
        auto tx = DatasetStore::begin(db);
        const auto receipt = tx.commit_recorded(id(i+1), std::string(64,'a'));
        records << receipt.previous_version << '\t' << receipt.committed_version << '\n';
    }
    records.close(); require(bool(records), "fixture receipts not saved");
    const auto usage = DatasetStore::write_receipt_usage(db);
    const auto verified = DatasetStore::preflight_write_receipt_rotation(db, usage.version);
    std::ofstream meta(root / "catalog.txt");
    meta << usage.version << ' ' << usage.used << ' ' << usage.limit << ' ' << verified.verified_pages << '\n';
    meta.close(); require(bool(meta), "fixture catalog not saved");
}
void run(const fs::path& root) {
    const auto db = root / "db";
    std::string version; std::size_t count=0, limit=0, pages=0;
    std::ifstream meta(root/"catalog.txt"); meta>>version>>count>>limit>>pages;
    require(bool(meta) && count==entries && pages>1,"invalid fixture catalog");
    auto verify = [&] {
        const auto r=DatasetStore::preflight_write_receipt_rotation(db,version);
        require(r.usage.version==version && r.usage.used==count && r.usage.limit==limit &&
                r.verified_pages==pages && r.verified_inline==0 && r.permanent_reader_lock,
                "preflight differs");
    };
    std::ifstream records(root/"receipts.tsv");
    for (unsigned i=0; i<entries; ++i) {
        std::string prev,committed; records>>prev>>committed;
        const auto r=DatasetStore::recorded_write(db,id(i+1));
        require(bool(records) && r && r->digest==std::string(64,'a') &&
                r->previous_version==prev && r->committed_version==committed &&
                r->changes.deleted==0 && r->changes.inserted==0,"receipt differs");
    }
    for (unsigned i=0;i<10;++i) verify();
    std::vector<double> timings; timings.reserve(samples);
    for (unsigned i=0;i<samples;++i) {
        const auto begin=Clock::now(); verify();
        timings.push_back(std::chrono::duration<double,std::milli>(Clock::now()-begin).count());
    }
    std::sort(timings.begin(),timings.end());
    const auto after=DatasetStore::write_receipt_usage(db);
    require(after.version==version && after.used==count && after.limit==limit,"changed pinned catalog");
    std::cout<<"{\"receipts\":"<<count<<",\"pages\":"<<pages<<",\"samples\":"<<samples
        <<",\"p50_ms\":"<<timings[(samples-1)/2]<<",\"p95_ms\":"<<timings[(samples*95+99)/100-1]<<"}\n";
}
}
int main(int argc,char** argv) {
    try {
        if(argc!=3) throw std::invalid_argument("usage: benchmark --setup|--bench FIXTURE");
        if(std::string_view(argv[1])=="--setup") setup(argv[2]);
        else if(std::string_view(argv[1])=="--bench") run(argv[2]);
        else throw std::invalid_argument("invalid mode");
    } catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
}
