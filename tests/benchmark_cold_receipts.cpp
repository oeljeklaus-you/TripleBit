#include "triplebit.hpp"
#include "storage/receipt_archive.hpp"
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
constexpr std::string_view query="INSERT DATA { <urn:fixed> <urn:p> <urn:o> }";
std::string key(unsigned n) {
    std::ostringstream out;out<<std::hex<<std::setw(32)<<std::setfill('0')<<n;return out.str();
}
std::string digest() {
    std::string text="TripleBit direct managed SPARQL update v1";
    text+='\0';text+=query;
    return index_file::sha256(text);
}
void check(bool correct,const char* message) {
    if(!correct)throw std::runtime_error(message);
}
auto write(const fs::path& live,unsigned id,const std::string& version,std::size_t budget=0) {
    std::istringstream input{std::string(query)};
    return DatasetStore::update_recorded_at(live,input,key(id),digest(),version,{},budget);
}
void setup(const fs::path& root,bool large) {
    fs::create_directories(root);
    const unsigned total=large?4096:64;
    const std::vector<unsigned> counts=large?std::vector<unsigned>{1,64}:std::vector<unsigned>{0,1,8,32,64};
    for(unsigned n : counts) {
        const auto live=root/("segments-"+std::to_string(n));
        DatasetStore::create(live,Dataset{Store{}});
        DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
        if(large) DatasetStore::set_write_receipt_limit(live,4096);
        for(unsigned j=1;j<=total;++j) {
            write(live,j*16,DatasetStore::committed_version(live));
            if(n && j%(total/n)==0) {
                const auto version=DatasetStore::committed_version(live);
                const auto backup=root/"temporary-backup",candidate=root/"temporary-candidate";
                const auto receipt=DatasetStore::backup_with_archive_id(live,backup,version);
                const auto stage=DatasetStore::stage_write_receipt_segment(live,version,backup,receipt.archive_id,candidate);
                DatasetStore::rotate_write_receipts(live,version,backup,receipt.archive_id,candidate,stage.segment_id);
                fs::remove_all(backup);fs::remove_all(candidate);
            }
        }
        DatasetStore::checkpoint(live,64*1024*1024);
        const auto status=DatasetStore::write_receipt_segment_status(live);
        check(status.segment_ids.size()==n && status.usage.used==(n?0:total),"setup count");
        check(status.usage.limit==(large?4096:1024),"setup quota");
        check(DatasetStore::health(live).wal_segments==0,"wal not cleared");
        for(unsigned j=1;j<=total;++j) check(DatasetStore::recorded_write(live,key(j*16)).has_value(),"missing history");
        std::cout<<"fixture "<<n<<" segments, "<<total<<" real recorded writes"<<std::endl;
    }
}
template<typename F> void measure(unsigned n,unsigned effective,const char* mode,const char* name,unsigned rounds,F f) {
    std::vector<double> ms;
    for(unsigned j=0;j<rounds;++j) {
        const auto start=Clock::now();f(j);
        ms.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
    }
    std::sort(ms.begin(),ms.end());
    std::cout<<"{\"source_segments\":"<<n<<",\"segment_count\":"<<effective<<",\"mode\":\""<<mode<<"\",\"op\":\""<<name
             <<"\",\"samples\":"<<rounds<<",\"p50_ms\":"<<ms[rounds/2]
             <<",\"p95_ms\":"<<ms[(rounds*95+99)/100-1]<<"}"<<std::endl;
}
void bench(const fs::path& root,unsigned round,unsigned samples,bool large) {
    const unsigned total=large?4096:64;
    // Alternate order to reduce drift. Copy independent original fixtures for each worker.
    const std::vector<unsigned> order=large?(round%2?std::vector<unsigned>{64,1}:std::vector<unsigned>{1,64}):
        (round%2?std::vector<unsigned>{64,32,8,1,0}:std::vector<unsigned>{0,1,8,32,64});
    for(unsigned n:order) for(auto budget:{std::size_t(0),std::size_t(64*1024*1024)}) {
        const auto mode=budget?"native-bounded":"native-ordinary";
        const auto source=root/("segments-"+std::to_string(n)),live=root/"native-run";
        fs::copy(source,live,fs::copy_options::recursive);
        const auto effective=DatasetStore::write_receipt_segment_status(live).segment_ids.size();
        const auto old=DatasetStore::recorded_write(live,key(16));
        check(old.has_value(),"old receipt");
        for(unsigned i=0;i<8;++i) (void)DatasetStore::recorded_write(live,key((i+1)*16));
        measure(n,effective,mode,"known_lookup",samples,[&](unsigned j){
            check(DatasetStore::recorded_write(live,key((1+(j*61)%total)*16)).has_value(),"lookup");
        });
        measure(n,effective,mode,"gap_lookup",samples,[&](unsigned j){
            check(!DatasetStore::recorded_write(live,key((1+(j*61)%(total-1))*16+1)).has_value(),"gap");
        });
        if(large) {
            measure(n,effective,mode,"oldest_lookup",samples,[&](unsigned){
                check(DatasetStore::recorded_write(live,key(16)).has_value(),"oldest");
            });
            measure(n,effective,mode,"newest_lookup",samples,[&](unsigned){
                check(DatasetStore::recorded_write(live,key(total*16)).has_value(),"newest");
            });
            measure(n,effective,mode,"plain_ask",samples,[&](unsigned){
                std::istringstream input("ASK { <urn:fixed> <urn:p> <urn:o> }");
                check(DatasetStore::open_disk(live,64*1024*1024).ask(parse_query(input)),"plain ask");
            });
            measure(n,effective,mode,"plain_noop_update",samples,[&](unsigned){
                std::istringstream input{std::string(query)};
                if(budget) check(DatasetStore::update_preferring_disk_data(live,input,budget).changes.inserted==0,"plain bounded update");
                else {
                    auto tx=DatasetStore::begin(live);tx.apply_sparql(input);
                    check(tx.commit().inserted==0,"plain ordinary update");
                }
            });
        }
        measure(n,effective,mode,"replay",samples,[&](unsigned j){
            const auto result=write(live,16,old->previous_version,budget);
            check(result.committed_version==old->committed_version,"replay");
            (void)j;
        });
        std::vector<double> fresh;
        for(unsigned j=0;j<samples;++j) {
            const auto version=DatasetStore::committed_version(live);
            const auto start=Clock::now();
            auto r=write(live,total*16+4096+j,version,budget);
            fresh.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
            check(r.changes.inserted==0 && r.previous_version==version,"fresh receipt");
        }
        std::sort(fresh.begin(),fresh.end());
        std::cout<<"{\"source_segments\":"<<n<<",\"segment_count\":"<<effective<<",\"mode\":\""<<mode<<"\",\"op\":\"fresh_noop_write\",\"samples\":"<<samples
                 <<",\"p50_ms\":"<<fresh[samples/2]<<",\"p95_ms\":"<<fresh[(samples*95+99)/100-1]<<"}"<<std::endl;
        check(DatasetStore::write_receipt_segment_status(live).usage.used==(n?0:total)+samples,"fresh count");
        fs::remove_all(live);
    }
}
void full_segments(const fs::path& root) {
    // Reuse the independently created actual 4096-row fixture, never mutate it.
    const auto live=root/"full-segments-run";
    fs::copy(root/"segments-1",live,fs::copy_options::recursive);
    const auto backup=root/"full-segments-backup",candidate=root/"full-segments-candidate";
    const auto rotate=[&] {
        const auto version=DatasetStore::committed_version(live);
        const auto saved=DatasetStore::backup_with_archive_id(live,backup,version);
        const auto stage=DatasetStore::stage_write_receipt_segment(live,version,backup,saved.archive_id,candidate);
        auto result=DatasetStore::rotate_write_receipts(live,version,backup,saved.archive_id,candidate,stage.segment_id);
        fs::remove_all(backup);fs::remove_all(candidate);
        return result;
    };
    for(unsigned n=1;n<=4096;++n) write(live,1024*1024+n,DatasetStore::committed_version(live));
    rotate();
    const auto full=DatasetStore::write_receipt_segment_status(live);
    check(full.archived_receipts==8192 && full.segment_ids.size()==2 && full.usage.used==0,"two full segments");
    const auto unchanged=DatasetStore::compact_write_receipt_segments(live,full.usage.version);
    check(unchanged.previous_version==unchanged.usage.version &&
          unchanged.segments_before==2 && unchanged.segments_after==2 && unchanged.merged_receipts==0,
          "full segments should not merge");
    for(unsigned n=1;n<=2;++n) {
        write(live,2*1024*1024+n,DatasetStore::committed_version(live));rotate();
    }
    const auto before=DatasetStore::write_receipt_segment_status(live);
    const auto merged=DatasetStore::compact_write_receipt_segments(live,before.usage.version);
    check(merged.segments_before==4 && merged.segments_after==3 && merged.merged_receipts==2,
          "only compatible small segments should merge");
    const auto status=DatasetStore::write_receipt_segment_status(live);
    check(status.archived_receipts==8194 && status.segment_ids.size()==3 && status.usage.used==0,
          "bounded merge lost history");
    for(const auto& id:full.segment_ids)
        check(std::find(status.segment_ids.begin(),status.segment_ids.end(),id)!=status.segment_ids.end(),
              "full segment identity changed");
    for(unsigned n=1;n<=4096;++n) {
        check(DatasetStore::recorded_write(live,key(n*16)).has_value(),"first full generation lost");
        check(DatasetStore::recorded_write(live,key(1024*1024+n)).has_value(),"second full generation lost");
    }
    for(unsigned n=1;n<=2;++n) check(DatasetStore::recorded_write(live,key(2*1024*1024+n)).has_value(),"small merged ID lost");
    std::cout<<"Two full 4096-receipt segments refused compaction without changing version; only 2 small segments merged, all 8194 receipts verified"<<std::endl;
    fs::remove_all(live);
}
void compare_large(const fs::path& before,const fs::path& after) {
    for(unsigned n:{1U,64U}) {
        const auto source=before/("segments-"+std::to_string(n));
        const auto result=after/("segments-"+std::to_string(n));
        const auto a=DatasetStore::write_receipt_segment_status(source),
                   b=DatasetStore::write_receipt_segment_status(result);
        check(a.archived_receipts==4096 && b.archived_receipts==4096 &&
              a.usage.used==b.usage.used && a.usage.limit==b.usage.limit,"history count changed");
        for(unsigned j=1;j<=4096;++j) {
            const auto x=DatasetStore::recorded_write(source,key(j*16));
            const auto y=DatasetStore::recorded_write(result,key(j*16));
            check(x && y && detail::receipt_archive::equal(*x,*y),"compaction changed archived receipt fields");
        }
    }
    std::cout<<"All 4096 receipts in each layout compared field-by-field before/after compaction"<<std::endl;
}
int main(int argc,char** argv) try {
    check(argc==3||argc==4||argc==5,"usage: benchmark <root> setup|run [round samples]|compare <other-root>");
    const std::string_view mode=argv[2];
    if(mode=="setup" || mode=="setup-large")setup(argv[1],mode=="setup-large");
    else if(mode=="full-limit")full_segments(argv[1]);
    else if(mode=="compare") {check(argc==4,"compare requires second root");compare_large(argv[1],argv[3]);}
    else if(mode=="first") {
        // New process, first library call. OS page cache is not forcibly cold.
        const auto start=Clock::now();
        const auto result=DatasetStore::recorded_write(argv[1],key(16));
        check(result.has_value(),"first lookup");
        std::cout<<std::chrono::duration<double,std::milli>(Clock::now()-start).count()<<std::endl;
    } else {check(argc==5,"round, samples");bench(argv[1],std::stoul(argv[3]),std::stoul(argv[4]),mode=="run-large");}
    return 0;
} catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
