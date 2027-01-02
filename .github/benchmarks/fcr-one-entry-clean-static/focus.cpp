// Compile-only exact FCR roster; no diagnostic hooks, no timing, no runnable native entry.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
namespace {
using triplebit::Store;
namespace fd { using Word=std::uint16_t; constexpr Word na=65535; }
using Row=std::array<fd::Word,4>;
using Pair=std::array<std::string,2>;
void need(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::string iri(std::string s){return "<urn:fcr:"+s+">";}
std::string a(unsigned i){return iri("a:"+std::to_string(i));}
std::string b(unsigned i){return iri("b:"+std::to_string(i));}
std::string c(unsigned i){return iri("c:"+std::to_string(i));}
std::string z(unsigned i,unsigned j){return iri("z:"+std::to_string(i)+":"+std::to_string(j));}
enum Kind:fd::Word{Missing=1,Positive=2,Alternating=3,Mixed=4,DatasetSuppressed=5,FilterFalse=6,InnerMixed=7};
struct Fixture {
    std::vector<std::string> terms{""};
    std::map<std::string,fd::Word,std::less<>> ids;
    std::array<fd::Word,4> pred{};
    std::ostringstream input;
    std::vector<Row> expected;
    unsigned rows=0;
    fd::Word intern(const std::string& name){
        if(const auto it=ids.find(name);it!=ids.end())return it->second;
        need(terms.size()<=fd::na,"term id overflow");
        const auto id=static_cast<fd::Word>(terms.size());
        terms.push_back(name);ids.emplace(name,id);return id;
    }
    fd::Word lookup(std::string_view name)const{
        const auto it=ids.find(name);need(it!=ids.end(),"lexical term outside fixture");return it->second;
    }
    void add(const Pair& pair,unsigned i){
        constexpr std::array<const char*,4> pn{"p","q","r","l"};
        const auto p=iri(pn[i]);intern(pair[0]);pred[i]=intern(p);intern(pair[1]);
        input<<pair[0]<<' '<<p<<' '<<pair[1]<<" .\n";++rows;
    }
    Fixture(unsigned f,Kind kind){
        const Kind graph_kind=kind==DatasetSuppressed?Missing:kind==FilterFalse?Positive:kind;
        std::array<std::vector<Pair>,4> patterns;
        patterns[0]={{a(1),b(1)},{a(2),b(2)}};
        patterns[1]={{a(1),c(1)},{a(2),c(2)}};
        if(graph_kind==Positive)patterns[2]={{b(1),c(1)},{b(2),c(2)}};
        else if(graph_kind==Mixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(2),c(2)}};
        else if(graph_kind==InnerMixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(1),c(1)}};
        else patterns[2]={{b(1),c(2)},{b(2),c(1)}};
        if(graph_kind==Alternating){
            patterns[1].push_back({a(1),c(3)});patterns[1].push_back({a(2),c(4)});
            patterns[2].push_back({b(1),c(4)});patterns[2].push_back({b(2),c(3)});
        }
        for(unsigned i=1;i<=2;++i)for(unsigned j=0;j<f;++j)patterns[3].push_back({a(i),z(i,j)});
        for(unsigned i=0;i<3;++i)while(patterns[i].size()<2*f+2+i){
            const auto n=std::to_string(patterns[i].size()),p=std::to_string(i);
            patterns[i].push_back({iri("decoy:s:"+p+":"+n),iri("decoy:o:"+p+":"+n)});
        }
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        need(rows==8*f+9&&terms.size()<=fd::na,"fixture row/term count");
        if(kind==Positive||kind==Mixed||kind==InnerMixed){
            for(unsigned i=kind==Mixed?2:1;i<=(kind==InnerMixed?1:2);++i)for(unsigned j=0;j<f;++j)
                expected.push_back({lookup(a(i)),lookup(b(i)),lookup(c(i)),lookup(z(i,j))});
        }
    }
    explicit Fixture(const std::array<std::vector<Pair>,4>& patterns,const std::vector<std::array<std::string,4>>& output){
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        for(const auto& row:output)expected.push_back({lookup(row[0]),lookup(row[1]),lookup(row[2]),lookup(row[3])});
    }
};

triplebit::Query query(std::string text){
    std::istringstream in(text);return triplebit::parse_query(in);
}
std::string plain(std::string projection="?a ?b ?c ?z",std::string r="r",std::string suffix=""){
    return "SELECT "+projection+" WHERE { ?a <urn:fcr:p> ?b . ?a <urn:fcr:q> ?c . ?b <urn:fcr:"+r+"> ?c . ?a <urn:fcr:l> ?z . } "+suffix;
}
Store make_store(const Fixture& fixture){
    std::istringstream in(fixture.input.str());
    auto store=Store::build(in);need(store.size()==fixture.rows,"actual fixture graph rows");
    return store;
}
using Emit=std::function<void(const Store::Row&)>;
struct Exact {
    const Fixture& fixture;std::size_t called=0;
    void operator()(const Store::Row& row){
        need(called<fixture.expected.size()&&row.size()==4,"exact row count/width");
        for(std::size_t i=0;i<4;++i)need(row[i]==fixture.terms[fixture.expected[called][i]],"exact lexical row");
        ++called;
    }
};
void base(unsigned f,Kind kind){
    Fixture fixture(f,kind);auto store=make_store(fixture);
    auto q=query(kind==FilterFalse?plain().substr(0,plain().size()-2)+" FILTER(false) }":plain());
    Exact emit{fixture};
    if(kind==DatasetSuppressed){triplebit::Dataset dataset(std::move(store));dataset.select(q,[&](const Store::Row& row){emit(row);},1);}
    else store.select(q,[&](const Store::Row& row){emit(row);});
    need(emit.called==fixture.expected.size(),"baseline exact count");
}
struct Deliberate final:std::exception {const char* what()const noexcept override{return "FCR deliberate callback";}};
}
// External linkage preserves the complete callsites at O3, but the main never calls it.
// B is exactly the original analyzed resident route, supplied by a caller; no private
// diagnostic factory or persistence is introduced. This is not a runnable benchmark.
void fcr_compile_roster(Store& analyzed){
    for(unsigned f:{16U,64U,256U})for(Kind kind:{Missing,Positive,Alternating,Mixed})base(f,kind);
    base(16,DatasetSuppressed);base(16,FilterFalse);
    for(unsigned id=1;id<=5;++id){
        Fixture fixture(16,id==4?Positive:Missing);
        auto store=make_store(fixture);auto q=query(id==3?plain("?b ?a ?c ?z"):id==4?plain("?a ?b ?c ?z","r","LIMIT 1"):id==5?plain("?a ?b ?c ?z","missing"):plain());
        Exact emit{fixture};
        if(id==1)store.select_parallel(q,[&](const Store::Row& row){emit(row);},1);
        else if(id==2){need(analyzed.size()==fixture.rows,"caller supplied exact analyzed resident fixture");analyzed.select(q,[&](const Store::Row& row){emit(row);});}
        else store.select(q,[&](const Store::Row& row){emit(row);});
        need(emit.called==(id==4?1U:0U),"exact control count");
    }
    {
        const std::string z0=iri("z:s");
        const std::array<std::vector<Pair>,4> edges{{
            {{a(1),b(2)},{a(1),b(3)},{a(2),b(2)}},
            {{a(1),c(2)},{a(2),c(1)},{a(2),c(2)},{a(3),c(3)}},
            {{b(1),c(2)},{b(1),c(3)},{b(2),c(1)},{b(2),c(3)},{b(3),c(2)}},
            {{a(1),z0},{a(2),z0},{a(3),z0}}
        }};
        Fixture fixture(edges,{{a(1),b(3),c(2),z0},{a(2),b(2),c(1),z0}});
        auto store=make_store(fixture);auto q=query(plain());Exact emit{fixture};
        store.select(q,[&](const Store::Row& row){emit(row);});need(emit.called==2,"wrong-final exact count");
    }
    {
        Fixture positive(1,Mixed),missing(16,Missing);
        auto old=make_store(positive);auto fresh=make_store(missing);auto q=query(plain());Exact first{positive},again{positive},negative{missing};bool caught=false;
        try{old.select(q,[&](const Store::Row& row){first(row);throw Deliberate{};});}
        catch(const Deliberate& e){need(std::string_view(e.what())=="FCR deliberate callback","exact deliberate exception");caught=true;}
        need(caught&&first.called==1,"throw closure");
        old.select(q,[&](const Store::Row& row){again(row);});fresh.select(q,[&](const Store::Row& row){negative(row);});
        need(again.called==1&&negative.called==0,"same old and distinct fresh complete rechecks");
    }
    {
        Fixture old_fixture(1,Mixed),inner_fixture(1,InnerMixed);
        auto old=make_store(old_fixture);auto inner=make_store(inner_fixture);auto q=query(plain());Exact outer{old_fixture},nested{inner_fixture};
        old.select(q,[&](const Store::Row& row){outer(row);need(outer.called==1,"single outer reentry");inner.select(q,[&](const Store::Row& inner_row){nested(inner_row);});});
        need(outer.called==1&&nested.called==1,"nested exact callbacks");
    }
}
int main(){return 125;}
