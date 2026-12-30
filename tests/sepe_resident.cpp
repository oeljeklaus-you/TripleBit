// Natural public analyzed resident SEPE correctness only. No timings or disk fixture.
#include <triplebit.hpp>
#include "query/sepe_test.hpp"
#include <algorithm>
#include <array>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
namespace {
using triplebit::Store; using triplebit::QueryPlan;
using Triple=std::array<std::string,3>;
using Rows=std::vector<std::vector<std::string>>;
using Binding=std::map<std::string,std::string>;
void need(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
std::string iri(const std::string& term){return "<urn:sepe-resident:"+term+">";}
std::string v(unsigned i){return "v"+std::to_string(i);}
struct Fixture {
 std::string id,shape; unsigned n;bool analyzed;
 std::vector<Triple> patterns;std::set<Triple> data;std::set<std::string> columns;
 Fixture(std::string name,std::string sh,unsigned count,bool stats=true):id(std::move(name)),shape(std::move(sh)),n(count),analyzed(stats){
  for(unsigned i=0;i<n;++i){
   std::string s=v(i),o=v(i+1),p="p"+std::to_string(i);
   if(shape=="star"){s="root";o=v(i);}
   else if(shape=="disjoint"){s="s"+std::to_string(i);o="o"+std::to_string(i);}
   else if(shape=="ring")o=v((i+1)%n);
   patterns.push_back({s,p,o});columns.insert(s);columns.insert(o);data.insert({iri(s),iri(p),iri(o)});
  }
  if(shape=="skew"){
   data.insert({iri("auxA"),iri("p0"),iri("modeA")});data.insert({iri("auxB"),iri("p0"),iri("modeA")});
   data.insert({iri("modeB"),iri("p1"),iri("auxC")});data.insert({iri("modeB"),iri("p1"),iri("auxD")});
  }
  if(shape=="negative"){
   const auto& p=patterns.back();need(data.erase({iri(p[0]),iri(p[1]),iri(p[2])})==1,"exact negative mutation");
   data.insert({iri("wrong"),iri(p[1]),iri(p[2])});
  }
 }
 std::string nt()const {std::string out;for(const auto&t:data)out+=t[0]+" "+t[1]+" "+t[2]+" .\n";return out;}
 std::string sparql()const {std::string out="SELECT ";for(const auto& x:columns)out+="?"+x+" ";out+="WHERE { ";for(const auto& p:patterns)out+="?"+p[0]+" "+iri(p[1])+" ?"+p[2]+" . ";return out+"}";}
 Rows expected()const {
  // Independent lexical nested natural join; no Graph/ID/planner dependence.
  std::vector<Binding> rows(1);
  for(const auto& p:patterns){
   std::vector<Binding> next;
   for(const auto& row:rows)for(const auto&t:data)if(t[1]==iri(p[1])){
    Binding r=row;auto [s,s_new]=r.try_emplace(p[0],t[0]);if(!s_new&&s->second!=t[0])continue;
    auto [o,o_new]=r.try_emplace(p[2],t[2]);if(!o_new&&o->second!=t[2])continue;
    next.push_back(std::move(r));need(next.size()<=16,"bounded lexical oracle");
   }
   rows=std::move(next);
  }
  Rows out;for(const auto&r:rows){std::vector<std::string> cells;for(const auto& c:columns)cells.push_back(r.at(c));out.push_back(std::move(cells));}
  std::sort(out.begin(),out.end());return out;
 }
 std::array<std::size_t,5> stats(unsigned i)const {
  std::map<std::string,std::size_t> subjects,objects;
  std::size_t rows=0,sp=0,op=0;
  for(const auto&t:data)if(t[1]==iri(patterns[i][1])){++rows;sp=std::max(sp,++subjects[t[0]]);op=std::max(op,++objects[t[2]]);}
  return {rows,subjects.size(),sp,objects.size(),op};
 }
 // Resolve variable slots in original pattern input order, never from product.
 std::vector<std::array<std::size_t,5>> accepted()const{
  std::map<std::string,std::size_t> map;std::vector<std::pair<std::size_t,std::size_t>> slots;
  auto id=[&](const std::string& x){auto q=map.find(x);if(q!=map.end())return q->second;auto i=map.size();map.emplace(x,i);return i;};
  for(const auto&p:patterns){auto s=id(p[0]);auto o=id(p[2]);slots.emplace_back(s,o);}
  std::vector<std::array<std::size_t,5>> out;
  for(std::size_t i=0;i<slots.size();++i)for(std::size_t j=i+1;j<slots.size();++j){
   auto [a,b]=slots[i];auto [x,y]=slots[j];bool so=a==x||a==y,ao=b==x||b==y;if(so==ao)continue;
   auto k=ao?b:a;out.push_back({i,j,k,std::size_t(ao),std::size_t(y==k)});
  }
  return out;
 }
};
std::string plan_text(const QueryPlan& p){
 std::ostringstream s;s<<unsigned(p.strategy)<<','<<p.workers<<',';
 if(p.first_pattern)s<<*p.first_pattern;else s<<'-';s<<',';
 if(p.estimated_join)s<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else s<<'-';
 for(const auto& x:p.patterns){s<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';
  if(x.subjects)s<<x.subjects->distinct<<':'<<x.subjects->peak;else s<<'-';s<<',';
  if(x.objects)s<<x.objects->distinct<<':'<<x.objects->peak;else s<<'-';
 }
 for(const auto& op:p.operators)s<<'|'<<op;
 return s.str();
}
#ifdef TRIPLEBIT_TEST_SEPE
using Stage=triplebit::detail::SepeStage;using Event=triplebit::detail::SepeObservation;
struct Trace {
 std::vector<Event> events;static inline thread_local Trace* current=nullptr;
 Trace* previous=current;decltype(triplebit::detail::sepe_observer) old=triplebit::detail::sepe_observer;
 Trace(){events.reserve(2048);current=this;triplebit::detail::sepe_observer=[](const Event&e){need(current->events.size()<4096,"trace bound");current->events.push_back(e);};}
 ~Trace(){current=previous;triplebit::detail::sepe_observer=old;}
 std::size_t count(Stage s)const{return std::count_if(events.begin(),events.end(),[&](const Event&e){return e.stage==s;});}
};
void trace_receipt(const Fixture&f,const Trace&t){
 const bool valid=f.analyzed&&f.n>=2&&f.n<=32;
 const auto all=f.n*(f.n-1)/2;const auto accepted=valid?f.accepted():std::vector<std::array<std::size_t,5>>{};
 bool sparse=false;
#ifdef TRIPLEBIT_EXPERIMENTAL_SEPE
 sparse=valid&&f.n>=16&&accepted.size()<=all/4;
 need(t.count(Stage::Small)==std::size_t(valid&&f.n<16),"small fallback");
 need(t.count(Stage::Dense)==std::size_t(valid&&f.n>=16&&!sparse),"dense fallback");
#else
 need(t.count(Stage::Small)==0&&t.count(Stage::Dense)==0,"OFF no mask");
#endif
 need(t.count(Stage::Enter)==1&&t.count(Stage::Reject)==std::size_t(!valid)&&t.count(Stage::Done)==std::size_t(valid),"natural planner admission");
 need(t.count(Stage::Admission)==std::size_t(sparse)&&t.count(Stage::Inspect)==(valid?(sparse?accepted.size():all):0),"exact topology work");
 std::vector<std::array<std::size_t,5>> got;
 for(const auto&e:t.events)if(e.stage==Stage::Accept)got.push_back({e.i,e.j,e.slot,std::size_t(e.a),std::size_t(e.b)});
 need(got==accepted,"exact accepted pair order");
 const auto degrees=t.count(Stage::Degree);
 if(valid&&(f.shape=="skew"||f.shape=="negative"))need(degrees>=2,"actual nonmatching modal degree probes");else need(degrees==0,"no extra degree probes");
 std::cout<<"SEPE_RESIDENT_TRACE "<<f.id<<' '<<t.count(Stage::Inspect)<<','<<got.size()<<','<<degrees<<','<<unsigned(sparse);
 for(const auto&e:t.events){
  if(e.stage==Stage::Accept)std::cout<<" A"<<e.i<<','<<e.j<<','<<e.slot<<','<<e.a<<','<<e.b;
  if(e.stage==Stage::Degree)std::cout<<" D"<<e.i<<','<<e.a<<','<<e.b;
  if(e.stage==Stage::Done)std::cout<<" B"<<e.i<<','<<e.j<<','<<e.slot<<','<<e.a;
 }
 std::cout<<'\n';
}
#endif
void exact(const Fixture&f){
 const auto expected=f.expected();need(expected.size()==(f.shape=="negative"?0:1),"independent accepted bag cardinality");
 std::istringstream input(f.nt());auto st=f.analyzed?Store::build_analyzed(input,f.n):Store::build(input);
 need(st.size()==f.data.size(),"real resident exact RDF cardinality");
 std::istringstream sql(f.sparql());const auto q=triplebit::parse_query(sql);
 QueryPlan p;
 {
#ifdef TRIPLEBIT_TEST_SEPE
  Trace trace;
#endif
  p=st.explain(q,1);
#ifdef TRIPLEBIT_TEST_SEPE
  trace_receipt(f,trace);
#endif
 }
 need(p.workers==1&&p.patterns.size()==f.n,"real public one-worker full plan");
 const auto valid=f.analyzed&&f.n<=32&&!f.accepted().empty();
 need(bool(p.estimated_join)==valid,"real public pair presence");
 if(valid&&f.shape!="skew"&&f.shape!="negative"){auto pair=f.accepted().front();need(p.estimated_join->first==pair[0]&&p.estimated_join->second==pair[1]&&p.estimated_join->rows==1,"first lexical tie and exact one-row estimate");}
 for(unsigned i=0;i<f.n;++i){
  const auto s=f.stats(i);const auto& x=p.patterns[i];
  need(x.estimated_rows==s[0]&&bool(x.subjects)==f.analyzed&&bool(x.objects)==f.analyzed,"natural predicate stats availability");
  if(f.analyzed)need(x.subjects->distinct==s[1]&&x.subjects->peak==s[2]&&x.objects->distinct==s[3]&&x.objects->peak==s[4],"independent exact endpoint stats");
 }
 Rows got;auto emit=[&](const Store::Row& r){got.emplace_back(r.begin(),r.end());};
 const auto profile=st.profile_runtime(q,emit,1);std::sort(got.begin(),got.end());
 need(got==expected&&profile.output_rows==got.size()&&profile.workers==1,"natural profile exact bag");
 need(plan_text(profile.plan)==plan_text(p)&&profile.actual_strategy==p.strategy,"real planned/actual route equal");
 got.clear();st.select(q,emit);std::sort(got.begin(),got.end());need(got==expected,"unprofiled real query exact lexical bag");
 need(plan_text(st.explain(q,1))==plan_text(p),"immutable public plan recheck");
 std::cout<<"SEPE_RESIDENT_CASE "<<f.id<<" triples="<<f.data.size()<<" rows="<<got.size()<<" width="<<f.columns.size()<<" analyzed="<<unsigned(f.analyzed)<<" actual="<<unsigned(profile.actual_strategy)<<" plan="<<plan_text(p)<<'\n';
 // Emit full lexical cells, not only a digest. Independent Python validates exact strings.
 std::cout<<"SEPE_RESIDENT_BAG "<<f.id;
 for(const auto&r:got){std::cout<<" ROW";for(const auto& x:r)std::cout<<' '<<x;}
 std::cout<<'\n';
}
void run(){
 for(const auto& f:std::vector<Fixture>{{"chain16","chain",16},{"chain24","chain",24},{"chain32","chain",32},{"ring32","ring",32},{"disjoint32","disjoint",32},{"negative32","negative",32},{"skew32","skew",32},{"dense16","star",16},{"dense32","star",32},{"wide33","wide",33},{"tiny2","chain",2},{"small15","chain",15},{"no-stats32","chain",32,false}}) exact(f);
 std::cout<<"SEPE_RESIDENT_NATIVE_CORRECTNESS_ONLY PASS 13\n";
}
}
int main(){try{run();return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
