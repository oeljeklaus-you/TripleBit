// Fixed direct resident Cursor benchmark; no product instrumentation.
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <unistd.h>
namespace {
using triplebit::detail::Graph;
using triplebit::detail::Triple;
using Clock=std::chrono::steady_clock;
using Lex=std::array<std::string,3>;
constexpr unsigned keys=8192, repeats=4096, batches=16, batch_size=32, stratum=256;
static_assert(repeats/stratum*batches==256);
void need(bool x,const char* e){if(!x)throw std::runtime_error(e);}
std::string s(unsigned n){return "<urn:rasp:s"+std::to_string(n)+">";}
std::string o(unsigned n){return "<urn:rasp:o"+std::to_string(n)+">";}
std::string p(unsigned n){return "<urn:rasp:p"+std::to_string(n)+">";}
std::vector<Lex> fixture(){
 std::vector<Lex> rows;
 auto add=[&](unsigned a,unsigned b,unsigned c){rows.push_back({s(a),p(b),o(c)});};
 for(unsigned x=0;x<keys;++x){rows.push_back({"<urn:rasp:seed>",p(0),s(x)});rows.push_back({"<urn:rasp:seed>",p(0),o(x)});}
 for(unsigned x=0;x<4099;++x){add(x,1,x);add(x/8,2,x);add(x,3,x/8);}
 for(unsigned x=0;x<3073;++x){unsigned k=x<1024?x:x<2048?x+1000:x+2000;add(k,4,k);}
 for(unsigned x=0;x<1025;++x)add(28,5,x);
 for(unsigned x=0;x<4099;++x){
  unsigned k=x<3500?x:x+3500; add(k,6,k);
  unsigned q=(x*x)/4099; add(q,7,x); // skew and duplicates in ordered keys
  unsigned a=2*(x/2)+(x%2?4090:0); add(a,8,x); // clustered support, ordered when built
 }
 return rows;
}
struct Probe { Triple query;std::vector<Triple> expected; };
std::vector<Triple> answer(const Graph& graph,const Triple& q){
 Graph::Cursor c; c.reset(graph,q,false,nullptr);std::vector<Triple> out;Triple t;
 while(c.next(t))out.push_back(t);
 std::sort(out.begin(),out.end());return out;
}
std::uint64_t elapsed(Clock::time_point a,Clock::time_point b){auto x=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(x>0,"measured nonzero");return static_cast<std::uint64_t>(x);}
int run(){
 auto input=fixture();std::ostringstream buf;for(const auto& t:input)buf<<t[0]<<" "<<t[1]<<" "<<t[2]<<" .\n";
 std::istringstream in(buf.str());auto graph=Graph::build(in);need(!graph.on_disk(),"resident only");
 std::vector<Triple> rows;for(const auto& t:input){Triple v{graph.lookup(t[0]),graph.lookup(t[1]),graph.lookup(t[2])};need(v[0]&&v[1]&&v[2],"known IDs");rows.push_back(v);}
 std::sort(rows.begin(),rows.end());rows.erase(std::unique(rows.begin(),rows.end()),rows.end());need(rows.size()==graph.size(),"exact graph cardinality");
 std::cout<<"FIXTURE "<<rows.size()<<" "<<repeats<<" "<<batches<<" "<<batch_size<<" "<<stratum<<"\n";
 for(unsigned scene=1;scene<=8;++scene) for(unsigned direction=0;direction<2;++direction){
  std::vector<Probe> probes;probes.reserve(batches*batch_size);
  const auto id=graph.lookup(p(scene));need(id!=0,"predicate known");
  for(unsigned k=0;k<batches*batch_size;++k){
   // Includes restart boundaries, known-but-absent endpoints, and partial tail.
   unsigned x=k<16?std::array<unsigned,16>{0,1,7,8,9,28,1023,1024,2047,2048,3072,4095,4098,4099,8190,8191}[k]:(k*37U+11U)%keys;
   Triple q{direction?0:graph.lookup(s(x)),id,direction?graph.lookup(o(x)):0};
   need(q[0]||q[2],"known endpoint");Probe a{q,{}};
   for(const auto& t:rows)if(t[1]==q[1]&&(!q[0]||q[0]==t[0])&&(!q[2]||q[2]==t[2]))a.expected.push_back(t);
   need(answer(graph,q)==a.expected,"warm exact oracle");probes.push_back(std::move(a));
  }
  std::uint64_t count=0,returned=0,ns=0;unsigned samples=0;
  for(unsigned r=0;r<repeats;++r)for(unsigned b=0;b<batches;++b){
   // Measure only the external cursor response and returned-vector construction;
   // independent bag comparison stays outside the elapsed intervals.
   std::uint64_t batch_ns=0,batch_rows=0;
   for(unsigned j=0;j<batch_size;++j){const auto& a=probes[b*batch_size+j];
    const auto st=Clock::now();auto result=answer(graph,a.query);const auto ed=Clock::now();
    batch_ns+=elapsed(st,ed);need(result==a.expected,"timed exact oracle");batch_rows+=result.size();
   }
   ns+=batch_ns;returned+=batch_rows;count+=batch_size;
   // Predeclared stratified deterministic sample: one actual 32-query
   // batch per b and each stratum, no results- or duration-based selection.
   if(r%stratum==(37*b+17*scene+11*direction)%stratum) {
    ++samples;
    std::cout<<"SAMPLE "<<scene<<" "<<direction<<" "<<r<<" "<<b<<" "<<batch_size<<" "<<batch_rows<<" "<<batch_ns<<"\n";
   }
  }
  need(count==repeats*batches*batch_size&&samples==256,"exact all queries and fixed sample inventory");std::cout<<"SCENE "<<scene<<" "<<direction<<" "<<count<<" "<<returned<<" "<<ns<<" "<<samples<<"\n";
 }
 std::cout<<"PASS 33554432\n";return 0;
}
// Source-pinned guard must authorize G then EOF before any graph, fixture or work.
bool prework_barrier() noexcept {
 constexpr char ready[]="B1_WORKLOAD_READY_V1\n";unsigned char grant=0,extra=0;ssize_t k;
 do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);if(k!=0)return false;
 do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
 do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);if(k!=1||grant!='G')return false;
 do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);return k==0;
}
}
int main(){if(!prework_barrier())return 2;try{return run();}catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 2;}}
