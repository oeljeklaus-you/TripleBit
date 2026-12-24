// Actual fenced, changed writes. Monotonic versus permuted request IDs.
// Use separate disposable catalogs, same host, alternate binaries.
#include "triplebit.hpp"
#include <algorithm>
#include <chrono>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>
using namespace triplebit;
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
void check(bool pass, const char* text) { if(!pass)throw std::runtime_error(text); }
std::string id(unsigned n) {
    std::ostringstream out; out<<std::hex<<std::setw(32)<<std::setfill('0')<<n; return out.str();
}
std::string triple(unsigned n) {
    return "<urn:key> <urn:p> <urn:v:"+std::to_string(n)+"> .";
}
void run(const fs::path& root, bool monotonic) {
    constexpr unsigned writes=1024;
    constexpr auto memory=64*1024*1024;
    check(!fs::exists(root),"new root required");
    DatasetStore::create(root,Dataset(Store{}));
    { auto tx=DatasetStore::begin(root);std::istringstream input("INSERT DATA { "+triple(0)+" }");
      tx.apply_sparql(input); check(tx.commit().inserted==1,"initial graph"); }
    DatasetStore::checkpoint(root,memory);
    DatasetStore::enable_fenced_receipts(root,DatasetStore::committed_version(root));
    std::vector<DatasetStore::RecordedWrite> receipts(writes);
    std::vector<double> all, splits;
    auto start_all=Clock::now();
    for(unsigned i=0;i<writes;++i) {
        const auto k=monotonic?i:(i*661)%writes;
        const auto version=DatasetStore::committed_version(root);
        const auto request="DELETE DATA { "+triple(i)+" }; INSERT DATA { "+triple(i+1)+" }";
        std::istringstream input(request);
        const auto start=Clock::now();
        auto result=DatasetStore::update_recorded_at(root,input,id(k+1),std::string(64,'a'),version,{},memory);
        const auto elapsed=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
        check(result.changes.deleted==1&&result.changes.inserted==1&&result.previous_version==version,"wrong commit");
        receipts[k]=std::move(result); all.push_back(elapsed);
        if(i>0&&i%32==0)splits.push_back(elapsed);
        if((i+1)%64==0)DatasetStore::checkpoint(root,memory);
    }
    const auto total=std::chrono::duration<double>(Clock::now()-start_all).count();
    const auto usage=DatasetStore::write_receipt_usage(root);
    check(usage.used==writes&&usage.limit==writes,"quota");
    const auto proof=DatasetStore::preflight_write_receipt_rotation(root,usage.version);
    check(proof.usage.used==writes,"preflight");
    for(unsigned k=0;k<writes;++k) {
        const auto r=DatasetStore::recorded_write(root,id(k+1));
        check(r&&r->digest==receipts[k].digest&&r->previous_version==receipts[k].previous_version&&
            r->committed_version==receipts[k].committed_version&&r->changes.deleted==1&&r->changes.inserted==1,"receipt mismatch");
    }
    auto graph=DatasetStore::open_disk(root,memory);
    std::istringstream query("SELECT ?s ?p ?o { ?s ?p ?o }");
    unsigned rows=0;
    graph.select(parse_query(query),[&](const Store::Row& row){
        check(row.size()==3&&row[0]=="<urn:key>"&&row[1]=="<urn:p>"&&row[2]=="<urn:v:1024>","wrong final RDF");++rows;
    });
    check(rows==1,"RDF cardinality");
    const auto pages=[&]{size_t n=0;for(const auto& e:fs::directory_iterator(root))if(e.path().extension()==".tbp")++n;return n;};
    const auto objects=pages(), head=fs::file_size(root/"HEAD");
    std::sort(all.begin(),all.end()); std::sort(splits.begin(),splits.end());
    std::cout<<"{\"mode\":\""<<(monotonic?"monotonic":"permuted")<<"\",\"writes\":"<<writes<<",\"p50_ms\":"<<all[writes/2]
        <<",\"p95_ms\":"<<all[(writes*95+99)/100-1]<<",\"boundary_p50_ms\":"<<splits[splits.size()/2]
        <<",\"wall_s\":"<<total<<",\"active_pages\":"<<proof.verified_pages<<",\"receipt_objects\":"<<objects
        <<",\"head_bytes\":"<<head<<",\"exact_receipts\":"<<writes<<",\"final_rows\":"<<rows<<"}"<<std::endl;
}
int main(int argc,char** argv) try {
    check(argc==3,"usage: <new root> monotonic|permuted");
    const std::string mode(argv[2]);check(mode=="monotonic"||mode=="permuted","mode");
    run(argv[1],mode=="monotonic");
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
