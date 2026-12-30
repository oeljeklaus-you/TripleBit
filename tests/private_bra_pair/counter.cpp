// Fixed no-hook public property path SELECT and ASK; no product timing hook.
#include <triplebit.hpp>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <deque>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>
namespace {
using triplebit::Store;using triplebit::Query;using Edge=std::array<std::string,3>;
using Clock=std::chrono::steady_clock;
constexpr char predicate[]="<urn:bra:p>",other[]="<urn:bra:q>",yes[]="<urn:bra:yes>";
constexpr unsigned batches=64;
constexpr std::array<unsigned,13> repeats{1024,1024,2048,2048,128,128,128,128,2048,2048,2048,128,2048};
constexpr std::array<unsigned,13> rows_expected{259,515,258,257,546,547,267,267,2,2,259,1028,257};
constexpr std::array<bool,13> answers{true,false,true,false,false,true,true,true,true,true,true,false,false};
void need(bool x,const char* e){if(!x)throw std::runtime_error(e);}
std::string term(unsigned n){char v[32];std::snprintf(v,sizeof v,"<urn:bra:n%05u>",n);return v;}
void add(std::vector<Edge>& e,unsigned a,unsigned b){e.push_back({term(a),predicate,term(b)});}
struct Fixture{std::vector<Edge> e;std::string start=term(0),end=term(10000);bool ask=false;};
Fixture fixture(unsigned scene){
 Fixture f;
 if(scene==9||scene==10){add(f.e,0,1);add(f.e,1,scene==9?10000:0);if(scene==10)f.end=f.start;return f;}
 if(scene==11){for(unsigned x=1;x<=256;++x)add(f.e,8000,x+2000);add(f.e,0,1);add(f.e,1,10000);f.e.push_back({f.end,other,term(99999)});return f;}
 const unsigned degree=scene==12?1024:(scene==2||scene==5||scene==6)?512:256;
 for(unsigned x=1;x<=degree;++x)add(f.e,0,x);
 f.e.push_back({f.end,other,term(99999)});
 switch(scene){
 case 1:case 7:case 8:
  add(f.e,1,9000);add(f.e,9000,10000);
  if(scene==7)for(unsigned i=0;i<8;++i)f.e.push_back({f.start,"<urn:bra:extra"+std::to_string(i)+">",term(7000)});
  if(scene==8)for(unsigned i=0;i<8;++i)f.e.push_back({term(7000),"<urn:bra:extra"+std::to_string(i)+">",f.end});
  break;
 case 2:add(f.e,9000,10000);add(f.e,8999,9000);break;
 case 3:add(f.e,0,10000);break;
 case 4:break;
 case 5:case 6:
  add(f.e,9000,10000);for(unsigned x=6000;x<6032;++x)add(f.e,x,9000);
  if(scene==6){add(f.e,512,9000);f.ask=true;}break;
 case 12:for(unsigned x=6000;x<6003;++x)add(f.e,x,10000);break;
 case 13:f.end="<urn:bra:unknown>";break;
 default:throw std::runtime_error("unknown fixture scene");
 }
 return f;
}
bool oracle(const Fixture& f,bool star){
 if(star&&f.start==f.end)return true;
 std::multimap<std::string,std::string> edges;
 for(const auto& e:f.e)if(e[1]==predicate)edges.emplace(e[0],e[2]);
 std::set<std::string> seen{f.start};std::deque<std::string> pending{f.start};
 while(!pending.empty()){
  const auto x=pending.front();pending.pop_front();const auto [begin,end]=edges.equal_range(x);
  for(auto a=begin;a!=end;++a){if(a->second==f.end)return true;if(seen.insert(a->second).second)pending.push_back(a->second);}
 }
 return false;
}
std::uint64_t elapsed(Clock::time_point st,Clock::time_point ed){auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(ed-st).count();need(n>0,"nonzero timing");return static_cast<std::uint64_t>(n);}
// Exact fixed partition, no arbitrary ranges or runtime tuning. Selector
// is read only after the process has consumed G and verified writer EOF.
constexpr std::array<unsigned,13> groups{1,2,3,4,1,1,3,4,2,2,2,1,2};
int run(unsigned group){
 std::uint64_t all=0;unsigned scenes=0;
 std::cout<<"GROUP "<<group<<'\n';
 for(unsigned scene=1;scene<=repeats.size();++scene){
  if(groups[scene-1]!=group)continue;
  ++scenes;
  const auto f=fixture(scene);
  const bool wanted=answers[scene-1];
  need(oracle(f,true)==wanted&&oracle(f,false)==wanted,"independent exact lexical path truth");
  std::ostringstream rdf;for(const auto& e:f.e)rdf<<e[0]<<' '<<e[1]<<' '<<e[2]<<" .\n";
  std::istringstream data(rdf.str());auto graph=Store::build(data);
  need(graph.size()==rows_expected[scene-1]&&graph.size()==f.e.size(),"exact fixture RDF rows");
  const auto query=[&](const char rep){std::istringstream in((f.ask?std::string("ASK WHERE "):"SELECT ("+std::string(yes)+" AS ?x) WHERE ")+"{ "+f.start+" "+predicate+rep+" "+f.end+" . }");return triplebit::parse_query(in);};
  const std::array<Query,2> queries{query('*'),query('+')};
  std::array<std::uint64_t,2> pr{},po{};
  for(unsigned k=0;k<2;++k){
   unsigned count=0;auto profile=graph.profile(queries[k],[&](const Store::Row& row){need(!f.ask&&row.size()==1&&row[0]==yes,"exact profiled SELECT IRI");++count;});
   need(count==(f.ask?0U:unsigned(wanted))&&profile.output_rows==unsigned(wanted),"exact profile result");
   pr[k]=profile.algebra.scans.rows;po[k]=profile.algebra.scans.opens;
  }
  std::cout<<"FIXTURE "<<scene<<' '<<graph.size()<<' '<<unsigned(wanted)<<' '<<(f.ask?"ask":"select")<<' '<<repeats[scene-1]<<' '<<pr[0]<<' '<<po[0]<<' '<<pr[1]<<' '<<po[1]<<'\n';
  const auto one=[&](unsigned k,unsigned& count,std::string& value){
   if(f.ask){count=unsigned(graph.ask(queries[k]));return;}
   graph.select(queries[k],[&](const Store::Row& row){need(row.size()==1,"single SELECT column");value.assign(row[0]);++count;});
  };
  const auto verify=[&](unsigned count,const std::string& value){need(count==unsigned(wanted)&&(f.ask?value.empty():wanted?value==yes:value.empty()),"exact per-call truth/IRI bag");};
  for(unsigned k=0;k<8;++k){unsigned count=0;std::string out;one(k%2,count,out);verify(count,out);}
  std::uint64_t total=0,validated=0;
  for(unsigned b=0;b<batches;++b){
   std::uint64_t ns=0,positives=0;
   for(unsigned j=0;j<repeats[scene-1];++j){
    unsigned count=0;std::string out;const auto st=Clock::now();one((b+j)%2,count,out);const auto ed=Clock::now();
    ns+=elapsed(st,ed);verify(count,out);positives+=count;
   }
   total+=ns;validated+=repeats[scene-1];need(positives==repeats[scene-1]*unsigned(wanted),"exact batch positives");
   std::cout<<"BATCH "<<scene<<' '<<b<<' '<<repeats[scene-1]<<' '<<positives<<' '<<ns<<'\n';
  }
  need(validated==batches*repeats[scene-1],"every exact path call");all+=validated;
  std::cout<<"SCENE "<<scene<<' '<<validated<<' '<<validated*unsigned(wanted)<<' '<<total<<'\n';
 }
 constexpr std::array<unsigned,4> expected_scenes{4,5,2,2};
 constexpr std::array<unsigned,4> expected_calls{90112,589824,139264,139264};
 need(group>=1&&group<=4&&scenes==expected_scenes[group-1]&&all==expected_calls[group-1],"exact fixed group inventory");
 std::cout<<"PASS "<<group<<' '<<scenes<<' '<<all<<'\n';return 0;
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
