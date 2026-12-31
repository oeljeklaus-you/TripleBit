// Synthetic, fixed, no-argument focused correctness; no benchmark or corpus.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

using triplebit::Store;
using triplebit::Dataset;
using triplebit::Query;
using triplebit::QueryProfile;
using triplebit::QueryPlan;
using Pair=std::pair<std::string,std::string>;
using Bag=std::vector<std::array<std::string,3>>;
namespace {
void need(bool b,const char* message){if(!b)throw std::runtime_error(message);}
Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
std::string iri(const char* role,unsigned n){return "<urn:mcs:"+std::string(role)+std::to_string(n)+">";}
struct Fixture {
    std::vector<Pair> a,b;
    int orientation=0;
    std::string text;
    Bag oracle;
    Fixture(unsigned left,unsigned right,const std::string& shape,int orient):orientation(orient) {
        for(unsigned i=0;i<left;++i) {
            unsigned hub=shape=="dense"||shape=="stream"?0:(shape=="mix"||shape=="equal")?i%17:i;
            a.emplace_back(iri("h",hub),iri("a",i));
        }
        for(unsigned i=0;i<right;++i) {
            unsigned hub=shape=="dense"?0:shape=="stream"?(i==0?0:10000+i):
                shape=="disjoint"?10000+i:(shape=="mix"||shape=="equal")?i%17:i;
            b.emplace_back(iri("h",hub),iri(shape=="equal"?"a":"b",i));
        }
        auto append=[&](const auto& edges,const char* p,bool reverse) {
            for(const auto& [h,leaf]:edges)text+=(reverse?leaf:h)+std::string(" <urn:mcs:")+p+"> "+(reverse?h:leaf)+" .\n";
        };
        append(a,"p",orientation&1);append(b,"q",orientation&2);
        for(const auto& [h,x]:a)for(const auto& [k,y]:b)if(h==k)oracle.push_back({h,x,y});
        std::sort(oracle.begin(),oracle.end());
    }
    std::string where(bool reversed=false) const {
        const std::string p=orientation&1?"?a <urn:mcs:p> ?h . ":"?h <urn:mcs:p> ?a . ";
        const std::string q=orientation&2?"?b <urn:mcs:q> ?h . ":"?h <urn:mcs:q> ?b . ";
        return reversed?q+p:p+q;
    }
    Store store()const {std::istringstream input(text);return Store::build(input);}
};
std::string typed(std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
bool marker(const QueryPlan& p){return std::find(p.operators.begin(),p.operators.end(),"mandatory-count-sink")!=p.operators.end();}
bool star(const QueryPlan& p){return std::find(p.operators.begin(),p.operators.end(),"factorized-star-count")!=p.operators.end();}
void lexical_bag(const Store& s,const Fixture& f,bool reverse=false){
    Bag actual;
    s.select(parse("SELECT ?h ?a ?b WHERE { "+f.where(reverse)+" }"),[&](const auto& row){
        need(row.size()==3,"bag arity");
        actual.push_back({std::string(row[0]),std::string(row[1]),std::string(row[2])});
    });
    std::sort(actual.begin(),actual.end());
    need(actual==f.oracle,"complete independent lexical bag");
}
Query count_query(const Fixture& f,const std::string& arg,bool reverse=false){
    return parse("SELECT (COUNT("+arg+") AS ?n) WHERE { "+f.where(reverse)+" }");
}
Query direct_query(const Fixture& f,const std::string& name,bool reverse){
    // Obtain the same two parser patterns, but use direct API aggregate/projection.
    const auto parsed=parse("SELECT ?h ?a ?b WHERE { "+f.where(reverse)+" }");
    Query q;
    if(parsed.group)for(const auto& step:parsed.group->steps)q.patterns.push_back(step.pattern);
    else q.patterns=parsed.patterns;
    q.projection={"n"};
    Query::Aggregate aggregate;
    aggregate.kind=Query::Aggregate::Kind::Count;
    aggregate.alias="n";
    aggregate.expression.term={true,name};
    q.aggregates.push_back(aggregate);
    return q;
}
template<class Graph>
void check(const std::string& label,const Graph& g,const Query& q,std::uint64_t expected,
           unsigned workers=1,bool detail=false,bool candidate=false){
    std::vector<std::string> actual,profiled;
    const auto emit=[&](auto& dest,const auto& row){need(row.size()==1,"scalar arity");dest.emplace_back(row[0]);};
    if constexpr(std::is_same_v<Graph,Store>){
        need(!detail,"Store detail invalid");
        g.select_parallel(q,[&](const auto& row){emit(actual,row);},workers);
    } else g.select(q,[&](const auto& row){emit(actual,row);},workers);
    const auto plan=g.explain(q,workers);
    QueryProfile profile;
    if constexpr(std::is_same_v<Graph,Store>)
        profile=g.profile(q,[&](const auto& row){emit(profiled,row);},workers);
    else profile=g.profile(q,[&](const auto& row){emit(profiled,row);},workers,{},detail);
    const std::vector<std::string> oracle{typed(expected)};
    need(actual==oracle&&profiled==oracle&&profile.output_rows==1,"exact typed scalar select/profile");
    need(!detail?marker(plan)==marker(profile.plan):!marker(profile.plan),"EXPLAIN/profile routing");
    if(candidate){
        need(profile.bgp_subplans==1&&profile.bgp_rows==expected&&
             profile.algebra.aggregate_input_rows==expected&&profile.algebra.aggregate_groups==1,
             "exact logical counter scopes");
        need(profile.algebra.scans.opens>0&&profile.algebra.scans.rows>0&&
             profile.algebra.scans.chunks>0&&profile.algebra.scans.decoded_bytes>0,
             "physical scan receipts");
    }
    const auto& scan=profile.algebra.scans;
    std::cout<<"case "<<label<<" "<<expected<<" "<<marker(plan)<<" "<<marker(profile.plan)<<" "
        <<star(profile.plan)<<" "<<profile.bgp_subplans<<" "<<profile.bgp_rows<<" "
        <<profile.algebra.aggregate_input_rows<<" "<<profile.algebra.aggregate_groups<<" "
        <<scan.opens<<" "<<scan.rows<<" "<<scan.chunks<<" "<<scan.decoded_bytes<<" "
        <<scan.disk_reads<<" "<<scan.disk_hits<<" "<<profile.algebra.count_batches<<"\n";
}
void cancelled(const Store& store,const Query& q){
    std::stop_source stop;stop.request_stop();unsigned calls=0;bool rejected=false;
    try {store.select_parallel(q,[&](const auto&){++calls;},1,stop.get_token());}
    catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
    need(rejected&&calls==0,"pre-cancel must not emit");
    std::cout<<"cancel pre 0\n";
}
} // namespace
int main(){
    try {
        for(int o=0;o<4;++o){
            Fixture f(128,128,"mix",o);const auto s=f.store();
            for(bool reversed:{false,true}){
                lexical_bag(s,f,reversed);
                for(const std::string name:{"h","a","b"}){
                    std::string suffix=std::to_string(o)+"-"+std::to_string(reversed)+"-"+name;
                    check("parsed-"+suffix,s,count_query(f,"?"+name,reversed),f.oracle.size(),1,false,true);
                    check("direct-"+suffix,s,direct_query(f,name,reversed),f.oracle.size(),1,false,true);
                }
            }
        }
        for(const std::string shape:{"dense","sparse","disjoint","stream","equal"}){
            Fixture f(shape=="stream"?2050:128,shape=="stream"?130:128,shape,0);const auto s=f.store();
            lexical_bag(s,f);check(shape,s,count_query(f,"?a"),f.oracle.size(),1,false,true);
        }
        Fixture f(128,128,"mix",0);const auto s=f.store();const auto expected=f.oracle.size();
        check("star",s,count_query(f,"*"),expected);
        check("unbound",s,count_query(f,"?absent"),0);
        check("distinct",s,count_query(f,"DISTINCT ?a"),128);
        check("constant",s,count_query(f,"1"),expected);
        check("worker2",s,count_query(f,"?a"),expected,2);
        check("filter",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { "+f.where()+" FILTER(BOUND(?a)) }"),expected);
        check("limit",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { "+f.where()+" } LIMIT 1"),expected);
        check("group",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { "+f.where()+" } GROUP BY (1 AS ?key)"),expected);
        check("expr",s,count_query(f,"STR(?a)"),expected);
        check("optional",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs:p> ?a . OPTIONAL { ?h <urn:mcs:q> ?b . } }"),expected);
        check("same-predicate",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs:p> ?a . ?h <urn:mcs:p> ?b . }"),expected);
        check("missing",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs:p> ?a . ?h <urn:mcs:missing> ?b . }"),0);
        check("two-common",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs:p> ?a . ?h <urn:mcs:q> ?a . }"),0);
        check("repeated-endpoint",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs:p> ?h . ?h <urn:mcs:q> ?a . }"),0);
        check("disconnected",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs:p> ?a . ?r <urn:mcs:q> ?b . }"),128*128);
        check("fixed-endpoint",s,parse("SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs:p> <urn:mcs:a0> . ?h <urn:mcs:q> ?b . }"),8);
        check("variable-predicate",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { ?h ?p ?a . ?h <urn:mcs:q> ?b . }"),2*expected);
        check("distinct-star",s,count_query(f,"DISTINCT *"),expected);
        check("values",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { "+f.where()+" VALUES ?h { <urn:mcs:h0> } }"),64);
        check("select-distinct",s,parse("SELECT DISTINCT (COUNT(?a) AS ?n) WHERE { "+f.where()+" }"),expected);
        check("order",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { "+f.where()+" } ORDER BY ?n"),expected);
        check("having",s,parse("SELECT (COUNT(?a) AS ?n) WHERE { "+f.where()+" } HAVING (COUNT(?a) > 0)"),expected);
        for(unsigned n:{127U,2047U,2048U}){
            Fixture threshold(n==127?127:128,n==127?128:n,"sparse",0);
            const auto t=threshold.store();check("threshold-"+std::to_string(n),t,count_query(threshold,"?a"),threshold.oracle.size(),1,false,n==2047);
        }
        Dataset dataset(s);
        check("dataset-default",dataset,count_query(f,"?a"),expected,1,false,true);
        check("dataset-detail",dataset,count_query(f,"?a"),expected,1,true,false);
        dataset.add_graph("<urn:mcs:graph>",s);
        check("dataset-named",dataset,count_query(f,"?a"),expected);
        check("dataset-from",dataset,parse("SELECT (COUNT(?a) AS ?n) FROM <urn:mcs:graph> WHERE { "+f.where()+" }"),expected);
        {
            const std::filesystem::path dir="mcs-disk";
            need(std::filesystem::create_directory(dir),"fresh compact disk directory");
            struct Cleanup {std::filesystem::path path;~Cleanup(){std::error_code e;std::filesystem::remove_all(path,e);}} cleanup{dir};
            const auto diskpath=dir/"small.tb";
            s.save(diskpath);
            need(std::filesystem::file_size(diskpath)<65536,"compact disk under unchanged cap");
            {
                auto disk=Store::open_disk(diskpath,64*1024*1024);
                check("disk",disk,count_query(f,"?a"),expected);
            }
            Store::analyze(diskpath);
            auto analyzed=Store::open(diskpath);
            check("analyzed-resident",analyzed,count_query(f,"?a"),expected,1,false,true);
        }
        need(!std::filesystem::exists("mcs-disk"),"compact disk cleanup");
        cancelled(s,count_query(f,"?a"));
        std::cout<<"done\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
