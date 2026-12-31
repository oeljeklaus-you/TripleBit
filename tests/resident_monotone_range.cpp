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
#ifdef TRIPLEBIT_TEST_RESIDENT_MONOTONE_ADAPTIVE
#include <tuple>
#endif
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
#ifdef TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_ADAPTIVE
    need(c.single_seed_bypasses==0&&c.large_degree_bypasses==0&&c.reverse_seed_bypasses==0&&
         c.reverse_seed_tails==0&&c.reverse_seed_both_bound==0,"out-of-scope adaptive gate unchanged");
#endif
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
#ifdef TRIPLEBIT_TEST_RESIDENT_MONOTONE_ADAPTIVE
#ifndef TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE
#error "Adaptive focused tests require exact original diagnostic counters"
#endif
// Use the unchanged performance fixture input order, independent first-seen
// lexical IDs and exact sorted edge adjacency, not engine degree estimates.
std::vector<Edge> adaptive_fixture(unsigned g){
    std::vector<Edge> e;
    if(g==2)for(unsigned i=0;i<65536;++i)e.push_back({i,i%8,(i+1)%65536});
    if(g==3)for(unsigned k=0;k<4;++k)for(unsigned a=0;a<128;++a)for(unsigned b=0;b<128;++b)
        e.push_back({k*128+a,b%8,((k+1)%4)*128+b});
    if(g==4){
        for(unsigned k=0;k<32;++k)e.push_back({0,0,100+k});
        for(unsigned k=0;k<32;++k)for(unsigned j=0;j<(k==8?1040u:1u);++j)e.push_back({100+k,1,20000+j});
        for(unsigned k=0;k<8192;++k)e.push_back({1000+k,1,22000});
        for(unsigned k=0;k<256;++k)e.push_back({1,2,100+k});
        for(unsigned k=0;k<256;++k)for(unsigned j=0;j<(k%2?16u:1u);++j)e.push_back({100+k,3,23000+j});
        for(unsigned k=0;k<8192;++k)e.push_back({1000+k,3,24000});
    }
    if(g==6){
        for(unsigned k=0;k<64;++k)e.push_back({0,0,100+k});
        for(unsigned k=0;k<64;++k){
            const unsigned degree=k%4==1?7u:k%4==3?8u:1u;
            for(unsigned j=0;j<degree;++j)e.push_back({100+k,1,23000+j});
        }
        for(unsigned k=0;k<8192;++k)e.push_back({1000+k,1,24000});
    }
    return e;
}
void adaptive_natural(const char* label,unsigned g,unsigned anchor,unsigned p0,unsigned p1,
                      unsigned probes,unsigned rows,unsigned multi,unsigned reuse,unsigned old_fail,
                      bool incoming=false){
    const auto edges=adaptive_fixture(g);
    std::map<std::string,std::size_t> ids;
    auto intern=[&](const std::string& term){
        return ids.try_emplace(term,ids.size()+1).first->second;
    };
    std::ostringstream data;
    std::multimap<unsigned,unsigned> tails;
    for(const auto& e:edges){
        const auto s=v(e[incoming?2:0]),pred=p(e[1]),o=v(e[incoming?0:2]);
        intern(s);intern(pred);intern(o);
        data<<s<<' '<<pred<<' '<<o<<" .\n";
        if(e[1]==p1)tails.emplace(e[0],e[2]);
    }
    std::vector<std::tuple<std::size_t,std::size_t,std::string,std::string>> lex;
    for(const auto& e:edges)if(e[0]==anchor&&e[1]==p0){
        auto [i,end]=tails.equal_range(e[2]);
        for(;i!=end;++i)lex.emplace_back(ids.at(v(e[2])),ids.at(v(i->second)),v(e[2]),v(i->second));
    }
    std::sort(lex.begin(),lex.end());
    Rows expected;
    for(const auto& x:lex)expected.push_back({std::get<2>(x),std::get<3>(x)});
    need(expected.size()==rows,"independent exact adaptive lexical tuple count");
    std::istringstream in(data.str());const auto db=Store::build(in);
    const std::string body=incoming?
        "?m "+p(p0)+" "+v(anchor)+" . ?e "+p(p1)+" ?m .":
        v(anchor)+" "+p(p0)+" ?m . ?m "+p(p1)+" ?e .";
    std::istringstream query("SELECT ?m ?e WHERE { "+body+" }");
    auto q=triplebit::parse_query(query);
    const auto plan=db.explain(q);
    need(plan.strategy==triplebit::QueryPlan::Strategy::IndexedJoin&&plan.patterns.size()==2&&
         plan.patterns[0].estimated_rows==probes&&plan.first_pattern==0,"exact natural indexed anchor seed");
    reset_counts();Rows ordinary;(void)db.profile(q,[&](const Store::Row& r){ordinary.emplace_back(r.begin(),r.end());});
    need(ordinary==expected,"exact ordinary profiled reference path");check_zero_admission();
    reset_counts();Rows forced;(void)db.profile_join(q,Store::JoinAlgorithm::Indexed,[&](const Store::Row& r){forced.emplace_back(r.begin(),r.end());});
    auto forced_expected=expected;std::sort(forced.begin(),forced.end());std::sort(forced_expected.begin(),forced_expected.end());
    need(forced==forced_expected,"forced indexed profile exact bag");check_zero_admission();
    reset_counts();Rows actual;
    db.select(q,[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());});
    need(actual==expected,"adaptive exact natural order and multiplicity");
    const auto c=triplebit::detail::resident_monotone_counts();
#ifdef TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_ADAPTIVE
    const auto singleton_guard=probes==1?1u:0u;
    need(c.single_seed_bypasses==singleton_guard&&c.large_degree_bypasses==multi&&
         c.reverse_seed_bypasses==0&&c.reverse_seed_tails==0&&c.reverse_seed_both_bound==0,
         "actual exact structural bypass counters");
    need(c.admissions==(singleton_guard?0u:1u)&&c.scan.opens==(singleton_guard?0u:probes)&&c.scan.rows==(singleton_guard?0u:rows)&&
         c.bounded_fallbacks==0&&c.reuses==reuse,"actual adaptive exact target and adverse work");
    std::cout<<"RESIDENT_MONOTONE_ADAPTIVE "<<label<<' '<<incoming<<' '<<rows<<' '<<c.admissions<<' '<<c.single_seed_bypasses<<' '<<c.large_degree_bypasses<<' '<<c.reuses<<' '<<c.bounded_fallbacks<<' '<<c.scan.opens<<' '<<c.scan.rows<<'\n';
#else
    need(c.admissions==1&&c.scan.opens==probes&&c.scan.rows==rows&&
         c.bounded_fallbacks==(enabled?old_fail:0u),"ordinary original exact diagnostic work");
    need(c.reuses==(enabled?(g==6?0u:reuse):0u),"original known exact reuse");
    std::cout<<"RESIDENT_MONOTONE_ADAPTIVE_BASE "<<label<<' '<<incoming<<' '<<rows<<' '<<c.admissions<<' '<<c.reuses<<' '<<c.bounded_fallbacks<<' '<<c.scan.opens<<' '<<c.scan.rows<<'\n';
#endif
    need(c.scan.disk_reads==0&&c.scan.disk_hits==0,"no disk path");
    if(g==2){
        std::vector<std::tuple<std::size_t,std::size_t,std::string,std::string>> full;
        for(const auto& e:edges)if(e[1]==p1)
            full.emplace_back(ids.at(v(e[0])),ids.at(v(e[2])),v(e[0]),v(e[2]));
        std::sort(full.begin(),full.end());Rows full_expected;
        for(const auto& x:full)full_expected.push_back({std::get<2>(x),std::get<3>(x)});
        need(full_expected.size()==8192,"fixed exact fullscan oracle");
        std::istringstream scan_query("SELECT ?m ?e WHERE { ?m "+p(p1)+" ?e . }");
        const auto full_q=triplebit::parse_query(scan_query);
        need(db.explain(full_q).strategy==triplebit::QueryPlan::Strategy::SerialScan,"exact natural fullscan route");
        reset_counts();Rows full_actual;db.select(full_q,[&](const Store::Row& r){full_actual.emplace_back(r.begin(),r.end());});
        need(full_actual==full_expected,"fullscan exact lexical order");check_zero_admission();
        std::cout<<"RESIDENT_MONOTONE_ADAPTIVE_FULLSCAN 8192 OK\n";
    }
}
// Actual group-5 shape, transposition, syntactic reversal, tied seed, and
// disjoint keys. Independent lexical bag; preserve ordinary natural order.
void reverse_seed_natural(bool incoming,bool swapped,bool tie,bool disjoint){
    const unsigned anchors=tie?512u:8192u;
    std::ostringstream data;
    for(unsigned k=1;k<=anchors;++k)
        data<<v(incoming?k:0)<<' '<<p(0)<<' '<<v(incoming?0:k)<<" .\n";
    Rows expected;
    for(unsigned j=0;j<512;++j){
        const unsigned key=disjoint?9000u+512u-j:512u-j, leaf=20000u+j;
        data<<v(incoming?key:leaf)<<' '<<p(1)<<' '<<v(incoming?leaf:key)<<" .\n";
        if(key<=anchors)expected.push_back({v(key),v(leaf)});
    }
    std::sort(expected.begin(),expected.end());
    std::istringstream source(data.str());const auto db=Store::build(source);
    need(db.size()==anchors+512,"fixed exact reverse-seed fixture");
    const auto a=incoming?"?m "+p(0)+" "+v(0):v(0)+" "+p(0)+" ?m";
    const auto b=incoming?"?m "+p(1)+" ?e":"?e "+p(1)+" ?m";
    std::istringstream query("SELECT ?m ?e WHERE { "+(swapped?b+" . "+a:a+" . "+b)+" . }");
    const auto q=triplebit::parse_query(query);
    const unsigned ai=swapped?1u:0u, bi=1u-ai, root=tie?ai:bi, tail=1u-root;
    const auto plan=db.explain(q);
    const auto strategy=tie?triplebit::QueryPlan::Strategy::MergeJoin:triplebit::QueryPlan::Strategy::IndexedJoin;
    need(plan.strategy==strategy&&plan.workers==1&&plan.patterns.size()==2&&
         (tie?!plan.first_pattern:plan.first_pattern==root)&&!plan.estimated_join&&
         plan.patterns[ai].estimated_rows==anchors&&plan.patterns[bi].estimated_rows==512,
         "exact actual natural reverse/tied plan (tie is not an admitted indexed route)");
    reset_counts();Rows ordinary;
    const auto prof=db.profile(q,[&](const Store::Row& r){ordinary.emplace_back(r.begin(),r.end());});
    auto bag=ordinary;std::sort(bag.begin(),bag.end());need(bag==expected,"independent reverse lexical bag");
    need(prof.actual_strategy==plan.strategy&&prof.workers==1&&prof.output_rows==expected.size()&&
         prof.patterns.size()==2,"ordinary reference actual route and rows");
    // A disjoint key has exact zero degree. The unchanged candidate chooser
    // returns its sentinel before the final cursor opens, independently of
    // the reverse-root bypass. Only matched B rows reach the final cursor.
    const unsigned actual_tail_opens=disjoint?0u:512u;
    if(!tie)need(prof.patterns[root].probe.opens==1&&prof.patterns[root].probe.rows==512&&
         prof.patterns[tail].probe.opens==actual_tail_opens&&prof.patterns[tail].probe.rows==expected.size(),
         "ordinary reverse reference actual root and tail work");
    check_zero_admission();
    reset_counts();Rows actual;db.select(q,[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());});
    need(actual==ordinary,"exact natural reverse order and multiplicity");
    const auto c=triplebit::detail::resident_monotone_counts();
#ifdef TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_ADAPTIVE
    need(c.admissions==(tie?0u:1u)&&c.single_seed_bypasses==0&&c.large_degree_bypasses==0&&
         c.reverse_seed_bypasses==(tie?0u:1u)&&c.reverse_seed_tails==(tie?0u:actual_tail_opens)&&
         c.reverse_seed_both_bound==(tie?0u:actual_tail_opens)&&c.scan.opens==0&&c.scan.rows==0&&
         c.reuses==0&&c.bounded_fallbacks==0&&c.scan.decoded_bytes==0,
         "exact reverse root bypass and all fully-bound tails; tie has no admission");
    std::cout<<"RESIDENT_MONOTONE_REVERSE "<<incoming<<' '<<swapped<<' '<<tie<<' '<<disjoint<<' '
             <<actual.size()<<' '<<c.reverse_seed_bypasses<<' '<<c.reverse_seed_tails<<' '
             <<c.reverse_seed_both_bound<<' '<<c.scan.opens<<' '<<c.scan.rows<<'\n';
#else
    need(c.admissions==(tie?0u:1u)&&c.scan.opens==(tie?0u:actual_tail_opens)&&
         c.scan.rows==(tie?0u:expected.size())&&c.reuses==0&&c.bounded_fallbacks==0,
         "original diagnostic tail resets; tie has no admission and both-bound cannot reuse");
    std::cout<<"RESIDENT_MONOTONE_REVERSE_BASE "<<incoming<<' '<<swapped<<' '<<tie<<' '<<disjoint<<' '
             <<actual.size()<<' '<<c.scan.opens<<' '<<c.scan.rows<<'\n';
#endif
    need(c.scan.disk_reads==0&&c.scan.disk_hits==0,"exact resident only");
    // Fresh executions cannot retain the disabled policy or diagnostics.
    auto limited=q;limited.limit=1;reset_counts();actual.clear();
    db.select(limited,[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());});
    need(actual==(ordinary.empty()?Rows{}:Rows{ordinary.front()}),"exact limit fallback");check_zero_admission();
    reset_counts();actual.clear();db.select_parallel(q,[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());},2);
    std::sort(actual.begin(),actual.end());need(actual==expected,"exact requested-parallel fallback");check_zero_admission();
    if(!ordinary.empty()){
        reset_counts();std::stop_source stop;unsigned emitted=0;bool caught=false;
        try{db.select_parallel(q,[&](const Store::Row&){++emitted;stop.request_stop();},1,stop.get_token());}
        catch(const std::runtime_error& e){caught=std::string(e.what())=="query cancelled";}
        need(caught&&emitted==1,"reverse callback cancellation unchanged");
    }
    reset_counts();actual.clear();db.select(q,[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());});
    need(actual==ordinary,"fresh reverse query after fallback/cancellation");
}
#endif
}
int main(){
    natural_skew(false);natural_skew(true);
#if defined(TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_RANGE) || defined(TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE)
    direct_controls(false);direct_controls(true);
#endif
#ifdef TRIPLEBIT_TEST_RESIDENT_MONOTONE_ADAPTIVE
    adaptive_natural("sparse",2,0,0,1,1,1,0,0,0);
    adaptive_natural("dense",3,0,0,1,16,256,16,0,0);
    adaptive_natural("boundary",4,0,0,1,32,1071,1,28,0);
    adaptive_natural("alternating",4,1,2,3,256,2176,128,0,4);
    adaptive_natural("alternating-os",4,1,2,3,256,2176,128,0,4,true);
    adaptive_natural("degree7-8",6,0,0,1,64,272,16,15,1);
    for(bool incoming:{false,true})for(bool swapped:{false,true}){
        reverse_seed_natural(incoming,swapped,false,false);
        reverse_seed_natural(incoming,swapped,true,false);
        reverse_seed_natural(incoming,swapped,false,true);
    }
#endif
}
