// Prospective clean synthetic MCS timing. No corpus or external input.
#include "triplebit.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <iterator>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#if defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) && TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK
constexpr unsigned mode=1;
#else
constexpr unsigned mode=0;
#endif
namespace {
using Clock=std::chrono::steady_clock;
using triplebit::Store;
using U=std::uint64_t;
constexpr unsigned samples=384,warmups=32;
#include "fixtures.hpp"
void need(bool x,const char* why){if(!x)throw std::runtime_error(why);}
void u32(std::vector<unsigned char>& b,U n){need(n<=UINT32_MAX,"u32");for(unsigned i=0;i<4;++i)b.push_back(static_cast<unsigned char>(n>>(8*i)));}
void u64(std::vector<unsigned char>& b,U n){for(unsigned i=0;i<8;++i)b.push_back(static_cast<unsigned char>(n>>(8*i)));}
U ns(Clock::time_point a,Clock::time_point b){const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(n>=0,"clock");return static_cast<U>(n);}
std::string iri(char p,unsigned i){return "<urn:mcs:"+std::string(1,p)+std::to_string(i)+">";}
Store build(const Spec& c){
    std::string text;
    for(unsigned i=0;i<c.p;++i)text+=iri('a',i)+" <urn:mcs:p> "+iri('h',i%c.hubs)+" .\n";
    for(unsigned i=0;i<c.q;++i)text+=iri('h',i%c.hubs+c.offset)+" <urn:mcs:q> "+iri('b',i)+" .\n";
    std::istringstream input(text);auto store=Store::build(input);need(store.size()==c.graph,"exact graph");return store;
}
triplebit::Query query(const Spec& c){std::istringstream in(c.query);auto q=triplebit::parse_query(in);need(q.aggregates.size()==1&&q.projection.size()==1&&q.projection[0]=="count","parsed count");return q;}
unsigned route(const triplebit::QueryPlan& p){
    need(p.strategy==triplebit::QueryPlan::Strategy::Algebra&&p.workers==1,"algebra serial route");
    const auto count=[&](const char* s){return std::count(p.operators.begin(),p.operators.end(),s);};
    const auto f=count("factorized-star-count"),m=count("mandatory-count-sink");
    need(f<=1&&m<=1&&f+m<=1,"exclusive route");return m?2:(f?1:0);
}
void one(unsigned ordinal,const Spec& c,std::vector<unsigned char>& out){
    auto store=build(c);const auto q=query(c);const auto want="\""+std::to_string(c.scalar)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    unsigned seen=0;std::string observed;observed.reserve(80);
    const auto emit=[&](const Store::Row& row){need(seen==0&&row.size()==1,"one scalar row");observed.assign(row[0]);++seen;};
    const auto reset=[&]{seen=0;observed.clear();};
    const auto verify=[&]{need(seen==1&&observed==want,"exact scalar lexical");};
    const auto plan=store.explain(q,1);const unsigned r=route(plan);
    need(r==(mode?c.on_route:c.off_route),"fixed route");
    for(unsigned i=0;i<warmups;++i){reset();store.select(q,emit);verify();}
    std::array<U,samples> raw{};U sum=0;
    const auto wall_begin=Clock::now();
    for(unsigned sample=0;sample<samples;++sample){
        for(unsigned inner=0;inner<c.inner;++inner){
            reset();const auto a=Clock::now();store.select(q,emit);const auto b=Clock::now();
            const U elapsed=ns(a,b);need(elapsed>0&&elapsed<=UINT32_MAX&&sum<=175000000000ULL-elapsed,"bounded API");
            sum+=elapsed;verify();if(inner==sample%c.inner)raw[sample]=elapsed;
        }
    }
    const U wall=ns(wall_begin,Clock::now());need(wall>=sum&&wall<=175000000000ULL,"bounded wall");
    const auto after=store.explain(q,1);need(route(after)==r&&after.operators==plan.operators,"exact repeat plan");
    reset();const auto profile=store.profile(q,emit,1);verify();
    need(profile.actual_strategy==triplebit::QueryPlan::Strategy::Algebra&&profile.workers==1&&profile.output_rows==1&&route(profile.plan)==r&&profile.plan.operators==plan.operators,"exact profile route");
    const auto& scan=profile.algebra.scans;need(scan.disk_reads==0&&scan.disk_hits==0,"resident scan");
    need(store.size()==c.graph,"immutable graph");
    u32(out,ordinal);u32(out,c.graph);u32(out,c.scalar);u32(out,c.bag);u32(out,c.inner);u32(out,samples*c.inner);u32(out,warmups);u32(out,r);
    u64(out,sum);u64(out,wall);u64(out,profile.bgp_subplans);u64(out,profile.bgp_rows);
    u64(out,profile.algebra.aggregate_input_rows);u64(out,profile.algebra.aggregate_groups);u64(out,profile.algebra.count_batches);
    u64(out,scan.opens);u64(out,scan.rows);u64(out,scan.chunks);u64(out,scan.decoded_bytes);
    u32(out,observed.size());need(observed.size()<=80,"lexical cap");for(unsigned i=0;i<80;++i)out.push_back(i<observed.size()?static_cast<unsigned char>(observed[i]):0);
    for(auto d:raw)u32(out,d);
}
triplebit::Query direct_query(const triplebit::Query& parsed){
    triplebit::Query out;
    need(parsed.group&&parsed.group->steps.size()==2&&parsed.aggregates.size()==1,"exact direct qualification shape");
    for(const auto& step:parsed.group->steps){
        need(step.kind==triplebit::Query::Step::Kind::Triple&&!step.has_path(),"plain direct qualification triples");
        out.patterns.push_back(step.pattern);
    }
    out.projection={"count"};
    auto aggregate=parsed.aggregates.front();aggregate.alias="count";aggregate.hidden=false;
    out.aggregates.push_back(std::move(aggregate));
    return out;
}
void qualify_case(unsigned ordinal,const Spec& c,bool direct,std::vector<unsigned char>& out){
    auto store=build(c);const auto parsed=query(c);const auto q=direct?direct_query(parsed):parsed;
    need(!direct||(!q.group&&q.patterns.size()==2),"actual direct shape");
    const auto want="\""+std::to_string(c.scalar)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    std::string observed;unsigned seen=0;
    auto emit=[&](const Store::Row& row){need(seen==0&&row.size()==1&&row[0]==want,"exact qualification scalar");observed=row[0];++seen;};
    auto verify=[&]{need(seen==1&&observed==want,"exact qualification callback closure");seen=0;};
    const auto plan=store.explain(q,1);const unsigned expected=mode?c.on_route:c.off_route;
    need(route(plan)==expected,"exact qualification explain");
    store.select(q,emit);verify();
    const auto profile=store.profile(q,emit,1);verify();
    need(profile.actual_strategy==triplebit::QueryPlan::Strategy::Algebra&&profile.workers==1&&profile.output_rows==1&&route(profile.plan)==expected&&profile.plan.operators==plan.operators,"exact qualification profile route");
    const auto& scan=profile.algebra.scans;need(scan.disk_reads==0&&scan.disk_hits==0,"resident qualification scan");
    store.select(q,emit);verify();
    const auto after=store.explain(q,1);need(route(after)==expected&&after.operators==plan.operators&&store.size()==c.graph,"exact qualification repeat plan and immutable graph");
    u32(out,ordinal);u32(out,direct?1:0);u32(out,c.graph);u32(out,c.scalar);u32(out,c.bag);u32(out,expected);u32(out,3);
    u64(out,profile.bgp_subplans);u64(out,profile.bgp_rows);u64(out,profile.algebra.aggregate_input_rows);u64(out,profile.algebra.aggregate_groups);u64(out,profile.algebra.count_batches);
    u64(out,scan.opens);u64(out,scan.rows);u64(out,scan.chunks);u64(out,scan.decoded_bytes);
    u32(out,observed.size());need(observed.size()<=80,"qualification lexical cap");
    for(unsigned i=0;i<80;++i)out.push_back(i<observed.size()?static_cast<unsigned char>(observed[i]):0);
}
int qualify(){
    std::vector<unsigned char> out;out.reserve(8192);
    for(char c:std::string_view("MCSQ0001"))out.push_back(c);
    u32(out,mode);u32(out,19);u32(out,57);
    for(unsigned i=0;i<std::size(cases);++i)qualify_case(i,cases[i],false,out);
    // Original filter semantics are not representable by the plain flat
    // Query.patterns path. Never drop that filter to manufacture a direct case.
    for(unsigned i=0;i+1<std::size(cases);++i)qualify_case(i,cases[i],true,out);
    for(char c:std::string_view("MCS_QUALIFY_CLOSED"))out.push_back(c);
    need(out.size()<=8192,"exact bounded qualification packet");
    std::cout.write(reinterpret_cast<const char*>(out.data()),static_cast<std::streamsize>(out.size()));need(std::cout.good(),"exact qualification output");
    return 0;
}

}
int main(int argc,char** argv){
    try {
        if(argc==2&&std::string_view(argv[1])=="--qualify")return qualify();
        need(argc==1,"zero args");std::vector<unsigned char> out;out.reserve(32768);
        for(char c:std::string_view("MCSP0001"))out.push_back(c);
        u32(out,mode);u32(out,std::size(cases));u32(out,samples);u32(out,warmups);
        std::array<U,1024> clock{};for(auto& n:clock){const auto a=Clock::now();const auto b=Clock::now();n=ns(a,b);}
        std::sort(clock.begin(),clock.end());u32(out,clock.front());u32(out,clock[511]);u32(out,clock[1013]);
        for(unsigned i=0;i<std::size(cases);++i)one(i,cases[i],out);
        for(char c:std::string_view("MCS_SYNTHETIC_CLOSED"))out.push_back(c);
        need(out.size()<=32768,"bounded packet");std::cout.write(reinterpret_cast<const char*>(out.data()),static_cast<std::streamsize>(out.size()));need(std::cout.good(),"exact output");
        return 0;
    }catch(const std::exception& e){std::cerr<<"MCS synthetic failure: "<<e.what()<<'\n';return 2;}
}
