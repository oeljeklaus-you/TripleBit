// Exact lexical reachability oracle, independent from engine IDs, postings and DFS.
// Correctness-only native fixture; no timing.
#include <triplebit.hpp>
#include "query/algebra.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <deque>
#include <filesystem>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace {
using triplebit::Query;using triplebit::Store;
using Edge=std::array<std::string,3>;using Edges=std::vector<Edge>;
using Rows=std::vector<std::vector<std::string>>;
const std::string p="<urn:bra:p>",q="<urn:bra:q>",yes="<urn:bra:yes>";
std::string term(unsigned n){return "<urn:bra:n"+std::to_string(n)+">";}
const std::string s=term(0),t=term(10000);
void need(bool x,const char* e){if(!x)throw std::runtime_error(e);}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
std::string render(const Edges& edges){std::string out;for(const auto&e:edges)out+=e[0]+" "+e[1]+" "+e[2]+" .\n";return out;}
Store build(const Edges& edges){std::istringstream in(render(edges));return Store::build(in);}
void add(Edges& e,unsigned a,unsigned b){e.push_back({term(a),p,term(b)});}
bool reaches(const Edges& edges,const std::string& from,const std::string& to,bool star,bool inverse=false){
 if(star&&from==to)return true;
 // Lexical multimap from raw fixtures: independent of engine IDs, compressed
 // ordering, degree metadata, cursor machinery and bounded reverse trial.
 // Duplicate input rows need not be removed: seen suppresses revisits.
 std::multimap<std::string,std::string> adjacency;
 for(const auto& e:edges)if(e[1]==p)adjacency.emplace(e[inverse?2:0],e[inverse?0:2]);
 std::set<std::string> seen{from};std::deque<std::string> pending{from};
 while(!pending.empty()){
  const auto here=pending.front();pending.pop_front();
  const auto [begin,end]=adjacency.equal_range(here);
  for(auto edge=begin;edge!=end;++edge){
   const auto& there=edge->second;if(there==to)return true;
   if(seen.insert(there).second)pending.push_back(there);
  }
 }
 return false;
}
std::string body(const std::string& a,const std::string& path,const std::string& b){return "{ "+a+" "+path+" "+b+" . }";}
std::string selected(const std::string& w){return "SELECT ("+yes+" AS ?x) WHERE "+w;}
Rows selected_rows(bool exists){return exists?Rows{{yes}}:Rows{};}
Rows integer(unsigned n){return {{"\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>"}};}
enum class Witness{None,TinyReverse,ZeroReverse,CapFallback,NormalWide};
struct Work{std::uint64_t rows,opens;};
template<class G>Work check(const G& graph,const std::string& where,bool exists,Witness witness=Witness::None,bool assert_path_rows=true){
 need(graph.ask(parse("ASK WHERE "+where))==exists,"exact public ASK");
 Rows observed;const auto profile=graph.profile(parse(selected(where)),[&](const Store::Row& row){observed.emplace_back(row.begin(),row.end());});
 need(observed==selected_rows(exists)&&profile.output_rows==unsigned(exists)&&(!assert_path_rows||profile.algebra.path_rows==unsigned(exists)),"exact SELECT bag and path rows");
 const auto& scan=profile.algebra.scans;
#ifdef TRIPLEBIT_PRIVATE_BOUNDED_REVERSE_PATH
 if(witness==Witness::TinyReverse)need(scan.rows<=16&&scan.opens<=8,"real reverse witness");
 if(witness==Witness::ZeroReverse)need(scan.rows==0&&scan.opens==0,"exact no-incoming metadata witness");
 if(witness==Witness::CapFallback)need(scan.rows>=256&&scan.opens>=2,"complete fallback after cap");
 if(witness==Witness::NormalWide)need(scan.rows>=256,"scoped ordinary wide fallback");
#else
 if(witness!=Witness::None)need(scan.rows>=256,"ordinary forward wide-scan control");
#endif
 return {scan.rows,scan.opens};
}
Edges wide(){
 Edges e;for(unsigned x=1;x<=512;++x){add(e,0,x);for(unsigned j=0;j<4;++j)add(e,x,1000+x*4+j);}
 e.push_back({t,q,term(99999)});return e;
}
int run(){
 unsigned checks=0;const auto both=[&](const Edges& e,Witness w){
  auto g=build(e);for(bool star:{false,true}){
   const auto exists=reaches(e,s,t,star);const auto path=p+(star?"*":"+");
   auto work=check(g,body(s,path,t),exists,w);++checks;
   if(w!=Witness::None)std::cout<<"BRA_WORK "<<checks<<' '<<work.rows<<' '<<work.opens<<'\n';
  }
 };
 auto disconnected=wide();add(disconnected,9000,10000);add(disconnected,8999,9000);
 both(disconnected,Witness::TinyReverse);
 auto connected=wide();add(connected,1,9000);add(connected,9000,10000);add(connected,1,9000);
 add(connected,9000,1); // cycle, duplicate triple and distinct routes below
 add(connected,2,9000);
 both(connected,Witness::TinyReverse);
 auto direct=wide();add(direct,0,10000);both(direct,Witness::TinyReverse);
 both(wide(),Witness::ZeroReverse);
 auto explosion=wide();add(explosion,9000,10000);
 for(unsigned x=6000;x<6032;++x)add(explosion,x,9000);
 both(explosion,Witness::CapFallback);
 auto early=explosion;add(early,512,9000);both(early,Witness::CapFallback);
 auto exact16=wide();add(exact16,9000,10000);for(unsigned x=6000;x<6015;++x)add(exact16,x,9000);
 both(exact16,Witness::CapFallback);
 auto exact8=wide();add(exact8,9000,10000);for(unsigned i=1;i<=8;++i)add(exact8,9000-i,9001-i);
 both(exact8,Witness::CapFallback);
 auto tiny=Edges{};add(tiny,0,1);add(tiny,1,10000);both(tiny,Witness::None);
 // Groups >7 force sparse-probe rejection independently at either endpoint.
 auto wide_groups=connected;for(unsigned k=0;k<8;++k)wide_groups.push_back({s,"<urn:bra:extra"+std::to_string(k)+">",term(7000)});
 both(wide_groups,Witness::NormalWide);
 auto target_groups=connected;for(unsigned k=0;k<8;++k)target_groups.push_back({term(7000),"<urn:bra:extra"+std::to_string(k)+">",t});
 both(target_groups,Witness::NormalWide);
 // Random lexical fixtures, model independently deduplicates through visited nodes.
 std::mt19937 rng(827461);
 for(unsigned k=0;k<32;++k){
  auto e=wide();for(unsigned i=0;i<100;++i)add(e,1+rng()%512,1+rng()%512);
  if(k%3!=0)add(e,1+rng()%512,9000);if(k%3!=1)add(e,9000,10000);
  if(k%5==0)add(e,0,10000);
  e.push_back(e.front());both(e,Witness::None);
 }
 auto g=build(connected);
 // Distinct lexical endpoints only; identity and inverse remain ordinary.
 for(bool star:{false,true}){
  const auto suffix=star?"*":"+";
  check(g,body(s,p+suffix,s),reaches(connected,s,s,star));++checks;
  check(g,body(t,"^("+p+suffix+")",s),reaches(connected,t,s,star,true));++checks;
 }
 check(g,body("<urn:bra:missing>",p+"+",t),false);++checks;
 check(g,body("<urn:bra:missing>",p+"*","<urn:bra:missing>"),true);++checks;
 check(g,body(s,"<urn:bra:unknown>+",t),false);++checks;
 check(g,body(s,"("+p+"|"+q+")+",t),true);++checks;
 // Aggregate intentionally excluded; exactly one binding despite several routes.
 const auto w=body(s,p+"+",t);
 Rows count;auto cp=g.profile(parse("SELECT (COUNT(*) AS ?n) WHERE "+w),[&](const Store::Row& row){count.emplace_back(row.begin(),row.end());});
 need(count==integer(1)&&cp.algebra.scans.rows>=256,"COUNT remains ordinary exact");++checks;
 Rows limit0;const auto lp=g.profile(parse(selected(w)+" LIMIT 0"),[&](const Store::Row& row){limit0.emplace_back(row.begin(),row.end());});
 need(limit0.empty()&&lp.algebra.scans.rows==0&&lp.algebra.scans.opens==0,"LIMIT0 no work");++checks;
 Rows limit1;g.profile(parse(selected(w)+" LIMIT 1"),[&](const Store::Row& row){limit1.emplace_back(row.begin(),row.end());});
 need(limit1==selected_rows(true),"LIMIT1 exact bag");++checks;
 // Named and VALUES/variable scopes remain ordinary.
 triplebit::Dataset named(g);named.add_graph("<urn:bra:g>",g);
 check(named,"{ GRAPH <urn:bra:g> "+w+" }",true,Witness::NormalWide,false);++checks;
 check(g,"{ VALUES ?s { "+s+" } ?s "+p+"+ "+t+" . }",true,Witness::NormalWide,false);++checks;
 check(g,"{ FILTER EXISTS "+w+" }",true,Witness::NormalWide,false);++checks;
 // Finite workspace and EXPLAIN-only at internal algebra gate.
 std::istringstream raw(render(connected));auto internal=triplebit::detail::Graph::build(raw);
 triplebit::QueryPlan plan;triplebit::QueryProfile profile;Rows bounded;
 triplebit::detail::execute_algebra(internal,parse(selected(w)),[&](const Store::Row& row){bounded.emplace_back(row.begin(),row.end());},&plan,&profile,{}, {},2*1024*1024);
 need(bounded==selected_rows(true)&&profile.algebra.scans.rows>=256,"finite workspace ordinary");++checks;
 unsigned explain_rows=0;triplebit::QueryPlan explain;
 triplebit::detail::execute_algebra(internal,parse(selected(w)),[&](const Store::Row&){++explain_rows;},&explain,nullptr,{});
 need(explain_rows==0,"EXPLAIN never executes");++checks;
 std::stop_source stop;stop.request_stop();unsigned emitted=0;bool cancelled=false;
 try{g.profile(parse(selected(w)),[&](const Store::Row&){++emitted;},1,stop.get_token());}
 catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
 need(cancelled&&emitted==0,"cancelled no emission");++checks;
 const auto path=std::filesystem::temp_directory_path()/("triplebit-bra-"+std::to_string(std::random_device{}()));
 need(std::filesystem::create_directory(path),"fresh scratch");
 struct Clean{std::filesystem::path path;~Clean(){std::error_code ec;std::filesystem::remove_all(path,ec);}}clean{path};
 auto snap=path/"graph.tb";g.save(snap);
 auto disk=Store::open_disk(snap,2*1024*1024);
 auto work=check(disk,w,true);need(work.rows>=256,"disk path ordinary");++checks;
 // Remove unique final edge; both eager replay and overlay must return false.
 std::istringstream del(term(9000)+" "+p+" "+t+" .\n"),ins("");
 const auto receipt=Store::update_snapshot(snap,del,ins,2*1024*1024);need(receipt.deleted==1&&receipt.inserted==0,"exact WAL receipt");
 check(Store::open(snap),w,false);++checks;
 auto over=check(Store::open_disk(snap,2*1024*1024),w,false);need(over.rows>=256,"overlay ordinary");++checks;
 std::cout<<"BRA_ORACLE PASS "<<checks<<" exact cases\n";return 0;
}
}
int main(){try{return run();}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
