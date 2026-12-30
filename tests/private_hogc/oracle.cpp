// Independent lexical RDF-set grouping, exact public SELECT and bounded source
// work/cancellation receipts. No native timing.
#include <triplebit.hpp>
#include "query/algebra.hpp"
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
namespace triplebit::detail {
struct SwarDecodeTestAccess {
#ifdef TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT
    static void invalid_header(Graph& g, Id p) {
        auto& b=g.buckets_.at(p).so.blocks.front();
        b.min_key=0;
    }
#endif
};
}
namespace {
using triplebit::Store; using triplebit::Query; using triplebit::Id;
using triplebit::detail::Graph;
using Edge=std::array<std::string,3>; using Edges=std::vector<Edge>;
using Rows=std::vector<std::vector<std::string>>;
const std::string predicate="<urn:hogc:p>", other="<urn:hogc:q>";
void need(bool x,const char* msg){if(!x)throw std::runtime_error(msg);}
std::string group_term(unsigned i,bool os){
    if(i==1)return "_:hogcblank";
    if(i==2&&os)return "\"hogc literal\"";
    return "<urn:hogc:g:"+std::string(i%17,'x')+std::to_string(i)+">";
}
std::string leaf(unsigned i){return "<urn:hogc:leaf:"+std::to_string(i)+">";}
Edges fixture(bool os,const std::vector<unsigned>& sizes,bool long_key=false){
    Edges e;
    for(unsigned i=0;i<sizes.size();++i){
        auto key=long_key&&i==1?"<urn:hogc:long:"+std::string(70000,'x')+">":group_term(i,os);
        for(unsigned j=0;j<sizes[i];++j){
            Edge row=os?Edge{leaf(j),predicate,key}:Edge{key,predicate,leaf(j)};
            e.push_back(row);
            if(j%97==0)e.push_back(row); // deliberate duplicate RDF input
        }
    }
    return e;
}
std::string render(const Edges& e){
    std::string out;
    for(const auto& t:e)out+=t[0]+" "+t[1]+" "+t[2]+" .\n";
    return out;
}
Graph internal(const Edges& e){std::istringstream in(render(e));return Graph::build(in);}
Store build(const Edges& e){std::istringstream in(render(e));return Store::build(in);}
Query parse(std::string text){std::istringstream in(std::move(text));return triplebit::parse_query(in);}
std::string key_part(std::string_view term){
    std::string key;const auto n=static_cast<std::uint64_t>(term.size());
    for(unsigned i=0;i<8;++i)key.push_back(static_cast<char>(n>>(8*i)));
    key+=term;return key;
}
std::string integer(std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
Rows oracle(const Edges& e,bool os,bool reversed_projection=false){
    std::map<std::string,std::pair<std::string,std::uint64_t>> counts;
    for(const auto& t:std::set<Edge>(e.begin(),e.end()))if(t[1]==predicate){
        const auto& term=t[os?2:0];auto& slot=counts[key_part(term)];slot.first=term;++slot.second;
    }
    Rows out;for(const auto& [key,v]:counts){(void)key;
        out.push_back(reversed_projection?std::vector<std::string>{integer(v.second),v.first}:
            std::vector<std::string>{v.first,integer(v.second)});
    }
    return out;
}
std::string query_text(bool os){
    const std::string g=os?"?o":"?s";
    return "SELECT "+g+" (COUNT(*) AS ?n) WHERE { ?s "+predicate+" ?o . } GROUP BY "+g;
}
Rows select(const Store& g,const Query& q,unsigned workers=1,std::stop_token stop={}){
    Rows rows;g.select_parallel(q,[&](const Store::Row& v){rows.emplace_back(v.begin(),v.end());},workers,stop);return rows;
}
Rows profile(const Store& g,const Query& q){
    Rows rows;const auto p=g.profile(q,[&](const Store::Row& v){rows.emplace_back(v.begin(),v.end());});
    need(p.output_rows==rows.size(),"profile exact output inventory");return rows;
}
#if defined(TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT) && defined(TRIPLEBIT_PRIVATE_HOGC_DIAGNOSTICS)
using triplebit::detail::header_group_diagnostics;
using triplebit::detail::HeaderGroupStatus;
void reset(){header_group_diagnostics={};}
void no_attempt(){need(header_group_diagnostics.attempts==0&&header_group_diagnostics.emitted==0,"non-target must not enter HOGC");}
#else
void reset(){}
void no_attempt(){}
#endif
enum class Expected : unsigned { Missing,Range,Header,Mixed,Density,GroupCap,Ready };
struct Case {std::string name;std::vector<unsigned> sizes;Expected status;unsigned h,d,f,g;bool long_key=false;};
void check_case(const Case& c,bool os){
    auto e=fixture(os,c.sizes,c.long_key);const auto expected=oracle(e,os);
    auto g=build(e);need(g.size()==std::set<Edge>(e.begin(),e.end()).size(),"exact unique RDF cardinality");
    const auto q=parse(query_text(os));
    reset();need(select(g,q)==expected,"exact independent public grouping count and order");
#if defined(TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT) && defined(TRIPLEBIT_PRIVATE_HOGC_DIAGNOSTICS)
    const auto got=header_group_diagnostics;
    need(got.attempts==1&&unsigned(got.status)==unsigned(c.status)&&
        got.headers==c.h&&got.decoded==c.d&&got.folded==c.f&&got.groups==c.g,
        "exact public HOGC candidate source work");
    need(got.budget_fallback==unsigned(c.long_key),"exact lexical budget fallback");
    need(got.emitted==(c.status==Expected::Ready&&!c.long_key?expected.size():0),"complete candidate only before emission");
    std::cout<<"HOGC_WORK "<<c.name<<' '<<(os?"OS":"SO")<<' '<<unsigned(got.status)<<' '<<got.headers<<' '<<got.decoded<<' '<<got.folded<<' '<<got.groups<<' '<<got.budget_fallback<<' '<<got.emitted<<'\n';
#endif
    // The ordinary profiled path is intentionally unchanged and independent.
    reset();need(profile(g,q)==expected,"ordinary profiled exact grouping");no_attempt();
#ifdef TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT
    const auto ig=internal(e);
    const auto trial=ig.eager_header_group_counts(ig.lookup(predicate),os,{});
    need(unsigned(trial.status)==unsigned(c.status)&&trial.headers==c.h&&trial.decoded==c.d&&trial.folded==c.f&&trial.count==c.g,"exact direct source trial work");
    if(trial.status==triplebit::detail::HeaderGroupStatus::Ready){
        std::map<std::string,std::uint64_t> got;
        Id previous=0;std::uint64_t total=0;
        for(std::size_t i=0;i<trial.count;++i){
            const auto [key,n]=trial.groups[i];need(key>previous&&n>0,"strict unique ID groups");previous=key;
            need(got.emplace(std::string(ig.term(key)),n).second,"exact unique lexical group");total+=n;
        }
        need(total==ig.size()&&total==trial.total&&got.size()==expected.size(),"exact complete trial cardinality");
        for(const auto& r:expected)need(integer(got.at(r[0]))==r[1],"exact direct lexical count");
    }
#endif
    std::cout<<"HOGC_CASE "<<c.name<<' '<<(os?"OS":"SO")<<' '<<g.size()<<' '<<expected.size()<<'\n';
}
int run(){
    const std::vector<Case> cases{
        {"single8k",{8192},Expected::Ready,8,0,8192,1},
        {"single64k",{65536},Expected::Ready,64,0,65536,1},
        {"aligned32",std::vector<unsigned>(32,1024),Expected::Ready,32,0,32768,32},
        {"mixed2",{4097,8195,2048},Expected::Ready,15,2048,12292,3},
        {"mixed3",{1025,1025,1025,8192},Expected::Mixed,4,0,0,0},
        {"late-mixed",[&]{std::vector<unsigned> v(29,1024);v.insert(v.end(),{1025,1025,1025,1024});return v;}(),Expected::Mixed,33,0,0,0},
        {"group-cap",[&]{std::vector<unsigned> v(1,8192);v.insert(v.end(),70,1);return v;}(),Expected::GroupCap,9,64,8192,64},
        {"sparse",std::vector<unsigned>(8192,1),Expected::Mixed,3,0,0,0},
        {"tiny",{1024},Expected::Range,0,0,0,0},
        {"density",{7169},Expected::Density,8,0,0,0},
        {"huge",{65537},Expected::Range,0,0,0,0},
        {"partial-tail",{8192,1},Expected::Ready,9,0,8193,2},
        {"lex-budget",{8192,1},Expected::Ready,9,0,8193,2,true}
    };
    for(bool os:{false,true})for(const auto& c:cases)check_case(c,os);
    unsigned controls=0;
    const auto e=fixture(false,{8192});auto g=build(e);const auto expected=oracle(e,false);
    const auto q=parse(query_text(false));
    // Direct Query API, opposite projection order, exact typed COUNT.
    Query direct;direct.patterns.push_back({{true,"s"},{false,predicate},{true,"o"}});
    direct.projection={"n","s"};direct.group_by={"s"};
    Query::Aggregate agg{};agg.kind=Query::Aggregate::Kind::Count;agg.star=true;agg.alias="n";
    direct.aggregates.push_back(agg);
    reset();need(select(g,direct)==oracle(e,false,true),"direct API reversed projection");
#if defined(TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT) && defined(TRIPLEBIT_PRIVATE_HOGC_DIAGNOSTICS)
    need(header_group_diagnostics.attempts==1&&header_group_diagnostics.emitted==1,"direct API actual admitted");
#endif
    ++controls;
    const auto ordinary=[&](const Query& query,const Rows& truth){
        reset();need(select(g,query)==truth,"exact ordinary negative scope");no_attempt();++controls;
    };
    ordinary(parse(query_text(false)+" LIMIT 1"),expected);
    ordinary(parse(query_text(false)+" LIMIT 0"),{});
    ordinary(parse(query_text(false)+" OFFSET 1"),{});
    ordinary(parse(query_text(false)+" ORDER BY ?s"),expected);
    ordinary(parse("SELECT DISTINCT ?s (COUNT(*) AS ?n) WHERE { ?s "+predicate+" ?o . } GROUP BY ?s"),expected);
    ordinary(parse("SELECT ?s (COUNT(?o) AS ?n) WHERE { ?s "+predicate+" ?o . } GROUP BY ?s"),expected);
    ordinary(parse("SELECT ?s (COUNT(DISTINCT ?o) AS ?n) WHERE { ?s "+predicate+" ?o . } GROUP BY ?s"),expected);
    ordinary(parse("SELECT ?s (COUNT(*) AS ?n) WHERE { ?s "+predicate+" ?o . FILTER(true) } GROUP BY ?s"),expected);
    ordinary(parse("SELECT ?s (COUNT(*) AS ?n) WHERE { ?s "+predicate+" ?o . } GROUP BY ?s HAVING (COUNT(*) > 0)"),expected);
    ordinary(parse("SELECT ?s (COUNT(*) AS ?n) WHERE { ?s "+predicate+" ?o . VALUES ?unused { <urn:hogc:x> } } GROUP BY ?s"),expected);
    ordinary(parse("SELECT ?s (COUNT(*) AS ?n) WHERE { ?s <urn:hogc:absent> ?o . } GROUP BY ?s"),{});
    ordinary(parse("SELECT ?s (COUNT(*) AS ?n) WHERE { ?s "+predicate+" ?s . } GROUP BY ?s"),{});
    ordinary(parse("SELECT (COUNT(*) AS ?n) WHERE { ?s "+predicate+" ?o . }"),Rows{{integer(8192)}});
    ordinary(parse("SELECT ?s ?n WHERE { { "+query_text(false)+" } }"),expected);
    reset();need(select(g,q,2)==expected,"workers ordinary");no_attempt();++controls;
    reset();(void)g.explain(q);no_attempt();++controls;
    reset();need(profile(g,q)==expected,"profile ordinary");no_attempt();++controls;
    // Exact direct workspace and named graph controls, preserving ordinary Budget.
    auto ig=internal(e);
    Rows bounded;reset();
    triplebit::detail::execute_algebra(ig,q,[&](const Store::Row& r){bounded.emplace_back(r.begin(),r.end());},nullptr,nullptr,{}, {},2*1024*1024,1);
    need(bounded==expected,"finite workspace ordinary grouping");no_attempt();++controls;
    const std::array<triplebit::detail::NamedGraphView,1> named{{{"<urn:hogc:named>",&ig}}};
    Rows named_rows;reset();
    triplebit::detail::execute_algebra(ig,q,[&](const Store::Row& r){named_rows.emplace_back(r.begin(),r.end());},nullptr,nullptr,{},named,0,1);
    need(named_rows==expected,"named graph scope ordinary grouping");no_attempt();++controls;
    named_rows.clear();reset();
    const auto gq=parse("SELECT ?s (COUNT(*) AS ?n) WHERE { GRAPH <urn:hogc:named> { ?s "+predicate+" ?o . } } GROUP BY ?s");
    triplebit::detail::execute_algebra(ig,gq,[&](const Store::Row& r){named_rows.emplace_back(r.begin(),r.end());},nullptr,nullptr,{},named,0,1);
    need(named_rows==expected,"explicit GRAPH ordinary grouping");no_attempt();++controls;
    // Pre-cancel must throw before any emitted row.
    std::stop_source pre;pre.request_stop();unsigned emitted=0;bool canceled=false;reset();
    try{g.select_parallel(q,[&](const Store::Row&){++emitted;},1,pre.get_token());}
    catch(const std::runtime_error& ex){canceled=std::string(ex.what())=="query cancelled";}
    need(canceled&&!emitted,"exact pre-cancel no partial output");no_attempt();++controls;
#if defined(TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT) && defined(TRIPLEBIT_PRIVATE_HOGC_DIAGNOSTICS)
    // Deterministic actual cancellation during header preflight and mixed decode.
    auto mixed=build(fixture(false,{4097,8195,2048}));
    for(std::size_t checkpoint:{3,23}){
        reset();std::stop_source src;header_group_diagnostics.cancel_source=&src;
        header_group_diagnostics.cancel_at=checkpoint;emitted=0;canceled=false;
        try{mixed.select_parallel(q,[&](const Store::Row&){++emitted;},1,src.get_token());}
        catch(const std::runtime_error& ex){canceled=std::string(ex.what())=="query cancelled";}
        header_group_diagnostics.cancel_source=nullptr;
        need(canceled&&!emitted&&header_group_diagnostics.checkpoints==checkpoint,"exact mid-trial cancellation no partial output");
    }
    std::cout<<"HOGC_CANCEL PASS 2 checkpoints\n";
#endif
#ifdef TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT
    auto malformed=internal(e);triplebit::detail::SwarDecodeTestAccess::invalid_header(malformed,malformed.lookup(predicate));
    const auto bad=malformed.eager_header_group_counts(malformed.lookup(predicate),false,{});
    need(bad.status==triplebit::detail::HeaderGroupStatus::Header&&bad.headers==1&&bad.decoded==0&&bad.folded==0,"header failure before decode");
#endif
    // Existing immutable eager/disk/WAL behavior, no persisted HOGC state.
    const auto dir=std::filesystem::temp_directory_path()/("triplebit-hogc-"+std::to_string(std::random_device{}()));
    need(std::filesystem::create_directory(dir),"fresh scratch");
    struct Clean{std::filesystem::path p;~Clean(){std::error_code e;std::filesystem::remove_all(p,e);}}clean{dir};
    const auto path=dir/"eager.tb";g.save(path);
    reset();need(select(Store::open(path),q)==expected,"eager snapshot exact");++controls;
    reset();need(select(Store::open_disk(path,2*1024*1024),q)==expected,"disk snapshot fallback");no_attempt();++controls;
    const Edge old{group_term(0,false),predicate,leaf(0)};
    std::istringstream remove(render({old})),empty("");
    const auto changed=Store::update_snapshot(path,remove,empty,2*1024*1024);
    need(changed.deleted==1&&changed.inserted==0,"exact WAL receipt");
    auto de=e;de.erase(std::remove(de.begin(),de.end(),old),de.end());
    reset();need(select(Store::open_disk(path,2*1024*1024),q)==oracle(de,false),"disk WAL exact fallback");no_attempt();++controls;
    // Old pin and private memory stage remain distinct exact generations.
    auto both=fixture(false,{8192,1});
    const std::string second="<urn:hogc:second>";
    for(auto& edge:both)if(edge[0]==group_term(1,false))edge[0]=second;
    const auto pinned=build(both);
    const Edge add{second,predicate,leaf(1)};
    std::istringstream request("DELETE DATA { "+old[0]+" "+old[1]+" "+old[2]+" . }; INSERT DATA { "+add[0]+" "+add[1]+" "+add[2]+" . }");
    const auto staged=triplebit::experimental::MemorySession::stage(pinned,request,{});
    need(staged.changes.deleted==1&&staged.changes.inserted==1,"exact private stage receipt");
    auto after=both;after.erase(std::remove(after.begin(),after.end(),old),after.end());after.push_back(add);
    reset();need(select(pinned,q)==oracle(both,false),"old pin exact unchanged");
    reset();need(select(staged.store,q)==oracle(after,false),"new pin exact changed groups");++controls;
    need(controls==26,"complete fixed negative/public controls");
#if defined(TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT) && defined(TRIPLEBIT_PRIVATE_HOGC_DIAGNOSTICS)
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) && defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) && defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
    std::cout<<"HOGC_MODE MAX_DIAG\n";
#else
    std::cout<<"HOGC_MODE ON_DIAG\n";
#endif
#elif defined(TRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT)
    std::cout<<"HOGC_MODE ON\n";
#else
    std::cout<<"HOGC_MODE OFF\n";
#endif
    std::cout<<"HOGC_ORACLE PASS "<<cases.size()*2<<" fixtures "<<controls<<" controls\n";return 0;
}
}
int main(){try{return run();}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
