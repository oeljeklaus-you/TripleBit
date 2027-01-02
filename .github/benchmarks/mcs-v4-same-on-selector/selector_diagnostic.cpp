// Source-only selector attribution. One new diagnostic entry; no product edit.
// Link only against the exact previously qualified ON archive.
#include "triplebit.hpp"
#include "storage/graph.hpp"
#include "query/algebra.hpp"
#include "query/mandatory_count_dispatch.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <functional>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>
#if !defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) || TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 1
#error ON-only diagnostic
#endif
namespace {
using namespace triplebit;
using detail::Graph;
using Clock=std::chrono::steady_clock;
using U=std::uint64_t;
using Entry=decltype(&detail::execute_algebra);
static_assert(std::is_same_v<Entry,decltype(&detail::execute_algebra_dispatch)>);
constexpr std::array<Entry,2> entries{&detail::execute_algebra,&detail::execute_algebra_dispatch};
constexpr unsigned sample_count=32, segments=12, warmups=32;
#include "fixtures.hpp"
constexpr std::array<std::array<U,9>,6> expected{{
{{0,0,4096,1,0,2,8192,8,28547}},
{{1,16384,16384,1,0,2,256,2,704}},
{{1,127,127,1,2,2,255,2,766}},
{{1,128,128,1,2,129,256,129,13081}},
{{1,4096,4096,1,64,2,8192,8,24450}},
{{1,4096,4096,1,64,2,8192,8,28547}}
}};
void need(bool x,const char* why){if(!x)throw std::runtime_error(why);}
void u32(std::vector<unsigned char>& b,U n){need(n<=UINT32_MAX,"u32");for(unsigned i=0;i<4;++i)b.push_back(static_cast<unsigned char>(n>>(8*i)));}
void u64(std::vector<unsigned char>& b,U n){for(unsigned i=0;i<8;++i)b.push_back(static_cast<unsigned char>(n>>(8*i)));}
U ns(Clock::time_point a,Clock::time_point b){auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(n>=0,"clock");return static_cast<U>(n);}
std::string iri(char p,unsigned i){return "<urn:mcs:"+std::string(1,p)+std::to_string(i)+">";}
Graph build(const Spec& c){
    std::string text;
    for(unsigned i=0;i<c.p;++i)text+=iri('a',i)+" <urn:mcs:p> "+iri('h',i%c.hubs)+" .\n";
    for(unsigned i=0;i<c.q;++i)text+=iri('h',i%c.hubs+c.offset)+" <urn:mcs:q> "+iri('b',i)+" .\n";
    std::istringstream input(text);Graph graph=Graph::build(input);
    need(graph.size()==c.graph&&!graph.on_disk()&&!graph.has_statistics()&&!graph.has_dataset_blanks(),"exact resident graph");
    return graph;
}
Query query(const Spec& c){std::istringstream in(c.query);auto q=parse_query(in);need(q.aggregates.size()==1&&q.projection.size()==1&&q.projection[0]=="count","parsed count");return q;}
unsigned route(const QueryPlan& p){
    need(p.strategy==QueryPlan::Strategy::Algebra&&p.workers==1,"algebra serial route");
    const auto count=[&](const char* s){return std::count(p.operators.begin(),p.operators.end(),s);};
    const auto f=count("factorized-star-count"),m=count("mandatory-count-sink");
    need(f<=1&&m<=1&&f+m<=1,"exclusive route");return m?2:(f?1:0);
}
// Runtime-selected entry, same typed callsite; static review must reject
// cloned or differently instrumented A/B timed bodies before any native.
[[gnu::noinline,gnu::noclone]] void invoke(Entry entry,const Graph& g,const Query& q,
    const std::function<void(const Store::Row&)>& emit,QueryPlan* plan=nullptr,QueryProfile* profile=nullptr){
    entry(g,q,emit,plan,profile,{}, {},0,1,false);
}
using Counters=std::array<U,9>;
Counters verify_profile(Entry e,const Graph& g,const Query& q,const std::function<void(const Store::Row&)>& emit,
    unsigned& seen,std::string& observed,const std::string& want,const Spec& c,const Counters& frozen,
    std::vector<std::string>& operations){
    seen=0;observed.clear();QueryPlan plan;
    invoke(e,g,q,emit,&plan);
    need(seen==0&&route(plan)==c.on_route,"same explain route");
    if(operations.empty())operations=plan.operators;else need(operations==plan.operators,"same explain operators");
    seen=0;observed.clear();QueryProfile profile;
    invoke(e,g,q,emit,&profile.plan,&profile);
    need(seen==1&&observed==want&&profile.output_rows==1&&profile.actual_strategy==QueryPlan::Strategy::Algebra&&profile.workers==1&&route(profile.plan)==c.on_route&&profile.plan.operators==operations,"same exact profile and scalar");
    auto& a=profile.algebra;auto& sc=a.scans;
    need(sc.disk_reads==0&&sc.disk_hits==0,"resident profile");
    Counters v{profile.bgp_subplans,profile.bgp_rows,a.aggregate_input_rows,a.aggregate_groups,a.count_batches,sc.opens,sc.rows,sc.chunks,sc.decoded_bytes};
    need(v==frozen,"exact prior nine logical and physical counters");
    return v;
}
constexpr std::array<unsigned,12> schedule_even{0,1,1,0,1,0,0,1,0,0,1,1};
constexpr std::array<unsigned,12> schedule_odd{1,0,0,1,0,1,1,0,1,1,0,0};
void one(unsigned group,unsigned ordinal,std::vector<unsigned char>& out){
    const auto& c=cases[ordinal];const auto& pinned=expected[ordinal-4];
    const Graph graph=build(c);const Query q=query(c);
    const auto want="\""+std::to_string(c.scalar)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    unsigned seen=0;std::string observed;observed.reserve(80);
    const std::function<void(const Store::Row&)> emit=[&](const Store::Row& row){need(seen==0&&row.size()==1,"one scalar");observed.assign(row[0]);++seen;};
    const auto reset=[&]{seen=0;observed.clear();};
    const auto verify=[&]{need(seen==1&&observed==want,"exact scalar lexical");};
    const auto& schedule=(group+ordinal)%2?schedule_odd:schedule_even;
    std::vector<std::string> operations;
    std::array<Counters,4> profiles{};
    for(unsigned r=0;r<2;++r)profiles[r]=verify_profile(entries[r],graph,q,emit,seen,observed,want,c,pinned,operations);
    // Equal warmup, same graph, no mode-dependent callback or per-loop hooks.
    for(unsigned i=0;i<warmups;++i)for(unsigned r=0;r<2;++r){reset();invoke(entries[(r+group+ordinal+i)%2],graph,q,emit);verify();}
    u32(out,ordinal);u32(out,c.graph);u32(out,c.scalar);u32(out,c.bag);u32(out,c.inner);u32(out,c.on_route);
    for(unsigned segment=0;segment<segments;++segment){
        const auto r=schedule[segment];const auto entry=entries[r];std::array<U,sample_count> raw{};U sum=0;
        const auto wall_begin=Clock::now();
        for(unsigned sample=0;sample<sample_count;++sample)for(unsigned inner=0;inner<c.inner;++inner){
            reset();const auto a=Clock::now();invoke(entry,graph,q,emit);const auto b=Clock::now();
            U elapsed=ns(a,b);need(elapsed>0&&elapsed<=UINT32_MAX&&sum<=175000000000ULL-elapsed,"bounded API");
            sum+=elapsed;verify();if(inner==(sample+segment*sample_count)%c.inner)raw[sample]=elapsed;
        }
        const auto wall=ns(wall_begin,Clock::now());need(wall>=sum&&wall<=175000000000ULL,"bounded wall");
        u32(out,segment);u32(out,r);u32(out,sample_count*c.inner);u64(out,sum);u64(out,wall);
        for(auto v:raw)u32(out,v);
    }
    for(unsigned r=0;r<2;++r)profiles[r+2]=verify_profile(entries[r],graph,q,emit,seen,observed,want,c,pinned,operations);
    need(graph.size()==c.graph,"same immutable graph");
    for(const auto& v:profiles)for(auto n:v)u64(out,n);
    u32(out,observed.size());need(observed.size()<=80&&observed==want,"lexical cap");for(unsigned i=0;i<80;++i)out.push_back(i<observed.size()?static_cast<unsigned char>(observed[i]):0);
}
void zero_qualification(){
    const auto& c=cases[3];const Graph graph=build(c);const Query q=query(c);
    std::string result;unsigned seen=0;
    const std::function<void(const Store::Row&)> emit=[&](const Store::Row& r){need(seen==0&&r.size()==1,"one zero scalar");result=r[0];++seen;};
    for(unsigned i=0;i<2;++i){
        QueryPlan plan;invoke(entries[i],graph,q,emit,&plan);need(seen==0&&route(plan)==(i?2:0),"zero excluded from decline timing");
        invoke(entries[i],graph,q,emit);need(seen==1&&result=="\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>","exact zero lexical");seen=0;
    }
}
int qualify(){
    zero_qualification();
    std::vector<unsigned char> out;
    for(char c:std::string_view("MCSDQ001"))out.push_back(c);
    u32(out,6);u32(out,24);u32(out,2);
    for(unsigned ordinal=4;ordinal<10;++ordinal){
        const auto& c=cases[ordinal];const Graph graph=build(c);const Query q=query(c);
        const auto want="\""+std::to_string(c.scalar)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";
        unsigned seen=0;std::string observed;observed.reserve(80);
        const std::function<void(const Store::Row&)> emit=[&](const Store::Row& row){need(seen==0&&row.size()==1,"one scalar");observed.assign(row[0]);++seen;};
        std::vector<std::string> operations;
        u32(out,ordinal);u32(out,c.graph);u32(out,c.scalar);u32(out,c.bag);u32(out,c.on_route);
        for(unsigned r=0;r<2;++r){
            const auto v=verify_profile(entries[r],graph,q,emit,seen,observed,want,c,expected[ordinal-4],operations);
            seen=0;observed.clear();invoke(entries[r],graph,q,emit);need(seen==1&&observed==want,"same untimed scalar");
            for(auto n:v)u64(out,n);
        }
        need(graph.size()==c.graph,"same immutable qualification graph");
        u32(out,observed.size());need(observed.size()<=80,"lexical cap");
        for(unsigned i=0;i<80;++i)out.push_back(i<observed.size()?static_cast<unsigned char>(observed[i]):0);
    }
    for(char c:std::string_view("MCSD_QUALIFY_CLOSED"))out.push_back(c);
    need(out.size()<=32768,"bounded qualification packet");
    std::cout.write(reinterpret_cast<const char*>(out.data()),static_cast<std::streamsize>(out.size()));need(std::cout.good(),"exact output");return 0;
}
}
int main(int argc,char** argv){
    try{
        if(argc==2&&std::string_view(argv[1])=="--qualify")return qualify();
        need(argc==2&&std::string_view(argv[1]).size()==1&&argv[1][0]>='0'&&argv[1][0]<='3',"fixed diagnostic group");
        const auto group=unsigned(argv[1][0]-'0');zero_qualification();
        std::vector<unsigned char> out;out.reserve(32768);
        for(char c:std::string_view("MCSD0001"))out.push_back(c);
        u32(out,group);u32(out,6);u32(out,segments);u32(out,sample_count);u32(out,warmups);
        std::array<U,1024> clock{};for(auto& n:clock){auto a=Clock::now();auto b=Clock::now();n=ns(a,b);}
        std::sort(clock.begin(),clock.end());u32(out,clock.front());u32(out,clock[511]);u32(out,clock[1013]);
        for(unsigned i=4;i<10;++i)one(group,i,out);
        for(char c:std::string_view("MCS_DIAGNOSTIC_CLOSED"))out.push_back(c);
        need(out.size()<=32768,"bounded packet");std::cout.write(reinterpret_cast<const char*>(out.data()),static_cast<std::streamsize>(out.size()));need(std::cout.good(),"exact output");return 0;
    }catch(const std::exception& e){std::cerr<<"MCS diagnostic failure: "<<e.what()<<'\n';return 2;}
}
