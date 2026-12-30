// Fixed no-hook public Store::select COUNT comparison; fixture/profile outside timer.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <unistd.h>
namespace {
using triplebit::Store;using triplebit::Query;
using Pair=std::array<std::string,2>;
using Canon=std::array<std::vector<Pair>,3>;
using Clock=std::chrono::steady_clock;
constexpr std::array<const char*,3> predicates{"<urn:bfc:l>","<urn:bfc:c>","<urn:bfc:r>"};
// Fixed 2.5x coverage only for prior duration-short classes1–3 and6.
constexpr std::array<unsigned,9> batch_counts{160,160,160,64,64,160,64,64,64};
constexpr std::array<unsigned,9> repeats{64,256,256,1024,16,64,64,64,128};
void need(bool x,const char* e){if(!x)throw std::runtime_error(e);}
std::string term(char c,unsigned n){char v[32];std::snprintf(v,sizeof v,"<urn:bfc:%c%05u>",c,n);return v;}
std::uint64_t oracle(const Canon& input){
 std::array<std::set<Pair>,3> sets;
 for(unsigned i=0;i<3;++i)sets[i].insert(input[i].begin(),input[i].end());
 std::multimap<std::string,std::string> left,right;
 for(const auto& t:sets[0])left.emplace(t[1],t[0]);
 for(const auto& t:sets[2])right.emplace(t[0],t[1]);
 std::uint64_t n=0;
 for(const auto& t:sets[1]){auto a=left.equal_range(t[0]),b=right.equal_range(t[1]);
  for(auto l=a.first;l!=a.second;++l)for(auto r=b.first;r!=b.second;++r)++n;}
 return n;
}
Canon fixture(unsigned scene){
 Canon f;
 if(scene==2||scene==3||scene==4||scene==5){
  bool right=scene==3;bool no=scene==4;bool saturated=scene==5;
  for(unsigned y=0;y<64;++y)for(unsigned z=0;z<64;++z)f[1].push_back({term('y',y),term('z',z)});
  if(saturated){
   for(unsigned y=0;y<64;++y)f[0].push_back({term('a',y),term('y',y)});
   for(unsigned z=0;z<64;++z)f[2].push_back({term('z',z),term('b',0)});
  }else if(right){
   for(unsigned j=0;j<4;++j)f[2].push_back({term('z',3),term('b',j)});
   for(unsigned y=0;y<64;++y)for(unsigned j=0;j<4;++j)f[0].push_back({term('a',j),term('y',y)});
  }else{
   for(unsigned j=0;j<4;++j)f[0].push_back({term('a',j),no?term('x',3):term('y',3)});
   for(unsigned z=0;z<64;++z)for(unsigned j=0;j<4;++j)f[2].push_back({term('z',z),term('b',j)});
  }
  return f;
 }
 const unsigned c=scene==9?64:512,deg=scene==9?2:4;
 // Build centers first, in both lexical and first-occurrence order, so
 // the actual sorted central prefix is reproducible.
 for(unsigned i=0;i<c;++i)f[1].push_back({term('y',i),term('z',i)});
 for(unsigned i=0;i<c;++i){
  bool live=scene==1||scene==9||(scene==6&&i<32)||(scene==7&&i>=c-32);
  for(unsigned j=0;j<deg;++j){
   f[0].push_back({term('a',j),term(live?'y':'x',i)});
   f[2].push_back({term('z',i),term('b',j)});
  }
 }
 return f;
}
bool has(const triplebit::QueryPlan& p,const std::string& x){return std::find(p.operators.begin(),p.operators.end(),x)!=p.operators.end();}
std::string expected_integer(std::uint64_t n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
std::uint64_t elapsed(Clock::time_point s,Clock::time_point e){auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(e-s).count();need(n>0,"nonzero timing");return static_cast<std::uint64_t>(n);}
int run(){
 std::uint64_t all=0;
 for(unsigned scene=1;scene<=9;++scene){
  auto f=fixture(scene);const auto count=oracle(f);std::ostringstream rdf;
  // Central first intentionally fixes input order independently of outer supports.
  for(unsigned i:{1U,0U,2U})for(const auto& t:f[i])rdf<<t[0]<<" "<<predicates[i]<<" "<<t[1]<<" .\n";
  std::istringstream input(rdf.str());auto graph=Store::build(input);
  std::size_t rows=0;for(const auto& v:f)rows+=v.size();need(graph.size()==rows,"exact RDF fixture");
  // Include opposite physical orientation in sparse right and duplicate order
  // tests in focused correctness; timing query is fixed plain parser COUNT.
  const std::string query="SELECT (COUNT(*) AS ?n) { ?a <urn:bfc:l> ?y . ?y <urn:bfc:c> ?z . ?z <urn:bfc:r> ?b }";
  std::istringstream qi(query);const auto q=triplebit::parse_query(qi);
  const std::string wanted=expected_integer(count);
  // Public existing profile, no diagnostic overlay: exact pre-timing observed
  // path marker and one row; all measured queries use plain select only.
  unsigned profile_rows=0;
  auto prof=graph.profile(q,[&](const Store::Row& r){need(r.size()==1&&r[0]==wanted,"profile exact typed count");++profile_rows;});
  need(profile_rows==1,"profile single output");
  const bool dense=has(prof.plan,"factorized-bridge-count"),sparse=has(prof.plan,"factorized-bridge-count-sparse");
  need(!(dense&&sparse),"mutually exclusive path");
  std::cout<<"FIXTURE "<<scene<<" "<<rows<<" "<<count<<" "<<(dense?"dense":sparse?"sparse":"ordinary")<<" "<<repeats[scene-1]<<" "<<batch_counts[scene-1]<<"\n";
  const auto one=[&](std::string& out,unsigned& emitted){graph.select(q,[&](const Store::Row& r){need(r.size()==1,"single column");out.assign(r[0]);++emitted;});};
  for(unsigned w=0;w<4;++w){std::string out;unsigned emitted=0;one(out,emitted);need(emitted==1&&out==wanted,"warm exact count");}
  std::uint64_t total=0,queries=0;
  for(unsigned b=0;b<batch_counts[scene-1];++b){
   std::uint64_t ns=0;
   for(unsigned j=0;j<repeats[scene-1];++j){
    std::string result;unsigned emitted=0;
    auto st=Clock::now();one(result,emitted);auto ed=Clock::now();
    ns+=elapsed(st,ed);need(emitted==1&&result==wanted,"timed exact typed count");
   }
   total+=ns;queries+=repeats[scene-1];
   std::cout<<"BATCH "<<scene<<" "<<b<<" "<<repeats[scene-1]<<" "<<count<<" "<<ns<<"\n";
  }
  need(queries==batch_counts[scene-1]*repeats[scene-1],"every scene query exact");all+=queries;
  std::cout<<"SCENE "<<scene<<" "<<queries<<" "<<count<<" "<<total<<"\n";
 }
 need(all==185344,"fixed total query count");std::cout<<"PASS "<<all<<"\n";return 0;
}
// Actual existing harmless prework protocol; no fixture/product work before G+EOF.
bool prework_barrier() noexcept {
 constexpr char ready[]="B1_WORKLOAD_READY_V1\n";unsigned char grant=0,extra=0;ssize_t k;
 do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);if(k!=0)return false;
 do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
 do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);if(k!=1||grant!='G')return false;
 do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);return k==0;
}
}
int main(){if(!prework_barrier())return 2;try{return run();}catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 2;}}
