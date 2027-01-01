// Compile-only no-hook paired DCC baseline versus Residual Witness helper.
// Actual timing is a separate reviewed protected run.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

using Store=triplebit::Store;using Query=triplebit::Query;
using Triple=std::array<std::string,3>;using Rows=std::vector<std::vector<std::string>>;
#if defined(TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK)
#error DCC is mandatory in both matched modes
#endif
#if defined(TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL) && TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL == 1
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
void require(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string id(const char* p,unsigned n){return std::string("<urn:")+p+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream s(q);return triplebit::parse_query(s);}
struct Fixture{
    explicit Fixture(bool reverse):incoming(reverse){}
    bool incoming;
    std::set<Triple> triples;
    std::string input;
    std::set<std::string> as,bs;
    std::set<std::pair<std::string,std::string>> edges;
    void add(std::string a,std::string p,std::string b){
        if(triples.insert({a,p,b}).second)input+=a+" "+p+" "+b+" .\n";
    }
    void edge(const std::string& a,const std::string& b){
        edges.emplace(a,b);
        if(incoming)add(a,"<urn:join>",b);else add(b,"<urn:join>",a);
    }
    std::string query()const{
        return std::string("SELECT ?a { ?a <urn:a-seed> <urn:yes> . ?b <urn:b-seed> <urn:yes> . ")+
            (incoming?"?a <urn:join> ?b }":"?b <urn:join> ?a }");
    }
    Rows expected()const{
        Rows result;for(const auto& [a,b]:edges)if(as.contains(a)&&bs.contains(b))result.push_back({a});
        std::sort(result.begin(),result.end());return result; // projection multiplicity preserved
    }
};
enum class Shape{Cluster,Sparse,Broad,Boundary};
Fixture make_fixture(bool incoming,Shape shape,bool omit_some_sparse_candidates=false,bool split_absent=false){
    Fixture f{incoming};
    unsigned nblocks=shape==Shape::Cluster?16:shape==Shape::Sparse?8:shape==Shape::Broad?4:2;
    const auto n=nblocks*1024;
    // Reserve B endpoint IDs in exactly ascending input order. Predicate and
    // dummy IDs only interrupt the first insertion, not B key ordering.
    for(unsigned j=0;j<n;++j)f.add(id("b",j),"<urn:id-seed>","<urn:dummy>");
    // A split-boundary B hub has over one block of false witnesses before
    // its late true witness. Intern outside IDs before the eight true A IDs.
    if(shape==Shape::Boundary)for(unsigned j=0;j<1500;++j)
        f.add(id("outside",j),"<urn:id-seed>","<urn:dummy>");
    for(unsigned j=0;j<8;++j){
        auto a=id("a",j);f.as.insert(a);f.add(a,"<urn:a-seed>","<urn:yes>");
    }
    for(unsigned j=0;j<n;++j){
        auto b=id("b",j);
        if(omit_some_sparse_candidates&&shape==Shape::Sparse&&j%1024==100)continue;
        f.edge(j%2==0&&!(shape==Shape::Boundary&&j==0)?id("a",(j/2)%8):"<urn:outsider>",b);
    }
    if(shape==Shape::Boundary){
        for(unsigned j=0;j<1500;++j)f.edge(id("outside",j),id("b",0));
        if(!split_absent)f.edge(id("a",0),id("b",0));
    }
    const auto candidate=[&](unsigned i){auto b=id("b",i);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");};
    for(unsigned j=0;j<nblocks;++j){
        if(shape==Shape::Cluster)for(unsigned k=128;k<256;++k)candidate(j*1024+k);
        if(shape==Shape::Sparse)for(unsigned k=0;k<8;++k)candidate(j*1024+100+64*k);
        if(shape==Shape::Broad)for(unsigned k=0;k<16;++k)candidate(j*1024+16+63*k);
    }
    if(shape==Shape::Boundary){candidate(0);for(unsigned j=20;j<83;++j)candidate(j);}
    return f;
}
#include <chrono>
#include <cstdint>
#include <cerrno>
#include <unistd.h>
#include <iomanip>
#include <limits>
#if defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS)
#error Timing build must not contain diagnostic work hooks
#endif
static bool prework_barrier() noexcept {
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

constexpr unsigned repeats=3072, warmups=16;
// Exact portable compact wire: no padding or host-endian fields. The parser
// requires every class/index/ns/row-count/fingerprint in chronological order.
constexpr unsigned frame_bytes=21, header_bytes=23;
static_assert(12ULL*(header_bytes+repeats*frame_bytes)+80<1048576ULL);
static void put_le(unsigned char* p,std::uint64_t x,unsigned n) noexcept {
    for(unsigned i=0;i<n;++i){p[i]=static_cast<unsigned char>(x&255U);x>>=8;}
}
// Canonical supplementary fingerprint. Exact equality to the independent
// string multiset is checked on EVERY warmup/sample, not hash-only.
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto byte=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){require(row.size()==1,"one projected endpoint");
        for(unsigned char c:row.front())byte(c);byte(0);}
    return h;
}
void run_class(unsigned cls,const Store& store,const Query& q,const Rows& expected){
    static constexpr unsigned exact_rows[]{1024,64,32,33,1024,64,32,33,56,32,56,32};
    require(cls<12&&expected.size()==exact_rows[cls],"exact focused qualification class cardinality");
    const auto expected_hash=fingerprint(expected);
    // Independently confirm the production planner actually reaches SemiJoin.
    Rows plan_rows;
    const auto plan=store.profile_runtime(q,[&](const Store::Row& x){plan_rows.emplace_back(x.begin(),x.end());});
    std::sort(plan_rows.begin(),plan_rows.end());
    require(plan_rows==expected&&plan.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,
            "normal SemiJoin and exact warm profile");
    // Both fixed buffers are allocated before the measured loop. No native
    // stdout write or flush occurs between samples.
    std::array<std::uint64_t,repeats> samples{};
    std::array<unsigned char,repeats*frame_bytes> frames{};
    std::array<unsigned char,header_bytes> header{};
    const auto class_start=std::chrono::steady_clock::now();
    for(unsigned i=0;i<warmups+repeats;++i){
        Rows actual;
        const auto start=std::chrono::steady_clock::now();
        store.select(q,[&](const Store::Row& x){actual.emplace_back(x.begin(),x.end());});
        const auto end=std::chrono::steady_clock::now();
        // Sort and check outside timer; output materialization is inside timer.
        std::sort(actual.begin(),actual.end());
        require(actual==expected,"exact complete projected multiset");
        if(i<warmups)continue;
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        require(ns>0&&ns<10000000000LL,"bounded positive sample time");
        samples[i-warmups]=static_cast<std::uint64_t>(ns);
    }
    const auto class_end=std::chrono::steady_clock::now();
    const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(class_end-class_start).count();
    require(wall>0&&wall<180000000000LL,"bounded positive class wall");
    std::uint64_t sum=0;
    for(unsigned i=0;i<repeats;++i){
        sum+=samples[i];
        auto* frame=frames.data()+i*frame_bytes;
        frame[0]=static_cast<unsigned char>(cls);
        put_le(frame+1,i,2);
        put_le(frame+3,samples[i],8);
        put_le(frame+11,expected.size(),2);
        put_le(frame+13,expected_hash,8);
    }
    require(sum<=static_cast<std::uint64_t>(wall),"serial API time bounded by measured class wall");
    header[0]=static_cast<unsigned char>(cls);
    put_le(header.data()+1,expected.size(),2);
    put_le(header.data()+3,expected_hash,8);
    put_le(header.data()+11,warmups,2);
    put_le(header.data()+13,repeats,2);
    put_le(header.data()+15,static_cast<std::uint64_t>(wall),8);
    // Emit exactly one header and one compact chronologically ordered class
    // buffer only after class_end; actual full bag equality checked every time.
    std::cout.write(reinterpret_cast<const char*>(header.data()),header.size());
    std::cout.write(reinterpret_cast<const char*>(frames.data()),frames.size());
    std::cout.flush();
    require(static_cast<bool>(std::cout),"complete class receipt output");
}

int main(){
    if(!prework_barrier())return 2;
    try{
        std::cout<<"MODE "<<(enabled?"ON":"OFF")<<" DCC_PSRW_LONG_V1\n";
        for(unsigned orient=0;orient<2;++orient)for(unsigned s=0;s<4;++s){
            const auto f=make_fixture(orient!=0,static_cast<Shape>(s));
            std::istringstream input(f.input);const auto store=Store::build(input);
            run_class(4*orient+s,store,parse(f.query()),f.expected());
        }
        for(unsigned orient=0;orient<2;++orient)for(unsigned extra=0;extra<2;++extra){
            const auto f=extra==0 ? make_fixture(orient!=0,Shape::Sparse,true,false) : make_fixture(orient!=0,Shape::Boundary,false,true);
            std::istringstream input(f.input);const auto store=Store::build(input);
            run_class(8+2*orient+extra,store,parse(f.query()),f.expected());
        }
        std::cout<<"DONE 12 "<<(12*repeats)<<"\n";return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
