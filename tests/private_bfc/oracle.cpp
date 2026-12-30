// Independent exact lexical bag oracle for narrow bridge COUNT. No timing.
#include <triplebit.hpp>
#include "query/algebra.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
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
using Edge=std::array<std::string,3>;
using Rows=std::vector<std::vector<std::string>>;
constexpr std::array<const char*,3> predicates{"<urn:bfc:l>","<urn:bfc:c>","<urn:bfc:r>"};
constexpr std::array<std::array<const char*,2>,3> variables{{{{"a","y"}},{{"y","z"}},{{"z","b"}}}};
using Canon=std::array<std::vector<std::array<std::string,2>>,3>;
void need(bool x,const char* e){if(!x)throw std::runtime_error(e);}
std::string term(char c,unsigned n){return "<urn:bfc:"+std::string(1,c)+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream in(q);return triplebit::parse_query(in);}
Store build(const std::string& text){std::istringstream in(text);return Store::build(in);}
Rows integer(std::uint64_t n){return {{"\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>"}};}
std::uint64_t oracle(const Canon& input){
 // Lexical nested join, independently of product IDs/degree metadata.
 std::array<std::set<std::array<std::string,2>>,3> sets;
 for(unsigned i=0;i<3;++i)sets[i].insert(input[i].begin(),input[i].end());
 std::multimap<std::string,std::string> left,right;
 for(auto& t:sets[0])left.emplace(t[1],t[0]);
 for(auto& t:sets[2])right.emplace(t[0],t[1]);
 std::uint64_t n=0;
 for(auto& t:sets[1]){
  const auto a=left.equal_range(t[0]),b=right.equal_range(t[1]);
  for(auto l=a.first;l!=a.second;++l)
   for(auto r=b.first;r!=b.second;++r)++n;
 }
 return n;
}
std::string render(const Canon& input,unsigned orientation){
 std::string out;
 for(unsigned i=0;i<3;++i)for(auto t:input[i]){
  if(orientation&(1U<<i))std::swap(t[0],t[1]);
  out+=t[0]+" "+predicates[i]+" "+t[1]+" .\n";
 }
 return out;
}
std::string where(unsigned orientation,const std::array<unsigned,3>& order){
 std::string body="{ ";
 for(auto i:order){auto v=variables[i];if(orientation&(1U<<i))std::swap(v[0],v[1]);
  body+="?"+std::string(v[0])+" "+predicates[i]+" ?"+v[1]+" . ";
 }
 return body+" }";
}
std::string plain(unsigned o,const std::array<unsigned,3>& order){return "SELECT (COUNT(*) AS ?n) "+where(o,order);}
bool marker(const triplebit::QueryPlan& p,const std::string& tag){return std::find(p.operators.begin(),p.operators.end(),tag)!=p.operators.end();}
template<class G>void check(const G& graph,const Query& query,std::uint64_t n,bool want_fast,bool sparse=false,bool planned=true){
 Rows r;auto profile=graph.profile(query,[&](const Store::Row& row){r.emplace_back(row.begin(),row.end());});
 need(r==integer(n)&&profile.output_rows==1,"typed exact COUNT");
 const bool dense=marker(profile.plan,"factorized-bridge-count"),small=marker(profile.plan,"factorized-bridge-count-sparse");
#ifdef TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT
 need(dense==(want_fast&&!sparse)&&small==(want_fast&&sparse),"actual BFC admission");
 const auto plan=graph.explain(query);need(marker(plan,"factorized-bridge-count-candidate")==planned,"EXPLAIN candidate only");
 if(want_fast)need(profile.bgp_rows==0&&profile.algebra.count_batches==0&&profile.algebra.aggregate_input_rows==n&&profile.algebra.aggregate_groups==1,"exact logical cardinality without enumeration");
#else
 (void)want_fast;(void)sparse;(void)planned;need(!dense&&!small,"OFF has no private marker");
#endif
}
Canon dense(bool match=true){
 Canon f;
 for(unsigned i=0;i<128;++i){
  const auto y=term('y',i),z=term('z',i);
  f[1].push_back({y,z});
  for(unsigned j=0;j<8;++j){f[0].push_back({j==0?y:term('a',j),match?y:term('x',i)});f[2].push_back({z,j==0?z:term('b',j)});}
 }
 f[0].push_back(f[0].front()); // duplicate RDF triple
 return f;
}
Canon small(bool right,bool match){
 Canon f;
 for(unsigned y=0;y<64;++y)for(unsigned z=0;z<64;++z)f[1].push_back({term('y',y),term('z',z)});
 if(!right){for(unsigned j=0;j<4;++j)f[0].push_back({term('a',j),match?term('y',3):term('x',3)});
  for(unsigned i=0;i<64;++i)for(unsigned j=0;j<3;++j)f[2].push_back({term('z',i),term('b',j)});
 }else{for(unsigned j=0;j<4;++j)f[2].push_back({match?term('z',3):term('x',3),term('b',j)});
  for(unsigned i=0;i<64;++i)for(unsigned j=0;j<3;++j)f[0].push_back({term('a',j),term('y',i)});
 }
 return f;
}
int run(){
 const std::array<unsigned,3> order{0,1,2};unsigned checks=0;
 const auto f=dense();need(oracle(f)==8192,"independent dense count");
 for(unsigned o=0;o<8;++o){
  auto graph=build(render(f,o));auto permutation=order;
  do{check(graph,parse(plain(o,permutation)),oracle(f),true);++checks;}while(std::next_permutation(permutation.begin(),permutation.end()));
  for(bool right:{false,true})for(bool overlap:{false,true}){
   auto fixture=small(right,overlap);need(oracle(fixture)==(overlap?768:0),"independent sparse count");
   auto g=build(render(fixture,o));check(g,parse(plain(o,order)),oracle(fixture),true,true);++checks;
  }
  auto disjoint=dense(false);need(oracle(disjoint)==0,"independent disjoint count");
  check(build(render(disjoint,o)),parse(plain(o,order)),0,false,false,true);++checks;
 }
 // Sparse support covering every middle edge must reject before prefix seek.
 auto saturated=small(false,true);saturated[0].clear();
 for(unsigned y=0;y<64;++y)saturated[0].push_back({term('a',y),term('y',y)});
 need(oracle(saturated)==12288,"saturated support exact count");
 check(build(render(saturated,0)),parse(plain(0,order)),12288,false,false,true);++checks;
 auto graph=build(render(f,0));Query direct;
 direct.projection={"n"};
 direct.patterns={{{true,"a"},{false,predicates[0]},{true,"y"}},{{true,"y"},{false,predicates[1]},{true,"z"}},{{true,"z"},{false,predicates[2]},{true,"b"}}};
 Query::Aggregate agg{};agg.kind=Query::Aggregate::Kind::Count;agg.star=true;agg.alias="n";direct.aggregates.push_back(agg);
 check(graph,direct,8192,true);++checks;
 check(graph,parse("SELECT (COUNT(*) AS ?n) "+where(0,order)+" LIMIT 1"),8192,false,false,false);++checks;
 check(graph,parse("SELECT (COUNT(?a) AS ?n) "+where(0,order)),8192,false,false,false);++checks;
 check(graph,parse("SELECT (COUNT(DISTINCT *) AS ?n) "+where(0,order)),8192,false,false,false);++checks;
 check(graph,parse("SELECT (COUNT(*)+0 AS ?n) "+where(0,order)),8192,false,false,false);++checks;
 // Disconnected parallel edge has occurrence degrees 1,1,2,2. Same
 // predicate rejection independent of metadata/graph existence.
 check(graph,parse("SELECT (COUNT(*) AS ?n) { ?a <urn:bfc:l> ?y . ?a <urn:bfc:c> ?y . ?z <urn:bfc:r> ?b }"),0,false,false,false);++checks;
 check(graph,parse("SELECT (COUNT(*) AS ?n) { ?a <urn:bfc:l> ?y . ?y <urn:missing> ?z . ?z <urn:bfc:r> ?b }"),0,false,false,false);++checks;
 check(graph,parse("SELECT (COUNT(*) AS ?n) { ?a <urn:bfc:l> ?y . ?y <urn:bfc:c> ?z . ?z <urn:bfc:r> ?b FILTER(?a=?b) }"),0,false,false,false);++checks;
 check(graph,parse("SELECT (COUNT(*) AS ?n) { ?a <urn:bfc:l> ?y . ?y <urn:bfc:c> ?z . ?z <urn:bfc:r> ?a }"),0,false,false,false);++checks;
 // Repeated variable within one pattern and repeated predicate.
 check(graph,parse("SELECT (COUNT(*) AS ?n) { ?a <urn:bfc:l> ?a . ?a <urn:bfc:c> ?z . ?z <urn:bfc:r> ?b }"),1024,false,false,false);++checks;
 check(graph,parse("SELECT (COUNT(*) AS ?n) { ?a <urn:bfc:l> ?y . ?y <urn:bfc:c> ?z . ?z <urn:bfc:l> ?b }"),0,false,false,false);++checks;
 triplebit::Dataset named(graph);named.add_graph("<urn:bfc:g>",graph);
 check(named,parse("SELECT (COUNT(*) AS ?n) { GRAPH <urn:bfc:g> "+where(0,order)+" }"),8192,false,false,false);++checks;
 // Internal public engine boundary: finite workspace must remain ordinary,
 // tiny workspace must reject before emitting, explain-only must not execute.
 std::istringstream resident_input(render(f,0));
 auto internal=triplebit::detail::Graph::build(resident_input);
 auto q=parse(plain(0,order));triplebit::QueryPlan plan;triplebit::QueryProfile profile;Rows bounded;
 triplebit::detail::execute_algebra(internal,q,[&](const Store::Row& row){bounded.emplace_back(row.begin(),row.end());},&plan,&profile,{}, {},2*1024*1024);
 need(bounded==integer(8192)&&!marker(plan,"factorized-bridge-count")&&!marker(plan,"factorized-bridge-count-sparse"),"finite workspace ordinary exact");++checks;
 bool rejected=false;unsigned tiny_rows=0;triplebit::QueryPlan tiny_plan;
 try{triplebit::detail::execute_algebra(internal,q,[&](const Store::Row&){++tiny_rows;},&tiny_plan,nullptr,{}, {},1);}
 catch(const std::runtime_error&){rejected=true;}
 // No-profile plus plan is explain-only, hence an ordinary no-execute return,
 // regardless of budget. Exercise actual tiny execution separately.
 need(!rejected&&tiny_rows==0,"tiny explain-only no execute");
 triplebit::QueryProfile tiny_profile;
 try{triplebit::detail::execute_algebra(internal,q,[&](const Store::Row&){++tiny_rows;},&tiny_plan,&tiny_profile,{}, {},1);}
 catch(const std::runtime_error&){rejected=true;}
 need(rejected&&tiny_rows==0&&tiny_profile.algebra.scans.rows==0,"tiny workspace rejects before scan");++checks;
 triplebit::QueryPlan explain;unsigned explain_rows=0;
 triplebit::detail::execute_algebra(internal,q,[&](const Store::Row&){++explain_rows;},&explain,nullptr,{});
 need(explain_rows==0&&!marker(explain,"factorized-bridge-count")&&!marker(explain,"factorized-bridge-count-sparse"),"explain-only never executes");++checks;
 std::istringstream disjoint_input(render(dense(false),0));
 auto disjoint_graph=triplebit::detail::Graph::build(disjoint_input);
 triplebit::QueryPlan traceplan;triplebit::QueryProfile traceprofile;Rows traced;
 triplebit::detail::execute_algebra(disjoint_graph,q,[&](const Store::Row& row){traced.emplace_back(row.begin(),row.end());},&traceplan,&traceprofile,{}, {},0,1,true);
 need(traced==integer(0)&&!marker(traceplan,"factorized-bridge-count")&&!traceprofile.operators.empty(),"trial fallback ordinary trace");++checks;
 std::stop_source stop;stop.request_stop();unsigned emitted=0;bool cancelled=false;
 try {graph.profile(parse(plain(0,order)),[&](const Store::Row&){++emitted;},1,stop.get_token());}
 catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
 need(cancelled&&emitted==0,"cancelled bridge exact no emission");
 const auto path=std::filesystem::temp_directory_path()/("triplebit-bfc-"+std::to_string(std::random_device{}()));
 need(std::filesystem::create_directory(path),"fresh scratch");
 struct Clean{std::filesystem::path path;~Clean(){std::error_code ec;std::filesystem::remove_all(path,ec);}} clean{path};
 auto snap=path/"graph.tb";graph.save(snap);
 check(Store::open_disk(snap,2*1024*1024),parse(plain(0,order)),8192,false,false,false);++checks;
 // Valid eager replay and overlay: delete one central triple (=64 outputs).
 std::istringstream d(term('y',0)+" "+predicates[1]+" "+term('z',0)+" .\n"),a("");
 const auto rc=Store::update_snapshot(snap,d,a,2*1024*1024);need(rc.deleted==1&&rc.inserted==0,"exact update receipt");
 check(Store::open(snap),parse(plain(0,order)),8128,false,false,false);++checks; // 127 center below gate
 check(Store::open_disk(snap,2*1024*1024),parse(plain(0,order)),8128,false,false,false);++checks;
 std::cout<<"BFC_ORACLE PASS "<<checks<<" exact cases\n";return 0;
}
}
int main(){try{return run();}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
