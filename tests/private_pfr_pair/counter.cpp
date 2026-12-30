// Fixed no-hook public SELECT exact pair-fence workload. All fixtures and query work after G+EOF.
#include <triplebit.hpp>
#include <array>
#include <algorithm>
#include <bit>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>
namespace {
using triplebit::Store;using triplebit::Query;using Edge=std::array<std::string,3>;
using Rows=std::vector<std::vector<std::string>>;
using Clock=std::chrono::steady_clock;
constexpr char p[]="<urn:pfr:p>",q[]="<urn:pfr:q>",s[]="<urn:pfr:subject>",o[]="<urn:pfr:object>",yes[]="<urn:pfr:yes>";
constexpr unsigned batches=64;
constexpr std::array<unsigned,12> groups{1,1,2,2,3,3,4,4,1,2,3,4};
constexpr std::array<unsigned,12> repeats{6144,6144,6144,6144,6144,6144,6144,6144,12288,12288,12288,12288};
void need(bool x,const char* msg){if(!x)throw std::runtime_error(msg);}
std::string term(char role,unsigned i){return "<urn:pfr:"+std::string(1,role)+std::to_string(i)+">";}
std::string render(const std::vector<Edge>& e){std::string out;for(const auto& t:e)out+=t[0]+" "+t[1]+" "+t[2]+" .\n";return out;}
std::string where(const Edge& e){return "{ "+e[0]+" "+e[1]+" "+e[2]+" . }";}
Query parse(std::string text){std::istringstream in(std::move(text));return triplebit::parse_query(in);}
std::vector<Edge> hubs(bool os,bool found,bool early){
 std::vector<Edge> e;constexpr unsigned d=4096;
 if(early)e.push_back({s,q,o});
 const auto outgoing=[&](unsigned n){for(unsigned i=0;i<n;++i)e.push_back({s,p,term('o',i)});};
 const auto incoming=[&](unsigned n){for(unsigned i=0;i<n;++i)e.push_back({term('s',i),p,o});};
 if(os){incoming(d);outgoing(d+d/2);}else{outgoing(d);incoming(d+d/2);}
 if(found)e.push_back({s,p,o});if(!early)e.push_back({s,q,o});if(found)e.push_back({s,p,o});
 return e;
}
struct Fixture {std::vector<Edge> data;std::string query;Rows expected;unsigned graph_rows;};
Fixture fixture(unsigned scene){
 need(scene>=1&&scene<=12,"fixed fixture");
 if(scene<=8){
  const bool os=scene>4,found=((scene-1)%4)>=2,early=(scene%2)==0;
  auto e=hubs(os,found,early);std::set<Edge> exact(e.begin(),e.end());
  const Edge target{s,p,o};need(exact.contains(target)==found,"independent lexical exact hub oracle");
  const auto n=static_cast<unsigned>(exact.size());need(n==10241+unsigned(found),"fixed graph cardinality");
  return {std::move(e),std::string("SELECT (")+yes+" AS ?x) WHERE "+where(target),found?Rows{{yes}}:Rows{},n};
 }
 std::vector<Edge> e{{s,p,o},{s,p,term('o',0)},{term('s',0),p,o},{term('s',0),q,term('o',0)}};
 std::set<Edge> exact(e.begin(),e.end());need(exact.size()==4,"fixed tiny graph");
 if(scene==9||scene==10){
  const Edge t{s,scene==9?p:q,o};const bool found=scene==9;need(exact.contains(t)==found,"exact tiny pair");
  return {std::move(e),std::string("SELECT (")+yes+" AS ?x) WHERE "+where(t),found?Rows{{yes}}:Rows{},4};
 }
 Rows rows;
 if(scene==11){for(const auto& t:exact)if(t[0]==s&&t[1]==p)rows.push_back({t[2]});need(rows.size()==2,"exact tiny single-bound bag");return {std::move(e),"SELECT ?o WHERE "+where({s,p,"?o"}),std::move(rows),4};}
 for(const auto& t:exact)rows.emplace_back(t.begin(),t.end());need(rows.size()==4,"exact tiny full scan bag");
 return {std::move(e),"SELECT ?s ?p ?o WHERE { ?s ?p ?o . }",std::move(rows),4};
}
std::uint64_t elapsed(Clock::time_point st,Clock::time_point ed){auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(ed-st).count();need(n>0,"nonzero timing");return static_cast<std::uint64_t>(n);}
constexpr std::uint64_t max_ns=180000000000ULL;
constexpr std::size_t max_output=1048576;
struct Gamma {
 std::vector<std::uint8_t> bytes;std::size_t bits=0;
 void bit(bool b){need(bits<8*max_output,"bounded exact gamma histogram");if(bits%8==0)bytes.push_back(0);if(b)bytes.back()|=static_cast<std::uint8_t>(0x80U>>(bits%8));++bits;}
 void positive(std::uint64_t x){need(x>0&&x<max_ns,"bounded positive gamma");const auto w=std::bit_width(x);for(unsigned j=1;j<w;++j)bit(false);for(unsigned j=w;j>0;--j)bit((x>>(j-1))&1U);}
};
std::string b64(const std::vector<std::uint8_t>& bytes){
 constexpr char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 std::string result;result.reserve(4*((bytes.size()+2)/3));
 for(std::size_t i=0;i<bytes.size();i+=3){
  std::uint32_t v=std::uint32_t{bytes[i]}<<16;
  if(i+1<bytes.size())v|=std::uint32_t{bytes[i+1]}<<8;
  if(i+2<bytes.size())v|=std::uint32_t{bytes[i+2]};
  result.push_back(alphabet[(v>>18)&63]);result.push_back(alphabet[(v>>12)&63]);
  result.push_back(i+1<bytes.size()?alphabet[(v>>6)&63]:'=');
  result.push_back(i+2<bytes.size()?alphabet[v&63]:'=');
 }
 return result;
}
void histogram(std::ostringstream& receipt,unsigned scene,std::vector<std::uint64_t>& samples,std::uint64_t total){
 need(!samples.empty()&&total>0&&total<max_ns,"complete bounded exact latency vector");
 std::sort(samples.begin(),samples.end());Gamma g;std::uint64_t sum=0,previous=0;std::size_t distinct=0;
 for(std::size_t i=0;i<samples.size();){
  const auto ns=samples[i];std::size_t j=i+1;while(j<samples.size()&&samples[j]==ns)++j;
  need(ns>previous&&ns<max_ns&&sum<=total&&(j-i)<=(total-sum)/ns,"complete exact histogram arithmetic");
  sum+=ns*(j-i);g.positive(ns-previous);g.positive(j-i);previous=ns;i=j;++distinct;
 }
 need(sum==total,"lossless exact duration sum");
 receipt<<"HIST "<<scene<<' '<<samples.size()<<' '<<distinct<<' '<<g.bits<<' '<<sum<<'\n';
 receipt<<"FREQ "<<b64(g.bytes)<<'\n';
 const auto length=static_cast<std::streamoff>(receipt.tellp());
 need(length>=0&&length<static_cast<std::streamoff>(max_output-256),"bounded full receipt, never truncate");
}
int run(unsigned group){
 std::uint64_t all=0,group_ns=0;unsigned scenes=0;std::ostringstream receipt;receipt<<"GROUP "<<group<<'\n';
 for(unsigned scene=1;scene<=groups.size();++scene){
  if(groups[scene-1]!=group)continue;++scenes;
  const auto f=fixture(scene);std::istringstream data(render(f.data));const auto g=Store::build(data);need(g.size()==f.graph_rows,"exact graph size");
  const auto query=parse(f.query);const unsigned wanted=static_cast<unsigned>(f.expected.size());
  need(wanted<=4,"bounded exact bag");const unsigned expected_mask=(1U<<wanted)-1U;
  const auto row_check=[&](const Store::Row& row,unsigned& mask){
   for(unsigned i=0;i<wanted;++i)if(row.size()==f.expected[i].size()&&std::equal(row.begin(),row.end(),f.expected[i].begin())){
    const unsigned bit=1U<<i;need(!(mask&bit),"duplicate unexpected row");mask|=bit;return;
   }
   throw std::runtime_error("unexpected exact row");
  };
  unsigned mask=0;const auto profile=g.profile(query,[&](const Store::Row& row){row_check(row,mask);});
  need(mask==expected_mask&&profile.output_rows==wanted,"exact profiled SELECT bag");
  receipt<<"FIXTURE "<<scene<<' '<<g.size()<<' '<<wanted<<' '<<repeats[scene-1]<<' '<<profile.algebra.scans.chunks<<' '<<profile.algebra.scans.decoded_bytes<<' '<<profile.algebra.scans.rows<<'\n';
  const auto once=[&](unsigned& output){g.select(query,[&](const Store::Row& row){row_check(row,output);});};
  for(unsigned k=0;k<8;++k){mask=0;once(mask);need(mask==expected_mask,"exact warmup bag");}
  std::uint64_t total=0,validated=0;
  struct BatchReceipt{std::uint64_t rows=0,ns=0;};std::array<BatchReceipt,batches> buffered{};
  std::vector<std::uint64_t> samples;samples.reserve(batches*repeats[scene-1]);
  for(unsigned b=0;b<batches;++b){
   std::uint64_t ns=0,rows=0;
   for(unsigned j=0;j<repeats[scene-1];++j){
    mask=0;const auto st=Clock::now();once(mask);const auto ed=Clock::now();
    const auto duration=elapsed(st,ed);need(duration<max_ns&&ns<max_ns-duration,"bounded exact batch sum");ns+=duration;samples.push_back(duration);
    need(mask==expected_mask,"exact every SELECT bag");rows+=wanted;
   }
   need(total<max_ns-ns,"bounded exact class sum");total+=ns;validated+=repeats[scene-1];need(rows==repeats[scene-1]*wanted,"exact batch bag");buffered[b]={rows,ns};
  }
  need(validated==batches*repeats[scene-1]&&samples.size()==validated&&group_ns<max_ns-total,"every exact fixed query");all+=validated;group_ns+=total;
  for(unsigned b=0;b<batches;++b)receipt<<"BATCH "<<scene<<' '<<b<<' '<<repeats[scene-1]<<' '<<buffered[b].rows<<' '<<buffered[b].ns<<'\n';
  receipt<<"SCENE "<<scene<<' '<<validated<<' '<<validated*wanted<<' '<<total<<'\n';histogram(receipt,scene,samples,total);
 }
 need(group>=1&&group<=4&&scenes==3&&all==1572864,"exact fixed group inventory");
 receipt<<"PASS "<<group<<' '<<scenes<<' '<<all<<'\n';const auto full=receipt.str();need(full.size()+sizeof("B1_WORKLOAD_READY_V1\n")-1<=max_output,"complete raw bounded receipt");std::cout<<full;return 0;
}
bool prework_barrier() noexcept {
 constexpr char ready[]="B1_WORKLOAD_READY_V1\n";unsigned char grant=0,extra=0;ssize_t k;
 do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);if(k!=0)return false;
 do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
 do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);if(k!=1||grant!='G')return false;
 do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);return k==0;
}
}
int main(int argc,char** argv){
 if(!prework_barrier())return 2;
 try{
  need(argc==2&&argv!=nullptr&&argv[1]!=nullptr,"one fixed group selector");
  const std::string_view selector(argv[1]);unsigned group=0;
  if(selector=="--group=1")group=1;else if(selector=="--group=2")group=2;
  else if(selector=="--group=3")group=3;else if(selector=="--group=4")group=4;
  else throw std::runtime_error("unknown fixed group");
  return run(group);
 }catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 2;}
}
