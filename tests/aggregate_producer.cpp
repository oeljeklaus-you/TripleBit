// Independent aggregate producer dispatch qualification; no latency assertion.
#include <triplebit.hpp>
#include "query/aggregate_producer_test.hpp"
#include "query/parallel/query_workers.hpp"
#include <algorithm>
#include <condition_variable>
#include <cstdint>
#include <optional>
#include <utility>
#include <filesystem>
#include <future>
#include <iostream>
#include <latch>
#include <mutex>
#include <random>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

using Store=triplebit::Store;
using Query=triplebit::Query;
using K=triplebit::detail::AggregateProducerKind;
using S=triplebit::detail::AggregateProducerStage;
using Rows=std::vector<std::vector<std::string>>;
using Event=std::pair<S,K>;
using Events=std::vector<Event>;
void require(bool b,const char* m){if(!b)throw std::runtime_error(m);}
Store build(const std::string& data){std::istringstream in(data);return Store::build(in);}
Query parse(const std::string& query){std::istringstream in(query);return triplebit::parse_query(in);}
std::string integer(std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
std::string id(const char* prefix,unsigned n){return std::string("<urn:")+prefix+std::to_string(n)+">";}
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
thread_local Events events;
thread_local std::stop_source* cancel=nullptr;
thread_local S cancel_stage=S::Selected;
struct Hook {
    decltype(triplebit::detail::aggregate_producer_test_hook) old;
    Hook():old(triplebit::detail::aggregate_producer_test_hook){
        events.clear();
        triplebit::detail::aggregate_producer_test_hook=[](S stage,K kind){
            events.emplace_back(stage,kind);
            if(cancel&&stage==cancel_stage)cancel->request_stop();
        };
    }
    ~Hook(){triplebit::detail::aggregate_producer_test_hook=old;cancel=nullptr;}
};
void require_events(const Events& expected){require(events==expected,"exact ordered producer selection/actual/fallback events");}
#endif
std::string label(K kind){
    switch(kind){
        case K::CountMetadata:return "eager-index-count";
        case K::CountChunks:return "count-id-scan";
        case K::FactorizedStar:return "factorized-star-count";
        case K::BoundedIdGroupAttempt:return "bounded-group-id-count";
        default:return {};
    }
}
void check_label(const triplebit::QueryPlan& plan,K kind){
    const auto wanted=label(kind);
    std::vector<std::string> found;
    for(const auto& op:plan.operators)
        if(op=="eager-index-count"||op=="count-id-scan"||op=="factorized-star-count"||op=="bounded-group-id-count")
            found.push_back(op);
    require(found==(wanted.empty()?std::vector<std::string>{}:std::vector<std::string>{wanted}),
        "existing explain producer label and order unchanged");
}
Events expected_events(K intended,K actual){
    Events expected{{S::Selected,intended}};
    if(intended==K::BoundedIdGroupAttempt){
        expected.emplace_back(S::Trial,intended);
        if(actual==K::Ordinary)expected.emplace_back(S::PreOutputFallback,intended);
    }
    expected.emplace_back(S::Actual,actual);return expected;
}
struct Receipt{
    unsigned cls;std::size_t rows;std::uint64_t input,scan_rows,count_batches;std::size_t groups,workers;
};
Receipt check(unsigned cls,const Store& store,const Query& q,const Rows& expected,K intended,K actual,
              std::size_t workers=1,std::optional<std::uint64_t> logical_rows={},std::optional<std::size_t> groups={}){
    const auto ev=expected_events(intended,actual);
    {
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
        Hook hook;
#endif
        const auto plan=store.explain(q,workers);check_label(plan,intended);
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
        require_events({{S::Selected,intended}});
#endif
    }
    Rows rows;
    triplebit::QueryProfile profile;
    {
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
        Hook hook;
#endif
        profile=store.profile(q,[&](const Store::Row& r){
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
            require_events(ev); // any ID-group fallback must be before first output
#endif
            rows.emplace_back(r.begin(),r.end());
        },workers);
        require(rows==expected,"profile exact ordered aggregate rows");
        check_label(profile.plan,intended);
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
        require_events(ev);
#endif
    }
    {
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
        Hook hook;
#endif
        rows.clear();store.select_parallel(q,[&](const Store::Row& r){
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
            require_events(ev);
#endif
            rows.emplace_back(r.begin(),r.end());
        },workers);
        require(rows==expected,"unprofiled exact ordered aggregate rows");
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
        require_events(ev);
#endif
    }
    if(logical_rows)require(profile.algebra.aggregate_input_rows==*logical_rows,"exact logical aggregate cardinality");
    if(groups)require(profile.algebra.aggregate_groups==*groups,"exact aggregate group count");
    if(actual==K::CountMetadata)require(profile.algebra.scans.rows==0&&profile.algebra.count_batches==0&&profile.workers==1,
            "metadata exact count without physical scan");
    if(actual==K::CountChunks)require(profile.algebra.scans.rows>0&&profile.algebra.count_batches>0,"actual count chunk scan");
    if(actual==K::BoundedIdGroup)require(profile.algebra.group_spill_runs==0,"bounded group trial completed");
    std::cout<<"producer "<<cls<<" intended "<<static_cast<unsigned>(intended)<<" actual "<<static_cast<unsigned>(actual)
       <<" rows "<<rows.size()<<" input "<<profile.algebra.aggregate_input_rows<<" groups "<<profile.algebra.aggregate_groups
       <<" scan_rows "<<profile.algebra.scans.rows<<" count_batches "<<profile.algebra.count_batches
       <<" workers "<<profile.workers
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
       <<" selected "<<std::count_if(events.begin(),events.end(),[](const auto& e){return e.first==S::Selected;})
       <<" trials "<<std::count_if(events.begin(),events.end(),[](const auto& e){return e.first==S::Trial;})
       <<" fallbacks "<<std::count_if(events.begin(),events.end(),[](const auto& e){return e.first==S::PreOutputFallback;})
       <<" actuals "<<std::count_if(events.begin(),events.end(),[](const auto& e){return e.first==S::Actual;})
#endif
       <<"\n";
    return {cls,rows.size(),profile.algebra.aggregate_input_rows,profile.algebra.scans.rows,profile.algebra.count_batches,
        profile.algebra.aggregate_groups,profile.workers};
}
struct Temp{
    std::filesystem::path p;
    Temp(){auto root=std::filesystem::temp_directory_path();std::random_device rd;
        for(unsigned i=0;i<16;++i){auto t=root/("triplebit-aggregate-producer-"+std::to_string(rd())+"-"+std::to_string(i));
            if(std::filesystem::create_directory(t)){p=std::move(t);return;}}
        throw std::runtime_error("scratch directory creation");}
    ~Temp(){std::error_code e;std::filesystem::remove_all(p,e);}
};
void cancelled(const Store& store,const Query& q,S stage){
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
    Hook hook;std::stop_source stop;cancel=&stop;cancel_stage=stage;
    bool stopped=false;std::size_t emitted=0;
    try{store.select_parallel(q,[&](const Store::Row&){++emitted;},1,stop.get_token());}
    catch(const std::runtime_error& e){stopped=std::string(e.what())=="query cancelled";}
    require(stopped&&emitted==0,"producer cancellation emits no partial rows");
    require(std::any_of(events.begin(),events.end(),[&](const auto& e){return e.first==stage;}),
        "cancellation reached actual producer boundary");
#else
    (void)store;(void)q;(void)stage;
#endif
}
void consumer_failure(const Store& store,const Query& q,K intended,K actual){
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
    Hook hook;
#endif
    unsigned callbacks=0;bool failed=false;
    try{store.select(q,[&](const Store::Row&){
        ++callbacks;
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
        require_events(expected_events(intended,actual));
#endif
        throw std::runtime_error("test consumer rejects first output");
    });}catch(const std::runtime_error& e){failed=std::string(e.what())=="test consumer rejects first output";}
    require(failed&&callbacks==1,"consumer error propagates without replay after emit");
#ifdef TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS
    require_events(expected_events(intended,actual));
#endif
}
void saturated(const Store& store,const Query& q){
    const auto capacity=triplebit::detail::query_worker_limit();
    if(capacity<=1){std::cout<<"saturation unavailable capacity "<<capacity<<"\n";return;}
    std::stop_source stop;triplebit::detail::QueryWorkers occupied(capacity);
    require(occupied.size()==capacity,"reserve all workers for deterministic saturation control");
    std::latch ready(occupied.size());std::condition_variable_any wake;std::mutex mutex;
    auto running=std::async(std::launch::async,[&]{
        occupied.run_all([&](std::size_t,std::stop_token token){
            ready.count_down();std::unique_lock lock(mutex);wake.wait(lock,token,[]{return false;});
        },stop.get_token());
    });
    ready.wait();
    try{
        auto r=check(12,store,q,{{integer(2048)}},K::CountChunks,K::CountChunks,8,2048,1);
        require(r.workers==1,"actual saturated worker fallback runs once locally");
    }catch(...){stop.request_stop();running.get();throw;}
    stop.request_stop();running.get();
}
int main(){
    try{
        const auto metadata=build("<urn:s0> <urn:p1> <urn:o> .\n<urn:s1> <urn:p1> <urn:o> .\n"
          "<urn:s0> <urn:p2> <urn:o> .\n<urn:s1> <urn:p2> <urn:o> .\n<urn:s2> <urn:p2> <urn:o> .\n"
          "<urn:s0> <urn:p3> <urn:o> .\n");
        const auto mq=parse("SELECT (COUNT(*) AS ?n) (COUNT(?absent) AS ?u) { ?s ?p ?o }");
        check(0,metadata,mq,{{integer(6),integer(0)}},K::CountMetadata,K::CountMetadata,1,6,1);
        check(1,metadata,parse("SELECT ?p (COUNT(*) AS ?n) { ?s ?p ?o } GROUP BY ?p HAVING (COUNT(*) > 0) ORDER BY DESC(?n) ?p LIMIT 1 OFFSET 1"),
              {{"<urn:p1>",integer(2)}},K::CountMetadata,K::CountMetadata,1,6,3);
        check(2,metadata,parse("SELECT (COUNT(*) AS ?n) { ?s <urn:missing> ?o }"),{{integer(0)}},K::CountMetadata,K::CountMetadata,1,0,1);
        check(3,metadata,parse("SELECT ?p (COUNT(*) AS ?n) { <urn:missing> ?p ?o } GROUP BY ?p"),
              {},K::CountMetadata,K::CountMetadata,1,0,0);
        check(4,metadata,parse("SELECT (COUNT(DISTINCT ?o) AS ?n) { ?s ?p ?o }"),{{integer(1)}},K::Ordinary,K::Ordinary,1,6,1);
        std::string edges;
        for(unsigned i=0;i<8192;++i){const auto s=id("s",i);edges+=s+" <urn:p> "+(i%4?"<urn:other>":s)+" .\n";}
        const auto chunks=build(edges);const auto cq=parse("SELECT (COUNT(*) AS ?n) { ?x <urn:p> ?x }");
        auto c=check(5,chunks,cq,{{integer(2048)}},K::CountChunks,K::CountChunks,4,2048,1);
        require(c.scan_rows==8192&&c.count_batches==128,"exact physical count chunk rows and batch work");
        std::string star_data;
        for(unsigned h=0;h<128;++h){
            for(unsigned i=0;i<2;++i)star_data+=id("h",h)+" <urn:p> "+id("pa",i)+" .\n";
            for(unsigned i=0;i<3;++i)star_data+=id("h",h)+" <urn:q> "+id("qb",i)+" .\n";
        }
        const auto star=build(star_data);const auto sq=parse("SELECT (COUNT(*) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }");
        check(6,star,sq,{{integer(768)}},K::FactorizedStar,K::FactorizedStar,1,768,1);
        check(7,star,parse("SELECT (COUNT(*) AS ?n) { ?h <urn:p> ?a . ?h <urn:p> ?b }"),{{integer(512)}},K::Ordinary,K::Ordinary,1,512,1);
        check(8,star,parse("SELECT (COUNT(DISTINCT ?a) AS ?n) { ?h <urn:p> ?a . ?h <urn:q> ?b }"),
              {{integer(2)}},K::Ordinary,K::Ordinary,1,768,1);
        Temp tmp;auto path=tmp.p/"group.tb";std::string many;std::vector<std::string> subjects;
        for(unsigned i=0;i<9000;++i){auto s=id("g",10000+i);many+=s+" <urn:p> <urn:o> .\n";if(i)subjects.push_back(s);}
        build(many).save(path);
        std::istringstream del("<urn:g10000> <urn:p> <urn:o> .\n"),add("<urn:g19000> <urn:p> <urn:o> .\n");
        require(Store::edit_snapshot(path,del,Store::Edit::Delete,64*1024*1024)==1,"actual WAL delete");
        require(Store::edit_snapshot(path,add,Store::Edit::Insert,64*1024*1024)==1,"actual WAL insert");
        subjects.push_back("<urn:g9000>");std::sort(subjects.begin(),subjects.end());
        const auto disk=Store::open_disk(path,1024*1024);
        const auto gq=parse("SELECT ?o (COUNT(*) AS ?n) { ?s <urn:p> ?o } GROUP BY ?o");
        check(9,disk,gq,{{"<urn:o>",integer(9000)}},K::BoundedIdGroupAttempt,K::BoundedIdGroup,1,9000,1);
        const auto fallback=parse("SELECT ?s (COUNT(*) AS ?n) { ?s <urn:p> ?o } GROUP BY ?s ORDER BY ?s LIMIT 7 OFFSET 1");
        Rows expected;for(unsigned i=1;i<=7;++i)expected.push_back({subjects[i],integer(1)});
        check(10,disk,fallback,expected,K::BoundedIdGroupAttempt,K::Ordinary,1,9000,9000);
        check(11,disk,parse("SELECT ?s (COUNT(*) AS ?n) { ?s <urn:missing> ?o } GROUP BY ?s"),
              {},K::BoundedIdGroupAttempt,K::BoundedIdGroup,1,0,0);
        saturated(chunks,cq);
        cancelled(metadata,mq,S::Actual);
        cancelled(chunks,cq,S::Actual);
        cancelled(star,sq,S::Actual);
        cancelled(disk,gq,S::Trial);
        cancelled(disk,fallback,S::PreOutputFallback);
        consumer_failure(metadata,mq,K::CountMetadata,K::CountMetadata);
        consumer_failure(disk,gq,K::BoundedIdGroupAttempt,K::BoundedIdGroup);
        consumer_failure(disk,fallback,K::BoundedIdGroupAttempt,K::Ordinary);
        // A named graph is scoped independently; no cross-graph producer reuse.
        triplebit::Dataset dataset(metadata);dataset.add_graph("<urn:g>",star);
        const auto scoped=parse("SELECT (COUNT(*) AS ?n) { GRAPH <urn:g> { ?h <urn:p> ?a . ?h <urn:q> ?b } }");
        Rows named;dataset.select(scoped,[&](const Store::Row& r){named.emplace_back(r.begin(),r.end());});
        require(named==Rows{{integer(768)}},"named scope exact count");
        std::cout<<"aggregate producer exact qualification passed (no latency assertion)\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
