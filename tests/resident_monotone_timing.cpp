// Adaptive resident monotone natural text SELECT fixed separate comparisons.
// No feature/test macro on this helper; linked core is the only variant.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <bit>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>
#if defined(TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_RANGE) || defined(TRIPLEBIT_TEST_RESIDENT_MONOTONE_RANGE) || defined(TRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_ADAPTIVE) || defined(TRIPLEBIT_TEST_RESIDENT_MONOTONE_ADAPTIVE)
#error exact same helper object must be compiled without variant macros
#endif
namespace {
using triplebit::Store;using triplebit::Query;using triplebit::QueryPlan;
using Clock=std::chrono::steady_clock;
using Row=std::array<std::string,2>;using Edge=std::array<unsigned,3>;
constexpr std::uint64_t CAP_NS=175000000000ULL;
constexpr std::string_view READY="B1_WORKLOAD_READY_V1\n";
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
bool barrier() noexcept {
 unsigned char g=0,x=0;ssize_t n;
 do{n=::read(STDIN_FILENO,&g,0);}while(n<0&&errno==EINTR);if(n!=0)return false;
 do{n=::write(STDOUT_FILENO,READY.data(),READY.size());}while(n<0&&errno==EINTR);
 if(n!=static_cast<ssize_t>(READY.size()))return false;
 do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);if(n!=1||g!='G')return false;
 do{n=::read(STDIN_FILENO,&x,1);}while(n<0&&errno==EINTR);return n==0;
}
std::string node(unsigned n){return "<urn:v:"+std::to_string(n)+">";}
std::string pred(unsigned n){return "<urn:p:"+std::to_string(n)+">";}
std::vector<Edge> fixture(unsigned g){
 std::vector<Edge> e;
 if(g<=1)for(unsigned h=0;h<8;++h)for(unsigned i=0;i<4096;++i){
  unsigned v=8+h*4096+i;
  e.push_back({h,i%8,v});e.push_back({v,(i+1)%8,h});
 }
 if(g==1)for(auto& t:e)std::swap(t[0],t[2]);
 if(g==2)for(unsigned i=0;i<65536;++i)e.push_back({i,i%8,(i+1)%65536});
 if(g==3)for(unsigned k=0;k<4;++k)for(unsigned a=0;a<128;++a)for(unsigned b=0;b<128;++b)
  e.push_back({k*128+a,b%8,((k+1)%4)*128+b});
 if(g==4){
  for(unsigned k=0;k<32;++k)e.push_back({0,0,100+k});
  for(unsigned k=0;k<32;++k)for(unsigned j=0;j<(k==8?1040u:1u);++j)e.push_back({100+k,1,20000+j});
  for(unsigned k=0;k<8192;++k)e.push_back({1000+k,1,22000});
  for(unsigned k=0;k<256;++k)e.push_back({1,2,100+k});
  for(unsigned k=0;k<256;++k)for(unsigned j=0;j<(k%2?16u:1u);++j)e.push_back({100+k,3,23000+j});
  for(unsigned k=0;k<8192;++k)e.push_back({1000+k,3,24000});
 }
 if(g==5){
  for(unsigned k=1;k<=8192;++k)e.push_back({0,0,k});
  // Smaller unbound relation is the natural seed. Its shared variable
  // walks backwards; the anchor target is both-bound, not eligible for reuse.
  for(unsigned k=0;k<512;++k)e.push_back({20000+k,1,512-k});
 }
 if(g==6){
  for(unsigned k=0;k<64;++k)e.push_back({0,0,100+k});
  for(unsigned k=0;k<64;++k)for(unsigned j=0;j<(k%4==1?7u:k%4==3?8u:1u);++j)e.push_back({100+k,1,23000+j});
  for(unsigned k=0;k<8192;++k)e.push_back({1000+k,1,24000});
 }
 constexpr unsigned sizes[]={65536,65536,65536,65536,19919,8704,8528};
 need(g<7&&e.size()==sizes[g],"exact fixture size");return e;
}
struct Scene{const char* label;unsigned id,n,rows,anchor,p0,p1;bool incoming,full,reverse_tail,target;
 unsigned seed;std::uint64_t est0,est1,chunk0,chunk1,open0,open1,rows0,rows1;};
constexpr std::array<Scene,9> scenes{{
 {"skew-so",0,4096,512,0,0,1,false,false,false,true,0,512,8192,1,8,1,512,512,512},
 {"full-scan",1,512,8192,0,0,1,false,true,false,false,0,8192,0,8,0,1,0,8192,0},
 {"skew-os",2,4096,512,0,0,1,true,false,true,true,0,512,8192,1,8,1,512,512,512},
 {"sparse",3,131072,1,0,0,1,false,false,false,false,0,1,8192,1,8,1,1,1,1},
 {"dense",4,16384,256,0,0,1,false,false,false,false,0,16,8192,1,8,1,16,16,256},
 {"boundary",5,4096,1071,0,0,1,false,false,false,false,0,32,9263,1,10,1,32,32,1071},
 {"alternating",6,4096,2176,1,2,3,false,false,false,false,0,256,10368,1,11,1,256,256,2176},
 {"reverse-seed",7,4096,512,0,0,1,false,false,true,false,1,8192,512,8,1,512,1,512,512},
 {"degree7-8",8,4096,272,0,0,1,false,false,false,false,0,64,8464,1,9,1,64,64,272}
}};
std::vector<unsigned> group(unsigned g){switch(g){case 0:return {0,1};case 1:return {2};case 2:return {3};case 3:return {4};case 4:return {5,6};case 5:return {7};case 6:return {8};default:throw std::runtime_error("fixed group");}}
std::string query_text(const Scene& c){
 if(c.full)return "SELECT ?m ?e WHERE { ?m "+pred(c.p1)+" ?e . }";
 const std::string a=c.incoming?"?m "+pred(c.p0)+" "+node(c.anchor):node(c.anchor)+" "+pred(c.p0)+" ?m";
 const std::string b=c.reverse_tail?"?e "+pred(c.p1)+" ?m":"?m "+pred(c.p1)+" ?e";
 return "SELECT ?m ?e WHERE { "+a+" . "+b+" . }";
}
std::vector<Row> expected(const Scene& c,const std::vector<Edge>& e){
 std::vector<Row> r;
 if(c.full){for(auto x:e)if(x[1]==c.p1)r.push_back({node(x[0]),node(x[2])});}
 else{
  std::multimap<unsigned,unsigned> tail;
  for(auto x:e)if(x[1]==c.p1)tail.emplace(x[c.reverse_tail?2:0],x[c.reverse_tail?0:2]);
  for(auto x:e)if(x[1]==c.p0&&x[c.incoming?2:0]==c.anchor){
   const auto k=x[c.incoming?0:2];auto [i,j]=tail.equal_range(k);
   for(;i!=j;++i)r.push_back({node(k),node(i->second)});
  }
 }
 std::sort(r.begin(),r.end());need(r.size()==c.rows&&std::adjacent_find(r.begin(),r.end())==r.end(),"exact independent distinct lexical result bag");return r;
}
struct Bag{
 const std::vector<Row>& want;std::vector<unsigned char> seen;std::size_t n=0;
 explicit Bag(const std::vector<Row>& x):want(x),seen(x.size()){}
 void reset(){std::fill(seen.begin(),seen.end(),0);n=0;}
 void emit(const Store::Row& row){
  need(row.size()==2,"exact lexical width");std::array<std::string_view,2> q{row[0],row[1]};
  const auto i=std::lower_bound(want.begin(),want.end(),q,[](const auto& a,const auto& b){
   for(unsigned k=0;k<2;++k){std::string_view x=a[k];if(x!=b[k])return x<b[k];}return false;});
  need(i!=want.end()&&(*i)[0]==q[0]&&(*i)[1]==q[1],"exact lexical row");
  auto idx=static_cast<std::size_t>(i-want.begin());need(!seen[idx],"exact unique row");seen[idx]=1;++n;
 }
 void finish()const{need(n==want.size(),"exact bag cardinality");}
};
std::uint64_t bag_hash(const std::vector<Row>& rows){
 std::uint64_t h=14695981039346656037ULL;
 auto mix=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
 for(const auto& row:rows){for(const auto& s:row){for(unsigned char c:s)mix(c);mix(0);}mix(255);}return h;
}
void plan_check(const QueryPlan& p,const Scene& c){
 auto route=c.full?QueryPlan::Strategy::SerialScan:QueryPlan::Strategy::IndexedJoin;
 need(p.strategy==route&&p.workers==1&&p.first_pattern==c.seed&&!p.estimated_join&&p.patterns.size()==(c.full?1u:2u),"exact source natural plan");
 need(p.operators==(c.full?std::vector<std::string>{"column-scan"}:std::vector<std::string>{}),"exact natural operator");
 for(unsigned i=0;i<p.patterns.size();++i){const auto& x=p.patterns[i];const auto count=i?c.est1:c.est0,chunks=i?c.chunk1:c.chunk0;
  const bool os=i==0&&c.incoming;
  need(x.estimated_rows==count&&x.so_chunks==(os?0:chunks)&&x.os_chunks==(os?chunks:0)&&!x.subjects&&!x.objects,"exact no-stats plan count/chunks");
 }
}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
std::string preflight(const Store& db,const Scene& c,const std::string& text,const std::vector<Row>& rows){
 Bag bag(rows);auto q=parse(text);const auto p=db.explain(q);plan_check(p,c);
 auto emit=[&](const Store::Row& r){bag.emit(r);};
 bag.reset();const auto prof=db.profile(q,emit);bag.finish();plan_check(prof.plan,c);
 need(prof.actual_strategy==p.strategy&&prof.workers==1&&prof.output_rows==rows.size()&&prof.patterns.size()==p.patterns.size(),"exact untimed profile route/rows");
 std::ostringstream wire;
 wire<<static_cast<unsigned>(p.strategy)<<','<<p.workers<<','<<*p.first_pattern<<','<<p.estimated_join.has_value()<<','<<p.patterns.size()<<','<<p.operators.size();
 for(const auto& x:p.patterns)wire<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<','<<x.subjects.has_value()<<','<<x.objects.has_value();
 for(const auto& op:p.operators)wire<<';'<<op;
 wire<<' ';
 for(unsigned i=0;i<prof.patterns.size();++i){const auto& x=prof.patterns[i];
  auto zero=[](const auto& z){return z.opens==0&&z.rows==0&&z.chunks==0&&z.decoded_bytes==0&&z.disk_reads==0&&z.disk_hits==0;};
  need(zero(x.reduction)&&zero(x.merge)&&zero(x.parallel)&&!x.group_opens&&!x.group_rows,"exact natural inactive arrays");
  const auto& q=x.probe;need(q.opens==(i?c.open1:c.open0)&&q.rows==(i?c.rows1:c.rows0)&&q.chunks>0&&q.decoded_bytes>0&&!q.disk_reads&&!q.disk_hits,"exact ordinary-profile probe rows/opens and resident scope");
  if(i)wire<<';';wire<<q.opens<<','<<q.rows<<','<<q.chunks<<','<<q.decoded_bytes;
 }
 bag.reset();db.select(q,emit);bag.finish();return wire.str();
}
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
 auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
 need(d>0&&static_cast<std::uint64_t>(d)<CAP_NS,"strict bounded elapsed");return static_cast<std::uint64_t>(d);
}
void add(std::uint64_t& a,std::uint64_t b){need(b<CAP_NS&&a<CAP_NS-b,"bounded sum");a+=b;}
struct Gamma{
 std::vector<unsigned char> data;std::uint64_t bits=0;
 void bit(bool b){if(bits%8==0)data.push_back(0);if(b)data.back()|=static_cast<unsigned char>(1u<<(7-bits%8));++bits;}
 void put(std::uint64_t x){need(x>0,"positive gamma");unsigned w=std::bit_width(x);for(unsigned i=1;i<w;++i)bit(false);for(unsigned i=w;i>0;--i)bit(bool((x>>(i-1))&1));}
 std::string b64()const{
  constexpr std::string_view a="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  std::string out;out.reserve((data.size()+2)/3*4);
  for(std::size_t i=0;i<data.size();i+=3){unsigned x=data[i],y=i+1<data.size()?data[i+1]:0,z=i+2<data.size()?data[i+2]:0;out+=a[x>>2];out+=a[((x&3)<<4)|(y>>4)];out+=i+1<data.size()?a[((y&15)<<2)|(z>>6)]:'=';out+=i+2<data.size()?a[z&63]:'=';}
  return out;
 }
};
void histogram(unsigned id,const char* kind,std::vector<std::uint64_t>& values,std::uint64_t sum){
 std::sort(values.begin(),values.end());Gamma g;std::size_t distinct=0;std::uint64_t prev=0,check=0;
 for(std::size_t a=0;a<values.size();){std::size_t b=a+1;while(b<values.size()&&values[b]==values[a])++b;
  const auto count=b-a;need(values[a]>prev&&count>0&&values[a]<=CAP_NS/count,"bounded exact histogram");
  g.put(values[a]-prev);g.put(count);prev=values[a];add(check,values[a]*count);++distinct;a=b;
 }
 need(check==sum,"exact all-call histogram sum");auto data=g.b64();need(data.size()<=491520,"bounded histogram framing");
 std::cout<<"MONO_TIME "<<id<<' '<<kind<<' '<<values.size()<<' '<<distinct<<' '<<sum<<' '<<g.bits<<' '<<data<<'\n';
}
}
int main(int argc,char** argv){
 if(!barrier())return 2;
 try{
  need(argc==3,"fixed group/mode");
  std::string_view a=argv[1],mode=argv[2];need(a.size()==1&&a[0]>='0'&&a[0]<='6'&&(mode=="off"||mode=="range"||mode=="adaptive"),"exact finite argv");
  const unsigned g=a[0]-'0';const auto ids=group(g);
  std::vector<std::vector<Row>> oracles;std::vector<std::string> queries;
  const auto db=[&]{auto e=fixture(g);std::ostringstream data;
   for(auto t:e)data<<node(t[0])<<' '<<pred(t[1])<<' '<<node(t[2])<<" .\n";
   for(auto i:ids){oracles.push_back(expected(scenes[i],e));queries.push_back(query_text(scenes[i]));}
   std::istringstream in(data.str());auto st=Store::build(in);need(st.size()==e.size(),"exact stored synthetic fixture");return st;}();
  {
   struct Record{std::string work;std::vector<std::uint64_t> av,wv;std::uint64_t as=0,ws=0,direct=0;};
   std::vector<Record> records(ids.size());
   const auto whole_start=Clock::now();std::uint64_t direct_sum=0;
   // No receipt encoding or writes between class clocks. Preflight all
   // classes before timing and reserve fixed individual duration storage.
   for(std::size_t i=0;i<ids.size();++i){
    const auto& c=scenes[ids[i]];auto& r=records[i];
    r.work=preflight(db,c,queries[i],oracles[i]);r.av.reserve(c.n);r.wv.reserve(c.n);
   }
   for(std::size_t i=0;i<ids.size();++i){
    const auto& c=scenes[ids[i]];auto& r=records[i];Bag bag(oracles[i]);
    auto emit=[&](const Store::Row& row){bag.emit(row);};
    auto op=[&](std::uint64_t& api,std::uint64_t& wall){
     const auto w0=Clock::now();bag.reset();Clock::time_point a0,a1;
     {const auto q=parse(queries[i]);a0=Clock::now();db.select(q,emit);a1=Clock::now();}
     // Complete text-call wall includes parsed Query destruction and exact
     // callback verification; public SELECT API is the nested interval.
     bag.finish();const auto w1=Clock::now();api=ns(a0,a1);wall=ns(w0,w1);need(api<=wall,"exact nested invocation clocks");
    };
    std::uint64_t api=0,wall=0;for(unsigned w=0;w<32;++w)op(api,wall);
    const auto d0=Clock::now();
    for(unsigned n=0;n<c.n;++n){op(api,wall);r.av.push_back(api);r.wv.push_back(wall);add(r.as,api);add(r.ws,wall);}
    r.direct=ns(d0,Clock::now());need(r.as<=r.ws&&r.ws<=r.direct,"exact class direct enclosure");add(direct_sum,r.direct);
   }
   const auto whole=ns(whole_start,Clock::now());need(direct_sum<=whole,"exact whole encloses classes");
   std::cout<<"MONO_START "<<g<<' '<<mode<<' '<<db.size()<<'\n';
   for(std::size_t i=0;i<ids.size();++i){
    const auto id=ids[i];const auto& c=scenes[id];auto& r=records[i];
    std::cout<<"MONO_PREFLIGHT "<<id<<' '<<c.label<<' '<<c.rows<<' '<<bag_hash(oracles[i])<<' '<<r.work<<'\n';
    std::cout<<"MONO_CLASS "<<id<<' '<<c.n<<' '<<r.direct<<'\n';
    histogram(id,"API",r.av,r.as);histogram(id,"WALL",r.wv,r.ws);
   }
   std::cout<<"MONO_END LIVE_STORE "<<whole<<'\n';std::cout.flush();need(bool(std::cout),"exact flushed output");
  } // duration vectors released, Store and independent oracle remain live
  std::_Exit(0);
 }catch(const std::exception& e){std::cerr<<"MONO_ERROR "<<e.what()<<'\n';return 3;}
}
