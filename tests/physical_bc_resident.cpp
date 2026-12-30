// Correctness/route qualification only. No clock, file fixture, or timing.
// Four B/C switch cells; A absent. Existing observers only.
#include <triplebit.hpp>
#include "query/basic_root_test.hpp"
#include "query/aggregate_producer_test.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>
#if !defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || !defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS)
#error both actual diagnostic observers required
#endif
#if defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error A and other private modes must be absent
#endif
namespace {
using triplebit::Store;using triplebit::Query;using Strategy=triplebit::QueryPlan::Strategy;
using RS=triplebit::detail::BasicRootStage;using RO=triplebit::detail::BasicRootObservation;
using CS=triplebit::detail::AggregateProducerStage;using CK=triplebit::detail::AggregateProducerKind;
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
struct Trace{
    struct Event {bool c=false;RO root{};CS stage{};CK kind{};};
    std::array<Event,32> events{};std::size_t n=0;
    void add(const RO& r){need(n<events.size(),"bounded B event");events[n++]={false,r,CS::Selected,CK::Ordinary};}
    void add(CS s,CK k){need(n<events.size(),"bounded C event");events[n++]={true,RO{},s,k};}
};
thread_local Trace* current=nullptr;
struct Scope{
    Trace trace;Trace* old=current;
    decltype(triplebit::detail::basic_root_observer) rb=triplebit::detail::basic_root_observer;
    decltype(triplebit::detail::aggregate_producer_test_hook) rc=triplebit::detail::aggregate_producer_test_hook;
    Scope(){need(!old&&!rb&&!rc,"fresh hooks");current=&trace;
        triplebit::detail::basic_root_observer=[](const RO& r){need(current!=nullptr,"actual B scope");current->add(r);};
        triplebit::detail::aggregate_producer_test_hook=[](CS s,CK k){need(current!=nullptr,"actual C scope");current->add(s,k);};}
    ~Scope(){current=old;triplebit::detail::basic_root_observer=rb;triplebit::detail::aggregate_producer_test_hook=rc;}
};
void verify_trace(const Trace& t,const Fixture& f,unsigned cls){
    need(t.n==(cls==3?9:3),"exact combined event count");
    need(!t.events[0].c&&t.events[0].root.stage==RS::AlgebraBarrier,"one actual outer barrier, not a nested B plan");
    need(t.events[1].c&&t.events[1].stage==CS::Selected&&t.events[1].kind==f.producer&&t.events[2].c&&t.events[2].stage==CS::Actual&&t.events[2].kind==f.producer,"actual C selected/actual, no trial/fallback");
    if(cls!=3)return;
    const std::array wanted{RS::CostedPair,RS::MergeKey,RS::Planned,RS::ReserveRequest,RS::Bound,RS::Dispatch};
    for(std::size_t i=0;i<wanted.size();++i)need(!t.events[i+3].c&&t.events[i+3].root.stage==wanted[i],"exact nested B order; no Describe/ExplainEstimate");
    const auto& p=t.events[5].root;const auto& r=t.events[6].root;const auto& b=t.events[7].root;const auto& d=t.events[8].root;
    need(p.intended==Strategy::MergeJoin&&p.serial==Strategy::MergeJoin&&p.actual==Strategy::Empty&&p.selected_workers==1&&p.actual_workers==0&&p.patterns==2,"actual natural two-pattern plan");
    need(r.intended==p.intended&&r.serial==p.serial&&r.actual==Strategy::Empty&&r.selected_workers==1&&r.actual_workers==0,"actual worker reservation");
    for(const auto* x:{&b,&d})need(x->intended==p.intended&&x->serial==p.serial&&x->actual==Strategy::MergeJoin&&x->selected_workers==1&&x->actual_workers==1&&x->seed==p.seed&&x->pair_seed==p.pair_seed&&x->patterns==2,"exact selected/bound/dispatched descriptor");
}
void print_trace(unsigned cls,unsigned mode,const Trace& t){
    std::cout<<"TRACE "<<cls<<' '<<mode<<' '<<t.n;
    for(std::size_t i=0;i<t.n;++i){const auto& e=t.events[i];if(e.c)std::cout<<" C,"<<unsigned(e.stage)<<','<<unsigned(e.kind);
        else {const auto& r=e.root;std::cout<<" B,"<<unsigned(r.stage)<<','<<unsigned(r.intended)<<','<<unsigned(r.serial)<<','<<unsigned(r.actual)<<','<<r.selected_workers<<','<<r.actual_workers<<','<<r.seed<<','<<r.pair_seed<<','<<r.patterns;}}
    std::cout<<'\n';
}
void cancel(const Store& store,const Query& query){
    for(bool before:{true,false}){unsigned n=0;bool cancelled=false;std::stop_source stop;if(before)stop.request_stop();
        try{store.select_parallel(query,[&](const Store::Row&){++n;stop.request_stop();},1,stop.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
        need(cancelled&&n==unsigned(!before),"exact cancellation before/after first output");}
}
void run(unsigned cls){
    const auto f=fixture(cls);std::istringstream nt(f.data),sparql(f.query);const auto store=Store::build(nt);const auto query=triplebit::parse_query(sparql);
    need(store.size()==f.unique&&std::count(f.data.begin(),f.data.end(),'\n')==static_cast<long>(f.raw),"exact raw and RDF-set cardinality");
    triplebit::QueryProfile profile;Rows rows;
    {Scope s;profile=store.profile_runtime(query,[&](const Store::Row& r){verify_trace(s.trace,f,cls);rows.emplace_back(r.begin(),r.end());},1);
        need(rows==f.expected,"exact profile lexical row");verify_trace(s.trace,f,cls);print_trace(cls,0,s.trace);}
    need(profile.plan.strategy==Strategy::Algebra&&profile.actual_strategy==Strategy::Algebra&&profile.workers==1&&profile.output_rows==1,"exact outer actual profile");
    need(profile.bgp_subplans==unsigned(cls==3)&&profile.bgp_rows==f.bgp&&profile.algebra.aggregate_input_rows==f.input&&profile.algebra.aggregate_groups==1,"exact actual nested BGP/aggregate logical work");
    std::vector<std::string> labels;for(const auto& x:profile.plan.operators)if(x=="eager-index-count"||x=="count-id-scan"||x=="factorized-star-count"||x=="bounded-group-id-count")labels.push_back(x);
    need(labels==(f.label.empty()?std::vector<std::string>{}:std::vector<std::string>{f.label}),"exact existing producer label");
    const auto& a=profile.algebra;const auto& scan=a.scans;
    need(scan.disk_reads==0&&scan.disk_hits==0&&a.group_spill_runs==0&&a.aggregate_distinct_spill_runs==0,"actual resident no disk/spill");
    if(cls==0)need(scan.rows==0&&scan.opens==0&&scan.chunks==0&&a.count_batches==0,"metadata no physical scan");
    else need(scan.rows>0&&scan.opens>0,"actual nonmetadata physical work");
    rows.clear();{Scope s;store.select_parallel(query,[&](const Store::Row& r){verify_trace(s.trace,f,cls);rows.emplace_back(r.begin(),r.end());},1);
        need(rows==f.expected,"exact ordinary unprofiled lexical row");verify_trace(s.trace,f,cls);print_trace(cls,1,s.trace);}
    need(!current&&!triplebit::detail::basic_root_observer&&!triplebit::detail::aggregate_producer_test_hook,"all hooks cleared");
    if(cls>=2){cancel(store,query);std::cout<<"CANCEL "<<cls<<" 0 1\n";}
    std::cout<<"CASE "<<cls<<' '<<f.raw<<' '<<f.unique<<' '<<hash(f.data)<<' '<<hash(f.query)<<' '<<bag_hash(rows)<<' '<<unsigned(f.producer)<<' '<<profile.bgp_subplans<<' '<<profile.bgp_rows<<' '<<a.aggregate_input_rows<<' '<<a.aggregate_groups<<' '<<profile.output_rows<<' '<<profile.workers<<' '<<unsigned(profile.actual_strategy)<<' '<<scan.opens<<' '<<scan.rows<<' '<<scan.chunks<<' '<<scan.decoded_bytes<<' '<<scan.disk_reads<<' '<<scan.disk_hits<<' '<<a.count_batches<<' '<<a.group_peak_rows<<' '<<a.aggregate_distinct_peak_rows<<' '<<a.group_spill_runs<<' '<<a.aggregate_distinct_spill_runs<<' '<<(f.label.empty()?"-":f.label)<<'\n';
}
}
int main(){
    if(!gate())return 2;
    try{std::cout<<"SCOPE PHYSICAL-BC-RESIDENT-DIAGNOSTIC-V1\n";for(unsigned cls=0;cls<4;++cls)run(cls);
        std::cout<<"DONE 4 8 4\n"<<std::flush;return std::cout?0:2;}
    catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
