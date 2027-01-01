// HARD source-only split ASK focused fixture; no execution authority.
#error "HARD HOLD: split ASK focused helper requires separate reviewed activation"
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <initializer_list>
#include <map>
#include <memory>
#include <new>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <tuple>
#include <vector>
#ifdef TRIPLEBIT_EXACT_CONVERGED_ASK_WITNESS
#if TRIPLEBIT_EXACT_CONVERGED_ASK_WITNESS != 1
#error "ECAW mode must be absent or exact 1"
#endif
constexpr unsigned mode=1;
#else
constexpr unsigned mode=0;
#endif
#ifndef TRIPLEBIT_ECAW_FOCUSED_DIAGNOSTIC
#error "ECAW focused requires diagnostic overlay"
#endif
extern "C" void triplebit_ecaw_focused_reset();
extern "C" void triplebit_ecaw_focused_read(std::uint64_t*);
extern "C" void triplebit_ecaw_focused_configure(unsigned,std::stop_source*);
namespace {
using triplebit::Store;
using triplebit::Query;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
void need(bool value,const char* why){if(!value)throw std::logic_error(why);}
std::string iri(std::string x){return "<urn:ecaw:"+x+">";}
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
constexpr std::uint64_t unchecked=~std::uint64_t{0};
void receipt(std::string_view label,unsigned answer,unsigned shape,unsigned witness,
             std::uint64_t converged,std::uint64_t copies){
 std::array<std::uint64_t,10> x{};triplebit_ecaw_focused_read(x.data());
 need(x[0]==(mode?shape:0)&&x[1]==(mode?witness:0),"exact route");
 need(converged==unchecked?x[2]<=4096:x[2]==converged,"bounded convergence");
 const auto expected=(mode&&witness)?0:copies;
 need(expected==unchecked?x[3]<=65536:x[3]==expected,"group copies");
 need(x[3]<=4096*x[2],"group copy capacity per converged hub");
 std::cout<<"ECAW_SPLIT_CASE "<<label<<' '<<answer;
 for(auto y:x)std::cout<<' '<<y;
 std::cout<<"\n";
}
std::vector<unsigned> counts(unsigned k,std::initializer_list<unsigned> head){
 std::vector<unsigned> x(k,1);need(head.size()<=x.size(),"bounded head");std::copy(head.begin(),head.end(),x.begin());return x;
}
Query parse_text(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
void ask_case(std::string_view label,const Store& g,const Query& q,bool expected,
              unsigned shape,unsigned witness,std::uint64_t converged,std::uint64_t copies,
              Strategy strategy=Strategy::MergeJoin,std::size_t workers=1){
 need(g.explain(q,workers).strategy==strategy,"natural strategy");
 triplebit_ecaw_focused_reset();need(g.ask_parallel(q,workers)==expected,"exact ASK");
 receipt(label,expected?1:0,shape,witness,converged,copies);
}
void eligible(std::string_view label,const Fixture& f,std::uint64_t copies){
 const auto g=f.build();ask_case(label,g,f.parse("ASK"),true,1,1,1,copies);
}
void fallback_cases(){
 Fixture f(std::vector<unsigned>(8,2));const auto g=f.build();
 ask_case("offset_one",g,f.parse("ASK","OFFSET 1"),true,0,0,1,16);
 ask_case("offset_all",g,f.parse("ASK","OFFSET 256"),false,0,0,1,16);
 ask_case("limit_zero",g,f.parse("ASK","LIMIT 0"),false,0,0,0,0,Strategy::Empty);
 ask_case("limit_one",g,f.parse("ASK","LIMIT 1"),true,1,1,1,16);
 ask_case("workers_two",g,f.parse("ASK"),true,0,0,1,16,Strategy::MergeJoin,2);
 auto q=f.parse("SELECT "+f.projection);triplebit_ecaw_focused_reset();
 need(select(g,q)==f.oracle(),"ordered SELECT");receipt("select_full",256,0,0,1,16);
 q=f.parse("SELECT DISTINCT ?h");triplebit_ecaw_focused_reset();
 need(select(g,q)==Rows{{f.hub}},"DISTINCT");receipt("select_distinct",1,0,0,1,16);
 q=f.parse("SELECT "+f.projection,"OFFSET 2 LIMIT 5");triplebit_ecaw_focused_reset();
 const auto rows=f.oracle();need(select(g,q)==Rows(rows.begin()+2,rows.begin()+7),"SELECT cutoff");
 receipt("select_cutoff",5,0,0,1,16);
 q=f.parse("ASK");triplebit_ecaw_focused_reset();
 const auto profile=g.profile_join(q,Store::JoinAlgorithm::Merge,[](const Store::Row&){});
 need(profile.actual_strategy==Strategy::MergeJoin&&profile.output_rows==1,"forced ASK");
 receipt("forced_profile",1,0,0,1,16);
 auto variable=q;variable.patterns[0].predicate.variable=true;variable.patterns[0].predicate.text="p";
 ask_case("variable_predicate",g,variable,true,0,0,0,0,Strategy::SemiJoin);
}
void unsafe(){
 Fixture f(counts(8,{2,2,2,2,2}));auto q=f.parse("ASK");
 q.patterns[1].object.text=q.patterns[0].object.text;
 auto neg=f.build();ask_case("shared_negative",neg,q,false,1,0,1,13);
 f.data+=f.hub+" "+iri("p1")+" "+leaf(0,0)+" .\n";
 auto pos=f.build();ask_case("shared_positive",pos,q,true,1,0,1,14);
 Fixture r(counts(8,{2,2,2,2,2}));q=r.parse("ASK");q.patterns[0].object.text="h";
 auto rneg=r.build();ask_case("repeated_negative",rneg,q,false,1,0,1,13);
 r.data+=r.hub+" "+iri("p0")+" "+r.hub+" .\n";
 auto rpos=r.build();ask_case("repeated_positive",rpos,q,true,1,0,1,14);
}
void empty_cases(){
 Fixture f(counts(8,{2,2,2,2,2}));auto q=f.parse("ASK");auto g=f.build();
 q.patterns[0].predicate.text=iri("absent");
 ask_case("missing_predicate",g,q,false,0,0,0,0,Strategy::Empty);
 Fixture empty({1,1});empty.data.clear();const auto eg=empty.build();
 ask_case("empty_graph",eg,empty.parse("ASK"),false,0,0,0,0,Strategy::Empty);
 ask_case("empty_pattern",g,parse_text("ASK WHERE { }"),true,0,0,0,0,Strategy::Identity);
 Fixture separated({1,1});separated.data=separated.hub+" "+iri("p0")+" "+leaf(0,0)+" .\n"+
   iri("other")+" "+iri("p1")+" "+leaf(1,0)+" .\n";
 auto no=separated.build();
 // Fixed constant forces exact known no-pair planning while retaining distinct hub keys.
 q=parse_text("ASK WHERE { ?h "+iri("p0")+" "+leaf(0,0)+" . ?h "+iri("p1")+" ?v1 . }");
 ask_case("no_common_hub",no,q,false,1,0,0,0);
 q=parse_text("ASK WHERE { ?h "+iri("p0")+" "+leaf(1,0)+" . ?h "+iri("p1")+" ?v1 . }");
 ask_case("known_const_missing",no,q,false,0,0,0,0,Strategy::Empty);
}
void cancellation(){
 Fixture f(std::vector<unsigned>(8,2));const auto g=f.build();const auto q=f.parse("ASK");
 std::stop_source pre;pre.request_stop();bool caught=false;triplebit_ecaw_focused_reset();
 try{(void)g.ask_parallel(q,1,pre.get_token());}catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
 need(caught,"pre-cancel");receipt("pre_cancel",0,0,0,0,0);
 std::stop_source later;caught=false;triplebit_ecaw_focused_reset();triplebit_ecaw_focused_configure(5,&later);
 try{(void)g.ask_parallel(q,1,later.get_token());}catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
 need(caught,"convergence cancellation");receipt("convergence_cancel",0,1,0,1,0);
 ask_case("after_cancel",g,q,true,1,1,1,16);
}
void algebra_controls(){
 Fixture f(std::vector<unsigned>(8,2));const auto g=f.build();
 for(const auto& [label,query,answer]:std::vector<std::tuple<std::string,std::string,bool>>{
   {"filter_false","ASK WHERE { "+f.where+" FILTER(false) }",false},
   {"filter_true","ASK WHERE { "+f.where+" FILTER(true) }",true},
   {"optional_missing","ASK WHERE { "+f.where+" OPTIONAL { ?h "+iri("absent")+" ?z . } }",true}}){
  triplebit_ecaw_focused_reset();need(g.ask(parse_text(query))==answer,"algebra ASK");
  receipt(label,answer?1:0,0,0,unchecked,unchecked);
 }
}
// Phase counters: group allocation success, initial advances, legacy-loop
// entries, actual ASK emit, successful lower-key advances, cursor resets.
void phases(std::array<std::uint64_t,6> wanted){
 std::array<std::uint64_t,10> x{};triplebit_ecaw_focused_read(x.data());
 for(unsigned i=0;i<wanted.size();++i)
  need(wanted[i]==unchecked?x[i+4]<=65536:x[i+4]==wanted[i],"exact common phase order");
}
void extra_fallback(){
 Fixture f(std::vector<unsigned>(8,2));const auto g=f.build();
 auto q=f.parse("ASK");q.distinct=true;
 ask_case("manual_ask_distinct",g,q,true,0,0,1,16);phases({1,8,1,1,0,8});
 q=f.parse("ASK");q.projection={"h"};
 ask_case("manual_ask_projection",g,q,true,0,0,1,16);phases({1,8,1,1,0,8});
 auto ordered=parse_text("SELECT "+f.projection+" WHERE { "+f.where+" } ORDER BY "+f.projection);
 need(ordered.order.size()==9&&g.explain(ordered).strategy==Strategy::Algebra,"ordered SELECT algebra path");
 auto rows=f.oracle();std::sort(rows.begin(),rows.end());triplebit_ecaw_focused_reset();
 need(select(g,ordered)==rows,"exact ordered SELECT lexical rows");
 receipt("ordered_select",256,0,0,unchecked,unchecked);
 q=f.parse("ASK");
 Query::Expression order;order.term.variable=true;order.term.text="h";q.order.push_back({order,false});
 need(g.explain(q).strategy==Strategy::Algebra,"ordered ASK algebra path");
 triplebit_ecaw_focused_reset();need(g.ask(q),"ordered ASK truth");
 receipt("ordered_ask",1,0,0,unchecked,unchecked);
 q.offset=256;triplebit_ecaw_focused_reset();need(!g.ask(q),"ordered ASK offset all");
 receipt("ordered_ask_offset_all",0,0,0,unchecked,unchecked);
 // Construct a real nested group and UNION in the public AST, avoiding
 // parser flattening from accidentally making the test a basic query.
 const auto inner=std::make_shared<Query::Group>();
 for(const auto& pattern:f.parse("ASK").patterns){
  Query::Step step;step.kind=Query::Step::Kind::Triple;step.pattern=pattern;
  inner->steps.push_back(std::move(step));
 }
 auto outer=std::make_shared<Query::Group>();Query::Step nested;
 nested.kind=Query::Step::Kind::Group;nested.group=inner;outer->steps.push_back(nested);
 Query rich;rich.form=Query::Form::Ask;rich.group=outer;
 need(g.explain(rich).strategy==Strategy::Algebra,"nested group algebra path");
 triplebit_ecaw_focused_reset();need(g.ask(rich),"nested ASK");
 receipt("nested_group",1,0,0,unchecked,unchecked);
 auto missing=std::make_shared<Query::Group>();Query::Step m;
 m.kind=Query::Step::Kind::Triple;m.pattern={{true,"h"},{false,iri("absent")},{true,"z"}};
 missing->steps.push_back(m);
 outer=std::make_shared<Query::Group>();Query::Step union_step;
 union_step.kind=Query::Step::Kind::Union;union_step.branches={missing,inner};outer->steps.push_back(union_step);
 rich.group=outer;
 need(g.explain(rich).strategy==Strategy::Algebra,"union algebra path");
 triplebit_ecaw_focused_reset();need(g.ask(rich),"union ASK");
 receipt("nested_union",1,0,0,unchecked,unchecked);
}
void invalid_controls(){
 Fixture f(std::vector<unsigned>(8,2));const auto g=f.build();
 const auto invalid=[&](std::string_view label,const auto& op,std::string_view why){
  bool caught=false;triplebit_ecaw_focused_reset();
  try{op();}catch(const std::invalid_argument& e){caught=std::string_view(e.what())==why;}
  need(caught,"exact invalid argument");receipt(label,0,0,0,0,0);phases({0,0,0,0,0,0});
 };
 auto q=f.parse("ASK");
 invalid("invalid_workers",[&]{(void)g.ask_parallel(q,0);},"thread count must be in 1..64");
 auto wrong=f.parse("SELECT "+f.projection);
 invalid("invalid_ask_form",[&]{(void)g.ask(wrong);},"expected an ASK query");
 q.projection={"not_bound"};
 invalid("invalid_projection",[&]{(void)g.ask(q);},"unbound projected variable ?not_bound");
 q=f.parse("ASK");q.from_graphs={iri("not_registered")};
 invalid("invalid_dataset",[&]{(void)g.ask(q);},"FROM requires a Dataset with registered graph IRIs");
 q=f.parse("ASK");Query::Expression order;order.term.variable=true;order.term.text="h";q.order.push_back({order,false});
 invalid("invalid_forced_algebra",[&]{(void)g.profile_join(q,Store::JoinAlgorithm::Merge,[](const Store::Row&){});},"join profiling requires a basic graph pattern");
}
void common_phase_failures(){
 Fixture f(std::vector<unsigned>(8,2));const auto g=f.build();const auto q=f.parse("ASK");
 // Diagnostic synthetic allocation failures immediately around the actual
 // common allocation. Do not replace the process allocator or skip allocation.
 for(unsigned point:{1U,2U}){
  bool caught=false;triplebit_ecaw_focused_reset();triplebit_ecaw_focused_configure(point,nullptr);
  try{(void)g.ask(q);}catch(const std::bad_alloc&){caught=true;}
  need(caught,"synthetic allocation seam");
  receipt(point==1?"allocation_before_groups":"allocation_after_groups",0,0,0,0,0);
  phases({point==1?0U:1U,0,0,0,0,8});
 }
 auto cancelled=[&](std::string_view label,const Store& store,const Query& query,
                    unsigned point,unsigned k,unsigned witness,std::uint64_t conv,std::uint64_t copies){
  bool caught=false;std::stop_source stop;triplebit_ecaw_focused_reset();
  triplebit_ecaw_focused_configure(point,&stop);
  try{(void)store.ask_parallel(query,1,stop.get_token());}
  catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
  need(caught,"exact phase cancellation");
  receipt(label,0,1,witness,conv,copies);
  phases({1,k,mode?0U:1U,0,0,k});
 };
 cancelled("cancel_after_initial",g,q,3,8,0,0,0);
 // Distinct hub keys require at least one lower-key cursor advance. Reuse
 // the already validated two-pattern natural MergeJoin separated fixture.
 Fixture separated({1,1});
 separated.data=separated.hub+" "+iri("p0")+" "+leaf(0,0)+" .\n"+
   iri("other")+" "+iri("p1")+" "+leaf(1,0)+" .\n";
 const auto no=separated.build();
 const auto nq=parse_text("ASK WHERE { ?h "+iri("p0")+" "+leaf(0,0)+" . ?h "+iri("p1")+" ?v1 . }");
 need(no.explain(nq).strategy==Strategy::MergeJoin,"natural separated merge");
 cancelled("cancel_before_lower_advance",no,nq,4,2,0,0,0);
 cancelled("cancel_at_output",g,q,6,8,1,1,16);
 ask_case("after_phase_faults",g,q,true,1,1,1,16);
 phases({1,8,mode?0U:1U,1,0,8});
}

}
int main(int argc,char**){
 if(argc!=1)return 2;
 try{
  std::cout<<"ECAW_SPLIT_MODE "<<mode<<"\n";
  eligible("dense8",Fixture(std::vector<unsigned>(8,2)),16);
  eligible("mixed32",Fixture(counts(32,{2,2,2,2,2}),true,true),37);
  eligible("k2_constant",Fixture({1,1},true),2);
  eligible("sparse8",Fixture(std::vector<unsigned>(8,1)),8);
  eligible("one_streamed",Fixture(counts(8,{513,40,40,40,40,40,40,40})),792);
  eligible("two_streamed",Fixture(counts(8,{513,513,40,40,40,40,40,40})),1024);
  Fixture dup(std::vector<unsigned>(8,2));dup.data+=dup.hub+" "+iri("p0")+" "+leaf(0,0)+" .\n";
  eligible("duplicate_set",dup,16);
  Fixture large(counts(33,{2,2,2,2,2}));const auto gl=large.build();
  ask_case("k33",gl,large.parse("ASK"),true,1,0,1,38);
  fallback_cases();unsafe();empty_cases();cancellation();algebra_controls();
  extra_fallback();invalid_controls();common_phase_failures();
  std::cout<<"ECAW_SPLIT_TERMINAL "<<mode<<" 1\n";return std::cout?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
