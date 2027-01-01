// HARD source-only focused fixture; no execution authority.
#error "HARD HOLD: BHES focused helper requires separately reviewed activation"
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <initializer_list>
#include <map>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#ifdef TRIPLEBIT_BUFFERED_HUB_EXACT_SCHEDULE
#if TRIPLEBIT_BUFFERED_HUB_EXACT_SCHEDULE != 1
#error "BHES mode must be absent or exact 1"
#endif
constexpr unsigned mode=1;
#else
constexpr unsigned mode=0;
#endif
namespace {
using triplebit::Store;
using triplebit::Query;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
void need(bool value,const char* why){if(!value)throw std::logic_error(why);}
std::string iri(std::string x){return "<urn:bhes:"+x+">";}
std::string leaf(unsigned i,unsigned j){return iri("leaf"+std::to_string(i)+"_"+std::to_string(j));}
std::string var(unsigned i){return "v"+std::to_string(i);}
struct Fixture{
 std::vector<unsigned> sizes;
 std::vector<bool> reverse,constant;
 std::vector<unsigned> sequence;
 std::string hub=iri("hub");
 std::string data,where,projection;
 Fixture(std::vector<unsigned> counts,bool mixed=false,bool permute=false):sizes(std::move(counts)),reverse(sizes.size()),constant(sizes.size()),sequence(sizes.size()){
  const auto n=static_cast<unsigned>(sizes.size());std::iota(sequence.begin(),sequence.end(),0U);
  if(permute)std::reverse(sequence.begin(),sequence.end());
  projection="?h";
  for(unsigned i=0;i<n;++i){
   reverse[i]=mixed&&i%2!=0;
   constant[i]=mixed&&sizes[i]==1&&i%3==0;
   const auto p=iri("p"+std::to_string(i));
   if(!constant[i])projection+=" ?"+var(i);
   for(unsigned j=0;j<sizes[i];++j)
    data+=(reverse[i]?leaf(i,j)+" "+p+" "+hub:hub+" "+p+" "+leaf(i,j))+" .\n";
  }
  for(const auto i:sequence){
   const auto term=constant[i]?leaf(i,0):"?"+var(i);
   const auto p=iri("p"+std::to_string(i));
   where+=(reverse[i]?term+" "+p+" ?h":"?h "+p+" "+term)+" . ";
  }
 }
 Store build()const{std::istringstream in(data);return Store::build(in);}
 Query parse(std::string prefix,std::string suffix={})const{
  std::istringstream in(prefix+" WHERE { "+where+" } "+suffix);
  auto q=triplebit::parse_query(in);
  need(!q.group&&q.patterns.size()==sizes.size(),"exact parsed basic query");return q;
 }
 Rows oracle()const{
  auto order=sequence;
  std::stable_sort(order.begin(),order.end(),[&](unsigned a,unsigned b){
   if(sizes[a]!=sizes[b])return sizes[a]<sizes[b];
   return constant[a]&&!constant[b];
  });
  Rows rows;std::vector<unsigned> chosen(sizes.size());
  const auto rec=[&](auto&& self,std::size_t depth)->void{
   if(depth==order.size()){
    std::vector<std::string> row{hub};
    for(unsigned i=0;i<sizes.size();++i)if(!constant[i])row.push_back(leaf(i,chosen[i]));
    rows.push_back(std::move(row));return;
   }
   const auto i=order[depth];
   for(unsigned j=0;j<sizes[i];++j){chosen[i]=j;self(self,depth+1);}
  };
  rec(rec,0);return rows;
 }
};
Rows select(const Store& g,const Query& q){
 Rows rows;g.select(q,[&](const Store::Row& row){std::vector<std::string> copy;for(const auto& v:row)copy.emplace_back(v);rows.push_back(std::move(copy));});return rows;
}
void emit(std::string_view label,std::size_t rows){std::cout<<"BHES_CASE "<<label<<' '<<rows<<" 1\n";}
void complete(std::string_view label,const Fixture& f,bool cutoff=false){
 const auto g=f.build();const auto q=f.parse("SELECT "+f.projection);
 const auto expected=f.oracle();
 need(g.explain(q,1).strategy==Strategy::MergeJoin,"exact natural merge shape");
 need(select(g,q)==expected,"exact ordered full result");
 if(cutoff){
  const auto narrowed=f.parse("SELECT "+f.projection,"OFFSET 2 LIMIT 5");
  const auto first=std::min<std::size_t>(2,expected.size()),last=std::min(first+5,expected.size());
  need(select(g,narrowed)==Rows(expected.begin()+first,expected.begin()+last),"exact cutoff sequence");
  need(g.ask(f.parse("ASK"))&&g.ask_parallel(f.parse("ASK"),1),"exact ASK positive");
  const auto distinct=f.parse("SELECT DISTINCT ?h");
  need(select(g,distinct)==Rows{{f.hub}},"exact distinct projection");
  std::stop_source stop;stop.request_stop();bool caught=false;
  try{g.select_parallel(q,[](const Store::Row&){throw std::logic_error("unexpected precancel row");},1,stop.get_token());}
  catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
  need(caught,"exact pre-cancel");
  std::stop_source later;std::size_t seen=0;caught=false;
  try{g.select_parallel(q,[&](const Store::Row& row){need(!row.empty(),"nonempty cancellation row");++seen;later.request_stop();},1,later.get_token());}
  catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
  need(caught&&seen==1,"exact callback cancellation");
  need(select(g,q)==expected,"immutable next query after cancellation");
  Rows forced;
  const auto prof=g.profile_join(q,Store::JoinAlgorithm::Merge,[&](const Store::Row& row){std::vector<std::string> copy;for(const auto& v:row)copy.emplace_back(v);forced.push_back(std::move(copy));});
  need(prof.actual_strategy==Strategy::MergeJoin&&forced==expected,"exact forced legacy merge results");
 }
 emit(label,expected.size());
}
std::vector<unsigned> counts(unsigned k,std::initializer_list<unsigned> head){
 std::vector<unsigned> x(k,1);need(head.size()<=x.size(),"bounded fixture head");std::copy(head.begin(),head.end(),x.begin());return x;
}
void stream(std::string_view label,std::vector<unsigned> sizes){
 const Fixture f(std::move(sizes));const auto g=f.build();const auto q=f.parse("ASK");
 need(g.explain(q).strategy==Strategy::MergeJoin&&g.ask(q),"exact natural streamed ASK");
 emit(label,1);
}
void shared_leaf(){
 Fixture f(counts(8,{2,2,2,2,2}));const auto g=f.build();
 auto q=f.parse("SELECT "+f.projection);
 // Reuse a leaf in a second pattern, preserving source predicate and hub.
 // Original distinct leaf IDs have no overlap; candidate must decline and
 // generic join must produce the exact empty result.
 q.patterns[1].object.text=q.patterns[0].object.text;
 q.projection.erase(std::find(q.projection.begin(),q.projection.end(),var(1)));
 need(g.explain(q).strategy==Strategy::MergeJoin&&select(g,q).empty(),"shared leaf exact empty");
 emit("shared_leaf",0);
}
void repeated_hub(){
 Fixture f(counts(8,{2,2,2,2,2}));
 // The first predicate is replaced with one self-loop. Add it after the
 // two unused distinct leaf rows: repeated slot condition must reject
 // those rows, independent of any group's cardinality.
 f.data+=f.hub+" "+iri("p0")+" "+f.hub+" .\n";
 const auto g=f.build();
 auto q=f.parse("SELECT "+f.projection);
 q.patterns[0].object.text="h";
 q.projection.erase(std::find(q.projection.begin(),q.projection.end(),var(0)));
 need(g.explain(q).strategy==Strategy::MergeJoin,"repeated hub natural route");
 const auto rows=select(g,q);
 // Predicate p0 has exactly one self-loop, remaining four double leaves
 // and three singleton leaves, all independent and exact.
 need(rows.size()==16,"repeated hub exact 16 rows");
 auto sorted=rows;std::sort(sorted.begin(),sorted.end());
 auto expected=Fixture(counts(8,{1,2,2,2,2})).oracle();
 for(auto& row:expected)row.erase(row.begin()+1);
 std::sort(expected.begin(),expected.end());
 need(sorted==expected,"repeated hub exact full bag");
 emit("repeated_hub",16);
}
void missing(){
 Fixture f(counts(8,{2,2,2,2,2}));const auto g=f.build();auto q=f.parse("ASK");
 q.patterns[0].predicate.text=iri("absent");
 need(!g.ask(q),"exact missing predicate ASK");emit("missing",0);
}
}
int main(int argc,char**){
 if(argc!=1)return 2;
 try{
  std::cout<<"BHES_MODE "<<mode<<"\n";
  complete("dense8",Fixture(std::vector<unsigned>(8,2)),true);
  complete("dense16",Fixture(counts(16,{2,2,2,2,2}),true,true));
  complete("dense32",Fixture(counts(32,{2,2,2,2,2}),true,true));
  complete("boundary15",Fixture(counts(8,{3,5,5})));
  complete("boundary16",Fixture(counts(8,{2,2,2,2,2})));
  complete("boundary18",Fixture(counts(8,{2,3,3,3})));
  complete("sparse_singletons",Fixture(std::vector<unsigned>(8,1)));
  complete("single_wide",Fixture(counts(8,{12})));
  complete("k7",Fixture(std::vector<unsigned>(7,2)));
  complete("k33",Fixture(counts(33,{2,2,2,2,2})));
  stream("one_streamed",counts(8,{513,40,40,40,40,40,40,40}));
  stream("two_streamed",counts(8,{513,513,40,40,40,40,40,40}));
  shared_leaf();repeated_hub();missing();
  std::cout<<"BHES_TERMINAL "<<mode<<" 1\n";return std::cout?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
