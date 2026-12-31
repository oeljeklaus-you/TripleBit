// Source-only diagnostic oracle: public natural query + private cursor adversarial cases.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#ifdef TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE
#include "storage/resident_monotone_range_test.hpp"
#endif
#include <algorithm>
#include <array>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace {
using triplebit::Store;
using triplebit::detail::Graph;
using triplebit::QueryProfile;
using Triple=std::array<triplebit::Id,3>;
using Edge=std::array<unsigned,3>;
using Rows=std::vector<std::vector<std::string>>;
constexpr bool enabled=
#ifdef TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_RANGE
true;
#else
false;
#endif
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string v(unsigned n){return "<urn:v:"+std::to_string(n)+">";}
std::string p(unsigned n){return "<urn:p:"+std::to_string(n)+">";}
void reset_counts(){
#ifdef TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE
    triplebit::detail::resident_monotone_reset_counters();
#endif
}
void check_zero_admission(){
#ifdef TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE
    const auto c=triplebit::detail::resident_monotone_counts();
    need(c.admissions==0&&c.reuses==0&&c.bounded_fallbacks==0&&c.scan.opens==0,"out-of-scope route unchanged");
#endif
}
void natural_skew(bool incoming){
    std::vector<Edge> edges;
    for(unsigned h=0;h<8;++h)for(unsigned i=0;i<4096;++i){
        const unsigned leaf=8+h*4096+i;
        edges.push_back({h,i%8,leaf});edges.push_back({leaf,(i+1)%8,h});
    }
    need(edges.size()==65536,"fixed skew");
    // Independent lexical oracle from original input adjacency, not engine IDs/statistics.
    std::multimap<unsigned,unsigned> tail;
    for(const auto& e:edges)if(e[1]==1)tail.emplace(e[0],e[2]);
    Rows expected;
    for(const auto& e:edges)if(e[0]==0&&e[1]==0){
        auto [i,end]=tail.equal_range(e[2]);for(;i!=end;++i)expected.push_back({v(e[2]),v(i->second)});
    }
    need(expected.size()==512,"exact 512 tuples");
    std::ostringstream data;
    for(const auto& e:edges)data<<v(e[incoming?2:0])<<' '<<p(e[1])<<' '<<v(e[incoming?0:2])<<" .\n";
    std::istringstream source(data.str());const auto db=Store::build(source);
    need(db.size()==65536,"exact stored graph");
    const std::string body=incoming?
        "?m <urn:p:0> <urn:v:0> . ?e <urn:p:1> ?m .":
        "<urn:v:0> <urn:p:0> ?m . ?m <urn:p:1> ?e .";
    std::istringstream query("SELECT ?m ?e WHERE { "+body+" }");
    auto q=triplebit::parse_query(query);
    need(db.explain(q).strategy==triplebit::QueryPlan::Strategy::IndexedJoin,"actual natural indexed route");
    reset_counts();
    Rows actual;
    db.select(q,[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());});
    need(actual==expected,"exact ordered natural skew lexical tuples");
    std::cout<<"RESIDENT_MONOTONE_BAG "<<incoming<<' '<<actual.size()<<" OK\n";
#ifdef TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE
    const auto c=triplebit::detail::resident_monotone_counts();
    need(c.admissions==1&&c.scan.opens==512&&c.scan.rows==512&&c.scan.chunks==512&&
         c.scan.disk_reads==0&&c.scan.disk_hits==0&&c.bounded_fallbacks==0,"exact target actual physical scope");
    need(c.reuses==(enabled?(incoming?509:510):0),"modeled target exact reuse count");
    need(c.scan.decoded_bytes==(enabled?(incoming?6239:6227):(incoming?54897:54415)),
         "independent source-model exact target decoded bytes");
    std::cout<<"RESIDENT_MONOTONE_SKEW "<<incoming<<' '<<actual.size()<<' '<<c.admissions<<' '<<c.reuses
             <<' '<<c.bounded_fallbacks<<' '<<c.scan.opens<<' '<<c.scan.rows<<' '<<c.scan.chunks
             <<' '<<c.scan.decoded_bytes<<'\n';
#endif
    // LIMIT and requested parallel are intentionally out of scope.
    q.limit=1;reset_counts();actual.clear();db.select(q,[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());});
    need(actual==Rows{expected.front()},"exact limit fallback");check_zero_admission();
    q.limit.reset();reset_counts();actual.clear();db.select_parallel(q,[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());},2);
    auto want=expected;std::sort(want.begin(),want.end());std::sort(actual.begin(),actual.end());
    need(actual==want,"exact parallel fallback bag");check_zero_admission();
    reset_counts();std::stop_source stop;unsigned rows=0;bool caught=false;
    try{db.select_parallel(q,[&](const Store::Row&){++rows;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& e){caught=std::string(e.what())=="query cancelled";}
    need(caught&&rows==1,"callback cancellation unchanged");
    reset_counts();actual.clear();db.select(q,[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());});
    need(actual==expected,"fresh query after cancellation");
    std::cout<<"RESIDENT_MONOTONE_FALLBACKS "<<incoming<<" OK\n";
}
#if defined(TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_RANGE) || defined(TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE)
void direct_controls(bool incoming){
    // Sorted internal-key fixture with singleton runs, alternating large
    // groups, an absent-but-known key, repeated and boundary-spanning groups.
    std::vector<Edge> edges;
    for(unsigned k=0;k<260;++k){
        const unsigned n=k==130?1040u:(k>=180&&k%2==0?16u:1u);
        if(k==80)edges.push_back({k,1,1000});
        else for(unsigned j=0;j<n;++j)edges.push_back({k,0,1000+j});
    }
    std::ostringstream data;
    for(const auto& e:edges)data<<v(e[incoming?2:0])<<' '<<p(e[1])<<' '<<v(e[incoming?0:2])<<" .\n";
    std::istringstream in(data.str());const auto g=Graph::build(in);
    Graph::Cursor old,candidate;
    Graph::Cursor::ResidentProbe state;
    QueryProfile::Scan off{},on{};
    std::vector<unsigned> keys;
    for(unsigned k=1;k<260;++k)keys.push_back(k);
    for(unsigned k:{259u,130u,130u,2u,80u,81u,79u,80u,81u})keys.push_back(k);
    unsigned exact=0;
    for(const auto k:keys){
        const auto id=g.lookup(v(k)),pred=g.lookup(p(0));
        const Triple terms=incoming?Triple{0,pred,id}:Triple{id,pred,0};
        old.reset(g,terms,false,&off);candidate.reset_resident_monotone(g,terms,state,&on);
        std::vector<Triple> a,b,want;
        for(const auto& e:edges)if(e[0]==k&&e[1]==0){
            const auto value=g.lookup(v(e[2]));
            want.push_back(incoming?Triple{value,pred,id}:Triple{id,pred,value});
        }
        std::sort(want.begin(),want.end(),[&](const auto& x,const auto& y){return x[incoming?0:2]<y[incoming?0:2];});
        Triple t{};
        while(old.next(t))a.push_back(t);
        for(;;){const bool found=candidate.next(t);state.observe(found);if(!found)break;b.push_back(t);}
        need(a==want&&b==want,"direct exact rows/order for duplicates, miss, boundary and nonmonotone");
        ++exact;
    }
    // Stop after one row, deliberately omit the terminal false. A later
    // reset may never trust the previous group's unproven upper offset.
    for(unsigned k:{130u,131u}){
        const auto id=g.lookup(v(k)),pred=g.lookup(p(0));
        const Triple terms=incoming?Triple{0,pred,id}:Triple{id,pred,0};
        candidate.reset_resident_monotone(g,terms,state,&on);Triple t{};
        if(k==130){need(candidate.next(t),"interrupted large group");state.observe(true);}
        else{
            need(candidate.next(t),"early-stop reset exact first");state.observe(true);
            need(t[incoming?2:0]==id&&t[incoming?0:2]==g.lookup(v(1000)),"early-stop reset exact lexical IDs");
            need(!candidate.next(t),"early-stop reset exact singleton");state.observe(false);
        }
    }
    // Cross-graph reuse must not preserve old direction pointer. New live
    // graph and opposite orientation with completely different IDs/content.
    std::istringstream other("<urn:new:s> <urn:new:p> <urn:new:o> .\n");
    const auto g2=Graph::build(other);const auto p2=g2.lookup("<urn:new:p>"),s2=g2.lookup("<urn:new:s>"),o2=g2.lookup("<urn:new:o>");
    candidate.reset_resident_monotone(g2,incoming?Triple{s2,p2,0}:Triple{0,p2,o2},state,&on);
    Triple t{};need(candidate.next(t)&&t==Triple{s2,p2,o2},"new graph/orientation reset exact");state.observe(true);
    need(!candidate.next(t),"new graph exact singleton");state.observe(false);
    need(off.opens==keys.size()&&off.rows>keys.size()&&on.opens==off.opens+3,"direct actual exact scope");
    std::cout<<"RESIDENT_MONOTONE_DIRECT "<<incoming<<' '<<exact<<" OK\n";
}
#endif
}
int main(){
    natural_skew(false);natural_skew(true);
#if defined(TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_RANGE) || defined(TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE)
    direct_controls(false);direct_controls(true);
#endif
}
