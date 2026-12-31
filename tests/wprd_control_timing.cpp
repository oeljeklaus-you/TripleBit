// WPR genuine resident control-only exact all-call marginal; compiler-only until reviewed.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <bit>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#include <unistd.h>
#if defined(TRIPLEBIT_EXPERIMENTAL_WINNING_PAIR_ROUTE) || defined(TRIPLEBIT_TEST_WINNING_PAIR_ROUTE)
#error separately compiled identical nohook timing helper
#endif
namespace {
using triplebit::Store; using triplebit::Query; using triplebit::QueryPlan;
using Clock=std::chrono::steady_clock;
using Rows=std::vector<std::vector<std::string>>;
constexpr std::uint64_t CAP_NS=175000000000ULL,MAX_CALL_NS=10000000000ULL;
constexpr std::size_t RAW_CAP=1048576;
constexpr std::string_view READY="B1_WORKLOAD_READY_V1\n";
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
bool barrier() noexcept{
 unsigned char g=0,x=0;ssize_t n;
 do{n=::read(STDIN_FILENO,&g,0);}while(n<0&&errno==EINTR);if(n!=0)return false;
 do{n=::write(STDOUT_FILENO,READY.data(),READY.size());}while(n<0&&errno==EINTR);
 if(n!=static_cast<ssize_t>(READY.size()))return false;
 do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);if(n!=1||g!='G')return false;
 do{n=::read(STDIN_FILENO,&x,1);}while(n<0&&errno==EINTR);return n==0;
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

enum Shape{Star,Chain,Reverse,Skew,Dense};
struct Case{const char* label;unsigned k;Shape shape;bool stats;unsigned ecalls,scalls;std::uint64_t triples,rows,digest;const char* plan;};
constexpr std::array<Case,10> cases{{
 {"star2",2,Star,true,81920,81920,2,1,13965896776145671694ULL,"6,1,-,0:1:1,2,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},
 {"star16",16,Star,true,32768,32768,16,1,15681807908544843203ULL,"6,1,-,0:1:1,16,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},
 {"star32",32,Star,true,16384,16384,32,1,8578694590630342477ULL,"6,1,-,0:1:1,32,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},
 {"chain16",16,Chain,true,32768,32768,16,1,15681807908544843203ULL,"5,1,0,0:1:1,16,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},
 {"chain32",32,Chain,true,16384,16384,32,1,8578694590630342477ULL,"5,1,0,0:1:1,32,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},
 {"reversed16",16,Reverse,true,32768,32768,16,1,17728263375324355632ULL,"6,1,-,0:1:1,16,0;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1"},
 {"no-stats",16,Star,false,32768,32768,16,1,15681807908544843203ULL,"6,1,-,-,16,0;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-"},
 {"star33",33,Star,true,16384,16384,33,1,1052111827039703348ULL,"6,1,-,-,33,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},
 {"strict-second-winner",3,Skew,true,16384,16384,17,64,6248222412385046693ULL,"6,1,-,2:0:8,3,0;8,1,0,1:8,8:1;8,1,0,1:8,8:1;1,1,0,1:1,1:1"},
 {"dense8",8,Dense,true,65536,4096,16,256,11295563389977061925ULL,"6,1,-,0:1:4,8,0;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1;2,1,0,1:2,2:1"},
}};
std::vector<unsigned> group(unsigned g){
 switch(g){case 0:return {0};case 3:return {3,4};case 4:return {5,6};case 5:return {7,8};case 6:return {9};default:throw std::runtime_error("exact control group");}
}
unsigned count_for(unsigned c,unsigned api){
 need(api<2,"fixed API");
 switch(c){
  case 0:return api?327680:655360;
  case 3:return api?32768:131072;
  case 4:return api?16384:65536;
  case 5:return api?32768:65536;
  case 6:return api?65536:131072;
  case 7:return api?32768:65536;
  case 8:return api?65536:262144;
  case 9:return api?16384:131072;
  default:throw std::runtime_error("exact control class");
 }
}
std::size_t wire_limit(unsigned g){
 switch(g){case 0:return 644778;case 3:return 826708;case 4:return 838996;case 5:return 871764;case 6:return 435882;default:throw std::runtime_error("exact wire scope");}
}
struct Fixture{
 Query q;std::string data;Rows graph,expected;
 explicit Fixture(const Case& c){
  std::vector<std::pair<unsigned,unsigned>> edges;
  auto add=[&](std::string a,std::string b,std::string d){data+=a+" "+b+" "+d+" .\n";graph.push_back({std::move(a),std::move(b),std::move(d)});};
  for(unsigned i=0;i<c.k;++i){
   unsigned a=c.shape==Chain?i:0,b=i+1;if(c.shape==Reverse&&i%2)std::swap(a,b);
   edges.emplace_back(a,b);q.patterns.push_back({{true,var(a)},{false,term("p",i)},{true,var(b)}});
   add(term("v",a),term("p",i),term("v",b));
   if(c.shape==Skew&&i<2)for(unsigned j=0;j<7;++j)add(term("v",0),term("p",i),term("extra",100*i+j));
   if(c.shape==Dense)add(term("v",0),term("p",i),term("dense",i));
  }
  const auto first=edges.front().first,last=edges.back().second;q.projection={var(first),var(last),var(first)};
  const Rows::value_type row{term("v",first),term("v",last),term("v",first)};
  if(c.shape==Skew)expected.assign(64,row);
  else if(c.shape==Dense){expected.assign(128,row);for(unsigned i=0;i<128;++i)expected.push_back({term("v",first),term("dense",7),term("v",first)});}
  else expected={row};
  graph=bag(std::move(graph));expected=bag(std::move(expected));
  need(graph.size()==c.triples&&expected.size()==c.rows&&digest(expected)==c.digest,"exact independent lexical fixture");
 }
};
struct Prepared {
 Fixture fixture;Store store;std::string plan;
 explicit Prepared(const Case& c):fixture(c),store([&]{std::istringstream in(fixture.data);return c.stats?Store::build_analyzed(in,c.k):Store::build(in);}()){
  need(store.size()==c.triples,"exact resident graph size");
  Query all;all.patterns.push_back({{true,"s"},{true,"p"},{true,"o"}});all.projection={"s","p","o"};
  Rows graph;store.select(all,[&](const auto& row){emit(graph,row);});need(bag(std::move(graph))==fixture.graph,"exact all graph membership");
  auto e=store.explain(fixture.q,1);plan=plan_wire(e);need(plan==c.plan&&e.workers==1&&e.operators.empty(),"exact natural plan");
  Rows prof;auto p=store.profile(fixture.q,[&](const auto& row){emit(prof,row);},1);
  need(plan_wire(p.plan)==plan&&p.actual_strategy==e.strategy&&p.output_rows==fixture.expected.size()&&bag(prof)==fixture.expected,"exact public profile");
  Rows actual;store.select_parallel(fixture.q,[&](const auto& row){emit(actual,row);},1);
  need(actual==prof&&bag(std::move(actual))==fixture.expected,"exact public natural ordered callback preflight");
 }
};
std::uint64_t ns(Clock::time_point a,Clock::time_point b){auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(d>0&&static_cast<std::uint64_t>(d)<CAP_NS,"positive bounded elapsed");return static_cast<std::uint64_t>(d);}
void add(std::uint64_t& a,std::uint64_t b){need(b<CAP_NS&&a<CAP_NS-b,"bounded sum");a+=b;}
struct Gamma{
 std::vector<unsigned char> raw;
 std::uint64_t bits=0;
 void bit(bool b){
  if(bits%8==0)raw.push_back(0);
  if(b)raw.back()|=static_cast<unsigned char>(1u<<(7-bits%8));
  ++bits;
 }
 void put(std::uint64_t x){
  need(x>0,"positive gamma");
  const unsigned w=std::bit_width(x);
  for(unsigned i=1;i<w;++i)bit(false);
  for(unsigned i=w;i>0;--i)bit(bool((x>>(i-1))&1u));
 }
};
struct Record{
 unsigned id,api,n;
 std::uint64_t sum=0,direct=0,distinct=0;
 std::vector<std::uint64_t> samples;
 Gamma encoded;
};
void encode_record(Record& r){
 // All samples are retained and sorted only after all native measurement.
 need(r.samples.size()==r.n&&r.n>0,"complete duration multiset");
 std::sort(r.samples.begin(),r.samples.end());
 std::uint64_t prev=0,sum=0,counted=0;
 for(std::size_t a=0;a<r.samples.size();){
  std::size_t b=a+1;
  while(b<r.samples.size()&&r.samples[b]==r.samples[a])++b;
  const auto v=r.samples[a];
  const std::uint64_t count=b-a;
  need(v>prev&&v<=MAX_CALL_NS&&count>0&&v<=CAP_NS/count,"exact gamma run");
  add(sum,v*count);counted+=count;
  r.encoded.put(v-prev);r.encoded.put(count);
  prev=v;++r.distinct;a=b;
 }
 need(counted==r.n&&sum==r.sum&&r.distinct<=r.n,"exact gamma count and sum");
 need(r.encoded.bits<=2ULL*r.n+1465000ULL&&r.encoded.raw.size()==(r.encoded.bits+7)/8,"proven binary gamma bound");
 // Samples are no longer needed at exit; keep the complete encoded multiset and all Stores.
 std::vector<std::uint64_t>().swap(r.samples);
}
std::uint64_t call(const Prepared& p,unsigned api){
 if(api==0){auto a=Clock::now();auto e=p.store.explain(p.fixture.q,1);auto b=Clock::now();need(plan_wire(e)==p.plan,"exact every explain");return ns(a,b);}
 Rows rows;rows.reserve(p.fixture.expected.size());
 auto a=Clock::now();p.store.select_parallel(p.fixture.q,[&](const auto& row){emit(rows,row);},1);auto b=Clock::now();
 need(bag(std::move(rows))==p.fixture.expected,"exact every SELECT bag");return ns(a,b);
}
}
int main(int argc,char** argv){
 if(!barrier())return 125;
 try{
  need(argc==3,"fixed group/mode");std::string_view gg=argv[1],mode=argv[2];
  need(gg.size()==1&&(gg[0]=='0'||gg[0]=='3'||gg[0]=='4'||gg[0]=='5'||gg[0]=='6')&&(mode=="off"||mode=="on"),"fixed control-only scope");
  unsigned g=gg[0]-'0';auto ids=group(g);auto whole_start=Clock::now();
  std::vector<std::unique_ptr<Prepared>> prep;prep.reserve(ids.size());
  for(auto i:ids)prep.push_back(std::make_unique<Prepared>(cases[i]));
  std::vector<Record> records;records.reserve(2*ids.size());
  for(std::size_t i=0;i<ids.size();++i)for(unsigned api=0;api<2;++api){
   const auto id=ids[i];const auto& pf=*prep[i];unsigned n=count_for(id,api);
   for(unsigned j=0;j<128;++j)(void)call(pf,api);
   records.push_back({id,api,n});auto& r=records.back();r.samples.reserve(n);
   auto start=Clock::now();
   for(unsigned j=0;j<n;++j){auto t=call(pf,api);need(t<=MAX_CALL_NS,"bounded individual duration");add(r.sum,t);r.samples.push_back(t);}
   r.direct=ns(start,Clock::now());need(r.sum<=r.direct&&r.samples.size()==n,"exact nested API/direct and all individual samples");
  }
  std::uint64_t direct_sum=0;for(const auto& r:records)add(direct_sum,r.direct);
  const auto whole=ns(whole_start,Clock::now());need(direct_sum<=whole,"whole encloses all class clocks");
  // Codec and serialization are outside native WHOLE, but still under guard and outer deadline.
  // All Stores remain live, each exact duration contributes to its canonical sorted multiset.
  std::size_t total_payload=0;
  for(auto& r:records){encode_record(r);total_payload+=r.encoded.raw.size();}
  need(total_payload+32768<=wire_limit(g)&&wire_limit(g)<=RAW_CAP,"fixed grouped output bound");
  std::cout<<"WPR_CONTROL_START "<<g<<' '<<mode<<'\n';
  for(const auto& r:records){
   const auto& c=cases[r.id];
   std::cout<<"WPR_CONTROL_CLASS "<<r.id<<' '<<r.api<<' '<<r.n<<' '<<r.sum<<' '<<r.direct<<' '<<c.triples<<' '<<c.rows<<' '<<c.digest<<' '<<c.plan<<' '<<r.distinct<<' '<<r.encoded.bits<<' '<<r.encoded.raw.size()<<'\n';
   std::cout.write(reinterpret_cast<const char*>(r.encoded.raw.data()),static_cast<std::streamsize>(r.encoded.raw.size()));std::cout<<'\n';
  }
  std::cout<<"WPR_CONTROL_END LIVE_STORES "<<whole<<'\n';std::cout.flush();need(bool(std::cout),"exact flushed output");std::_Exit(0);
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
