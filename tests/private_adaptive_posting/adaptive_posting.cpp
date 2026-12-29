// Validation-only oracle for eager both-bound variable predicate access.
#include "storage/graph.hpp"
#include <algorithm>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace triplebit::detail {
struct AdaptivePostingTestAccess {
    static bool gate(const Graph::Cursor& cursor) {
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_MERGE
        return cursor.merge_postings;
#else
        (void)cursor;
        return false;
#endif
    }
    static std::size_t compressed(const Graph::Cursor& cursor) {
        return cursor.other == nullptr ? 0 : cursor.other->bits.size();
    }
    static std::size_t small(const Graph::Cursor& cursor) {
        return cursor.candidates == nullptr ? 0 : cursor.candidates->size();
    }
    static std::size_t large(const Graph::Cursor& cursor) {
        return cursor.other == nullptr ? 0 : cursor.other->size();
    }
    static bool reversed(const Graph::Cursor& cursor) { return cursor.reversed; }
};
}
namespace {
using triplebit::Id;
using triplebit::detail::Triple;
using triplebit::detail::Graph;
using triplebit::detail::AdaptivePostingTestAccess;
using Row=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Row>;
void require(bool ok,const char* reason){if(!ok)throw std::runtime_error(reason);}
std::string iri(const std::string& p,std::size_t i){return "<urn:"+p+":"+std::to_string(i)+">";}
const std::string S="<urn:s>",O="<urn:o>";
struct Fixture {
    Rows rows;
    std::ostringstream text;
    void add(const std::string& s,const std::string& p,const std::string& o){
        rows.emplace(s,p,o);text<<s<<" "<<p<<" "<<o<<" .\n";
    }
    Graph graph() const {std::istringstream in(text.str());return Graph::build(in);}
};
Fixture fixture(std::size_t ns,std::size_t no,std::size_t start_other,bool packed,bool drop_first) {
    Fixture f;
    const auto n=std::max(ns,start_other+no);
    for(std::size_t i=0;i<n;++i){
        f.add("<urn:dummy:s>",iri("p",i),"<urn:dummy:o>");
        if(!packed){
            f.add(iri("f1s",i),iri("f1p",i),iri("f1o",i));
            f.add(iri("f2s",i),iri("f2p",i),iri("f2o",i));
        }
    }
    for(std::size_t i=0;i<ns;++i){
        f.add(S,iri("p",i),iri("out",i));
        if(i%3==0)f.add(S,iri("p",i),"<urn:extra:o>");
    }
    for(std::size_t i=start_other;i<start_other+no;++i){
        f.add(iri("in",i),iri("p",i),O);
        if(i%3==1)f.add("<urn:extra:s>",iri("p",i),O);
        if(i<ns&&i%2==0&&(!drop_first||i))f.add(S,iri("p",i),O);
    }
    return f;
}
void check(Graph::Cursor& cursor,const Graph& graph,const Rows& rows,
           const std::string& s,const std::string& p,const std::string& o,
           bool want_gate) {
    const Id si=s.empty()?0:graph.lookup(s),pi=p.empty()?0:graph.lookup(p),oi=o.empty()?0:graph.lookup(o);
    require((s.empty()||si)&&(p.empty()||pi)&&(o.empty()||oi),"fixture IDs");
    cursor.reset(graph,Triple{si,pi,oi});
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_MERGE
    require(AdaptivePostingTestAccess::gate(cursor)==want_gate,"actual adaptive gate");
#else
    require(!AdaptivePostingTestAccess::gate(cursor),"baseline gate disabled");
    (void)want_gate;
#endif
    if(want_gate)require(AdaptivePostingTestAccess::small(cursor)>=32&&AdaptivePostingTestAccess::compressed(cursor)>=32&&
                         AdaptivePostingTestAccess::large(cursor)<=4*AdaptivePostingTestAccess::small(cursor),"actual gate dimensions");
    Rows expected,actual;
    std::vector<Id> ids;
    for(const auto& r:rows) {
        const auto& [rs,rp,ro]=r;
        if((s.empty()||s==rs)&&(p.empty()||p==rp)&&(o.empty()||o==ro))expected.insert(r);
    }
    std::size_t count=0;
    Triple t{};
    while(cursor.next(t)){
        const std::string as(graph.term(t[0])),ap(graph.term(t[1])),ao(graph.term(t[2]));
        require(actual.emplace(as,ap,ao).second,"no duplicate");
        ++count;ids.push_back(t[1]);
        if(si&&oi&&!pi){
            std::size_t sd=0,od=0;
            for(const auto& [xs,xp,xo]:rows){
                if(xp==ap){sd+=xs==as;od+=xo==ao;}
            }
            require(AdaptivePostingTestAccess::reversed(cursor)==(od<sd),"exact orientation and tie");
        }
    }
    require(!cursor.next(t),"stable exhaustion");
    require(actual==expected&&count==expected.size(),"exact independent filtered bag");
    if(!pi)require(std::is_sorted(ids.begin(),ids.end()),"ascending predicate order");
}
}
int main(){
    try{
        std::string command;
        require(static_cast<bool>(std::getline(std::cin,command))&&command=="START","START gate");
        std::cout<<"READY adaptive-posting-test-v1\n"<<std::flush;
        Graph::Cursor cursor;
        auto a=fixture(64,64,0,false,false);auto ag=a.graph();
        auto b=fixture(64,64,0,false,true);auto bg=b.graph();
        check(cursor,ag,a.rows,S,"",O,true);
        check(cursor,bg,b.rows,S,"",O,true);
        check(cursor,ag,a.rows,S,"",O,true); // prior graph unchanged after reset
        check(cursor,ag,a.rows,S,iri("p",0),O,false);
        check(cursor,ag,a.rows,S,"","",false);
        check(cursor,ag,a.rows,"","",O,false);
        check(cursor,ag,a.rows,"<urn:dummy:s>","","<urn:dummy:o>",true);
        check(cursor,ag,a.rows,"<urn:dummy:o>","",O,false);
        check(cursor,ag,a.rows,S,"","<urn:dummy:s>",false);
        check(cursor,ag,a.rows,S,"",O,true);
        auto threshold=fixture(32,32,0,false,false);auto thg=threshold.graph();check(cursor,thg,threshold.rows,S,"",O,true);
        auto edge=fixture(32,128,0,false,false);auto eg=edge.graph();check(cursor,eg,edge.rows,S,"",O,true);
        auto reverse=fixture(128,32,0,false,false);auto rg=reverse.graph();check(cursor,rg,reverse.rows,S,"",O,true);
        auto tiny=fixture(31,64,0,false,false);auto tg=tiny.graph();check(cursor,tg,tiny.rows,S,"",O,false);
        auto skew=fixture(32,129,0,false,false);auto sg=skew.graph();check(cursor,sg,skew.rows,S,"",O,false);
        auto disjoint=fixture(64,64,64,false,false);auto dg=disjoint.graph();check(cursor,dg,disjoint.rows,S,"",O,true);
        auto packed=fixture(64,64,0,true,false);auto pg=packed.graph();check(cursor,pg,packed.rows,S,"",O,false);
        std::cout<<"PASS structural\n"<<std::flush;
        require(static_cast<bool>(std::getline(std::cin,command))&&command=="EXIT","EXIT gate");
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
