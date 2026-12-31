// Genuine resident natural serial MergeJoin dead-pair admission; correctness only.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
#include "query/natural_merge_dead_pair_test.hpp"
#endif
#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace {
using triplebit::Query;
using triplebit::Store;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
using Edges=std::vector<std::pair<std::size_t,std::size_t>>;
using Count=std::array<std::uint64_t,8>;
constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_NATURAL_MERGE_DEAD_PAIR
 true;
#else
 false;
#endif
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
void reset(){
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 triplebit::detail::mdp_reset();
#endif
}
Count counts(){
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 const auto c=triplebit::detail::mdp_counts();
 return {c.calls,c.admitted,c.omitted,c.visits,c.eligible,c.witnesses,c.witness_absent,c.witness_interior};
#else
 return {};
#endif
}
void add(Rows& out,const Store::Row& row){out.emplace_back(row.begin(),row.end());}
Rows bag(Rows rows){std::sort(rows.begin(),rows.end());return rows;}
std::uint64_t digest(const Rows& rows){
 std::uint64_t h=14695981039346656037ULL;
 auto put=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
 for(const auto& r:rows){for(const auto& c:r){for(unsigned char ch:c)put(ch);put(0);}put(255);}
 return h;
}
std::string term(const char* kind,std::size_t i){return "<urn:mdp:"+std::string(kind)+":"+std::to_string(i)+">";}
std::string var(std::size_t i){return "v"+std::to_string(i);}
Edges chain(std::size_t n){Edges e;for(std::size_t i=0;i<n;++i)e.emplace_back(i,i+1);return e;}
Edges star(std::size_t n){Edges e;for(std::size_t i=0;i<n;++i)e.emplace_back(0,i+1);return e;}
Edges cycle(std::size_t n){auto e=chain(n);e.back().second=0;return e;}
Edges disjoint(std::size_t n){Edges e;for(std::size_t i=0;i<n;++i)e.emplace_back(2*i,2*i+1);return e;}
Edges reversed(std::size_t n){Edges e;for(std::size_t i=0;i<n;++i)e.emplace_back(i%2,1-i%2);return e;}
Edges two_hubs(std::size_t n){Edges e;for(std::size_t i=0;i<n;++i)e.emplace_back(i%2,i+2);return e;}
// Actual current main public persisted-analyze -> eager open, ordinary isolated
// file fixture only. No added resident-analysis API or protected disk claim.
struct Temp{
 std::filesystem::path root=std::filesystem::temp_directory_path()/("triplebit-mdp-main-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
 Temp(){need(std::filesystem::create_directory(root),"owned isolated temp");}
 ~Temp(){std::error_code ec;std::filesystem::remove_all(root,ec);}
};
Store open_analyzed(const std::string& data,std::size_t predicates){
 Temp temp;const auto path=temp.root/"store.tb";std::istringstream in(data);
 Store::build(in).save(path);need(Store::analyze(path)==predicates,"actual current-main persisted analysis");
 return Store::open(path); // Eager resident, not bounded disk.
}
struct Fixture {
 Query q;std::string data,body;Rows expected;std::size_t predicates;
 explicit Fixture(const Edges& e,std::size_t p0_rows=1):predicates(e.size()){
  for(std::size_t i=0;i<e.size();++i){auto [s,o]=e[i];
   q.patterns.push_back({{true,var(s)},{false,term("p",i)},{true,var(o)}});
   data+=term("v",s)+" "+term("p",i)+" "+term("v",o)+" .\n";
   body+="?"+var(s)+" "+term("p",i)+" ?"+var(o)+" . ";
  }
  for(std::size_t i=1;i<p0_rows;++i)data+=term("dead-s",i)+" "+term("p",0)+" "+term("dead-o",i)+" .\n";
  q.projection={var(e.back().second),var(e.front().first),var(e.front().first)};
  expected={{term("v",e.back().second),term("v",e.front().first),term("v",e.front().first)}};
 }
 Store analyzed()const{return open_analyzed(data,predicates);}
 Store ordinary()const{std::istringstream in(data);return Store::build(in);}
};
std::string plan_wire(const triplebit::QueryPlan& p){
 std::ostringstream o;o<<static_cast<unsigned>(p.strategy)<<','<<p.workers<<',';
 if(p.first_pattern)o<<*p.first_pattern;else o<<'-';o<<',';
 if(p.estimated_join)o<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else o<<'-';
 o<<','<<p.patterns.size()<<','<<p.operators.size();
 for(const auto& x:p.patterns){
  o<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';
  if(x.subjects)o<<x.subjects->distinct<<':'<<x.subjects->peak;else o<<'-';o<<',';
  if(x.objects)o<<x.objects->distinct<<':'<<x.objects->peak;else o<<'-';
 }
 for(const auto& op:p.operators)o<<';'<<op;
 return o.str();
}
void scene(const char* label,const Store& s,const Query& q,const Rows& expected,Strategy route,bool omit,std::size_t workers=1){
 reset();auto plan=s.explain(q,workers);const auto plan_count=counts();
 need(plan.strategy==route,"exact explain route");
 reset();Rows reference;auto prof=s.profile(q,[&](const auto& r){add(reference,r);},workers);const auto profile_count=counts();
 need(prof.actual_strategy==route&&plan_wire(prof.plan)==plan_wire(plan)&&prof.output_rows==expected.size()&&bag(reference)==bag(expected),"exact independent lexical bag and profile plan");
 reset();Rows actual;s.select_parallel(q,[&](const auto& r){add(actual,r);},workers);const auto observed=counts();
 need(actual==reference,"exact natural ordered lexical sequence");
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 need(plan_count==profile_count,"explain and profile exact original pair work");
 need(profile_count[5]==0&&profile_count[6]==0&&profile_count[7]==0,"explicit plan and profile never classify witness");
 if(enabled&&omit)need(observed==Count{0,0,1,0,0,1,0,static_cast<std::uint64_t>(q.patterns.size()-2)}&&profile_count[0]==1&&profile_count[1]==1&&profile_count[2]==0&&profile_count[3]>0,"actual certified hub bypassed all pair work including stats admission");
 else need(std::equal(observed.begin(),observed.begin()+5,profile_count.begin()),"untouched exact pair work");
 if(!enabled)need(observed==profile_count,"OFF never classifies witness");
#endif
 std::cout<<"MDP_SCENE "<<label<<' '<<actual.size()<<' '<<digest(actual)<<' '<<digest(bag(actual))<<' '<<plan_wire(plan)<<'\n';
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 std::cout<<"MDP_COUNTS "<<label;for(unsigned i=0;i<5;++i)std::cout<<' '<<profile_count[i];for(unsigned i=0;i<5;++i)std::cout<<' '<<observed[i];std::cout<<'\n';
 std::cout<<"MDP_WITNESS "<<label<<' '<<observed[5]<<' '<<observed[6]<<' '<<observed[7]<<'\n';
#else
 (void)plan_count;(void)profile_count;(void)observed;(void)omit;
#endif
}
void shape(const char* label,const Edges& e,Strategy route,bool omit,std::size_t p0_rows=1){
 Fixture f(e,p0_rows);auto s=f.analyzed();scene(label,s,f.q,f.expected,route,omit);
}
// Exact test-only witness counts after natural select in scene().
void expect_witness(std::uint64_t attempts,std::uint64_t absent,std::uint64_t interior){
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 const auto c=counts();
 need(c[5]==(enabled?attempts:0)&&c[6]==(enabled?absent:0)&&c[7]==(enabled?interior:0),"exact hub witness path/count");
#else
 (void)attempts;(void)absent;(void)interior;
#endif
}
void new_witness_controls(){
 Fixture f(star(16));auto s=f.analyzed();auto same_pred=f.q;
 // Independent leaf slots but the same fixed predicate: semantic admission
 // must not depend on an unnecessary uniqueness scan.
 for(auto& p:same_pred.patterns)p.predicate=same_pred.patterns.front().predicate;
 scene("same-predicate-independent-leaf",s,same_pred,Rows{{term("v",1),term("v",0),term("v",0)}},Strategy::MergeJoin,true);
 expect_witness(1,0,14);
 auto permuted=f.q;std::reverse(permuted.patterns.begin(),permuted.patterns.end());
 scene("reordered-independent-leaf",s,permuted,f.expected,Strategy::MergeJoin,true);
 expect_witness(1,0,14);
 auto mixed=star(16);for(std::size_t i=1;i+1<mixed.size();i+=2)std::swap(mixed[i].first,mixed[i].second);
 shape("mixed-direction-independent-leaf",mixed,Strategy::MergeJoin,true);
 expect_witness(1,0,14);
 // First and last share exactly one slot but the first interior edge does
 // not support it. The sole-candidate witness must reject, not miss a hub.
 auto interior=chain(16);std::rotate(interior.begin()+1,interior.begin()+2,interior.end());
 shape("global-hub-interior-reject",interior,Strategy::SemiJoin,false);
 expect_witness(1,1,1);
 // First and last share both endpoint slots. K+1 total slots still holds
 // because the middle has an independent slot; preserve legacy tie/order.
 auto double_end=chain(16);double_end.back()={0,1};double_end[7].second=17;
 shape("two-endpoint-witness-legacy",double_end,Strategy::SemiJoin,false);
 expect_witness(1,0,0);
 shape("disjoint-endpoint-witness",chain(16),Strategy::SemiJoin,false);
 expect_witness(1,1,0);
}
void controls(){
 Fixture f(star(16));auto s=f.analyzed();auto q=f.q;
 scene("no-stats",f.ordinary(),q,f.expected,Strategy::MergeJoin,false);
 auto known=q;known.patterns[0].object={false,term("v",1)};
 scene("known-bound-hub",s,known,f.expected,Strategy::MergeJoin,false);
 auto variable=q;variable.patterns[0].predicate={true,"pred"};
 scene("variable-predicate-hub",s,variable,Rows(16,f.expected.front()),Strategy::SemiJoin,false);
 auto same=q;same.patterns[0].object=same.patterns[0].subject;
 scene("same-endpoint",s,same,{},Strategy::MergeJoin,false);
 auto absent=q;absent.patterns[0].predicate.text=term("absent",0);
 scene("missing",s,absent,{},Strategy::Empty,false);
 auto distinct=q;distinct.distinct=true;scene("distinct",s,distinct,f.expected,Strategy::MergeJoin,false);
 auto limit=q;limit.limit=1;scene("limit",s,limit,f.expected,Strategy::MergeJoin,false);
 auto offset=q;offset.offset=1;scene("offset",s,offset,{},Strategy::MergeJoin,false);
 auto zero=q;zero.limit=0;scene("zero-limit",s,zero,{},Strategy::Empty,false);
 scene("requested2",s,q,f.expected,Strategy::MergeJoin,false,2);
 // Retain the earlier nonhub adverse classes as direct public SELECT controls.
 Fixture ch(chain(16));auto cs=ch.analyzed();
 auto cb=ch.q;cb.patterns[0].subject={false,term("v",0)};cb.projection={var(16),var(1),var(1)};
 scene("known-bound-endpoint",cs,cb,Rows{{term("v",16),term("v",1),term("v",1)}},Strategy::SemiJoin,false);
 auto cv=ch.q;cv.patterns[0].predicate={true,"pred"};
 scene("variable-predicate",cs,cv,ch.expected,Strategy::SemiJoin,false);
 auto ce=ch.q;ce.patterns[0].object=ce.patterns[0].subject;
 scene("same-endpoint-chain",cs,ce,{},Strategy::SemiJoin,false);
 scene("chain-no-stats",ch.ordinary(),ch.q,ch.expected,Strategy::SemiJoin,false);
 for(auto algo:{Store::JoinAlgorithm::Merge,Store::JoinAlgorithm::Indexed}){
  reset();Rows actual;auto p=s.profile_join(q,algo,[&](const auto& row){add(actual,row);});
  need(bag(actual)==bag(f.expected),"forced exact lexical bag");
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
  need(counts()[0]==1&&counts()[3]>0,"forced planner never omitted");
#endif
  std::cout<<"MDP_FORCED "<<static_cast<unsigned>(p.actual_strategy)<<' '<<digest(bag(actual))<<' '<<plan_wire(p.plan)<<'\n';
 }
 auto ask=q;ask.form=Query::Form::Ask;ask.projection.clear();
 reset();need(s.ask(ask),"exact ASK result");
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 need(counts()[0]==1&&counts()[3]>0,"ASK never omitted");
#endif
 auto nested=open_analyzed(f.data+term("outer",0)+" "+term("outerp",0)+" "+term("outerv",0)+" .\n",17);
 std::istringstream nested_text("SELECT ?x ?v16 WHERE { "+term("outer",0)+" "+term("outerp",0)+" ?x . OPTIONAL { "+f.body+" } }");
 auto nq=triplebit::parse_query(nested_text);reset();Rows actual;nested.select(nq,[&](const auto& r){add(actual,r);});
 need(actual==Rows{{term("outerv",0),term("v",16)}},"nested exact lexical row");
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 need(counts()[0]>=1&&counts()[3]>0,"nested planner not omitted");
#endif
 std::istringstream ordered_text("SELECT ?v16 ?v0 WHERE { "+f.body+" } ORDER BY ?v16");
 auto oq=triplebit::parse_query(ordered_text);reset();Rows ordered;s.select(oq,[&](const auto& r){add(ordered,r);});
 need(ordered==Rows{{term("v",16),term("v",0)}},"ordered algebra exact lexical row");
#ifdef TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR
 need(counts()[0]>=1&&counts()[3]>0,"ordered algebra not omitted");
#endif
 // Real two-hub-row fixture verifies sequence and cancellation prefix, plus immutable old generation.
 Fixture multi(star(16));
 for(std::size_t i=0;i<16;++i)multi.data+=term("hub",1)+" "+term("p",i)+" "+term("leaf",i)+" .\n";
 multi.expected.push_back({term("leaf",15),term("hub",1),term("hub",1)});
 auto ms=multi.analyzed();scene("two-key-bag",ms,multi.q,multi.expected,Strategy::MergeJoin,true);
 std::stop_source pre;pre.request_stop();bool cancelled=false;
 try{ms.select_parallel(multi.q,[](const auto&){throw std::logic_error("pre-cancel emitted");},1,pre.get_token());}
 catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
 need(cancelled,"pre-cancel exact");
 auto prefix=[&](bool profile){Rows rows;std::stop_source stop;bool caught=false;
  auto emit=[&](const auto& r){add(rows,r);stop.request_stop();};
  try{if(profile)(void)ms.profile(multi.q,emit,1,stop.get_token());else ms.select_parallel(multi.q,emit,1,stop.get_token());}
  catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
  need(caught&&rows.size()==1,"exact callback cancel prefix");return rows;
 };
 need(prefix(true)==prefix(false),"identical callback cancellation result");
 bool thrown=false;try{ms.select(multi.q,[](const auto&){throw std::logic_error("mdp callback");});}
 catch(const std::logic_error& e){thrown=std::string_view(e.what())=="mdp callback";}
 need(thrown,"exact callback exception");
 std::istringstream edit("INSERT DATA { "+term("v",0)+" "+term("p",0)+" "+term("new",1)+" . }");
 const auto updated=triplebit::experimental::MemorySession::stage(ms,edit,{});
 need(updated.changes.inserted==1&&updated.changes.deleted==0,"actual immutable generation edit");
 auto want=multi.expected;want.push_back(multi.expected.front());
 scene("changed-no-stats",updated.store,multi.q,want,Strategy::MergeJoin,false);
 scene("retained-old",ms,multi.q,multi.expected,Strategy::MergeJoin,true);
 // Existing ordinary isolated disk control, never protected runtime.
 Temp temp;
 const auto path=temp.root/"store.tb";f.ordinary().save(path);need(Store::analyze(path)==16,"persisted actual analyze");
 auto disk=Store::open_disk(path,1024*1024);scene("disk",disk,q,f.expected,Strategy::IndexedJoin,false);
 std::cout<<"MDP_CONTROLS exact nested ordered forced ask cancel callback old-generation disk\n";
}
}
int main(){
 shape("chain2",chain(2),Strategy::MergeJoin,false);
 shape("chain8",chain(8),Strategy::SemiJoin,false);
 shape("chain15",chain(15),Strategy::SemiJoin,false);
 shape("chain16",chain(16),Strategy::SemiJoin,false);
 shape("chain17",chain(17),Strategy::SemiJoin,false);
 shape("chain31",chain(31),Strategy::SemiJoin,false);
 shape("chain32",chain(32),Strategy::SemiJoin,false);
 shape("cycle32",cycle(32),Strategy::SemiJoin,false);
 shape("disjoint32",disjoint(32),Strategy::SemiJoin,false);
 shape("disjoint33",disjoint(33),Strategy::SemiJoin,false);
 shape("star15",star(15),Strategy::MergeJoin,false);
 shape("star16",star(16),Strategy::MergeJoin,true);
 shape("star32",star(32),Strategy::MergeJoin,true);
 shape("star33",star(33),Strategy::MergeJoin,false);
 shape("star-15-ratio",star(16),Strategy::MergeJoin,true,15);
 shape("star-16-ratio",star(16),Strategy::IndexedJoin,false,16);
 shape("two-hubs32",two_hubs(32),Strategy::SemiJoin,false);
 shape("identical-reversed32",reversed(32),Strategy::MergeJoin,false);
 expect_witness(0,0,0);
 auto duplicate=star(16);duplicate.back().second=duplicate[1].second;
 shape("dense-repeated-opposite",duplicate,Strategy::MergeJoin,false);
 expect_witness(0,0,0);
 shape("skew-chain16",chain(16),Strategy::SemiJoin,false,49);
 Fixture r(reversed(32));auto q=r.q;q.patterns[2].predicate=q.patterns[0].predicate;
 scene("repeated-predicate",r.analyzed(),q,r.expected,Strategy::MergeJoin,false);
 expect_witness(0,0,0);
 new_witness_controls();
 controls();std::cout<<"MDP_EXACT_PASS private diagnostics no timing\n";
}
