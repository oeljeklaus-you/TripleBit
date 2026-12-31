// HARD SOURCE ONLY. No native/compile authority.
#error "HARD HOLD: ECPP focused source is nonlaunchable"
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include "storage/ecpp_diagnostic.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#ifndef TRIPLEBIT_ECPP_FOCUSED_DIAGNOSTIC
#error "exact diagnostic role only"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO)
#error "isolated ECPP role; combinations separate"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS != 1
#error "ECPP mode absent or exact 1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) && TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "S2 role absent or exact 1"
#endif
namespace {
using triplebit::Store;
using triplebit::Query;
using triplebit::experimental::MemorySession;
using Triple=std::array<std::string,3>;
using Rows=std::set<Triple>;
using Bag=std::vector<std::vector<std::string>>;
namespace diag=triplebit::detail::ecpp_focused;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS
constexpr bool mode=true;
#else
constexpr bool mode=false;
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
constexpr bool s2=true;
#else
constexpr bool s2=false;
#endif
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string iri(std::string_view x){return "<urn:ecpp:"+std::string(x)+">";}
std::string slot(std::string_view x,unsigned i){return iri(std::string(x)+std::to_string(i));}
std::string number(std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
const auto p=iri("p");
std::string row(const Triple& t){return t[0]+" "+t[1]+" "+t[2]+" .";}
std::string text(const Rows& rows){std::string s;for(const auto& t:rows)s+=row(t)+"\n";return s;}
Store build(const Rows& rows){std::istringstream in(text(rows));auto g=Store::build(in);need(g.size()==rows.size(),"exact fixture cardinality");return g;}
Query query(const std::string& q){std::istringstream in(q);return triplebit::parse_query(in);}
Bag select(const Store& g,const std::string& q){Bag bag;g.select(query(q),[&](const Store::Row& v){std::vector<std::string> r;for(const auto& x:v)r.emplace_back(x);bag.push_back(std::move(r));});std::sort(bag.begin(),bag.end());return bag;}
void exact(const Store& g,const Rows& rows,const Triple& probe){
 Bag all,so,os;for(const auto& t:rows){
  all.emplace_back(t.begin(),t.end());
  if(t[0]==probe[0])so.push_back({t[1],t[2]});
  if(t[2]==probe[2])os.push_back({t[0],t[1]});
 }
 std::sort(so.begin(),so.end());std::sort(os.begin(),os.end());
 need(g.size()==rows.size()&&select(g,"SELECT ?s ?p ?o WHERE { ?s ?p ?o }")==all,"exact full lexical bag");
 need(g.ask(query("ASK WHERE { "+row(probe)+" }"))==rows.contains(probe),"exact ASK");
 // Literal objects are valid probe constants as well.
 need(select(g,"SELECT ?p ?o WHERE { "+probe[0]+" ?p ?o }")==so,"exact outgoing predicate bag");
 need(select(g,"SELECT ?s ?p WHERE { ?s ?p "+probe[2]+" }")==os,"exact incoming predicate bag");
 need(select(g,"SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")==Bag{{number(rows.size())}},"exact full typed COUNT");
 need(select(g,"SELECT (COUNT(*) AS ?n) WHERE { "+probe[0]+" ?p ?o }")==Bag{{number(so.size())}},"exact outgoing typed COUNT");
 need(select(g,"SELECT (COUNT(*) AS ?n) WHERE { ?s ?p "+probe[2]+" }")==Bag{{number(os.size())}},"exact incoming typed COUNT");
}
struct Capture {
 explicit Capture(diag::Trace& t){need(!diag::active,"nested diagnostics");diag::active=&t;}
 ~Capture(){diag::active=nullptr;}
 Capture(const Capture&)=delete;Capture& operator=(const Capture&)=delete;
};
void emit(std::string_view label,const diag::Trace& t,unsigned d,unsigned i,std::size_t before,std::size_t after){
 need(t.temp_live==0&&t.temp_violation==0,"all temporary owners destroyed before fallback or return");
 std::cout<<"ECPP_CASE "<<label<<' '<<d<<' '<<i<<' '<<before<<' '<<after<<' '
  <<t.density_checked<<' '<<t.density_admitted<<' '<<t.candidate<<' '<<t.witness<<' '
  <<t.patch_attempt<<' '<<t.replacement<<' '<<t.reseal<<' '<<t.patch_applied<<' '
  <<t.rebuild<<' '<<t.rebuild_decodes<<' '<<t.noop<<' '<<t.changed<<' '
  <<t.post_copy_decline<<' '<<t.base_frozen<<' '<<t.next_frozen<<'\n';
}
enum class Expect { DensityDecline, LexicalDecline, MultiDecline, Admitted };
Store stage(Store g,Rows& rows,const Triple& probe,const std::string& req,Rows after,unsigned d,unsigned i,
            Expect expectation,std::string_view label,diag::Fault fault=diag::Fault::None){
 const auto before=rows;exact(g,before,probe);auto retained=g;diag::Trace t;t.fault=fault;
 std::istringstream in(req);
 auto result=[&]{Capture cap(t);return MemorySession::stage(g,in,{});}();
 need(result.changes.deleted==d&&result.changes.inserted==i,"exact changed receipt");
 const bool changed=d||i;
 const bool admitted=mode&&expectation==Expect::Admitted;
 const bool patched=admitted&&changed&&fault==diag::Fault::None;
 const bool dropped=admitted&&changed&&fault==diag::Fault::DeclineAfterCopy;
 need(t.density_checked==std::uint64_t(mode&&expectation!=Expect::MultiDecline),"exact density route");
 need(t.density_admitted==std::uint64_t(mode&&(expectation==Expect::Admitted||expectation==Expect::LexicalDecline)),"exact density admit");
 need(t.candidate==std::uint64_t(admitted)&&t.witness==std::uint64_t(admitted&&changed)&&t.patch_attempt==t.witness,"one exact effective witness");
 need(t.patch_applied==std::uint64_t(patched)&&t.post_copy_decline==std::uint64_t(dropped),"exact patch or controlled decline");
 need(t.replacement==2*std::uint64_t(patched||dropped)&&t.reseal<=t.replacement,"exact two replacement or baseline");
 need(t.rebuild==std::uint64_t(changed&&!patched)&&t.rebuild_decodes==2*after.size()*t.rebuild,"no full rebuild on admitted, exact baseline rebuild");
 need(t.noop==std::uint64_t(!changed)&&t.changed==std::uint64_t(changed)&&t.old_identity&&t.new_identity&&
      ((t.old_identity==t.new_identity)==!changed),"same no-op or distinct changed Store identity");
 if(label=="retained_dictionary_delete"||label=="retained_dictionary_insert")
  need(t.base_frozen==s2&&t.next_frozen==s2,"exact retained dictionary role");
 exact(retained,before,probe);exact(g,before,probe);exact(result.store,after,probe);
 emit(label,t,d,i,before.size(),after.size());rows=std::move(after);return std::move(result.store);
}
Store single(Store g,Rows& rows,const Triple& t,bool insert,Expect e,std::string_view label,diag::Fault fault=diag::Fault::None){
 auto after=rows;const auto changed=insert?after.insert(t).second:after.erase(t)!=0;
 const auto req=std::string(insert?"INSERT DATA { ":"DELETE DATA { ")+row(t)+" }";
 return stage(std::move(g),rows,t,req,std::move(after),!insert&&changed,insert&&changed,e,label,fault);
}
Rows dense(unsigned n,std::size_t e){
 Rows rows;for(unsigned i=0;i<n;++i)rows.insert({slot("s",i),p,slot("o",i)});
 for(unsigned i=0;i<n&&rows.size()<e;++i)for(unsigned j=0;j<n&&rows.size()<e;++j)rows.insert({slot("s",i),p,slot("o",j)});
 need(rows.size()==e,"fixed dense fixture");return rows;
}
Triple missing(const Rows& rows,unsigned n){
 for(unsigned i=0;i<n;++i)for(unsigned j=0;j<n;++j){Triple t{slot("s",i),p,slot("o",j)};if(!rows.contains(t))return t;}
 throw std::logic_error("fixed missing row absent");
}
void precancel(const Store& g,const Rows& rows,const Triple& t){
 diag::Trace trace;std::stop_source stop;stop.request_stop();std::istringstream req("DELETE DATA { "+row(t)+" }");bool caught=false;
 try{Capture c(trace);(void)MemorySession::stage(g,req,stop.get_token());}
 catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
 need(caught&&!trace.old_identity&&!trace.rebuild&&!trace.patch_attempt,"pre-cancel untouched");
 exact(g,rows,t);emit("precancel",trace,0,0,rows.size(),rows.size());
}
void postcopycancel(const Store& g,const Rows& rows,const Triple& t){
 if constexpr(!mode)return;
 diag::Trace trace;std::stop_source stop;trace.fault=diag::Fault::CancelAfterCopy;trace.cancel=&stop;
 std::istringstream req("DELETE DATA { "+row(t)+" }");bool caught=false;
 try{Capture c(trace);(void)MemorySession::stage(g,req,stop.get_token());}
 catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
 need(caught&&trace.witness==1&&trace.patch_attempt==1&&trace.replacement==2&&!trace.patch_applied&&!trace.rebuild&&!trace.new_identity&&!trace.temp_live,"cancel after copy, before publish");
 exact(g,rows,t);emit("postcopycancel",trace,0,0,rows.size(),rows.size());
}
void invalid(const Store& g,const Rows& rows,const Triple& probe,const std::string& q,std::string_view label){
 diag::Trace t;std::istringstream in(q);bool rejected=false;
 try{Capture c(t);(void)MemorySession::stage(g,in,{});}
 catch(const std::exception&){rejected=true;}
 need(rejected&&!t.old_identity&&!t.witness&&!t.rebuild,"original parse/shape rejection");
 exact(g,rows,probe);emit(label,t,0,0,rows.size(),rows.size());
}
}
namespace triplebit::detail {
// Existing internal Graph friend in a standalone test executable only.
struct SwarDecodeTestAccess {
 static Graph clone_without_postings(const Graph& b) {
  Graph g;g.dictionary_=b.dictionary_;g.ids_=b.ids_;g.buckets_=b.buckets_;
  g.triple_count_=b.triple_count_;g.canonical_terms_=b.canonical_terms_;return g;
 }
 static bool eq(const Graph::Postings& a,const Graph::Postings& b){
  if(a.size()!=b.size())return false;
  for(const auto& [id,p]:a){const auto it=b.find(id);if(it==b.end())return false;const auto& q=it->second;
   if(p.total!=q.total||p.entries!=q.entries||p.first_group!=q.first_group||p.bits!=q.bits||p.counts!=q.counts)return false;}
  return true;
 }
 static Graph make(std::string s){std::istringstream in(s);return Graph::build(in);}
 static void verify(const Graph& base,const std::string& row0,Store::Edit edit,std::string_view label,
                    const std::string& endpoint,bool old_compressed,bool new_compressed){
  auto a=clone_without_postings(base), b=clone_without_postings(base);
  const auto old_out=base.outgoing_,old_in=base.incoming_;
  std::istringstream x(row0),y(row0);
  need(a.apply_changes(x,edit)==1,"reference effective row");a.rebuild_postings();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS
  Graph::PostingDeltaWitness w;need(b.apply_changes(y,edit,nullptr,{},&w)==1&&w.valid,"exact internal witness");
  need(b.patch_single_postings(base,w,{}),"direct isolated patch proof");
#else
  need(b.apply_changes(y,edit)==1,"baseline internal effective row");b.rebuild_postings();
#endif
  need(eq(a.outgoing_,b.outgoing_)&&eq(a.incoming_,b.incoming_)&&eq(old_out,base.outgoing_)&&eq(old_in,base.incoming_),"exact sealed posting bytes and immutable base");
  const auto id=base.lookup(endpoint);
  need((!base.outgoing_.at(id).bits.empty())==old_compressed&&(!b.outgoing_.at(id).bits.empty())==new_compressed,"exact inline/WAH transition");
  std::cout<<"ECPP_INTERNAL "<<label<<" 1 "<<old_compressed<<' '<<new_compressed<<'\n';
 }
 static void corrupt(std::string seed,const std::string& delta,const std::string& endpoint,unsigned which){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS
  auto base=make(seed);auto ref=clone_without_postings(base);
  std::istringstream r(delta);need(ref.apply_changes(r,Store::Edit::Insert)==1,"corruption reference row");ref.rebuild_postings();
  auto& p0=base.outgoing_.at(base.lookup(endpoint));need(!p0.bits.empty()&&!p0.counts.empty(),"compressed corrupt target");
  if(which==0)p0.first_group=std::numeric_limits<Id>::max();
  if(which==1)p0.counts.pop_back();
  if(which==2)p0.bits.front()=0x80;
  if(which==3)p0.counts.front()=0;
  if(which==4)p0.total=std::numeric_limits<std::uint64_t>::max();
  const auto corrupt_out=base.outgoing_;
  auto next=clone_without_postings(base);Graph::PostingDeltaWitness w;std::istringstream x(delta);
  need(next.apply_changes(x,Store::Edit::Insert,nullptr,{},&w)==1&&w.valid,"corrupt proof effective row");
  need(!next.patch_single_postings(base,w,{})&&next.outgoing_.empty()&&next.incoming_.empty()&&eq(corrupt_out,base.outgoing_),"corrupt posting must not install");
  next.rebuild_postings();need(eq(next.outgoing_,ref.outgoing_)&&eq(next.incoming_,ref.incoming_),"exact legacy rebuild after decline");
  std::cout<<"ECPP_CORRUPT "<<which<<" 1\n";
#else
  (void)seed;(void)delta;(void)endpoint;(void)which;
#endif
 }
 static void run(){
  const auto h=iri("h"),o=iri("o"),f=iri("filler");std::string seven;
  for(unsigned i=0;i<7;++i)seven+=row({h,slot("pred",i),o})+"\n";
  seven+=row({f,slot("pred",7),f})+"\n";
  const auto eighth=row({h,slot("pred",7),o})+"\n";
  const auto a=make(seven);
  verify(a,eighth,Store::Edit::Insert,"inline_to_wah",h,false,true);
  const auto b=make(seven+eighth);
  verify(b,eighth,Store::Edit::Delete,"wah_to_inline",h,true,false);
  std::string wide=seven;
  for(unsigned i=0;i<16384;++i)wide+=row({slot("farS",i),p,slot("farO",i)})+"\n";
  wide+=row({f,iri("farPred"),f})+"\n";
  const auto c=make(wide);
  verify(c,row({h,iri("farPred"),o})+"\n",Store::Edit::Insert,"wide_budget_inline",h,false,false);
  const auto ninth=iri("ninth");
  const auto corruption_seed=seven+eighth+row({f,ninth,f})+"\n";
  for(unsigned i=0;i<5;++i)corrupt(corruption_seed,row({h,ninth,o})+"\n",h,i);
 }
};
}
int main(int argc,char**){
 if(argc!=1)return 2;
 try{
  std::cout<<"ECPP_MODE "<<mode<<' '<<s2<<'\n';
  for(unsigned e:{2079U,2080U,2081U}){
   auto rows=dense(64,e);auto g=build(rows);const auto t=missing(rows,64);
   (void)single(std::move(g),rows,t,true,e<2080?Expect::DensityDecline:Expect::Admitted,"boundary_"+std::to_string(e));
  }
  auto rows=dense(64,4096);auto g=build(rows);const Triple t{slot("s",0),p,slot("o",0)};
  g=single(std::move(g),rows,t,false,Expect::Admitted,"dense_delete");
  g=single(std::move(g),rows,t,true,Expect::Admitted,"dense_insert");
  g=single(std::move(g),rows,t,true,Expect::Admitted,"known_duplicate");
  const Triple newp{slot("s",1),slot("s",0),slot("o",1)};
  g=single(std::move(g),rows,newp,true,Expect::Admitted,"known_new_predicate");
  g=single(std::move(g),rows,newp,false,Expect::Admitted,"last_predicate_delete");
  const Triple self{slot("s",0),p,slot("s",0)};
  g=single(std::move(g),rows,self,true,Expect::Admitted,"self_new_endpoint");
  g=single(std::move(g),rows,self,false,Expect::Admitted,"self_last_endpoint");
  precancel(g,rows,t);postcopycancel(g,rows,t);
  g=single(std::move(g),rows,t,false,Expect::Admitted,"decline_after_copy",diag::Fault::DeclineAfterCopy);
  g=single(std::move(g),rows,t,true,Expect::Admitted,"after_decline_insert");
  const Triple unknown{slot("s",0),p,iri("unknown")};
  g=single(std::move(g),rows,unknown,false,Expect::LexicalDecline,"unknown_delete");
  g=single(std::move(g),rows,unknown,true,Expect::LexicalDecline,"novel_insert");
  const Triple lit{slot("s",1),p,number(7)};
  g=single(std::move(g),rows,lit,true,Expect::LexicalDecline,"literal_insert");
  auto after=rows;after.erase(t);after.insert(self);
  g=stage(std::move(g),rows,t,"DELETE DATA { "+row(t)+" }; INSERT DATA { "+row(self)+" }",std::move(after),1,1,Expect::MultiDecline,"multi_op");
  invalid(g,rows,t,"DELETE DATA { ?s "+p+" "+t[2]+" . }","invalid_var");
  invalid(g,rows,t,"DELETE { "+row(t)+" } WHERE { "+row(t)+" }","where_reject");
  invalid(g,rows,t,"INSERT DATA { GRAPH "+iri("g")+" { "+row(t)+" } }","named_reject");
  Rows sparse;for(unsigned i=0;i<4096;++i)sparse.insert({slot("sparseS",i),p,slot("sparseO",(i*17)%4096)});
  auto sg=build(sparse);const auto sparse_probe=*sparse.begin();
  (void)single(std::move(sg),sparse,sparse_probe,false,Expect::DensityDecline,"sparse_delete");
  auto retained_rows=dense(64,4096);Rows with_fill=retained_rows;std::vector<Triple> filler;
  for(unsigned i=0;i<8192;++i){Triple f{slot("fillS",i),p,slot("fillO",i)};filler.push_back(f);with_fill.insert(f);}
  auto fg=build(with_fill);
  // Bounded off-clock correctness setup: exact 64*128 removals, no giant parser request.
  for(unsigned first=0;first<filler.size();first+=128){
   std::string r="DELETE DATA { ";for(unsigned j=first;j<first+128;++j)r+=row(filler[j])+" ";r+="}";
   std::istringstream in(r);auto st=MemorySession::stage(fg,in,{});
   need(st.changes.deleted==128&&!st.changes.inserted,"exact bounded anchor removal");fg=std::move(st.store);
  }
  exact(fg,retained_rows,t);
  fg=single(std::move(fg),retained_rows,t,false,Expect::Admitted,"retained_dictionary_delete");
  fg=single(std::move(fg),retained_rows,t,true,Expect::Admitted,"retained_dictionary_insert");
  triplebit::detail::SwarDecodeTestAccess::run();
  std::cout<<"ECPP_TERMINAL "<<mode<<' '<<s2<<" 1\n";return std::cout?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
