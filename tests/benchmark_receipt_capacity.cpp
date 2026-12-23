// Full-receipt-store rejection: compare two binaries on one immutable catalog.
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
constexpr unsigned entries = 1024, samples = 40;
void require(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
std::string id(unsigned n) {
    std::ostringstream out;
    out << std::hex << std::setw(32) << std::setfill('0') << n;
    return out.str();
}
std::string read_file(const fs::path& path) {
    std::ifstream in(path, std::ios::binary);
    require(bool(in), "missing fixture file");
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}
void setup(const fs::path& root) {
    require(!fs::exists(root), "fixture already exists");
    fs::create_directories(root);
    DatasetStore::create(root/"db", Dataset(Store{}));
    // One large existing graph, and actual committed zero-change receipts.
    {
        auto tx=DatasetStore::begin(root/"db");
        std::stringstream data;
        data<<"CREATE GRAPH <urn:hot>; INSERT DATA { GRAPH <urn:hot> { ";
        for (unsigned i=0;i<16384;++i) data<<"<urn:s:"<<i<<"> <urn:p> <urn:v:"<<i<<"> . ";
        data<<"} }"; tx.apply_sparql(data); tx.commit();
    }
    for (unsigned i=1;i<=entries;++i) {
        auto tx=DatasetStore::begin(root/"db");
        tx.commit_recorded(id(i),std::string(64,'a'));
    }
    auto usage=DatasetStore::write_receipt_usage(root/"db");
    require(usage.used==entries && usage.limit==entries,"receipt fixture not full");
    auto verified=DatasetStore::verify_versioned(root/"db",usage.version);
    require(verified.graphs==2,"fixture graph count differs");
    std::ofstream meta(root/"catalog.txt"); meta<<usage.version<<"\n"; meta.close();
    require(bool(meta),"could not save fixture version");
}
void run(const fs::path& root, bool early) {
    const auto db=root/"db", head=db/"HEAD";
    auto saved=read_file(head);
    std::ifstream meta(root/"catalog.txt");
    std::string version; meta>>version;
    require(bool(meta),"fixture catalog version missing");
    auto usage=DatasetStore::write_receipt_usage(db);
    require(usage.version==version && usage.used==entries && usage.limit==entries,"fixture changed");
    std::string body="INSERT DATA { GRAPH <urn:hot> { ";
    for (unsigned i=0;i<4096;++i) body+="<urn:new:"+std::to_string(i)+"> <urn:p> <urn:new> . ";
    body+="} }";
    const auto replay_id=id(1), fresh=id(entries+1), digest=std::string(64,'a');
    unsigned unconsumed=0;
    auto refusal=[&]{
        std::istringstream request(body);
        try {
            DatasetStore::update_recorded(db,request,fresh,digest,std::chrono::seconds(30),64*1024*1024);
            throw std::runtime_error("full catalog accepted fresh request");
        } catch(const std::length_error& error) {
            require(std::string_view(error.what())=="managed write receipt capacity reached","unexpected refusal");
        }
        if (request.tellg()==std::streampos(0)) ++unconsumed;
    };
    for (unsigned i=0;i<5;++i) refusal();
    unconsumed=0;
    std::vector<double> latencies;
    for(unsigned i=0;i<samples;++i){
        auto start=Clock::now(); refusal();
        latencies.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
    }
    require(!early || unconsumed==samples,"early-refusal candidate parsed the request");
    // Exact replay is returned even with full capacity and a deliberately
    // unusable body stream; the original ID/digest identifies its receipt.
    std::istringstream unused("INVALID");
    auto replay=DatasetStore::update_recorded(db,unused,replay_id,digest,std::chrono::seconds(30),64*1024*1024);
    auto original=DatasetStore::recorded_write(db,replay_id);
    require(original && replay.digest==original->digest &&
            replay.previous_version==original->previous_version &&
            replay.committed_version==original->committed_version &&
            replay.changes.inserted==original->changes.inserted &&
            replay.changes.deleted==original->changes.deleted &&
            unused.tellg()==std::streampos(0),"replay differs");
    require(!DatasetStore::recorded_write(db,fresh),"fresh receipt exists");
    auto after=DatasetStore::write_receipt_usage(db);
    require(after.version==version&&after.used==entries&&read_file(head)==saved,"full catalog changed");
    std::sort(latencies.begin(),latencies.end());
    std::cout<<"{\"samples\":"<<samples<<",\"receipt_count\":"<<entries<<",\"body_bytes\":"<<body.size()
             <<",\"unconsumed\":"<<unconsumed<<",\"p50_ms\":"<<latencies[(samples-1)/2]
             <<",\"p95_ms\":"<<latencies[(samples*95+99)/100-1]<<"}\n";
}
}
int main(int argc,char** argv) {
    try {
        if(argc!=3) throw std::invalid_argument("usage: benchmark --setup|--bench|--bench-early FIXTURE");
        auto mode=std::string_view(argv[1]);
        if(mode=="--setup") setup(argv[2]);
        else if(mode=="--bench"||mode=="--bench-early") run(argv[2],mode=="--bench-early");
        else throw std::invalid_argument("invalid mode");
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
