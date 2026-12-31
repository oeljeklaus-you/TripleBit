// New TPS planner cost fixture, independently predeclared. Compiler-only until separate protected review.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <bit>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#include <unistd.h>
#if defined(TRIPLEBIT_EXPERIMENTAL_UNMATCHED_MODAL_PEAK) || defined(TRIPLEBIT_EXPERIMENTAL_UMPC_PROBE_BYPASS) || defined(TRIPLEBIT_EXPERIMENTAL_TWO_PATTERN_STATS_REUSE) || defined(TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE) || defined(TRIPLEBIT_TEST_UMPC_PROBE_BYPASS) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER)
#error helper must be identical and compiled separately without variant macros
#endif
namespace {
using triplebit::Store; using triplebit::Query; using triplebit::QueryPlan;
using Strategy=QueryPlan::Strategy;using Clock=std::chrono::steady_clock;
using Row=std::array<std::string,2>;using Triple=std::array<std::string,3>;
constexpr std::uint64_t CAP_NS=175000000000ULL;
constexpr std::size_t SAMPLES=4096;
constexpr unsigned COLD=4096,PREDS=COLD+7,TRIPLES=4634;
constexpr std::array<unsigned,7> counts{8,8,8,1,1,256,256};
constexpr std::string_view READY="B1_WORKLOAD_READY_V1\n";
void need(bool v,const char* msg){if(!v)throw std::runtime_error(msg);}
bool barrier() noexcept{
 unsigned char g=0,x=0;ssize_t n;
 do{n=::read(STDIN_FILENO,&g,0);}while(n<0&&errno==EINTR);if(n!=0)return false;
 do{n=::write(STDOUT_FILENO,READY.data(),READY.size());}while(n<0&&errno==EINTR);
 if(n!=static_cast<ssize_t>(READY.size()))return false;
 do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);if(n!=1||g!='G')return false;
 do{n=::read(STDIN_FILENO,&x,1);}while(n<0&&errno==EINTR);return n==0;
}
std::string iri(const std::string& s){return "<urn:tps:"+s+">";}
std::string key(unsigned k){return iri("key:"+std::to_string(k));}
std::string leaf(unsigned p,unsigned k){return iri("leaf:"+std::to_string(p)+":"+std::to_string(k));}
std::string pred(unsigned p){return p<7?iri("hot:"+std::to_string(p)):iri("cold:"+std::to_string(p-7));}
bool reversed(unsigned p){return p==2;}
enum Mode{Full,Budget,Default,Partial};
bool selected(Mode m,unsigned p){return m==Full||(m==Budget&&(p<3||p==5||p==6))||(m==Partial&&p==5);}
struct Fixture{
 std::string text;std::vector<Triple> rows;
 void add(Triple t){text+=t[0]+" "+t[1]+" "+t[2]+" .\n";text+=t[0]+" "+t[1]+" "+t[2]+" .\n";rows.push_back(std::move(t));}
 Fixture(){
  for(unsigned p=0;p<7;++p)for(unsigned k=0;k<counts[p];++k){Triple t{key(k),pred(p),leaf(p,k)};if(reversed(p))std::swap(t[0],t[2]);add(std::move(t));}
  for(unsigned i=0;i<COLD;++i)add({iri("cold-s:"+std::to_string(i)),pred(i+7),iri("cold-o:"+std::to_string(i))});
  std::sort(rows.begin(),rows.end());need(rows.size()==TRIPLES&&std::adjacent_find(rows.begin(),rows.end())==rows.end(),"fixed distinct RDF graph");
 }
};
template<std::size_t N> struct Bag{
 const std::vector<std::array<std::string,N>>& oracle;std::vector<unsigned char> seen;std::size_t n=0;
 explicit Bag(const std::vector<std::array<std::string,N>>& v):oracle(v),seen(v.size()){}
 void reset(){std::fill(seen.begin(),seen.end(),0);n=0;}
 void emit(const Store::Row& row){
  need(row.size()==N,"exact lexical width");std::array<std::string_view,N> q{};for(unsigned i=0;i<N;++i)q[i]=row[i];
  const auto it=std::lower_bound(oracle.begin(),oracle.end(),q,[](const auto& a,const auto& b){for(unsigned i=0;i<N;++i){std::string_view x=a[i];if(x!=b[i])return x<b[i];}return false;});
  need(it!=oracle.end(),"exact bag member");for(unsigned i=0;i<N;++i)need((*it)[i]==q[i],"exact lexical row");
  const auto j=static_cast<std::size_t>(it-oracle.begin());need(!seen[j],"exact unique callback");seen[j]=1;++n;
 }
 void complete()const{need(n==oracle.size(),"exact bag cardinality");}
};
bool same_stats(const auto& a,const auto& b){return bool(a)==bool(b)&&(!a||(a->distinct==b->distinct&&a->peak==b->peak));}
void same_plan(const QueryPlan& a,const QueryPlan& b){
 need(a.strategy==b.strategy&&a.workers==b.workers&&a.first_pattern==b.first_pattern&&a.operators==b.operators&&a.patterns.size()==b.patterns.size(),"exact plan routes and operators");
 need(bool(a.estimated_join)==bool(b.estimated_join),"exact estimate presence");
 if(a.estimated_join)need(a.estimated_join->first==b.estimated_join->first&&a.estimated_join->second==b.estimated_join->second&&a.estimated_join->rows==b.estimated_join->rows,"exact estimate order");
 for(std::size_t i=0;i<a.patterns.size();++i){const auto& x=a.patterns[i];const auto& y=b.patterns[i];need(x.estimated_rows==y.estimated_rows&&x.so_chunks==y.so_chunks&&x.os_chunks==y.os_chunks&&same_stats(x.subjects,y.subjects)&&same_stats(x.objects,y.objects),"exact pattern estimates/chunks/typed stats");}
}
std::string hex(const std::string& s){constexpr auto a="0123456789abcdef";std::string r;for(unsigned char c:s){r+=a[c>>4];r+=a[c&15];}return r;}
std::string plan_wire(const QueryPlan& p){
 std::ostringstream o;o<<static_cast<unsigned>(p.strategy)<<','<<p.workers<<',';if(p.first_pattern)o<<*p.first_pattern;else o<<'-';o<<',';
 if(p.estimated_join)o<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else o<<'-';
 o<<','<<p.patterns.size()<<','<<p.operators.size();
 auto endpoint=[&](const auto& e){if(e)o<<e->distinct<<':'<<e->peak;else o<<'-';};
 for(const auto& x:p.patterns){o<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';endpoint(x.subjects);o<<',';endpoint(x.objects);}
 for(const auto& x:p.operators)o<<';'<<hex(x);return o.str();
}
std::string row_wire(const std::vector<Row>& rows){std::string s;for(const auto& r:rows){if(!s.empty())s+=';';s+=hex(r[0])+','+hex(r[1]);}return s.empty()?"-":s;}
Store build(Mode m,const Fixture& f){
 std::istringstream in(f.text);auto s=m==Full?Store::build_analyzed(in,PREDS):m==Budget?Store::build_analyzed_budgeted(in,5,2):m==Partial?Store::build_analyzed_budgeted(in,1,1):Store::build(in);
 need(s.size()==TRIPLES,"exact resident graph size");Query all;all.projection={"s","p","o"};all.patterns={{{true,"s"},{true,"p"},{true,"o"}}};
 Bag<3> bag(f.rows);s.select(all,[&](const Store::Row& r){bag.emit(r);});bag.complete();
 for(unsigned p=0;p<PREDS;++p){Query q;q.projection={"s","o"};q.patterns={{{true,"s"},{false,pred(p)},{true,"o"}}};const auto plan=s.explain(q,1);
  need(plan.strategy==Strategy::SerialScan&&plan.workers==1&&plan.patterns.size()==1,"exact typed predicate public plan");const auto& z=plan.patterns[0];unsigned n=p<7?counts[p]:1;
  need(z.estimated_rows==n&&z.subjects.has_value()==selected(m,p)&&z.objects.has_value()==selected(m,p),"exact stats selection membership");
  if(selected(m,p))need(z.subjects->distinct==n&&z.objects->distinct==n&&z.subjects->peak==1&&z.objects->peak==1,"exact selected endpoint stats");}
 return s;
}
struct Case{const char* label;Mode mode;unsigned p0,p1,p2,n;bool target;const char* plan;};
constexpr unsigned NONE=9999;
constexpr std::array<Case,10> cases{{
 {"full-so",Full,0,1,9999,8,true,"6,1,-,0:1:8,2,0;8,1,0,8:1,8:1;8,1,0,8:1,8:1"},
 {"full-os",Full,2,0,9999,8,true,"6,1,-,0:1:8,2,0;8,0,1,8:1,8:1;8,1,0,8:1,8:1"},
 {"budget-so",Budget,0,1,9999,8,true,"6,1,-,0:1:8,2,0;8,1,0,8:1,8:1;8,1,0,8:1,8:1"},
 {"budget-os",Budget,2,0,9999,8,true,"6,1,-,0:1:8,2,0;8,0,1,8:1,8:1;8,1,0,8:1,8:1"},
 {"no-stats",Default,0,1,9999,8,false,"6,1,-,-,2,0;8,1,0,-,-;8,1,0,-,-"},
 {"partial-dense",Partial,5,6,9999,256,false,"6,1,-,-,2,0;256,1,0,256:1,256:1;256,1,0,-,-"},
 {"three-patterns",Full,0,1,2,8,false,"6,1,-,0:1:8,3,0;8,1,0,8:1,8:1;8,1,0,8:1,8:1;8,0,1,8:1,8:1"},
 {"dense",Full,5,6,9999,256,false,"6,1,-,0:1:256,2,0;256,1,0,256:1,256:1;256,1,0,256:1,256:1"},
 {"same-predicate",Full,0,0,9999,8,false,"6,1,-,0:1:8,2,0;8,1,0,8:1,8:1;8,1,0,8:1,8:1"},
 {"tiny",Full,3,4,9999,1,false,"6,1,-,0:1:1,2,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},
}};
Query query(const Case& c){
 Query q;q.projection={"l","r"};auto add=[&](unsigned p,const char* v){Query::Term k{true,"k"},l{true,v},pterm{false,pred(p)};q.patterns.push_back(reversed(p)?Query::Pattern{l,pterm,k}:Query::Pattern{k,pterm,l});};
 add(c.p0,"l");add(c.p1,"r");if(c.p2!=NONE)add(c.p2,"z");return q;
}
std::vector<Row> expected(const Case& c){std::vector<Row> r;for(unsigned k=0;k<c.n;++k)r.push_back({leaf(c.p0,k),leaf(c.p1,k)});std::sort(r.begin(),r.end());return r;}
std::vector<unsigned> group(unsigned g){switch(g%3){case 0:return {0,1,2,3};case 1:return {4,5,6};default:return {7,8,9};}}
unsigned calls(unsigned g,unsigned c){if(g<3)return 262144;if(c==5||c==7)return 8192;if(c==9)return 131072;return 65536;}
std::string work_wire(const triplebit::QueryProfile& p){
 std::uint64_t po=0,pr=0,mo=0,mr=0;for(const auto& z:p.patterns){po+=z.probe.opens;pr+=z.probe.rows;mo+=z.merge.opens;mr+=z.merge.rows;}
 std::ostringstream o;o<<po<<','<<pr<<','<<mo<<','<<mr<<','<<p.merge_streamed_groups<<','<<p.merge_peak_buffer_rows;return o.str();
}
std::string expected_work(const Case& c){unsigned k=c.p2==NONE?2:3;return "0,0,"+std::to_string(k)+","+std::to_string(k*c.n)+",0,"+std::to_string(k);}
struct Preflight{Query q;QueryPlan plan;std::vector<Row> rows;};
Preflight preflight(const Store& s,const Case& c){
 auto q=query(c);auto plan=s.explain(q,1);need(plan_wire(plan)==c.plan,"exact source-derived natural full plan");auto rows=expected(c);Bag<2> bag(rows);
 auto p=s.profile(q,[&](const Store::Row& row){bag.emit(row);},1);bag.complete();
 need(p.actual_strategy==Strategy::MergeJoin&&p.workers==1&&p.output_rows==rows.size()&&work_wire(p)==expected_work(c),"exact public natural route/work/rows");same_plan(plan,p.plan);
 bag.reset();s.select(q,[&](const Store::Row& row){bag.emit(row);});bag.complete();
 return {std::move(q),std::move(plan),std::move(rows)};
}
std::uint64_t ns(Clock::time_point a,Clock::time_point b){auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(d>0&&static_cast<std::uint64_t>(d)<CAP_NS,"strict positive elapsed");return static_cast<std::uint64_t>(d);}
void add(std::uint64_t& a,std::uint64_t b){need(b<CAP_NS&&a<CAP_NS-b,"bounded entire sum");a+=b;}
void push32(std::vector<unsigned char>& v,std::uint64_t x){need(x>0&&x<=std::numeric_limits<std::uint32_t>::max(),"lossless fixed individual duration");for(unsigned i=0;i<4;++i)v.push_back(static_cast<unsigned char>((x>>(8*i))&255));}
std::string b64(const std::vector<unsigned char>& v){constexpr auto a="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";std::string out;out.reserve((v.size()+2)/3*4);for(std::size_t i=0;i<v.size();i+=3){auto x=(std::uint32_t(v[i])<<16)|(i+1<v.size()?std::uint32_t(v[i+1])<<8:0)|(i+2<v.size()?v[i+2]:0);out+=a[(x>>18)&63];out+=a[(x>>12)&63];out+=i+1<v.size()?a[(x>>6)&63]:'=';out+=i+2<v.size()?a[x&63]:'=';}return out;}
}
int main(int argc,char** argv){
 if(!barrier())return 125;
 try{
  need(argc==3,"exact fixed group/mode");std::string_view gg=argv[1],mode=argv[2];need(gg.size()==1&&gg[0]>='0'&&gg[0]<='5'&&(mode=="off"||mode=="on"),"fixed group/mode");
  unsigned g=gg[0]-'0';const auto ids=group(g);std::array<std::unique_ptr<Store>,4> stores;
  {Fixture f;for(auto i:ids){const auto& c=cases[i];if(!stores[c.mode])stores[c.mode]=std::make_unique<Store>(build(c.mode,f));}}
  const auto whole_start=Clock::now();std::vector<Preflight> pre;for(auto i:ids)pre.push_back(preflight(*stores[cases[i].mode],cases[i]));
  std::cout<<"TPS_START "<<g<<' '<<mode<<' '<<TRIPLES<<' '<<PREDS<<' '<<(g<3?"EXPLAIN":"SELECT")<<'\n';
  std::uint64_t total_direct=0;
  for(unsigned i=0;i<ids.size();++i){
   const auto id=ids[i];const auto& c=cases[id];const auto& st=*stores[c.mode];const auto& pf=pre[i];Bag<2> bag(pf.rows);
   auto op=[&](std::uint64_t& api,std::uint64_t& wall){const auto w0=Clock::now();
    if(g<3){const auto a0=Clock::now();auto p=st.explain(pf.q,1);const auto a1=Clock::now();same_plan(p,pf.plan);api=ns(a0,a1);}
    else{bag.reset();const auto a0=Clock::now();st.select(pf.q,[&](const Store::Row& row){bag.emit(row);});const auto a1=Clock::now();bag.complete();api=ns(a0,a1);}
    wall=ns(w0,Clock::now());need(api<=wall,"nested clock");};
   std::uint64_t api=0,wall=0;for(unsigned j=0;j<128;++j)op(api,wall);
   unsigned n=calls(g,id);need(n%SAMPLES==0,"fixed evenly spaced sampling");const unsigned stride=n/SAMPLES;std::vector<unsigned char> raw;raw.reserve(SAMPLES*8);
   std::uint64_t a=0,w=0;const auto d0=Clock::now();
   for(unsigned j=0;j<n;++j){op(api,wall);add(a,api);add(w,wall);if(j%stride==stride/2){push32(raw,api);push32(raw,wall);}}
   const auto d=ns(d0,Clock::now());need(raw.size()==SAMPLES*8&&a<=w&&w<=d,"exact all-call/direct inclusion");add(total_direct,d);
   std::cout<<"TPS_CLASS "<<id<<' '<<n<<' '<<SAMPLES<<' '<<a<<' '<<w<<' '<<d<<' '<<plan_wire(pf.plan)<<' '<<expected_work(c)<<' '<<row_wire(pf.rows)<<' '<<b64(raw)<<'\n';
  }
  const auto whole=ns(whole_start,Clock::now());need(total_direct<=whole,"whole encloses direct classes");std::cout<<"TPS_END LIVE_STORES "<<whole<<'\n';std::cout.flush();need(bool(std::cout),"exact flushed output");std::_Exit(0);
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
