// Genuine resident analyzed WPR combined correctness: no timing or filesystem.
#include <triplebit.hpp>
#ifdef TRIPLEBIT_TEST_WINNING_PAIR_ROUTE
#include "query/winning_pair_route_test.hpp"
#endif
#include <algorithm>
#include <array>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <stop_token>
#include <cstdint>
#include <utility>
#include <vector>
namespace {
using triplebit::Store;
using triplebit::Query;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
using Count=std::array<std::uint64_t,4>;
constexpr bool enabled=
#ifdef TRIPLEBIT_EXPERIMENTAL_WINNING_PAIR_ROUTE
 true;
#else
 false;
#endif
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
void reset(){
#ifdef TRIPLEBIT_TEST_WINNING_PAIR_ROUTE
 triplebit::detail::winning_pair_route_reset();
#endif
}
Count counts(){
#ifdef TRIPLEBIT_TEST_WINNING_PAIR_ROUTE
 auto x=triplebit::detail::winning_pair_route_counts();
 return {x.eligible,x.joined_rows,x.route_evaluations,x.winners};
#else
 return {};
#endif
}
void exact_work(Count c,std::uint64_t eligible,std::uint64_t winners){
#ifdef TRIPLEBIT_TEST_WINNING_PAIR_ROUTE
 need(c==Count{eligible,eligible,enabled?winners:eligible,winners},"exact same pair rows, only winning route arithmetic deferred");
#else
 (void)c;(void)eligible;(void)winners;
#endif
}
std::string term(std::string_view kind,std::size_t i){return "<urn:wpr:"+std::string(kind)+":"+std::to_string(i)+">";}
std::string var(std::size_t i){return "v"+std::to_string(i);}
Rows bag(Rows rows){std::sort(rows.begin(),rows.end());return rows;}
void emit(Rows& out,const Store::Row& row){out.emplace_back(row.begin(),row.end());}
std::string plan_wire(const triplebit::QueryPlan& p){
 std::ostringstream o;o<<static_cast<unsigned>(p.strategy)<<','<<p.workers<<',';
 if(p.first_pattern)o<<*p.first_pattern;else o<<'-';o<<',';
 if(p.estimated_join)o<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else o<<'-';
 o<<','<<p.patterns.size()<<','<<p.operators.size();
 for(const auto& x:p.patterns){o<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';
  if(x.subjects)o<<x.subjects->distinct<<':'<<x.subjects->peak;else o<<'-';o<<',';
  if(x.objects)o<<x.objects->distinct<<':'<<x.objects->peak;else o<<'-';}
 for(const auto& op:p.operators)o<<';'<<op;
 return o.str();
}
std::uint64_t digest(Rows rows){
 std::uint64_t h=14695981039346656037ULL;auto put=[&](unsigned char x){h^=x;h*=1099511628211ULL;};
 for(const auto& row:rows){for(const auto& col:row){for(unsigned char x:col)put(x);put(0);}put(255);}return h;
}
Store open_analyzed(const std::string& data,std::size_t predicates){
 std::istringstream in(data);return Store::build_analyzed(in,predicates);
}
struct Fixture{
 Query q;std::string data;Rows expected;std::size_t k;
 Fixture(std::size_t n,bool star,bool reversed=false,bool disjoint=false,std::size_t copies=1):k(n){
  std::vector<std::pair<std::size_t,std::size_t>> edges;
  for(std::size_t i=0;i<n;++i){
   auto [s,o]=disjoint?std::pair{2*i,2*i+1}:star?std::pair{std::size_t(0),i+1}:std::pair{i,i+1};
   if(reversed&&i%2)std::swap(s,o);edges.emplace_back(s,o);
   q.patterns.push_back({{true,var(s)},{false,term("p",i)},{true,var(o)}});
   for(std::size_t c=0;c<copies;++c)data+=term("v",s+c*128)+" "+term("p",i)+" "+term("v",o+c*128)+" .\n";
  }
  const auto first=edges.front().first,last=edges.back().second;
  q.projection={var(first),var(last),var(first)};
  // Only a single graph-row copy for disconnected cases. Connected copies share
  // one lexical component ID across each join; independent expected exact bag.
  for(std::size_t c=0;c<copies;++c)expected.push_back({term("v",first+c*128),term("v",last+c*128),term("v",first+c*128)});
 }
 Store analyzed()const{return open_analyzed(data,k);}
 Store ordinary()const{std::istringstream in(data);return Store::build(in);}
};
void natural(const char* label,const Store& st,const Query& q,const Rows& expected,std::uint64_t eligible,std::uint64_t winners,bool pair,std::size_t workers=1,std::size_t first=0,std::size_t second=1){
 reset();auto plan=st.explain(q,workers);exact_work(counts(),eligible,winners);
 need(plan.estimated_join.has_value()==pair,"exact optional chosen estimate");
 if(pair)need(plan.estimated_join->first==first&&plan.estimated_join->second==second,"exact first-on-tie pair");
 reset();Rows prof_rows;auto prof=st.profile(q,[&](const auto& x){emit(prof_rows,x);},workers);exact_work(counts(),eligible,winners);
 need(plan_wire(prof.plan)==plan_wire(plan)&&prof.output_rows==expected.size()&&bag(prof_rows)==bag(expected),"exact profile plan and independent lexical bag");
 reset();Rows rows;st.select_parallel(q,[&](const auto& x){emit(rows,x);},workers);exact_work(counts(),eligible,winners);
 need(bag(rows)==bag(expected)&&(workers>1||rows==prof_rows),"exact natural bag/order");
 std::cout<<"WPR "<<label<<' '<<rows.size()<<' '<<digest(bag(rows))<<' '<<plan_wire(plan)<<' '<<static_cast<unsigned>(prof.actual_strategy);
#ifdef TRIPLEBIT_TEST_WINNING_PAIR_ROUTE
 for(auto v:counts())std::cout<<' '<<v;
#endif
 std::cout<<'\n';
}
void forced(const Store& st,const Query& q,const Rows& expected,std::uint64_t eligible){
 for(auto algo:{Store::JoinAlgorithm::Merge,Store::JoinAlgorithm::Indexed,Store::JoinAlgorithm::Candidate}){
  reset();Rows rows;auto p=st.profile_join(q,algo,[&](const auto& x){emit(rows,x);});exact_work(counts(),eligible,1);
  need(bag(rows)==bag(expected)&&p.output_rows==expected.size()&&p.plan.estimated_join&&p.plan.estimated_join->first==0&&p.plan.estimated_join->second==1,"forced exact pair estimate and lexical bag");
  std::cout<<"WPR_FORCED "<<static_cast<unsigned>(p.actual_strategy)<<' '<<digest(bag(rows))<<' '<<plan_wire(p.plan)<<'\n';
 }
}
}
int main(){
 try{
  for(auto n:{2U,3U,16U,32U,33U}){
   Fixture f(n,true);auto st=f.analyzed();auto eligible=n<=32?n*(n-1)/2:0;
   natural(("star"+std::to_string(n)).c_str(),st,f.q,f.expected,eligible,eligible?1:0,eligible!=0);
   if(n==16)forced(st,f.q,f.expected,eligible);
  }
  for(auto n:{16U,32U}){
   Fixture f(n,false);auto st=f.analyzed();natural(("chain"+std::to_string(n)).c_str(),st,f.q,f.expected,n-1,1,true);
   Fixture rev(n,true,true);auto rt=rev.analyzed();natural(("reversed"+std::to_string(n)).c_str(),rt,rev.q,rev.expected,n*(n-1)/2,1,true);
  }
  Fixture f(16,true);auto st=f.analyzed();natural("no-stats",f.ordinary(),f.q,f.expected,0,0,false);
  auto missing=f.q;missing.patterns[0].predicate.text=term("missing",0);natural("missing",st,missing,{},0,0,false);
  auto bound=f.q;bound.patterns[0].object={false,term("v",1)};natural("bound",st,bound,f.expected,0,0,false);
  auto repeated=f.q;repeated.patterns[0].object=repeated.patterns[0].subject;natural("repeated",st,repeated,{},0,0,false);
  auto zero=f.q;zero.limit=0;natural("zero",st,zero,{},0,0,false);
  Fixture dis(8,false,false,true);auto ds=dis.analyzed();natural("disjoint",ds,dis.q,dis.expected,0,0,false);
  Fixture heterogeneous(3,true);
  for(std::size_t p=0;p<2;++p)for(std::size_t k=0;k<7;++k)
   heterogeneous.data+=term("v",0)+" "+term("p",p)+" "+term("extra",100*p+k)+" .\n";
  auto hs=heterogeneous.analyzed();
  natural("strict-second-winner",hs,heterogeneous.q,Rows(64,heterogeneous.expected.front()),3,2,true,1,2,0);
  Fixture parallel(3,true,false,false,4096);auto ps=parallel.analyzed();natural("parallel-requested2",ps,parallel.q,parallel.expected,3,1,true,2);
  Fixture dense(8,true);
  for(std::size_t i=0;i<8;++i)dense.data+=term("v",0)+" "+term("p",i)+" "+term("dense",i)+" .\n";
  Rows dense_expected;
  // Independent RDF result: 2^8 leaf assignments, two last-leaf values each 128 times.
  for(std::size_t i=0;i<128;++i){
   dense_expected.push_back({term("v",0),term("v",8),term("v",0)});
   dense_expected.push_back({term("v",0),term("dense",7),term("v",0)});
  }
  auto dense_store=dense.analyzed();
  need(plan_wire(dense_store.explain(dense.q))=="6,1,-,0:1:4,8,0;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1","independent dense8 exact plan");
  natural("dense8",dense_store,dense.q,dense_expected,28,1,true);
  std::stop_source cancel;cancel.request_stop();bool stopped=false;reset();
  try{st.select_parallel(f.q,[](const auto&){throw std::logic_error("cancel emitted");},1,cancel.get_token());}catch(const std::runtime_error& e){stopped=std::string_view(e.what())=="query cancelled";}
  need(stopped,"exact cancellation");exact_work(counts(),0,0);
  std::cout<<"WPR_PASS\n";return 0;
 }catch(const std::exception& e){std::cerr<<"WPR_FAIL "<<e.what()<<'\n';return 2;}
}
