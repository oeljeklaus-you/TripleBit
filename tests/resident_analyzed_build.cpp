// Public analyzed eager build regression. The durable sidecar is an independent
// ordinary-correctness reference only; this test is not a benchmark.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "storage/recovery_test.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace {
using triplebit::Store;
using triplebit::Query;
using triplebit::QueryPlan;
using triplebit::detail::RecoveryStage;
using Triple = std::array<std::string,3>;
using Rows = std::vector<std::vector<std::string>>;
using triplebit::experimental::MemorySession;

void need(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
std::string iri(const std::string& term) { return "<urn:ra:" + term + ">"; }
std::string num(const char* prefix, unsigned n) { return iri(std::string(prefix) + std::to_string(n)); }
Query query(const std::string& text) {
    std::istringstream input(text);
    return triplebit::parse_query(input);
}
struct Fixture {
    std::string text;
    std::set<Triple> triples;
    void add(const std::string& s,const std::string& p,const std::string& o) {
        text += s + " " + p + " " + o + " .\n";
        triples.insert({s,p,o});
    }
};
Store plain(const Fixture& f) { std::istringstream input(f.text); return Store::build(input); }
Store analyzed(const Fixture& f, std::size_t cap, std::stop_token stop = {}) {
    std::istringstream input(f.text);
    return Store::build_analyzed(input,cap,stop);
}
Rows select(const Store& store,const Query& q,bool sorted=true) {
    Rows result;
    store.select(q,[&](const Store::Row& row){result.emplace_back(row.begin(),row.end());});
    if (sorted) std::sort(result.begin(),result.end());
    return result;
}
Rows all_expected(const Fixture& f) {
    Rows rows;
    for (const auto& t:f.triples) rows.emplace_back(t.begin(),t.end());
    return rows;
}
void all(const Store& store,const Fixture& f) {
    need(store.size()==f.triples.size(),"RDF set cardinality");
    need(select(store,query("SELECT ?s ?p ?o WHERE {?s ?p ?o}"))==all_expected(f),
         "exact public RDF bag");
}
struct Scratch {
    std::filesystem::path root=std::filesystem::temp_directory_path() /
        ("triplebit-resident-analyzed-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    Scratch(){need(std::filesystem::create_directory(root),"fresh ordinary correctness scratch");}
    ~Scratch(){std::error_code error;std::filesystem::remove_all(root,error);}
    Store reference(const Fixture& f,const std::string& name,std::size_t predicates) const {
        const auto path=root/(name+".tb");
        plain(f).save(path);
        need(Store::analyze(path)==predicates,"genuine sidecar analyze");
        return Store::open(path);
    }
};
using Frequencies=std::map<std::string,triplebit::Id>;
triplebit::Id peak(const Frequencies& f) {
    triplebit::Id value=0;
    for(const auto& [term,count]:f) { (void)term; value=std::max(value,count); }
    return value;
}
void check_endpoint(const std::optional<QueryPlan::PatternPlan::EndpointStats>& got,const Frequencies& f) {
    need(got.has_value() && got->distinct==f.size() && got->peak==peak(f),"independent endpoint statistics");
}
bool endpoint_equal(const std::optional<QueryPlan::PatternPlan::EndpointStats>& a,
                    const std::optional<QueryPlan::PatternPlan::EndpointStats>& b) {
    return a.has_value()==b.has_value() && (!a || (a->distinct==b->distinct && a->peak==b->peak));
}
void plan_equal(const QueryPlan& a,const QueryPlan& b) {
    need(a.strategy==b.strategy && a.workers==b.workers && a.first_pattern==b.first_pattern &&
         a.operators==b.operators && a.patterns.size()==b.patterns.size() &&
         a.estimated_join.has_value()==b.estimated_join.has_value(),"analyzed plan identity");
    if(a.estimated_join) {
        const auto& x=*a.estimated_join;const auto& y=*b.estimated_join;
        need(x.first==y.first && x.second==y.second && x.rows==y.rows,"exact estimated pair/cost parity");
    }
    for(std::size_t i=0;i<a.patterns.size();++i) {
        const auto& x=a.patterns[i];const auto& y=b.patterns[i];
        need(x.estimated_rows==y.estimated_rows && x.so_chunks==y.so_chunks &&
             x.os_chunks==y.os_chunks && endpoint_equal(x.subjects,y.subjects) &&
             endpoint_equal(x.objects,y.objects),"exact per-pattern stats parity");
    }
}
std::size_t collected_blocks=0;
std::stop_source* cancel_collect=nullptr;
void observe(RecoveryStage stage) {
    if(stage!=RecoveryStage::DatasetStatisticsCollectBlock) return;
    ++collected_blocks;
    if(cancel_collect && collected_blocks==2) cancel_collect->request_stop();
}
struct CollectScope {
    decltype(triplebit::detail::recovery_test_hook) previous=triplebit::detail::recovery_test_hook;
    explicit CollectScope(std::stop_source* stop=nullptr) {
        collected_blocks=0;cancel_collect=stop;triplebit::detail::recovery_test_hook=observe;
    }
    ~CollectScope(){triplebit::detail::recovery_test_hook=previous;cancel_collect=nullptr;}
};
void predicate_checks(const Fixture& f,const Store& old,const Store& fresh,const Store& disk_reference) {
    std::map<std::string,std::set<std::pair<std::string,std::string>>> buckets;
    for(const auto& t:f.triples)buckets[t[1]].emplace(t[0],t[2]);
    for(const auto& [p,rows]:buckets) {
        Frequencies subjects,objects;Rows want;
        for(const auto& [s,o]:rows){++subjects[s];++objects[o];want.push_back({s,o});}
        std::sort(want.begin(),want.end());
        const auto q=query("SELECT ?s ?o WHERE {?s "+p+" ?o}");
        const auto without=old.explain(q), with=fresh.explain(q), sidecar=disk_reference.explain(q);
        need(without.patterns.size()==1 && !without.patterns[0].subjects && !without.patterns[0].objects,
             "ordinary build remains unanalyzed");
        need(with.patterns.size()==1 && with.patterns[0].estimated_rows==rows.size(),"exact predicate rows");
        check_endpoint(with.patterns[0].subjects,subjects);check_endpoint(with.patterns[0].objects,objects);
        plan_equal(with,sidecar);
        need(select(old,q)==want && select(fresh,q)==want && select(disk_reference,q)==want,
             "public per-predicate exact bag");
        Rows got;
        auto emit=[&](const Store::Row& row){got.emplace_back(row.begin(),row.end());};
        auto prof=fresh.profile(q,emit);
        std::sort(got.begin(),got.end());
        need(got==want && prof.output_rows==want.size(),"exact profiled public bag");
        plan_equal(prof.plan,with);
        got.clear();
        const auto runtime=fresh.profile_runtime(q,emit);
        std::sort(got.begin(),got.end());
        need(got==want && runtime.output_rows==want.size() &&
             runtime.actual_strategy==prof.actual_strategy && runtime.workers==prof.workers,
             "exact runtime bag and route without assuming explanatory plan");
    }
}
Fixture big_fixture() {
    Fixture f;
    // Two equal modal endpoints in each orientation, spanning 1024-row blocks.
    // z is interned before lexically smaller a, so the tie must not use lexical order.
    for(const auto& s:{iri("z"),iri("a")})for(unsigned i=0;i<1300;++i)f.add(s,iri("p"),num("o",i));
    for(const auto& o:{iri("z"),iri("a")})for(unsigned i=0;i<1300;++i)f.add(num("s",i),iri("q"),o);
    f.add(iri("z"),iri("r"),iri("last"));f.add(iri("a"),iri("r"),iri("last"));
    f.add(iri("z"),iri("p"),num("o",0));f.add(num("s",0),iri("q"),iri("z"));
    return f;
}
void big_and_cap(const Scratch& scratch) {
    const auto f=big_fixture();
    const Store old=[&]{CollectScope c;auto st=plain(f);need(collected_blocks==0,"no collector on default path");return st;}();
    const Store fresh=[&]{CollectScope c;auto st=analyzed(f,3);
        need(collected_blocks==14,"exact complete directions across blocks");return st;}();
    const Store reference=scratch.reference(f,"big",3);
    all(old,f);all(fresh,f);all(reference,f);predicate_checks(f,old,fresh,reference);
    bool cap=false;
    {CollectScope c;try{(void)analyzed(f,2);}catch(const std::length_error&){cap=true;}
     need(cap && collected_blocks==0,"cap failure before collector");}
    bool invalid=false;
    {std::istringstream input(f.text);try{(void)Store::build_analyzed(input,0);}
     catch(const std::invalid_argument&){invalid=true;}
     need(invalid && input.peek()=='<',"invalid cap before consuming stream");}
    std::stop_source before;before.request_stop();
    bool stopped=false;
    {CollectScope c;std::istringstream input(f.text);try{(void)Store::build_analyzed(input,3,before.get_token());}
     catch(const std::runtime_error& e){stopped=std::string_view(e.what())=="query cancelled";}
     need(stopped && collected_blocks==0 && input.peek()=='<',"pre-cancel before input consumption");}
    std::stop_source during;stopped=false;
    {CollectScope c(&during);try{(void)analyzed(f,3,during.get_token());}
     catch(const std::runtime_error& e){stopped=std::string_view(e.what())=="query cancelled";}
     need(stopped && collected_blocks==2,"deterministic collector cancellation before publication");}
    all(fresh,f);predicate_checks(f,old,fresh,reference);
    std::cout<<"RESIDENT_ANALYZED cross-block/cap/cancellation PASS\n";
}
Fixture tie_fixture() {
    Fixture f;
    auto edge=[&](const std::string& hub,const std::string& leaf,bool p) {
        f.add(iri(hub),iri(p?"tp":"tq"),iri(leaf));
        f.add(iri(leaf),iri(p?"rp":"rq"),iri(hub));
    };
    edge("z","l0",true);edge("z","l1",true);edge("a","l2",true);edge("a","l3",true);
    edge("b","r0",false);edge("b","r1",false);edge("b","r2",false);
    edge("a","r3",false);edge("c","r4",false);
    return f;
}
void tie_and_updates(const Scratch& scratch) {
    auto f=tie_fixture();
    const auto old=plain(f),fresh=analyzed(f,4),reference=scratch.reference(f,"tie",4);
    predicate_checks(f,old,fresh,reference);
    // tp/rp mode must be earlier-interned z (degree2 tie with a); tq/rq
    // mode is b (degree3). Neither modal key appears in the opposite
    // predicate, so residual estimate is exactly 2. If mode a is selected
    // incorrectly, estimate becomes 4 although the exact bag is unchanged.
    const Rows want{{iri("l2"),iri("r3")},{iri("l3"),iri("r3")}};
    for(bool po:{false,true})for(bool qo:{false,true}) {
        const std::string left=po?"?l "+iri("rp")+" ?h":"?h "+iri("tp")+" ?l";
        const std::string right=qo?"?r "+iri("rq")+" ?h":"?h "+iri("tq")+" ?r";
        for(bool reverse:{false,true}) {
            const auto text="SELECT ?l ?r WHERE {"+(reverse?right+" . "+left:left+" . "+right)+"}";
            const auto q=query(text);
            const auto a=fresh.explain(q),b=reference.explain(q);
            need(a.estimated_join && a.estimated_join->rows==2,"internal-ID mode tie through public exact estimate");
            plan_equal(a,b);need(!old.explain(q).estimated_join,"ordinary no-stat planner unchanged");
            need(select(fresh,q)==want && select(reference,q)==want && select(old,q)==want,"join bag all arms");
            need(select(fresh,query(text+" ORDER BY ?l ?r"),false)==want,"exact ORDER");
            const auto distinct=query("SELECT DISTINCT ?l ?r WHERE {"+left+" . "+right+"}");
            need(select(fresh,distinct)==want,"exact DISTINCT");
            need(fresh.ask(query("ASK WHERE {"+left+" . "+right+"}")),"exact ASK");
        }
    }
    std::istringstream same("INSERT DATA { <urn:ra:z> <urn:ra:tp> <urn:ra:l0> . }");
    const auto noop=MemorySession::stage(fresh,same,{});
    need(!noop.changes.inserted && !noop.changes.deleted,"no-op update exact");
    const auto pquery=query("SELECT ?s ?o WHERE {?s <urn:ra:tp> ?o}");
    plan_equal(noop.store.explain(pquery),fresh.explain(pquery));
    all(noop.store,f);
    const Store old_pin=fresh;
    std::istringstream edit("INSERT DATA { <urn:ra:z> <urn:ra:tp> <urn:ra:new> . }");
    const auto changed=MemorySession::stage(fresh,edit,{});
    need(changed.changes.inserted==1 && changed.changes.deleted==0,"changed update exact");
    const auto updated=changed.store.explain(pquery);
    need(updated.patterns.size()==1 && !updated.patterns[0].subjects && !updated.patterns[0].objects,
         "changed generation clears derived stats");
    all(old_pin,f);all(fresh,f);plan_equal(old_pin.explain(pquery),reference.explain(pquery));
    f.add(iri("z"),iri("tp"),iri("new"));all(changed.store,f);
    std::cout<<"RESIDENT_ANALYZED mode-tie/orientations/old-pin/update PASS\n";
}
void empty_graph() {
    Fixture f;
    CollectScope c;
    const auto st=analyzed(f,1);
    need(collected_blocks==0,"empty graph has zero stats records");
    all(st,f);
    need(!st.explain(query("SELECT ?s ?o WHERE {?s <urn:ra:p> ?o}")).estimated_join,
         "empty graph no fake estimates");
    std::cout<<"RESIDENT_ANALYZED empty PASS\n";
}
} // namespace

int main() {
    try { Scratch scratch;empty_graph();big_and_cap(scratch);tie_and_updates(scratch);
          std::cout<<"RESIDENT_ANALYZED_BUILD PASS\n";return 0; }
    catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 1; }
}

