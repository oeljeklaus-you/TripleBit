#pragma once
// ZWAJ exact clean public no-file fixtures; no observer or timing.
#include "triplebit.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iterator>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
namespace zwaj_clean {
using namespace triplebit;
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
    {"stream24_prefix129_prospective",24,"stream129","natural",3,301,301,"normal",0,true,"REVERSE_ALTERNATE","H_ROOT_PEER_ROOT",23,0,1,{{{23,299},{0,0}}},false},
    {"stream32_prefix1",32,"stream1","natural",3,131,131,"normal",0,true,"REVERSE_ALL","H_ROOT_PEER_ROOT",31,0,1,{{{31,129},{0,0}}},false},
    {"stream32_prefix129_duplicates",32,"stream129","natural",3,259,259,"normal",0,true,"SO","H_PEER_PEER",0,1,1,{{{0,257},{0,0}}},false},
    {"complete_peer2_late",16,"peer2","natural",3,4,4,"normal",0,true,"SO","H_ROOT_PEER_ROOT",0,15,1,{{{15,2},{0,0}}},false},
    {"stream_peer2_early",16,"streamPeer2","natural",3,516,516,"normal",0,true,"SO","H_ROOT_PEER_ROOT",15,0,2,{{{15,257},{0,2}}},false},
    {"stream_peer2_late",32,"streamPeer2","natural",3,260,260,"normal",0,true,"SO","H_ROOT_PEER_ROOT",0,31,2,{{{0,129},{31,2}}},false},
    {"two_stream_stale32",32,"twoStreams","natural",3,16643,16643,"normal",0,true,"SO","H_ONLY",0,1,2,{{{0,129},{1,129}}},false},
    {"exact_buffer_cap32",32,"exactCap","natural",3,130,130,"normal",0,true,"SO","H_ROOT_PEER_ROOT",0,1,1,{{{0,128},{0,0}}},false},
    {"short2",2,"singleton","natural",3,3,3,"normal",0,false,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"no_convergence16",16,"noConvergence","natural",3,0,0,"normal",0,true,"SO","H_ONLY",0,1,0,{{{0,0},{0,0}}},false},
    {"short15",15,"singleton","natural",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"long33",33,"singleton","natural",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"worker2",16,"singleton","worker2",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"dataset_default",16,"singleton","dataset",3,3,3,"normal",0,false,"SO","H_LEAF0_LAST_LEAF0",0,1,0,{{{0,0},{0,0}}},false},
    {"distinct",16,"stream1","distinct",3,259,3,"normal",0,false,"SO","H_ONLY",0,1,1,{{{0,257},{0,0}}},false},
    {"offset",16,"stream1","offset",3,259,257,"normal",0,false,"SO","H_ONLY",0,1,1,{{{0,257},{0,0}}},false},
};
static_assert(std::size(cases)==21);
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
}
