// Source-only future matched resident BC00 versus BC11 architecture overhead.
// Fixed same four exact actual diagnostic fixtures; no timing authorized here.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>
#if defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS) || defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error exact nohook A=0 default feature stack only
#endif
namespace {
using triplebit::Store;using triplebit::Query;using Strategy=triplebit::QueryPlan::Strategy;
enum class CK {Ordinary=0,CountMetadata=1,FactorizedStar=3};
using Rows=std::vector<std::vector<std::string>>;
void need(bool x,const char* why){if(!x)throw std::runtime_error(why);}
bool gate() noexcept{
    constexpr char marker[]="B1_WORKLOAD_READY_V1\n";ssize_t n;unsigned char g=0,e=0;
    do{n=::write(STDOUT_FILENO,marker,sizeof(marker)-1);}while(n<0&&errno==EINTR);
    if(n!=static_cast<ssize_t>(sizeof(marker)-1))return false;
    do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);if(n!=1||g!='G')return false;
    do{n=::read(STDIN_FILENO,&e,1);}while(n<0&&errno==EINTR);return n==0;
}
std::string I(std::string_view s){return "<urn:phys:"+std::string(s)+">";}
std::string T(std::string_view s,unsigned i){const auto n=std::to_string(i);need(n.size()<=6,"bounded IRI");return I(std::string(s)+std::string(6-n.size(),'0')+n);}
std::string triple(const std::string&s,const std::string&p,const std::string&o){return s+" "+p+" "+o+" .\n";}
std::string term_count(unsigned n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
std::string B(std::string a,std::string p,std::string b){return a+" "+p+" "+b+" . ";}
std::string Q(std::string v,std::string b){return "SELECT "+v+" WHERE { "+b+" }";}
std::uint64_t hash(std::string_view s,std::uint64_t h=14695981039346656037ULL){for(unsigned char c:s){h^=c;h*=1099511628211ULL;}return h;}
std::uint64_t bag_hash(const Rows& rows){std::uint64_t h=14695981039346656037ULL;for(const auto& r:rows){for(const auto& t:r){h=hash(t,h);h=hash(std::string_view("\0",1),h);}h=hash(std::string_view("\xff",1),h);}return h;}
struct Fixture{std::string data,query;Rows expected;std::uint64_t raw=0,unique=0,input=0,bgp=0;CK producer=CK::Ordinary;std::string label;};
Fixture fixture(unsigned cls){
    Fixture f;const auto p=I("p"),q=I("q");
    if(cls==0||cls==2){
        for(unsigned i=0;i<16384;++i)f.data+=triple(T("s",i),p,T("o",i));
        f.raw=f.unique=f.input=16384;
        if(cls==0){f.query=Q("(COUNT(*) AS ?n) (COUNT(?absent) AS ?u)",B("?s",p,"?o"));f.expected={{term_count(16384),term_count(0)}};f.producer=CK::CountMetadata;f.label="eager-index-count";}
        else{f.query=Q("(COUNT(DISTINCT ?o) AS ?n)",B("?s",p,"?o"));f.expected={{term_count(16384)}};}
    }else if(cls==1||cls==3){
        const unsigned n=cls==1?4096:512;
        for(unsigned i=0;i<n;++i){const auto h=T("h",i);for(unsigned j=0;j<4;++j)f.data+=triple(h,p,T("a",4*i+j));for(unsigned j=0;j<3;++j)f.data+=triple(h,q,T("b",3*i+j));}
        f.raw=f.unique=7*n;f.input=12*n;
        if(cls==1){f.query=Q("(COUNT(*) AS ?n)",B("?h",p,"?a")+B("?h",q,"?b"));f.expected={{term_count(49152)}};f.producer=CK::FactorizedStar;f.label="factorized-star-count";}
        else{f.data+=triple(T("h",0),p,T("a",0))+triple(T("h",0),q,T("b",0));f.raw+=2;f.query=Q("(COUNT(DISTINCT ?a) AS ?n)",B("?h",p,"?a")+B("?h",q,"?b"));f.expected={{term_count(2048)}};f.bgp=6144;}
    }else need(false,"fixed class");
    return f;
}
constexpr unsigned warm=16,frame=256;
constexpr std::array<unsigned,4> samples{65536,256,128,256};
using Physical=std::array<std::uint64_t,11>;
// Actual same source diagnostic 52792906487 canonical following all four
// BC cells, not assumed estimates or new algorithm claims.
constexpr std::array<Physical,4> expected_physical{{
    {0,0,0,0,0,0,0,0,0,0,0},
    {2,28672,28,100240,0,0,0,0,0,0,0},
    {1,16384,16,57282,0,0,0,0,0,0,0},
    {2,3584,4,10640,0,0,0,0,0,0,0}
}};
struct Verify {
    Rows want,rows;std::size_t used=0;
    explicit Verify(const Rows& x):want(x),rows(x){need(want.size()==1,"one exact projected aggregate row");}
    void clear(){used=0;}
    void emit(const Store::Row& r){need(used<rows.size()&&r.size()==rows[used].size(),"bounded exact callback size");
        for(std::size_t i=0;i<r.size();++i)rows[used][i]=r[i];++used;}
    void check(){need(used==want.size()&&rows==want,"exact projected lexical result every call");}
};
Physical preclock(const Store& store,const Query& q,const Fixture& f,Verify& v,unsigned cls){
    v.clear();const auto p=store.profile_runtime(q,[&](const Store::Row& row){v.emit(row);},1);v.check();
    need(p.actual_strategy==Strategy::Algebra&&p.plan.strategy==Strategy::Algebra&&p.workers==1&&p.output_rows==1,"actual unforced outer strategy");
    need(p.bgp_subplans==unsigned(cls==3)&&p.bgp_rows==f.bgp&&p.algebra.aggregate_input_rows==f.input&&p.algebra.aggregate_groups==1,"exact actual nested BGP/profile logical counters");
    std::vector<std::string> labels;for(const auto& x:p.plan.operators)if(x=="eager-index-count"||x=="count-id-scan"||x=="factorized-star-count"||x=="bounded-group-id-count")labels.push_back(x);
    need(labels==(f.label.empty()?std::vector<std::string>{}:std::vector<std::string>{f.label}),"exact original producer label");
    const auto& a=p.algebra;const auto& scan=a.scans;
    Physical phi{scan.opens,scan.rows,scan.chunks,scan.decoded_bytes,scan.disk_reads,scan.disk_hits,a.count_batches,a.group_peak_rows,a.aggregate_distinct_peak_rows,a.group_spill_runs,a.aggregate_distinct_spill_runs};
    need(phi==expected_physical.at(cls),"exact previously directly observed physical work; no fabricated stats");
    v.clear();store.select_parallel(q,[&](const Store::Row& row){v.emit(row);},1);v.check();
    return phi;
}
void cancel(const Store& store,const Query& q){
    for(bool before:{true,false}){unsigned n=0;bool cancelled=false;std::stop_source stop;if(before)stop.request_stop();
        try{store.select_parallel(q,[&](const Store::Row&){++n;stop.request_stop();},1,stop.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
        need(cancelled&&n==unsigned(!before),"exact cancellation check outside all measured calls");}
}
void run(unsigned cls){
    const auto f=fixture(cls);std::istringstream nt(f.data),sparql(f.query);const auto store=Store::build(nt);const auto q=triplebit::parse_query(sparql);
    need(store.size()==f.unique&&std::count(f.data.begin(),f.data.end(),'\n')==static_cast<long>(f.raw),"exact raw and RDF-set cardinality");
    Verify verify(f.expected);const auto phi=preclock(store,q,f,verify,cls);
    if(cls>=2)cancel(store,q);
    const auto n=samples.at(cls);
    std::cout<<"CLASS "<<cls<<' '<<n<<' '<<warm<<' '<<f.raw<<' '<<f.unique<<' '<<hash(f.data)<<' '<<hash(f.query)<<' '<<bag_hash(f.expected)<<' '<<unsigned(f.producer)<<' '<<unsigned(cls==3)<<' '<<f.bgp<<' '<<f.input<<" 1 1 1 8";
    for(auto v:phi)std::cout<<' '<<v;
    std::cout<<' '<<(f.label.empty()?"-":f.label)<<'\n'<<std::flush;
    std::vector<std::uint64_t> ns(n);
    std::chrono::steady_clock::time_point class_begin;
    for(unsigned i=0;i<warm+n;++i){
        // The direct class wall begins after all warmups and before the
        // first measured clear; it includes per-call checking and loop work.
        if(i==warm)class_begin=std::chrono::steady_clock::now();
        verify.clear();const auto begin=std::chrono::steady_clock::now();
        store.select_parallel(q,[&](const Store::Row& row){verify.emit(row);},1);
        const auto end=std::chrono::steady_clock::now();
        verify.check();if(i<warm)continue;
        const auto dt=std::chrono::duration_cast<std::chrono::nanoseconds>(end-begin).count();
        need(dt>0&&dt<10000000000LL,"exact positive bounded nanoseconds");ns[i-warm]=dt;
    }
    const auto class_end=std::chrono::steady_clock::now();
    const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(class_end-class_begin).count();
    std::uint64_t api_sum=0;
    for(const auto dt:ns){need(dt>0&&dt<10000000000ULL&&api_sum<=UINT64_MAX-dt,"bounded exact API sum");api_sum+=dt;}
    need(wall>0&&wall<180000000000LL&&static_cast<std::uint64_t>(wall)>=api_sum,"exact direct class wall encloses serial API intervals");
    // Buffer whole timed class and all checks before writing WALL or samples:
    // no stdout/output packing inside either timed API or class wall.
    std::cout<<"WALL "<<cls<<' '<<wall<<' '<<api_sum<<'\n';
    for(unsigned offset=0;offset<n;offset+=frame){
        auto used=std::min(frame,n-offset);std::array<char,frame*5> bytes{};std::size_t len=0;
        for(unsigned j=0;j<used;++j){auto x=ns[offset+j];do{auto z=static_cast<unsigned char>(x&127);x>>=7;need(len<bytes.size(),"canonical frame bound");bytes[len++]=static_cast<char>(z|(x?128:0));}while(x);}
        std::cout<<"TIMES "<<cls<<' '<<offset<<' '<<used<<' '<<len<<'\n';std::cout.write(bytes.data(),static_cast<std::streamsize>(len));std::cout<<'\n';
    }
    std::cout<<std::flush;need(bool(std::cout),"complete exact class output");
}
}
int main(){
    if(!gate())return 2;
    try{
        std::cout<<"SCOPE PHYSICAL-BC-RESIDENT-LEB128-V2\n";
        for(unsigned cls=0;cls<samples.size();++cls)run(cls);
        std::cout<<"DONE 4 66176\n"<<std::flush;return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
