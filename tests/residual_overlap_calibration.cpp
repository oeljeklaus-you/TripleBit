// Source-only calibration diagnostic for unchanged c488 planner + exact resident analyzed donor.
// No timing, forced route, threads, disk, mutable graph, or production changes.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <utility>
namespace {
using triplebit::Store;
using triplebit::Query;
using triplebit::QueryPlan;
using triplebit::QueryProfile;
using Rows=std::vector<std::vector<std::string>>;
using Strategy=QueryPlan::Strategy;
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
std::string term(const char* k,unsigned i){
  std::ostringstream o;o<<"<urn:cal:"<<k<<":"<<std::setw(4)<<std::setfill('0')<<i<<">";return o.str();
}
const std::string p="<urn:cal:p>",q="<urn:cal:q>",r="<urn:cal:r>",vocab="<urn:cal:vocab>",anchor="<urn:cal:anchor>";
Rows bag(Rows x){std::sort(x.begin(),x.end());return x;}
void capture(Rows& a,const Store::Row& b){a.emplace_back(b.begin(),b.end());}
std::uint64_t digest(const Rows& rows){
  std::uint64_t h=14695981039346656037ULL;
  auto put=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
  for(const auto& row:rows){for(const auto& col:row){for(unsigned char c:col)put(c);put(0);}put(255);}
  return h;
}
struct Fixture {
  unsigned overlap;bool inverse;
  std::string data;Rows triples;
  std::array<std::vector<unsigned>,66> left,right;
  Fixture(unsigned n,bool rev):overlap(n),inverse(rev){
    need(n<=32,"bounded exact fixture");
    auto add=[&](const std::string& a,const std::string& pred,const std::string& b){
      data+=a+" "+pred+" "+b+" .\n";triples.push_back({a,pred,b});
    };
    // Stable vocabulary preload, not a claim about numeric parity. None of these
    // triples have p/q/r predicate. Both disjoint modal keys exist in dictionary.
    for(unsigned i=0;i<66;++i)add(anchor,vocab,term("h",i));
    for(unsigned i=0;i<1057;++i)for(const char* k:{"a","b","c"})add(anchor,vocab,term(k,i));
    auto left_edge=[&](unsigned h,unsigned a){
      left.at(h).push_back(a);
      if(inverse)add(term("h",h),p,term("a",a));else add(term("a",a),p,term("h",h));
    };
    auto right_edge=[&](unsigned h,unsigned b){
      right.at(h).push_back(b);
      if(inverse)add(term("b",b),q,term("h",h));else add(term("h",h),q,term("b",b));
    };
    for(unsigned i=0;i<33;++i){left_edge(0,i);right_edge(1,i);}
    for(unsigned j=0;j<32;++j)for(unsigned i=0;i<32;++i){
      left_edge(2+2*j,33+32*j+i);
      right_edge(2+2*j+(j>=n),33+32*j+i);
    }
    for(unsigned i=0;i<1057;++i)add(term("b",i),r,term("c",i));
    need(triples.size()==6408,"exact graph population");
    triples=bag(std::move(triples));
    need(std::adjacent_find(triples.begin(),triples.end())==triples.end(),"unique RDF triples");
  }
  Query chain(bool three,bool swapped) const {
    Query x;
    if(inverse){
      x.patterns.push_back({{true,"h"},{false,p},{true,"a"}});
      x.patterns.push_back({{true,"b"},{false,q},{true,"h"}});
    }else{
      x.patterns.push_back({{true,"a"},{false,p},{true,"h"}});
      x.patterns.push_back({{true,"h"},{false,q},{true,"b"}});
    }
    if(swapped)std::swap(x.patterns[0],x.patterns[1]);
    if(three)x.patterns.push_back({{true,"b"},{false,r},{true,"c"}});
    x.projection={"a","h","b"};if(three)x.projection.push_back("c");
    return x;
  }
  Rows expected(bool three)const {
    Rows want;
    for(unsigned h=0;h<66;++h)for(unsigned a:left[h])for(unsigned b:right[h]){
      std::vector<std::string> row{term("a",a),term("h",h),term("b",b)};
      if(three)row.push_back(term("c",b));want.push_back(std::move(row));
    }
    need(want.size()==1024ULL*overlap,"exact independent cross-product cardinality");
    want=bag(std::move(want));
    const auto fixed=overlap==0?14695981039346656037ULL:
      overlap==1?(three?1198549876780721297ULL:14427636592667686677ULL):
      (three?12392607940869120305ULL:14817975067465411409ULL);
    need((overlap==0||overlap==1||overlap==32)&&digest(want)==fixed,"independent fixed lexical oracle digest");
    return want;
  }
};
void one_bound(const Store& s,const std::string& pred,bool key_object,unsigned h,unsigned expected){
  Query x;const auto k=term("h",h);
  if(key_object)x.patterns.push_back({{true,"leaf"},{false,pred},{false,k}});
  else x.patterns.push_back({{false,k},{false,pred},{true,"leaf"}});
  x.projection={"leaf"};
  std::uint64_t rows=0;s.select(x,[&](const Store::Row&){++rows;});
  const auto plan=s.explain(x,1);
  need(rows==expected&&plan.patterns.size()==1&&plan.patterns[0].estimated_rows==expected,"exact resident one-bound degree");
}
void check_stats(const QueryPlan::PatternPlan& st,bool hub_object){
  need(st.estimated_rows==1057&&st.subjects&&st.objects,"actual exact stats");
  const auto hub=hub_object?*st.objects:*st.subjects;
  const auto leaf=hub_object?*st.subjects:*st.objects;
  need(hub.distinct==33&&hub.peak==33&&leaf.distinct==1057&&leaf.peak==1,"actual endpoint distribution");
}
std::string plan_wire(const QueryPlan& x){
  std::ostringstream o;o<<static_cast<unsigned>(x.strategy)<<','<<x.workers<<',';
  if(x.first_pattern)o<<*x.first_pattern;else o<<'-';o<<',';
  if(x.estimated_join)o<<x.estimated_join->first<<':'<<x.estimated_join->second<<':'<<x.estimated_join->rows;else o<<'-';
  for(const auto& z:x.patterns){
    o<<';'<<z.estimated_rows<<':'<<z.so_chunks<<':'<<z.os_chunks<<':';
    if(z.subjects)o<<z.subjects->distinct<<':'<<z.subjects->peak;else o<<'-';
    o<<':';if(z.objects)o<<z.objects->distinct<<':'<<z.objects->peak;else o<<'-';
  }
  for(const auto& op:x.operators)o<<';'<<op;return o.str();
}
void run(const Store& s,const Fixture& f,bool three,bool swapped,bool analyzed){
  const auto query=f.chain(three,swapped);
  const auto expected=f.expected(three);
  const auto plan=s.explain(query,1);
  const unsigned pi=swapped?1:0,qi=swapped?0:1;
  const auto strategy=three?Strategy::SemiJoin:Strategy::MergeJoin;
  need(plan.strategy==strategy&&plan.workers==1&&plan.patterns.size()==(three?3:2)&&plan.operators.empty(),"source-predicted natural strategy");
  if(analyzed){
    check_stats(plan.patterns[pi],!f.inverse);
    check_stats(plan.patterns[qi],f.inverse);
    if(three){
      const auto& st=plan.patterns[2];
      need(st.estimated_rows==1057&&st.subjects&&st.objects&&st.subjects->distinct==1057&&st.objects->distinct==1057&&st.subjects->peak==1&&st.objects->peak==1,"r one-to-one stats");
      need(plan.estimated_join&&plan.estimated_join->first==qi&&plan.estimated_join->second==2&&plan.estimated_join->rows==1057&&plan.first_pattern==qi,"existing q/r selected pair and seed");
    }else{
      need(plan.estimated_join&&plan.estimated_join->first==0&&plan.estimated_join->second==1&&plan.estimated_join->rows==32768&&!plan.first_pattern,"constant residual estimate, merge route");
    }
  }else{
    need(!plan.estimated_join,"ordinary no-statistics fallback");
    for(const auto& st:plan.patterns)need(!st.subjects&&!st.objects,"ordinary stats absent");
  }
  Rows prof,actual;
  const auto profile=s.profile(query,[&](const auto& row){capture(prof,row);},1);
  s.select_parallel(query,[&](const auto& row){capture(actual,row);},1);
  need(plan_wire(profile.plan)==plan_wire(plan)&&profile.actual_strategy==strategy&&profile.workers==1&&profile.patterns.size()==plan.patterns.size(),"planned and actual routes");
  need(profile.output_rows==expected.size()&&profile.solutions==expected.size()&&actual==prof&&bag(std::move(actual))==expected,"exact full lexical bag and callback order");
  need(profile.merge_streamed_groups==0&&profile.merge_streamed_rows==0&&profile.merge_peak_buffer_rows<=66,"no oversized merge fallback");
  if(!three)for(const auto& z:profile.patterns)need(z.merge.opens>0&&z.reduction.opens==0,"natural merge path");
  if(three){
    std::uint64_t reduction=0,probes=0;for(const auto& z:profile.patterns){reduction+=z.reduction.opens;probes+=z.probe.opens;}
    need(reduction>0,"natural semijoin reduction reached");
    if(f.overlap==0)need(probes==0,"disjoint reduction ends before final probing");
  }
  // Record only native counts and actual route, not timings or guessed physical plans.
  std::cout<<"CALIBRATION "<<f.overlap<<' '<<f.inverse<<' '<<three<<' '<<swapped<<' '<<analyzed<<' '
    <<expected.size()<<' '<<digest(expected)<<' '<<plan_wire(plan)<<' '<<static_cast<unsigned>(profile.actual_strategy)<<' '
    <<profile.workers<<' '<<profile.solutions<<' '<<profile.output_rows<<' '<<profile.merge_streamed_groups<<' '
    <<profile.merge_streamed_rows<<' '<<profile.merge_peak_buffer_rows;
  for(const auto& st:profile.patterns)std::cout<<' '<<st.reduction.opens<<':'<<st.reduction.rows<<':'<<st.merge.opens<<':'<<st.merge.rows<<':'<<st.probe.opens<<':'<<st.probe.rows;
  std::cout<<'\n';
}
}
int main(){
  try{
    unsigned cases=0;
    for(unsigned overlap:{0U,1U,32U})for(bool inverse:{false,true}){
      const Fixture f(overlap,inverse);
      std::istringstream in(f.data);
      auto store=Store::build_analyzed(in,4);
      need(store.size()==f.triples.size(),"exact resident graph size");
      Query all;all.patterns.push_back({{true,"s"},{true,"p"},{true,"o"}});all.projection={"s","p","o"};
      Rows graph;store.select(all,[&](const auto& row){capture(graph,row);});
      need(bag(std::move(graph))==f.triples,"actual entire graph membership");
      one_bound(store,p,!inverse,0,33);one_bound(store,p,!inverse,1,0);
      one_bound(store,q,inverse,1,33);one_bound(store,q,inverse,0,0);
      one_bound(store,p,!inverse,2,32);one_bound(store,q,inverse,2,overlap?32:0);
      for(bool three:{false,true})for(bool swapped:{false,true}){run(store,f,three,swapped,true);++cases;}
      // Separate no-stats control, not a timed baseline. Preserve all results.
      if(overlap==1&&!inverse){
        std::istringstream plain(f.data);auto ordinary=Store::build(plain);
        for(bool three:{false,true}){run(ordinary,f,three,false,false);++cases;}
      }
    }
    need(cases==26,"exact fixed number of scenes");
    std::cout<<"CALIBRATION_END "<<cases<<'\n';
    return 0;
  }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
