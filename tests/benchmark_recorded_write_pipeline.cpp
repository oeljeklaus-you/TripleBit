// Private native phase probe on a synthetic, nontrivial disk graph.
// The benchmark uses the exact existing durable write path and hook stages.
#include "triplebit.hpp"
#include "storage/managed_write_probe.hpp"
#include "storage/recovery_test.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <charconv>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>
using namespace triplebit;
using namespace triplebit::detail;
namespace fs=std::filesystem;
using Clock=std::chrono::steady_clock;
using Time=Clock::time_point;
using Phase=ManagedWritePhase;
using Stage=RecoveryStage;
constexpr size_t workspace=64*1024*1024;
constexpr unsigned batch=16;
void check(bool pass,const char* why){if(!pass)throw std::runtime_error(why);}
long long ns(Time a,Time b){check(a!=Time{}&&b>=a,"invalid phase ordering");return std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();}
std::string id(unsigned n){std::ostringstream o;o<<std::hex<<std::setfill('0')<<std::setw(32)<<n;return o.str();}
std::string point(unsigned i){return "<urn:p:"+std::to_string(i)+"> <urn:pred> <urn:v:"+std::to_string(i)+"> .\n";}
// The original trace changes epoch every commit. The reuse trace alternates
// known base terms with one previously seen WAL-only value; its receipt IDs
// remain independent of RDF term novelty.
std::string epoch_value(unsigned n,bool reuse=false){
    if(!reuse||n==0)return "<urn:epoch:"+std::to_string(n)+">";
    if(n%2)return "<urn:epoch:1>";
    return n%4==2?"<urn:v:0>":"<urn:v:1>";
}
std::string edit(unsigned i,unsigned n,bool reuse=false){return "<urn:e:"+std::to_string(i)+"> <urn:pred> "+epoch_value(n,reuse)+" .\n";}
std::string batch_text(unsigned n,bool reuse=false,unsigned group=0){std::string text;for(unsigned i=0;i<batch;++i)text+=edit(i+group*batch,n,reuse);return text;}
void setup(const fs::path& root,unsigned points,unsigned groups=1){
    check(!fs::exists(root),"seed must not exist");
    auto nt=root;nt+=".nt";
    check(!fs::exists(nt),"seed input must not exist");
    { std::ofstream out(nt);check(bool(out),"seed input open");for(unsigned i=0;i<points;++i)out<<point(i);for(unsigned g=0;g<groups;++g)out<<batch_text(0,false,g);check(bool(out),"seed input write");}
    { std::ifstream in(nt);auto store=Store::build(in);DatasetStore::create(root,Dataset(std::move(store))); }
    fs::remove(nt);
    DatasetStore::checkpoint(root,workspace);
    DatasetStore::enable_fenced_receipts(root,DatasetStore::committed_version(root));
    check(DatasetStore::write_receipt_usage(root).used==0,"nonempty seed receipts");
}
struct Sample {
    Time start,end,receipt_staged,head_staged,components_synced,before_publish;
    std::array<Time,static_cast<size_t>(Phase::Count)> times{};
    unsigned depth=0;
    std::array<long long,3> lookup{};
    Time lookup_begin;
    unsigned begun=0,ended=0,opened=0;
    bool invalid=false;
    Time at(Phase p)const{return times[static_cast<size_t>(p)];}
};
thread_local Sample* active=nullptr;
void phase(Phase p,size_t depth)noexcept{
    auto& s=*active;auto& at=s.times[static_cast<size_t>(p)];
    if(at!=Time{})s.invalid=true;
    at=Clock::now();
    if(p==Phase::OpenGraph)s.depth=depth;
    if(p==Phase::OpenedGraph)++s.opened;
}
void recovery(Stage stage){
    auto& s=*active;const auto now=Clock::now();
    if(stage==Stage::DatasetReceiptLookup){if(s.begun!=s.ended||s.begun>=3)s.invalid=true;++s.begun;s.lookup_begin=now;}
    else if(stage==Stage::DatasetReceiptLookupComplete){if(s.begun!=s.ended+1||s.ended>=3)s.invalid=true;else s.lookup[s.ended]=ns(s.lookup_begin,now);++s.ended;}
    else if(stage==Stage::DatasetRecordedReceiptStaged)s.receipt_staged=now;
    else if(stage==Stage::DatasetRecordedHeadStaged)s.head_staged=now;
    else if(stage==Stage::DatasetWriteComponentsSynced)s.components_synced=now;
    else if(stage==Stage::DatasetBeforePublish)s.before_publish=now;
}
struct Hooks{
    explicit Hooks(Sample& s){active=&s;managed_write_probe=phase;recovery_test_hook=recovery;}
    ~Hooks(){recovery_test_hook=nullptr;managed_write_probe=nullptr;active=nullptr;}
};
void run(const fs::path& source,const fs::path& root,unsigned points,unsigned writes,unsigned interval,bool reuse=false,unsigned groups=1){
    check(!fs::exists(root),"fresh target required");fs::copy(source,root,fs::copy_options::recursive);
    std::vector<DatasetStore::RecordedWrite> receipts;
    for(unsigned i=0;i<writes;++i){
        const auto version=DatasetStore::committed_version(root);
        const auto group=i%groups, epoch=i/groups;
        std::istringstream input("DELETE DATA { "+batch_text(epoch,reuse,group)+" }; INSERT DATA { "+batch_text(epoch+1,reuse,group)+" }");
        Sample s;DatasetStore::RecordedWrite result;
        {
            Hooks h(s);s.start=Clock::now();
            result=DatasetStore::update_recorded_at(root,input,id(i+1),std::string(64,'a'),version,{},workspace);
            s.end=Clock::now();
        }
        check(!s.invalid&&s.opened==1&&s.begun==3&&s.ended==3,"unexpected hook sequence");
        check(result.previous_version==version&&result.changes.deleted==batch&&result.changes.inserted==batch,"changed write mismatch");
        const bool prestaged=s.receipt_staged!=Time{}&&s.head_staged!=Time{};
        check((i==0&&!prestaged)||(i>0&&prestaged),"unexpected prestage");
        const auto open=s.at(Phase::OpenGraph),opened=s.at(Phase::OpenedGraph),wal=s.at(Phase::StageWal),staged=s.at(Phase::StagedWal),
                   lock=s.at(Phase::AcquireLock),locked=s.at(Phase::AcquiredLock),validated=s.at(Phase::Validated),published=s.at(Phase::Published);
        std::cout<<"{\"points\":"<<points<<",\"sample\":"<<i<<",\"wal_depth\":"<<s.depth<<",\"prestaged\":"<<(prestaged?"true":"false")
          <<",\"total_ns\":"<<ns(s.start,s.end)<<",\"admission_parse_until_open_ns\":"<<ns(s.start,open)
          <<",\"open_graph_replay_ns\":"<<ns(open,opened)<<",\"edit_until_wal_stage_ns\":"<<ns(opened,wal)
          <<",\"wal_stage_ns\":"<<ns(wal,staged)
          <<",\"wal_staged_to_lock_ns\":"<<ns(staged,lock)
          <<",\"receipt_stage_ns\":"<<(prestaged?std::to_string(ns(staged,s.receipt_staged)):"null")
          <<",\"head_stage_ns\":"<<(prestaged?std::to_string(ns(s.receipt_staged,s.head_staged)):"null")
          <<",\"publication_wait_ns\":"<<ns(lock,locked)<<",\"locked_validation_ns\":"<<ns(locked,validated)
          <<",\"validated_to_components_synced_ns\":"<<ns(validated,s.components_synced)
          <<",\"components_synced_to_publish_ns\":"<<ns(s.components_synced,published)
          <<",\"head_replace_and_sync_ns\":"<<ns(s.before_publish,published)
          <<",\"preflight_lookup_ns\":"<<s.lookup[0]<<",\"pinned_lookup_ns\":"<<s.lookup[1]
          <<",\"locked_lookup_ns\":"<<s.lookup[2];
        if(reuse)std::cout<<",\"trace\":\"reuse\"";
        std::cout<<"}\n";
        receipts.push_back(result);
        if((i+1)%interval==0)DatasetStore::checkpoint(root,workspace);
    }
    const auto usage=DatasetStore::write_receipt_usage(root);check(usage.used==writes,"receipt count mismatch");
    for(unsigned i=0;i<writes;++i){
        auto r=DatasetStore::recorded_write(root,id(i+1));
        check(r&&r->digest==receipts[i].digest&&r->previous_version==receipts[i].previous_version&&r->committed_version==receipts[i].committed_version&&r->changes.deleted==batch&&r->changes.inserted==batch,"exact receipt mismatch");
    }
    auto data=DatasetStore::open_disk(root,workspace);
    const auto pool=groups*batch;
    std::vector<bool> seen(points,false),edits(pool,false);
    unsigned count=0;
    std::istringstream q("SELECT ?s ?p ?o { ?s ?p ?o }");
    data.select(parse_query(q),[&](const Store::Row& r){
        check(r.size()==3&&r[1]=="<urn:pred>","unexpected predicate");++count;
        const bool static_row=r[0].starts_with("<urn:p:");
        check(static_row||r[0].starts_with("<urn:e:"),"unexpected subject");
        const auto suffix=r[0].substr(7,r[0].size()-8);
        unsigned n=0;
        const auto parsed=std::from_chars(suffix.data(),suffix.data()+suffix.size(),n);
        check(parsed.ec==std::errc{}&&parsed.ptr==suffix.data()+suffix.size(),"invalid subject number");
        auto& bits=static_row?seen:edits;
        check(n<bits.size()&&!bits[n],"unexpected/duplicate subject");bits[n]=true;
        check(r[0]==(static_row?"<urn:p:":"<urn:e:")+std::to_string(n)+">","noncanonical subject");
        check(r[2]==(static_row?"<urn:v:"+std::to_string(n)+">":epoch_value(writes/groups+((n/batch)<writes%groups?1:0),reuse)),"wrong RDF value");
    });
    check(count==points+pool&&std::all_of(seen.begin(),seen.end(),[](bool x){return x;})&&std::all_of(edits.begin(),edits.end(),[](bool x){return x;}),"exact final RDF");
    std::cerr<<"verified "<<writes<<" receipts, "<<count<<" RDF triples\n";
}
int main(int argc,char** argv)try {
    check(argc>=2,"setup|setup-rotating SEED POINTS | run|run-reuse|run-rotating|run-rotating-reuse SEED COPY POINTS WRITES CHECKPOINT_INTERVAL");
    const std::string mode(argv[1]);
    if(mode=="setup"||mode=="setup-rotating"){check(argc==4,"setup args");const auto n=std::stoul(argv[3]);check(n>=1024&&n<=1000000,"points bound");setup(argv[2],n,mode=="setup-rotating"?4:1);}
    else if(mode=="run"||mode=="run-reuse"||mode=="run-rotating"||mode=="run-rotating-reuse"){check(argc==7,"run args");const auto n=std::stoul(argv[4]),w=std::stoul(argv[5]),i=std::stoul(argv[6]);check(n>=1024&&n<=1000000&&w>=1&&w<=512&&i>=1&&i<=64,"bounds");run(argv[2],argv[3],n,w,i,mode.ends_with("reuse"),mode.starts_with("run-rotating")?4:1);}
    else check(false,"unknown mode");
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
