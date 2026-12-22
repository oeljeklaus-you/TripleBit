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
void setup(const fs::path& root) {
    fs::create_directories(root);
    for(unsigned n : {0U,1U,8U,32U,64U}) {
        const auto live=root/("segments-"+std::to_string(n));
        DatasetStore::create(live,Dataset{Store{}});
        DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
        for(unsigned j=1;j<=64;++j) {
            write(live,j*16,DatasetStore::committed_version(live));
            if(n && j%(64/n)==0) {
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
        check(status.segment_ids.size()==n && status.usage.used==(n?0:64),"setup count");
        check(DatasetStore::health(live).wal_segments==0,"wal not cleared");
        for(unsigned j=1;j<=64;++j) check(DatasetStore::recorded_write(live,key(j*16)).has_value(),"missing history");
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
void bench(const fs::path& root,unsigned round,unsigned samples) {
    // Alternate order to reduce drift. Copy independent original fixtures for each worker.
    const std::vector<unsigned> order=round%2?std::vector<unsigned>{64,32,8,1,0}:std::vector<unsigned>{0,1,8,32,64};
    for(unsigned n:order) for(auto budget:{std::size_t(0),std::size_t(64*1024*1024)}) {
        const auto mode=budget?"native-bounded":"native-ordinary";
        const auto source=root/("segments-"+std::to_string(n)),live=root/"native-run";
        fs::copy(source,live,fs::copy_options::recursive);
        const auto effective=DatasetStore::write_receipt_segment_status(live).segment_ids.size();
        const auto old=DatasetStore::recorded_write(live,key(16));
        check(old.has_value(),"old receipt");
        for(unsigned i=0;i<8;++i) (void)DatasetStore::recorded_write(live,key((i+1)*16));
        measure(n,effective,mode,"known_lookup",samples,[&](unsigned j){
            check(DatasetStore::recorded_write(live,key((1+j%64)*16)).has_value(),"lookup");
        });
        measure(n,effective,mode,"gap_lookup",samples,[&](unsigned j){
            check(!DatasetStore::recorded_write(live,key((1+j%63)*16+1)).has_value(),"gap");
        });
        measure(n,effective,mode,"replay",samples,[&](unsigned j){
            const auto result=write(live,16,old->previous_version,budget);
            check(result.committed_version==old->committed_version,"replay");
            (void)j;
        });
        std::vector<double> fresh;
        for(unsigned j=0;j<samples;++j) {
            const auto version=DatasetStore::committed_version(live);
            const auto start=Clock::now();
            auto r=write(live,4096+j,version,budget);
            fresh.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
            check(r.changes.inserted==0 && r.previous_version==version,"fresh receipt");
        }
        std::sort(fresh.begin(),fresh.end());
        std::cout<<"{\"source_segments\":"<<n<<",\"segment_count\":"<<effective<<",\"mode\":\""<<mode<<"\",\"op\":\"fresh_noop_write\",\"samples\":"<<samples
                 <<",\"p50_ms\":"<<fresh[samples/2]<<",\"p95_ms\":"<<fresh[(samples*95+99)/100-1]<<"}"<<std::endl;
        check(DatasetStore::write_receipt_segment_status(live).usage.used==(n?0:64)+samples,"fresh count");
        fs::remove_all(live);
    }
}
int main(int argc,char** argv) try {
    check(argc==3||argc==5,"usage: benchmark <root> setup|run [round samples]");
    if(std::string_view(argv[2])=="setup")setup(argv[1]);
    else {check(argc==5,"round, samples");bench(argv[1],std::stoul(argv[3]),std::stoul(argv[4]));}
    return 0;
} catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
