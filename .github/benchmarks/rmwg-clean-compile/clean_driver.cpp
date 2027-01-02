// RMWG clean matched compile-only entry. CI does not execute this program.
// Public Store APIs only; no diagnostic hook or timing. 15+22 fixed semantic cases.
#include <triplebit.hpp>
#include "fixtures.hpp"
#include <algorithm>
#include <charconv>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
namespace {
using namespace rmwg_focus;
using triplebit::Store;
using triplebit::Query;
using Strategy=triplebit::QueryPlan::Strategy;
static_assert(static_cast<unsigned>(Strategy::Empty)==0 && static_cast<unsigned>(Strategy::SerialScan)==2 &&
              static_cast<unsigned>(Strategy::IndexedJoin)==4 && static_cast<unsigned>(Strategy::MergeJoin)==6,
              "focused source strategy ABI");
constexpr bool enabled =
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP) && TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP
true;
#else
false;
#endif
using Rows=std::vector<Row>;
void need(bool b,const char* why){if(!b)throw std::logic_error(why);}
Query parsed(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Store make_store(const Fixture& f){
    std::istringstream in(triples(f));
    auto store=Store::build(in);
    std::uint64_t count=anchors(f);
    for(const auto& s:f.streams)count+=s.size();
    need(store.size()==count,"exact unique triples");
    return store;
}
N term_id(std::string_view raw){
    constexpr std::string_view prefix="<urn:rmwg:e";
    need(raw.starts_with(prefix)&&raw.size()==prefix.size()+6&&raw.back()=='>',"exact lexical output term");
    auto digits=raw.substr(prefix.size(),5);N token=0;
    const auto p=std::from_chars(digits.data(),digits.data()+digits.size(),token);
    need(p.ec==std::errc{}&&p.ptr==digits.data()+digits.size()&&token>0&&raw==term(token),"exact lexical term round trip");
    return ident(token);
}
Row actual_row(const Store::Row& row){
    Row ids;ids.reserve(row.size());
    for(auto raw:row)ids.push_back(term_id(raw));
    return ids;
}
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto word=[&](N n){for(unsigned j=0;j<4;++j){h^=(n>>(8*j))&255U;h*=1099511628211ULL;}};
    for(const auto& row:rows){word(static_cast<N>(row.size()));for(auto x:row)word(x);}
    return h;
}
void receipt(const std::string& id,const std::string& status,const Rows& rows,int plan=-1){
    std::cout<<"RMWG_CLEAN_CASE\t"<<id<<'\t'<<status<<'\t'<<rows.size()<<'\t'<<fingerprint(rows)<<'\t'<<plan<<'\n';
}
void compare(Rows& actual,Rows expected,bool bag){
    if(bag){std::sort(actual.begin(),actual.end());std::sort(expected.begin(),expected.end());}
    need(actual==expected,"exact original ordered rows / bag and multiplicity");
}
// Untimed exact correctness only; diagnostic-free. No allocation claims for
// this callback; future measured workload must use reviewed preallocated sink.
void primary(const Fixture& f,Store& store,const std::string& id){
    Rows rows;const auto reference=expected(f);
    store.select_parallel(parsed(query(f)),[&](const Store::Row& row){
        auto ids=actual_row(row);need(rows.size()<reference.size()&&ids==reference[rows.size()],"ordered exact callback");
        rows.push_back(std::move(ids));
    },1);
    compare(rows,reference,false);receipt(id,"ok",rows);
}
Fixture small(unsigned k){
    Fixture f{"fixed_small",{},{}};
    for(unsigned i=0;i<k;++i){f.streams.push_back(seq(1,2));f.roles.push_back(i%2?128:0);}
    return f;
}
std::string select(std::string where,std::string projection="?h ?x0 ?x1 "){
    return "SELECT "+projection+"WHERE { "+where+" }";
}
void control(const std::string& id,const Fixture& f,Store& store) {
    Query q=parsed(query(f));Rows ref=expected(f),rows;bool bag=false;
    std::string status="ok";int plan=-1;std::stop_source stop;
    auto emit=[&](const Store::Row& row){auto ids=actual_row(row);need(rows.size()<4096,"bounded callback count");rows.push_back(std::move(ids));};
    if(id=="worker2"){bag=true;store.select_parallel(q,emit,2);}
    else if(id=="profile"){bag=true;plan=static_cast<int>(store.profile(q,emit).plan.strategy);}
    else if(id=="explain"){ref.clear();plan=static_cast<int>(store.explain(q).strategy);}
    else if(id=="forced_indexed"){bag=true;plan=static_cast<int>(store.profile_join(q,Store::JoinAlgorithm::Indexed,emit).plan.strategy);}
    else if(id=="ask"){ref.clear();status=store.ask(parsed("ASK WHERE { "+where(f)+" }"))?"ask1":"ask0";need(status=="ask1","ASK");}
    else if(id=="distinct"){bag=true;store.select_parallel(parsed("SELECT DISTINCT ?h ?x0 ?x1 WHERE { "+where(f)+" }"),emit,1);}
    else if(id=="limit"){ref.resize(1);store.select_parallel(parsed(query(f)+" LIMIT 1"),emit,1);}
    else if(id=="offset"){ref.erase(ref.begin());store.select_parallel(parsed(query(f)+" OFFSET 1"),emit,1);}
    else if(id=="order_desc"){std::reverse(ref.begin(),ref.end());store.select_parallel(parsed(query(f)+" ORDER BY DESC(?h)"),emit,1);}
    else if(id=="filter"){ref.resize(1);store.select_parallel(parsed(select(where(f)+"FILTER(?h=<urn:rmwg:e01900>)")),emit,1);}
    else if(id=="repeated_leaf"){ref.clear();store.select_parallel(parsed(select("?h "+predicate(0)+" ?x . ?x "+predicate(1)+" ?h .","?h ?x ")),emit,1);}
    else if(id=="bound_endpoint"){ref={Row{ref[0][0],ref[0][2]}};store.select_parallel(parsed(select("?h "+predicate(0)+" "+term(1900)+" . ?x1 "+predicate(1)+" ?h .","?h ?x1 ")),emit,1);}
    else if(id=="subquery"){bag=true;store.select_parallel(parsed(select("{ SELECT ?h ?x0 WHERE { ?h "+predicate(0)+" ?x0 . } } ?x1 "+predicate(1)+" ?h .")),emit,1);}
    else if(id=="from_named"||id=="graph_named"){
        bag=true;triplebit::Dataset d(store);d.add_graph("<urn:rmwg:n>",store);
        if(id=="from_named")q=parsed("SELECT ?h ?x0 ?x1 FROM <urn:rmwg:n> WHERE { "+where(f)+" }");
        else q=parsed(select("GRAPH <urn:rmwg:n> { "+where(f)+" }"));
        d.select(q,emit);
    }
    else if(id=="K1"||id=="K33"){bag=id=="K33";store.select_parallel(q,emit,1);}
    else if(id=="default_dataset_delegate"){triplebit::Dataset d(store);d.select(q,emit);}
    else if(id=="repeated_projection"){q.projection={"h","h"};for(auto& r:ref)r={r[0],r[0]};store.select_parallel(q,emit,1);}
    else if(id=="omitted_projection"){q.projection={"h","x1"};for(auto& r:ref)r={r[0],r[2]};store.select_parallel(q,emit,1);}
    else if(id=="missing_predicate"){ref.clear();store.select_parallel(parsed(select("?h "+predicate(0)+" ?x0 . ?x1 <urn:rmwg:missing> ?h .")),emit,1);}
    else if(id=="pre_cancel"){
        ref.clear();stop.request_stop();
        try{store.select_parallel(q,emit,1,stop.get_token());throw std::logic_error("cancel absent");}
        catch(const std::runtime_error& e){need(std::string_view(e.what())=="query cancelled","pre cancel terminal");status="cancel";}
    }else throw std::logic_error("unknown control");
    compare(rows,ref,bag);
    receipt(id,status,rows,plan);
}
}
int main(int argc,char**){
    try{
        need(argc==1,"zero argv");
        auto all=fixtures();
        std::cout<<"RMWG_CLEAN_START "<<(enabled?"on":"off")<<"\n";
        for(const auto& f:all){auto store=make_store(f);primary(f,store,f.name);}
        const auto& sparse=all.at(1);const auto& dup=all.at(12);const auto& streamed=all.at(14);
        {
            auto store=make_store(sparse);
            for(const auto* id:{"worker2","profile","explain","forced_indexed","ask","distinct","limit","offset","order_desc","filter","repeated_leaf","bound_endpoint","subquery","from_named","graph_named"})control(id,sparse,store);
        }
        for(unsigned k:{1U,33U}){auto f=small(k);auto store=make_store(f);control(k==1?"K1":"K33",f,store);}
        {auto store=make_store(sparse);control("default_dataset_delegate",sparse,store);}
        {auto store=make_store(dup);control("repeated_projection",dup,store);}
        {auto store=make_store(streamed);control("omitted_projection",streamed,store);}
        {auto store=make_store(sparse);control("missing_predicate",sparse,store);control("pre_cancel",sparse,store);}
        std::cout<<"RMWG_CLEAN_TERMINAL 37\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
