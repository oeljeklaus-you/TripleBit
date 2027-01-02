// Isolated focused correctness harness, source only until independent review.
#include "triplebit.hpp"
#include "query/zwaj_test.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <iterator>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
namespace {
using namespace triplebit;
namespace diag=triplebit::detail::zwaj_test;
#if !defined(TRIPLEBIT_TEST_ZWAJ_SINGLETON) || TRIPLEBIT_TEST_ZWAJ_SINGLETON != 1
#error focused harness requires exact diagnostic macro
#endif
#if defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP) && TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP != 0 && TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP != 1
#error focused product macro must be absent, zero, or one
#endif
#if defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP) && TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP == 1
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
struct Hot { unsigned p,n; };
struct Case {
    const char *id; unsigned k; const char *kind,*mode; unsigned hubs;
    std::uint64_t full,callbacks; const char *termination; std::uint64_t stop;
    bool target; const char *orientation,*projection; unsigned root,peer,hotcount;
    std::array<Hot,2> hot; bool sequence;
};
constexpr Case cases[]={
    {"singleton16",16,"singleton","select",3,3,3,"normal",0,true,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"singleton24",24,"singleton","natural",3,3,3,"normal",0,true,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"singleton32_reversed",32,"singleton","natural",3,3,3,"normal",0,true,"REVERSE_ALTERNATE","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"stream16_prefix1",16,"stream1","natural",3,259,259,"normal",0,true,"SO","H_ROOT_PEER_ROOT",0,1,1,{{{0,257},{0,0}}},false},
    {"stream16_prefix129",16,"stream129","natural",3,387,387,"normal",0,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",15,0,1,{{{15,385},{0,0}}},false},
    {"stream32_prefix1",32,"stream1","natural",3,131,131,"normal",0,true,"REVERSE_ALL","H_ROOT_PEER_ROOT",31,0,1,{{{31,129},{0,0}}},false},
    {"stream32_prefix129_duplicates",32,"stream129","natural",3,259,259,"normal",0,true,"SO","H_PEER_PEER",0,1,1,{{{0,257},{0,0}}},false},
    {"complete_peer2_late",16,"peer2","natural",3,4,4,"normal",0,true,"SO","H_ROOT_PEER_ROOT",0,15,1,{{{15,2},{0,0}}},false},
    {"stream_peer2_early",16,"streamPeer2","natural",3,516,516,"normal",0,true,"SO","H_ROOT_PEER_ROOT",15,0,2,{{{15,257},{0,2}}},false},
    {"stream_peer2_late",32,"streamPeer2","natural",3,260,260,"normal",0,true,"SO","H_ROOT_PEER_ROOT",0,31,2,{{{0,129},{31,2}}},false},
    {"two_stream_stale32",32,"twoStreams","natural",3,16643,16643,"normal",0,true,"SO","H_ONLY",0,1,2,{{{0,129},{1,129}}},false},
    {"sequence_direct_generic_direct32",32,"sequence","natural",4,16772,16772,"normal",0,true,"SO","H_ONLY",0,1,2,{{{0,129},{1,129}}},true},
    {"exact_buffer_cap32",32,"exactCap","natural",3,130,130,"normal",0,true,"SO","H_ROOT_PEER_ROOT",0,1,1,{{{0,128},{0,0}}},false},
    {"short2",2,"singleton","natural",3,3,3,"normal",0,false,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"no_convergence16",16,"noConvergence","natural",3,0,0,"normal",0,true,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"short15",15,"singleton","natural",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"long33",33,"singleton","natural",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"worker2",16,"singleton","worker2",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"dataset_default",16,"singleton","dataset",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"nested",16,"singleton","nested",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"profile",16,"singleton","profile",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"forced",16,"singleton","forced",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"ask",16,"singleton","ask",3,0,0,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"distinct",16,"stream1","distinct",3,259,3,"normal",0,false,"SO","H_ONLY",0,1,1,{{{0,257},{0,0}}},false},
    {"limit",16,"stream1","limit",3,259,2,"normal",0,false,"SO","H_ONLY",0,1,1,{{{0,257},{0,0}}},false},
    {"offset",16,"stream1","offset",3,259,257,"normal",0,false,"SO","H_ONLY",0,1,1,{{{0,257},{0,0}}},false},
    {"order",16,"stream1","order",3,259,259,"normal",0,false,"SO","H_ONLY",0,1,1,{{{0,257},{0,0}}},false},
    {"repeated_leaf",16,"singleton","repeated",3,0,0,"normal",0,false,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"bound_endpoint",16,"singleton","bound",3,1,1,"normal",0,false,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"variable_predicate",16,"singleton","variablePredicate",3,48,48,"normal",0,false,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"missing_predicate",16,"singleton","missing",3,0,0,"normal",0,false,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"pre_stop",16,"stream1","preStop",3,259,0,"cancel",0,false,"SO","H_ROOT_PEER_ROOT",0,1,1,{{{0,257},{0,0}}},false},
    {"cancel_first",32,"stream129","cancel:first",3,259,1,"cancel",1,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"cancel_prefixEnd",32,"stream129","cancel:prefixEnd",3,259,129,"cancel",129,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"cancel_tailFirst",32,"stream129","cancel:tailFirst",3,259,130,"cancel",130,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"cancel_tailLast",32,"stream129","cancel:tailLast",3,259,258,"cancel",258,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"cancel_last",32,"stream129","cancel:last",3,259,259,"cancel",259,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"throw_first",32,"stream129","throw:first",3,259,1,"throw",1,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"throw_prefixEnd",32,"stream129","throw:prefixEnd",3,259,129,"throw",129,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"throw_tailFirst",32,"stream129","throw:tailFirst",3,259,130,"throw",130,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"throw_tailLast",32,"stream129","throw:tailLast",3,259,258,"throw",258,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"throw_last",32,"stream129","throw:last",3,259,259,"throw",259,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",31,0,1,{{{31,257},{0,0}}},false},
    {"first_peer2_then_singletons16",16,"firstPeer2","natural",3,4,4,"normal",0,true,"SO","H_ONLY",0,15,0,{{{0,0},{0,0}}},false},
    {"all_peer2_no_certificate32",32,"allPeer2","natural",3,6,6,"normal",0,true,"REVERSE_ALTERNATE","H_ONLY",0,31,0,{{{0,0},{0,0}}},false}
};
static_assert(std::size(cases)==44);
struct FixtureThrow final:std::exception {const char* what()const noexcept override{return "ZWAJ exact callback sentinel";}};
void require(bool ok,const char* msg){if(!ok)throw std::logic_error(msg);}
std::string digits(unsigned n){require(n<1000,"term index cap");std::string s(3,'0');for(unsigned i=3;i>0;--i){s[i-1]=char('0'+n%10);n/=10;}return s;}
std::string hub(unsigned h){return "<urn:zwaj:h:"+digits(h)+">";}
std::string pred(unsigned p){return "<urn:zwaj:p:"+digits(p)+">";}
std::string leaf(unsigned p,unsigned h,unsigned j){return "<urn:zwaj:l:"+digits(p)+":"+digits(h)+":"+digits(j)+">";}
bool reversed(const Case& c,unsigned p){std::string_view o=c.orientation;return o=="REVERSE_ALL"||(o=="REVERSE_ALTERNATE"&&p%2);}
using Counts=std::array<std::array<unsigned,64>,4>;
Counts counts(const Case& c){
    require(c.hubs<=4&&c.k<=64,"fixture static bounds");Counts g{};
    for(unsigned h=0;h<c.hubs;++h)for(unsigned p=0;p<c.k;++p)g[h][p]=1;
    for(unsigned i=0;i<c.hotcount;++i)g[1][c.hot[i].p]=c.hot[i].n;
    if(c.sequence)g[2][31]=129;
    if(std::string_view(c.kind)=="firstPeer2")g[0][c.peer]=2;
    if(std::string_view(c.kind)=="allPeer2")for(unsigned h=0;h<c.hubs;++h)g[h][c.peer]=2;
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
            add(p,"<urn:zwaj:d:"+digits(p)+":"+digits(h)+">","<urn:zwaj:dl:"+digits(p)+":"+digits(h)+">");
    }else{
        for(unsigned h=0;h<c.hubs;++h)for(unsigned p=0;p<c.k;++p)for(unsigned j=0;j<g[h][p];++j)
            add(p,hub(h),leaf(p,h,j));
        const auto max=*std::max_element(totals.begin(),totals.begin()+c.k);
        for(unsigned p=0;p<c.k;++p){
            const auto deficit=max-totals[p];
            for(unsigned j=0;j<deficit;++j)
                add(p,"<urn:zwaj:d:"+digits(p)+":"+digits(j)+">","<urn:zwaj:dl:"+digits(p)+":"+digits(j)+">");
            require(totals[p]==max&&totals[p]<4096,"equal predicate route cardinality");
        }
    }
    require(n<=8288,"fixed graph bound");
    std::istringstream in(nt.str());auto store=Store::build(in);
    require(store.size()==n,"unique exact N-Triples graph");
    return store;
}
std::vector<std::string> projection(const Case& c){
    const auto v=[](unsigned p){return "v"+std::to_string(p);};
    std::string_view s=c.projection;
    if(s=="H_ONLY")return {"h"};
    if(s=="H_LEAF0_LAST_LEAF0")return {"h",v(0),v(c.k-1),v(0)};
    if(s=="H_ROOT_PEER_ROOT")return {"h",v(c.root),v(c.peer),v(c.root)};
    if(s=="H_PEER_PEER")return {"h",v(c.peer),v(c.peer)};
    throw std::logic_error("unknown frozen projection");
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
        const std::string predicate=mode=="variablePredicate"&&p==0?"?predicate":(mode=="missing"&&p==0?"<urn:zwaj:missing>":pred(p));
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
struct Expected {
    const Case& c;const Counts& g;std::array<std::uint64_t,4> by_h{};
    std::uint64_t observed=0;std::string variable_order;
    void compare(const Store::Row& row){
        require(observed<c.callbacks,"extra actual callback");
        const std::string_view mode=c.mode;const auto cols=projection(c);
        require(row.size()==cols.size(),"actual callback column count");
        unsigned h=0;std::uint64_t local=observed;
        if(mode=="variablePredicate"){
            for(;h<c.hubs;++h)if(row[0]==hub(h))break;
            require(h<c.hubs,"variable predicate actual hub");
            require(by_h[h]<c.k,"variable predicate bag multiplicity");
            variable_order.push_back(char('0'+h));
        }else if(mode=="distinct")h=static_cast<unsigned>(observed);
        else if(mode=="bound")h=1;
        else {
            if(mode=="offset")local+=2;
            for(;h<c.hubs;++h){const auto n=group_rows(c,g,h);if(local<n)break;local-=n;}
            require(h<c.hubs,"exact independent ordinal");
        }
        std::array<unsigned,64> coords{};
        // Fixture has at most two nonsingleton independent leaves. An actual
        // streamed root is outermost; complete groups order by lengths then original index.
        if(mode!="variablePredicate"&&mode!="distinct"&&mode!="bound"){
            std::array<unsigned,64> dims{};std::size_t nd=0;unsigned streamed=64,overflows=0;
            for(unsigned p=0;p<c.k;++p)if(g[h][p]>1){dims[nd++]=p;if(g[h][p]>4096/c.k){streamed=p;++overflows;}}
            if(overflows<2){
                std::sort(dims.begin(),dims.begin()+nd,[&](unsigned a,unsigned b){
                    if(overflows==1&&(a==streamed||b==streamed))return a==streamed&&b!=streamed;
                    return g[h][a]!=g[h][b]?g[h][a]<g[h][b]:a<b;});
                for(std::size_t i=nd;i>0;--i){auto p=dims[i-1];coords[p]=static_cast<unsigned>(local%g[h][p]);local/=g[h][p];}
                require(local==0,"complete ordinal decomposition");
            }else require(cols==std::vector<std::string>{"h"},"two-stream oracle only exact hub multiplicity");
        }
        for(std::size_t i=0;i<cols.size();++i){
            std::string term;
            if(cols[i]=="h")term=hub(h);
            else {require(cols[i].size()>1&&cols[i][0]=='v',"known projection");const auto p=static_cast<unsigned>(std::stoul(cols[i].substr(1)));require(p<c.k,"known leaf");term=leaf(p,h,coords[p]);}
            require(row[i]==term,"exact independent lexical callback mismatch");
        }
        ++by_h[h];++observed;
    }
};
std::string group_key(const diag::Group& q){return std::string(q.key.data(),q.keylen);}
void verify_trace(const Case& c,const Counts& g,const diag::Trace& t){
    require(!t.overflow&&t.nr<=diag::max_routes&&t.ng<=diag::max_groups,"bounded actual trace");
    const std::string_view mode=c.mode;
    if(mode=="dataset"){require(t.dataset_calls==1&&t.public_calls==(enabled?0U:1U),"Dataset exact default provenance");}
    else if(mode=="profile"||mode=="forced"||mode=="ask"){require(t.public_calls==0&&t.dataset_calls==0,"non-public provenance");}
    else require(t.public_calls==1&&t.dataset_calls==0,"actual public Store provenance");
    // Top-level ORDER/nested algebra reaches the resident BGP through
    // algebra.cpp basic_group -> detail::execute_basic -> execute_query.
    // Its actual inner route is still visible here, but private provenance
    // false prevents direct shape admission.
    const bool merge=mode!="variablePredicate"&&mode!="missing"&&mode!="preStop";
    const std::size_t nr=mode=="preStop"?0:1;
    require(t.nr==nr,"exact source-derived actual route count");
    if(nr){
        const auto& r=t.routes[0];
        const auto strategy=merge?QueryPlan::Strategy::MergeJoin:mode=="variablePredicate"?QueryPlan::Strategy::SemiJoin:QueryPlan::Strategy::Empty;
        require(r.strategy==static_cast<int>(strategy)&&r.merge==merge&&r.requested==(mode=="worker2"?2U:1U)&&r.reserved==0&&
                r.profile==(mode=="profile"||mode=="forced")&&r.forced==(mode=="forced")&&!r.group,
                "exact source-derived actual route/role/reservation");
    }
    bool certified=false;
    std::size_t wanted=c.hubs;
    if(!merge||std::string_view(c.kind)=="noConvergence")wanted=0;
    else if(mode=="bound"||mode=="ask")wanted=1;
    else if(mode=="limit")wanted=2;
    else if(c.stop)wanted=c.stop==1?1U:c.stop==259?3U:2U;
    require(t.ng==wanted,"exact source-derived converged hub count");
    std::uint64_t emitted_before=0;
    for(std::size_t i=0;i<t.ng;++i){
        const auto& a=t.groups[i];
        const auto h=mode=="bound"?std::size_t{1}:i;
        require(h<c.hubs&&group_key(a)==hub(static_cast<unsigned>(h))&&a.k==c.k&&a.cap==4096/c.k,"actual exact hub/cap");
        unsigned first=64,second=64;
        for(unsigned p=0;p<c.k;++p)if(g[h][p]>a.cap){if(first==64)first=p;else{second=p;break;}}
        require(a.first==first&&a.second==second&&a.peers==(second==64),"actual group overflow and peer completion");
        if(a.peers)for(unsigned p=0;p<c.k;++p)require(a.sizes[p]==std::min<std::size_t>(g[h][p],a.cap),"actual buffered group sizes");
        else for(std::size_t p=0;p<a.sizes.size();++p)require(a.sizes[p]==0,"no stale group size observed");
        const auto all_single=std::all_of(g[h].begin(),g[h].begin()+c.k,[](unsigned n){return n==1;});
        bool stream_single=first<64&&second==64;
        for(unsigned p=0;p<c.k;++p)if(p!=first&&g[h][p]!=1)stream_single=false;
        const bool shape=c.target&&enabled&&(all_single||stream_single);
        const bool first_certificate=shape&&!certified;
        const unsigned wanted_direct=shape?(all_single?1U:2U):0U;
        require(a.cardinality==shape&&a.certify==first_certificate&&a.shape==shape&&a.direct==wanted_direct&&a.cleanup==(wanted_direct!=0)&&a.generic==(wanted_direct==0),"exact actual fence/certificate/validator/direct/decline/cleanup");
        certified=certified||first_certificate;
        const auto full=group_rows(c,g,static_cast<unsigned>(h));
        const auto n=c.stop?std::min(full,c.stop-emitted_before):full;
        const bool stopped=c.stop&&emitted_before+n==c.stop;
        if(wanted_direct==1)require(a.singles==1&&!a.prefix&&!a.tail&&!a.tail_adv&&!a.legacy_tail_adv,"single direct callback");
        else if(wanted_direct==2){
            const auto prefix=std::min<std::uint64_t>(n,a.cap);
            const auto tail=n-prefix;
            const auto advances=tail-(tail>0&&stopped?1:0);
            require(!a.singles&&a.prefix==prefix&&a.tail==tail&&a.tail_adv==advances&&!a.legacy_tail_adv,"exact direct prefix/tail and stop-before-advance");
        }else{
            std::uint64_t legacy=0;
            if(first!=64&&mode!="limit"){
                // Legacy tail advances count root rows, not Cartesian output.
                if(c.stop){const auto tail=n>a.cap?n-a.cap:0;legacy=tail-(tail>0&&stopped?1:0);}
                else legacy=g[h][first]-a.cap;
            }
            require(!a.singles&&!a.prefix&&!a.tail&&!a.tail_adv&&a.legacy_tail_adv==legacy,"exact generic root-tail consumption, no direct effect");
        }
        emitted_before+=n;
    }
    require(t.shapes==static_cast<unsigned>(certified),"exact once-only successful certificate");
}
void print_trace(const Case& c,const Expected& e,const diag::Trace& t,std::uint64_t graph_size){
    std::cout<<"CASE "<<c.id<<" "<<e.observed<<" "<<c.termination<<" "<<graph_size<<" "<<t.public_calls<<" "<<t.dataset_calls<<" "<<t.shapes<<" "<<t.nr<<" "<<t.ng;
    for(auto n:e.by_h)std::cout<<" "<<n;
    std::cout<<" "<<(e.variable_order.empty()?"-":e.variable_order)<<"\n";
    for(std::size_t i=0;i<t.nr;++i){const auto& a=t.routes[i];std::cout<<"ROUTE "<<i<<" "<<a.strategy<<" "<<a.requested<<" "<<a.reserved<<" "<<a.merge<<" "<<a.profile<<" "<<a.forced<<" "<<a.group<<"\n";}
    for(std::size_t i=0;i<t.ng;++i){const auto& a=t.groups[i];std::cout<<"GROUP "<<i<<" "<<group_key(a)<<" "<<a.k<<" "<<a.cap<<" "<<a.first<<" "<<a.second<<" "<<a.peers<<" "<<a.shape<<" "<<unsigned(a.direct)<<" "<<a.generic<<" "<<a.cleanup<<" "<<a.singles<<" "<<a.prefix<<" "<<a.tail<<" "<<a.tail_adv<<" "<<a.legacy_tail_adv<<" "<<a.cardinality<<" "<<a.certify;if(a.peers)for(std::size_t p=0;p<a.k;++p)std::cout<<" "<<a.sizes[p];std::cout<<"\n";}
}
void run(const Case& c){
    const auto g=counts(c);auto store=build(c,g);const auto graph_size=store.size();auto query=make_query(c);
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
            else if(mode=="dataset"){Dataset ds(store);ds.select(query,callback,1,stop.get_token());}
            else if(mode=="profile"){auto ignored=store.profile(query,callback,1,stop.get_token());(void)ignored;}
            else if(mode=="forced"){auto ignored=store.profile_join(query,Store::JoinAlgorithm::Merge,callback,stop.get_token());(void)ignored;}
            else if(mode=="select")store.select(query,callback);
            else store.select_parallel(query,callback,mode=="worker2"?2:1,stop.get_token());
        }catch(const FixtureThrow& x){require(std::string_view(x.what())=="ZWAJ exact callback sentinel","typed callback sentinel");termination="throw";}
        catch(const std::runtime_error& x){require(std::string_view(x.what())=="query cancelled","typed exact cancellation");termination="cancel";}
    }
    require(termination==std::string_view(c.termination)&&expected.observed==c.callbacks&&store.size()==graph_size,"exact case termination/count/graph size");
    if(mode=="variablePredicate")for(unsigned h=0;h<c.hubs;++h)require(expected.by_h[h]==c.k,"exact variable predicate bag");
    verify_trace(c,g,trace);
    print_trace(c,expected,trace,graph_size);
}
}
int main(int argc,char**){
    try{
        require(argc==1,"fixed zero native arguments");
        std::cout<<"ZWAJ_FOCUSED_V2 "<<(enabled?"ON":"OFF")<<" 44\n";
        std::uint64_t callbacks=0,full=0;
        for(const auto& c:cases){run(c);callbacks+=c.callbacks;full+=c.full;}
        require(callbacks==37528&&full==39338,"frozen denominator");
        std::cout<<"DONE 44 "<<callbacks<<" "<<full<<"\n";return 0;
    }catch(const std::exception& x){std::cerr<<"ZWAJ focused failure: "<<x.what()<<"\n";return 2;}
}
