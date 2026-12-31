// UPC prospective matched compiler-only helper; no diagnostics, no filesystem.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#include <unistd.h>
#if defined(TRIPLEBIT_EXPERIMENTAL_UNBOUND_PREDICATE_COUNTS) || defined(TRIPLEBIT_TEST_UNBOUND_PREDICATE_COUNTS)
#error timing helper must be identical and compiled separately without either flag
#endif
namespace {
using triplebit::Store; using triplebit::Query; using triplebit::QueryPlan;
using Strategy=QueryPlan::Strategy;using Clock=std::chrono::steady_clock;
using Rows=std::vector<std::vector<std::string>>;
constexpr std::uint64_t CAP_NS=175000000000ULL;
constexpr std::size_t SAMPLES=4096;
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
std::string vertex(std::size_t layer,std::size_t lane=0){
    return "<urn:upc:v:"+std::to_string(layer)+":"+std::to_string(lane)+">";
}
std::string predicate(std::size_t i){return "<urn:upc:p:"+std::to_string(i)+">";}
std::string var(std::size_t i){return "v"+std::to_string(i);}
void triple(std::string& data,const std::string& s,const std::string& p,const std::string& o){
    data+=s+" "+p+" "+o+" .\n";
}
struct Chain {
    std::size_t k,width;
    bool dense,skew;
    std::string data;
    Query q;
    explicit Chain(std::size_t n,std::size_t w=1,bool d=false,bool s=false):k(n),width(w),dense(d),skew(s){
        for(std::size_t i=0;i<k;++i){
            q.patterns.push_back({{true,var(i)},{false,predicate(i)},{true,var(i+1)}});
            for(std::size_t a=0;a<width;++a){
                if(dense)for(std::size_t b=0;b<width;++b)triple(data,vertex(i,a),predicate(i),vertex(i+1,b));
                else triple(data,vertex(i,a),predicate(i),vertex(i+1,a));
            }
        }
        if(skew)for(std::size_t i=1;i<32;++i)
            triple(data,"<urn:upc:dead-s:"+std::to_string(i)+">",predicate(0),"<urn:upc:dead-o:"+std::to_string(i)+">");
        // Full projection for the branching dense witness; endpoint order
        // and duplicate projection witness for long and skew cases.
        if(dense)for(std::size_t i=0;i<=k;++i)q.projection.push_back(var(i));
        else q.projection={var(k),var(0),var(0)};
    }
    Store build()const{std::istringstream in(data);return Store::build(in);}
    Rows expected()const{
        Rows r;
        if(!dense){
            for(std::size_t j=0;j<width;++j)r.push_back({vertex(k,j),vertex(0,j),vertex(0,j)});
            return r;
        }
        need(width==2&&k==8,"bounded dense fixture");
        for(std::size_t mask=0;mask<(std::size_t{1}<<(k+1));++mask){
            std::vector<std::string> row;
            for(std::size_t i=0;i<=k;++i)row.push_back(vertex(i,(mask>>(k-i))&1));
            r.push_back(std::move(row));
        }
        return r;
    }
};
std::uint64_t digest(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto put=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){for(const auto& col:row){for(unsigned char ch:col)put(ch);put(0);}put(255);}
    return h;
}

struct Case {const char* label;unsigned k,width;bool dense,skew,analyzed,target;unsigned calls;};
constexpr std::array<Case,10> cases{{
 {"chain2-control",2,1,false,false,false,false,524288},
 {"chain7-control",7,1,false,false,false,false,131072},
 {"chain8",8,1,false,false,false,true,131072},
 {"chain16",16,1,false,false,false,true,65536},
 {"chain32",32,1,false,false,false,true,32768},
 {"chain33-control",33,1,false,false,false,false,32768},
 {"chain8-width2",8,2,false,false,false,true,65536},
 {"chain8-dense2",8,2,true,false,false,true,4096},
 {"chain32-skew",32,1,false,true,false,true,32768},
 {"chain16-analyzed-resident",16,1,false,false,true,true,65536},
}};
std::vector<unsigned> group(unsigned g){
 switch(g){case 0:return {0,1,2};case 1:return {3,4,5};case 2:return {6,7,8};case 3:return {9};default:throw std::runtime_error("exact group");}
}
unsigned rows(const Case& c,unsigned i){return c.skew&&i==0?32:c.dense?c.width*c.width:c.width;}
unsigned triples(const Case& c){return c.k*(c.dense?c.width*c.width:c.width)+(c.skew?31:0);}
std::string plan_wire(const QueryPlan& p){
 std::ostringstream o;o<<static_cast<unsigned>(p.strategy)<<','<<p.workers<<',';if(p.first_pattern)o<<*p.first_pattern;else o<<'-';o<<',';
 if(p.estimated_join)o<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else o<<'-';
 o<<','<<p.patterns.size()<<','<<p.operators.size();
 auto endpoint=[&](const auto& e){if(e)o<<e->distinct<<':'<<e->peak;else o<<'-';};
 for(const auto& x:p.patterns){o<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';endpoint(x.subjects);o<<',';endpoint(x.objects);}
 need(p.operators.empty(),"exact ordinary BGP operators");
 return o.str();
}
std::string expected_plan(const Case& c){
 std::ostringstream o;o<<(c.k==2?6:5)<<",1,";
 if(c.k==2)o<<'-';else o<<(c.skew?1:0);
 o<<','<<(c.analyzed?"0:1:1":"-")<<','<<c.k<<",0";
 for(unsigned i=0;i<c.k;++i){const bool reverse=c.k==2&&i==0;o<<';'<<rows(c,i)<<','<<(reverse?0:1)<<','<<(reverse?1:0)<<','<<(c.analyzed?"1:1":"-")<<','<<(c.analyzed?"1:1":"-");}
 return o.str();
}
struct Prepared {
 Chain fixture;
 Store store;
 Rows oracle;
 std::string plan;
 Prepared(const Case& c):fixture(c.k,c.width,c.dense,c.skew),store([&]{
  if(!c.analyzed)return fixture.build();
  // Exact previous qualified donor constructor; in-memory stats, NOT persisted reload.
  std::istringstream in(fixture.data);return Store::build_analyzed(in,c.k);
 }()),oracle(fixture.expected()){
  need(store.size()==triples(c),"exact graph size");
  const auto e=store.explain(fixture.q,1);plan=plan_wire(e);need(plan==expected_plan(c),"exact natural plan");
  std::size_t n=0;auto emit=[&](const Store::Row& row){check(row,n);};
  const auto p=store.profile(fixture.q,emit,1);
  need(n==oracle.size()&&p.output_rows==oracle.size()&&p.actual_strategy==e.strategy&&p.workers==1&&plan_wire(p.plan)==plan,"exact public profile and rows");
  n=0;store.select_parallel(fixture.q,emit,1);need(n==oracle.size(),"exact actual unprofiled preflight");
 }
 void check(const Store::Row& row,std::size_t& n)const{
  need(n<oracle.size()&&row.size()==oracle[n].size(),"exact lexical width and count");
  for(std::size_t i=0;i<row.size();++i)need(row[i]==oracle[n][i],"exact lexical ordered callback");
  ++n;
 }
};
std::uint64_t ns(Clock::time_point a,Clock::time_point b){const auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(d>0&&static_cast<std::uint64_t>(d)<CAP_NS,"positive elapsed");return static_cast<std::uint64_t>(d);}
void add(std::uint64_t& a,std::uint64_t b){need(b<CAP_NS&&a<CAP_NS-b,"bounded entire sum");a+=b;}
void push32(std::vector<unsigned char>& v,std::uint64_t x){need(x>0&&x<=std::numeric_limits<std::uint32_t>::max(),"lossless fixed duration");for(unsigned i=0;i<4;++i)v.push_back(static_cast<unsigned char>((x>>(8*i))&255));}
std::string b64(const std::vector<unsigned char>& v){constexpr auto a="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";std::string out;out.reserve((v.size()+2)/3*4);for(std::size_t i=0;i<v.size();i+=3){auto x=(std::uint32_t(v[i])<<16)|(i+1<v.size()?std::uint32_t(v[i+1])<<8:0)|(i+2<v.size()?v[i+2]:0);out+=a[(x>>18)&63];out+=a[(x>>12)&63];out+=i+1<v.size()?a[(x>>6)&63]:'=';out+=i+2<v.size()?a[x&63]:'=';}return out;}
}
int main(int argc,char** argv){
 if(!barrier())return 125;
 try{
  need(argc==3,"fixed group/mode");const std::string_view gg=argv[1],mode=argv[2];
  need(gg.size()==1&&gg[0]>='0'&&gg[0]<='3'&&(mode=="off"||mode=="on"),"fixed group/mode");
  const auto g=unsigned(gg[0]-'0');const auto ids=group(g);
  const auto whole_start=Clock::now();std::vector<std::unique_ptr<Prepared>> prep;prep.reserve(ids.size());
  for(auto id:ids)prep.push_back(std::make_unique<Prepared>(cases[id]));
  std::cout<<"UPC_TIMING_START "<<g<<' '<<mode<<'\n';
  std::uint64_t total_direct=0;
  for(std::size_t i=0;i<ids.size();++i){
   const auto id=ids[i];const auto& c=cases[id];const auto& pf=*prep[i];
   auto op=[&](std::uint64_t& api,std::uint64_t& wall){const auto w0=Clock::now();std::size_t n=0;const auto a0=Clock::now();pf.store.select_parallel(pf.fixture.q,[&](const Store::Row& row){pf.check(row,n);},1);const auto a1=Clock::now();need(n==pf.oracle.size(),"exact full callback count");api=ns(a0,a1);wall=ns(w0,Clock::now());need(api<=wall,"nested clock");};
   std::uint64_t api=0,wall=0;for(unsigned j=0;j<128;++j)op(api,wall);
   const unsigned n=c.calls;need(n%SAMPLES==0,"fixed evenly spaced sample");const unsigned stride=n/SAMPLES;
   std::vector<unsigned char> raw;raw.reserve(SAMPLES*8);std::uint64_t a=0,w=0;const auto d0=Clock::now();
   for(unsigned j=0;j<n;++j){op(api,wall);add(a,api);add(w,wall);if(j%stride==stride/2){push32(raw,api);push32(raw,wall);}}
   const auto d=ns(d0,Clock::now());need(raw.size()==SAMPLES*8&&a<=w&&w<=d,"exact all-call/direct inclusion");add(total_direct,d);
   std::cout<<"UPC_TIMING_CLASS "<<id<<' '<<n<<' '<<SAMPLES<<' '<<a<<' '<<w<<' '<<d<<' '<<triples(c)<<' '<<pf.oracle.size()<<' '<<digest(pf.oracle)<<' '<<pf.plan<<' '<<b64(raw)<<'\n';
  }
  const auto whole=ns(whole_start,Clock::now());need(total_direct<=whole,"whole encloses direct classes");std::cout<<"UPC_TIMING_END LIVE_STORES "<<whole<<'\n';
  std::cout.flush();need(bool(std::cout),"exact flushed output");std::_Exit(0);
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
