// Independent lexical set membership, raw resident cursor counts, and
// immutable eager/disk/WAL/update compatibility. No timing.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/apdr_test.hpp"
#include <stop_token>
#include "storage/memory_session.hpp"
#include <array>
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
namespace triplebit::detail {
// Existing private Graph friend used by decoder regression tests. Test-only
// access, never linked into product targets.
struct SwarDecodeTestAccess {
    static std::pair<std::size_t,std::size_t> key_range(Graph& g,Id p,Id key,bool os){
        const auto& b=g.buckets_.at(p);const auto& d=os?b.os:b.so;return d.chunk_range(key);
    }
    static bool compressed(Graph& g,Id term,bool os){
        const auto* p=g.posting(os?g.incoming_:g.outgoing_,term);
        return p!=nullptr&&!p->bits.empty();
    }
    static void layout(){
        std::cout<<"APDR_LAYOUT "<<sizeof(Graph::Block)<<' '<<alignof(Graph::Block)<<'\n';
    }
};
}
namespace {
using triplebit::Store;using triplebit::Query;using triplebit::Id;
using triplebit::detail::Graph;using triplebit::detail::SwarDecodeTestAccess;
using triplebit::detail::apdr_work;
using triplebit::detail::ApdrWork;
using Edge=std::array<std::string,3>;using Edges=std::vector<Edge>;using Rows=std::vector<std::vector<std::string>>;
const std::string p="<urn:apdr:p>",q="<urn:apdr:q>",s="<urn:apdr:subject>",o="<urn:apdr:object>",yes="<urn:apdr:yes>";
void need(bool x,const char* msg){if(!x)throw std::runtime_error(msg);}
std::string term(char role,unsigned i){return "<urn:apdr:"+std::string(1,role)+std::to_string(i)+">";}
std::string render(const Edges& e){std::string out;for(const auto& t:e)out+=t[0]+" "+t[1]+" "+t[2]+" .\n";return out;}
Graph internal(const Edges& e){std::istringstream in(render(e));return Graph::build(in);}
Store build(const Edges& e){std::istringstream in(render(e));return Store::build(in);}
Query parse(std::string text){std::istringstream in(std::move(text));return triplebit::parse_query(in);}
std::string where(const Edge& e){return "{ "+e[0]+" "+e[1]+" "+e[2]+" . }";}
bool oracle(const Edges& e,const Edge& t){return std::set<Edge>(e.begin(),e.end()).contains(t);}
Edges hubs(bool os,bool found,bool early=false,unsigned d=4096){
 Edges e;
 if(early)e.push_back({s,q,o});
 const auto outgoing=[&](unsigned n){for(unsigned i=0;i<n;++i)e.push_back({s,p,term('o',i)});};
 const auto incoming=[&](unsigned n){for(unsigned i=0;i<n;++i)e.push_back({term('s',i),p,o});};
 if(os){incoming(d);outgoing(d+d/2);}else{outgoing(d);incoming(d+d/2);}
 if(found)e.push_back({s,p,o});
 if(!early)e.push_back({s,q,o});
 if(found)e.push_back({s,p,o}); // duplicate input RDF, exact set semantics.
 return e;
}
void public_membership(const Store& g,const Edge& t,bool exists){
 need(g.ask(parse("ASK WHERE "+where(t)))==exists,"exact ASK truth");
 Rows rows;g.select(parse("SELECT ("+yes+" AS ?x) WHERE "+where(t)),[&](const Store::Row& v){rows.emplace_back(v.begin(),v.end());});
 need(rows==(exists?Rows{{yes}}:Rows{}),"exact SELECT IRI bag");
 Rows joined;g.select(parse("SELECT ?s ?o WHERE { VALUES ?s { "+t[0]+" } VALUES ?o { "+t[2]+" } ?s "+t[1]+" ?o . }"),[&](const Store::Row& v){joined.emplace_back(v.begin(),v.end());});
 need(joined==(exists?Rows{{t[0],t[2]}}:Rows{}),"exact bound join bag");
}
void high_profile(const Store& g,const Edge& t){
 Rows rows;const auto profile=g.profile(parse("SELECT ("+yes+" AS ?x) WHERE "+where(t)),[&](const Store::Row& v){rows.emplace_back(v.begin(),v.end());});
 need(rows==Rows{{yes}}&&profile.output_rows==1,"exact resident retained high hub profile");
 need(profile.algebra.scans.chunks>=4,"ordinary retained/eager high hub range");
}
#ifdef TRIPLEBIT_PRIVATE_ALREADY_PAID_DEGREE_REJECT
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
void work_receipt(std::string_view label,const ApdrWork& w,const triplebit::QueryProfile::Scan& stats){
 std::cout<<"APDR_COUNTS "<<label<<' '<<w.orientations<<' '<<w.subject_degrees<<' '<<w.object_degrees<<' '<<w.intersection_degrees<<' '<<w.rejects<<' '<<w.ranges<<' '<<w.block_headers<<' '<<w.segment_headers<<' '<<stats.opens<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<' '<<stats.rows<<'\n';
}
void fixed_work(const ApdrWork& w,bool absent, std::string_view label,const triplebit::QueryProfile::Scan& stats){
 need(w.orientations==1&&w.subject_degrees==1&&w.object_degrees==1&&w.intersection_degrees==0,"exact already-paid orientation degrees");
 const bool reject=enabled&&absent;
 need(w.rejects==unsigned(reject)&&w.ranges==unsigned(!reject),"exact fixed candidate admission");
 if(reject)need(w.block_headers==0&&w.segment_headers==0&&stats.chunks==0&&stats.decoded_bytes==0&&stats.rows==0,"no physical range/row work after exact reject");
 work_receipt(label,w,stats);
}
void cursor_case(Graph& g,const Edge& t,bool os,bool exists,bool unavailable=false){
 const auto si=g.lookup(t[0]),pi=g.lookup(t[1]),oi=g.lookup(t[2]);need(si&&pi&&oi,"known exact IDs");
 const auto [a,b]=SwarDecodeTestAccess::key_range(g,pi,os?oi:si,os);need(a<=b,"ordinary key range");
 apdr_work={};triplebit::QueryProfile::Scan stats;Graph::Cursor cursor;cursor.reset(g,{si,pi,oi},false,&stats);
 triplebit::detail::Triple edge;unsigned matches=0;
 while(cursor.next(edge)){need(edge==triplebit::detail::Triple{si,pi,oi},"exact returned pair");++matches;}
 need(matches==unsigned(exists)&&stats.rows==matches&&stats.opens==1,"exact cursor membership");
 const auto work=apdr_work; fixed_work(work,false,os?"hub-os":"hub-so",stats);
 Graph::Cursor plan_cursor;plan_cursor.reset(g,{si,pi,oi});const auto plan=std::move(plan_cursor).describe();
 need((os?plan.so_chunks:plan.os_chunks)==0&&stats.chunks==(os?plan.os_chunks:plan.so_chunks),"actual orientation and full chunk count");
 (void)unavailable;need(stats.chunks==b-a,"OFF original key-only range");
 if(b-a>1)std::cout<<"APDR_WORK "<<(os?"OS":"SO")<<' '<<unsigned(exists)<<' '<<unsigned(unavailable)<<' '<<b-a<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<'\n';
}
// Range-first controls: exact direct pairs, including empty ranges, one
// block and two naturally split blocks. Public lexical oracle is independent.
void refined_point(Graph& g,const Edges& e,const Edge& t,bool os,unsigned span,
                   std::string_view label){
 const auto si=g.lookup(t[0]),pi=g.lookup(t[1]),oi=g.lookup(t[2]);
 need(si&&pi&&oi,"known endpoint and predicate IDs");
 const auto [first,last]=SwarDecodeTestAccess::key_range(g,pi,os?oi:si,os);
 need(first<=last&&last-first==span,"exact ordinary range span");
 const bool exists=oracle(e,t);
 const auto unique=std::set<Edge>(e.begin(),e.end());
 const auto sd=std::count_if(unique.begin(),unique.end(),[&](const Edge& v){return v[0]==t[0]&&v[1]==t[1];});
 const auto od=std::count_if(unique.begin(),unique.end(),[&](const Edge& v){return v[2]==t[2]&&v[1]==t[1];});
 const bool absent=sd==0||od==0;
 apdr_work={};
 triplebit::QueryProfile::Scan stats;Graph::Cursor cur;cur.reset(g,{si,pi,oi},false,&stats);
 triplebit::detail::Triple row;unsigned matches=0;
 while(cur.next(row)){need(row==triplebit::detail::Triple{si,pi,oi},"refined exact point");++matches;}
 need(matches==unsigned(exists)&&stats.rows==matches&&stats.opens==1,"refined exact membership");
 const auto work=apdr_work;fixed_work(work,absent,label,stats);
 if(label=="tiny-miss")need(work.block_headers==(enabled?0:2),"exact prior tiny miss header comparisons");
 apdr_work={};Graph::Cursor plan_cursor;plan_cursor.reset(g,{si,pi,oi});const auto plan=std::move(plan_cursor).describe();
 const auto planwork=apdr_work;
 need((os?plan.so_chunks:plan.os_chunks)==0&&stats.chunks==(os?plan.os_chunks:plan.so_chunks),"refined orientation");
 need(planwork.rejects==work.rejects&&planwork.ranges==work.ranges&&planwork.block_headers==work.block_headers,"exact describe range work");
 need(stats.chunks==(enabled&&absent?0:span),"exact admitted versus ordinary span");
 // A consumed fixed bucket remains exhausted until reset; no hidden new work.
 const auto exhausted=apdr_work;need(!cur.next(row)&&!cur.next(row),"repeat consumed cursor exhaustion");
 need(apdr_work.ranges==exhausted.ranges&&apdr_work.orientations==exhausted.orientations,"exhausted cursor no new work");
 public_membership(build(e),t,exists);
 std::cout<<"APDR_RANGE "<<label<<' '<<(os?"OS":"SO")<<' '<<unsigned(exists)<<' '<<span<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<'\n';
}
// Independent lexical set bag and exact physical range for one endpoint,
// or completely unbound scans. This includes broad adversarial spans.
void refined_scan(Graph& g,const Edges& e,bool os,bool full,std::string_view label){
 const auto pi=g.lookup(p),ep=g.lookup(os?o:s);need(pi&&ep,"known scan keys");
 const triplebit::detail::Triple filter=full?triplebit::detail::Triple{0,pi,0}:
     os?triplebit::detail::Triple{0,pi,ep}:triplebit::detail::Triple{ep,pi,0};
 std::set<Edge> expected;for(const auto& t:e)if(t[1]==p&&(full||(os?t[2]==o:t[0]==s)))expected.insert(t);
 const auto range=SwarDecodeTestAccess::key_range(g,pi,ep,os);
 apdr_work={};triplebit::QueryProfile::Scan stats;Graph::Cursor cur;cur.reset(g,filter,os,&stats);
 std::set<Edge> got;triplebit::detail::Triple row;
 while(cur.next(row)){
  Edge lexical{std::string(g.term(row[0])),std::string(g.term(row[1])),std::string(g.term(row[2]))};
  need(got.insert(std::move(lexical)).second,"exact unique scan RDF");
 }
 need(got==expected&&stats.rows==expected.size()&&stats.opens==1,"exact single-bound/full scan bag");
 need(apdr_work.rejects==0&&apdr_work.orientations==0&&apdr_work.ranges==unsigned(!full),"single/full untouched");work_receipt(label,apdr_work,stats);
 const auto p_rows=std::count_if(expected.begin(),expected.end(),[&](const Edge& t){return t[1]==p;});
 const auto span=full?(static_cast<std::size_t>(p_rows)+1023)/1024:range.second-range.first;
 Graph::Cursor pc;pc.reset(g,filter,os);const auto plan=std::move(pc).describe();
 need(stats.chunks==span&&(os?plan.so_chunks:plan.os_chunks)==0&&stats.chunks==(os?plan.os_chunks:plan.so_chunks),"unchanged non-target chunk span");
 std::cout<<"APDR_SCAN "<<label<<' '<<(os?"OS":"SO")<<' '<<span<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<' '<<stats.rows<<'\n';
}
int run(){
 SwarDecodeTestAccess::layout();unsigned cases=0;
 const Edge target{s,p,o};
 for(bool os:{false,true})for(bool found:{false,true})for(bool early:{false,true}){
  auto e=hubs(os,found,early);need(oracle(e,target)==found,"independent exact hub membership");
  auto g=internal(e);
  cursor_case(g,target,os,found);++cases;
  public_membership(build(e),target,found);++cases;
 }
 // A low one-block primary range is unchanged.
 Edges tiny{{s,p,o},{s,p,term('o',0)},{term('s',0),p,o}};
 auto tg=internal(tiny);cursor_case(tg,target,false,true);++cases;
 // Original actual long control fixtures 9/10, 11 and 12; add
 // independent boundaries for both orientations and broad ordinary scans.
 Edges tiny_actual{{s,p,o},{s,p,term('o',0)},{term('s',0),p,o},{term('s',0),q,term('o',0)}};
 auto ta=internal(tiny_actual);
 refined_point(ta,tiny_actual,target,false,1,"tiny-hit");
 refined_point(ta,tiny_actual,Edge{s,q,o},false,0,"tiny-miss");
 refined_scan(ta,tiny_actual,false,false,"tiny-single");
 {Rows got;auto pub=build(tiny_actual);pub.select(parse("SELECT ?o WHERE "+where({s,p,"?o"})),[&](const Store::Row& r){got.emplace_back(r.begin(),r.end());});
 Rows expected;for(const auto& t:std::set<Edge>(tiny_actual.begin(),tiny_actual.end()))if(t[0]==s&&t[1]==p)expected.push_back({t[2]});
 std::sort(got.begin(),got.end());need(got==expected,"exact original tiny single-bound public bag");}
 // Full scan across the fixed p bucket; the original all-predicate public
 // full scan is tested separately with an exact lexical set below.
 refined_scan(ta,tiny_actual,false,true,"tiny-full");
 {Rows got;auto pub=build(tiny_actual);pub.select(parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"),[&](const Store::Row& r){got.emplace_back(r.begin(),r.end());});
 Rows expected;for(const auto& t:std::set<Edge>(tiny_actual.begin(),tiny_actual.end()))expected.emplace_back(t.begin(),t.end());
 std::sort(got.begin(),got.end());need(got==expected,"exact original all-predicate tiny full bag");}
 for(bool os:{false,true}){
  for(bool found:{false,true})for(bool early:{false,true}){
   auto e=hubs(os,found,early,1025);auto g=internal(e);
   refined_point(g,e,target,os,2,early?"two-early":"two-late");
  }
  for(bool found:{false,true}){
   auto e=hubs(os,found,true,3);auto g=internal(e);
   refined_point(g,e,target,os,1,"one");
  }
  // One known target with zero primary span and deliberately different
  // predicate IDs. Make OS win by retaining subject degree>object degree
  // in q while target object is below every q object (its q degree zero).
  Edges empty{{s,p,o},{s,q,term('o',1)},{s,q,term('o',2)}};
  if(!os)empty={{s,p,o},{term('s',1),q,o},{term('s',2),q,o}};
  auto eg=internal(empty);refined_point(eg,empty,Edge{s,q,o},os,0,"empty");
  auto e=hubs(os,true,true,4096);auto g=internal(e);
  refined_scan(g,e,os,false,"wide-single");refined_scan(g,e,os,true,"wide-full");
 }
 std::cout<<"APDR_RANGE_CONTROLS PASS 22 exact groups\n";
 // WAH on both endpoint postings, both zero q degrees. ID order puts s/o
 // between q's two sorted keys and values; legacy q range may contain an
 // actual candidate despite negative endpoint degree.
 Edges wah{{term('a',0),q,term('b',0)},{s,p,o}};
 for(unsigned i=0;i<80;++i)wah.push_back({s,term('r',i),o});
 wah.push_back({term('a',1),q,term('b',1)});
 auto wg=internal(wah);const auto ws=wg.lookup(s),wo=wg.lookup(o),wp=wg.lookup(p),wq=wg.lookup(q);
 need(SwarDecodeTestAccess::compressed(wg,ws,false)&&SwarDecodeTestAccess::compressed(wg,wo,true),"actual WAH endpoint representation");
 refined_point(wg,wah,Edge{s,q,o},false,1,"wah-negative-candidate");
 refined_point(wg,wah,Edge{s,p,o},false,1,"wah-positive");
 Graph::Cursor reused;triplebit::detail::Triple row;
 apdr_work={};triplebit::QueryProfile::Scan work;reused.reset(wg,{ws,wq,wo},false,&work);
 need(!reused.next(row)&&!reused.next(row),"exact WAH negative repeated first reset");
 fixed_work(apdr_work,true,"reuse-negative",work);
 apdr_work={};work={};reused.reset(wg,{ws,wp,wo},false,&work);
 need(reused.next(row)&&row==triplebit::detail::Triple{ws,wp,wo}&&!reused.next(row),"same cursor positive reset");
 fixed_work(apdr_work,false,"reuse-positive",work);
 apdr_work={};work={};reused.reset(wg,{ws,0,wo},false,&work);
 std::set<Id> ids;while(reused.next(row))need(row[0]==ws&&row[2]==wo&&ids.insert(row[1]).second,"exact variable predicate row");
 std::set<Id> want;for(const auto& t:wah)if(t[0]==s&&t[2]==o)want.insert(wg.lookup(t[1]));
 need(ids==want&&apdr_work.rejects==0&&apdr_work.orientations==want.size()&&apdr_work.ranges==want.size(),"variable predicate continues every intersection");
 work_receipt("variable-predicate",apdr_work,work);
 // Known terms in other positions but no requested bucket/endpoint posting.
 for(const auto filter:{triplebit::detail::Triple{ws,ws,wo},triplebit::detail::Triple{wp,wp,wo},triplebit::detail::Triple{ws,wp,wp}}){
  apdr_work={};work={};reused.reset(wg,filter,false,&work);
  need(!reused.next(row)&&apdr_work.orientations==0&&apdr_work.ranges==0&&apdr_work.rejects==0,"missing predicate or endpoint unchanged");
  work_receipt("missing-posting",apdr_work,work);
 }
 auto wpub=build(wah);public_membership(wpub,{s,"<urn:apdr:unknown>",o},false);
 {std::stop_source stop;stop.request_stop();unsigned rows=0;bool cancelled=false;
  try{wpub.profile(parse("SELECT ?p WHERE { "+s+" ?p "+o+" . }"),[&](const Store::Row&){++rows;},1,stop.get_token());}
  catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
  need(cancelled&&rows==0,"pre-cancel exact no output");}
 {std::stop_source stop;unsigned rows=0;bool cancelled=false;
  try{wpub.profile(parse("SELECT ?p WHERE { "+s+" ?p "+o+" . }"),[&](const Store::Row&){++rows;stop.request_stop();},1,stop.get_token());}
  catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
  need(cancelled&&rows==1,"cooperative cancellation after first emitted row");}

 // Exact eager snapshot and bulk/disk/WAL overlay semantics.
 const auto dir=std::filesystem::temp_directory_path()/("triplebit-apdr-"+std::to_string(std::random_device{}()));
 need(std::filesystem::create_directory(dir),"fresh scratch");
 struct Clean{std::filesystem::path p;~Clean(){std::error_code e;std::filesystem::remove_all(p,e);}}clean{dir};
 auto e=hubs(false,true);auto g=build(e);const auto path=dir/"eager.tb";g.save(path);
 {auto eager=Store::open(path);public_membership(eager,target,true);high_profile(eager,target);}++cases;
 public_membership(Store::open_disk(path,2*1024*1024),target,true);++cases;
 std::istringstream delete_row(s+" "+p+" "+o+" .\n"),empty("");
 const auto receipt=Store::update_snapshot(path,delete_row,empty,2*1024*1024);
 need(receipt.deleted==1&&receipt.inserted==0,"exact WAL deletion receipt");
 public_membership(Store::open(path),target,false);++cases;
 public_membership(Store::open_disk(path,2*1024*1024),target,false);++cases;
 const auto bulk=dir/"bulk.tb";std::istringstream bulk_input(render(e));
 need(Store::build_snapshot(bulk_input,bulk,2*1024*1024)==std::set<Edge>(e.begin(),e.end()).size(),"exact bulk row count");
 {auto eager=Store::open(bulk);public_membership(eager,target,true);high_profile(eager,target);}public_membership(Store::open_disk(bulk,2*1024*1024),target,true);++cases;
 // Existing repository's pinned actual v1/v2/v3 historical fixture bytes.
 const std::array<std::string,3> legacy{
   "5452495042495401040000000100000007000000000000003c75726e3a613e07000000000000003c75726e3a703e07000000000000003c75726e3a623e07000000000000003c75726e3a633e0200000002000000000000000400000001840481b08786e3",
   "5452495042495402040000000100000007000000000000003c75726e3a613e07000000000000003c75726e3a703e07000000000000003c75726e3a623e07000000000000003c75726e3a633e02000000020000000000000004000000018404810400000083038302997b6640",
   "545249504249540304000000010000000000000000073c75726e3a613e00073c75726e3a703e00073c75726e3a623e00073c75726e3a633e020000000200000000000000040000000184048104000000830383020c9f4a0a"};
 for(unsigned i=0;i<legacy.size();++i){
  auto file=dir/("legacy"+std::to_string(i)+".tb");
  std::ofstream out(file,std::ios::binary);
  for(std::size_t j=0;j<legacy[i].size();j+=2)out.put(static_cast<char>(std::stoul(legacy[i].substr(j,2),nullptr,16)));
  out.close();need(bool(out),"exact legacy fixture write");
  auto loaded=Store::open(file);
  public_membership(loaded,Edge{"<urn:a>","<urn:p>","<urn:b>"},true);
  public_membership(loaded,Edge{"<urn:c>","<urn:p>","<urn:b>"},true);
  public_membership(loaded,Edge{"<urn:a>","<urn:p>","<urn:c>"},false);++cases;
 }
 // Existing dictionary B1/P1 rank-local swap in the first compressed block,
 // with a multi-block high-hub bucket also present. Old reader pin unchanged.
 Edges data;for(unsigned i=0;i<8192;++i)data.push_back({term('a',i),p,term('b',i)});
 auto extra=hubs(false,true);data.insert(data.end(),extra.begin(),extra.end());
 auto original=build(data);
 const Edge old_edge{term('a',4),p,term('b',4)},new_edge{term('a',4),p,term('b',5)},seed_edge{term('a',0),p,term('b',1)};
 const auto request=[&](const Store& base,const std::string& text){std::istringstream in(text);return triplebit::experimental::MemorySession::stage(base,in,{});};
 const auto insert=[&](const Edge& t){return "INSERT DATA "+where(t);};
 const auto remove=[&](const Edge& t){return "DELETE DATA "+where(t);};
 auto seeded=request(original,insert(seed_edge));need(seeded.changes.inserted==1,"seed insert");
 auto restored=request(seeded.store,remove(seed_edge));need(restored.changes.deleted==1,"seed delete");
 const auto pinned=restored.store;
 auto changed=request(pinned,remove(old_edge)+"; "+insert(new_edge));
 need(changed.changes.deleted==1&&changed.changes.inserted==1,"exact local swap receipt");
 public_membership(pinned,old_edge,true);public_membership(pinned,new_edge,false);
 public_membership(changed.store,old_edge,false);public_membership(changed.store,new_edge,true);
 public_membership(pinned,target,true);public_membership(changed.store,target,true);high_profile(pinned,target);high_profile(changed.store,target);++cases;
 // The exact singleton-predicate endpoint delta uses existing dictionary IDs.
 // Retain object b4 as a subject, so old lexical ID still exists after swap.
 Edges single;for(unsigned i=0;i<8192;++i)single.push_back({term('a',i),p,term('b',i)});
 single.push_back({term('b',4),p,term('b',0)});
 auto one=build(single);
 auto one_seeded=request(one,insert(seed_edge));need(one_seeded.changes.inserted==1,"single predicate seed exact receipt");
 auto one_restored=request(one_seeded.store,remove(seed_edge));need(one_restored.changes.deleted==1,"single predicate restore exact receipt");
 auto old_pin=one_restored.store;
 auto one_change=request(old_pin,remove(old_edge)+"; "+insert(new_edge));
 need(one_change.changes.deleted==1&&one_change.changes.inserted==1,"exact singleton swap receipt");
 public_membership(old_pin,old_edge,true);public_membership(old_pin,new_edge,false);
 public_membership(one_change.store,old_edge,false);public_membership(one_change.store,new_edge,true);
 // All profile rows are exact; explain is invoked but no planner strategy
 // claim is inferred from algebra's different public plan contract.
 {Rows rows;auto query=parse("SELECT ("+yes+" AS ?x) WHERE "+where({s,q,o}));
  const auto plan=wpub.explain(query);(void)plan;
  const auto profile=wpub.profile(query,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
  need(rows.empty()&&profile.output_rows==0,"exact public EXPLAIN/Profile result semantics");}
 std::cout<<"APDR_EXTRA PASS compressed reuse variable missing cancellation singleton pin\n";
 std::cout<<"APDR_ORACLE PASS "<<cases<<" exact groups\n";return 0;
}
}
int main(){try{return run();}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
