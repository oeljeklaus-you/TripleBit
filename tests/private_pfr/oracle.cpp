// Independent lexical set membership, raw resident cursor counts, and
// immutable eager/disk/WAL/update compatibility. No timing.
#include <triplebit.hpp>
#include "storage/graph.hpp"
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
    static void layout(){
#ifdef TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING
        static_assert(sizeof(Graph::Block)==sizeof(Graph::LegacyBlockLayout));
        static_assert(alignof(Graph::Block)==alignof(Graph::LegacyBlockLayout));
#endif
        std::cout<<"PFR_LAYOUT "<<sizeof(Graph::Block)<<' '<<alignof(Graph::Block)<<'\n';
    }
#ifdef TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING
    static void unavailable(Graph& g,Id p,bool os){
        auto& b=g.buckets_.at(p);auto& d=os?b.os:b.so;
        if(d.blocks.size()<2||!d.blocks.front().pair_fences_complete)throw std::runtime_error("initial complete proof");
        d.blocks[d.blocks.size()/2].last_value=0;d.build_index();
        if(d.blocks.front().pair_fences_complete)throw std::runtime_error("missing fence must disable whole direction");
    }
    static void exact_fences(const Graph& g){
        for(const auto& [p,b]:g.buckets_){(void)p;for(const auto* d:{&b.so,&b.os}){
            Pair prev{};
            for(const auto& block:d->blocks){
                std::size_t off=0;Pair actual{};
                for(std::size_t i=0;i<block.size;++i){actual=block.decode(off);if(!(prev<actual))throw std::runtime_error("strict pairs");prev=actual;}
                if(off!=block.bytes.size()||actual!=Pair{block.max_key,block.last_value})throw std::runtime_error("last pair fence mismatch");
            }
            if(d->blocks.size()>1&&!d->blocks.front().pair_fences_complete)throw std::runtime_error("complete direction proof missing");
        }}
    }
#endif
};
}
namespace {
using triplebit::Store;using triplebit::Query;using triplebit::Id;
using triplebit::detail::Graph;using triplebit::detail::SwarDecodeTestAccess;
using Edge=std::array<std::string,3>;using Edges=std::vector<Edge>;using Rows=std::vector<std::vector<std::string>>;
const std::string p="<urn:pfr:p>",q="<urn:pfr:q>",s="<urn:pfr:subject>",o="<urn:pfr:object>",yes="<urn:pfr:yes>";
void need(bool x,const char* msg){if(!x)throw std::runtime_error(msg);}
std::string term(char role,unsigned i){return "<urn:pfr:"+std::string(1,role)+std::to_string(i)+">";}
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
#ifdef TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING
 need(profile.algebra.scans.chunks==1,"exact retained/eager high hub pair-fence proof");
#else
 need(profile.algebra.scans.chunks>=4,"ordinary retained/eager high hub range");
#endif
}
void cursor_case(Graph& g,const Edge& t,bool os,bool exists,bool unavailable=false){
 const auto si=g.lookup(t[0]),pi=g.lookup(t[1]),oi=g.lookup(t[2]);need(si&&pi&&oi,"known exact IDs");
 const auto [a,b]=SwarDecodeTestAccess::key_range(g,pi,os?oi:si,os);need(a<=b,"ordinary key range");
 triplebit::QueryProfile::Scan stats;Graph::Cursor cursor;cursor.reset(g,{si,pi,oi},false,&stats);
 triplebit::detail::Triple edge;unsigned matches=0;
 while(cursor.next(edge)){need(edge==triplebit::detail::Triple{si,pi,oi},"exact returned pair");++matches;}
 need(matches==unsigned(exists)&&stats.rows==matches&&stats.opens==1,"exact cursor membership");
 Graph::Cursor plan_cursor;plan_cursor.reset(g,{si,pi,oi});const auto plan=std::move(plan_cursor).describe();
 need((os?plan.so_chunks:plan.os_chunks)==0&&stats.chunks==(os?plan.os_chunks:plan.so_chunks),"actual orientation and full chunk count");
#ifdef TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING
 if(!unavailable&&b-a>1){need(stats.chunks<=1,"pair fence at most one candidate");if(exists)need(stats.chunks==1,"positive pair candidate");}
 else need(stats.chunks==b-a,"ordinary/unavailable chunk range");
#else
 (void)unavailable;need(stats.chunks==b-a,"OFF original key-only range");
#endif
 if(b-a>1)std::cout<<"PFR_WORK "<<(os?"OS":"SO")<<' '<<unsigned(exists)<<' '<<unsigned(unavailable)<<' '<<b-a<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<'\n';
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
 triplebit::QueryProfile::Scan stats;Graph::Cursor cur;cur.reset(g,{si,pi,oi},false,&stats);
 triplebit::detail::Triple row;unsigned matches=0;
 while(cur.next(row)){need(row==triplebit::detail::Triple{si,pi,oi},"refined exact point");++matches;}
 need(matches==unsigned(exists)&&stats.rows==matches&&stats.opens==1,"refined exact membership");
 Graph::Cursor plan_cursor;plan_cursor.reset(g,{si,pi,oi});const auto plan=std::move(plan_cursor).describe();
 need((os?plan.so_chunks:plan.os_chunks)==0&&stats.chunks==(os?plan.os_chunks:plan.so_chunks),"refined orientation");
#ifdef TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING
 need(span<=1?stats.chunks==span:stats.chunks<=1&&(!exists||stats.chunks==1),"refined exact admissible chunks");
#else
 need(stats.chunks==span,"refined OFF exact ordinary span");
#endif
 public_membership(build(e),t,exists);
 std::cout<<"PFR_RANGE "<<label<<' '<<(os?"OS":"SO")<<' '<<unsigned(exists)<<' '<<span<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<'\n';
}
// Independent lexical set bag and exact physical range for one endpoint,
// or completely unbound scans. This includes broad adversarial spans.
void refined_scan(Graph& g,const Edges& e,bool os,bool full,std::string_view label){
 const auto pi=g.lookup(p),ep=g.lookup(os?o:s);need(pi&&ep,"known scan keys");
 const triplebit::detail::Triple filter=full?triplebit::detail::Triple{0,pi,0}:
     os?triplebit::detail::Triple{0,pi,ep}:triplebit::detail::Triple{ep,pi,0};
 std::set<Edge> expected;for(const auto& t:e)if(t[1]==p&&(full||(os?t[2]==o:t[0]==s)))expected.insert(t);
 const auto range=SwarDecodeTestAccess::key_range(g,pi,ep,os);
 triplebit::QueryProfile::Scan stats;Graph::Cursor cur;cur.reset(g,filter,os,&stats);
 std::set<Edge> got;triplebit::detail::Triple row;
 while(cur.next(row)){
  Edge lexical{std::string(g.term(row[0])),std::string(g.term(row[1])),std::string(g.term(row[2]))};
  need(got.insert(std::move(lexical)).second,"exact unique scan RDF");
 }
 need(got==expected&&stats.rows==expected.size()&&stats.opens==1,"exact single-bound/full scan bag");
 const auto p_rows=std::count_if(expected.begin(),expected.end(),[&](const Edge& t){return t[1]==p;});
 const auto span=full?(static_cast<std::size_t>(p_rows)+1023)/1024:range.second-range.first;
 Graph::Cursor pc;pc.reset(g,filter,os);const auto plan=std::move(pc).describe();
 need(stats.chunks==span&&(os?plan.so_chunks:plan.os_chunks)==0&&stats.chunks==(os?plan.os_chunks:plan.so_chunks),"unchanged non-target chunk span");
 std::cout<<"PFR_SCAN "<<label<<' '<<(os?"OS":"SO")<<' '<<span<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<' '<<stats.rows<<'\n';
}
int run(){
 SwarDecodeTestAccess::layout();unsigned cases=0;
 const Edge target{s,p,o};
 for(bool os:{false,true})for(bool found:{false,true})for(bool early:{false,true}){
  auto e=hubs(os,found,early);need(oracle(e,target)==found,"independent exact hub membership");
  auto g=internal(e);
#ifdef TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING
  SwarDecodeTestAccess::exact_fences(g);
#endif
  cursor_case(g,target,os,found);++cases;
  public_membership(build(e),target,found);++cases;
#ifdef TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING
  SwarDecodeTestAccess::unavailable(g,g.lookup(p),os);
  cursor_case(g,target,os,found,true);
#endif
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
 std::cout<<"PFR_RANGE_CONTROLS PASS 22 exact groups\n";
 // Exact eager snapshot and bulk/disk/WAL overlay semantics.
 const auto dir=std::filesystem::temp_directory_path()/("triplebit-pfr-"+std::to_string(std::random_device{}()));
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
 std::cout<<"PFR_ORACLE PASS "<<cases<<" exact groups\n";return 0;
}
}
int main(){try{return run();}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
