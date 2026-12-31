// Exact S2 x Mandatory COUNT correctness-only candidate; external first-ref authority required.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#if !defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) || (TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 0 && TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 1)
#error "exact MCS role required"
#endif
// S2 is #ifdef, NOT a numeric feature toggle. Omit macro entirely for OFF.
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) && TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "S2 is absent or exactly 1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO)
#error "S2 x MCS only, no other candidate routes"
#endif
namespace {
using triplebit::Store; using triplebit::Query; using triplebit::QueryPlan;
using triplebit::experimental::MemorySession;
using Triple=std::array<std::string,3>;using Rows=std::set<Triple>;
using Bag=std::vector<std::vector<std::string>>;
constexpr unsigned sink=TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
constexpr unsigned s2=1;
#else
constexpr unsigned s2=0;
#endif
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string iri(std::string_view n){return "<urn:mcs-s2:"+std::string(n)+">";}
std::string number(unsigned n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
const std::string h=iri("h"),p=iri("p"),q=iri("q"),a=iri("anchor");
std::string triple(const Triple& t){return t[0]+" "+t[1]+" "+t[2]+" .";}
Query query(const std::string& src){std::istringstream in(src);return triplebit::parse_query(in);}
Rows fixture(){
 Rows rs;
 for(unsigned i=0;i<8192;++i)rs.insert({iri("s"+std::to_string(i)),a,iri("o"+std::to_string(i))});
 for(unsigned i=0;i<128;++i){
  rs.insert({h,p,iri("a"+std::to_string(i))});
  rs.insert({h,q,i==7?number(7):iri("b"+std::to_string(i))});
 }
 need(rs.size()==8448,"fixed graph");
 return rs;
}
Store build(const Rows& rs){
 std::string input;for(const auto& t:rs)input+=triple(t)+"\n";
 std::istringstream in(input);auto g=Store::build(in);need(g.size()==rs.size(),"fixed seed graph");return g;
}
Bag select(const Store& g,const Query& q){
 Bag bag;g.select_parallel(q,[&](const auto& r){std::vector<std::string> v;for(const auto& c:r)v.emplace_back(c);bag.push_back(std::move(v));},1);
 std::sort(bag.begin(),bag.end());return bag;
}
void exact_graph(const Store& g,const Rows& rs){
 Bag want;for(const auto& t:rs)want.emplace_back(t.begin(),t.end());
 need(g.size()==rs.size()&&select(g,query("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"))==want,"exact graph typed bag");
}
unsigned route(const QueryPlan& plan){
 const auto has=[&](std::string_view mark){return std::find(plan.operators.begin(),plan.operators.end(),mark)!=plan.operators.end();};
 bool m=has("mandatory-count-sink"),f=has("factorized-star-count");need(!(m&&f),"exclusive routes");return m?2:f?1:0;
}
void check(const Store& g,const Rows& rs,unsigned generation){
 unsigned n=0,m=0;
 for(const auto& t:rs){if(t[0]==h&&t[1]==p)++n;if(t[0]==h&&t[1]==q)++m;}
 const std::uint64_t count=std::uint64_t(n)*m;
 const bool eligible=std::min(n,m)>=128&&std::max(n,m)/std::min(n,m)<16;
 const auto bgp=" WHERE { ?h "+p+" ?a . ?h "+q+" ?b . }";
 // Algebra count ordinals: 0/1/2 mandatory argument, 3 existing factor, 4 DISTINCT fallback.
 const std::array<std::string,5> clauses={"COUNT(?h)","COUNT(?a)","COUNT(?b)","COUNT(*)","COUNT(DISTINCT ?a)"};
 for(unsigned i=0;i<clauses.size();++i){
  auto qq=query("SELECT ("+clauses[i]+" AS ?n)"+bgp);
  auto value=i==4?std::uint64_t(n):count;
  const Bag want{{number(static_cast<unsigned>(value))}};
  Bag profiled;
  auto pr=g.profile(qq,[&](const auto& r){std::vector<std::string> v;for(const auto& c:r)v.emplace_back(c);profiled.push_back(std::move(v));},1);
  std::sort(profiled.begin(),profiled.end());
  need(select(g,qq)==want&&profiled==want&&pr.output_rows==1,"exact typed scalar");
  unsigned expected=eligible?(i<3?2*sink:i==3?1:0):0;
  const auto rp=route(g.explain(qq,1)),rr=route(pr.plan);
  need(rp==expected&&rr==expected,"exact natural route");
  // Exact fixed two-pattern scalar COUNT semantics for every route.
  // Generic non-distinct AggregateBatch flushes each 64 lanes plus final partial.
  // The sole DISTINCT aggregate is not batch-eligible; sink and factor bypass batching.
  const auto expected_batches=(rr==0&&i!=4)?(count/64+(count%64!=0)):0;
  if(rr==1)need(pr.bgp_subplans==0&&pr.bgp_rows==0&&pr.algebra.aggregate_input_rows==count&&pr.algebra.aggregate_groups==1&&pr.algebra.count_batches==0,"factor exact work");
  else need(pr.bgp_subplans==1&&pr.bgp_rows==count&&pr.algebra.aggregate_input_rows==count&&pr.algebra.aggregate_groups==1&&pr.algebra.count_batches==expected_batches,"exact generic or mandatory sink logical work and batch count");
  const auto& sc=pr.algebra.scans;
  need(sc.opens>0&&sc.rows>0&&sc.chunks>0&&sc.decoded_bytes>0&&sc.disk_reads==0&&sc.disk_hits==0,"resident physical counters");
  std::cout<<"S2M_COUNT "<<generation<<' '<<i<<' '<<value<<' '<<rp<<' '<<rr<<' '<<pr.bgp_subplans<<' '<<pr.bgp_rows<<' '<<pr.algebra.aggregate_input_rows<<' '<<pr.algebra.aggregate_groups<<' '<<sc.opens<<' '<<sc.rows<<' '<<sc.chunks<<' '<<sc.decoded_bytes<<' '<<sc.disk_reads<<' '<<sc.disk_hits<<' '<<pr.algebra.count_batches<<'\n';
 }
}
struct Op{bool insert;Triple t;};
std::vector<Op> operations(){
 return {
 {true,{iri("s0"),a,iri("o1")}}, // changed stage freezes source-proven 16,384+ dictionary slots
 {true,{h,p,number(7)}},        // already-known typed term from q, share
 {false,{h,q,iri("b127")}},      // known deletion, q=127 causes fallback
 {true,{h,q,iri("b127")}},       // restore q=128, admissible
 {true,{h,p,iri("fresh")}},      // first novel IRI materializes then re-freezes
 {true,{h,q,"\"fresh\"@en"}},     // first novel lexical literal materializes then re-freezes
 {false,{h,p,iri("fresh")}},     // known deletion, dictionary term remains retained
 {true,{h,q,"\"fresh\"@en"}},     // duplicate insertion, unchanged
 {false,{h,p,iri("absent")}},    // unknown deletion, unchanged
 {true,{h,p,iri("fresh")}}       // reinsert formerly deleted, now-known ID
 };
}
}
int main(){
 try{
  Rows rs=fixture();std::vector<Rows> oracle{rs};std::vector<Store> graphs{build(rs)};
  exact_graph(graphs.front(),rs);check(graphs.front(),rs,0);
  unsigned i=0;
  for(const auto& op:operations()){
   ++i;const auto before=rs;
   const bool changed=op.insert?rs.insert(op.t).second:rs.erase(op.t)==1;
   const std::string request=(op.insert?"INSERT DATA { ":"DELETE DATA { ")+triple(op.t)+" }";
   need(request.size()<256,"bounded one-triple DATA parser input");
   std::istringstream in(request);
   auto staged=MemorySession::stage(graphs.back(),in,{});
   need(staged.changes.inserted==(op.insert&&changed?1U:0U)&&staged.changes.deleted==(!op.insert&&changed?1U:0U),"exact DATA receipts");
   exact_graph(graphs.back(),before);exact_graph(staged.store,rs);
   graphs.push_back(std::move(staged.store));oracle.push_back(rs);
   std::cout<<"S2M_STAGE "<<i<<' '<<staged.changes.inserted<<' '<<staged.changes.deleted<<' '<<rs.size()<<'\n';
   check(graphs.back(),rs,i);
  }
  std::stop_source stop;stop.request_stop();
  std::istringstream cancelled("INSERT DATA { "+triple({h,p,iri("cancelled")})+" }");bool rejected=false;
  try{(void)MemorySession::stage(graphs.back(),cancelled,stop.get_token());}catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
  need(rejected,"exact pre-cancel rejection");
  for(unsigned g=0;g<graphs.size();++g){exact_graph(graphs[g],oracle[g]);check(graphs[g],oracle[g],g+11);}
  std::cout<<"S2M_TERMINAL "<<s2<<' '<<sink<<" 10 110 1\n";return std::cout?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
