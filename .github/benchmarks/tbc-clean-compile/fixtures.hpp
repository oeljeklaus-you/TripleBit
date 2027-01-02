#pragma once
#include "triplebit.hpp"
#include "storage/memory_session.hpp"
#include <array>
#include <algorithm>
#include <cstdint>
#include <sstream>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
namespace tbc_clean {
using U=std::uint64_t;
using Row=std::array<std::string,3>;
using Bag=std::set<Row>;
using triplebit::Store;
using triplebit::experimental::MemorySession;
inline void need(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
inline std::string term(std::string_view x){if(x.starts_with('"'))return std::string(x);return "<urn:tbc:"+std::string(x)+">";}
inline Row row(std::string_view s,std::string_view p,std::string_view o){return {term(s),term(p),term(o)};}
inline std::string text(const Row& r){return r[0]+" "+r[1]+" "+r[2]+" .\n";}
struct Step {bool insert;std::vector<Row> rows;};
struct Case {const char* id;unsigned n;U inner;bool target;std::vector<Step> steps;};
inline std::vector<Step> toggle(unsigned n){std::vector<Step> out;for(unsigned i=0;i<n;++i)out.push_back({i%2!=0,{row("s0","p","o0")}});return out;}
inline std::vector<Step> changed(unsigned n){
 std::vector<Step> out;
 for(unsigned i=0;i<n;++i){const auto o="o"+std::to_string(i/2);out.push_back({i%2!=0,{row(i%2?"s256":"s0","p",o)}});}
 return out;
}
inline std::vector<Step> duplicate(unsigned n){
 return {{false,std::vector<Row>(10,row("s0","p","o0"))},
         {true,std::vector<Row>(11,row("s0","p","o0"))},
         {false,std::vector<Row>(n-21,row("s256","p","o1"))}};
}
inline std::vector<Case> roster(){
 return {
 {"three_netzero_4096",4096,4,true,{{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s256","p","o0")}}}},
 {"four_changed_4096",4096,4,true,changed(4)},
 {"sixteen_toggle_4096",4096,2,true,toggle(16)},
 {"eight_changed_8192",8192,2,true,changed(8)},
 {"sixteen_changed_32768",32768,1,true,changed(16)},
 {"three_toggle_65536",65536,1,true,toggle(3)},
 {"bucket4095",4095,4,false,changed(4)},
 {"bucket65537",65537,1,false,toggle(3)},
 {"one_operation",4096,4,false,changed(1)},
 {"two_operations",4096,4,false,changed(2)},
 {"seventeen_decline",4096,2,false,toggle(17)},
 {"multiple_predicates",4096,4,false,{{false,{row("s0","p","o0"),row("s0","q","o0")}},{true,{row("s0","p","o0"),row("s0","q","o0")}},{false,{row("s256","p","o0")}}}},
 {"unknown_insert",4096,4,false,{{true,{row("new","p","o0")}},{false,{row("new","p","o0")}},{true,{row("s256","p","o1")}}}},
 {"literal_insert",4096,4,false,{{true,{row("s0","p","\"lit\"")}},{false,{row("s0","p","\"lit\"")}},{true,{row("s256","p","o1")}}}},
 {"raw33_decline",4096,4,false,duplicate(33)},
 {"three_noop",4096,8,false,{{false,{row("s256","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s256","p","o1")}}}}
 };
}
inline Bag seed(unsigned n){
 Bag b;
 for(unsigned i=0;i<n;++i)b.insert(row("s"+std::to_string(i/256),"p","o"+std::to_string(i%256)));
 for(unsigned i=0;i<=256;++i)b.insert(row("s"+std::to_string(i),"q","o"+std::to_string(i)));
 b.insert(row("r","q","anchor"));need(b.size()==n+258,"fixed seed cardinality");return b;
}
inline Store build(const Bag& rows){
 std::ostringstream wire;for(const auto& r:rows)wire<<text(r);
 std::istringstream input(wire.str());return Store::build(input);
}
inline Bag observe(const Store& store){
 std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
 auto q=triplebit::parse_query(in);Bag out;
 store.select(q,[&](const Store::Row& r){
   need(r.size()==3,"public row width");
   need(out.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])}).second,"duplicate public row");
 });
 need(out.size()==store.size(),"public size");return out;
}
struct Expected {Bag after;std::string request;U inserted=0,deleted=0,operations=0,raw=0;};
inline Expected expect(const Case& c,const Bag& before){
 Expected e;e.after=before;
 std::ostringstream request;
 for(const auto& step:c.steps){
   request<<(step.insert?"INSERT DATA {\n":"DELETE DATA {\n");++e.operations;
   for(const auto& r:step.rows){
     request<<text(r);++e.raw;
     if(step.insert){if(e.after.insert(r).second)++e.inserted;}
     else if(e.after.erase(r))++e.deleted;
   }
   request<<"};\n";
 }
 e.request=request.str();return e;
}
inline void verify(const Store& after,const Expected& e,U inserted,U deleted){
 need(inserted==e.inserted&&deleted==e.deleted&&after.size()==e.after.size(),"transaction result count");
}
inline void exact(const Store& after,const Expected& e,U inserted,U deleted){
 verify(after,e,inserted,deleted);need(observe(after)==e.after,"full exact lexical final graph");
}
}
