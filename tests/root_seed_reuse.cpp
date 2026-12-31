// Source-only logical qualification: exact natural resident query and fallback controls.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#ifdef TRIPLEBIT_TEST_ROOT_SEED_REUSE
#include "query/root_seed_reuse_test.hpp"
#endif
#include "query/parallel/query_workers.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace {
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
constexpr bool enabled=
#ifdef TRIPLEBIT_EXPERIMENTAL_ROOT_SEED_REUSE
true;
#else
false;
#endif
using triplebit::Query;
using triplebit::Store;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
std::string vertex(std::size_t layer,std::size_t lane=0){
    return "<urn:upc:v:"+std::to_string(layer)+":"+std::to_string(lane)+">";
}
std::string predicate(std::size_t i){return "<urn:upc:p:"+std::to_string(i)+">";}
std::string var(std::size_t i){return "v"+std::to_string(i);}
void triple(std::string& data,const std::string& s,const std::string& p,const std::string& o){
    data+=s+" "+p+" "+o+" .\n";
}
struct Chain {
    std::size_t k,width;
    bool dense,skew;
    std::string data;
    Query q;
    explicit Chain(std::size_t n,std::size_t w=1,bool d=false,bool s=false):k(n),width(w),dense(d),skew(s){
        for(std::size_t i=0;i<k;++i){
            q.patterns.push_back({{true,var(i)},{false,predicate(i)},{true,var(i+1)}});
            for(std::size_t a=0;a<width;++a){
                if(dense)for(std::size_t b=0;b<width;++b)triple(data,vertex(i,a),predicate(i),vertex(i+1,b));
                else triple(data,vertex(i,a),predicate(i),vertex(i+1,a));
            }
        }
        if(skew)for(std::size_t i=1;i<32;++i)
            triple(data,"<urn:upc:dead-s:"+std::to_string(i)+">",predicate(0),"<urn:upc:dead-o:"+std::to_string(i)+">");
        // Full projection for the branching dense witness; endpoint order
        // and duplicate projection witness for long and skew cases.
        if(dense)for(std::size_t i=0;i<=k;++i)q.projection.push_back(var(i));
        else q.projection={var(k),var(0),var(0)};
    }
    Store build()const{std::istringstream in(data);return Store::build(in);}
    Rows expected()const{
        Rows r;
        if(!dense){
            for(std::size_t j=0;j<width;++j)r.push_back({vertex(k,j),vertex(0,j),vertex(0,j)});
            return r;
        }
        need(width==2&&k==8,"bounded dense fixture");
        for(std::size_t mask=0;mask<(std::size_t{1}<<(k+1));++mask){
            std::vector<std::string> row;
            for(std::size_t i=0;i<=k;++i)row.push_back(vertex(i,(mask>>(k-i))&1));
            r.push_back(std::move(row));
        }
        return r;
    }
};
Rows run(const Store& store,const Query& q,std::size_t workers=1){
    Rows r;
    store.select_parallel(q,[&](const Store::Row& row){r.emplace_back(row.begin(),row.end());},workers);
    return r;
}
std::uint64_t digest(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto put=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){for(const auto& col:row){for(unsigned char ch:col)put(ch);put(0);}put(255);}
    return h;
}
struct Temp {
    std::filesystem::path root=std::filesystem::temp_directory_path()/
        ("triplebit-upc-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    Temp(){need(std::filesystem::create_directory(root),"owned isolated temp");}
    ~Temp(){std::error_code ec;std::filesystem::remove_all(root,ec);}
};
void reset(){
#ifdef TRIPLEBIT_TEST_ROOT_SEED_REUSE
    triplebit::detail::root_seed_reset();
#endif
}
void not_reused(){
#ifdef TRIPLEBIT_TEST_ROOT_SEED_REUSE
    auto t=triplebit::detail::root_seed_counts();
    need(!t.eligible&&!t.reused,"out-of-scope root not reused");
#endif
}
void exact_bag(Rows rows,Rows expected){
    std::sort(rows.begin(),rows.end());std::sort(expected.begin(),expected.end());
    need(rows==expected,"independent exact lexical bag");
}
// Ordinary expected seed: all predicates fixed, no stats, smallest resident
// bucket then binding count then original ordinal. Every bucket nonzero.
void witness(const Store& store,const Query& q,const Rows& expected,
             const std::string& label,std::size_t workers,std::size_t seed,
             Strategy intended,Strategy actual,std::size_t selected,std::size_t reserved,
             bool eligible,bool pair=false){
    const auto baseline=run(store,q);
    exact_bag(baseline,expected);
    reset();const auto rows=run(store,q,workers);
    exact_bag(rows,expected);
    if(actual!=Strategy::ParallelJoin)need(rows==baseline,"exact serial ordered baseline");
    auto sorted=rows;std::sort(sorted.begin(),sorted.end());
#ifdef TRIPLEBIT_TEST_ROOT_SEED_REUSE
    const auto t=triplebit::detail::root_seed_counts();
    const bool started=actual==Strategy::SemiJoin||actual==Strategy::IndexedJoin;
    const bool dynamic=started&&!pair&&!(eligible&&enabled);
    need(t.patterns==q.patterns.size()&&t.intended==unsigned(intended)&&t.actual==unsigned(actual)&&
         t.selected_workers==selected&&t.reserved_workers==reserved&&t.pair_present==pair,"actual physical choice");
    need(t.seed_calls==unsigned(workers>1&&!pair)&&t.seed_estimates==(workers>1&&!pair?q.patterns.size():0),"actual root estimate visits");
    need(t.seed_pattern==(workers>1||pair?seed:t.absent)&&t.root_started==unsigned(started)&&
         t.first_pattern==(started?seed:t.absent)&&t.eligible==unsigned(eligible)&&t.reused==unsigned(eligible&&enabled)&&
         t.root_calls==unsigned(dynamic)&&t.root_estimates==(dynamic?q.patterns.size():0),"exact root chooser/reuse evidence");
    std::cout<<"RSR "<<label<<' '<<rows.size()<<' '<<digest(sorted)<<' '<<t.seed_calls<<' '<<t.seed_estimates<<' '<<t.root_calls<<' '<<t.root_estimates<<' '<<t.eligible<<' '<<t.reused<<' '<<t.root_started<<' '<<t.seed_pattern<<' '<<t.first_pattern<<' '<<t.intended<<' '<<t.actual<<' '<<t.selected_workers<<' '<<t.reserved_workers<<' '<<t.patterns<<' '<<t.pair_present<<'\n';
#else
    std::cout<<"RSR "<<label<<' '<<rows.size()<<' '<<digest(sorted)<<'\n';
#endif
}
void chains(){
    for(std::size_t k:{2U,7U,8U,16U,32U,33U}){
        Chain c(k);const auto st=c.build();
        auto route=k==2?Strategy::MergeJoin:Strategy::SemiJoin;
        witness(st,c.q,c.expected(),"chain-"+std::to_string(k),2,0,route,route,1,0,k!=2);
    }
    for(bool skew:{false,true}){
        Chain c(skew?32:8,skew?1:2,!skew,skew);const auto st=c.build();
        witness(st,c.q,c.expected(),skew?"skew":"dense",2,skew?1:0,Strategy::SemiJoin,Strategy::SemiJoin,1,0,true);
    }
    // An actual shared-hub indexed route, not a forced join algorithm.
    Query star;std::string star_data;
    for(std::size_t i=0;i<8;++i){
        star.patterns.push_back({{true,"h"},{false,predicate(i)},{true,var(i+1)}});
        triple(star_data,vertex(0),predicate(i),vertex(i+1));
    }
    for(std::size_t i=1;i<32;++i)triple(star_data,"<urn:upc:star-dead:"+std::to_string(i)+">",predicate(0),vertex(1));
    star.projection={"h"};std::istringstream input(star_data);auto ss=Store::build(input);
    witness(ss,star,Rows{{vertex(0)}},"indexed",2,1,Strategy::IndexedJoin,Strategy::IndexedJoin,1,0,true);
    Chain c(8);auto st=c.build();
    witness(st,c.q,c.expected(),"worker1",1,0,Strategy::SemiJoin,Strategy::SemiJoin,1,0,false);
    Temp temp;auto p=temp.root/"analyzed.tb";st.save(p);
    need(Store::analyze(p)==8,"real persisted analyze");
    auto analyzed=Store::open(p);
    auto plan=analyzed.explain(c.q);
    need(plan.estimated_join&&plan.estimated_join->first==0&&plan.estimated_join->second==1&&plan.estimated_join->rows==1,"real costed-pair precedence");
    witness(analyzed,c.q,c.expected(),"analyzed",2,0,Strategy::SemiJoin,Strategy::SemiJoin,1,0,false,true);
}
void contention(){
    const auto cap=triplebit::detail::query_worker_limit();
    need(cap>=4,"actual pool cap at least four required");
    std::cout<<"RSR_CAP "<<cap<<'\n';
    Chain c(3,4096);auto st=c.build();
    const auto selection=std::min<std::size_t>(8,cap);
    {triplebit::detail::QueryWorkers hold(cap);need(hold.size()==cap,"real full pool");
     witness(st,c.q,c.expected(),"full-contention",8,0,Strategy::ParallelJoin,Strategy::SemiJoin,selection,0,true);}
    witness(st,c.q,c.expected(),"released",8,0,Strategy::ParallelJoin,Strategy::ParallelJoin,selection,selection,false);
    {triplebit::detail::QueryWorkers hold(cap-2);need(hold.size()==cap-2,"real partial pool");
     witness(st,c.q,c.expected(),"partial-contention",8,0,Strategy::ParallelJoin,Strategy::ParallelJoin,selection,2,false);}
}
void controls(){
    Chain c(8);auto st=c.build();auto q=c.q;
    auto fallback=[&](const Query& x,Rows expected){reset();exact_bag(run(st,x,2),expected);not_reused();};
    q.distinct=true;fallback(q,c.expected());
    q=c.q;q.limit=1;fallback(q,c.expected());
    q=c.q;q.limit=0;fallback(q,{});
    q=c.q;q.offset=1;fallback(q,{});
    q=c.q;q.patterns[0].predicate={false,"<urn:upc:missing>"};fallback(q,{});
    q=c.q;
    reset();need(st.explain(q).strategy==Strategy::SemiJoin,"exact explain");not_reused();
    reset();Rows prof;st.profile(q,[&](const Store::Row& row){prof.emplace_back(row.begin(),row.end());});
    need(prof==c.expected(),"exact profile");not_reused();
    reset();prof.clear();st.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const Store::Row& row){prof.emplace_back(row.begin(),row.end());});
    need(prof==c.expected(),"exact forced profile");not_reused();
    q.form=Query::Form::Ask;reset();need(st.ask(q),"exact ASK");not_reused();
    const std::string body="?v0 <urn:upc:p:0> ?v1 . ?v1 <urn:upc:p:1> ?v2 . ?v2 <urn:upc:p:2> ?v3 . ?v3 <urn:upc:p:3> ?v4 . ?v4 <urn:upc:p:4> ?v5 . ?v5 <urn:upc:p:5> ?v6 . ?v6 <urn:upc:p:6> ?v7 . ?v7 <urn:upc:p:7> ?v8 . ";
    std::istringstream algebra("SELECT ?v8 WHERE { "+body+"FILTER (?v0 = <urn:upc:v:0:0>) }");
    fallback(triplebit::parse_query(algebra),{{vertex(8)}});
    std::istringstream ordered("SELECT ?v8 WHERE { "+body+"} ORDER BY ?v8");
    fallback(triplebit::parse_query(ordered),{{vertex(8)}});
    std::istringstream nested("SELECT ?v8 WHERE { { SELECT ?v8 WHERE { "+body+"} } }");
    fallback(triplebit::parse_query(nested),{{vertex(8)}});
    // Every bucket exists; v1 has disjoint incident endpoint domains.
    // This has a valid paid seed but reduction returns false before dispatch.
    std::string disjoint;
    triple(disjoint,vertex(0),predicate(0),vertex(99));
    for(std::size_t i=1;i<c.k;++i)triple(disjoint,vertex(i),predicate(i),vertex(i+1));
    std::istringstream di(disjoint);const auto empty_join=Store::build(di);
    reset();need(run(empty_join,c.q,2).empty(),"nonempty buckets disjoint shared domain");not_reused();
#ifdef TRIPLEBIT_TEST_ROOT_SEED_REUSE
    {auto t=triplebit::detail::root_seed_counts();
     need(t.seed_calls==1&&t.seed_estimates==8&&t.seed_pattern==0&&!t.root_started&&t.root_calls==0,"valid seed but reduction rejects");}
#endif
    std::string zero_data=c.data;triple(zero_data,vertex(0),predicate(0),"<urn:upc:no-bucket>");
    std::istringstream zi(zero_data);const auto known=Store::build(zi);
    for(std::size_t at:{0U,7U}){
        q=c.q;q.patterns[at].predicate={false,"<urn:upc:no-bucket>"};
        reset();need(run(known,q,2).empty(),"known zero predicate");not_reused();
#ifdef TRIPLEBIT_TEST_ROOT_SEED_REUSE
        auto t=triplebit::detail::root_seed_counts();
        need(t.seed_calls==1&&t.seed_estimates==at+1&&!t.root_started,"exact early-zero chooser");
#endif
    }
    q=c.q;
    std::stop_source stop;stop.request_stop();reset();bool cancelled=false;
    try{st.select_parallel(q,[](const Store::Row&){throw std::logic_error("post-cancel emission");},2,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    need(cancelled,"actual pre-cancel");not_reused();
    Chain dense(8,2,true);auto ds=dense.build();std::stop_source during;Rows prefix;
    const auto baseline=run(ds,dense.q);
    reset();cancelled=false;
    try{ds.select_parallel(dense.q,[&](const Store::Row& row){prefix.emplace_back(row.begin(),row.end());during.request_stop();},2,during.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    need(cancelled&&prefix==Rows{baseline.front()},"actual callback cancel ordered prefix");
#ifdef TRIPLEBIT_TEST_ROOT_SEED_REUSE
    {auto t=triplebit::detail::root_seed_counts();need(t.eligible==1&&t.reused==enabled&&t.root_started==1,"cancel reuse evidence");}
#endif
    reset();need(run(ds,dense.q,2)==baseline,"fresh after cancellation");
    std::string ins="INSERT DATA { ";for(std::size_t i=0;i<c.k;++i)triple(ins,vertex(i,1),predicate(i),vertex(i+1,1));ins+=" }";
    std::istringstream req(ins);const auto staged=triplebit::experimental::MemorySession::stage(st,req,{});
    Chain twice(8,2);
    witness(st,c.q,c.expected(),"old-pin",2,0,Strategy::SemiJoin,Strategy::SemiJoin,1,0,true);
    witness(staged.store,c.q,twice.expected(),"new-pin",2,0,Strategy::SemiJoin,Strategy::SemiJoin,1,0,true);
    Temp temp;auto path=temp.root/"graph.tb";st.save(path);
    {auto disk=Store::open_disk(path,1U<<20);reset();exact_bag(run(disk,c.q,2),c.expected());not_reused();}
    std::istringstream append(ins);Store::sparql_update(path,append,1U<<20);
    auto wal=Store::open_disk(path,1U<<20);reset();exact_bag(run(wal,c.q,2),twice.expected());not_reused();
    std::cout<<"RSR_CONTROLS_AND_PIN_PASS\n";
}
}
int main(){chains();contention();controls();}
