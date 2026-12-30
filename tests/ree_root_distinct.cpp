#include "query/ree_test.hpp"
#include "storage/memory_session.hpp"
#include <triplebit.hpp>
#include <array>
#include <filesystem>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
using triplebit::Store;using triplebit::Query;using triplebit::Dataset;
namespace diag=triplebit::detail::ree_test;
using Row=std::array<std::string,3>;using RDF=std::set<Row>;
using Bag=std::vector<std::vector<std::string>>;
using Answers=std::set<std::string>;
void need(bool x,const char* msg){if(!x)throw std::runtime_error(msg);}
std::string term(const std::string& tag,unsigned i){return "<urn:ree:"+tag+std::to_string(i)+">";}
std::string pred(unsigned i){return term("p",i);}
Store build(const RDF& rdf){std::ostringstream nt;for(const auto&r:rdf)nt<<r[0]<<" "<<r[1]<<" "<<r[2]<<" .\n";std::istringstream in(nt.str());return Store::build(in);}
Query parse(std::string text){std::istringstream in(std::move(text));return triplebit::parse_query(in);}
Query::Term var(const std::string& name){return {true,name};}
Query::Pattern edge(std::string a,unsigned p,std::string b){return {var(a),{false,pred(p)},var(b)};}
Query direct(std::vector<Query::Pattern> edges){Query q;q.distinct=true;q.projection={"root"};q.patterns=std::move(edges);return q;}
std::string syntax(const Query& q){
    std::string t="SELECT DISTINCT ?root WHERE { ";
    for(const auto& e:q.patterns)t+="?"+e.subject.text+" "+e.predicate.text+" ?"+e.object.text+" . ";
    return t+"}";
}
Bag collect(const Store&s,const Query&q,unsigned workers=1){Bag out;s.select_parallel(q,[&](const Store::Row&r){out.emplace_back(r.begin(),r.end());},workers);return out;}
Bag profile(const Store&s,const Query&q,unsigned workers=1){Bag out;(void)s.profile(q,[&](const Store::Row&r){out.emplace_back(r.begin(),r.end());},workers);return out;}
Answers uniq(const Bag& rows){Answers a;for(const auto&r:rows)need(r.size()==1&&a.insert(r[0]).second,"exact single-column distinct result");return a;}
// Independent ordinary relational bag enumeration over lexical terms, not
// the production support/intersection algorithm. The test index is only for
// selecting the exact relevant RDF relation under already bound variables.
struct Brute {
    using Ref=const Row*;
    using Key=std::pair<std::string,std::string>;
    std::map<std::string,std::vector<Ref>> relation;
    std::map<Key,std::vector<Ref>> subjects,objects;
    explicit Brute(const RDF& rdf){for(const auto& t:rdf){relation[t[1]].push_back(&t);subjects[{t[1],t[0]}].push_back(&t);objects[{t[1],t[2]}].push_back(&t);}}
    using Binding=std::map<std::string,std::string>;
    Answers roots;std::uint64_t solutions=0;
    void visit(const Query&q,unsigned at,const Binding& b){
        if(at==q.patterns.size()){++solutions;roots.insert(b.at("root"));return;}
        const auto&e=q.patterns[at];const std::vector<Ref>* rows=nullptr;
        const auto a=b.find(e.subject.text),z=b.find(e.object.text);
        if(a!=b.end()){auto i=subjects.find({e.predicate.text,a->second});if(i!=subjects.end())rows=&i->second;}
        else if(z!=b.end()){auto i=objects.find({e.predicate.text,z->second});if(i!=objects.end())rows=&i->second;}
        else {auto i=relation.find(e.predicate.text);if(i!=relation.end())rows=&i->second;}
        if(!rows)return;
        for(const auto* r:*rows){
            if((a!=b.end()&&a->second!=(*r)[0])||(z!=b.end()&&z->second!=(*r)[2]))continue;
            Binding next=b;
            auto [s,ns]=next.try_emplace(e.subject.text,(*r)[0]);if(s->second!=(*r)[0])continue;
            auto [o,no]=next.try_emplace(e.object.text,(*r)[2]);if(o->second!=(*r)[2])continue;
            visit(q,at+1,next);
        }
    }
};
enum class Expected {Fast,Shape,Structural,Sample,Cap,Wide,Bound,Incidence,Untouched};
void counters(const char* label,Expected expected,const Answers& want,std::uint64_t bag){
#if defined(TRIPLEBIT_PRIVATE_REE_ROOT_DISTINCT) && defined(TRIPLEBIT_REE_WORK_COUNTERS)
    const auto w=diag::read();
    if(expected==Expected::Fast)need(w.attempted==1&&w.admitted==1&&w.completed==1&&!w.fallback&&w.emitted==want.size()&&w.sample_rows>0&&w.max_support_ids<=4096&&w.scan_rows+w.sample_rows<=262144&&w.degree_probes<=32768,"REE positive exact admission and bounded work");
    else if(expected==Expected::Untouched)need(!w.attempted&&!w.completed&&!w.emitted,"ordinary path untouched");
    else{
        need(w.attempted==1&&w.fallback==1&&!w.completed&&!w.emitted,"exact no-partial fallback");
        switch(expected){
            case Expected::Shape:need(w.shape_reject==1,"shape fallback");break;
            case Expected::Structural:need(w.shape_reject==1&&!w.metadata_lookups&&!w.sample_rows&&!w.degree_probes&&!w.group_probes,"structural reject before metadata/sample");break;
            case Expected::Incidence:need(w.incidence_bound_reject==1&&w.metadata_lookups>=2&&!w.admitted&&!w.sample_rows&&!w.scan_rows&&!w.degree_probes&&!w.group_probes&&!w.support_membership&&!w.max_support_ids,"exact incidence bound rejection before sample/probes/support");break;
            case Expected::Sample:need(w.sample_reject==1&&!w.admitted,"sample fallback");break;
            case Expected::Cap:need(w.cap_reject==1,"cap fallback");break;
            case Expected::Wide:need(w.wide_reject==1,"wide posting fallback");break;
            case Expected::Bound:need(w.driver_bound_reject==1&&!w.admitted&&!w.sample_rows&&!w.scan_rows&&!w.degree_probes&&!w.group_probes&&!w.support_membership&&!w.max_support_ids,"exact early driver-bound fallback with zero scan/probe/support allocation work");break;
            default:break;
        }
    }
    std::cout<<"REE case="<<label<<" bag="<<bag<<" roots="<<want.size()<<" admitted="<<w.admitted<<" completed="<<w.completed<<" sample="<<w.sample_rows<<" scans="<<w.scan_rows<<" degrees="<<w.degree_probes<<" groups="<<w.group_probes<<" membership="<<w.support_membership<<" peak="<<w.max_support_ids<<" fallback="<<w.fallback<<" bound="<<w.driver_bound_reject<<" incidence="<<w.incidence_bound_reject<<" metadata="<<w.metadata_lookups<<"\n";
#else
    (void)expected;const auto w=diag::read();need(!w.attempted&&!w.completed&&!w.emitted,"OFF exact");
    std::cout<<"REE off case="<<label<<" bag="<<bag<<" roots="<<want.size()<<"\n";
#endif
}
void exact(const char* label,const RDF&rdf,const Store&s,const Query&q,Expected expect){
    Brute brute(rdf);brute.visit(q,0,{});
    for(const auto& p:{q,parse(syntax(q))}){
        need(!p.group&&p.patterns.size()==q.patterns.size(),"parser normal plain BGP");
        diag::reset();need(uniq(collect(s,p))==brute.roots,"exact lexical brute bag-to-set");counters(label,expect,brute.roots,brute.solutions);
        diag::reset();need(uniq(profile(s,p))==brute.roots,"exact ordinary profile set");counters("profile-fallback",Expected::Untouched,brute.roots,brute.solutions);
    }
}
RDF fixture(unsigned roots=16,unsigned fan=4,bool wide=false){
    RDF x;for(unsigned r=0;r<roots;++r){
        const auto h=term("h",r);
        for(unsigned k=0;k<fan;++k){x.insert({h,pred(0),term("a",k)});x.insert({term("b",k),pred(1),h});}
        if(wide)for(unsigned k=20;k<28;++k)x.insert({h,pred(k),term("extra",0)});
    }
    return x;
}
std::vector<Query::Pattern> star(){return {edge("root",0,"a"),edge("b",1,"root")};}
void positive(){
    auto rdf=fixture();const auto s=build(rdf);exact("both-orientations",rdf,s,direct(star()),Expected::Fast);
    exact("repeated-predicate-leaves",rdf,s,direct({edge("root",0,"a"),edge("root",0,"b")}),Expected::Fast);
    // RDF terms can occupy several distinct variable slots. An exact tree
    // does not assert inequality between variables.
    for(unsigned i=0;i<16;++i){const auto h=term("h",i);rdf.insert({h,pred(0),h});rdf.insert({h,pred(1),h});}
    exact("coincident-values",rdf,build(rdf),direct(star()),Expected::Fast);
    rdf=fixture();
    for(unsigned a=0;a<2;++a)for(unsigned k=0;k<4;++k){
        rdf.insert({term("a",a),pred(2),term("c",k)});rdf.insert({term("d",k),pred(3),term("a",a)});
        rdf.insert({term("c",k),pred(4),term("e",a)});rdf.insert({term("b",a),pred(5),term("f",k)});
    }
    auto tree=star();tree.push_back(edge("a",2,"c"));tree.push_back(edge("d",3,"a"));tree.push_back(edge("c",4,"e"));tree.push_back(edge("b",5,"f"));
    auto t=build(rdf);
    for(unsigned e=3;e<=6;++e){std::vector<Query::Pattern> prefix(tree.begin(),tree.begin()+e);exact("rooted-tree",rdf,t,direct(prefix),Expected::Fast);}
    // Internal peer intersection: two non-leaf root branches, no leaf count
    // shortcut can incorrectly use unconstrained degree for either branch.
    exact("internal-peer-intersection",rdf,t,direct({tree[0],tree[1],tree[2],tree[5]}),Expected::Fast);
    auto late=rdf;for(unsigned a=0;a<2;++a)for(unsigned k=20;k<28;++k)
        late.insert({term("extra",k),pred(k),term("a",a)});
    exact("late-wide-posting",late,build(late),direct({tree[0],tree[1],tree[2],tree[3]}),Expected::Wide);
    auto q=direct({tree[0],tree[1],tree[2]});
    RDF no=fixture();no.insert({term("unrelated",0),pred(2),term("c",0)});
    exact("no-complete-tree-witness",no,build(no),q,Expected::Fast);
}
void fallback(){
    auto rdf=fixture();auto s=build(rdf);auto q=direct(star());
    auto low=fixture(16,1);exact("low-fanout",low,build(low),q,Expected::Incidence);
    auto wide=fixture(16,4,true);exact("wide-WAH-posting",wide,build(wide),q,Expected::Wide);
    auto cap=fixture(4097,4);exact("support-cap",cap,build(cap),q,Expected::Bound);
    exact("parallel-repeated-edge",rdf,s,direct({edge("root",0,"a"),edge("root",0,"a")}),Expected::Structural);
    exact("root-leaf",rdf,s,direct({edge("root",0,"a"),edge("a",0,"b")}),Expected::Structural);
    exact("missing-predicate",rdf,s,direct({star()[0],edge("root",99,"b")}),Expected::Shape);
    exact("self-edge",rdf,s,direct({star()[0],edge("root",0,"root")}),Expected::Structural);
    exact("cycle",rdf,s,direct({star()[0],star()[1],edge("a",0,"b")}),Expected::Structural);
    exact("disconnected",rdf,s,direct({star()[0],edge("other",1,"b")}),Expected::Structural);
    diag::reset();need(uniq(collect(s,q,2))==uniq(profile(s,q,2)),"parallel fallback");counters("parallel",Expected::Untouched,{},0);
    Query grouped=q;auto explicit_group=std::make_shared<Query::Group>();
    for(const auto& p:q.patterns){Query::Step step;step.pattern=p;explicit_group->steps.push_back(std::move(step));}
    grouped.patterns.clear();grouped.group=explicit_group;
    diag::reset();need(uniq(collect(s,grouped))==uniq(profile(s,grouped)),"explicit group fallback");counters("explicit-group",Expected::Untouched,{},0);
    auto varpred=parse("SELECT DISTINCT ?root WHERE { ?root ?p ?a . ?b <urn:ree:p1> ?root }");
    diag::reset();need(uniq(collect(s,varpred))==uniq(profile(s,varpred)),"variable predicate fallback");counters("variable-predicate",Expected::Shape,{},0);
    for(const auto& sql:std::array<std::string,8>{
        "SELECT ?root WHERE { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root }",
        "SELECT DISTINCT ?root ?a WHERE { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root }",
        "SELECT DISTINCT ?root WHERE { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root FILTER(?a=?b) }",
        "SELECT DISTINCT ?root WHERE { ?root <urn:ree:p0> ?a OPTIONAL { ?b <urn:ree:p1> ?root } }",
        "SELECT DISTINCT ?root WHERE { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root } ORDER BY ?root",
        "SELECT DISTINCT ?root WHERE { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root } LIMIT 3",
        "SELECT DISTINCT ?root WHERE { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root } OFFSET 2",
        "SELECT DISTINCT (?root AS ?alias) WHERE { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root }"}){
        auto p=parse(sql);diag::reset();need(collect(s,p)==profile(s,p),"unchanged ordinary ordered/shape semantics");counters("modifier-fallback",Expected::Untouched,{},0);
    }
    Dataset ds(s);ds.add_graph(term("graph",0),s);
    auto g=parse("SELECT DISTINCT ?root WHERE { GRAPH <urn:ree:graph0> { ?root <urn:ree:p0> ?a . ?b <urn:ree:p1> ?root } }");
    Bag rows;diag::reset();ds.select(g,[&](const Store::Row&r){rows.emplace_back(r.begin(),r.end());});need(uniq(rows).size()==16,"named graph exact fallback");counters("named-graph",Expected::Untouched,{},0);
}
struct Temp {
    std::filesystem::path path;
    Temp(){for(unsigned i=0;i<256;++i){auto p=std::filesystem::temp_directory_path()/("triplebit-ree-test-"+std::to_string(i));if(std::filesystem::create_directory(p)){path=p;return;}}throw std::runtime_error("temp dir");}
    ~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}
};
void driver_bound(){
    auto q=direct(star());
    // Exactly distinct root keys: low fanout keeps ordinary for <=4096,
    // but the candidate rejects >4096 before even the root sample.
    for(unsigned n:{4095u,4096u,4097u}){
        auto rdf=fixture(n,1);
        exact(n==4095?"distinct-driver-4095":n==4096?"distinct-driver-4096":"distinct-driver-4097",
              rdf,build(rdf),q,n>4096?Expected::Bound:Expected::Sample);
    }
    auto under=fixture(1023,4);
    for(unsigned k=0;k<3;++k){
        under.insert({term("h",1023),pred(0),term("a",k)});
        under.insert({term("b",k),pred(1),term("h",1023)});
    }
    exact("branching-driver-4095",under,build(under),q,Expected::Fast);
    auto boundary=fixture(1024,4);
    exact("branching-driver-4096",boundary,build(boundary),q,Expected::Fast);
    boundary.insert({term("h",0),pred(0),term("a",4)});
    boundary.insert({term("b",4),pred(1),term("h",0)});
    exact("duplicated-driver-4097",boundary,build(boundary),q,Expected::Bound);
    // Only the actual minimum driver is used for the bound. A large
    // non-driver peer does not itself consume root support capacity.
    auto unequal=fixture();
    for(unsigned k=0;k<4097-64;++k)unequal.insert({term("peer",k),pred(1),term("h",k%16)});
    exact("large-nondriver-peer",unequal,build(unequal),q,Expected::Fast);
    auto internal=fixture();
    for(unsigned k=0;k<4;++k)internal.insert({term("a",k),pred(2),term("child",k)});
    for(unsigned k=0;k<4093;++k)internal.insert({term("unrelated",k),pred(2),term("child",0)});
    exact("internal-driver-4097",internal,build(internal),direct({star()[0],star()[1],edge("a",2,"c")}),Expected::Bound);
}
void root_incidence(){
    auto q=direct(star());
    auto at=fixture(8,4); // 32 + 32 rows, exactly 16 incidence slots.
    exact("incidence-exact-16",at,build(at),q,Expected::Fast);
    auto under=at;under.erase({term("h",0),pred(0),term("a",0)});
    exact("incidence-exact-15",under,build(under),q,Expected::Incidence);
    // Large row counts are not sufficient: all roots have low degree.
    auto spread=fixture(32,1);
    exact("incidence-passes-sampling-rejects",spread,build(spread),q,Expected::Sample);
    // A third sparse driver must not block another TWO high edges. The
    // old sample observes eight distinct keys through that driver.
    auto third=at;
    for(unsigned r=0;r<8;++r)third.insert({term("h",r),pred(2),term("third",r)});
    auto three=direct({star()[0],star()[1],edge("root",2,"c")});
    exact("incidence-three-with-sparse-driver",third,build(third),three,Expected::Fast);
    third.erase({term("h",0),pred(2),term("third",0)});
    exact("incidence-driver-seven",third,build(third),three,Expected::Incidence);
    // Same predicate twice, different leaf variables: each logical edge
    // may contribute independently to a qualifying root.
    auto repeated=direct({edge("root",0,"a"),edge("root",0,"b")});
    exact("incidence-repeated-predicate-32",at,build(at),repeated,Expected::Fast);
    exact("incidence-repeated-predicate-31",under,build(under),repeated,Expected::Incidence);
    // Nonempty ordinary controls matching the actual timing shape.
    auto controls=fixture();
    for(unsigned i=0;i<4;++i)controls.insert({term("a",i),pred(2),term("b",i)});
    const auto ctrl=build(controls);
    exact("incidence-root-leaf-nonempty",controls,ctrl,
          direct({star()[0],edge("a",2,"b")}),Expected::Structural);
    exact("incidence-cycle-nonempty",controls,ctrl,
          direct({star()[0],star()[1],edge("a",2,"b")}),Expected::Structural);
    exact("incidence-repeated-edge-nonempty",controls,ctrl,
          direct({star()[0],star()[0]}),Expected::Structural);
    exact("incidence-invalid-shape-missing-predicate",controls,ctrl,
          direct({edge("root",99,"a"),edge("a",2,"b")}),Expected::Structural);
    // Eight qualifying keys may have different pairs of high edges.
    RDF distributed;
    for(unsigned r=0;r<8;++r)for(unsigned p=0;p<3;++p){
        unsigned fan=(r%3==p)?1:4;
        for(unsigned k=0;k<fan;++k)distributed.insert({term("h",r),pred(p),term("distributed",k)});
    }
    exact("incidence-rotating-high-edge-pairs",distributed,build(distributed),
          direct({edge("root",0,"a"),edge("root",1,"b"),edge("root",2,"c")}),Expected::Fast);
}
void lifetime(){
    auto rdf=fixture();const auto old=build(rdf);auto q=direct(star());
    std::istringstream in("DELETE DATA { <urn:ree:h0> <urn:ree:p0> <urn:ree:a0> . }");
    auto changed=triplebit::experimental::MemorySession::stage(old,in,{});
    need(changed.changes.deleted==1&&!changed.changes.inserted,"exact changed generation");
    auto next=rdf;next.erase({term("h",0),pred(0),term("a",0)});
    exact("old-generation",rdf,old,q,Expected::Fast);exact("new-generation",next,changed.store,q,Expected::Fast);
    // On the combo build this single-predicate private changed snapshot
    // meets the existing frozen endpoint policy (4096 rows and >=4096
    // directional keys), exercising the Graph::posting owner lookup.
    RDF one;for(unsigned i=0;i<1024;++i)for(unsigned j=0;j<4;++j)
        one.insert({term("h",i),pred(0),term("x",i*4+j)});
    auto initial=build(one);std::istringstream add("INSERT DATA { <urn:ree:h0> <urn:ree:p0> <urn:ree:x4> . }");
    auto frozen=triplebit::experimental::MemorySession::stage(initial,add,{});
    need(frozen.changes.inserted==1&&!frozen.changes.deleted,"single predicate changed stage");
    one.insert({term("h",0),pred(0),term("x",4)});
    auto frozen_query=direct({edge("root",0,"a"),edge("root",0,"b")});
    exact("frozen-eligible-driver-4097",one,frozen.store,frozen_query,Expected::Bound);
    std::istringstream remove("DELETE DATA { <urn:ree:h0> <urn:ree:p0> <urn:ree:x4> . }");
    auto small=triplebit::experimental::MemorySession::stage(frozen.store,remove,{});
    need(small.changes.deleted==1&&!small.changes.inserted,"exact 4096 changed generation");
    auto retained=one;one.erase({term("h",0),pred(0),term("x",4)});
    exact("frozen-eligible-driver-4096",one,small.store,frozen_query,Expected::Fast);
    exact("frozen-old-generation-4097",retained,frozen.store,frozen_query,Expected::Bound);
    Temp tmp;auto path=tmp.path/"graph.tb";old.save(path);const auto disk=Store::open_disk(path,2*1024*1024);
    exact("disk-ordinary",rdf,disk,q,Expected::Untouched);
    std::stop_source cancelled;cancelled.request_stop();unsigned emitted=0;bool stopped=false;
    try{old.select_parallel(q,[&](const Store::Row&){++emitted;},1,cancelled.get_token());}catch(const std::runtime_error&e){stopped=std::string(e.what())=="query cancelled";}
    need(stopped&&!emitted,"cancelled before output");
    std::stop_source mid;stopped=false;emitted=0;
    try{old.select_parallel(q,[&](const Store::Row&){++emitted;mid.request_stop();},1,mid.get_token());}catch(const std::runtime_error&e){stopped=std::string(e.what())=="query cancelled";}
    need(stopped&&emitted==1,"cancelled after exactly one callback");
}
int main(){try{positive();fallback();driver_bound();root_incidence();lifetime();std::cout<<"PASS REE lexical brute bag-to-set, scope, cap, exact profiles and cancellation\n";return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
