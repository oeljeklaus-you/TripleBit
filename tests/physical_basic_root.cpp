#include <triplebit.hpp>
#include "query/basic_root_test.hpp"
#include "query/parallel/query_workers.hpp"

#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
#include <unistd.h>

namespace {
using triplebit::Store;
using triplebit::Dataset;
using triplebit::QueryPlan;
using triplebit::QueryProfile;
using Strategy=QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
void need(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
triplebit::Query parse(std::string text){std::istringstream in(std::move(text));return triplebit::parse_query(in);}
Store build(const std::string& text){std::istringstream in(text);return Store::build(in);}
std::string iri(char c,std::size_t i){return "<urn:v1b:"+std::string(1,c)+std::to_string(i)+">";}
const std::string p="<urn:v1b:p>",q="<urn:v1b:q>",a=iri('a',0),b=iri('b',0);
std::string triple(const std::string& s,const std::string& p,const std::string& o){return s+" "+p+" "+o+" .\n";}
Rows bag(Rows rows){std::sort(rows.begin(),rows.end());return rows;}
std::uint64_t digest(const Rows& rows){
 std::uint64_t h=14695981039346656037ULL;
 const auto add=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
 for(const auto& row:rows){for(const auto& v:row){for(unsigned char c:v)add(c);add(0);}add(255);}return h;
}
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
using Stage=triplebit::detail::BasicRootStage;
using Observation=triplebit::detail::BasicRootObservation;
struct Trace{
 std::array<Observation,256> events{};
 std::size_t used=0;
 void add(const Observation& e){need(used<events.size(),"bounded root diagnostic events");events[used++]=e;}
 std::size_t count(Stage stage)const{std::size_t n=0;for(std::size_t i=0;i<used;++i)n+=events[i].stage==stage;return n;}
 const Observation& one(Stage stage)const{
  need(count(stage)==1,"one boundary observation");
  for(std::size_t i=0;i<used;++i)if(events[i].stage==stage)return events[i];
  throw std::logic_error("unreachable stage");
 }
 void print()const{
  for(std::size_t i=0;i<used;++i){const auto& e=events[i];std::cout<<" ["<<unsigned(e.stage)<<','<<unsigned(e.intended)<<','<<unsigned(e.serial)<<','<<unsigned(e.actual)<<','<<e.selected_workers<<','<<e.actual_workers<<','<<e.seed<<','<<e.pair_seed<<','<<e.patterns<<']';}
 }
};
thread_local Trace* current=nullptr;
struct Observe{
 Trace trace; Trace* old=current; decltype(triplebit::detail::basic_root_observer) previous=triplebit::detail::basic_root_observer;
 Observe(){current=&trace;triplebit::detail::basic_root_observer=[](const Observation& e){current->add(e);};}
 ~Observe(){current=old;triplebit::detail::basic_root_observer=previous;}
};
void root_trace(const Trace& t,const QueryProfile& p,bool plan){
 need(t.count(Stage::Planned)==1&&t.count(Stage::ReserveRequest)==1&&t.count(Stage::Bound)==1&&t.count(Stage::Dispatch)==1,"one actual basic root plan/bind/dispatch");
 const auto& chosen=t.one(Stage::Planned);const auto& bound=t.one(Stage::Bound);const auto& dispatch=t.one(Stage::Dispatch);
 need(chosen.intended==bound.intended&&chosen.intended==dispatch.intended&&chosen.serial==bound.serial&&chosen.seed==dispatch.seed&&chosen.pair_seed==dispatch.pair_seed,"descriptor preserved exactly");
 need(bound.actual==dispatch.actual&&bound.actual_workers==dispatch.actual_workers&&p.actual_strategy==dispatch.actual&&p.workers==dispatch.actual_workers,"actual root profile matches bound decision");
 if(plan)need(p.plan.strategy==chosen.intended&&p.plan.workers==chosen.selected_workers,"public intended plan distinct from actual root");
 else need(t.count(Stage::Describe)==0&&t.count(Stage::ExplainEstimate)==0,"no hidden explain cursor/estimate");
}
#endif
std::string plan_key(const QueryPlan& p){
 std::ostringstream out;out<<unsigned(p.strategy)<<','<<p.workers<<',';
 if(p.first_pattern)out<<*p.first_pattern;else out<<'-';
 if(p.estimated_join)out<<':'<<p.estimated_join->first<<','<<p.estimated_join->second<<','<<p.estimated_join->rows;
 for(const auto& x:p.patterns){out<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks;
  for(const auto* e:{&x.subjects,&x.objects}){out<<',';if(*e)out<<(*e)->distinct<<':'<<(*e)->peak;else out<<'-';}}
 for(const auto& x:p.operators)out<<':'<<x;return out.str();
}
void profile_receipt(const std::string& label,const QueryProfile& p,const Rows& rows){
 std::cout<<"V1B_CASE "<<label<<" rows="<<rows.size()<<" bag="<<digest(bag(rows))<<" actual="<<unsigned(p.actual_strategy)<<" workers="<<p.workers<<" plan="<<plan_key(p.plan)<<" output="<<p.output_rows;
}
QueryProfile verify(const std::string& label,const Store& st,const std::string& sql,const Rows& want,
                    std::size_t workers=1,bool runtime=false,std::optional<Strategy> expected={},bool basic=true){
 Rows got;
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
 Observe observe;
#endif
 const auto emit=[&](const Store::Row& r){got.emplace_back(r.begin(),r.end());};
 const auto query=parse(sql);
 const auto result=runtime?st.profile_runtime(query,emit,workers):st.profile(query,emit,workers);
 need(bag(got)==bag(want)&&result.output_rows==want.size(),"independent exact lexical bag");
 if(expected)need(result.actual_strategy==*expected,"exact actual route");
 const bool has_plan=!runtime||!result.plan.patterns.empty();
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
 if(basic)root_trace(observe.trace,result,has_plan);
 else need(observe.trace.count(Stage::AlgebraBarrier)>=1,"actual outer algebra barrier");
#endif
 profile_receipt(label,result,got);
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
 observe.trace.print();
#endif
 std::cout<<'\n';
 // Explicit EXPLAIN still exposes intended choice. No actual dispatcher or
 // pool reservation request above zero, even under a held worker resource.
 if(basic){
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
  Observe explain;
#endif
  const auto planned=st.explain(query,workers);
  if(has_plan)need(plan_key(planned)==plan_key(result.plan),"exact explicit explanation DTO");
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
  need(explain.trace.count(Stage::Planned)==1&&explain.trace.count(Stage::Bound)==1&&explain.trace.count(Stage::Dispatch)==0&&explain.trace.one(Stage::ReserveRequest).selected_workers==0,"explain never starts actual root or reserves pool");
#endif
 }
 return result;
}
void no_plan(const Store& st,const std::string& sql,const Rows& want,bool skipped=false){
 Rows got;
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
 Observe observe;
#endif
 st.select(parse(sql),[&](const Store::Row& row){got.emplace_back(row.begin(),row.end());});
 need(bag(got)==bag(want),"ordinary no-profile exact bag");
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
 const auto& t=observe.trace;
 need(t.count(Stage::Planned)==1&&t.count(Stage::Dispatch)==1&&t.count(Stage::Describe)==0&&t.count(Stage::ExplainEstimate)==0&&t.count(Stage::Seed)==0&&t.count(Stage::ScanWorkerCount)==0&&t.count(Stage::ParallelSeedEstimate)==0,"ordinary tiny no extra explanation/seed/parallel work");
 if(skipped)need(t.count(Stage::CostedPair)==0&&t.count(Stage::MergeKey)==0,"skip cost/hub exact");
#endif
}
void ask_case(const Store& st,const std::string& sql,bool truth){
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
 Observe observe;
#endif
 need(st.ask_parallel(parse(sql),2)==truth,"exact ASK hit/miss");
#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
 need(observe.trace.count(Stage::Dispatch)==1&&observe.trace.count(Stage::Describe)==0&&observe.trace.count(Stage::ScanWorkerCount)==0,"ASK not parallel scan or explain");
#endif
 std::cout<<"V1B_ASK "<<truth<<'\n';
}
std::string scan_text(std::size_t n){std::string data;for(std::size_t i=0;i<n;++i)data+=triple(iri('s',i),p,iri('o',i));return data;}
Rows scan_rows(std::size_t n,std::size_t limit){Rows rows;for(std::size_t i=0;i<std::min(n,limit);++i)rows.push_back({iri('s',i),iri('o',i)});return rows;}
std::string scan_query(std::size_t limit){return "SELECT ?s ?o WHERE { ?s "+p+" ?o . } LIMIT "+std::to_string(limit);}
void parallel_scan_cases(){
 const auto cap=triplebit::detail::query_worker_limit();
 std::cout<<"V1B_CAPACITY cap="<<cap<<'\n';
 for(std::size_t n:{8191,8192,8193,16384}){
  auto st=build(scan_text(n));
  for(std::size_t limit:{1023,1024,1025}){
   const auto expected=(cap>=2&&n>=8192&&limit>=1024)?Strategy::ParallelScan:Strategy::SerialScan;
   verify("scan-"+std::to_string(n)+"-"+std::to_string(limit),st,scan_query(limit),scan_rows(n,limit),8,false,expected);
  }
 }
 auto wide=build(scan_text(16384));const auto sql=scan_query(1024);const auto expect=scan_rows(16384,1024);
 // The actual global bounded pool is held by an existing RAII reservation:
 // no sleeps, fake worker counts or new synchronization primitive.
 if(cap>=2){
  {triplebit::detail::QueryWorkers hold(cap);need(hold.size()==cap,"actual full reservation");
   const auto result=verify("scan-full-contention",wide,sql,expect,8,false,Strategy::SerialScan);
   need(result.plan.strategy==Strategy::ParallelScan&&result.workers==1,"intended parallel actual serial fallback");}
  const auto free=verify("scan-after-release",wide,sql,expect,8,false,Strategy::ParallelScan);
  need(free.workers>=2,"actual released pool allows parallel route");
 } else std::cout<<"V1B_CAPACITY full-contention-unavailable "<<cap<<'\n';
 if(cap>=4){
  triplebit::detail::QueryWorkers hold(cap-2);need(hold.size()==cap-2,"actual partial holder");
  const auto result=verify("scan-partial-contention",wide,sql,expect,8,false,Strategy::ParallelScan);
  need(result.plan.workers>=3&&result.workers==2,"actual partial two-worker route");
 } else std::cout<<"V1B_CAPACITY partial-contention-unavailable "<<cap<<'\n';
}
void join_cases(){
 const auto cap=triplebit::detail::query_worker_limit();
 const auto sql="SELECT ?s ?o WHERE { ?s "+p+" ?x . ?x "+q+" ?o . }";
 for(std::size_t n:{4095,4096,4097}){
  std::string data;Rows want;
  for(std::size_t i=0;i<n;++i){auto s=iri('s',i),x=iri('x',i),o=iri('o',i);data+=triple(s,p,x)+triple(x,q,o);want.push_back({s,o});}
  const auto st=build(data);
  verify("join-seed-"+std::to_string(n),st,sql,want,2,false,(cap>=2&&n>=4096)?Strategy::ParallelJoin:Strategy::MergeJoin);
  if(n==4096&&cap>=2){
   triplebit::detail::QueryWorkers hold(cap);need(hold.size()==cap,"actual join pool held");
   auto result=verify("join-full-contention",st,sql,want,2,false,Strategy::MergeJoin);
   need(result.plan.strategy==Strategy::ParallelJoin&&result.workers==1,"parallel join actual serial merge fallback");
  }
 }
}
void run(){
 auto st=build(triple(a,p,b)+triple(b,p,b)+triple(b,q,a));
 const std::string tiny="SELECT ?o WHERE { "+a+" "+p+" ?o . }";
 no_plan(st,tiny,{{b}});
 no_plan(st,tiny+" LIMIT 0",{},true);
 no_plan(st,"SELECT ?o WHERE { <urn:v1b:unknown> "+p+" ?o . }",{},true);
 verify("tiny",st,tiny,{{b}},1,false,Strategy::SerialScan);
 verify("limit-zero",st,tiny+" LIMIT 0",{},1,false,Strategy::Empty);
 verify("missing",st,"SELECT ?o WHERE { <urn:v1b:unknown> "+p+" ?o . }",{},1,false,Strategy::Empty);
 verify("identity",st,"SELECT * WHERE { }",{{}},1,false,Strategy::Identity);
 verify("repeat",st,"SELECT ?s WHERE { ?s "+p+" ?s . }",{{b}},2,false,Strategy::SerialScan);
 verify("variable-predicate",st,"SELECT ?p WHERE { "+b+" ?p "+a+" . }",{{q}});
 ask_case(st,"ASK WHERE { "+a+" "+p+" "+b+" . }",true);
 ask_case(st,"ASK WHERE { "+a+" "+p+" "+a+" . }",false);
 bool invalid=false;
 // Force a malformed basic Query object after parsing a valid projection:
 // the parser may legitimately route unbound SPARQL projections to algebra.
 auto invalid_basic=parse("SELECT ?s WHERE { ?s "+p+" ?o . } LIMIT 0");
 invalid_basic.projection={"absent"};
 try{st.explain(invalid_basic);}catch(const std::invalid_argument&){invalid=true;}need(invalid,"skipped basic unbound projection still error");
 const auto invalid_merge="SELECT ?s WHERE { ?s "+p+" ?o . ?a "+q+" ?b . } LIMIT 0";
 invalid=false;try{st.profile_join(parse(invalid_merge),Store::JoinAlgorithm::Merge,[](const Store::Row&){});}catch(const std::invalid_argument&){invalid=true;}need(invalid,"skipped forced Merge validation unchanged");
 const auto valid="SELECT ?s ?o WHERE { ?s "+p+" ?x . ?x "+q+" ?o . }";
 for(auto alg:{Store::JoinAlgorithm::Indexed,Store::JoinAlgorithm::Merge,Store::JoinAlgorithm::Candidate}){
  Rows got;const auto pr=st.profile_join(parse(valid),alg,[&](const Store::Row& row){got.emplace_back(row.begin(),row.end());});
  const auto expected=alg==Store::JoinAlgorithm::Indexed?Strategy::IndexedJoin:alg==Store::JoinAlgorithm::Merge?Strategy::MergeJoin:Strategy::SemiJoin;
  need(pr.actual_strategy==expected&&bag(got)==bag({{a,a},{b,a}}),"exact forced algorithm result");
  profile_receipt("forced-"+std::to_string(unsigned(alg)),pr,got);std::cout<<'\n';
 }
 {std::stop_source stop;unsigned rows=0;bool cancelled=false;stop.request_stop();
  try{st.select_parallel(parse(tiny),[&](const Store::Row&){++rows;},1,stop.get_token());}catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
  need(cancelled&&rows==0,"pre-cancel unchanged");}
 {std::stop_source stop;unsigned rows=0;bool cancelled=false;
  try{st.select_parallel(parse("SELECT ?s ?o WHERE { ?s "+p+" ?o . }"),[&](const Store::Row&){++rows;stop.request_stop();},1,stop.get_token());}catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
  need(cancelled&&rows==1,"cancel on first output");}
 verify("algebra-order",st,"SELECT ?s WHERE { ?s "+p+" ?o . } ORDER BY ?s",{{a},{b}},1,false,Strategy::Algebra,false);
 Dataset ds(st);ds.add_graph("<urn:v1b:g>",build(triple(b,q,a)));Rows named;
 ds.select(parse("SELECT ?o WHERE { GRAPH <urn:v1b:g> { "+b+" "+q+" ?o . } }"),[&](const Store::Row& r){named.emplace_back(r.begin(),r.end());});
 need(named==Rows{{a}},"named graph scope preserved");
 parallel_scan_cases();join_cases();
 const auto path=std::filesystem::temp_directory_path()/("triplebit-v1b-"+std::to_string(getpid()));
 need(std::filesystem::create_directory(path),"fresh bounded scratch");
 struct Clean{std::filesystem::path p;~Clean(){std::error_code e;std::filesystem::remove_all(p,e);}}cleanup{path};
 const auto snap=path/"state.tb";st.save(snap);
 need(Store::analyze(snap)==2,"actual analyzed predicates");
 auto old=Store::open_disk(snap,2*1024*1024);
 const auto plan=old.explain(parse(valid));
 need(plan.estimated_join&&plan.estimated_join->first==1&&plan.estimated_join->second==0&&plan.first_pattern==std::optional<std::size_t>{1},"actual analyzed costed pair serial hint");
 verify("disk-analyzed-full-plan",old,valid,{{a,a},{b,a}},1,false,Strategy::IndexedJoin);
 verify("disk-old",old,valid,{{a,a},{b,a}},1,true,Strategy::IndexedJoin);
 std::istringstream removed(triple(b,q,a)),added(triple(a,q,b));
 const auto changed=Store::update_snapshot(snap,removed,added,2*1024*1024);
 need(changed.deleted==1&&changed.inserted==1,"exact WAL mutation receipt");
 auto newer=Store::open_disk(snap,2*1024*1024);
 verify("disk-old-pin",old,valid,{{a,a},{b,a}},1,true,Strategy::IndexedJoin);
 verify("disk-new-wal",newer,valid,{},1,true,Strategy::IndexedJoin);
 for(std::size_t n:{32,33}){
  std::string data,sql="SELECT ?v0 ?v"+std::to_string(n)+" WHERE { ";
  for(std::size_t i=0;i<n;++i){
   const auto pred=iri('r',i);data+=triple(iri('k',i),pred,iri('k',i+1));
   sql+="?v"+std::to_string(i)+" "+pred+" ?v"+std::to_string(i+1)+" . ";
  }
  sql+="}";auto chain=build(data);auto file=path/("chain"+std::to_string(n)+".tb");chain.save(file);
  need(Store::analyze(file)==n,"actual analyzed many-predicate fixture");
  auto disk=Store::open_disk(file,2*1024*1024);
  const auto explained=disk.explain(parse(sql));
  need(bool(explained.estimated_join)==(n==32),"exact 32/33 costed-pair boundary");
  verify("disk-chain-"+std::to_string(n),disk,sql,{{iri('k',0),iri('k',n)}},1,true,Strategy::IndexedJoin);
 }
 std::cout<<"V1B_NATIVE_CORRECTNESS_ONLY PASS\n";
}
}
int main(){try{run();return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
