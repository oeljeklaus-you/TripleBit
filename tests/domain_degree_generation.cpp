// Validation-only exact degree posting queries across staged immutable generations.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <algorithm>
#include <iostream>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
#include <set>

using Store=triplebit::Store;
using Session=triplebit::experimental::MemorySession;
using Edge=std::pair<std::string,std::string>;
using Edges=std::set<Edge>;
using Rows=std::vector<std::string>;
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_DEGREE
constexpr bool degree=true;
#else
constexpr bool degree=false;
#endif
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string s(unsigned n){return "<urn:dgs"+std::to_string(n)+">";}
std::string o(unsigned n){return "<urn:dgo"+std::to_string(n)+">";}
const std::string unused="<urn:dgs-unused>";
const std::set<std::string> subjects{s(0),s(1),s(2),s(3),s(4),s(5),s(6),unused};
const std::set<std::string> objects{o(0),o(1),o(2),o(3),o(4),o(5),o(6),o(7)};
const std::string pred="<urn:dgp>";
Session::Staged stage(const Store& st,const std::string& text){std::istringstream in(text);return Session::stage(st,in,{});}
triplebit::Query query(bool incoming){
    const auto seed=incoming?"<urn:dgo-seed>":"<urn:dgs-seed>";
    std::string q=std::string("SELECT ?a { ?a ")+seed+" ?c . ?c <urn:dg-end> <urn:dg-ok> . "+
        (incoming?"?b <urn:dgp> ?a }":"?a <urn:dgp> ?b }");
    std::istringstream in(q);return triplebit::parse_query(in);
}
Rows expected(const Edges& edges,bool incoming){
    Rows r;
    for(auto& [a,b]:edges){
        const auto& k=incoming?b:a;
        if((incoming?objects:subjects).contains(k))r.push_back(k);
    }
    std::sort(r.begin(),r.end());return r;
}
template<class After> void check(const Store& store,const Edges& edges,bool incoming,bool forced,After after){
    Rows rows;bool first=true;
    auto emit=[&](const Store::Row& row){
        need(row.size()==1,"one key projection");
        rows.emplace_back(row[0]);
        if(first){first=false;auto borrowed=row[0];after();need(borrowed==rows.back(),"borrowed old view stays valid");}
    };
    auto q=query(incoming);
    auto p=forced?store.profile_join(q,Store::JoinAlgorithm::Candidate,emit):store.profile_runtime(q,emit);
    std::sort(rows.begin(),rows.end());
    need(rows==expected(edges,incoming),"exact old/new projected multiset including duplicates");
    need(p.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,"actual exact degree-eligible semijoin");
    need(p.patterns.size()==3,"exact three patterns");
    const auto& target=p.patterns[2].reduction;
    if(degree)need(target.opens==0&&target.decoded_bytes==0,"degree route no cursor or decode");
    else need(target.opens==8,"legacy exact boundary candidate probe count");
}
void all(const Store& st,const Edges& e){
    for(bool incoming:{false,true})for(bool forced:{false,true})check(st,e,incoming,forced,[]{});
}
std::string degree_swap_request(const Edge& a,const Edge& b){
    return "DELETE DATA { "+a.first+" "+pred+" "+a.second+" . }; INSERT DATA { "+b.first+" "+pred+" "+b.second+" . }";
}
int main(){
    try {
        // More than 16K exact existing lexical IDs so the optional frozen
        // dictionary can activate on the first positive staged mutation.
        Edges before;std::ostringstream t;
        for(unsigned n=0;n<8192;++n){auto a=s(n),b=o(n);before.emplace(a,b);t<<a<<' '<<pred<<' '<<b<<" .\n";}
        for(auto& a:subjects)t<<a<<" <urn:dgs-seed> <urn:dg-yes> .\n";
        for(auto& b:objects)t<<b<<" <urn:dgo-seed> <urn:dg-yes> .\n";
        t<<"<urn:dg-yes> <urn:dg-end> <urn:dg-ok> .\n";
        t<<"<urn:dg-yes> <urn:dg-marker> <urn:dg-ok> .\n";
        std::istringstream in(t.str());auto base=Store::build(in);
        auto init=stage(base,"INSERT DATA { <urn:dg-ok> <urn:dg-marker> <urn:dg-ok> . }");
        need(init.changes.deleted==0&&init.changes.inserted==1,"freeze-eligible first positive exact receipt");
        // This existing-ID unrelated marker leaves all query seed domains
        // and the p predicate unchanged.
        auto old=init.store;all(old,before);
        Edge remove{s(1),o(1)},add{s(1),o(2)};auto after=before;
        need(after.erase(remove)==1&&after.insert(add).second,"independent same-subject oracle");
        std::optional<Session::Staged> changed;
        check(old,before,true,true,[&]{changed.emplace(stage(old,degree_swap_request(remove,add)));});
        need(changed&&changed->changes.deleted==1&&changed->changes.inserted==1,"same subject swap exact receipt");
        all(old,before);all(changed->store,after);
        // Old and new differ only in incoming degree for o1/o2. Next
        // changed-subject existing-ID swap tests outgoing degree to/from
        // zero and any P1/B1 fallback while retaining both older Stores.
        Edge remove2{s(1),o(2)},add2{unused,o(2)};auto after2=after;
        need(after2.erase(remove2)==1&&after2.insert(add2).second,"independent changed-subject oracle");
        auto newer=stage(changed->store,degree_swap_request(remove2,add2));
        need(newer.changes.deleted==1&&newer.changes.inserted==1,"changed subject swap exact receipt");
        all(old,before);all(changed->store,after);all(newer.store,after2);
        std::cout<<"exact degree old/new generation qualification (not timing)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
