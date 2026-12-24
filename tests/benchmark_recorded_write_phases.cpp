// In-process stage measurements with real archived fenced writes. No
// production logging or timing changes, no file or validation bypass.
#include "triplebit.hpp"
#include "storage/recovery_test.hpp"
#include "storage/managed_write_probe.hpp"
#include <array>
#include <chrono>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>
using namespace triplebit;
using namespace triplebit::detail;
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
void check(bool pass,const char* message){if(!pass)throw std::runtime_error(message);}
std::string key(unsigned n){std::ostringstream out;out<<std::hex<<std::setw(32)<<std::setfill('0')<<n;return out.str();}
long long ns(Clock::time_point a,Clock::time_point b){return std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();}
struct Sample {
    Clock::time_point start, lookup_start, acquire, acquired, published;
    std::array<long long,3> lookup{};
    unsigned begun=0, ended=0;
    bool bad=false;
};
thread_local Sample* sample=nullptr;
void recovery(RecoveryStage step){
    auto& s=*sample;
    if(step==RecoveryStage::DatasetReceiptLookup){
        if(s.begun!=s.ended || s.begun>=3)s.bad=true;
        ++s.begun;s.lookup_start=Clock::now();
    } else if(step==RecoveryStage::DatasetReceiptLookupComplete){
        if(s.ended>=3 || s.begun!=s.ended+1)s.bad=true;
        else s.lookup[s.ended]=ns(s.lookup_start,Clock::now());
        ++s.ended;
    }
}
void phase(ManagedWritePhase p,std::size_t) noexcept {
    auto& s=*sample;
    if(p==ManagedWritePhase::AcquireLock)s.acquire=Clock::now();
    if(p==ManagedWritePhase::AcquiredLock)s.acquired=Clock::now();
    if(p==ManagedWritePhase::Published)s.published=Clock::now();
}
struct Hooks {
    explicit Hooks(Sample& s){sample=&s;recovery_test_hook=recovery;managed_write_probe=phase;}
    ~Hooks(){managed_write_probe=nullptr;recovery_test_hook=nullptr;sample=nullptr;}
};
std::string triple(unsigned i){return "<urn:phase> <urn:p> <urn:step:"+std::to_string(i)+"> .";}
void run(const fs::path& source,const fs::path& root,unsigned expected_segments,unsigned n){
    constexpr size_t memory=64*1024*1024;
    check(!fs::exists(root),"fresh target required");
    fs::copy(source,root,fs::copy_options::recursive);
    const auto before=DatasetStore::write_receipt_segment_status(root);
    check(before.segment_ids.size()==expected_segments && before.archived_receipts==4096 && before.usage.used==0,"fixture receipt status");
    std::vector<DatasetStore::RecordedWrite> results;
    for(unsigned i=0;i<n;++i){
        auto version=DatasetStore::committed_version(root);
        const auto request=(i?"DELETE DATA { "+triple(i)+" }; ":"")+"INSERT DATA { "+triple(i+1)+" }";
        std::istringstream input(request);
        Sample s;long long total;
        DatasetStore::RecordedWrite result;
        {
            Hooks hooks(s);s.start=Clock::now();
            result=DatasetStore::update_recorded_at(root,input,key(100000+i),std::string(64,'a'),version,{},memory);
            total=ns(s.start,Clock::now());
        }
        check(!s.bad && s.begun==3 && s.ended==3 && s.acquire>=s.start && s.acquired>=s.acquire && s.published>=s.acquired,"phase sequence");
        check(result.previous_version==version && result.changes.inserted==1 && result.changes.deleted==(i?1:0),"actual change");
        std::cout<<"{\"segments\":"<<expected_segments<<",\"sample\":"<<i<<",\"total_ns\":"<<total
          <<",\"preflight_lookup_ns\":"<<s.lookup[0]<<",\"pinned_lookup_ns\":"<<s.lookup[1]
          <<",\"locked_lookup_ns\":"<<s.lookup[2]<<",\"lock_wait_ns\":"<<ns(s.acquire,s.acquired)
          <<",\"lock_to_durable_publish_ns\":"<<ns(s.acquired,s.published)<<"}\n";
        results.push_back(result);
        if((i+1)%64==0)DatasetStore::checkpoint(root,memory);
    }
    const auto after=DatasetStore::write_receipt_segment_status(root);
    check(after.usage.used==n && after.archived_receipts==4096 && after.segment_ids==before.segment_ids,"receipt totals");
    for(unsigned i=0;i<n;++i){
        const auto r=DatasetStore::recorded_write(root,key(100000+i));
        check(r && r->digest==results[i].digest && r->previous_version==results[i].previous_version &&
            r->committed_version==results[i].committed_version && r->changes.inserted==1 && r->changes.deleted==(i?1:0),"exact new receipt");
    }
    for(unsigned i=1;i<=4096;++i)check(DatasetStore::recorded_write(root,key(i*16)).has_value(),"missing archived receipt");
    auto graph=DatasetStore::open_disk(root,memory);
    std::istringstream q("SELECT ?s ?p ?o { ?s ?p ?o }");
    unsigned rows=0;bool fixed=false,latest=false;
    graph.select(parse_query(q),[&](const Store::Row& r){
        check(r.size()==3 && r[1]=="<urn:p>","RDF predicate");++rows;
        fixed |= r[0]=="<urn:fixed>" && r[2]=="<urn:o>";
        latest |= r[0]=="<urn:phase>" && r[2]=="<urn:step:"+std::to_string(n)+">";
    });
    check(rows==2 && fixed && latest,"exact final graph");
    std::cerr<<"verified "<<n<<" new receipts, 4096 archived receipts and exact 2 triples\n";
}
int main(int argc,char** argv)try{
    check(argc==5,"usage: SOURCE NEW_ROOT SEGMENTS SAMPLES");
    const auto segments=std::stoul(argv[3]),n=std::stoul(argv[4]);
    check((segments==1||segments==64)&&n>=1&&n<=256,"bounds");
    run(argv[1],argv[2],segments,n);
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
