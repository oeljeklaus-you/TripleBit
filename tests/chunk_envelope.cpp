#include <triplebit.hpp>
#include "query/chunk_envelope_test.hpp"
#include "storage/graph.hpp"

#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
#include <unistd.h>

namespace {
using triplebit::Store;
using triplebit::QueryProfile;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::string>;
constexpr const char* p="<urn:bce:p>";
constexpr const char* q="<urn:bce:q>";
constexpr const char* r="<urn:bce:r>";
constexpr const char* t="<urn:bce:t>";
void need(bool value,const char* why){if(!value)throw std::runtime_error(why);}
std::string hub(unsigned n){return "<urn:bce:h"+std::to_string(n)+">";}
std::string leaf(unsigned edge,unsigned n){return "<urn:bce:l"+std::to_string(edge)+":"+std::to_string(n)+">";}
std::string triple(const std::string& a,const std::string& b,const std::string& c){return a+" "+b+" "+c+" .\n";}
Store build(std::string data){std::istringstream in(std::move(data));return Store::build(in);}
triplebit::Query parse(std::string data){std::istringstream in(std::move(data));return triplebit::parse_query(in);}
std::string prelude(unsigned n){
 std::string data;
 for(unsigned i=1;i<=n;++i)data+=triple(hub(i),"<urn:bce:seed>","<urn:bce:seed-o>");
 return data;
}
void edge(std::string& data,unsigned e,const char* pred,unsigned first,unsigned last,bool reverse){
 for(unsigned i=first;i<=last;++i){const auto h=hub(i),l=leaf(e,i);data+=reverse?triple(l,pred,h):triple(h,pred,l);}
}
std::string pattern(const char* pred,const std::string& var,bool reverse){
 return reverse ? var+" "+pred+" ?h . " : "?h "+std::string(pred)+" "+var+" . ";
}
Rows expected(unsigned first,unsigned last){
 Rows a;for(unsigned i=first;i<=last;++i)a.push_back(hub(i));return a;
}
Rows sorted(Rows a){std::sort(a.begin(),a.end());return a;}
struct Work {std::uint64_t opens=0, rows=0, chunks=0, bytes=0;};
Work work(const QueryProfile& p){
 Work w;for(const auto& x:p.patterns){w.opens+=x.merge.opens;w.rows+=x.merge.rows;w.chunks+=x.merge.chunks;w.bytes+=x.merge.decoded_bytes;}return w;
}
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
using Stage=triplebit::detail::ChunkEnvelopeStage;
using Event=triplebit::detail::ChunkEnvelopeObservation;
struct Trace {
 std::array<Event,32> events{};std::size_t used=0;
 std::stop_source* stop=nullptr;
#ifdef TRIPLEBIT_EXPERIMENTAL_BGP_ENVELOPE_NOOP_BYPASS
 bool stop_on_bypass=false;
#endif
 void add(const Event& e){
  need(used<events.size(),"bounded envelope receipt");events[used++]=e;
  if(stop&&e.stage==Stage::Prepared&&count(Stage::Prepared)==2
#ifdef TRIPLEBIT_EXPERIMENTAL_BGP_ENVELOPE_NOOP_BYPASS
     &&!stop_on_bypass
#endif
    )stop->request_stop();
#ifdef TRIPLEBIT_EXPERIMENTAL_BGP_ENVELOPE_NOOP_BYPASS
  if(stop&&stop_on_bypass&&e.stage==Stage::NoopBypass)stop->request_stop();
#endif
 }
 std::size_t count(Stage stage)const{std::size_t n=0;for(std::size_t i=0;i<used;++i)n+=events[i].stage==stage;return n;}
 std::size_t excluded()const{std::size_t n=0;for(std::size_t i=0;i<used;++i)if(events[i].stage==Stage::Restricted)n+=events[i].before-events[i].after;return n;}
 std::size_t seeks()const{std::size_t n=0;for(std::size_t i=0;i<used;++i)if(events[i].stage==Stage::Restricted)n+=events[i].lower_search+events[i].upper_search;return n;}
};
thread_local Trace* active=nullptr;
struct Observer {
 Trace trace;Trace* previous=active;decltype(triplebit::detail::chunk_envelope_observer) old=triplebit::detail::chunk_envelope_observer;
 Observer(){active=&trace;triplebit::detail::chunk_envelope_observer=[](const Event& e){active->add(e);};}
 ~Observer(){active=previous;triplebit::detail::chunk_envelope_observer=old;}
};
#endif
void check(const char* label,const Store& store,const std::string& sql,const Rows& want,
           unsigned input_count,bool empty,bool trims,bool exact_late=false,bool admitted=true,bool interior_gap=false){
 const auto query=parse(sql);
 need(store.explain(query).strategy==Strategy::MergeJoin,"natural merge intent");
 Rows baseline;const auto legacy=store.profile_join(query,Store::JoinAlgorithm::Merge,[&](const Store::Row& row){need(row.size()==1,"legacy projected width");baseline.emplace_back(row[0]);});
 need(sorted(baseline)==sorted(want),"forced legacy independent bag");
 Rows got;
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
 Observer observe;
#endif
 const auto prof=store.profile(query,[&](const Store::Row& row){need(row.size()==1,"projected width");got.emplace_back(row[0]);});
 need(prof.actual_strategy==Strategy::MergeJoin&&prof.plan.strategy==Strategy::MergeJoin,"natural actual merge");
 need(got==baseline&&sorted(got)==sorted(want)&&prof.output_rows==want.size(),"exact bag and existing traversal");
 const auto a=work(legacy),b=work(prof);
 need(a.opens==input_count&&b.opens==input_count,"same cursor opens");
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
 const auto& z=observe.trace;
#ifdef TRIPLEBIT_EXPERIMENTAL_BGP_CHUNK_ENVELOPE
 need(z.count(Stage::Admitted)==(admitted?1:0)&&z.count(Stage::Prepared)==(admitted?input_count:0),"one initialization per admitted input");
 need(z.count(Stage::Empty)==(admitted&&empty?1:0),"exact empty preflight");
#ifdef TRIPLEBIT_EXPERIMENTAL_BGP_ENVELOPE_NOOP_BYPASS
 const bool bypass=admitted&&!empty&&!trims;
 need(z.count(Stage::NoopBypass)==(bypass?1U:0U),"exact whole-envelope no-op witness once");
 need(z.count(Stage::Restricted)==(bypass?0U:(interior_gap?1U:(admitted&&!empty?input_count:0))),"no-op range loop skipped only when every input is unchanged");
#else
 need(z.count(Stage::Restricted)==(interior_gap?1U:(admitted&&!empty?input_count:0)),"one range restriction per visited input");
#endif
 if(interior_gap)need(z.excluded()==2&&z.seeks()==2,"exact interior gap after two header searches");
 if(admitted&&!empty)need((z.excluded()>0)==trims,"whole chunk witness");
#else
 need(z.used==0,"disabled path has no envelope events");
#endif
#endif
#ifdef TRIPLEBIT_EXPERIMENTAL_BGP_CHUNK_ENVELOPE
 if(admitted&&empty)need(!b.rows&&!b.chunks&&!b.bytes,"empty envelope before merge decode");
 if(admitted&&trims&&!empty)need(b.rows<a.rows&&b.chunks<a.chunks&&b.bytes<a.bytes,"actual logical scan work drops");
 if(admitted&&exact_late){
  need(b.rows==2048&&b.chunks==2,"exact late slice work");
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  need(observe.trace.excluded()==9&&observe.trace.seeks()==2,"actual once-only learned/header bounds");
#endif
 }
#else
 need(a.rows==b.rows&&a.chunks==b.chunks&&a.bytes==b.bytes,"off exact same merge work");
#endif
 if(!admitted)need(a.rows==b.rows&&a.chunks==b.chunks&&a.bytes==b.bytes,"negative path full legacy");
 std::cout<<"BCE "<<label<<" result "<<got.size()<<" old "<<a.opens<<' '<<a.rows<<' '<<a.chunks<<' '<<a.bytes
          <<" actual "<<b.opens<<' '<<b.rows<<' '<<b.chunks<<' '<<b.bytes;
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
 std::cout<<" events "<<observe.trace.count(Stage::Admitted)<<' '<<observe.trace.count(Stage::Prepared)<<' '<<observe.trace.count(Stage::Restricted)<<' '<<observe.trace.count(Stage::Empty)<<' '<<observe.trace.excluded()<<' '<<observe.trace.seeks();
#endif
 std::cout<<'\n';
#if defined(TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE) && defined(TRIPLEBIT_EXPERIMENTAL_BGP_ENVELOPE_NOOP_BYPASS)
 std::cout<<"WEN "<<label<<" skipped "<<observe.trace.count(Stage::NoopBypass)<<'\n';
#endif
 // Receipt above represents one actual execution; separate normal API verifies same traversal without profile.
 Rows nohook;store.select(query,[&](const Store::Row& row){nohook.emplace_back(row[0]);});need(nohook==baseline,"unprofiled ordered oracle");
}
std::string query(bool a=false,bool b=false){return "SELECT ?h WHERE { "+pattern(p,"?a",a)+pattern(q,"?b",b)+" }";}
void basic_cases(){
 for(unsigned o=0;o<4;++o){
  auto data=prelude(10240);edge(data,0,p,1,8192,o&1);edge(data,1,q,7169,10240,o&2);
  auto store=build(std::move(data));check(("late-"+std::to_string(o)).c_str(),store,query(o&1,o&2),expected(7169,8192),2,false,true,true);
 }
 {auto d=prelude(8192);edge(d,0,p,1,4096,false);edge(d,1,q,4097,8192,true);auto s=build(std::move(d));check("disjoint",s,query(false,true),{},2,true,false);}
 {auto d=prelude(4096);edge(d,0,p,1,1024,false);edge(d,0,p,3073,4096,false);edge(d,1,q,1537,2560,true);auto s=build(std::move(d));check("interior-gap",s,query(false,true),{},2,true,true,false,true,true);}
 {auto d=prelude(8192);edge(d,0,p,1,8192,false);edge(d,1,q,1,1024,false);auto s=build(std::move(d));check("early",s,query(),expected(1,1024),2,false,true);}
 {auto d=prelude(4096);edge(d,0,p,1,4096,false);edge(d,1,q,1,4096,true);auto s=build(std::move(d));check("identical",s,query(false,true),expected(1,4096),2,false,false);}
 {auto d=prelude(4);edge(d,0,p,1,4,false);edge(d,1,q,1,4,true);auto s=build(std::move(d));check("tiny",s,query(false,true),expected(1,4),2,false,false);check("limit-negative",s,query(false,true)+" LIMIT 4",expected(1,4),2,false,false,false,false);}
 {auto d=prelude(8192);edge(d,0,p,1,8192,false);edge(d,1,q,2049,8192,true);edge(d,2,r,4097,8192,false);edge(d,3,t,6145,8192,true);auto s=build(std::move(d));check("four",s,"SELECT ?h WHERE { "+pattern(p,"?a",false)+pattern(q,"?b",true)+pattern(r,"?c",false)+pattern(t,"?d",true)+" }",expected(6145,8192),4,false,true);}
 {auto d=prelude(4096);for(unsigned i=1;i<=4096;++i){if(i%2)edge(d,0,p,i,i,false);else edge(d,1,q,i,i,true);}auto s=build(std::move(d));check("interleaved",s,query(false,true),{},2,false,false);}
 {auto d=prelude(4096);for(unsigned i=0;i<2051;++i)d+=triple(hub(2048),p,leaf(7,i));edge(d,0,p,1,1023,false);edge(d,1,q,2048,3071,true);auto s=build(std::move(d));Rows want(2051,hub(2048));check("split",s,query(false,true),want,2,false,false);}
}
void witness_cases(){
 // Three and four independent equal full spans, with alternating orientations.
 for(unsigned n : {3U,4U}){
  auto d=prelude(1024);const std::array<const char*,4> predicates{p,q,r,t};
  std::string sql="SELECT ?h WHERE { ";
  for(unsigned i=0;i<n;++i){
   edge(d,i,predicates[i],1,1024,i%2!=0);
   sql+=pattern(predicates[i],"?w"+std::to_string(i),i%2!=0);
  }
  sql+=" }";auto s=build(std::move(d));check(n==3?"wen-three":"wen-four",s,sql,expected(1,1024),n,false,false);
 }
 // The shared endpoint touches both adjacent blocks exactly; no strict
 // side can drop a block because the duplicate group spans the boundary.
 {auto d=prelude(2047);edge(d,0,p,1,1018,false);
  for(unsigned i=0;i<10;++i)d+=triple(hub(1024),p,leaf(9,i));
  edge(d,1,q,1024,2047,true);auto s=build(std::move(d));
  check("wen-touch",s,query(false,true),Rows(10,hub(1024)),2,false,false);}
 // One input must trim, even though both peers retain their entire span.
 {auto d=prelude(4096);edge(d,0,p,1,4096,false);edge(d,1,q,2049,4096,true);edge(d,2,r,2049,4096,false);
  auto s=build(std::move(d));check("wen-mixed",s,"SELECT ?h WHERE { "+pattern(p,"?a",false)+pattern(q,"?b",true)+pattern(r,"?c",false)+" }",expected(2049,4096),3,false,true);}
}
void two_overflow(){
 auto d=prelude(4096);
 for(unsigned i=0;i<1025;++i){d+=triple(hub(2048),p,leaf(10,i));d+=triple(leaf(11,i),q,hub(2048));}
 edge(d,2,r,2048,3071,false);edge(d,3,t,2048,3071,true);
 auto store=build(std::move(d));const auto q4=parse("SELECT ?h WHERE { "+pattern(p,"?a",false)+pattern(q,"?b",true)+pattern(r,"?c",false)+pattern(t,"?d",true)+" }");
 need(store.explain(q4).strategy==Strategy::MergeJoin,"both-overflow natural route");
 const auto key=hub(2048);std::uint64_t rows=0;const auto got=store.profile(q4,[&](const Store::Row& row){need(row.size()==1&&row[0]==key,"both-overflow exact ID");++rows;});
 need(got.actual_strategy==Strategy::MergeJoin&&rows==1025ULL*1025&&got.output_rows==rows&&got.merge_streamed_groups==1,"both-overflow legacy fallback exact bag");
 std::cout<<"BCE both-overflow exact "<<rows<<'\n';
}
void denied_and_cancel(){
 auto d=prelude(8);edge(d,0,p,1,4,false);edge(d,1,q,5,8,false);auto s=build(d);
 const auto disjoint=parse(query());
 std::stop_source cancelled;cancelled.request_stop();unsigned rows=0;bool stopped=false;
 try{s.select_parallel(disjoint,[&](const Store::Row&){++rows;},1,cancelled.get_token());}catch(const std::runtime_error& e){stopped=std::string(e.what()).find("cancel")!=std::string::npos;}
 need(stopped&&rows==0,"pre-cancelled empty path");
#if defined(TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE) && defined(TRIPLEBIT_EXPERIMENTAL_BGP_CHUNK_ENVELOPE)
 {Observer observe;std::stop_source mid;observe.trace.stop=&mid;stopped=false;
 try{s.select_parallel(disjoint,[&](const Store::Row&){++rows;},1,mid.get_token());}catch(const std::runtime_error& e){stopped=std::string(e.what()).find("cancel")!=std::string::npos;}
 need(stopped&&rows==0&&observe.trace.count(Stage::Prepared)==2&&observe.trace.count(Stage::Empty)==0,"cancellation before exact empty short-circuit");}
#endif
 auto both=prelude(8);edge(both,0,p,1,8,false);edge(both,1,q,1,8,false);auto overlap=build(std::move(both));
#if defined(TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE) && defined(TRIPLEBIT_EXPERIMENTAL_BGP_CHUNK_ENVELOPE) && defined(TRIPLEBIT_EXPERIMENTAL_BGP_ENVELOPE_NOOP_BYPASS)
 {Observer observe;std::stop_source mid;observe.trace.stop=&mid;observe.trace.stop_on_bypass=true;stopped=false;rows=0;
 try{overlap.select_parallel(disjoint,[&](const Store::Row&){++rows;},1,mid.get_token());}catch(const std::runtime_error& e){stopped=std::string(e.what()).find("cancel")!=std::string::npos;}
 need(stopped&&rows==0&&observe.trace.count(Stage::Prepared)==2&&observe.trace.count(Stage::Restricted)==0&&observe.trace.count(Stage::NoopBypass)==1,"cancellation at no-op witness before first output");}
#endif
 bool threw=false;rows=0;try{overlap.select(disjoint,[&](const Store::Row&){++rows;throw std::logic_error("stop consumer");});}catch(const std::logic_error& e){threw=std::string(e.what())=="stop consumer";}
 need(threw&&rows==1,"no replay on consumer failure");
 std::stop_source midstream;rows=0;stopped=false;
 try{overlap.select_parallel(disjoint,[&](const Store::Row&){++rows;midstream.request_stop();},1,midstream.get_token());}
 catch(const std::runtime_error& e){stopped=std::string(e.what()).find("cancel")!=std::string::npos;}
 need(stopped&&rows==1,"midstream cancellation has no additional output or replay");
 const auto negative=[&](const std::string& sql,const Rows& want,unsigned workers=1){
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  Observer observe;
#endif
  Rows got;overlap.select_parallel(parse(sql),[&](const Store::Row& row){got.emplace_back(row[0]);},workers);
  need(sorted(got)==sorted(want),"negative exact bag");
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  need(observe.trace.used==0,"negative never admitted");
#endif
 };
 {Rows got;
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  Observer observe;
#endif
  overlap.profile_join(disjoint,Store::JoinAlgorithm::Merge,[&](const Store::Row& row){got.emplace_back(row[0]);});
  need(sorted(got)==sorted(expected(1,8)),"forced route unchanged");
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  need(observe.trace.used==0,"forced route never admitted");
#endif
 }
 negative("SELECT DISTINCT ?h WHERE { ?h <urn:bce:p> ?a . ?h <urn:bce:q> ?b . }",expected(1,8));
 negative("SELECT ?h WHERE { ?h <urn:bce:p> ?a . OPTIONAL { ?h <urn:bce:q> ?b . } }",expected(1,8));
 negative("SELECT ?h WHERE { ?h <urn:bce:p> <urn:bce:l0:1> . ?h <urn:bce:q> ?b . }",expected(1,1));
 negative("SELECT ?h WHERE { ?h <urn:bce:absent> ?a . ?h <urn:bce:q> ?b . }",{});
 negative(query(),expected(1,8),2);
 {Rows got;
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  Observer observe;
#endif
  overlap.select(parse(query()+" ORDER BY ?h"),[&](const Store::Row& row){got.emplace_back(row[0]);});
  need(got==sorted(expected(1,8)),"explicit ORDER BY exact sequence");
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  need(observe.trace.used==0,"ordered algebra never admitted");
#endif
 }
 {auto self=build(triple(hub(1),p,hub(1))+triple(hub(1),q,leaf(1,1)));Rows got;
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  Observer observe;
#endif
  self.select(parse("SELECT ?h WHERE { ?h <urn:bce:p> ?h . ?h <urn:bce:q> ?b . }"),[&](const Store::Row& row){got.emplace_back(row[0]);});need(got==expected(1,1),"repeated slot exact");
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
  need(observe.trace.used==0,"repeated slot never admitted");
#endif
 }
#ifdef TRIPLEBIT_EXPERIMENTAL_BGP_CHUNK_ENVELOPE
 {std::istringstream input(triple(hub(1),p,leaf(0,1)));
  auto graph=triplebit::detail::Graph::build(input);triplebit::detail::Graph::Cursor cursor;
  cursor.reset(graph,{0,std::numeric_limits<triplebit::Id>::max(),0},false);
  need(!cursor.prepare_hub_envelope(),"missing fixed bucket is exact empty");
  cursor.reset(graph,{0,graph.lookup(p),0},false);
  const auto bound=cursor.prepare_hub_envelope();need(bound&&bound->first==bound->second,"one actual bucket preflight");
  bool double_init=false;try{(void)cursor.prepare_hub_envelope();}catch(const std::logic_error&){double_init=true;}
  need(double_init,"double initialization rejected");
  need(cursor.restrict_hub_envelope(bound->first,std::numeric_limits<triplebit::Id>::max()),"max ID envelope safe");
  triplebit::detail::Triple row{};need(cursor.next(row)&&!cursor.next(row),"preinitialized cursor emits once");
 }
#endif
 std::cout<<"BCE cancellation and negative scopes exact\n";
}
void disk_and_generation(){
 auto d=prelude(8);edge(d,0,p,1,4,false);edge(d,1,q,5,8,false);
 const auto dir=std::filesystem::temp_directory_path()/("triplebit-bce-"+std::to_string(::getpid()));
 struct Cleanup{std::filesystem::path path;~Cleanup(){std::error_code ec;std::filesystem::remove_all(path,ec);}} cleanup{dir};
 need(std::filesystem::create_directory(dir),"fresh fixture directory");const auto path=dir/"graph.tb";
 auto built=build(d);built.save(path);auto old=Store::open(path);
 auto collect=[&](const Store& st){Rows a;st.select(parse(query()),[&](const Store::Row& row){a.emplace_back(row[0]);});return a;};
 need(collect(old).empty(),"old disjoint generation");
 std::istringstream insert(triple(hub(1),q,leaf(1,100)));
 need(Store::edit_snapshot(path,insert,Store::Edit::Insert)==1,"actual update");
 auto fresh=Store::open(path);need(collect(fresh)==expected(1,1)&&collect(old).empty(),"pinned old and fresh graph extrema");
 auto disk=Store::open_disk(path,4*1024*1024);
{
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
 Observer observe;
#endif
 need(collect(disk)==expected(1,1),"disk/WAL exact fallback");
#ifdef TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE
 need(observe.trace.used==0,"disk/WAL never admitted");
#endif
 }
 std::istringstream remove(triple(hub(1),q,leaf(1,100)));
 need(Store::edit_snapshot(path,remove,Store::Edit::Delete)==1,"actual delete");
 auto newest=Store::open(path);need(collect(newest).empty()&&collect(fresh)==expected(1,1),"contracted new extrema and pinned previous generation");
 std::cout<<"BCE generation and disk fallback exact\n";
}
}
int main(){try{basic_cases();witness_cases();two_overflow();denied_and_cancel();disk_and_generation();std::cout<<"BGP chunk envelope exact qualification passed (no latency assertion)\n";}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
