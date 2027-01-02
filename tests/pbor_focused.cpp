// Isolated focused correctness harness, source only until independent review.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"
#include "query/pbor_test.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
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
namespace diag=triplebit::detail::pbor_test;
#if !defined(TRIPLEBIT_TEST_PBOR) || TRIPLEBIT_TEST_PBOR != 1
#error focused harness requires exact diagnostic macro
#endif
#if defined(TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY) && TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY != 0 && TRIPLEBIT_PRIVATE_PARTIAL_BUFFER_OVERFLOW_REPLAY != 1
#error focused product macro must be absent, zero, or one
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
    void compare(const Store::Row& row){
        require(observed<c.callbacks,"extra actual callback");
        const std::string_view mode=c.mode;const auto cols=projection(c);
        require(row.size()==cols.size(),"actual callback column count");
        unsigned h=0;std::uint64_t local=observed;
        if(mode=="variablePredicate"){
            for(;h<c.hubs;++h)if(row[0]==hub(h))break;
            require(h<c.hubs&&by_h[h]<c.k,"variable predicate actual bag");
        }else if(mode=="distinct")h=static_cast<unsigned>(observed);
        else if(mode=="bound")h=1;
        else{
            if(mode=="offset")local+=2;
            for(;h<c.hubs;++h){const auto n=group_rows(c,g,h);if(local<n)break;local-=n;}
            require(h<c.hubs,"exact independent ordinal");
        }
        std::array<unsigned,64> coords{};
        if(mode!="variablePredicate"&&mode!="distinct"&&mode!="bound"){
            std::array<unsigned,64> dim{};
            unsigned nd=0,root=64;
            for(unsigned p=0;p<c.k;++p)if(g[h][p]>4096/c.k&&root==64)root=p;
            if(root!=64)dim[nd++]=root;
            for(unsigned p=0;p<c.k;++p)if(p!=root)dim[nd++]=p;
            std::sort(dim.begin()+(root!=64),dim.begin()+nd,[&](unsigned a,unsigned b){
                return g[h][a]!=g[h][b]?g[h][a]<g[h][b]:a<b;});
            for(unsigned i=nd;i>0;--i){const auto p=dim[i-1];coords[p]=unsigned(local%g[h][p]);local/=g[h][p];}
            require(local==0,"complete ordinal decomposition");
        }
        for(std::size_t i=0;i<cols.size();++i){
            std::string term;
            if(cols[i]=="h")term=hub(h);
            else{
                require(cols[i].size()>1&&cols[i][0]=='v',"known projection");
                const auto p=unsigned(std::stoul(cols[i].substr(1)));
                require(p<c.k,"known leaf");
                term=leaf(p,h,coords[p]);
            }
            require(row[i]==term,"exact independent lexical callback mismatch");
        }
        record(row);++by_h[h];++observed;
    }
};
std::string group_key(const diag::Group& q){return std::string(q.key.data(),q.keylen);}
void verify_trace(const Case& c,const Counts& counts,const diag::Trace& t){
    require(!t.overflow,"bounded witness");
    const std::string_view mode=c.mode;
    const bool direct=mode!="profile"&&mode!="forced"&&mode!="ask";
    require(t.public_calls==(direct?1U:0U),"public Store source provenance");
    const bool merge=mode!="variablePredicate"&&mode!="missing"&&mode!="preStop";
    require(t.nr==(mode=="preStop"?0U:1U),"exact route entry count");
    if(t.nr){
        const auto& r=t.routes[0];
        const auto strategy=merge?QueryPlan::Strategy::MergeJoin:mode=="variablePredicate"?QueryPlan::Strategy::SemiJoin:QueryPlan::Strategy::Empty;
        require(r.strategy==static_cast<int>(strategy)&&r.requested==(mode=="worker2"?2U:1U)&&r.reserved==0&&
            r.plan==(mode=="profile"||mode=="forced")&&r.profile==(mode=="profile"||mode=="forced")&&r.forced==(mode=="forced"),"exact route and reservation");
    }
    require(t.shapes==(c.target&&enabled?1U:0U),"actual shape admission");
    std::size_t expected_groups=c.hubs;
    if(!merge||std::string_view(c.kind)=="noConvergence")expected_groups=0;
    else if(mode=="bound"||mode=="ask")expected_groups=1;
    else if(mode=="limit")expected_groups=2;
    else if(c.stop){
        expected_groups=0;std::uint64_t total=0;
        for(unsigned h=0;h<c.hubs&&total<c.stop;++h){++expected_groups;total+=group_rows(c,counts,h);}
    }
    require(t.ng==expected_groups,"exact reached current hubs");
    std::uint64_t before=0;
    for(std::size_t i=0;i<t.ng;++i){
        const auto& a=t.groups[i];const auto h=mode=="bound"?1U:unsigned(i);
        const auto& g=counts[h];
        require(group_key(a)==hub(h)&&a.k==c.k&&a.cap==4096/c.k,"actual hub and cap");
        std::size_t first=diag::none,second=diag::none;
        std::uint64_t mask=0;
        for(unsigned p=0;p<c.k;++p){
            if(g[p]>a.cap){if(first==diag::none)first=p;else{second=p;break;}}
            else mask|=std::uint64_t{1}<<p;
        }
        require(a.first==first&&a.second==second&&a.observed_mask==mask,"actual complete mask; no stale later reads");
        for(unsigned p=0;p<c.k;++p){
            const auto n=second!=diag::none&&p>second?0U:std::min<unsigned>(g[p],unsigned(a.cap));
            require(a.sizes[p]==n,"actual bounded visited buffer");
        }
        const bool chosen=c.target&&enabled&&second!=diag::none&&std::popcount(mask)>=2;
        require(a.selected==chosen&&a.selected_mask==(chosen?mask:0),"actual PBOR route");
        std::array<unsigned,64> order{};unsigned n=0;
        if(first!=diag::none){
            for(unsigned p=0;p<c.k;++p)if(p!=first)order[n++]=p;
            std::sort(order.begin(),order.begin()+n,[&](unsigned x,unsigned y){return g[x]!=g[y]?g[x]<g[y]:x<y;});
        }
        require(a.ordered==(chosen?n:0),"actual fixed-order length");
        if(chosen)for(unsigned p=0;p<n;++p)require(a.order[p]==order[p],"actual exact rank order");
        const auto full=group_rows(c,counts,h);
        std::uint64_t emitted=full;
        if(c.stop)emitted=std::min(full,c.stop-before);
        else if(mode=="limit")emitted=std::min<std::uint64_t>(full,2-before);
        const auto rootrows=first==diag::none?0U:g[first];
        const auto perseed=rootrows?full/rootrows:1;
        const auto seeds=rootrows?(emitted+perseed-1)/perseed:0;
        require(a.partial_seeds==(chosen?seeds:0)&&a.generic_seeds==(chosen?0:seeds),"actual root-seed dispatch");
        if(second!=diag::none){
            std::uint64_t generic_est=0,generic_open=0,partial_open=0,branches=perseed;
            for(unsigned pos=0;pos<n;++pos){
                const auto opens=(emitted+branches-1)/branches;
                generic_est+=opens*(n-pos);generic_open+=opens;
                if(!(mask&(std::uint64_t{1}<<order[pos])))partial_open+=opens;
                branches/=g[order[pos]];
            }
            require(a.partial_estimates==(chosen?n-std::popcount(mask):0),"actual fixed per-hub unbuffered estimates");
            require(a.generic_estimates==(chosen?0:generic_est)&&a.generic_opens==(chosen?0:generic_open)&&
                a.partial_opens==(chosen?partial_open:0),"exact reached-prefix logical operation counts");
        }else require(!a.partial_estimates&&!a.generic_estimates&&!a.partial_opens&&!a.generic_opens,"no second-overflow operation accounting");
        before+=emitted;
    }
}
void print_trace(const Case& c,const Expected& e,const diag::Trace& t,std::uint64_t graph_size){
    std::cout<<"CASE "<<c.id<<" "<<e.observed<<" "<<c.termination<<" "<<graph_size<<" "<<t.public_calls<<" "<<t.shapes<<" "<<t.nr<<" "<<t.ng<<" "<<e.runs.size();
    for(auto n:e.by_h)std::cout<<" "<<n;
    std::cout<<"\n";
    for(std::size_t i=0;i<t.nr;++i){
        const auto& r=t.routes[i];
        std::cout<<"ROUTE "<<i<<" "<<r.strategy<<" "<<r.requested<<" "<<r.reserved<<" "<<r.plan<<" "<<r.profile<<" "<<r.forced<<"\n";
    }
    for(std::size_t i=0;i<t.ng;++i){
        const auto& a=t.groups[i];
        std::cout<<"GROUP "<<i<<" "<<group_key(a)<<" "<<a.k<<" "<<a.cap<<" "<<a.first<<" "<<a.second<<" "<<a.observed_mask<<" "<<a.selected_mask<<" "<<a.selected<<" "<<a.ordered<<" "<<a.partial_seeds<<" "<<a.generic_seeds<<" "<<a.partial_estimates<<" "<<a.generic_estimates<<" "<<a.partial_opens<<" "<<a.generic_opens;
        for(std::size_t p=0;p<a.k;++p)std::cout<<" "<<a.sizes[p];
        for(std::size_t p=0;p<a.ordered;++p)std::cout<<" "<<a.order[p];
        std::cout<<"\n";
    }
    for(const auto& r:e.runs){
        std::cout<<"RUN "<<r.count<<" "<<r.width;
        for(unsigned i=0;i<r.width;++i)std::cout<<" "<<r.first[i];
        for(unsigned i=0;i<r.width;++i)std::cout<<" "<<r.delta[i];
        std::cout<<"\n";
    }
}
void run(const Case& c,std::optional<Store> supplied={}){
    const auto g=counts(c);auto store=supplied?*supplied:build(c,g);const auto graph_size=store.size();auto query=make_query(c);
    Expected expected{c,g};diag::Trace trace{};std::stop_source stop;
    std::string_view termination="normal";const std::string_view mode=c.mode;
    if(mode=="preStop")stop.request_stop();
    const auto callback=[&](const Store::Row& row){
        expected.compare(row);
        if(c.stop&&expected.observed==c.stop){
            if(std::string_view(c.termination)=="throw")throw FixtureThrow{};
            stop.request_stop();
        }
    };
    {
        diag::Capture scope(trace);
        try{
            if(mode=="ask")require(store.ask_parallel(query,1,stop.get_token()),"actual ASK true");
            else if(mode=="profile"){auto ignored=store.profile(query,callback,1,stop.get_token());(void)ignored;}
            else if(mode=="forced"){auto ignored=store.profile_join(query,Store::JoinAlgorithm::Merge,callback,stop.get_token());(void)ignored;}
            else if(mode=="select")store.select(query,callback);
            else store.select_parallel(query,callback,mode=="worker2"?2:1,stop.get_token());
        }catch(const FixtureThrow& x){require(std::string_view(x.what())=="PBOR exact callback sentinel","typed callback sentinel");termination="throw";}
        catch(const std::runtime_error& x){require(std::string_view(x.what())=="query cancelled","typed exact cancellation");termination="cancel";}
    }
    require(termination==std::string_view(c.termination)&&expected.observed==c.callbacks&&store.size()==graph_size,"exact case termination/count/graph size");
    if(mode=="variablePredicate")for(unsigned h=0;h<c.hubs;++h)require(expected.by_h[h]==c.k,"exact variable predicate bag");
    verify_trace(c,g,trace);print_trace(c,expected,trace,graph_size);
}
}
int main(int argc,char**){
    try{
        require(argc==1,"fixed zero native arguments");
        std::cout<<"PBOR_FOCUSED_V1 "<<(enabled?"ON":"OFF")<<" 33\n";
        std::uint64_t callbacks=0,full=0;
        for(std::size_t i=0;i<std::size(cases);++i){
            const auto& c=cases[i];const std::string_view id=c.id;
            if(id=="snapshot_after"){
                const auto old=build(cases[0],counts(cases[0]));
                const Store old_pin=old;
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
        std::cout<<"DONE 33 "<<callbacks<<" "<<full<<"\n";return 0;
    }catch(const std::exception& x){std::cerr<<"PBOR focused failure: "<<x.what()<<"\n";return 2;}
}
