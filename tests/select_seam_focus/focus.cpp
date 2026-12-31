#include "triplebit.hpp"

#include <algorithm>
#include <array>
#include <exception>
#include <filesystem>
#include <functional>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using triplebit::Query;
using triplebit::Store;
using Cells = std::vector<std::string>;
using Rows = std::vector<Cells>;

namespace {
void require(bool ok, const char* what) {
    if (!ok) throw std::runtime_error(what);
}
void tag(std::string_view name) { std::cout << "PASS " << name << '\n'; }
std::string iri(std::string_view s) { return "<urn:test:" + std::string(s) + ">"; }
Cells row(std::initializer_list<std::string_view> values) {
    Cells out;
    for (auto v : values) out.push_back(iri(v));
    return out;
}
Rows bag(Rows x) { std::sort(x.begin(), x.end()); return x; }
void eq(const Rows& actual, Rows expected, const char* what, bool ordered = false) {
    require(ordered ? actual == expected : bag(actual) == bag(std::move(expected)), what);
}
Query parse(std::string_view text) {
    std::istringstream input{std::string(text)};
    return triplebit::parse_query(input);
}
Store build(std::string_view text) {
    std::istringstream input{std::string(text)};
    return Store::build(input);
}
constexpr auto fixture =
    "<urn:test:a> <urn:test:p> <urn:test:b> .\n"
    "<urn:test:a> <urn:test:p> <urn:test:c> .\n"
    "<urn:test:b> <urn:test:p> <urn:test:c> .\n"
    "<urn:test:c> <urn:test:p> <urn:test:d> .\n"
    "<urn:test:a> <urn:test:q> <urn:test:x> .\n"
    "<urn:test:b> <urn:test:q> <urn:test:y> .\n"
    "<urn:test:c> <urn:test:q> <urn:test:z> .\n"
    "<urn:test:d> <urn:test:q> <urn:test:w> .\n";
constexpr auto scan = "SELECT ?s ?o { ?s <urn:test:p> ?o }";
constexpr auto chain = "SELECT ?s ?x { ?s <urn:test:p> ?o . ?o <urn:test:p> ?x }";
constexpr auto star = "SELECT ?s ?o ?x { ?s <urn:test:p> ?o . ?s <urn:test:q> ?x }";
Cells copy(const Store::Row& r) { return Cells(r.begin(), r.end()); }
Rows collect(const Store& store, const Query& q, std::size_t workers, bool direct = false) {
    Rows out;
    const auto caller = std::this_thread::get_id();
    const auto emit = [&](const Store::Row& r) {
        require(std::this_thread::get_id() == caller, "callback moved from calling thread");
        out.push_back(copy(r));
    };
    if (direct) store.select(q, emit); else store.select_parallel(q, emit, workers);
    return out;
}
void receipt(std::string_view name, Rows r, bool ordered = false) {
    if (!ordered) r = bag(std::move(r));
    std::cout << "ROWS " << name << ' ' << r.size();
    constexpr char hex[] = "0123456789abcdef";
    for (const auto& values : r) {
        std::cout << ' ' << values.size();
        for (const auto& v : values) {
            std::cout << ':' << v.size() << ':';
            for (unsigned char c : v) std::cout << hex[c >> 4] << hex[c & 15];
        }
    }
    std::cout << '\n';
}
const Rows scan_rows{row({"a","b"}),row({"a","c"}),row({"b","c"}),row({"c","d"})};
const Rows chain_rows{row({"a","c"}),row({"a","d"}),row({"b","d"})};
const Rows star_rows{row({"a","b","x"}),row({"a","c","x"}),row({"b","c","y"}),row({"c","d","z"})};
void basic(const Store& store, const std::string& label) {
    const std::array workers{1U,2U,4U,8U};
    const auto direct = collect(store, parse(scan), 1, true);
    eq(direct, scan_rows, "direct select scan");
    receipt(label+"-direct", direct);
    for (auto w:workers) {
        const auto n=std::to_string(w);
        const auto a=collect(store,parse(scan),w);
        const auto b=collect(store,parse(chain),w);
        const auto c=collect(store,parse(star),w);
        eq(a,scan_rows,"scan");eq(b,chain_rows,"chain");eq(c,star_rows,"star");
        receipt(label+"-scan-"+n,a);receipt(label+"-chain-"+n,b);receipt(label+"-star-"+n,c);
    }
}
template<class E, class F>
void error(std::string_view label, std::string_view wanted, F&& fn) {
    try { fn(); }
    catch (const E& e) { require(e.what()==wanted, "exception message changed"); tag(label); return; }
    throw std::runtime_error("expected exact exception not raised");
}
void controls(const Store& store) {
    struct Case { const char* name; const char* query; Rows expected; bool ordered=false; };
    const std::vector<Case> cases{
      {"all-triples","SELECT ?s ?p ?o { ?s ?p ?o }",{
       row({"a","p","b"}),row({"a","p","c"}),row({"b","p","c"}),row({"c","p","d"}),
       row({"a","q","x"}),row({"b","q","y"}),row({"c","q","z"}),row({"d","q","w"})}},
      {"same-endpoint","SELECT ?s { ?s <urn:test:p> ?s }",{}},
      {"fixed-s","SELECT ?o { <urn:test:a> <urn:test:p> ?o }",{row({"b"}),row({"c"})}},
      {"missing-p","SELECT ?s { ?s <urn:test:missing> ?o }",{}},
      {"bag","SELECT ?s { ?s <urn:test:p> ?o }",{row({"a"}),row({"a"}),row({"b"}),row({"c"})}},
      {"distinct","SELECT DISTINCT ?s { ?s <urn:test:p> ?o }",{row({"a"}),row({"b"}),row({"c"})}},
      {"order-window","SELECT ?s ?o { ?s <urn:test:p> ?o } ORDER BY ?s ?o LIMIT 2 OFFSET 1",{row({"a","c"}),row({"b","c"})},true},
      {"limit-zero","SELECT ?s { ?s <urn:test:p> ?o } LIMIT 0",{}},
      {"optional","SELECT ?s ?o ?x { ?s <urn:test:p> ?o OPTIONAL { ?s <urn:test:q> ?x } }",star_rows},
      {"union","SELECT ?v { { <urn:test:a> <urn:test:p> ?v } UNION { <urn:test:a> <urn:test:q> ?v } }",{row({"b"}),row({"c"}),row({"x"})}},
      {"values","SELECT ?s { VALUES ?s { <urn:test:a> <urn:test:d> } ?s <urn:test:p> ?o }",{row({"a"}),row({"a"})}}
    };
    for (const auto& x:cases) {
        auto result=collect(store,parse(x.query),1);
        eq(result,x.expected,x.name,x.ordered);receipt(x.name,std::move(result),x.ordered);
    }
    auto aggregate=collect(store,parse("SELECT (COUNT(?o) AS ?n) { ?s <urn:test:p> ?o }"),1);
    require(aggregate.size()==1&&aggregate[0].size()==1,"aggregate cardinality");
    require(aggregate[0][0]=="\"4\"^^<http://www.w3.org/2001/XMLSchema#integer>","aggregate count");
    receipt("aggregate",aggregate);
    const auto q=parse(chain);const auto plan=store.explain(q,1);Rows p_rows;
    const auto profile=store.profile(q,[&](const Store::Row& r){p_rows.push_back(copy(r));},1);
    eq(p_rows,chain_rows,"profile result");
    require(profile.output_rows==chain_rows.size(),"profile output count");
    require(plan.workers==1&&plan.patterns.size()==2&&profile.workers==1,"serial plan/profile shape");
    receipt("profile-rows",p_rows);
    std::cout << "PLAN " << static_cast<int>(plan.strategy) << ' ' << plan.workers << ' '
              << plan.patterns.size() << ' ' << (plan.first_pattern?std::to_string(*plan.first_pattern):"-")
              << ' ' << static_cast<int>(profile.actual_strategy) << ' ' << profile.workers
              << ' ' << profile.output_rows << '\n';
    require(store.ask(parse("ASK { <urn:test:a> <urn:test:p> <urn:test:b> }")),"ask true");
    require(!store.ask_parallel(parse("ASK { <urn:test:d> <urn:test:p> <urn:test:a> }"),4),"ask false");
    tag("ask");
    Rows constructed;store.construct(parse("CONSTRUCT { ?s <urn:test:p> ?o } WHERE { ?s <urn:test:p> ?o }"),
        [&](const Store::Row& r){constructed.push_back(copy(r));});
    eq(constructed,{row({"a","p","b"}),row({"a","p","c"}),row({"b","p","c"}),row({"c","p","d"})},"construct");
    receipt("construct",constructed);
    Rows described;store.describe(parse("DESCRIBE <urn:test:a>"),[&](const Store::Row& r){described.push_back(copy(r));});
    eq(described,{row({"a","p","b"}),row({"a","p","c"}),row({"a","q","x"})},"describe outgoing triples");receipt("describe",described);
}
void failures(const Store& store) {
    const auto query=parse(scan);const auto ask=parse("ASK { ?s <urn:test:p> ?o }");
    std::stop_source stopped;stopped.request_stop();std::size_t calls=0;
    const auto emit=[&](const Store::Row&){++calls;};
    error<std::invalid_argument>("wrong-form-first","expected a SELECT query",[&]{store.select_parallel(ask,emit,0,stopped.get_token());});
    error<std::invalid_argument>("worker-zero-first","thread count must be in 1..64",[&]{store.select_parallel(query,emit,0,stopped.get_token());});
    error<std::invalid_argument>("worker-65-first","thread count must be in 1..64",[&]{store.select_parallel(query,emit,65,stopped.get_token());});
    auto invalid=parse("SELECT ?s { ?s <urn:test:missing> ?o }");invalid.projection={"ghost"};
    error<std::runtime_error>("stop-before-projection","query cancelled",[&]{store.select_parallel(invalid,emit,1,stopped.get_token());});
    error<std::invalid_argument>("missing-p-invalid-projection","unbound projected variable ?ghost",[&]{store.select_parallel(invalid,emit,1);});
    auto dataset=query;dataset.from_graphs={iri("a")};
    error<std::invalid_argument>("dataset-rejected","FROM requires a Dataset with registered graph IRIs",[&]{store.select_parallel(dataset,emit,1);});
    require(calls==0,"error path callback");
    struct Marker {int value;};std::exception_ptr original;calls=0;
    try {
        store.select_parallel(query,[&](const Store::Row&){
            ++calls;try {throw Marker{731};}catch(...){original=std::current_exception();throw;}
        },1);
        throw std::runtime_error("callback exception swallowed");
    } catch (const Marker& m) {
        require(m.value==731&&std::current_exception()==original&&calls==1,"callback exception identity/replay");
    }
    tag("callback-throw-no-replay");
    std::stop_source mid;Rows prefix;
    error<std::runtime_error>("cancel-after-first","query cancelled",[&]{
        store.select_parallel(query,[&](const Store::Row& r){
            require(!mid.stop_requested(),"callback after stop");prefix.push_back(copy(r));mid.request_stop();
        },1,mid.get_token());
    });
    require(prefix.size()==1,"cancel prefix size");receipt("cancel-prefix",prefix,true);
    std::stop_source final;Rows one;
    error<std::runtime_error>("cancel-at-final","query cancelled",[&]{
        store.select_parallel(parse("SELECT ?o { <urn:test:d> <urn:test:q> ?o } LIMIT 1"),[&](const Store::Row& r){
            one.push_back(copy(r));final.request_stop();
        },1,final.get_token());
    });
    eq(one,{row({"w"})},"final callback");receipt("final-prefix",one,true);
}
void lifetime(const Store& store) {
    Rows outer,inner;bool once=false;
    store.select_parallel(parse(scan),[&](const Store::Row& r){
        outer.push_back(copy(r));
        if (!once) {once=true;inner=collect(store,parse(chain),1);}
    },1);
    eq(outer,scan_rows,"reentrant outer");eq(inner,chain_rows,"reentrant inner");
    receipt("reentrant-outer",outer);receipt("reentrant-inner",inner);
    auto local=build(fixture);Rows pinned;once=false;
    local.select_parallel(parse(scan),[&](const Store::Row& r){
        pinned.push_back(copy(r));
        if (!once) {once=true;local=build("<urn:test:new> <urn:test:p> <urn:test:value> .\n");}
    },1);
    eq(pinned,scan_rows,"graph pin old callbacks");
    eq(collect(local,parse(scan),1),{row({"new","value"})},"replacement graph");
    receipt("reassigned-pinned",pinned);tag("replacement-graph");
}
std::string long_query(unsigned k, bool hub) {
    std::ostringstream q;q<<"SELECT ?v0 { ";
    for (unsigned i=0;i<k;++i) q<<"?v"<<(hub?0:i)<<" <urn:test:p> ?v"<<i+1<<" . ";
    q<<'}';return q.str();
}
void long_controls() {
    std::ostringstream data;
    for(unsigned i=0;i<34;++i) data<<"<urn:test:v"<<i<<"> <urn:test:p> <urn:test:v"<<i+1<<"> .\n";
    auto store=build(data.str());
    for(unsigned k: {2U,7U,8U,16U,32U,33U}) for(bool hub:{false,true}) {
        Rows expected;const auto n=hub?34U:35U-k;
        for(unsigned i=0;i<n;++i) expected.push_back(row({"v"+std::to_string(i)}));
        auto actual=collect(store,parse(long_query(k,hub)),1);
        eq(actual,expected,"long chain or star");
        receipt(std::string(hub?"long-star-":"long-chain-")+std::to_string(k),actual);
    }
    const auto dense=build("<urn:test:a> <urn:test:p> <urn:test:b> .\n"
       "<urn:test:b> <urn:test:p> <urn:test:a> .\n"
       "<urn:test:a> <urn:test:q> <urn:test:b> .\n"
       "<urn:test:b> <urn:test:q> <urn:test:a> .\n");
    const auto cycle=parse("SELECT ?a ?b { ?a <urn:test:p> ?b . ?b <urn:test:q> ?a . ?a <urn:test:q> ?b . ?b <urn:test:p> ?a . ?a <urn:test:p> ?b . ?b <urn:test:q> ?a . ?a <urn:test:q> ?b . ?b <urn:test:p> ?a }");
    auto actual=collect(dense,cycle,1);eq(actual,{row({"a","b"}),row({"b","a"})},"dense repeated cycle");
    receipt("dense-repeat-cycle",actual);
}
}
int main(int argc,char** argv) {
    try {
        require(argc==2,"one synthetic fixture directory required");
        const std::filesystem::path root=argv[1];require(!std::filesystem::exists(root),"fixture exists");
        require(std::filesystem::create_directory(root),"create synthetic fixture");
        const auto s=build(fixture);require(s.size()==8,"fixture triples");
        basic(s,"resident");controls(s);failures(s);lifetime(s);long_controls();
        const auto path=root/"graph.tb";s.save(path);const auto eager=Store::open(path);const auto disk=Store::open_disk(path,1024*1024);
        basic(eager,"eager");basic(disk,"disk");
        tag("COMPLETE-S0-NO-RCC-CORRECTNESS");
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<"S0 focused test failed: "<<e.what()<<'\n';return 1;
    } catch(...) {std::cerr<<"S0 focused test failed: unknown exception\n";return 1;}
}
