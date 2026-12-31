// HARD source-only B1 x MCS correctness fixture; no compile/native/ref authority.
#error "HARD HOLD: B1 x Mandatory COUNT correctness source is nonlaunchable"
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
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
#include <optional>
#if !defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) || (TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 0 && TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 1)
#error "exact numeric MCS role"
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "B1 x MCS requires supported frozen dictionary control S2=1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) && TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION != 1
#error "B1 presence macro must be absent or exactly 1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO)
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
void exact_graph(const Store& g,const Rows& rs,unsigned serial,unsigned generation){
 Bag want;for(const auto& t:rs)want.emplace_back(t.begin(),t.end());
 auto actual=select(g,query("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"));
 need(g.size()==rs.size()&&actual==want,"exact complete typed graph bag");
 std::cout<<"B1M_GRAPH "<<serial<<' '<<generation<<' '<<actual.size()<<' '<<checksum(actual)<<'\n';
}
unsigned route(const QueryPlan& plan){
 const auto has=[&](std::string_view name){return std::find(plan.operators.begin(),plan.operators.end(),name)!=plan.operators.end();};
 const bool m=has("mandatory-count-sink"),f=has("factorized-star-count");
 need(!(m&&f),"exclusive count routes");return m?2:f?1:0;
}
Bag join_oracle(const Rows& rs,unsigned orientation){
 Bag out;
 // Independent lexical map join, not product index or planner estimates.
 std::map<std::string,std::vector<std::string>> other;
 for(const auto& u:rs)if(u[1]==(orientation?r:q))other[u[0]].push_back(u[2]);
 for(const auto& t:rs)if(t[1]==p){
  const auto& h=t[orientation?2:0];const auto& leaf=t[orientation?0:2];
  const auto it=other.find(h);
  if(it!=other.end())for(const auto& v:it->second)out.push_back({h,leaf,v});
 }
 std::sort(out.begin(),out.end());return out;
}
void check(const Store& g,const Rows& rs,unsigned visit){
 const std::array<std::string,6> clauses={"COUNT(?h)","COUNT(?a)","COUNT(?b)","COUNT(*)","COUNT(DISTINCT ?a)","COUNT(DISTINCT ?h)"};
 std::uint64_t np=0,nq=0,nr=0;
 for(const auto& t:rs){np+=t[1]==p;nq+=t[1]==q;nr+=t[1]==r;}
 need((np==4096||np==4095)&&nq==512&&nr==512,"fixed predicate sizes");
 for(unsigned ori=0;ori<2;++ori){
  const auto bgp=ori?" WHERE { ?a "+p+" ?h . ?h "+r+" ?b . }":" WHERE { ?h "+p+" ?a . ?h "+q+" ?b . }";
  const auto want=join_oracle(rs,ori);need(!want.empty(),"fixed nonempty joined bag");
  auto actual=select(g,query("SELECT ?h ?a ?b"+bgp));
  need(actual==want,"exact ordinary query lexical join bag");
  std::cout<<"B1M_BAG "<<visit<<' '<<ori<<' '<<actual.size()<<' '<<checksum(actual)<<'\n';
  const auto count=static_cast<std::uint64_t>(want.size());
  std::set<std::string> leaves,hubs;for(const auto& row:want){hubs.insert(row[0]);leaves.insert(row[1]);}
  for(unsigned k=0;k<clauses.size();++k){
   const auto value=k==4?leaves.size():k==5?hubs.size():count;
   auto qq=query("SELECT ("+clauses[k]+" AS ?n)"+bgp);
   Bag output;
   auto pr=g.profile(qq,[&](const auto& row){std::vector<std::string> v;for(const auto& c:row)v.emplace_back(c);output.push_back(std::move(v));},1);
   const Bag expected{{number(value)}};std::sort(output.begin(),output.end());
   need(select(g,qq)==expected&&output==expected&&pr.output_rows==1,"exact typed scalar");
   // Both p/q and p/r totals meet exact resident admission on all eleven generations.
   const auto e=k<3?2*sink:k==3?1U:0U;
   const auto rp=route(g.explain(qq,1)),rr=route(pr.plan);
   need(rp==e&&rr==e,"exact natural explain/profile route");
   const auto batches=rr==0&&k<4?(count/64+(count%64!=0)):0;
   need(pr.algebra.aggregate_input_rows==count&&pr.algebra.aggregate_groups==1&&pr.algebra.count_batches==batches,"exact logical input/group/batches");
   if(rr==1)need(pr.bgp_subplans==0&&pr.bgp_rows==0,"factor route exact BGP bypass");
   else need(pr.bgp_subplans==1&&pr.bgp_rows==count,"generic or mandatory exact BGP rows");
   const auto& sc=pr.algebra.scans;
   need(sc.opens>0&&sc.rows>0&&sc.chunks>0&&sc.decoded_bytes>0&&sc.disk_reads==0&&sc.disk_hits==0,"resident physical scan counters");
   std::cout<<"B1M_COUNT "<<visit<<' '<<ori<<' '<<k<<' '<<value<<' '<<rp<<' '<<rr<<' '<<pr.bgp_subplans<<' '<<pr.bgp_rows<<' '<<pr.algebra.aggregate_input_rows<<' '<<pr.algebra.aggregate_groups<<' '<<sc.opens<<' '<<sc.rows<<' '<<sc.chunks<<' '<<sc.decoded_bytes<<' '<<sc.disk_reads<<' '<<sc.disk_hits<<' '<<pr.algebra.count_batches<<'\n';
  }
 }
}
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
}
int main(){
 try{
  const auto f=fixture();Rows rs=f.rows;
  std::vector<Rows> oracle{rs};std::vector<Store> graphs{build(f)};
  unsigned serial=0;exact_graph(graphs.front(),rs,serial++,0);check(graphs.front(),rs,0);
  unsigned i=0;
  for(const auto& op:operations()){
   ++i;const auto before=rs;std::string request;unsigned deleted=0,inserted=0;
   if(op.remove){deleted=rs.erase(*op.remove);request="DELETE DATA { "+triple(*op.remove)+" }";}
   if(op.insert){inserted=rs.insert(*op.insert).second;if(!request.empty())request+="; ";request+="INSERT DATA { "+triple(*op.insert)+" }";}
   need(!request.empty()&&request.size()<512,"fixed bounded default DATA request");
   std::istringstream in(request);auto staged=MemorySession::stage(graphs.back(),in,{});
   need(staged.changes.deleted==deleted&&staged.changes.inserted==inserted,"exact DATA stage receipts");
   std::cout<<"B1M_STAGE "<<i<<' '<<deleted<<' '<<inserted<<' '<<rs.size()<<'\n';
   exact_graph(graphs.back(),before,serial++,i-1);exact_graph(staged.store,rs,serial++,i);
   graphs.push_back(std::move(staged.store));oracle.push_back(rs);check(graphs.back(),rs,i);
  }
  need(i==10&&graphs.size()==11&&oracle.size()==11,"exact retained generation inventory");
  std::stop_source stop;stop.request_stop();std::istringstream cancelled("INSERT DATA { "+triple({slot("s",3),p,iri("cancelled")})+" }");
  bool rejected=false;
  try{(void)MemorySession::stage(graphs.back(),cancelled,stop.get_token());}catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
  need(rejected,"exact pre-cancel rejection");std::cout<<"B1M_CANCEL 1\n";
  for(unsigned g=0;g<graphs.size();++g){exact_graph(graphs[g],oracle[g],serial++,g);check(graphs[g],oracle[g],g+11);}
  need(serial==32,"exact full graph verification count");
  // B1 role is compile presence only, not an actual branch route counter.
  std::cout<<"B1M_TERMINAL "<<b1<<' '<<sink<<" 10 11 32 44 264 1\n";
  return std::cout?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
