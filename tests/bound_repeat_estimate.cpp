// BRE isolated logical correctness only. No clocks, benchmark or product mutation.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#if defined(TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE) && defined(TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE)
#include "query/bound_repeat_estimate_test.hpp"
#define BRE_DIAG 1
#endif
#include <algorithm>
#include <array>
#include <cstdlib>
#include <cstdint>
#include <optional>
#include <utility>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace {
using triplebit::Store;
using triplebit::Dataset;
using triplebit::Query;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
using Edge=std::pair<std::size_t,std::size_t>;
using TripleText=std::array<std::string,3>;
std::string current_case="startup";
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(current_case+": "+why);}
std::string vertex(std::size_t slot,std::size_t lane=0){return "<urn:bre:v:"+std::to_string(slot)+":"+std::to_string(lane)+">";}
std::string pred(std::size_t i){return "<urn:bre:p:"+std::to_string(i)+">";}
std::string var(std::size_t i){return "v"+std::to_string(i);}
Query parse(const std::string& s){std::istringstream is(s);return triplebit::parse_query(is);}
struct Fixture {
    std::vector<Edge> edges;
    std::vector<TripleText> triples;
    std::string body;
    Query q;
    std::size_t slots=0;
    explicit Fixture(std::vector<Edge> e,std::vector<std::size_t> predicates={}):edges(std::move(e)){
        if(predicates.empty())for(std::size_t i=0;i<edges.size();++i)predicates.push_back(i);
        need(predicates.size()==edges.size(),"predicate inventory");
        for(std::size_t i=0;i<edges.size();++i){
            auto [a,b]=edges[i];slots=std::max({slots,a+1,b+1});
            body+="?"+var(a)+" "+pred(predicates[i])+" ?"+var(b)+" . ";
        }
        std::string text="SELECT ";for(std::size_t i=0;i<slots;++i)text+="?"+var(i)+" ";
        q=parse(text+"WHERE { "+body+" }");
    }
    void add(std::string s,std::string p,std::string o){triples.push_back({std::move(s),std::move(p),std::move(o)});}
    void aligned(std::size_t edge,std::size_t n){
        for(std::size_t i=0;i<n;++i)add(vertex(edges[edge].first,i),q.patterns[edge].predicate.text,vertex(edges[edge].second,i));
    }
    void complete(std::size_t width){
        for(std::size_t e=0;e<edges.size();++e)for(std::size_t a=0;a<width;++a)for(std::size_t b=0;b<width;++b)
            add(vertex(edges[e].first,a),q.patterns[e].predicate.text,vertex(edges[e].second,b));
    }
    std::string data()const{std::string text;for(const auto& t:triples)text+=t[0]+" "+t[1]+" "+t[2]+" .\n";return text;}
    Store build()const{std::istringstream in(data());return Store::build(in);}
    Rows assignments(std::size_t n,std::size_t zero_from=std::size_t(-1))const{
        Rows rows;for(std::size_t lane=0;lane<n;++lane){
            std::vector<std::string> row;for(const auto& name:q.projection){
                auto s=std::stoull(name.substr(1));row.push_back(vertex(s,s>=zero_from?0:lane));
            }rows.push_back(std::move(row));
        }return rows;
    }
    // Independent tiny-graph natural BGP enumerate unique RDF triples.
    // Never used for broad controls with thousands of rows.
    Rows oracle(const Query& query)const{
        auto graph=triples;std::sort(graph.begin(),graph.end());graph.erase(std::unique(graph.begin(),graph.end()),graph.end());
        Rows rows;std::map<std::string,std::string> bindings;
        std::function<void(std::size_t)> go=[&](std::size_t depth){
            if(depth==query.patterns.size()){
                std::vector<std::string> row;for(const auto& name:query.projection)row.push_back(bindings.at(name));
                rows.push_back(std::move(row));return;
            }
            const auto& p=query.patterns[depth];const std::array terms{&p.subject,&p.predicate,&p.object};
            for(const auto& t:graph){
                std::vector<std::string> introduced;bool ok=true;
                for(std::size_t j=0;j<3;++j){
                    const auto& term=*terms[j];
                    if(!term.variable){if(term.text!=t[j]){ok=false;break;} continue;}
                    auto [it,inserted]=bindings.try_emplace(term.text,t[j]);
                    if(inserted)introduced.push_back(term.text);
                    else if(it->second!=t[j]){ok=false;break;}
                }
                if(ok)go(depth+1);
                for(const auto& name:introduced)bindings.erase(name);
            }
        };go(0);return rows;
    }
};
std::vector<Edge> tree(std::size_t k){std::vector<Edge> e;for(std::size_t i=1;i<=k;++i)e.emplace_back((i-1)/2,i);return e;}
std::vector<Edge> chain(std::size_t k){std::vector<Edge> e;for(std::size_t i=0;i<k;++i)e.emplace_back(i,i+1);return e;}
const std::vector<Edge> branch4{{0,1},{0,2},{0,3},{2,4}};
const std::vector<Edge> branch5{{0,1},{0,2},{0,3},{0,4},{1,5}};
Rows run(const Store& st,const Query& q,std::size_t workers=1){
    Rows r;st.select_parallel(q,[&](const auto& row){r.emplace_back(row.begin(),row.end());},workers);return r;
}
Rows run(const Dataset& ds,const Query& q){
    Rows r;ds.select(q,[&](const auto& row){r.emplace_back(row.begin(),row.end());},1);return r;
}
Rows sorted(Rows r){std::sort(r.begin(),r.end());return r;}
void exact_bag(const Rows& r,const Rows& expected){need(sorted(r)==sorted(expected),"exact independently expected lexical bag");}
std::uint64_t digest(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;auto put=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){for(const auto& col:row){for(unsigned char c:col)put(c);put(0);}put(255);}return h;
}
struct Temp{
    std::filesystem::path root;
    explicit Temp(const std::filesystem::path& path):root(path){need(std::filesystem::create_directory(root),"unique owned temp");}
    ~Temp(){std::error_code ec;std::filesystem::remove_all(root,ec);}
};
enum class Route { Bypass, Selected, Nonbranch, PartialScan, PartialProbe, PartialBoth, Empty, EmptyAfterProbe };
void reset(){
#ifdef BRE_DIAG
    triplebit::detail::bre_reset();
#endif
}
void route(Route want,bool hit=false,int legacy=-1){
#ifdef BRE_DIAG
    const auto t=triplebit::detail::bre_counts();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if(want!=Route::Bypass){want=Route::Bypass;legacy=1;}
    hit=false;
#endif
    const bool selected=want==Route::Selected,empty=want==Route::Empty||want==Route::EmptyAfterProbe,nonbranch=want==Route::Nonbranch;
    const bool scan=want==Route::PartialScan||want==Route::PartialBoth;
    const bool probe=want==Route::PartialProbe||want==Route::PartialBoth||want==Route::EmptyAfterProbe;
    const bool partial=(scan||probe)&&!empty, fallback=partial||nonbranch;
    const auto require=[&](bool ok,const char* why){
        if(!ok){
            std::cerr<<"BRE_FAILURE "<<current_case<<" expected-route "<<unsigned(want)
                     <<" expected-legacy "<<legacy<<" actual";
            for(auto v:{t.reductions,t.empty,t.selected,t.fallback,t.partial,t.nonbranch,
                        t.scan_budget_skips,t.probe_budget_skips,t.legacy_reductions,t.candidates,
                        t.unbound,t.hits,t.misses,t.zero_hits,t.oracle_choices})std::cerr<<' '<<v;
            std::cerr<<' '<<why<<std::endl;
        }
        need(ok,why);
    };
    require(t.reductions==unsigned(want!=Route::Bypass)&&t.selected==unsigned(selected)&&
        t.empty==unsigned(empty)&&t.fallback==unsigned(fallback)&&t.partial==unsigned(partial)&&
        t.nonbranch==unsigned(nonbranch),"exact BRE physical disposition");
    require(t.scan_budget_skips==unsigned(scan)&&t.probe_budget_skips==unsigned(probe),"actual reducer skip reasons");
    if(want!=Route::Bypass)require(t.legacy_reductions==0,"no duplicate reduction");
    else if(legacy>=0)require(t.legacy_reductions==unsigned(legacy),"exact legacy reduction count");
    require(t.candidates==t.hits+t.misses+t.unbound,"exact candidate count partition");
    if(selected){
        require(t.candidates>0&&t.oracle_choices>0,"actual BRE chooser checked");
        if(hit)require(t.hits>0&&t.misses>0&&t.unbound>0,"actual bound reuse witness");
    }else require(t.candidates==0&&t.hits==0&&t.misses==0&&t.unbound==0&&t.oracle_choices==0&&t.zero_hits==0,"no cache on fallback");
#else
    (void)want;(void)hit;(void)legacy;
#endif
}
struct Receipt {
    std::ofstream out;
    std::set<std::string> labels;
    std::uint64_t bytes=0;
    explicit Receipt(const std::filesystem::path& path):out(path,std::ios::binary|std::ios::out|std::ios::trunc){
        need(bool(out),"raw receipt opened");out.write("BRE1",4);bytes=4;
    }
    void integer(std::uint32_t v){
        for(unsigned i=0;i<4;++i)out.put(static_cast<char>((v>>(8*i))&255));bytes+=4;
    }
    void string(const std::string& s){need(s.size()<=256,"bounded receipt string");integer(static_cast<std::uint32_t>(s.size()));out.write(s.data(),static_cast<std::streamsize>(s.size()));bytes+=s.size();}
    void add(const std::string& label,const Rows& rows){
        need(labels.insert(label).second&&rows.size()<=8192,"bounded unique receipt case");
        string(label);integer(static_cast<std::uint32_t>(rows.size()));
        for(const auto& row:rows){need(row.size()<=64,"bounded row");integer(static_cast<std::uint32_t>(row.size()));for(const auto& col:row)string(col);}
        out.flush();need(bytes<=16U*1024*1024&&bool(out),"bounded flushed actual raw receipt");
        std::cout<<"BRE "<<label<<' '<<rows.size()<<' '<<digest(rows)<<' '<<digest(sorted(rows));
#ifdef BRE_DIAG
        const auto t=triplebit::detail::bre_counts();
        for(auto v:{t.reductions,t.empty,t.selected,t.fallback,t.partial,t.nonbranch,t.scan_budget_skips,t.probe_budget_skips,t.legacy_reductions,t.candidates,t.unbound,t.hits,t.misses,t.zero_hits,t.oracle_choices})std::cout<<' '<<v;
#endif
        std::cout<<std::endl;
    }
    void finish(){integer(0);out.flush();need(bool(out),"receipt complete");std::cout<<"BRE_END "<<labels.size()<<' '<<bytes<<'\n';}
};
void check(const std::string& label,const Store& st,const Query& q,const Rows& expected,
           Receipt& receipt,Route want,bool hit=false,std::size_t workers=1,
           std::optional<Strategy> strategy=std::nullopt,int legacy=-1,bool ordered=true){
    current_case=label;
    if(strategy){
        current_case=label+"/explain";
        reset();const auto plan=st.explain(q,workers);
        need(plan.strategy==*strategy,"exact natural plan");route(Route::Bypass);
        if(workers==1)need(plan.workers==(*strategy==Strategy::Empty?0U:1U),"exact serial explain");
    }
    Rows reference;
    if(ordered){
        current_case=label+"/legacy-profile";
        reset();const auto profile=st.profile(q,[&](const auto& row){reference.emplace_back(row.begin(),row.end());},workers);
        route(Route::Bypass);
        if(strategy)need(profile.actual_strategy==*strategy,"exact legacy profile strategy");
        exact_bag(reference,expected);
    }
    current_case=label+"/direct";
    reset();auto actual=run(st,q,workers);exact_bag(actual,expected);
    route(want,hit,legacy);
    if(ordered)need(actual==reference,"exact ordered actual vs original profile operator");
    receipt.add(label,ordered?actual:sorted(actual));
}
void core(Receipt& r){
    for(auto k:{4U,6U,8U}){
        Fixture f(tree(k));f.complete(2);auto st=f.build();
        check("tree"+std::to_string(k),st,f.q,f.oracle(f.q),r,Route::Selected,true,1,Strategy::SemiJoin);
        Fixture c(chain(k));c.complete(2);auto cs=c.build();
        check("chain"+std::to_string(k),cs,c.q,c.oracle(c.q),r,Route::Nonbranch,false,1,Strategy::SemiJoin);
    }
    Fixture f(branch4);f.complete(2);auto st=f.build();
    auto q=f.q;q.projection={var(4),var(0),var(0)};
    check("duplicate-projection",st,q,f.oracle(q),r,Route::Selected,true,1,Strategy::SemiJoin);
    q=f.q;q.projection.clear();
    check("empty-projection",st,q,f.oracle(q),r,Route::Selected,true,1,Strategy::SemiJoin);
    auto e=branch4;std::reverse(e.begin(),e.end());for(auto& [a,b]:e)std::swap(a,b);
    Fixture rev(e);rev.complete(2);auto rs=rev.build();
    check("reverse-role-order",rs,rev.q,rev.oracle(rev.q),r,Route::Selected,false,1,Strategy::SemiJoin);
    Fixture repeated(branch4,{0,0,2,3});repeated.complete(2);auto rep=repeated.build();
    check("repeated-predicate",rep,repeated.q,repeated.oracle(repeated.q),r,Route::Selected,false,1,Strategy::SemiJoin);
    Fixture cycle({{0,1},{0,2},{0,3},{1,2}});
    for(std::size_t i=0;i<3;++i)cycle.aligned(i,2);
    cycle.add(vertex(1,0),pred(3),vertex(2,1));cycle.add(vertex(1,1),pred(3),vertex(2,0));
    auto cy=cycle.build();check("cycle-no-solution",cy,cycle.q,cycle.oracle(cycle.q),r,Route::Selected,false,1,Strategy::SemiJoin);
    cycle.add(vertex(1,0),pred(3),vertex(2,0));auto mixed=cycle.build();
    check("cycle-mixed",mixed,cycle.q,cycle.oracle(cycle.q),r,Route::Selected,false,1,Strategy::SemiJoin);
    for(auto k:{3U,4U,32U,33U}){
        Fixture small(tree(k));for(std::size_t i=0;i<k;++i)small.aligned(i,1);auto s=small.build();
        auto want=k==4||k==32?Route::Selected:Route::Bypass;
        check("singleton"+std::to_string(k),s,small.q,small.assignments(1),r,want,false,1,Strategy::SemiJoin,want==Route::Bypass?1:-1);
    }
}
void budgets(Receipt& r){
    Fixture full(branch5);for(std::size_t i=0;i<5;++i)full.aligned(i,2048);auto fs=full.build();
    check("exact-budget-end",fs,full.q,full.assignments(2048),r,Route::Selected,false,1,Strategy::SemiJoin);
    Fixture scan(branch4);scan.aligned(0,1);scan.aligned(1,4097);scan.aligned(2,1);scan.aligned(3,4097);auto ss=scan.build();
    check("scan-only-partial",ss,scan.q,scan.assignments(1),r,Route::PartialScan,false,1,Strategy::SemiJoin);
    Fixture probe({{0,1},{0,2},{0,3},{0,4},{5,6}});for(std::size_t i=0;i<4;++i)probe.aligned(i,3000);probe.aligned(4,1);auto ps=probe.build();
    check("probe-only-partial",ps,probe.q,probe.assignments(3000,5),r,Route::PartialProbe,false,1,Strategy::SemiJoin);
    Fixture both(branch5);for(std::size_t i=0;i<5;++i)both.aligned(i,4096);auto bs=both.build();
    check("both-partial",bs,both.q,both.assignments(4096),r,Route::PartialBoth,false,1,Strategy::SemiJoin);
    Fixture zero(branch4);for(std::size_t i=0;i<4;++i)zero.aligned(i,1);
    zero.add(vertex(0),pred(0),"<urn:bre:known-no-bucket>");auto zs=zero.build();
    auto q=zero.q;q.patterns[0].predicate={false,"<urn:bre:known-no-bucket>"};
    check("known-zero",zs,q,{},r,Route::Empty,false,1,Strategy::SemiJoin);
    q=zero.q;q.patterns[0].predicate={false,"<urn:bre:unknown>"};
    check("missing",zs,q,{},r,Route::Bypass,false,1,Strategy::Empty,0);
    Fixture disjoint(branch4);for(std::size_t i=0;i<4;++i)disjoint.aligned(i,1);
    disjoint.triples[1][0]=vertex(0,1);auto ds=disjoint.build();
    check("domain-empty",ds,disjoint.q,{},r,Route::Empty,false,1,Strategy::SemiJoin);
    // Probe cap first, then an actual later empty seed domain: root has 18
    // incidents, 512 candidates; 16 adjacent probes exhaust8192. Last root
    // edge is skipped. Its leaf is shared with another 512-row predicate;
    // the later seed sees the already-proven root domain and is empty.
    std::vector<Edge> late_edges;for(std::size_t i=1;i<=18;++i)late_edges.emplace_back(0,i);
    late_edges.emplace_back(18,19);Fixture late(late_edges);
    for(std::size_t i=0;i<17;++i)late.aligned(i,512);
    for(std::size_t j=0;j<512;++j)late.add(vertex(0,512+j),pred(17),vertex(18,j));
    late.aligned(18,512);auto ls=late.build();
    check("empty-after-probe",ls,late.q,{},r,Route::EmptyAfterProbe,false,1,Strategy::SemiJoin);
}
void controls(Receipt& r,const std::filesystem::path& tmp){
    Fixture f(branch4);for(std::size_t i=0;i<4;++i)f.aligned(i,1);auto st=f.build();
    auto expected=f.oracle(f.q);need(expected.size()==1,"control expected one");
    auto q=f.q;
    check("worker2",st,q,expected,r,Route::Bypass,false,2,Strategy::SemiJoin,1);
    q.distinct=true;check("distinct",st,q,expected,r,Route::Bypass);
    q=f.q;q.limit=1;check("limit1",st,q,expected,r,Route::Bypass);
    q.limit=0;check("limit0",st,q,{},r,Route::Bypass);
    q=f.q;q.offset=1;check("offset1",st,q,{},r,Route::Bypass);
    current_case="ask";q=f.q;q.form=Query::Form::Ask;reset();need(st.ask(q),"ASK");route(Route::Bypass);r.add("ask",{{"true"}});
    current_case="explain";q=f.q;reset();need(st.explain(q).strategy==Strategy::SemiJoin,"EXPLAIN");route(Route::Bypass);r.add("explain",{});
    current_case="forced-profile";reset();Rows p;st.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const auto& row){p.emplace_back(row.begin(),row.end());});
    exact_bag(p,expected);route(Route::Bypass);r.add("forced-profile",p);
    current_case="operator-detail";reset();p.clear();Dataset(st).profile(q,[&](const auto& row){p.emplace_back(row.begin(),row.end());},1,{},true);
    exact_bag(p,expected);route(Route::Bypass);r.add("operator-detail",p);
    auto algebra=[&](const std::string& label,const std::string& query,Rows want){
        check(label,st,parse(query),want,r,Route::Bypass);
    };
    auto one=Rows{{vertex(4)}};
    algebra("order","SELECT ?v4 WHERE { "+f.body+" } ORDER BY ?v4",one);
    algebra("filter","SELECT ?v4 WHERE { "+f.body+" FILTER (?v0 = "+vertex(0)+") }",one);
    algebra("nested","SELECT ?v4 WHERE { { SELECT ?v4 WHERE { "+f.body+" } } }",one);
    algebra("optional","SELECT ?v4 WHERE { "+f.body+" OPTIONAL { ?v4 <urn:bre:missing> ?x } }",one);
    algebra("union","SELECT ?v4 WHERE { { "+f.body+" } UNION { "+f.body+" } }",Rows{{vertex(4)},{vertex(4)}});
    algebra("group","SELECT (COUNT(?v4) AS ?n) WHERE { "+f.body+" }",Rows{{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}});
    q=f.q;q.patterns[0].object=q.patterns[0].subject;q.projection={var(0),var(2),var(3),var(4)};
    check("repeat-endpoint",st,q,f.oracle(q),r,Route::Bypass);
    Fixture star({{0,1},{0,2},{0,3},{0,4}});for(std::size_t i=0;i<4;++i)star.aligned(i,1);auto star_store=star.build();
    check("merge-star",star_store,star.q,star.assignments(1),r,Route::Bypass,false,1,Strategy::MergeJoin,0);
    for(std::size_t i=1;i<32;++i)star.add(vertex(0,i),pred(0),vertex(1,i));auto indexed=star.build();
    check("indexed-star",indexed,star.q,star.assignments(1),r,Route::Bypass,false,1,Strategy::IndexedJoin,0);
    Fixture wide(branch4);for(std::size_t i=0;i<4;++i)wide.aligned(i,4096);auto ws=wide.build();
    reset();Rows wr;const auto wp=ws.profile(wide.q,[&](const auto& row){wr.emplace_back(row.begin(),row.end());},2);
    need(wp.actual_strategy==Strategy::ParallelJoin&&wp.workers>=2,"actual parallel route");
    route(Route::Bypass);exact_bag(wr,wide.assignments(4096));
    check("parallel-worker2",ws,wide.q,wide.assignments(4096),r,Route::Bypass,false,2,Strategy::ParallelJoin,0,false);
    Fixture single(std::vector<Edge>{{0,1}});single.aligned(0,1);auto sg=single.build();
    check("single-scan",sg,single.q,single.assignments(1),r,Route::Bypass,false,1,Strategy::SerialScan,0);
    current_case="construct";q=parse("CONSTRUCT { ?v0 "+pred(0)+" ?v1 } WHERE { "+f.body+" }");
    reset();p.clear();st.construct(q,[&](const auto& row){p.emplace_back(row.begin(),row.end());});
    exact_bag(p,{{vertex(0),pred(0),vertex(1)}});route(Route::Bypass);r.add("construct",sorted(p));
    current_case="describe";q=parse("DESCRIBE "+vertex(0));reset();p.clear();st.describe(q,[&](const auto& row){p.emplace_back(row.begin(),row.end());});
    exact_bag(p,{{vertex(0),pred(0),vertex(1)},{vertex(0),pred(1),vertex(2)},{vertex(0),pred(2),vertex(3)}});
    route(Route::Bypass);r.add("describe",sorted(p));
    current_case="analyzed-setup";auto path=tmp/"graph.tb";st.save(path);need(Store::analyze(path)==4,"actual analyzed generation");
    auto analyzed=Store::open(path);need(analyzed.explain(f.q).estimated_join.has_value(),"analyzed pair");
    check("analyzed",analyzed,f.q,expected,r,Route::Bypass,false,1,Strategy::SemiJoin,1);
    auto disk=Store::open_disk(path,1U<<20);check("disk",disk,f.q,expected,r,Route::Bypass,false,1,Strategy::IndexedJoin,0);
    current_case="memory-stage";std::string insert="INSERT DATA { ";
    Fixture more(branch4);for(std::size_t i=0;i<4;++i)more.add(vertex(more.edges[i].first,1),pred(i),vertex(more.edges[i].second,1));
    insert+=more.data()+" }";std::istringstream req(insert);
    auto staged=triplebit::experimental::MemorySession::stage(st,req,{});
    Fixture twice(branch4);for(std::size_t i=0;i<4;++i)twice.aligned(i,2);
    check("old-pin",st,f.q,expected,r,Route::Selected,false,1,Strategy::SemiJoin);
    check("new-pin",staged.store,f.q,twice.assignments(2),r,Route::Selected,false,1,Strategy::SemiJoin);
    current_case="disk-wal-setup";std::istringstream walreq(insert);Store::sparql_update(path,walreq,1U<<20);
    auto wal=Store::open_disk(path,1U<<20);check("disk-wal",wal,f.q,twice.assignments(2),r,Route::Bypass);
    current_case="dataset-default";Dataset ds(st);reset();auto rows=run(ds,f.q);exact_bag(rows,expected);route(Route::Selected);r.add("dataset-default",rows);
    current_case="dataset-default-named-unused";ds.add_graph("<urn:bre:named>",st);
    reset();rows=run(ds,f.q);exact_bag(rows,expected);route(Route::Selected);r.add("dataset-default-named-unused",rows);
    current_case="dataset-from";q=parse("SELECT ?v4 FROM <urn:bre:named> WHERE { "+f.body+" }");
    reset();rows=run(ds,q);exact_bag(rows,one);route(Route::Bypass);r.add("dataset-from",rows);
    current_case="dataset-graph";q=parse("SELECT ?v4 WHERE { GRAPH <urn:bre:named> { "+f.body+" } }");
    reset();rows=run(ds,q);exact_bag(rows,one);route(Route::Bypass);r.add("dataset-graph",rows);
}
void lifecycle(Receipt& r){
    Fixture f(branch4);f.complete(2);auto st=f.build();
    current_case="lifecycle-baseline";reset();Rows baseline=run(st,f.q);exact_bag(baseline,f.oracle(f.q));route(Route::Selected,true);r.add("lifecycle-baseline",baseline);
    current_case="pre-cancel";std::stop_source stop;stop.request_stop();bool cancelled=false;reset();
    try{st.select_parallel(f.q,[](const auto&){throw std::logic_error("post cancel");},1,stop.get_token());}
    catch(const std::runtime_error& ex){cancelled=std::string(ex.what())=="query cancelled";}
    need(cancelled,"pre-cancel");route(Route::Bypass);r.add("pre-cancel",{});
    current_case="callback-cancel";std::stop_source during;Rows prefix;cancelled=false;reset();
    try{st.select_parallel(f.q,[&](const auto& row){prefix.emplace_back(row.begin(),row.end());during.request_stop();},1,during.get_token());}
    catch(const std::runtime_error& ex){cancelled=std::string(ex.what())=="query cancelled";}
    need(cancelled&&prefix==Rows{baseline.front()},"actual callback cancel prefix");route(Route::Selected);r.add("callback-cancel",prefix);
    current_case="callback-throw";prefix.clear();bool threw=false;reset();
    try{st.select(f.q,[&](const auto& row){prefix.emplace_back(row.begin(),row.end());throw std::logic_error("BRE test user callback");});}
    catch(const std::logic_error& ex){threw=std::string(ex.what())=="BRE test user callback";}
    need(threw&&prefix==Rows{baseline.front()},"actual callback throw prefix");route(Route::Selected);r.add("callback-throw",prefix);
    current_case="callback-recovery";reset();auto after=run(st,f.q);need(after==baseline,"fresh query after callback");route(Route::Selected,true);r.add("callback-recovery",after);
}
// Full-key cache discriminator: adjacent siblings share k but differ in an
// older g binding. Exact Graph::estimate differs (1 vs 2); absence itself
// does not imply an estimate of zero. The final cross-support-only prefix
// keeps both shared domains arc-supported while producing no extra row.
void full_bound_witness(Receipt& r){
    const auto gA=vertex(1,0),gB=vertex(1,1),k0=vertex(2,0),k1=vertex(2,1);
    for(bool warm_miss:{false,true}){
        current_case=warm_miss?"full-bound-warm-miss":"full-bound-warm-hit";
        Fixture f({{0,1},{0,2},{1,2},{2,3}});
        for(std::size_t i=0;i<2;++i){
            f.add(vertex(0,i),pred(0),warm_miss?gB:gA);
            f.add(vertex(0,i),pred(0),warm_miss?gA:gB);
        }
        f.add(vertex(0,2),pred(0),gA);
        f.add(vertex(0,0),pred(1),k0);f.add(vertex(0,1),pred(1),k0);
        f.add(vertex(0,2),pred(1),k1);
        f.add(gA,pred(2),k0);
        f.add(gB,pred(2),k1);f.add(gB,pred(2),vertex(2,2));
        f.add(vertex(1,2),pred(2),k0);f.add(vertex(1,3),pred(2),k0);
        for(std::size_t j=0;j<32;++j){
            f.add(k0,pred(3),vertex(3,j));
            f.add(k1,pred(3),vertex(3,j+32));
        }
        auto st=f.build();
        const auto label=warm_miss?"full-bound-warm-miss":"full-bound-warm-hit";
        // Same-owner actual exact cardinality estimates; a both-bound
        // min-degree estimate is not the actual existence predicate.
        const auto a= parse("ASK WHERE { "+gA+" "+pred(2)+" "+k0+" }");
        const auto b= parse("ASK WHERE { "+gB+" "+pred(2)+" "+k0+" }");
        const auto incoming=parse("SELECT ?g WHERE { ?g "+pred(2)+" "+k0+" }");
        reset();
        const auto ap=st.explain(a),bp=st.explain(b),kp=st.explain(incoming);
        need(ap.patterns.size()==1&&bp.patterns.size()==1&&kp.patterns.size()==1,"exact witness estimate plans");
        const auto ae=ap.patterns[0].estimated_rows,be=bp.patterns[0].estimated_rows,ke=kp.patterns[0].estimated_rows;
        need(ae==1&&be==2&&ke==3&&st.ask(a)&&!st.ask(b),"actual distinct full-bound estimates and edge hit/miss");
        route(Route::Bypass);
        auto prefix_query=parse("SELECT ?g WHERE { "+vertex(0,0)+" "+pred(0)+" ?g }");
        reset();const auto prefixes=run(st,prefix_query);route(Route::Bypass);
        need(prefixes==(warm_miss?Rows{{gB},{gA}}:Rows{{gA},{gB}}),"actual prefix cursor warm order");
        Rows want;
        for(std::size_t i=0;i<2;++i)for(std::size_t j=0;j<32;++j)
            want.push_back({vertex(0,i),gA,k0,vertex(3,j)});
        exact_bag(f.oracle(f.q),want);
        reset();Rows reference;
        const auto profile=st.profile(f.q,[&](const auto& row){reference.emplace_back(row.begin(),row.end());});
        route(Route::Bypass);
        need(profile.actual_strategy==Strategy::SemiJoin&&profile.workers==1&&
             profile.plan.first_pattern==std::optional<std::size_t>{1}&&profile.patterns.size()==4,
             "actual natural worker1 next-root path");
        const auto& pr=profile.patterns;
        need(pr[0].probe.opens==3&&pr[0].probe.rows==5&&pr[1].probe.opens==1&&pr[1].probe.rows==3&&
             pr[2].probe.opens==5&&pr[2].probe.rows==2&&pr[3].probe.opens==2&&pr[3].probe.rows==64,
             "actual five gate attempts: alternating 32/0 and final cross-support miss");
        need(reference==want,"legacy exact ordered full-key witness bag");
        reset();const auto actual=run(st,f.q);
        route(Route::Selected,true);
        need(actual==want,"actual BRE exact ordered full-key witness bag");
#ifdef BRE_DIAG
#ifndef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        const auto t=triplebit::detail::bre_counts();
        // Full key changes across sibling prefix rows, with same k and
        // no intervening one-bound gate decision. The existing hit oracle
        // would reject a k-only stale hit (estimate1 versus estimate2).
        need(t.candidates==25&&t.unbound==4&&t.misses==13&&t.hits==8&&
             t.oracle_choices==11&&t.zero_hits==0,"exact full-bound alternating chooser/cache work");
#endif
#endif
        std::cout<<"BRE_KEY "<<label<<' '<<ae<<' '<<be<<' '<<ke<<' '<<unsigned(prefixes.front().front()==gA)
                 <<' '<<pr[0].probe.opens<<' '<<pr[0].probe.rows<<' '<<pr[1].probe.opens<<' '<<pr[1].probe.rows
                 <<' '<<pr[2].probe.opens<<' '<<pr[2].probe.rows<<' '<<pr[3].probe.opens<<' '<<pr[3].probe.rows<<'\n';
        r.add(label,actual);
    }
}
}
int main(){
    const char* path=std::getenv("BRE_RAW_RECEIPT"),*scratch=std::getenv("BRE_TEST_SCRATCH");
    need(path&&*path&&scratch&&*scratch,"required isolated receipt and scratch paths");
    Temp temp(scratch);Receipt r(path);core(r);budgets(r);controls(r,temp.root);lifecycle(r);full_bound_witness(r);r.finish();
}
