// Separate fused-range before-first and far-raw controls; original A/B executable source untouched.
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <bit>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unistd.h>
#include <vector>
#if defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS) || defined(TRIPLEBIT_TEST_POSTING_WORK_COUNTERS) || defined(TRIPLEBIT_TEST_ADAPTIVE_DIRECTORY_FAULT) || defined(TRIPLEBIT_EXPERIMENTAL_POSTING_RANK_CHECKPOINTS) || defined(TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK)
#error No diagnostic timing hooks or incompatible posting representation
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || !defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || !defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error Actual B1 frozen P1 common mode required
#endif
namespace {
bool prework_barrier() noexcept {
    constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
    unsigned char grant=0, extra=0;
    ssize_t k;
    do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
    if(k!=0)return false;
    do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
    if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
    do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
    if(k!=1||grant!='G')return false;
    do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
    return k==0;
}
using Clock=std::chrono::steady_clock;
using triplebit::Id;
using triplebit::detail::Graph;
using triplebit::detail::Triple;
using Counts=std::vector<std::pair<Id,std::uint64_t>>;
static_assert(sizeof(Id)==4&&sizeof(std::pair<Id,Id>)==8,"exact typed capacity receipt units");
void require(bool pass,const char* where){if(!pass)throw std::runtime_error(where);}
std::uint64_t elapsed(Clock::time_point a,Clock::time_point b){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    require(n>0&&n<10000000000LL,"sample time bound");return static_cast<std::uint64_t>(n);
}
constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
true;
#else
false;
#endif
std::string term(const std::string& part,unsigned i=0){return "<urn:sprc-fused-control:"+part+":"+std::to_string(i)+">";}
struct Fingerprint {
    std::uint64_t value=14695981039346656037ULL;
    void byte(unsigned char c){value^=c;value*=1099511628211ULL;}
    void string(std::string_view s){for(unsigned char c:s)byte(c);byte(0);}
    void number(std::uint64_t n){for(unsigned i=0;i<64;i+=8)byte(static_cast<unsigned char>(n>>i));}
};
struct LongSpec {std::string_view name;std::size_t old_samples,samples,stride;};
constexpr std::array<LongSpec,6> long_plan{{
    {"SO_before_first",65536,65536,1},
    {"SO_far_raw_hit",16384,16384,1},
    {"SO_far_raw_miss",16384,16384,1},
    {"OS_before_first",65536,65536,1},
    {"OS_far_raw_hit",16384,16384,1},
    {"OS_far_raw_miss",16384,16384,1},
}};
std::ostringstream* receipt=nullptr;
std::size_t class_count=0,call_count=0;
std::uint64_t total_api=0,total_class_wall=0;
const LongSpec& schedule(std::string_view name,std::size_t old_samples){
    const auto it=std::find_if(long_plan.begin(),long_plan.end(),[&](const auto& x){return x.name==name;});
    require(it!=long_plan.end()&&it->old_samples==old_samples&&it->samples*it->stride<=1130496,"fixed complete invocations");
    return *it;
}
std::uint64_t bounded_ns(Clock::time_point s,Clock::time_point e){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(e-s).count();
    require(n>0&&n<180000000000LL,"whole-class wall bound");return static_cast<std::uint64_t>(n);
}
void capture(std::vector<std::uint64_t>& ns,std::uint64_t& total,std::uint64_t n){
    require(total<180000000000ULL-n,"bounded all-call clock");
    total+=n;ns.push_back(n); // ALL native invocations, no stride downsampling.
}
struct Gamma {
    std::vector<std::uint8_t> bytes;
    std::size_t bits=0;
    void bit(bool b){
        require(bits<8*1048576ULL,"bounded compressed histogram");
        if(bits%8==0)bytes.push_back(0);
        if(b)bytes.back()|=static_cast<std::uint8_t>(0x80U>>(bits%8));
        ++bits;
    }
    void positive(std::uint64_t n){
        require(n>0,"gamma positive");
        const auto w=std::bit_width(n);
        for(unsigned i=1;i<w;++i)bit(false);
        for(unsigned i=w;i>0;--i)bit((n>>(i-1))&1U);
    }
};
std::string b64(const std::vector<std::uint8_t>& bytes){
    constexpr char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string result;result.reserve(4*((bytes.size()+2)/3));
    for(std::size_t i=0;i<bytes.size();i+=3){
        std::uint32_t v=std::uint32_t{bytes[i]}<<16;
        if(i+1<bytes.size())v|=std::uint32_t{bytes[i+1]}<<8;
        if(i+2<bytes.size())v|=bytes[i+2];
        result.push_back(alphabet[(v>>18)&63]);result.push_back(alphabet[(v>>12)&63]);
        result.push_back(i+1<bytes.size()?alphabet[(v>>6)&63]:'=');
        result.push_back(i+2<bytes.size()?alphabet[v&63]:'=');
    }
    return result;
}
void emit(std::string_view name,std::string_view kind,std::size_t ops,std::size_t rows,std::uint64_t hash,
          std::size_t warm,const LongSpec& plan,std::uint64_t total,std::uint64_t class_wall,std::vector<std::uint64_t>& ns){
    const auto calls=plan.samples*plan.stride;
    require(ns.size()==calls&&ops>0&&ops<=256&&total>0&&total<=class_wall,"every exact latency");
    std::sort(ns.begin(),ns.end());Gamma histogram;std::size_t distinct=0;std::uint64_t prior=0,check_sum=0;
    for(std::size_t i=0;i<ns.size();){
        const auto n=ns[i];auto j=i+1;while(j<ns.size()&&ns[j]==n)++j;
        require(n>prior&&n<10000000000ULL&&(j-i)<180000000000ULL/n+1,"exact histogram bound");
        const auto width=j-i;require(check_sum<=total&&width<=(total-check_sum)/n,"exact histogram sum");
        check_sum+=n*width;histogram.positive(n-prior);histogram.positive(width);
        prior=n;i=j;++distinct;
    }
    require(check_sum==total&&total_api<180000000000ULL-total&&total_class_wall<180000000000ULL-class_wall,"all latencies retained");
    const auto encoded=b64(histogram.bytes);
    (*receipt)<<"CLASS "<<name<<" "<<kind<<" "<<ops<<" "<<rows<<" "<<hash<<" "<<warm<<" "
           <<calls<<" "<<distinct<<" "<<histogram.bits<<" "<<total<<" "<<class_wall<<"\nHIST "<<encoded<<"\n";
    const auto buffered=static_cast<std::streamoff>(receipt->tellp());
    require(buffered>=0&&buffered<1048576-256,"lossless buffered output <=1MiB, never truncate");
    ++class_count;call_count+=calls;total_api+=total;total_class_wall+=class_wall;
}

}
namespace triplebit::detail {
struct PostingRankTestAccess {
    static void policy(std::ostream& out,const Graph& graph,Id endpoint,bool incoming,bool high,
                       const std::vector<Id>& pids) {
        const auto* p=graph.posting(incoming?graph.incoming_:graph.outgoing_,endpoint);
        require(p&&!p->bits.empty(),"actual compressed control posting");
        std::vector<Id> want;
        if(high)for(unsigned i=0;i<4096;++i)want.push_back(pids.at(8192+2*i));
        else for(unsigned i=0;i<128;++i)want.push_back(pids.at(2048+7*i));
        const auto first=high?1170U:293U, stream=high?1171U:128U;
        const auto checkpoints=high?19U:2U, second=high?1234U:357U, second_rank=high?222U:64U;
        require(p->first_group==first&&p->bits.size()==stream&&p->counts.size()==want.size(),
                "actual first group, raw stream and cardinality geometry");
        std::uint64_t group=p->first_group;std::size_t rank=0,records=0;
        for(std::size_t i=0;i<p->bits.size();++i) {
            if(i%64==0) {
                require(rank==static_cast<std::size_t>(std::lower_bound(want.begin(),want.end(),group*7U,
                    [](Id id,std::uint64_t x){return id<x;})-want.begin()),"exact independent raw checkpoint rank");
                if(records==1)require(group==second&&rank==second_rank,"actual second checkpoint");
                if(high&&enabled)
                    require(records<p->entries.size()&&p->entries[records].first==group&&p->entries[records].second==rank,
                            "actual typed exact prefix");
                ++records;
            }
            const unsigned code=p->bits[i];const auto groups=code<128?1U:code&63U;
            require(code>0&&groups>0,"raw code validity");
            for(unsigned j=0;j<groups;++j) {
                const auto mask=code<128?code:((code&64U)?127U:0U);
                for(unsigned bit=0;bit<7;++bit)if(mask&(1U<<bit)) {
                    require(rank<want.size()&&want[rank]==(group+j)*7U+bit&&p->counts[rank]==1U,"raw exact order/count");
                    ++rank;
                }
            }
            group+=groups;
        }
        require(rank==want.size()&&records==checkpoints,"actual complete raw stream");
        require(p->bits.capacity()>=p->bits.size()&&p->counts.capacity()>=p->counts.size(),"actual capacities");
        if(high&&enabled)require(p->entries.size()==checkpoints&&p->entries.capacity()>=checkpoints&&
              p->bits.capacity()+p->entries.capacity()*sizeof(std::pair<Id,Id>)+4<want.size()*sizeof(Id),
              "exact eligible high typed budget");
        else require(p->entries.empty()&&p->entries.capacity()==0,"far raw no directory or OFF");
        for(unsigned i=0;i<256;++i) {
            if(high)require(pids.at(4096+(i*29)%64)/7U<p->first_group,"actual before-first geometry");
            else for(bool hit:{true,false}) {
                const auto id=pids.at(2048+7*(96+(i*29)%32)+(hit?0:1));
                require(id/7U-p->first_group>=64,"actual far raw no directory geometry");
            }
        }
        out<<"CONTROL_POLICY "<<(incoming?"OS":"SO")<<" "<<(high?"HIGH":"RAW")<<" "
           <<p->first_group<<" "<<p->bits.size()<<" "<<p->bits.capacity()<<" "
           <<p->entries.size()<<" "<<p->entries.capacity()<<" "<<p->counts.size()<<" "<<p->counts.capacity()
           <<" "<<second<<" "<<second_rank<<"\n";
    }
};
}
namespace {
struct Fixture {
    Graph graph;
    std::vector<Id> ids;
    Fixture(Graph g,std::vector<Id> p):graph(std::move(g)),ids(std::move(p)){}
};
Fixture control_fixture(){
    constexpr unsigned N=16384;
    std::ostringstream rdf;
    for(unsigned i=0;i<N;++i)rdf<<term("seed-s")<<" "<<term("p",i)<<" "<<term("seed-o")<<" .\n";
    for(unsigned i=0;i<4096;++i)rdf<<term("high-s")<<" "<<term("p",8192+2*i)<<" "<<term("high-o")<<" .\n";
    for(unsigned i=0;i<128;++i)rdf<<term("raw-s")<<" "<<term("p",2048+7*i)<<" "<<term("raw-o")<<" .\n";
    std::istringstream input(rdf.str());auto graph=Graph::build(input);
    require(!graph.on_disk()&&graph.size()==N+4096+128,"exact separate fixture RDF cardinality");
    std::vector<Id> ids;ids.reserve(N);
    for(unsigned i=0;i<N;++i) {
        const auto id=graph.lookup(term("p",i));require(id==(i==0?2U:i+3U),"exact seed-derived predicate ID");
        ids.push_back(id);
    }
    return Fixture(std::move(graph),std::move(ids));
}
void degree_control(const Fixture& f,bool incoming,std::string_view shape) {
    const auto high=shape=="before_first";
    const auto miss=shape!="far_raw_hit";
    const auto name=std::string(incoming?"OS_":"SO_")+std::string(shape);
    const auto endpoint=f.graph.lookup(term(high?(incoming?"high-o":"high-s"):(incoming?"raw-o":"raw-s")));
    require(endpoint!=0,"actual endpoint");
    std::array<Id,256> ps{};
    std::array<std::uint64_t,256> want{},actual{};
    Fingerprint hash;std::size_t rows=0;
    for(unsigned i=0;i<256;++i) {
        const auto j=high?4096+(i*29)%64:2048+7*(96+(i*29)%32)+(miss?1:0);
        ps[i]=f.ids.at(j);
        want[i]=high||miss?0U:1U;rows+=want[i];hash.number(want[i]);
    }
    auto run_batch=[&](){for(unsigned i=0;i<256;++i)actual[i]=f.graph.eager_count(incoming?0:endpoint,ps[i],incoming?endpoint:0);};
    for(unsigned w=0;w<16;++w){run_batch();require(actual==want,"exact warm control");}
    const auto& plan=schedule(name,high?65536:16384);
    std::vector<std::uint64_t> ns;ns.reserve(plan.samples*plan.stride);std::uint64_t total=0;
    const auto class_start=Clock::now();
    for(std::size_t i=0;i<plan.samples*plan.stride;++i) {
        const auto start=Clock::now();run_batch();const auto end=Clock::now();
        require(actual==want,"every exact timed control batch");capture(ns,total,elapsed(start,end));
    }
    emit(name,"degree_batch",256,rows,hash.value,16,plan,total,bounded_ns(class_start,Clock::now()),ns);
}
}
int main(int argc,char** argv){
    if(!prework_barrier())return 125;
    try {
        require(argc==2&&std::string_view(argv[1])=="C","separate fixed control group");
        auto start=Clock::now();
        std::ostringstream out;receipt=&out;
        out<<"SPRC FUSED CONTROL BUFFERED V1 "<<(enabled?"ON":"OFF")<<" C\n";
        const auto f=control_fixture();
        for(bool incoming:{false,true})for(bool high:{true,false}) {
            const auto endpoint=f.graph.lookup(term(high?(incoming?"high-o":"high-s"):(incoming?"raw-o":"raw-s")));
            triplebit::detail::PostingRankTestAccess::policy(out,f.graph,endpoint,incoming,high,f.ids);
        }
        for(bool incoming:{false,true})for(auto name:{"before_first","far_raw_hit","far_raw_miss"})degree_control(f,incoming,name);
        const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
        require(class_count==6&&call_count==196608&&total_api<=total_class_wall&&
            total_class_wall<=static_cast<std::uint64_t>(wall)&&wall>0&&wall<180000000000LL,"exact complete control receipt");
        out<<"DONE "<<class_count<<" "<<call_count<<" "<<total_api<<" "<<total_class_wall<<" "<<wall<<"\n";
        const auto body=out.str();require(body.size()+sizeof("B1_WORKLOAD_READY_V1\n")-1<=1048576,"absolute stdout cap");
        std::cout.write(body.data(),static_cast<std::streamsize>(body.size()));std::cout<<std::flush;
    } catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
