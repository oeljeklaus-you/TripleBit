#include <triplebit.hpp>
#include "query/sepe_test.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <iomanip>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#include <unistd.h>

namespace {
using triplebit::Store;
using triplebit::QueryPlan;
using Pair=std::pair<std::size_t,std::size_t>;
using Slots=std::vector<Pair>;
using Rows=std::vector<std::vector<std::string>>;
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string iri(char c,std::size_t n){return "<urn:sepe:"+std::string(1,c)+std::to_string(n)+">";}
std::string var(std::size_t n){return "?v"+std::to_string(n);}
std::string nt(const std::string& s,const std::string& p,const std::string& o){return s+" "+p+" "+o+" .\n";}
triplebit::Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Store build(const std::string& data){std::istringstream in(data);return Store::build(in);}
struct Accepted{std::size_t i,j,slot;bool ao,bo;bool operator==(const Accepted&)const=default;};
// This independent direct oracle never uses incidence masks.
std::vector<Accepted> reference(const Slots& slots){
 std::vector<Accepted> out;
 for(std::size_t i=0;i<slots.size();++i)for(std::size_t j=i+1;j<slots.size();++j){
  auto [s,o]=slots[i];auto [t,u]=slots[j];bool a=s==t||s==u,b=o==t||o==u;
  if(a==b)continue;const auto k=b?o:s;out.push_back({i,j,k,b,u==k});
 }
 return out;
}
Slots chain(std::size_t n){Slots s;for(std::size_t i=0;i<n;++i)s.emplace_back(i,i+1);return s;}
Slots star(std::size_t n){Slots s;for(std::size_t i=0;i<n;++i)s.emplace_back(0,i+1);return s;}
Slots disjoint(std::size_t n){Slots s;for(std::size_t i=0;i<n;++i)s.emplace_back(2*i,2*i+1);return s;}
Slots repeats(std::size_t n){Slots s;for(std::size_t i=0;i<n;++i)s.emplace_back(i%2,1-i%2);return s;}
#ifdef TRIPLEBIT_TEST_SEPE
using Stage=triplebit::detail::SepeStage;
using Event=triplebit::detail::SepeObservation;
struct Trace{
 std::vector<Event> events;
 static inline thread_local Trace* active=nullptr;
 Trace* old=active;decltype(triplebit::detail::sepe_observer) saved=triplebit::detail::sepe_observer;
 Trace(){events.reserve(2048);active=this;triplebit::detail::sepe_observer=[](const Event& e){need(active->events.size()<4096,"bounded trace");active->events.push_back(e);};}
 ~Trace(){active=old;triplebit::detail::sepe_observer=saved;}
 std::size_t count(Stage s) const{return std::count_if(events.begin(),events.end(),[&](const Event& e){return e.stage==s;});}
};
void mask_case(const Slots& s){
 auto actual=triplebit::detail::sepe_test_masks(s);
 auto want=reference(s);
 bool admitted=s.size()>=16&&s.size()<=32&&std::all_of(s.begin(),s.end(),[](auto p){return p.first<64&&p.second<64&&p.first!=p.second;})&&want.size()<=s.size()*(s.size()-1)/2/4;
 need(actual.admitted==admitted,"exact mask admission boundary");
 if(!admitted)return;
 std::vector<Pair> pairs;
 for(std::size_t i=0;i<s.size()-1;++i){auto m=actual.masks[i];while(m){auto j=std::countr_zero(m);pairs.emplace_back(i,j);m&=m-1u;}}
 std::vector<Pair> w;for(auto p:want)w.emplace_back(p.i,p.j);
 need(pairs==w,"mask order and exact pair membership");
}
void check_trace(const Trace& t,const Slots& slots,bool valid,bool mixed_degrees=false){
 const auto expected=reference(slots);const auto n=slots.size();
 need(t.count(Stage::Enter)==1,"exactly one costed-pair call");
 if(!valid){need(t.count(Stage::Reject)==1&&t.count(Stage::Inspect)==0&&t.count(Stage::Accept)==0&&t.count(Stage::Degree)==0,"original preflight invalid fallback");return;}
 need(t.count(Stage::Reject)==0&&t.count(Stage::Done)==1,"costed pair completes");
 std::vector<Accepted> actual;
 for(const auto& f:t.events)if(f.stage==Stage::Accept)actual.push_back({f.i,f.j,f.slot,bool(f.a),bool(f.b)});
 need(actual==expected,"actual statistics/join-estimate input sequence, orientation and ties");
 const auto all=n*(n-1)/2;
 bool sparse=false;
#ifdef TRIPLEBIT_EXPERIMENTAL_SEPE
 sparse=n>=16&&n<=32&&expected.size()<=all/4;
 need(t.count(Stage::Admission)==std::size_t(sparse),"actual sparse admission");
 need(t.count(Stage::Dense)==std::size_t(n>=16&&n<=32&&!sparse),"actual dense fallback");
 need(t.count(Stage::Small)==std::size_t(n<16),"small bypass");
#else
 need(t.count(Stage::Admission)==0&&t.count(Stage::Dense)==0&&t.count(Stage::Small)==0,"OFF no mask path");
#endif
 need(t.count(Stage::Inspect)==(sparse?expected.size():all),"actual topology work");
 // One row per analyzed predicate with the same real value at each shared slot:
 // the most frequent join key is identical, so no opposite degree estimate is paid.
 if(mixed_degrees)need(t.count(Stage::Degree)>=2,"nontrivial exact opposite degree path");
 else need(t.count(Stage::Degree)==0,"no extra opposite degree calls in one-row fixture");
 for(auto f:t.events)if(f.stage==Stage::Done){
  need(bool(f.i)==!expected.empty(),"exact no-join/best result");
  if(!expected.empty()&&!mixed_degrees)need(f.j==expected[0].i&&f.slot==expected[0].j,"strict first tie preserved");
 }
 std::cout<<" inspect="<<t.count(Stage::Inspect)<<" accept="<<t.count(Stage::Accept)<<" degree="<<t.count(Stage::Degree)<<" admission="<<t.count(Stage::Admission);
 for(auto f:t.events)if(f.stage==Stage::Admission||f.stage==Stage::Dense)std::cout<<" mask["<<f.i<<','<<f.j<<','<<f.slot<<','<<f.a<<','<<f.b<<']';
 for(auto f:t.events)if(f.stage==Stage::Accept)std::cout<<" ["<<f.i<<','<<f.j<<','<<f.slot<<','<<f.a<<','<<f.b<<']';
 for(auto f:t.events)if(f.stage==Stage::Degree)std::cout<<" degree["<<f.i<<','<<f.a<<','<<f.b<<']';
 for(auto f:t.events)if(f.stage==Stage::Done)std::cout<<" best["<<f.i<<','<<f.j<<','<<f.slot<<','<<f.a<<']';
}
#endif
struct Fixture {std::string data,body;Slots dense_slots;};
Fixture fixture(const Slots& slots){
 Fixture f;std::vector<std::size_t> map;
 auto id=[&](std::size_t s){auto i=std::find(map.begin(),map.end(),s);if(i==map.end()){map.push_back(s);return map.size()-1;}return std::size_t(i-map.begin());};
 for(std::size_t i=0;i<slots.size();++i){
  auto [s,o]=slots[i];const auto pred=iri('p',i);f.data+=nt(iri('v',s),pred,iri('v',o));
  f.body+=var(s)+" "+pred+" "+var(o)+" . ";auto a=id(s);auto b=id(o);f.dense_slots.emplace_back(a,b);
 }
 return f;
}
void verify(const std::filesystem::path& dir,const std::string& label,const Slots& slots,bool nested=false,bool mixed_degrees=false){
 auto f=fixture(slots);
 if(mixed_degrees){
  f.data+=nt(iri('d',101),iri('p',0),iri('d',100))+nt(iri('d',102),iri('p',0),iri('d',100));
  f.data+=nt(iri('d',200),iri('p',1),iri('d',201))+nt(iri('d',200),iri('p',1),iri('d',202));
 }
 auto file=dir/(label+".tb");build(f.data).save(file);
 need(Store::analyze(file)==slots.size(),"actual analyzed one-row fixture");
 auto st=Store::open_disk(file,2*1024*1024);
 const auto v=slots.front().first;
 const std::string query="SELECT "+var(v)+" WHERE { "+(nested?"{ "+f.body+" } FILTER("+var(v)+" = "+iri('v',v)+")":f.body)+" }";
 const Rows wanted{{iri('v',v)}};
 Rows got;
#ifdef TRIPLEBIT_TEST_SEPE
 Trace trace;
#endif
 auto result=st.profile_runtime(parse(query),[&](const Store::Row& row){got.emplace_back(row.begin(),row.end());},1);
 need(got==wanted&&result.output_rows==1,"natural public exact single row");
 if(nested)need(result.actual_strategy==QueryPlan::Strategy::Algebra,"nested algebra barrier actual");
 std::cout<<"SEPE_CASE "<<label<<" rows="<<got.size()<<" actual="<<unsigned(result.actual_strategy)<<" workers="<<result.workers;
#ifdef TRIPLEBIT_TEST_SEPE
 check_trace(trace,f.dense_slots,slots.size()<=32,mixed_degrees);
#endif
 std::cout<<'\n';
 if(!nested){
  const auto plan=st.explain(parse(query));
  const auto expected=reference(f.dense_slots);
  need(bool(plan.estimated_join)==(!expected.empty()&&slots.size()<=32),"public plan pair presence");
  if(plan.estimated_join&&!mixed_degrees){need(plan.estimated_join->first==expected[0].i&&plan.estimated_join->second==expected[0].j,"public exact first cost tie");}
  std::cout<<"SEPE_PLAN "<<label<<" strategy="<<unsigned(plan.strategy)<<" workers="<<plan.workers<<" first=";
  if(plan.first_pattern)std::cout<<*plan.first_pattern;else std::cout<<'-';
  std::cout<<" pair=";
  if(plan.estimated_join)std::cout<<plan.estimated_join->first<<','<<plan.estimated_join->second<<','<<std::setprecision(std::numeric_limits<long double>::max_digits10)<<plan.estimated_join->rows;
  else std::cout<<'-';
  std::cout<<'\n';
 }
 Rows ordinary;st.select(parse(query),[&](const Store::Row& row){ordinary.emplace_back(row.begin(),row.end());});
 need(ordinary==wanted,"unprofiled natural exact single row");
}
void invalid(const std::filesystem::path& dir,const std::string& label,int kind){
 auto slots=chain(16);if(kind==0)slots.back().second=slots.back().first;
 auto f=fixture(slots);
 if(kind==1){const auto pred=iri('p',15);const auto at=f.body.rfind(pred);need(at!=std::string::npos,"last predicate");f.body.replace(at,pred.size(),"?pred");}
 if(kind==2){const auto term=var(16);const auto at=f.body.rfind(term);need(at!=std::string::npos,"last endpoint");f.body.replace(at,term.size(),iri('v',16));}
 auto file=dir/(label+".tb");build(f.data).save(file);
 if(kind!=3)need(Store::analyze(file)==slots.size(),"actual analyzed invalid fixture");
 auto st=Store::open_disk(file,2*1024*1024);
 Rows got;
#ifdef TRIPLEBIT_TEST_SEPE
 Trace trace;
#endif
 const auto profile=st.profile_runtime(parse("SELECT ?v0 WHERE { "+f.body+" }"),[&](const Store::Row& row){got.emplace_back(row.begin(),row.end());},1);
 need(got==Rows{{iri('v',0)}}&&profile.output_rows==1,"invalid-path exact ordinary result");
#ifdef TRIPLEBIT_TEST_SEPE
 check_trace(trace,f.dense_slots,false);
#endif
 std::cout<<"SEPE_INVALID "<<label<<" rows="<<got.size()<<" actual="<<unsigned(profile.actual_strategy)<<'\n';
}
void run(){
 const auto dir=std::filesystem::temp_directory_path()/("triplebit-sepe-"+std::to_string(getpid()));
 need(std::filesystem::create_directory(dir),"fresh scope");
 struct Clean{std::filesystem::path p;~Clean(){std::error_code e;std::filesystem::remove_all(p,e);}}clean{dir};
 for(std::size_t n:{15,16,17,24,31,32,33})verify(dir,"chain-"+std::to_string(n),chain(n));
 for(std::size_t n:{16,32}){verify(dir,"dense-"+std::to_string(n),star(n));verify(dir,"disjoint-"+std::to_string(n),disjoint(n));verify(dir,"reversed-"+std::to_string(n),repeats(n));}
 auto ring=chain(32);ring.back().second=0;verify(dir,"ring32",ring);
 verify(dir,"nested16",chain(16),true);
 verify(dir,"mixed-degrees16",chain(16),false,true);
 for(int k=0;k<4;++k)invalid(dir,"invalid-"+std::to_string(k),k);
#ifdef TRIPLEBIT_TEST_SEPE
 auto high=chain(16);high.back().second=64;mask_case(high);high.back().second=63;mask_case(high);
 for(std::size_t n:{1,15,16,17,31,32,33})for(auto slots:{chain(n),star(n),disjoint(n),repeats(n)})mask_case(slots);
 // n=16 cutoff=30. One shared endpoint for 8/9 star leaves gives
 // 28/36 accepted, with disconnected pairs elsewhere. Exactly 30 is
 // 28 + two independent connected pairs. Exactly 31 adds a third.
 for(std::size_t k:{2,3}){auto s=disjoint(16);for(std::size_t i=0;i<8;++i)s[i].first=0;
  for(std::size_t i=0;i<k;++i)s[8+2*i+1].first=s[8+2*i].second;
  need(reference(s).size()==28+k,"exact 30/31 density fixture");mask_case(s);}
 std::cout<<"SEPE_MASK_BOUNDARIES_PASS\n";
#endif
 std::cout<<"SEPE_EXACT_PASS\n";
}
}
int main(){try{run();return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
