// Distinct resident-only PRB + analyzed build correctness. No timing, disk, or filesystem.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"

#include <algorithm>
#include <array>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using triplebit::Query;
using triplebit::Store;
using Rows = std::vector<std::vector<std::string>>;
using Triple = std::array<std::string,3>;
using Triples = std::vector<Triple>;
namespace {
void require(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
std::string term(const std::string& name){return "<urn:"+name+">";}
std::string index(const char* prefix,std::size_t i){return std::string(prefix)+std::to_string(i);}
Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
void append(Rows& rows,const Store::Row& row){auto& dst=rows.emplace_back();for(auto t:row)dst.emplace_back(t);}
Rows direct(const Store& store,const Query& q){Rows rows;store.select(q,[&](const auto& r){append(rows,r);});return rows;}
Rows sorted(Rows rows){std::sort(rows.begin(),rows.end());return rows;}
std::string hex(const std::string& s){const char* a="0123456789abcdef";std::string out;for(unsigned char c:s){out+=a[c>>4];out+=a[c&15];}return out;}
std::string encode(const Rows& rows){
    if(rows.empty())return "-";
    std::string s;for(const auto& row:rows){if(!s.empty())s+=';';bool first=true;for(const auto& value:row){if(!first)s+=',';first=false;s+=hex(value);}if(row.empty())s+='~';}return s;
}
std::string lexical_input(const Triples& data){
    std::ostringstream raw;for(const auto& t:data)raw<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";
    require(std::set<Triple>(data.begin(),data.end()).size()==data.size(),"fixture duplicate triple");
    return raw.str();
}
void exact_stats(const Store& store,const Triples& data,const std::set<std::string>& expected,const std::string& fixture){
    Rows all;for(const auto& t:data)all.push_back({t[0],t[1],t[2]});
    require(store.size()==data.size() && sorted(direct(store,parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }")))==sorted(all),"complete exact resident lexical triples");
    std::set<std::string> predicates;for(const auto& t:data)predicates.insert(t[1]);
    for(const auto& p:predicates){
        const auto plan=store.explain(parse("SELECT ?s ?o WHERE { ?s "+p+" ?o . }"),1);
        require(plan.patterns.size()==1,"exact stats pattern");
        const auto& x=plan.patterns.front();
        std::map<std::string,std::size_t> so,os;std::size_t n=0,sp=0,op=0;
        for(const auto& t:data)if(t[1]==p){++n;sp=std::max(sp,++so[t[0]]);op=std::max(op,++os[t[2]]);}
        require(x.estimated_rows==n,"exact resident predicate rows");
        if(expected.contains(p)){
            require(x.subjects && x.objects && x.subjects->distinct==so.size() && x.subjects->peak==sp &&
                x.objects->distinct==os.size() && x.objects->peak==op,"exact analyzed endpoint stats");
            std::cout<<"PRB_RESIDENT_STATS "<<fixture<<' '<<hex(p)<<' '<<n<<' '<<so.size()<<' '<<sp<<' '<<os.size()<<' '<<op<<'\n';
        }else{
            require(!x.subjects && !x.objects,"budget exclusion exact");
            std::cout<<"PRB_RESIDENT_STATS "<<fixture<<' '<<hex(p)<<" ABSENT\n";
        }
    }
}
Store analyzed(const Triples& data,const std::string& fixture){
    std::set<std::string> predicates;for(const auto& t:data)predicates.insert(t[1]);
    std::istringstream src(lexical_input(data));
    const auto store=Store::build_analyzed(src,predicates.size());
    std::cout<<"PRB_RESIDENT_INPUT "<<fixture<<' '<<hex(lexical_input(data))<<' '<<data.size()<<' '<<predicates.size()<<'\n';
    exact_stats(store,data,predicates,fixture);return store;
}
Store budgeted(const Triples& data,std::size_t cap,std::uint64_t minimum,const std::set<std::string>& expected,const std::string& fixture){
    std::istringstream src(lexical_input(data));
    const auto store=Store::build_analyzed_budgeted(src,cap,minimum);
    exact_stats(store,data,expected,fixture);return store;
}

void triple(Triples& data,const std::string& s,const std::string& p,const std::string& o){data.push_back({term(s),term(p),term(o)});}
std::string patterns(std::size_t n,bool chain=false){
    std::string text;for(std::size_t i=0;i<n;++i)text+=(chain?"?"+index("v",i):"?s")+" "+term(index("p",i))+" ?"+index("v",i+(chain?1:0))+" . ";return text;
}
// Independent lexical relational join over source triples. No storage IDs,
// engine planner, stats, runtime operators or prepared state.
Rows oracle(const Triples& triples,const Query& q){
    using Binding=std::map<std::string,std::string>;
    std::vector<Binding> bindings(1);
    for(const auto& p:q.patterns){
        std::vector<Binding> next;
        const std::array terms{&p.subject,&p.predicate,&p.object};
        for(const auto& current:bindings)for(const auto& t:triples){
            auto b=current;bool match=true;
            for(std::size_t i=0;i<3;++i){
                if(!terms[i]->variable){if(terms[i]->text!=t[i])match=false;}
                else {auto it=b.find(terms[i]->text);if(it!=b.end()){if(it->second!=t[i])match=false;}else b.emplace(terms[i]->text,t[i]);}
            }
            if(match)next.push_back(std::move(b));
        }
        require(next.size()<=1024,"bounded oracle rows");bindings=std::move(next);
    }
    Rows rows;for(const auto& b:bindings){auto& row=rows.emplace_back();for(const auto& name:q.projection)row.push_back(b.at(name));}return rows;
}
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
Rows prepared(const Store& store,const Store::PreparedSelect& q){Rows rows;store.select_prepared(q,[&](const auto& r){append(rows,r);});return rows;}
template<class F> void reject(F&& f,const char* label){bool bad=false;try{f();}catch(const std::invalid_argument&){bad=true;}require(bad,label);}
template<class F> void stop(F&& f,const char* label){bool bad=false;try{f();}catch(const std::runtime_error& e){bad=std::string_view(e.what())=="query cancelled";}require(bad,label);}
#endif
void output(const std::string& name,int route,const Rows& rows,const std::string& preparation){
    std::cout<<"PRB_MATCH "<<name<<' '<<route<<' '<<rows.size()<<' '<<encode(rows)<<' '<<preparation<<'\n';
}
void equal_case(const Store& store,const Triples& data,const std::string& name,const Query& q){
    const auto expected=oracle(data,q);const auto observed=direct(store,q);
    require(sorted(expected)==sorted(observed),"independent lexical bag");
    const auto plan=store.explain(q,1);require(plan.workers<=1,"natural serial route");
    std::string preparation="OFF";
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    auto reusable=store.prepare_resident_select(q);
    const auto result=prepared(store,reusable);require(result==observed,"prepared exact ordered output");
    require(prepared(store,reusable)==observed,"prepared reuse");
    preparation=encode(result);
#endif
    output(name,static_cast<int>(plan.strategy),observed,preparation);
}
void control(const Store& store,const std::string& name,const Query& q,const Rows& expected,bool exact_order=false){
    const auto observed=direct(store,q);
    require(exact_order?observed==expected:sorted(observed)==sorted(expected),"control oracle");
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    reject([&]{store.prepare_resident_select(q);},"unsupported prepare");
#endif
    output(name,-1,observed,"UNSUPPORTED");
}
void graph_shapes(){
    for(std::size_t n:{2u,4u,8u,16u,32u}){
        Triples data;for(std::size_t i=0;i<n;++i)triple(data,"s",index("p",i),index("o",i));
        const auto store=analyzed(data,index("star",n));
        auto q=parse("SELECT ?s WHERE { "+patterns(n)+" }");
        equal_case(store,data,index("star",n),q);
        auto many=q;
        many.projection.assign(n==32?96:n,"s");
        equal_case(store,data,index("projection",n),many);
        if(n==2)equal_case(store,data,"star_select_all",parse("SELECT * WHERE { "+patterns(n)+" }"));
        auto missing=q;missing.patterns.back().predicate.text=term("missing");
        equal_case(store,data,index("missing",n),missing);
        Triples disjoint=data;disjoint.back()[0]=term("other");
        const auto d=analyzed(disjoint,index("disjoint",n));
        equal_case(d,disjoint,index("disjoint",n),q);
    }
    for(std::size_t n:{2u,8u,16u}){
        Triples data;for(std::size_t i=0;i<n;++i)triple(data,index("node",i),index("p",i),index("node",i+1));
        const auto store=analyzed(data,index("chain",n));
        equal_case(store,data,index("chain",n),parse("SELECT ?v0 ?v"+std::to_string(n)+" WHERE { "+patterns(n,true)+" }"));
    }
    Triples data;triple(data,"s0","p0","a");triple(data,"s0","p0","b");triple(data,"s0","p1","c");triple(data,"s1","p0","b");triple(data,"s1","p1","d");
    const auto balanced=analyzed(data,"balanced");
    auto two=parse("SELECT ?s WHERE { "+patterns(2)+" }");equal_case(balanced,data,"balanced_duplicate",two);
    auto terms=parse("SELECT ?s ?v0 ?v1 WHERE { "+patterns(2)+" }");equal_case(balanced,data,"balanced_terms",terms);
    Triples skew;triple(skew,"s","p1","only");for(std::size_t i=0;i<32;++i)triple(skew,"s","p0",index("o",i));
    const auto sk=analyzed(skew,"skew");equal_case(sk,skew,"skew_duplicate",two);equal_case(sk,skew,"skew_terms",terms);
    // Known exact controls, independent of runtime strategy.
    control(balanced,"single",parse("SELECT ?s WHERE { ?s <urn:p0> ?v . }"),{{term("s0")},{term("s0")},{term("s1")}});
    control(balanced,"distinct",parse("SELECT DISTINCT ?s WHERE { "+patterns(2)+" }"),{{term("s0")},{term("s1")}});
    control(balanced,"ordered",parse("SELECT ?s WHERE { "+patterns(2)+" } ORDER BY ?s"),{{term("s0")},{term("s0")},{term("s1")}},true);
    control(balanced,"window",parse("SELECT ?s WHERE { "+patterns(2)+" } ORDER BY ?s LIMIT 1 OFFSET 2"),{{term("s1")}},true);
    control(balanced,"optional",parse("SELECT ?s WHERE { ?s <urn:p0> ?a . OPTIONAL { ?s <urn:p1> ?b . } }"),{{term("s0")},{term("s0")},{term("s1")}});
    for(const auto& x:std::vector<std::pair<std::string,std::string>>{
        {"variable_predicate","SELECT ?s WHERE { ?s ?p ?a . ?s <urn:p1> ?b . }"},
        {"repeated_predicate","SELECT ?s WHERE { ?s <urn:p0> ?a . ?s <urn:p0> ?b . }"},
        {"constant_endpoint","SELECT ?s WHERE { ?s <urn:p0> <urn:a> . ?s <urn:p1> ?b . }"},
        {"same_endpoint","SELECT ?s WHERE { ?s <urn:p0> ?s . ?s <urn:p1> ?b . }"}}){
        auto q=parse(x.second);control(balanced,x.first,q,oracle(data,q));
    }
    const auto ask=parse("ASK WHERE { "+patterns(2)+" }");require(balanced.ask(ask),"ASK oracle");
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    reject([&]{balanced.prepare_resident_select(ask);},"ASK unsupported");
#endif
    output("ask",-1,{{"true"}},"UNSUPPORTED");
    std::ostringstream raw;for(const auto& t:data)raw<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";
    std::istringstream src(raw.str());const auto unanalyzed=Store::build(src);
    control(unanalyzed,"unanalyzed",two,oracle(data,two));
    exact_stats(unanalyzed,data,{},"ordinary-unanalyzed");
    require(!unanalyzed.explain(two).estimated_join,"ordinary no statistics fallback");

    const auto partial=budgeted(data,1,1,{term("p0")},"budget-partial");
    const auto p=partial.explain(two,1);
    require(!p.estimated_join && p.strategy==triplebit::QueryPlan::Strategy::MergeJoin,"partial natural fallback");
    equal_case(partial,data,"budget_partial_prepared",two);
    const auto empty=budgeted(data,2,4,{},"budget-empty");
    const auto e=empty.explain(two,1);
    require(!e.estimated_join && e.strategy==triplebit::QueryPlan::Strategy::MergeJoin,"empty natural fallback");
    control(empty,"budget_empty_reject",two,oracle(data,two));
    const auto full=budgeted(data,2,1,{term("p0"),term("p1")},"budget-full");
    const auto f=full.explain(two,1),old=balanced.explain(two,1);
    require(f.estimated_join && old.estimated_join && f.strategy==old.strategy &&
        f.estimated_join->first==old.estimated_join->first && f.estimated_join->second==old.estimated_join->second &&
        f.estimated_join->rows==old.estimated_join->rows && direct(full,two)==direct(balanced,two),"budget full exact natural equivalence");
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    require(prepared(full,full.prepare_resident_select(two))==direct(balanced,two),"full budget explicit prepared");
#endif
    bool cap_reject=false,budget_zero=false,threshold_zero=false,cancelled=false;
    try{std::istringstream in(lexical_input(data));(void)Store::build_analyzed(in,1);}
    catch(const std::length_error&){cap_reject=true;}
    try{std::istringstream in(lexical_input(data));(void)Store::build_analyzed_budgeted(in,0,1);}
    catch(const std::invalid_argument&){budget_zero=true;}
    try{std::istringstream in(lexical_input(data));(void)Store::build_analyzed_budgeted(in,2,0);}
    catch(const std::invalid_argument&){threshold_zero=true;}
    std::stop_source cancel;cancel.request_stop();
    try{std::istringstream in(lexical_input(data));(void)Store::build_analyzed(in,2,cancel.get_token());}
    catch(const std::runtime_error& err){cancelled=std::string_view(err.what())=="query cancelled";}
    require(cap_reject && budget_zero && threshold_zero && cancelled,"resident builder exact cap and cancellation controls");
    std::cout<<"PRB_RESIDENT_BUILDER_CAP full-cap/budget-zero/threshold-zero/cancel PASS\n";
    std::cout<<"PRB_RESIDENT_BUDGET partial/empty/full exact natural and prepared controls PASS\n";
}
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
void ownership(){
    Triples data;triple(data,"s","p0","a");triple(data,"s","p1","b");
    const auto store=analyzed(data,"owner");auto q=parse("SELECT ?s WHERE { "+patterns(2)+" }");
    auto plan=store.prepare_resident_select(q);const Rows expected{{term("s")}};
    require(prepared(Store(store),plan)==expected,"same owner copy");
    std::istringstream no("INSERT DATA { <urn:s> <urn:p0> <urn:a> . }");
    const auto noop=triplebit::experimental::MemorySession::stage(store,no,{});
    require(noop.changes.inserted==0 && noop.changes.deleted==0 && prepared(noop.store,plan)==expected,"no-op owner");
    std::istringstream change("INSERT DATA { <urn:new> <urn:p2> <urn:c> . }");
    const auto updated=triplebit::experimental::MemorySession::stage(store,change,{});
    require(updated.changes.inserted==1 && updated.changes.deleted==0,"changed stage");
    std::size_t stale_callbacks=0;
    reject([&]{updated.store.select_prepared(plan,[&](const auto&){++stale_callbacks;});},"new generation rejects");
    require(stale_callbacks==0,"stale before callback");
    // A real changed stage invalidates analyzed statistics; preparing before
    // re-analysis is deliberately rejected, independently of stale identity.
    reject([&]{updated.store.prepare_resident_select(q);},"changed generation unanalyzed");
    // New explicit analyzed resident rebuild from exact changed lexical data.
    // Not a published snapshot, not an in-place reanalysis of updated.store.
    Triples updated_data=data;triple(updated_data,"new","p2","c");
    const auto reanalyzed=analyzed(updated_data,"updated-owner");
    require(reanalyzed.size()==3 && direct(reanalyzed,q)==expected,"updated analyzed natural result");
    reject([&]{prepared(reanalyzed,plan);},"reanalyzed new owner rejects old plan");
    require(prepared(reanalyzed,reanalyzed.prepare_resident_select(q))==expected,"new analyzed owner reprepare");
    auto reopened=analyzed(data,"equal-lexical-new-owner");reject([&]{prepared(reopened,plan);},"equal lexical new owner");
    Triples same=data;same[1][0]=term("other");auto different=analyzed(same,"different-same-count-owner");
    require(different.size()==store.size(),"same size controls");reject([&]{prepared(different,plan);},"different same size");
    require(prepared(different,different.prepare_resident_select(q)).empty(),"different owner reprepare");
    auto old=plan;auto moved=std::move(old);reject([&]{prepared(store,old);},"moved-from");require(prepared(store,moved)==expected,"move result");
    q.patterns.clear();q.projection.clear();require(prepared(store,plan)==expected,"query mutation");
    const auto original=parse("SELECT ?s WHERE { "+patterns(2)+" }");
    auto expired=[&]{auto local=analyzed(data,"expired-owner");return local.prepare_resident_select(original);}();
    reject([&]{prepared(store,expired);},"expired owner");
    std::stop_source cancelled;cancelled.request_stop();
    stop([&]{store.prepare_resident_select(original,cancelled.get_token());},"prepare cancel");
    std::size_t callbacks=0;stop([&]{store.select_prepared(plan,[&](const auto&){++callbacks;},cancelled.get_token());},"execute cancel");
    require(callbacks==0,"pre-cancel callback");
    std::stop_source during;
    stop([&]{store.select_prepared(plan,[&](const auto&){++callbacks;during.request_stop();},during.get_token());},"callback cancellation");
    require(callbacks==1,"cancel callback count");
    bool threw=false;try{store.select_prepared(plan,[](const auto&){throw std::runtime_error("callback");});}catch(const std::runtime_error& e){threw=std::string_view(e.what())=="callback";}
    require(threw && prepared(store,plan)==expected,"callback exception and reuse");
    auto too_many=original;too_many.projection.assign(97,"s");reject([&]{store.prepare_resident_select(too_many);},"97 projection");
    too_many=parse("SELECT ?s WHERE { "+patterns(33)+" }");reject([&]{store.prepare_resident_select(too_many);},"33 pattern");
    std::vector<Store::PreparedSelect> plans;plans.reserve(64);
    for(std::size_t i=0;i<64;++i)plans.push_back(store.prepare_resident_select(original));
    for(const auto& p:plans)require(prepared(store,p)==expected,"64 retained handles");
    std::cout<<"PRB_OWNER exact reprepare/move/stale/noop/cancel/callback/cap/64 handles PASS\n";
}
#endif
}
int main(){
    graph_shapes();
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    ownership();
#else
    std::cout<<"PRB_OWNER FEATURE_OFF unavailable\n";
#endif
    std::cout<<"PRB_RESIDENT_COMBINATION_CORRECTNESS PASS\n";
}
