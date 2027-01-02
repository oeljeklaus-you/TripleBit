// Isolated focused correctness harness, source only until independent review.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <iterator>
#include <optional>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
namespace {
using namespace triplebit;
#if defined(TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY) && TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY != 0 && TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY != 1
#error clean product macro must be absent, zero, or one
#endif
#if defined(TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY) && TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY == 1
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
struct Hot { unsigned h,p,n; };
struct Case {
    const char *id; unsigned k; const char *kind,*mode; unsigned hubs;
    std::uint64_t full,callbacks; const char *termination; std::uint64_t stop;
    bool target; const char *orientation,*projection; unsigned root,peer,extra,hotcount;
    std::array<Hot,4> hot;
};
constexpr Case cases[]={
    {"late32",32,"late","select",3,16643,16643,"normal",0,true,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"mixed_rank32",32,"mixed","natural",3,33284,33284,"normal",0,true,"REVERSE_ALTERNATE","FULL",3,29,4,3,{{{1,3,129},{1,29,129},{1,4,2},{0,0,0}}}},
    {"early32",32,"early","natural",3,16643,16643,"normal",0,true,"REVERSE_ALL","FULL",0,1,2,2,{{{1,0,129},{1,1,129},{0,0,0},{0,0,0}}}},
    {"one_complete32",32,"one","natural",3,16643,4,"cancel",4,true,"SO","FULL",0,2,1,2,{{{1,0,129},{1,2,129},{0,0,0},{0,0,0}}}},
    {"two_hot_stale32",32,"twoHot","natural",4,33284,16645,"cancel",16645,true,"REVERSE_ALTERNATE","HOT4",0,31,1,4,{{{1,0,129},{1,31,129},{2,1,129},{2,30,129}}}},
    {"late16_prefix",16,"late","natural",3,66051,3,"cancel",3,true,"REVERSE_ALL","FULL",0,15,1,2,{{{1,0,257},{1,15,257},{0,0,0},{0,0,0}}}},
    {"singleton16",16,"singleton","select",3,3,3,"normal",0,true,"SO","FULL",0,15,1,0,{}},
    {"single_stream32",32,"stream","natural",3,131,131,"normal",0,true,"SO","FULL",0,31,1,1,{{{1,0,129},{0,0,0},{0,0,0},{0,0,0}}}},
    {"exact_cap32",32,"cap","natural",3,130,130,"normal",0,true,"REVERSE_ALL","FULL",0,31,1,1,{{{1,0,128},{0,0,0},{0,0,0},{0,0,0}}}},
    {"no_convergence16",16,"noConvergence","natural",3,0,0,"normal",0,true,"SO","H_ONLY",0,15,1,0,{}},
    {"short15",15,"singleton","natural",3,3,3,"normal",0,false,"SO","FULL",0,14,1,0,{}},
    {"long33",33,"singleton","natural",3,3,3,"normal",0,false,"SO","FULL",0,32,1,0,{}},
    {"worker2_late",32,"late","worker2",3,16643,4,"cancel",4,false,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"profile_late",32,"late","profile",3,16643,4,"cancel",4,false,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"forced_late",32,"late","forced",3,16643,4,"cancel",4,false,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"ask",16,"singleton","ask",3,0,0,"normal",0,false,"SO","H_ONLY",0,15,1,0,{}},
    {"distinct_late",32,"late","distinct",3,16643,3,"normal",0,false,"SO","H_ONLY",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"limit_late",32,"late","limit",3,16643,2,"normal",0,false,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"offset_single",16,"singleton","offset",3,3,1,"normal",0,false,"SO","FULL",0,15,1,0,{}},
    {"repeated_leaf",16,"singleton","repeated",3,0,0,"normal",0,false,"SO","H_ONLY",0,15,1,0,{}},
    {"bound_endpoint",16,"singleton","bound",3,1,1,"normal",0,false,"SO","H_ONLY",0,15,1,0,{}},
    {"variable_predicate",16,"singleton","variablePredicate",3,48,48,"normal",0,false,"SO","H_ONLY",0,15,1,0,{}},
    {"missing_predicate",16,"singleton","missing",3,0,0,"normal",0,false,"SO","H_ONLY",0,15,1,0,{}},
    {"pre_stop32",32,"late","preStop",3,16643,0,"cancel",0,false,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"cancel_root_boundary",32,"late","natural",3,16643,130,"cancel",130,true,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"cancel_tail_seed",32,"late","natural",3,16643,16514,"cancel",16514,true,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"throw_hot_first",32,"late","natural",3,16643,2,"throw",2,true,"REVERSE_ALL","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"throw_root_boundary",32,"late","natural",3,16643,130,"throw",130,true,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"throw_hot_last",32,"late","natural",3,16643,16642,"throw",16642,true,"REVERSE_ALTERNATE","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"snapshot_after",32,"snapshotAfter","natural",3,16514,16514,"normal",0,true,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,128},{0,0,0},{0,0,0}}}},
    {"snapshot_old",32,"snapshotOld","natural",3,16643,16643,"normal",0,true,"SO","FULL",0,31,1,2,{{{1,0,129},{1,31,129},{0,0,0},{0,0,0}}}},
    {"nested",16,"singleton","nested",3,3,3,"normal",0,false,"SO","H_ONLY",0,15,1,0,{}},
    {"order",16,"singleton","order",3,3,3,"normal",0,false,"SO","H_ONLY",0,15,1,0,{}}
};
static_assert(std::size(cases)==33);
struct FixtureThrow final:std::exception {const char* what()const noexcept override{return "PBOR exact callback sentinel";}};
void require(bool ok,const char* msg){if(!ok)throw std::logic_error(msg);}
std::string digits(unsigned n){require(n<1000,"term index cap");std::string s(3,'0');for(unsigned i=3;i>0;--i){s[i-1]=char('0'+n%10);n/=10;}return s;}
std::string hub(unsigned h){return "<urn:pbor:h:"+digits(h)+">";}
std::string pred(unsigned p){return "<urn:pbor:p:"+digits(p)+">";}
std::string leaf(unsigned p,unsigned h,unsigned j){return "<urn:pbor:l:"+digits(p)+":"+digits(h)+":"+digits(j)+">";}
bool reversed(const Case& c,unsigned p){std::string_view o=c.orientation;return o=="REVERSE_ALL"||(o=="REVERSE_ALTERNATE"&&p%2);}
using Counts=std::array<std::array<unsigned,64>,4>;
Counts counts(const Case& c){
    require(c.hubs<=4&&c.k<=64,"fixture static bounds");Counts g{};
    for(unsigned h=0;h<c.hubs;++h)for(unsigned p=0;p<c.k;++p)g[h][p]=1;
    for(unsigned i=0;i<c.hotcount;++i)g[c.hot[i].h][c.hot[i].p]=c.hot[i].n;
    return g;
}
std::uint64_t group_rows(const Case& c,const Counts& g,unsigned h){
    std::uint64_t n=1;for(unsigned p=0;p<c.k;++p)n*=g[h][p];return n;
}
Store build(const Case& c,const Counts& g){
    std::ostringstream nt;std::array<unsigned,64> totals{};
    std::uint64_t n=0;
    const auto add=[&](unsigned p,const std::string& a,const std::string& b){
        nt<<(reversed(c,p)?b:a)<<' '<<pred(p)<<' '<<(reversed(c,p)?a:b)<<" .\n";++n;++totals[p];};
    if(std::string_view(c.kind)=="noConvergence"){
        for(unsigned p=0;p<c.k;++p)for(unsigned h=0;h<c.hubs;++h)
            add(p,"<urn:pbor:d:"+digits(p)+":"+digits(h)+">","<urn:pbor:dl:"+digits(p)+":"+digits(h)+">");
    }else{
        for(unsigned h=0;h<c.hubs;++h)for(unsigned p=0;p<c.k;++p)for(unsigned j=0;j<g[h][p];++j)
            add(p,hub(h),leaf(p,h,j));
        const auto max=*std::max_element(totals.begin(),totals.begin()+c.k);
        for(unsigned p=0;p<c.k;++p){
            const auto deficit=max-totals[p];
            for(unsigned j=0;j<deficit;++j)
                add(p,"<urn:pbor:d:"+digits(p)+":"+digits(j)+">","<urn:pbor:dl:"+digits(p)+":"+digits(j)+">");
            require(totals[p]==max&&totals[p]<4096,"equal predicate route cardinality");
        }
    }
    require(n<=12352,"fixed graph bound");
    std::istringstream in(nt.str());auto store=Store::build(in);
    require(store.size()==n,"unique exact N-Triples graph");
    return store;
}
std::vector<std::string> projection(const Case& c){
    const auto v=[](unsigned p){return "v"+std::to_string(p);};
    const std::string_view p=c.projection;
    if(p=="H_ONLY")return {"h"};
    if(p=="HOT4")return {"h",v(0),v(31),v(1),v(30),v(0)};
    if(p=="FULL")return {"h",v(c.root),v(c.extra),v(c.peer),v(c.root)};
    throw std::logic_error("unknown PBOR projection");
}
Query make_query(const Case& c){
    std::ostringstream q;const std::string_view mode=c.mode;
    auto cols=projection(c);
    if(mode=="ask")q<<"ASK WHERE { ";
    else {
        q<<"SELECT ";if(mode=="distinct")q<<"DISTINCT ";
        std::vector<std::string> seen;
        for(const auto& col:cols)if(std::find(seen.begin(),seen.end(),col)==seen.end()){q<<'?'<<col<<' ';seen.push_back(col);}
        q<<"WHERE { ";
    }
    if(mode=="nested")q<<"{ ";
    for(unsigned p=0;p<c.k;++p){
        std::string end="?v"+std::to_string(p);
        if(mode=="repeated"&&p==1)end="?v0";
        if(mode=="bound"&&p==0)end=leaf(0,1,0);
        const std::string predicate=mode=="variablePredicate"&&p==0?"?predicate":(mode=="missing"&&p==0?"<urn:pbor:missing>":pred(p));
        q<<(reversed(c,p)?end:"?h")<<' '<<predicate<<' '<<(reversed(c,p)?"?h":end)<<" . ";
    }
    if(mode=="nested")q<<"} ";
    q<<"}";
    if(mode=="limit")q<<" LIMIT 2";
    if(mode=="offset")q<<" OFFSET 2";
    if(mode=="order")q<<" ORDER BY ?h";
    std::istringstream in(q.str());auto query=parse_query(in);
    if(mode=="nested")require(bool(query.group),"nested control parsed algebra");
    else if(mode!="order")require(query.patterns.size()==c.k&&!query.group,"actual flat query shape");
    if(mode!="ask")query.projection=std::move(cols);
    return query;
}
struct Run {
    unsigned width=0;
    std::array<unsigned,6> first{},last{};
    std::array<int,6> delta{};
    std::uint64_t count=0;
};
struct Expected {
    const Case& c;const Counts& g;
    std::array<std::uint64_t,4> by_h{};
    std::uint64_t observed=0;
    std::vector<Run> runs;
    void record(const Store::Row& row){
        require(!row.empty()&&row.size()<=6,"compact lexical width");
        std::array<unsigned,6> actual{};
        // The complete actual lexical row was compared first; encode only
        // its exact observed lexical ordinal, not a hash or expected ordinal.
        for(std::size_t i=0;i<row.size();++i){
            const std::string_view t=row[i];require(t.size()>=4&&t.back()=='>',"ordinal syntax");
            for(std::size_t j=t.size()-4;j<t.size()-1;++j){
                require(t[j]>='0'&&t[j]<='9',"ordinal digit");
                actual[i]=10*actual[i]+unsigned(t[j]-'0');
            }
        }
        if(!runs.empty()){
            auto& r=runs.back();require(r.width==row.size(),"run width invariant");
            std::array<int,6> d{};
            for(std::size_t i=0;i<row.size();++i)d[i]=int(actual[i])-int(r.last[i]);
            if(r.count==1||d==r.delta){
                if(r.count==1)r.delta=d;
                r.last=actual;++r.count;return;
            }
        }
        require(runs.size()<1024,"bounded actual ordinal run count");
        runs.push_back(Run{unsigned(row.size()),actual,actual,{},1});
    }
    // Stable fixture-only lexical plan. No product data or extra query state retained.
    std::vector<std::string> columns;
    std::array<std::array<std::uint64_t,64>,4> stride{};
    std::array<std::uint64_t,4> rows_per_h{};
    std::array<std::array<std::vector<std::string>,6>,4> terms{};
    std::array<unsigned,6> predcol{};
    bool capture=false;
    Expected(const Case& c0,const Counts& g0):c(c0),g(g0),columns(projection(c)) {
        require(columns.size()<=6,"fixed lexical plan width");
        for(unsigned i=0;i<columns.size();++i)predcol[i]=columns[i]=="h"?64U:unsigned(std::stoul(columns[i].substr(1)));
        for(unsigned h=0;h<c.hubs;++h){
            std::array<unsigned,64> dims{};unsigned root=64,nd=0;
            for(unsigned p=0;p<c.k;++p)if(g[h][p]>4096/c.k&&root==64)root=p;
            if(root!=64)dims[nd++]=root;
            for(unsigned p=0;p<c.k;++p)if(p!=root)dims[nd++]=p;
            std::sort(dims.begin()+(root!=64),dims.begin()+nd,[&](unsigned a,unsigned b){
                return g[h][a]!=g[h][b]?g[h][a]<g[h][b]:a<b;});
            std::uint64_t n=1;
            for(unsigned i=nd;i>0;--i){const auto p=dims[i-1];stride[h][p]=n;n*=g[h][p];}
            rows_per_h[h]=n;require(n==group_rows(c,g,h),"exact lexical plan cardinality");
            for(unsigned i=0;i<columns.size();++i){
                const auto p=predcol[i];
                if(p==64)terms[h][i].push_back(hub(h));
                else{require(p<c.k,"known projected variable");for(unsigned j=0;j<g[h][p];++j)terms[h][i].push_back(leaf(p,h,j));}
            }
        }
    }
    void reset(bool save){observed=0;by_h.fill(0);runs.clear();capture=save;}
    void compare(const Store::Row& row){
        require(observed<c.callbacks&&row.size()==columns.size(),"exact callback count/width");
        const std::string_view mode=c.mode;
        unsigned h=0;std::uint64_t local=observed;
        if(mode=="variablePredicate"){
            for(;h<c.hubs;++h)if(row[0]==terms[h][0][0])break;
            require(h<c.hubs&&by_h[h]<c.k,"exact variable predicate bag");
        }else if(mode=="distinct")h=static_cast<unsigned>(observed);
        else if(mode=="bound")h=1;
        else{
            if(mode=="offset")local+=2;
            for(;h<c.hubs;++h){const auto n=rows_per_h[h];if(local<n)break;local-=n;}
            require(h<c.hubs,"exact independent ordinal");
        }
        require(h<c.hubs,"exact hub");
        for(unsigned i=0;i<columns.size();++i){
            const auto p=predcol[i];
            const auto j=p==64||mode=="variablePredicate"||mode=="distinct"||mode=="bound"?0U:unsigned((local/stride[h][p])%g[h][p]);
            require(row[i]==terms[h][i][j],"exact independent full lexical callback");
        }
        if(capture)record(row);
        ++by_h[h];++observed;
    }
};
using Clock=std::chrono::steady_clock;
using U=std::uint64_t;
U elapsed(Clock::time_point a,Clock::time_point b){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    require(n>=0,"monotonic timer");return U(n);
}
void execute(const Case& c,const Store& store,const Query& query,Expected& expected,bool capture){
    const auto graph_size=store.size();expected.reset(capture);std::stop_source stop;
    std::string_view termination="normal";const std::string_view mode=c.mode;
    if(mode=="preStop")stop.request_stop();
    const auto callback=[&](const Store::Row& row){
        expected.compare(row);
        if(c.stop&&expected.observed==c.stop){
            if(std::string_view(c.termination)=="throw")throw FixtureThrow{};
            stop.request_stop();
        }
    };
    try{
        if(mode=="ask")require(store.ask_parallel(query,1,stop.get_token()),"actual ASK true");
        else if(mode=="profile"){auto ignored=store.profile(query,callback,1,stop.get_token());(void)ignored;}
        else if(mode=="forced"){auto ignored=store.profile_join(query,Store::JoinAlgorithm::Merge,callback,stop.get_token());(void)ignored;}
        else if(mode=="select")store.select(query,callback);
        else store.select_parallel(query,callback,mode=="worker2"?2:1,stop.get_token());
    }catch(const FixtureThrow& x){require(std::string_view(x.what())=="PBOR exact callback sentinel","typed callback sentinel");termination="throw";}
    catch(const std::runtime_error& x){require(std::string_view(x.what())=="query cancelled","typed exact cancellation");termination="cancel";}
    require(termination==std::string_view(c.termination)&&expected.observed==c.callbacks&&store.size()==graph_size,"exact case termination/count/graph size");
    if(mode=="variablePredicate")for(unsigned h=0;h<c.hubs;++h)require(expected.by_h[h]==c.k,"exact variable predicate bag");
}
void print_rows(const Case& c,const Expected& e,std::uint64_t graph_size){
    std::cout<<"CASE "<<c.id<<" "<<e.observed<<" "<<c.termination<<" "<<graph_size<<" "<<e.runs.size();
    for(auto n:e.by_h)std::cout<<" "<<n;
    std::cout<<"\n";
    for(const auto& r:e.runs){
        std::cout<<"RUN "<<r.count<<" "<<r.width;
        for(unsigned i=0;i<r.width;++i)std::cout<<" "<<r.first[i];
        for(unsigned i=0;i<r.width;++i)std::cout<<" "<<r.delta[i];
        std::cout<<"\n";
    }
}
void run(const Case& c,std::optional<Store> supplied={}){
    const auto g=counts(c);auto store=supplied?*supplied:build(c,g);auto query=make_query(c);
    Expected e(c,g);execute(c,store,query,e,true);print_rows(c,e,store.size());
}
struct TimingSpec {unsigned ordinal,inner;bool target;};
// Shape-derived controls: early second overflow, no certificate, no overflow,
// no convergence, K bounds, worker/profile/forced/distinct and algebra routes.
constexpr TimingSpec timing[]={
    {0,4,true},{1,2,true},{4,4,true},{24,64,true},{25,4,true},
    {2,4,false},{3,64,false},{5,64,false},{6,256,false},{7,32,false},
    {8,32,false},{9,256,false},{10,256,false},{11,256,false},{12,64,false},
    {13,64,false},{14,64,false},{16,4,false},{31,128,false},{32,128,false}
};
constexpr unsigned samples=32,ticks=64;
static_assert(std::size(timing)==20);
void timed(const TimingSpec& t){
    const auto& c=cases[t.ordinal];const auto g=counts(c);auto store=build(c,g);auto query=make_query(c);
    Expected e(c,g);
    // Same exact lexical verifier, with compact ordinal capture disabled only
    // inside measured loop. Pre/post raw lexical receipts independently decoded.
    execute(c,store,query,e,true);print_rows(c,e,store.size());
    std::array<U,samples> ns{};U api=0,calls=0,rows=0;
    const auto wall_a=Clock::now();
    for(unsigned i=0;i<samples;++i){
        for(unsigned j=0;j<t.inner;++j){
            const auto a=Clock::now();execute(c,store,query,e,false);const auto b=Clock::now();
            const U duration=elapsed(a,b);api+=duration;
            if(j==(i%t.inner))ns[i]=duration;
            ++calls;rows+=e.observed;
        }
    }
    const auto wall_b=Clock::now();const U wall=elapsed(wall_a,wall_b);
    require(calls==U(samples)*t.inner&&rows==calls*c.callbacks&&api<=wall,"fixed measured workload");
    std::cout<<"TIMING "<<c.id<<" "<<calls<<" "<<rows<<" "<<api<<" "<<wall<<" "<<samples;
    for(auto n:ns)std::cout<<" "<<n;
    std::cout<<"\n";
    execute(c,store,query,e,true);print_rows(c,e,store.size());
}
}
int main(int argc,char** argv){
    try{
        const bool qualify=argc==2&&std::string_view(argv[1])=="--qualify";
        require((argc==1||qualify)&&std::filesystem::is_empty(std::filesystem::current_path()),"fixed argv/fresh cwd");
        if(!qualify){
            std::cout<<"PBOR_CLEAN_TIMING_V1 "<<(enabled?"ON":"OFF")<<" 20\n";
            std::cout<<"CLOCK "<<ticks;
            for(unsigned i=0;i<ticks;++i){const auto a=Clock::now(),b=Clock::now();std::cout<<" "<<elapsed(a,b);}
            std::cout<<"\n";
            for(const auto& t:timing)timed(t);
            std::cout<<"DONE 20\n";
        }else{
            std::cout<<"PBOR_CLEAN_QUALIFY_V1 "<<(enabled?"ON":"OFF")<<" 33\n";
            U callbacks=0,full=0;
            for(std::size_t i=0;i<std::size(cases);++i){
                const auto& c=cases[i];const std::string_view id=c.id;
                if(id=="snapshot_after"){
                    const auto old=build(cases[0],counts(cases[0]));const Store old_pin=old;
                    std::istringstream edit("DELETE DATA { "+hub(1)+" "+pred(31)+" "+leaf(31,1,128)+" . }");
                    const auto staged=triplebit::experimental::MemorySession::stage(old,edit,{});
                    require(staged.changes.deleted==1&&staged.changes.inserted==0&&staged.store.size()+1==old_pin.size(),"distinct staged snapshot and old pin");
                    require(i+1<std::size(cases)&&std::string_view(cases[i+1].id)=="snapshot_old","exact pinned pair roster");
                    run(c,staged.store);run(cases[i+1],old_pin);
                    callbacks+=cases[i+1].callbacks;full+=cases[i+1].full;++i;
                }else run(c);
                callbacks+=c.callbacks;full+=c.full;
            }
            require(callbacks==150140&&full==399106,"frozen denominator");
            std::cout<<"DONE 33 "<<callbacks<<" "<<full<<"\n";
        }
        require(std::filesystem::is_empty(std::filesystem::current_path()),"scratch closure");
        std::cout.flush();require(bool(std::cout),"bounded exact output");return 0;
    }catch(const std::exception& x){std::cerr<<"PBOR clean failure: "<<x.what()<<"\n";return 2;}
}
