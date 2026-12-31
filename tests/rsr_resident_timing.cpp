// RSR prospective matched compiler-only helper; no diagnostics, no filesystem.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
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
#if defined(TRIPLEBIT_EXPERIMENTAL_ROOT_SEED_REUSE) || defined(TRIPLEBIT_TEST_ROOT_SEED_REUSE)
#error timing helper must be identical and compiled separately without either flag
#endif
namespace {
using triplebit::Store; using triplebit::Query; using triplebit::QueryPlan;
using Strategy=QueryPlan::Strategy;using Clock=std::chrono::steady_clock;
using Rows=std::vector<std::vector<std::string>>;
constexpr std::uint64_t CAP_NS=175000000000ULL;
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

struct Case{const char* label;unsigned k,width,workers,route,seed,calls;bool dense,skew,target;};
constexpr unsigned absent=999;
constexpr std::array<Case,20> cases{{
 {"chain-2",2,1,2,6,absent,32768,false,false,false},
 {"chain-7",7,1,2,5,0,32768,false,false,true},
 {"chain-8",8,1,2,5,0,32768,false,false,true},
 {"chain-16",16,1,2,5,0,32768,false,false,true},
 {"chain-32",32,1,2,5,0,32768,false,false,true},
 {"chain-33",33,1,2,5,0,32768,false,false,true},
 {"skew",32,1,2,5,1,32768,false,true,true},
 {"indexed",8,1,2,4,1,32768,false,false,true},
 {"dense",8,2,2,5,0,2048,true,false,true},
 {"worker1",8,1,1,5,0,32768,false,false,false},
 {"old-pin",8,1,2,5,0,32768,false,false,true},
 {"new-pin",8,2,2,5,0,32768,false,false,true},
 {"distinct",8,1,2,5,0,16384,false,false,false},
 {"limit1",8,1,2,5,0,16384,false,false,false},
 {"offset1",8,1,2,5,0,16384,false,false,false},
 {"ask",8,1,2,5,0,16384,false,false,false},
 {"missing",8,1,2,0,absent,16384,false,false,false},
 {"zero-first",8,1,2,5,absent,16384,false,false,false},
 {"zero-last",8,1,2,5,absent,16384,false,false,false},
 {"disjoint",8,1,2,5,0,16384,false,false,false},
}};
std::vector<unsigned> group(unsigned g){
 switch(g){case 0:return {0,1};case 1:return {2,3};case 2:return {4,5};case 3:return {6,7};case 4:return {8,9};case 5:return {10,11};case 6:return {12,13,14,15};case 7:return {16,17,18,19};default:throw std::runtime_error("exact group");}
}
unsigned triple_count(unsigned id){
 const auto& c=cases[id];
 if(id==7)return 39;
 if(id==17||id==18)return 9;
 return c.k*(c.dense?c.width*c.width:c.width)+(c.skew?31:0);
}
std::string plan_wire(const QueryPlan& p){
 std::ostringstream o;o<<static_cast<unsigned>(p.strategy)<<','<<p.workers<<',';
 if(p.first_pattern)o<<*p.first_pattern;else o<<'-';
 o<<',';if(p.estimated_join)o<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else o<<'-';return o.str();
}
std::string expected_plan(unsigned id){
 const auto& c=cases[id];std::ostringstream o;o<<c.route<<','<<(id==16?0:1)<<',';
 if(c.seed==absent)o<<'-';else o<<c.seed;o<<",-";return o.str();
}
Rows capture(const Store& s,const Query& q,unsigned workers){
 Rows r;s.select_parallel(q,[&](const Store::Row& row){r.emplace_back(row.begin(),row.end());},workers);return r;
}
struct Prepared{
 Query q;Store store;Rows oracle;std::string plan;bool ask=false;
 Prepared(unsigned id,const Store* prior):store([&]{
  const auto& c=cases[id];Chain f(c.k,c.width,c.dense,c.skew);
  q=f.q;
  auto data=f.data;
  if(id==7){
   q=Query{};data.clear();
   for(unsigned i=0;i<8;++i){q.patterns.push_back({{true,"h"},{false,predicate(i)},{true,var(i+1)}});triple(data,vertex(0),predicate(i),vertex(i+1));}
   for(unsigned i=1;i<32;++i)triple(data,"<urn:upc:star-dead:"+std::to_string(i)+">",predicate(0),vertex(1));
   q.projection={"h"};
  }
  if(id==11){
   need(prior!=nullptr,"actual old pin");
   std::string ins="INSERT DATA { ";for(unsigned i=0;i<8;++i)triple(ins,vertex(i,1),predicate(i),vertex(i+1,1));ins+=" }";
   std::istringstream req(ins);return triplebit::experimental::MemorySession::stage(*prior,req,{}).store;
  }
  if(id==12)q.distinct=true;
  if(id==13)q.limit=1;
  if(id==14)q.offset=1;
  if(id==15)q.form=Query::Form::Ask;
  if(id==16)q.patterns[0].predicate={false,"<urn:upc:missing>"};
  if(id==17||id==18){
    triple(data,vertex(0),predicate(0),"<urn:upc:no-bucket>");
    q.patterns[id==17?0:7].predicate={false,"<urn:upc:no-bucket>"};
  }
  if(id==19){data.clear();triple(data,vertex(0),predicate(0),vertex(99));for(unsigned i=1;i<8;++i)triple(data,vertex(i),predicate(i),vertex(i+1));}
  std::istringstream in(data);return Store::build(in);
 }()){
  const auto& c=cases[id];need(store.size()==triple_count(id),"exact graph size");
  ask=id==15;
  Chain f(c.k,c.width,c.dense,c.skew);Rows expected=f.expected();
  if(id==7)expected=Rows{{vertex(0)}};
  if(id==14||id>=16)expected.clear();
  if(ask){need(store.ask(q)&&store.ask_parallel(q,c.workers),"exact ASK preflight");oracle=Rows{{"true"}};}
  else{
   oracle=capture(store,q,1);auto sorted=oracle;
   std::sort(sorted.begin(),sorted.end());std::sort(expected.begin(),expected.end());
   need(sorted==expected,"independent exact lexical bag");need(capture(store,q,c.workers)==oracle,"exact ordered natural preflight");
  }
  auto e=store.explain(q,c.workers);plan=plan_wire(e);need(plan==expected_plan(id),"exact natural plan");
  Rows got;
  const auto pr=store.profile(q,[&](const Store::Row& row){got.emplace_back(row.begin(),row.end());},c.workers);
  need(plan_wire(pr.plan)==plan&&pr.actual_strategy==e.strategy&&pr.workers==e.workers,"exact serial physical preflight");
  if(ask)need(got.empty()&&pr.output_rows==1,"exact ASK profile");
  else need(got==oracle&&pr.output_rows==oracle.size(),"exact ordered profile");
 }
 std::uint64_t bag_digest()const{auto r=oracle;std::sort(r.begin(),r.end());return digest(r);}
};
std::uint64_t ns(Clock::time_point a,Clock::time_point b){const auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(d>0&&static_cast<std::uint64_t>(d)<=CAP_NS,"positive bounded elapsed");return static_cast<std::uint64_t>(d);}
void add(std::uint64_t& a,std::uint64_t b){need(b<=CAP_NS&&a<=CAP_NS-b,"bounded entire sum");a+=b;}
void leb(std::vector<unsigned char>& v,std::uint64_t x){need(x>0&&x<=10000000000ULL,"lossless duration <=34 bits/5 bytes");while(x>=128){v.push_back(static_cast<unsigned char>((x&127)|128));x>>=7;}v.push_back(static_cast<unsigned char>(x));}
std::string b64(const std::vector<unsigned char>& v){constexpr auto a="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";std::string out;out.reserve((v.size()+2)/3*4);for(std::size_t i=0;i<v.size();i+=3){auto x=(std::uint32_t(v[i])<<16)|(i+1<v.size()?std::uint32_t(v[i+1])<<8:0)|(i+2<v.size()?v[i+2]:0);out+=a[(x>>18)&63];out+=a[(x>>12)&63];out+=i+1<v.size()?a[(x>>6)&63]:'=';out+=i+2<v.size()?a[x&63]:'=';}return out;}
}
int main(int argc,char** argv){
 if(!barrier())return 125;
 try{
  need(argc==3,"fixed group/mode");const std::string_view gg=argv[1],mode=argv[2];
  need(gg.size()==1&&gg[0]>='0'&&gg[0]<='7'&&(mode=="off"||mode=="on"),"fixed group/mode");
  const auto g=unsigned(gg[0]-'0');const auto ids=group(g);
  const auto whole_start=Clock::now();std::vector<std::unique_ptr<Prepared>> prep;prep.reserve(ids.size());
  for(auto id:ids)prep.push_back(std::make_unique<Prepared>(id,id==11?&prep.front()->store:nullptr));
  std::cout<<"RSR_TIMING_START "<<g<<' '<<mode<<'\n';
  std::uint64_t total_direct=0;
  for(std::size_t i=0;i<ids.size();++i){
   const auto id=ids[i];const auto& c=cases[id];const auto& pf=*prep[i];
   auto op=[&](std::uint64_t& api,std::uint64_t& wall){
    const auto w0=Clock::now();Clock::time_point a0,a1;
    {
     Rows r;a0=Clock::now();
     if(pf.ask){const auto b=pf.store.ask_parallel(pf.q,c.workers);a1=Clock::now();need(b,"exact ASK");}
     else{pf.store.select_parallel(pf.q,[&](const Store::Row& row){r.emplace_back(row.begin(),row.end());},c.workers);a1=Clock::now();need(r==pf.oracle,"full exact ordered lexical callback");}
    }
    api=ns(a0,a1);wall=ns(w0,Clock::now());need(api<=wall,"nested clock");
   };
   std::uint64_t api=0,wall=0;for(unsigned j=0;j<128;++j)op(api,wall);
   const unsigned n=c.calls;std::vector<std::uint64_t> aa(n),ww(n);
   std::uint64_t a=0,w=0;const auto d0=Clock::now();
   for(unsigned j=0;j<n;++j){op(api,wall);add(a,api);add(w,wall);aa[j]=api;ww[j]=wall;}
   const auto d=ns(d0,Clock::now());need(a<=w&&w<=d,"exact all-call/direct inclusion");add(total_direct,d);
   std::vector<unsigned char> raw_a,raw_w;raw_a.reserve(n*5);raw_w.reserve(n*5);
   for(unsigned j=0;j<n;++j){leb(raw_a,aa[j]);leb(raw_w,ww[j]);}
   std::cout<<"RSR_TIMING_CLASS "<<id<<' '<<n<<' '<<a<<' '<<w<<' '<<d<<' '<<triple_count(id)<<' '<<pf.oracle.size()<<' '<<pf.bag_digest()<<' '<<pf.plan<<' '<<b64(raw_a)<<' '<<b64(raw_w)<<'\n';
  }
  const auto whole=ns(whole_start,Clock::now());need(total_direct<=whole,"whole encloses direct classes");std::cout<<"RSR_TIMING_END LIVE_STORES "<<whole<<'\n';
  std::cout.flush();need(bool(std::cout),"exact flushed output");std::_Exit(0);
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
