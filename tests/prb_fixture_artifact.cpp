// Distinct prebuilt fixture artifact correctness; not guard or timing qualification.
#include "triplebit.hpp"


#include <algorithm>
#include <array>
#include <cstdlib>
#include <filesystem>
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
struct Temp { std::filesystem::path dir; bool generate; };
bool creating=false;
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
Store analyzed(const std::filesystem::path& path,const Triples& data){
    std::ostringstream raw;std::set<std::string> predicates;for(const auto& t:data){raw<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";predicates.insert(t[1]);}
    require(std::set<Triple>(data.begin(),data.end()).size()==data.size(),"fixture duplicate triple");
    if(creating){
        require(!std::filesystem::exists(path),"fresh snapshot");
        std::istringstream src(raw.str());Store::build(src).save(path);
        require(Store::analyze(path)==predicates.size(),"analyzed predicate count");
    }
    auto result=Store::open(path);
    require(result.size()==data.size(),"resident exact cardinality");
    const auto all=direct(result,parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"));
    Rows expected;for(const auto& t:data)expected.push_back({t[0],t[1],t[2]});
    require(sorted(all)==sorted(expected),"complete reopened lexical triples");
    std::cout<<"PRB_FIXTURE "<<path.stem().string()<<' '<<hex(raw.str())<<' '<<data.size()<<' '<<predicates.size()<<'\n';
    for(const auto& p:predicates){
        const auto plan=result.explain(parse("SELECT ?s ?o WHERE { ?s "+p+" ?o . }"),1);
        require(plan.patterns.size()==1,"exact statistics pattern");
        const auto& native=plan.patterns.front();
        require(native.subjects.has_value() && native.objects.has_value(),"actual analyzed statistics");
        std::map<std::string,std::size_t> so,os;std::size_t rows=0,sp=0,op=0;
        for(const auto& t:data)if(t[1]==p){++rows;sp=std::max(sp,++so[t[0]]);op=std::max(op,++os[t[2]]);}
        require(native.estimated_rows==rows && native.subjects->distinct==so.size() && native.subjects->peak==sp &&
            native.objects->distinct==os.size() && native.objects->peak==op,"exact analyzed endpoint stats");
        std::cout<<"PRB_STATS "<<path.stem().string()<<' '<<hex(p)<<' '<<rows<<' '<<so.size()<<' '<<sp<<' '<<os.size()<<' '<<op<<'\n';
    }
    return result;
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
void graph_shapes(Temp& temp){
    for(std::size_t n:{2u,4u,8u,16u,32u}){
        Triples data;for(std::size_t i=0;i<n;++i)triple(data,"s",index("p",i),index("o",i));
        const auto store=analyzed(temp.dir/(index("star",n)+".tb"),data);
        auto q=parse("SELECT ?s WHERE { "+patterns(n)+" }");
        equal_case(store,data,index("star",n),q);
        auto many=q;
        many.projection.assign(n==32?96:n,"s");
        equal_case(store,data,index("projection",n),many);
        if(n==2)equal_case(store,data,"star_select_all",parse("SELECT * WHERE { "+patterns(n)+" }"));
        auto missing=q;missing.patterns.back().predicate.text=term("missing");
        equal_case(store,data,index("missing",n),missing);
        Triples disjoint=data;disjoint.back()[0]=term("other");
        const auto d=analyzed(temp.dir/(index("disjoint",n)+".tb"),disjoint);
        equal_case(d,disjoint,index("disjoint",n),q);
    }
    for(std::size_t n:{2u,8u,16u}){
        Triples data;for(std::size_t i=0;i<n;++i)triple(data,index("node",i),index("p",i),index("node",i+1));
        const auto store=analyzed(temp.dir/(index("chain",n)+".tb"),data);
        equal_case(store,data,index("chain",n),parse("SELECT ?v0 ?v"+std::to_string(n)+" WHERE { "+patterns(n,true)+" }"));
    }
    Triples data;triple(data,"s0","p0","a");triple(data,"s0","p0","b");triple(data,"s0","p1","c");triple(data,"s1","p0","b");triple(data,"s1","p1","d");
    const auto balanced=analyzed(temp.dir/"balanced.tb",data);
    auto two=parse("SELECT ?s WHERE { "+patterns(2)+" }");equal_case(balanced,data,"balanced_duplicate",two);
    auto terms=parse("SELECT ?s ?v0 ?v1 WHERE { "+patterns(2)+" }");equal_case(balanced,data,"balanced_terms",terms);
    Triples skew;triple(skew,"s","p1","only");for(std::size_t i=0;i<32;++i)triple(skew,"s","p0",index("o",i));
    const auto sk=analyzed(temp.dir/"skew.tb",skew);equal_case(sk,skew,"skew_duplicate",two);equal_case(sk,skew,"skew_terms",terms);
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
    const auto disk=Store::open_disk(temp.dir/"balanced.tb",1024*1024);
    control(disk,"disk",two,oracle(data,two));
}
}
int main(int argc,char** argv){
    require(argc==3,"exact usage");
    const std::string phase=argv[1];require(phase=="create" || phase=="verify","phase");
    const std::filesystem::path dir=argv[2];
    require(dir.is_absolute() && std::filesystem::is_directory(dir) &&
        !std::filesystem::is_symlink(dir) && std::filesystem::canonical(dir)==dir,"owned canonical fixture root");
    creating=phase=="create";
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    require(!creating,"only OFF creates common fixture bytes");
#endif
    Temp temp{dir,creating};graph_shapes(temp);
    std::cout<<"PRB_FIXTURE_CORRECTNESS "<<phase<<" PASS\n";
}
