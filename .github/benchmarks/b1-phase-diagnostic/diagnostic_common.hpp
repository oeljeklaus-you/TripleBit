#pragma once
// Hard diagnostic fixture utility, not a public API.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "storage/b1_phase_diagnostic.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#include <optional>
#if !defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) || TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 0
#error "diagnostic MCS=0 only"
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "B1 x MCS requires supported frozen dictionary control S2=1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) && TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION != 1
#error "B1 presence macro must be absent or exactly 1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) || defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC)
#error "B1 x MCS only, no other candidate routes"
#endif
namespace {
using triplebit::Store;
using triplebit::Query;
using triplebit::QueryPlan;
using triplebit::experimental::MemorySession;
using Triple=std::array<std::string,3>;
using Rows=std::set<Triple>;
using Bag=std::vector<std::vector<std::string>>;
constexpr unsigned sink=TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
constexpr unsigned b1=1;
#else
constexpr unsigned b1=0;
#endif
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string iri(std::string_view name){return "<urn:b1m:"+std::string(name)+">";}
std::string slot(std::string_view name,unsigned i){
 auto t=std::to_string(i);need(t.size()<=4,"fixed lexical ordinal");
 return iri(std::string(name)+std::string(4-t.size(),'0')+t);
}
std::string number(std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
const std::string a=iri("a"),p=iri("p"),q=iri("q"),r=iri("r");
std::string triple(const Triple& t){return t[0]+" "+t[1]+" "+t[2]+" .";}
Query query(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Bag select(const Store& g,const Query& q){
 Bag bag;
 g.select_parallel(q,[&](const auto& row){std::vector<std::string> v;for(const auto& c:row)v.emplace_back(c);bag.push_back(std::move(v));},1);
 std::sort(bag.begin(),bag.end());return bag;
}
// A deterministic compact receipt checksum, never an equality substitute.
// Native helper compares all lexical rows exactly before emitting this digest.
std::string checksum(const Bag& bag){
 std::uint64_t h=14695981039346656037ULL;
 const auto byte=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
 const auto word=[&](std::uint64_t n){for(unsigned j=0;j<8;++j)byte(static_cast<unsigned char>(n>>(8*j)));};
 word(bag.size());
 for(const auto& row:bag){word(row.size());for(const auto& term:row){word(term.size());for(unsigned char c:term)byte(c);}}
 std::ostringstream out;out<<std::hex<<std::setfill('0')<<std::setw(16)<<h;return out.str();
}
struct Seed{std::vector<Triple> ordered;Rows rows;};
Seed fixture(){
 Seed f;
 const auto add=[&](Triple t){need(f.rows.insert(t).second,"unique ordered seed");f.ordered.push_back(std::move(t));};
 for(unsigned i=0;i<4096;++i){
  add({slot("s",i),a,slot("alt",i)});
  add({slot("s",i),p,slot("o",i)});
  if(i<512){
   add({slot("s",i),q,i==7?number(7):slot("q",i)});
   add({slot("o",i),r,slot("r",i)});
  }
 }
 for(unsigned i=0;i<2048;++i)add({slot("x",i),a,slot("y",i)});
 std::set<std::string> terms;for(const auto& t:f.ordered)for(const auto& x:t)terms.insert(x);
 need(f.rows.size()==11264&&f.ordered.size()==11264&&terms.size()+1==17413,"fixed seed and dictionary slots");
 return f;
}
Store build(const Seed& f){
 std::string text;for(const auto& t:f.ordered)text+=triple(t)+"\n";
 std::istringstream in(text);auto g=Store::build(in);
 need(g.size()==f.rows.size(),"fixed ordered seed graph");return g;
}

namespace diag=triplebit::detail::b1_phase_diagnostic;
struct Scope {
 explicit Scope(diag::Trace& t){need(diag::active==nullptr,"nested trace");diag::active=&t;}
 ~Scope(){diag::active=nullptr;}
 Scope(const Scope&)=delete;Scope& operator=(const Scope&)=delete;
};
std::array<std::uint64_t,21> fields(const diag::Trace& t) {
 return {t.preflight,t.decline,t.preflight_code,t.so_attempt,t.so_accept,t.so_block,t.so_reason,
         t.os_attempt,t.os_accept,t.os_block,t.os_reason,t.plan,t.defer_delete,t.so_encoded,t.os_encoded,
         t.so_installed,t.os_installed,t.legacy,t.noop_return,t.changed_return,t.fusion_return};
}
std::string exact_graph(const Store& g,const Rows& rs) {
 Bag want;for(const auto& t:rs)want.emplace_back(t.begin(),t.end());
 const auto out=select(g,query("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"));
 need(g.size()==rs.size()&&out==want,"exact full typed graph");
 return checksum(out);
}
Seed parameter_fixture(unsigned n,unsigned hubs,unsigned fanout) {
 Seed f;
 auto add=[&](Triple t){need(f.rows.insert(t).second,"unique parameter seed");f.ordered.push_back(std::move(t));};
 for(unsigned i=0;i<n;++i) {
  add({slot("s",i),a,slot("alt",i)});add({slot("s",i),p,slot("o",i)});
  if(i<hubs)for(unsigned j=0;j<fanout;++j) {
   const auto suffix=std::string(j<10?"0":"")+std::to_string(j);
   const auto digits=std::string(4-std::to_string(i).size(),'0')+std::to_string(i);
   add({slot("s",i),q,iri("q"+digits+"-"+suffix)});
   add({slot("o",i),r,iri("r"+digits+"-"+suffix)});
  }
 }
 for(unsigned i=0;i<2048;++i)add({slot("x",i),a,slot("y",i)});
 return f;
}
Triple row(unsigned si,unsigned oi,bool alias=false){return {slot("s",si),p,slot(alias?"alt":"o",oi)};}
struct Operation{std::optional<Triple> remove,insert;};
std::vector<Operation> operations(){
 const Triple old{slot("s",511),p,slot("o",511)},replacement{slot("s",512),p,slot("alt",511)};
 const Triple cross_old{slot("s",1023),p,slot("o",1023)},cross_new{slot("s",1025),p,slot("alt",1025)};
 return {
  {std::nullopt,Triple{slot("x",0),a,slot("y",1)}},
  {old,replacement},{replacement,old},
  {cross_old,cross_new},{cross_new,cross_old},
  {Triple{slot("s",123),p,slot("alt",123)},Triple{slot("s",0),p,slot("o",0)}},
  {Triple{slot("s",0),p,slot("o",0)},Triple{slot("s",0),p,iri("fresh")}},
  {Triple{slot("s",1),p,slot("o",1)},Triple{slot("s",1),p,number(7)}},
  {Triple{slot("s",2),p,slot("o",2)},std::nullopt},
  {old,replacement}
 };
}
void emit_trace(std::string_view name,const diag::Trace& t,unsigned d,unsigned i,
                std::size_t before,std::size_t after,const std::string& oldh,const std::string& newh) {
 std::cout<<"B1P_TRACE "<<name<<' '<<d<<' '<<i<<' '<<before<<' '<<after<<' '<<oldh<<' '<<newh;
 for(auto v:fields(t))std::cout<<' '<<v;
 std::cout<<'\n';
}
Store step(const Store& g,Rows& rs,const Operation& op,std::string_view label) {
 const auto prior=rs;
 const auto oldh=exact_graph(g,prior);
 unsigned d=0,i=0;std::string request;
 if(op.remove){d=rs.erase(*op.remove);request="DELETE DATA { "+triple(*op.remove)+" }";}
 if(op.insert){i=rs.insert(*op.insert).second;if(!request.empty())request+="; ";request+="INSERT DATA { "+triple(*op.insert)+" }";}
 need(!request.empty()&&request.size()<512,"fixed request");
 std::istringstream in(request);diag::Trace t;
 auto staged=[&]{Scope scope(t);return MemorySession::stage(g,in,{});}();
 need(staged.changes.deleted==d&&staged.changes.inserted==i,"exact stage receipt");
 need(exact_graph(g,prior)==oldh,"exact retained old graph after stage");
 const auto newh=exact_graph(staged.store,rs);
 emit_trace(label,t,d,i,prior.size(),rs.size(),oldh,newh);
 return std::move(staged.store);
}
void precancel(const Store& g,const Rows& rs,std::string_view label) {
 const auto h=exact_graph(g,rs);diag::Trace t;std::stop_source stop;stop.request_stop();
 std::istringstream in("INSERT DATA { "+triple({slot("s",3),p,iri("cancelled")})+" }");bool cancelled=false;
 try{Scope scope(t);(void)MemorySession::stage(g,in,stop.get_token());}
 catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
 need(cancelled&&exact_graph(g,rs)==h,"exact cancelled old view");
 for(auto v:fields(t))need(v==0,"pre-cancel no diagnostic events");
 emit_trace(label,t,0,0,rs.size(),rs.size(),h,h);
}
Operation trigger(){return {std::nullopt,Triple{slot("x",0),a,slot("y",1)}};}
Operation swap(Triple x,Triple y){return {std::move(x),std::move(y)};}
Bag join_oracle(const Rows& rs,unsigned orientation){
 Bag out;std::map<std::string,std::vector<std::string>> other;
 for(const auto& u:rs)if(u[1]==(orientation?r:q))other[u[0]].push_back(u[2]);
 for(const auto& t:rs)if(t[1]==p){
  const auto& h=t[orientation?2:0];const auto& leaf=t[orientation?0:2];
  const auto it=other.find(h);
  if(it!=other.end())for(const auto& v:it->second)out.push_back({h,leaf,v});
 }
 std::sort(out.begin(),out.end());return out;
}
unsigned route(const QueryPlan& plan){
 const auto has=[&](std::string_view name){return std::find(plan.operators.begin(),plan.operators.end(),name)!=plan.operators.end();};
 const bool m=has("mandatory-count-sink"),f=has("factorized-star-count");
 need(!(m&&f),"exclusive route");return m?2:f?1:0;
}
}
