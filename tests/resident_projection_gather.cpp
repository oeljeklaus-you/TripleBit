// Exact resident lexical gather correctness and route counters; no timing.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#ifdef TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER
#include "query/resident_projection_gather_test.hpp"
#endif
#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
#include <cstdint>
#include <string_view>
#include <utility>
namespace {
using triplebit::Query;
using triplebit::Store;
using Strategy = triplebit::QueryPlan::Strategy;
using Rows = std::vector<std::vector<std::string>>;
using Counts = std::array<std::uint64_t,4>;
constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_RESIDENT_PROJECTION_GATHER
 true;
#else
 false;
#endif
void need(bool t,const char* text){if(!t)throw std::runtime_error(text);}
void reset(){
#ifdef TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER
 triplebit::detail::rpg_reset();
#endif
}
Counts counts(){
#ifdef TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER
 const auto x=triplebit::detail::rpg_counts();
 return {x.queries,x.candidates,x.rows,x.skipped};
#else
 return {};
#endif
}
void expect(bool direct,std::size_t candidates,std::size_t emitted,std::size_t skipped){
#ifdef TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER
 const Counts want=enabled&&direct?Counts{1,candidates,emitted,skipped}:Counts{};
 need(counts()==want,"exact direct gather source counters");
#else
 (void)direct;(void)candidates;(void)emitted;(void)skipped;
#endif
}
void append(Rows& out,const Store::Row& row){out.emplace_back(row.begin(),row.end());}
Rows bag(Rows rows){std::sort(rows.begin(),rows.end());return rows;}
std::uint64_t digest(const Rows& rows){
 std::uint64_t h=14695981039346656037ULL;
 auto put=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
 for(const auto& r:rows){for(const auto& c:r){for(unsigned char ch:c)put(ch);put(0);}put(255);}
 return h;
}
std::string iri(const std::string& kind,std::size_t i){
 const auto x=std::to_string(i);return "<urn:rpg:"+kind+":"+std::string(5-x.size(),'0')+x+">";
}
void add(std::string& data,const std::string& s,const std::string& p,const std::string& o){data+=s+" "+p+" "+o+" .\n";}
Store build(const std::string& data){std::istringstream in(data);return Store::build(in);}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Rows natural(const Store& s,const Query& q,std::size_t workers=1){Rows out;s.select_parallel(q,[&](const auto& r){append(out,r);},workers);return out;}
void scene(const char* label,const Store& s,const Query& q,const Rows& expected,Strategy route,bool direct,std::size_t skipped=0){
 reset();const auto actual=natural(s,q);expect(direct,actual.size()+skipped,actual.size(),skipped);
 need(actual==expected,"exact ordered lexical rows");
 const auto c=counts();
 reset();const auto plan=s.explain(q);need(plan.strategy==route,"exact legacy plan strategy");expect(false,0,0,0);
 reset();Rows ref;const auto profile=s.profile(q,[&](const auto& r){append(ref,r);});
 need(profile.actual_strategy==route&&bag(ref)==bag(expected),"exact separate profile lexical bag");
 expect(false,0,0,0);
 std::cout<<"RPG_SCENE "<<label<<' '<<actual.size()<<' '<<digest(actual)<<' '<<digest(bag(actual))<<' '<<static_cast<unsigned>(route)<<'\n';
#ifdef TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER
 std::cout<<"RPG_COUNTS "<<label;for(auto x:c)std::cout<<' '<<x;std::cout<<'\n';
#else
 (void)c;
#endif
}
struct ScanFixture{
 std::string data;Query q;Rows rows;
 explicit ScanFixture(std::size_t n){
  q.patterns.push_back({{true,"s"},{false,iri("p",0)},{true,"o"}});
  q.projection={"o","s","s"};
  for(std::size_t i=0;i<n;++i){const auto s=iri("s",i),o=iri("o",i);add(data,s,iri("p",0),o);rows.push_back({o,s,s});}
 }
};
struct JoinFixture{
 std::string data;Query q;Rows rows;
 JoinFixture(std::size_t n,std::size_t k,std::size_t extras=0){
  for(std::size_t j=0;j<k;++j){
   const auto v="v"+std::to_string(j);
   q.patterns.push_back({{true,"h"},{false,iri("p",j)},{true,v}});
  }
  for(std::size_t i=0;i<n;++i){
   const auto h=iri("h",i);
   for(std::size_t j=0;j<k;++j)add(data,h,iri("p",j),iri("leaf"+std::to_string(j),i));
   if(k==2)rows.push_back({iri("leaf1",i),h,h});
   else {std::vector<std::string> row;for(std::size_t j=0;j<k;++j)row.push_back(iri("leaf"+std::to_string(j),i));rows.push_back(std::move(row));}
  }
  for(std::size_t i=0;i<extras;++i)add(data,iri("dead",i),iri("p",0),iri("dead-leaf",i));
  if(k==2)q.projection={"v1","h","h"};
  else for(std::size_t j=0;j<k;++j)q.projection.push_back("v"+std::to_string(j));
 }
};
void scan_controls(){
 ScanFixture small(1);auto s=build(small.data);scene("sparse1",s,small.q,small.rows,Strategy::SerialScan,true);
 ScanFixture dense(256);auto d=build(dense.data);scene("dense-scan256",d,dense.q,dense.rows,Strategy::SerialScan,true);
 auto window=dense.q;window.offset=65;window.limit=129;
 scene("scan-window",d,window,Rows(dense.rows.begin()+65,dense.rows.begin()+194),Strategy::SerialScan,true,65);
 auto zero=dense.q;zero.limit=0;scene("zero-limit",d,zero,{},Strategy::Empty,false);
 auto empty=dense.q;empty.projection.clear();scene("projection0",d,empty,Rows(256),Strategy::SerialScan,false);
 auto missing=dense.q;missing.patterns[0].predicate.text=iri("absent",0);scene("missing",d,missing,{},Strategy::Empty,false);
 std::string data;const auto a=iri("e",0),b=iri("e",1),p=iri("eq",0);
 add(data,a,p,a);add(data,a,p,b);add(data,b,p,b);
 auto repeated=build(data);Query q;q.patterns.push_back({{true,"x"},{false,p},{true,"x"}});q.projection={"x","x"};
 scene("repeated-column-filter",repeated,q,Rows{{a,a},{b,b}},Strategy::SerialScan,true);
 std::string duplicates;for(std::size_t i=0;i<130;++i)add(duplicates,a,p,iri("o",i));
 auto ds=build(duplicates);q.patterns[0].object={true,"y"};q.projection={"x","x"};
 scene("same-projection-bag",ds,q,Rows(130,{a,a}),Strategy::SerialScan,true);
 q.distinct=true;scene("distinct-fallback",ds,q,Rows{{a,a}},Strategy::SerialScan,false);
 reset();need(bag(natural(d,dense.q,2))==bag(dense.rows),"requested parallel exact bag");expect(false,0,0,0);
 auto ask=dense.q;ask.form=Query::Form::Ask;ask.projection.clear();reset();need(d.ask(ask),"ASK exact");expect(false,0,0,0);
 const auto ordered=parse("SELECT ?s WHERE { ?s "+iri("p",0)+" ?o } ORDER BY ?s");
 Rows want;for(std::size_t i=0;i<256;++i)want.push_back({iri("s",i)});
 reset();need(natural(d,ordered)==want,"ORDER BY fallback exact");expect(false,0,0,0);
 Query identity;identity.projection.clear();scene("identity",d,identity,Rows{{}},Strategy::Identity,false);
}
void join_controls(){
 JoinFixture merge(256,2);auto s=build(merge.data);scene("dense-merge256",s,merge.q,merge.rows,Strategy::MergeJoin,true);
 auto window=merge.q;window.offset=5;window.limit=10;scene("join-window",s,window,Rows(merge.rows.begin()+5,merge.rows.begin()+15),Strategy::MergeJoin,true,5);
 JoinFixture skew(512,2,7680);auto si=build(skew.data);scene("skew-indexed512",si,skew.q,skew.rows,Strategy::IndexedJoin,true);
 JoinFixture wide(32,16);auto sw=build(wide.data);scene("wide16",sw,wide.q,wide.rows,Strategy::MergeJoin,true);
 // Three connected patterns without global hub exercise semijoin.
 std::string data;Query chain;
 for(std::size_t j=0;j<3;++j)chain.patterns.push_back({{true,"x"+std::to_string(j)},{false,iri("p",j)},{true,"x"+std::to_string(j+1)}});
 Rows expected;for(std::size_t i=0;i<16;++i){for(std::size_t j=0;j<3;++j)add(data,iri("c"+std::to_string(j),i),iri("p",j),iri("c"+std::to_string(j+1),i));expected.push_back({iri("c3",i),iri("c0",i),iri("c0",i)});}
 chain.projection={"x3","x0","x0"};auto cs=build(data);scene("semijoin-chain",cs,chain,expected,Strategy::SemiJoin,true);
 reset();Rows ref;(void)s.profile_join(merge.q,Store::JoinAlgorithm::Merge,[&](const auto& row){append(ref,row);});
 need(bag(ref)==bag(merge.rows),"forced merge fallback exact");expect(false,0,0,0);
 auto nested=parse("SELECT ?h ?v1 WHERE { ?h "+iri("p",0)+" ?v0 OPTIONAL { ?h "+iri("p",1)+" ?v1 } }");
 Rows nested_rows;for(std::size_t i=0;i<256;++i)nested_rows.push_back({iri("h",i),iri("leaf1",i)});
 reset();need(bag(natural(s,nested))==bag(nested_rows),"nested basic fallback exact bag");expect(false,0,0,0);
 std::stop_source pre;pre.request_stop();bool caught=false;
 reset();try{s.select_parallel(merge.q,[](const auto&){throw std::logic_error("pre-cancel emitted");},1,pre.get_token());}
 catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
 need(caught,"pre-cancel exact");expect(false,0,0,0);
 Rows prefix;std::stop_source stop;caught=false;
 reset();try{s.select_parallel(merge.q,[&](const auto& r){append(prefix,r);stop.request_stop();},1,stop.get_token());}
 catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
 need(caught&&prefix==Rows{merge.rows.front()},"callback cancel exact prefix");
 // The join can stop before entering a second output boundary; emitted row is exact.
#ifdef TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER
 need(counts()==(enabled?Counts{1,1,1,0}:Counts{}),"cancel prefix gather counts");
#endif
 Rows thrown;bool threw=false;
 reset();try{s.select(merge.q,[&](const auto& row){append(thrown,row);throw std::logic_error("rpg callback");});}
 catch(const std::logic_error& e){threw=std::string_view(e.what())=="rpg callback";}
 need(threw&&thrown==Rows{merge.rows.front()},"callback throws exact prefix");expect(true,1,1,0);
 // Keep original immutable generation and callback string views alive during
 // a separate staged new generation; no production writes.
 ScanFixture f(2);auto old=build(f.data);Rows retained;bool edited=false;
 reset();old.select(f.q,[&](const auto& row){
  if(!edited){
   edited=true;std::istringstream insert("INSERT DATA { "+iri("s",3)+" "+iri("p",0)+" "+iri("o",3)+" . }");
   const auto changed=triplebit::experimental::MemorySession::stage(old,insert,{});
   need(changed.changes.inserted==1&&changed.store.size()==3,"exact private changed generation");
  }
  append(retained,row);
 });
 need(retained==f.rows&&old.size()==2,"old pinned row views exact");expect(true,2,2,0);
 std::istringstream noop("INSERT DATA { "+iri("s",0)+" "+iri("p",0)+" "+iri("o",0)+" . }");
 const auto same=triplebit::experimental::MemorySession::stage(old,noop,{});
 need(same.changes.inserted==0&&same.changes.deleted==0&&same.store.size()==old.size(),"exact no-op private stage");
 scene("noop-generation",same.store,f.q,f.rows,Strategy::SerialScan,true);
}
struct Temp{
 std::filesystem::path root=std::filesystem::temp_directory_path()/("triplebit-rpg-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
 Temp(){need(std::filesystem::create_directory(root),"owned isolated temp");}
 ~Temp(){std::error_code ec;std::filesystem::remove_all(root,ec);}
};
void disk_control(){
 ScanFixture f(16);auto s=build(f.data);Temp t;const auto path=t.root/"store.tb";s.save(path);
 auto disk=Store::open_disk(path,1024*1024);
 scene("disk-fallback",disk,f.q,f.rows,Strategy::SerialScan,false);
}
}
int main(){
 scan_controls();join_controls();disk_control();
 std::cout<<"RPG_EXACT_PASS private diagnostics no timing\n";
}
