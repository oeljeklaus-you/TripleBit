// Prospective test-only source. No compiled or executed claim.
#include "triplebit.hpp"
#ifdef REG_FOCUSED_DIAG
#include "reg_test.hpp"
#endif
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
using triplebit::Store; using triplebit::Query; using triplebit::Dataset;
using U=std::uint64_t;
using Row=std::vector<std::string>;
using Rows=std::vector<Row>;
static void req(bool b,const char* why){if(!b)throw std::logic_error(why);}
static const std::string p="<urn:reg:p>", primer="<urn:reg:primer>";
static std::string iri(std::string_view prefix,U n){return "<urn:r:"+std::string(prefix)+std::to_string(n)+">";}
static std::string typed(U n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
static std::string key(std::string_view s){std::string k;for(unsigned i=0;i<8;++i)k+=char(U(s.size())>>(8*i));k+=s;return k;}
static Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
static std::string pattern(){return "?s "+p+" ?o";}
static std::string query(bool os,bool reverse=false){auto g=os?"?o":"?s";return "SELECT "+std::string(reverse?"(COUNT(*) AS ?n) ":"") +g+(reverse?"":" (COUNT(*) AS ?n)")+" WHERE {"+pattern()+"} GROUP BY "+g;}
static Query direct(bool os,bool reverse=false){Query q; q.patterns.push_back({{true,"s"},{false,p},{true,"o"}});std::string g=os?"o":"s";q.group_by={g};q.projection=reverse?std::vector<std::string>{"n",g}:std::vector<std::string>{g,"n"};Query::Aggregate a{};a.kind=Query::Aggregate::Kind::Count;a.star=true;a.alias="n";q.aggregates.push_back(a);return q;}
struct Spec { std::string name; std::vector<U> degrees; U n,b,u,h; bool admit; int orientations; };
static std::vector<Spec> specs(){
 auto repeated=[](U n,U d){return std::vector<U>(n,d);};
 auto r257=repeated(255,16);r257.push_back(15);r257.push_back(1);
 return {
 {"hom8192",{2048,2048,2048,2048},8192,8,4,8192,true,3},
 {"cross8192",{1025,3071,4096},8192,8,3,7168,true,3},
 {"boundary4096",{1023,1024,1025,1024},4096,4,4,2048,true,3},
 {"mixed8192",repeated(32,256),8192,8,32,0,true,3},
 {"tiny4095",{4095},4095,4,1,4095,false,1},
 {"threshold4096",{4096},4096,4,1,4096,true,3},
 {"ratio256",repeated(256,16),4096,4,256,0,true,1},
 {"ratio257",r257,4096,4,257,0,false,1},
 {"hard512",repeated(512,16),8192,8,512,0,true,1},
 {"hard513",repeated(513,16),8208,9,513,16,false,1},
 {"gap",{1023,3073},4096,4,1024,3072,false,1},
 {"long_late",{4095,1},4096,4,2,3072,true,2},
 {"blank_late",{4095,1},4096,4,2,3072,true,2},
 {"rdf_aliases",repeated(8,512),4096,4,8,0,true,2},
 {"length_order",{4092,1,1,1,1},4096,4,5,3072,true,2},
 {"opposite_blank_literal",{4096},4096,4,1,4096,true,1}};
}
struct Fixture{
 std::string raw; std::vector<std::pair<std::string,std::string>> edges;
 std::vector<std::string> groups; U primers=0;
};
static Fixture generate(const Spec& s,bool os){
 Fixture f;std::ostringstream out;
 auto line=[&](const std::string&a,const std::string&pred,const std::string&b){out<<a<<' '<<pred<<' '<<b<<" .\n";};
 for(U i=0;i<s.degrees.size();++i)f.groups.push_back(iri("g",i));
 if(s.name=="long_late")f.groups[1]="\""+std::string(70000,'x')+"\"";
 if(s.name=="blank_late")f.groups[1]="_:regblank";
 if(s.name=="rdf_aliases")f.groups={"\"x\"","\"x\"@en","\"01\"^^<http://www.w3.org/2001/XMLSchema#integer>","\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>","\"1\"^^<http://www.w3.org/2001/XMLSchema#decimal>","\"x\"@fr","\"X\"","\"\xc3\xa9\""};
 if(s.name=="length_order") f.groups={"\"m\"","\""+std::string(253,'a')+"\"","\""+std::string(254,'b')+"\"","\""+std::string(254,'c')+"\"","\""+std::string(253,'y')+"\xc3\xa9\""};
 for(U i=0;i<f.groups.size();++i){
  if(s.name=="gap"&&i==1)for(U j=0;j<1999;++j){line("<urn:r:anchor>",primer,iri("fill",j));++f.primers;}
  line("<urn:r:anchor>",primer,f.groups[i]);++f.primers;
 }
 U leaf=0;
 for(U i=0;i<s.degrees.size();++i)for(U j=0;j<s.degrees[i];++j){
  auto x=iri("leaf",leaf++);
  if(s.name=="opposite_blank_literal"&&j==0)x="_:opposite";
  if(s.name=="opposite_blank_literal"&&j==1)x=typed(123);
  std::string a=os?x:f.groups[i], b=os?f.groups[i]:x;
  line(a,p,b);f.edges.emplace_back(a,b);
  if(s.name=="rdf_aliases"&&j==0){
   if(i==0){line(a,p,b);line(a,p,"\"x\"^^<http://www.w3.org/2001/XMLSchema#string>");line(a,p,"\"\\u0078\"");}
   if(i==1)line(a,p,"\"x\"@EN");
   if(i==7)line(a,p,"\"\\u00E9\"");
  }
 }
 f.raw=out.str();req(f.edges.size()==s.n&&f.raw.size()<2*1024*1024,"fixture cap/count");
 req(std::set(f.edges.begin(),f.edges.end()).size()==s.n,"canonical edge uniqueness");
 return f;
}
static Store build(const Fixture& f){std::istringstream in(f.raw);auto g=Store::build(in);req(g.size()==f.edges.size()+f.primers,"physical unique triple count");return g;}
static Rows expected(const Fixture& f,bool os,bool reverse=false,U multiplier=1){
 std::map<std::string,std::pair<std::string,U>> m;
 for(const auto& [a,b]:f.edges){auto& term=os?b:a;auto& e=m[key(term)];e.first=term;e.second+=multiplier;}
 Rows rows;
 for(const auto& [k,e]:m)rows.push_back(reverse?Row{typed(e.second),e.first}:Row{e.first,typed(e.second)});
 return rows;
}
struct CallbackFailure {};
enum class Mode{Normal,PreStop,CallbackStop,CallbackThrow};
struct Run {
 std::vector<U> ordinals;std::string terminal="complete";
#ifdef REG_FOCUSED_DIAG
 triplebit::detail::reg_test::Trace diag{};
#endif
};
// Encode only observations recorded by the lexical-equality callback.
// First position, then positive adjacent deltas; each admitted delta fits one byte.
static void emit_observed_ordinals(const std::vector<U>& observed){
 static constexpr char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 std::array<unsigned,3> block{};
 unsigned used=0;
 auto emit=[&](unsigned count){
  const unsigned a=block[0],b=block[1],c=block[2];
  std::cout<<alphabet[a>>2]<<alphabet[((a&3)<<4)|(b>>4)]
           <<(count>=2?alphabet[((b&15)<<2)|(c>>6)]:'=')
           <<(count==3?alphabet[c&63]:'=');
  block.fill(0);
 };
 req(observed.size()<=8192,"ordinal receipt position cap");
 U previous=0;
 for(std::size_t j=0;j<observed.size();++j){
  const U value=observed[j];
  req(j==0||value>previous,"ordinal receipt not increasing");
  const U delta=j==0?value:value-previous;
  req(delta<=255,"ordinal receipt delta out of range");
  block[used++]=static_cast<unsigned>(delta);
  previous=value;
  if(used==3){emit(3);used=0;}
 }
 if(used!=0)emit(used);
}
template<class Call> static Run run(std::string label,const Rows& want,Call call,Mode mode=Mode::Normal
#ifdef REG_FOCUSED_DIAG
 ,triplebit::detail::reg_test::Fault fault=triplebit::detail::reg_test::Fault::None
#endif
){
 Run r;std::stop_source stop;
#ifdef REG_FOCUSED_DIAG
 namespace rt=triplebit::detail::reg_test;
 r.diag.fault=fault;r.diag.stop=&stop;req(rt::armed==nullptr&&rt::active==nullptr,"observer not clean");rt::armed=&r.diag;
 struct Reset{~Reset(){rt::armed=nullptr;}} reset;
#endif
 if(mode==Mode::PreStop)stop.request_stop();
 auto output=[&](const Store::Row& got){
  const auto i=r.ordinals.size();req(i<want.size()&&got.size()==want[i].size(),"row arity/order");
  for(U j=0;j<got.size();++j)req(got[j]==want[i][j],"exact lexical output");
  r.ordinals.push_back(i);
  if(i==0&&mode==Mode::CallbackStop)stop.request_stop();
  if(i==0&&mode==Mode::CallbackThrow)throw CallbackFailure{};
 };
 try{call(output,stop.get_token());}
 catch(const CallbackFailure&){r.terminal="callback";}
 catch(const std::bad_alloc&){r.terminal="bad_alloc";}
 catch(const std::runtime_error& e){if(std::string_view(e.what())!="query cancelled")throw;r.terminal="cancel";}
 std::string terminal="complete";U count=want.size();
 if(mode==Mode::PreStop){terminal="cancel";count=0;}
 if(mode==Mode::CallbackStop){terminal="cancel";count=1;}
 if(mode==Mode::CallbackThrow){terminal="callback";count=1;}
#ifdef REG_FOCUSED_DIAG
 if(fault!=rt::Fault::None){terminal=fault==rt::Fault::Allocation?"bad_alloc":"cancel";count=0;req(r.diag.fired,"fault never reached");}
 req(rt::active==nullptr,"active lease escaped");
 if(r.diag.group_scope)req(r.diag.destroyed&&r.diag.child_budget==nullptr&&r.diag.final_current==0&&r.diag.peak<=r.diag.capacity,"budget cleanup/cap");
#endif
 req(r.terminal==terminal&&r.ordinals.size()==count,"terminal/row count");
 std::cout<<label<<' '<<r.terminal<<' '<<r.ordinals.size()<<':';
 emit_observed_ordinals(r.ordinals);
#ifdef REG_FOCUSED_DIAG
 auto& d=r.diag;
 std::cout<<" diag "<<d.claimed<<' '<<d.planned<<' '<<d.object_first<<' '<<int(d.terminal)<<' '<<d.n<<' '<<d.blocks<<' '<<d.headers<<' '<<d.header_rows<<' '<<d.upper<<' '<<d.homogeneous<<' '<<d.mixed<<' '<<d.flushes<<' '<<d.accepted<<' '<<d.accepted_rows<<' '<<d.scanned<<' '<<d.emitted<<' '<<d.fallback_arms<<' '<<d.fallback_rows<<' '<<d.before_clear<<' '<<d.clear_current<<' '<<d.final_current<<' '<<d.capacity<<' '<<d.peak<<' '<<d.destroyed<<' '<<d.fired<<' '<<d.group_scope<<' '<<d.cleared<<' '<<int(d.fault)<<' '<<stop.stop_requested()<<' '<<d.rejected_allocations<<' '<<d.rejected_bytes<<' '<<d.rejected_remaining;
 for(U j=0;j<d.accepted;++j)std::cout<<' '<<d.run_key[j]<<':'<<d.run_count[j];
#endif
 std::cout<<"\n";
#ifdef REG_FOCUSED_DIAG
 r.diag.stop=nullptr;
#endif
 return r;
}
template<class... Extra> static Run select(std::string label,const Store& g,const Query& q,const Rows& want,Mode mode=Mode::Normal,Extra... extras){
 return run(label,want,[&](const auto& out,std::stop_token token){g.select_parallel(q,out,1,token);},mode,extras...);
}
#ifdef REG_FOCUSED_DIAG
static void check_trace(const Spec&s,bool os,const Run&r){
 namespace rt=triplebit::detail::reg_test; const auto&d=r.diag;
 req(d.claimed&&d.planned&&d.group_scope&&d.destroyed&&d.capacity==65536&&d.final_current==0&&d.object_first==os&&d.n==s.n&&d.blocks==s.b,"actual route/header");
 if(s.n<4096){req(d.terminal==rt::Terminal::DeclineN&&d.headers==0&&d.mixed==0&&d.homogeneous==0,"tiny decline");}
 else {req(d.headers==s.b&&d.header_rows==s.n&&d.upper==s.u,"actual full headers");
 if(!s.admit)req(d.terminal==rt::Terminal::DeclineUpper&&d.mixed==0&&d.homogeneous==0,"upper decline");}
 if(s.name=="long_late")req(d.terminal==rt::Terminal::Budget&&d.before_clear==1&&d.rejected_bytes>=70010,"actual long BudgetExceeded");
 if(s.name=="blank_late")req(d.terminal==rt::Terminal::Blank&&d.before_clear==1,"actual blank false");
 if(d.terminal==rt::Terminal::Budget)req(d.rejected_allocations==1&&d.rejected_bytes>d.rejected_remaining&&d.rejected_remaining<=d.capacity&&d.peak>=d.capacity-d.rejected_remaining,"actual child budget rejection");
 else req(d.rejected_allocations==0&&d.rejected_bytes==0&&d.rejected_remaining==0,"non-budget must not reject child allocation");
 const bool optional=s.name=="ratio256"||s.name=="hard512";
 const bool must_complete=s.admit&&s.name!="long_late"&&s.name!="blank_late";
 if(must_complete&&!(optional&&d.terminal==rt::Terminal::Budget)){req(d.terminal==rt::Terminal::Complete&&d.homogeneous==s.h&&d.mixed==s.n-s.h&&d.scanned==s.n&&d.emitted==s.n&&d.accepted==s.degrees.size()&&d.fallback_arms==0&&!d.cleared&&d.fallback_rows==0,"complete route");for(U i=0;i<s.degrees.size();++i)req(d.run_key[i]==i+3&&d.run_count[i]==s.degrees[i],"exact physical run");}
 else {req(d.cleared&&d.clear_current==0&&d.fallback_arms==1&&d.fallback_rows==s.n,"single ordinary replay");}
}
static void check_fault(const Spec&s,bool os,const Run&r,triplebit::detail::reg_test::Fault fault){
 namespace rt=triplebit::detail::reg_test;
 const auto&d=r.diag;
 req(d.claimed&&d.planned&&d.group_scope&&d.destroyed&&d.fired&&d.fault==fault&&d.object_first==os&&d.n==s.n&&d.blocks==s.b&&d.capacity==65536&&d.terminal==rt::Terminal::NotEntered,"fault route identity");
 req(!d.cleared&&d.before_clear==0&&d.clear_current==0&&d.final_current==0&&d.fallback_arms==0&&d.fallback_rows==0&&d.rejected_allocations==0&&d.rejected_bytes==0&&d.rejected_remaining==0,"fault no replay/unwind");
 U headers=8,header_rows=8192,upper=3,h=0,m=0,flush=0,accepted=0,scanned=0,emitted=0;
 switch(fault){
 case rt::Fault::Header:headers=header_rows=upper=0;break;
 case rt::Fault::Homogeneous:break;
 case rt::Fault::Flush:h=1024;m=2;scanned=1025;break;
 case rt::Fault::MixedAfterAccepted:h=1024;m=2;scanned=1026;flush=accepted=1;emitted=1025;break;
 case rt::Fault::Allocation:h=4096;m=1024;scanned=4096;flush=2;accepted=1;emitted=1025;break;
 case rt::Fault::Complete:h=7168;m=1024;scanned=emitted=8192;flush=accepted=3;break;
 default:throw std::logic_error("unexpected fault");
 }
 req(d.headers==headers&&d.header_rows==header_rows&&d.upper==upper&&d.homogeneous==h&&d.mixed==m&&d.flushes==flush&&d.accepted==accepted&&d.scanned==scanned&&d.emitted==emitted&&d.accepted_rows==emitted,"fault exact physical prefix");
 for(U i=0;i<accepted;++i)req(d.run_key[i]==i+3&&d.run_count[i]==s.degrees[i],"fault exact accepted prefix");
}
#endif
int main(int argc,char**){
 if(argc!=1){std::cerr<<"REG_FOCUSED_FAIL unexpected arguments\n";return 2;}
 try{
#if defined(REG_FOCUSED_DIAG)
 #if !defined(TRIPLEBIT_PRIVATE_RESIDENT_ENDPOINT_RUN_GROUP) || !TRIPLEBIT_PRIVATE_RESIDENT_ENDPOINT_RUN_GROUP
 #error diagnostic role requires REG ON
 #endif
 std::cout<<"ROLE ON_DIAG\n";
#elif !defined(TRIPLEBIT_PRIVATE_RESIDENT_ENDPOINT_RUN_GROUP)
 std::cout<<"ROLE OLD\n";
#elif TRIPLEBIT_PRIVATE_RESIDENT_ENDPOINT_RUN_GROUP
 std::cout<<"ROLE ON\n";
#else
 std::cout<<"ROLE OFF\n";
#endif
 for(const auto&s:specs())for(bool os:{false,true})if(s.orientations&(os?2:1)){
  auto f=generate(s,os);auto g=build(f);auto label=s.name+(os?"/OS":"/SO");auto w=expected(f,os);
  auto r=select(label,g,parse(query(os)),w);
#ifdef REG_FOCUSED_DIAG
  check_trace(s,os,r);
#endif
  if(s.name=="hom8192"){
   auto opposite=expected(f,!os);auto q=parse(query(!os));auto rr=select(label+"/sparse-opposite",g,q,opposite);
#ifdef REG_FOCUSED_DIAG
   req(rr.diag.planned&&rr.diag.terminal==triplebit::detail::reg_test::Terminal::DeclineUpper&&rr.diag.fallback_rows==s.n,"opposite decline");
#endif
  }
  if(s.name=="cross8192"){
   auto d1=select(label+"/direct",g,direct(os),w);
   auto d2=select(label+"/parsed-reverse",g,parse(query(os,true)),expected(f,os,true));
   auto d3=select(label+"/direct-reverse",g,direct(os,true),expected(f,os,true));
   Dataset ds(g);
   auto d4=run(label+"/dataset-default",w,[&](const auto&out,std::stop_token t){ds.select(parse(query(os)),out,1,t);});
#ifdef REG_FOCUSED_DIAG
   check_trace(s,os,d1);check_trace(s,os,d2);check_trace(s,os,d3);check_trace(s,os,d4);
#endif
   // Guard controls deliberately use a non-target query form over the same graph.
   auto guard=[&](const std::string& name,const std::string& qtext,const Rows& rows){
    auto z=select(label+"/control-"+name,g,parse(qtext),rows);
#ifdef REG_FOCUSED_DIAG
    req(!z.diag.planned,"excluded guard admitted");
#endif
   };
   const std::string gv=os?"?o":"?s", ov=os?"?s":"?o";
   const std::string pre="SELECT "+gv+" (COUNT(*) AS ?n) WHERE {";
   const std::string suffix="} GROUP BY "+gv;
   guard("count-value","SELECT "+gv+" (COUNT("+ov+") AS ?n) WHERE {"+pattern()+suffix,w);
   guard("count-distinct","SELECT "+gv+" (COUNT(DISTINCT "+ov+") AS ?n) WHERE {"+pattern()+suffix,w);
   guard("ungrouped","SELECT (COUNT(*) AS ?n) WHERE {"+pattern()+"}",Rows{{typed(s.n)}});
   Rows pred{{p,typed(s.n)},{primer,typed(f.primers)}};
   guard("predicate","SELECT ?p (COUNT(*) AS ?n) WHERE {?s ?p ?o} GROUP BY ?p",pred);
   guard("distinct-select","SELECT DISTINCT "+gv+" (COUNT(*) AS ?n) WHERE {"+pattern()+suffix,w);
   guard("filter",pre+pattern()+" FILTER sameTerm("+gv+","+gv+")"+suffix,w);
   guard("optional",pre+pattern()+" OPTIONAL {?s <urn:r:missing> ?absent}"+suffix,w);
   guard("union",pre+"{"+pattern()+"} UNION {"+pattern()+"}"+suffix,expected(f,os,false,2));
   guard("having",pre+pattern()+suffix+" HAVING(COUNT(*) > 2000)",Rows{w[1],w[2]});
   guard("order",pre+pattern()+suffix+" ORDER BY DESC(?n) "+gv,Rows{w[2],w[1],w[0]});
   guard("limit-offset",pre+pattern()+suffix+" LIMIT 1 OFFSET 1",Rows{w[1]});
   guard("group-expression","SELECT ?k (COUNT(*) AS ?n) WHERE {"+pattern()+"} GROUP BY ("+gv+" AS ?k)",w);
   guard("nested",pre+"{SELECT ?s ?o WHERE {"+pattern()+"}}"+suffix,w);
   guard("unknown",pre+"?s <urn:r:missing> ?o"+suffix,{});
   guard("repeated","SELECT ?s (COUNT(*) AS ?n) WHERE {?s "+p+" ?s} GROUP BY ?s",{});
   auto empty=Store{};
   auto ez=select(label+"/control-empty",empty,parse(query(os)),{});
   auto wz=run(label+"/control-workers2",w,[&](const auto&out,std::stop_token t){g.select_parallel(parse(query(os)),out,2,t);});
   auto pz=run(label+"/control-profile",w,[&](const auto&out,std::stop_token t){(void)g.profile(parse(query(os)),out,1,t);});
   auto xz=run(label+"/control-explain",Rows{},[&](const auto&,std::stop_token){(void)g.explain(parse(query(os)),1);});
   Dataset named(Store{});named.add_graph("<urn:r:named>",g);
   auto nz=run(label+"/control-named",w,[&](const auto&out,std::stop_token t){named.select(parse(pre+"GRAPH <urn:r:named> {"+pattern()+"}"+suffix),out,1,t);});
   auto fz=run(label+"/control-from",w,[&](const auto&out,std::stop_token t){named.select(parse("SELECT "+gv+" (COUNT(*) AS ?n) FROM <urn:r:named> WHERE {"+pattern()+suffix),out,1,t);});
#ifdef REG_FOCUSED_DIAG
   req(!ez.diag.planned&&!wz.diag.planned&&!pz.diag.planned&&!xz.diag.planned&&!nz.diag.planned&&!fz.diag.planned,"excluded public role admitted");
#endif
   auto pre_z=select(label+"/pre-stop",g,parse(query(os)),w,Mode::PreStop);
   auto pre_r=select(label+"/pre-stop-recheck",g,parse(query(os)),w);
   auto cb_s=select(label+"/callback-stop",g,parse(query(os)),w,Mode::CallbackStop);
   auto cb_sr=select(label+"/callback-stop-recheck",g,parse(query(os)),w);
   auto cb_t=select(label+"/callback-throw",g,parse(query(os)),w,Mode::CallbackThrow);
   auto cb_tr=select(label+"/callback-throw-recheck",g,parse(query(os)),w);
#ifdef REG_FOCUSED_DIAG
   req(!pre_z.diag.claimed&&!pre_z.diag.planned&&!pre_z.diag.group_scope&&!pre_z.diag.destroyed&&pre_z.diag.n==0&&pre_z.diag.peak==0&&pre_z.diag.accepted==0,"prestop must precede algebra");
   check_trace(s,os,pre_r);check_trace(s,os,cb_s);check_trace(s,os,cb_sr);check_trace(s,os,cb_t);check_trace(s,os,cb_tr);
#endif
#ifdef REG_FOCUSED_DIAG
   namespace rt=triplebit::detail::reg_test;
   const std::array<std::pair<const char*,rt::Fault>,6> faults{{{"header",rt::Fault::Header},{"homogeneous",rt::Fault::Homogeneous},{"mixed-after-accepted",rt::Fault::MixedAfterAccepted},{"flush",rt::Fault::Flush},{"complete",rt::Fault::Complete},{"allocation",rt::Fault::Allocation}}};
   for(auto [name,fault]:faults){auto z=select(label+"/fault-"+name,g,parse(query(os)),w,Mode::Normal,fault);check_fault(s,os,z,fault);auto re=select(label+"/recheck-"+name,g,parse(query(os)),w);check_trace(s,os,re);}
#endif
  }
 }
 // Tiny multiple-key control plus typed parser failures, not positive route proof.
 Fixture small;
 small.raw="<urn:r:a> <urn:reg:p> <urn:r:x> .\n<urn:r:a> <urn:reg:p> <urn:r:y> .\n";
 small.edges={{"<urn:r:a>","<urn:r:x>"},{"<urn:r:a>","<urn:r:y>"}};
 auto sg=build(small);
 Rows multiple{{"<urn:r:a>","<urn:r:x>",typed(1)},{"<urn:r:a>","<urn:r:y>",typed(1)}};
 auto multi=select("small/control-multiple-group",sg,parse("SELECT ?s ?o (COUNT(*) AS ?n) WHERE {?s <urn:reg:p> ?o} GROUP BY ?s ?o"),multiple);
#ifdef REG_FOCUSED_DIAG
 req(!multi.diag.planned,"multiple group admitted");
#endif
 auto parse_error=[](const char* label,const char* source,const char* message){
  bool found=false;
  try{(void)parse(source);}catch(const std::runtime_error&e){found=std::string_view(e.what())==message;}
  req(found,"typed parser error mismatch");
  std::cout<<label<<" parse_error 0:\n";
 };
 parse_error("invalid/control-projection","SELECT WHERE {?s <urn:reg:p> ?o}","line 1: expected '*' or a projection");
 parse_error("invalid/control-alias","SELECT ?s (COUNT(*) AS ?s) WHERE {?s <urn:reg:p> ?o} GROUP BY ?s","line 1: duplicate projected variable");
 parse_error("invalid/control-parse","SELECT ?s ?s WHERE {?s <urn:reg:p> ?o}","line 1: duplicate projected variable");
 std::cout<<"REG_FOCUSED_END\n";return 0;
 }catch(const std::exception&e){std::cerr<<"REG_FOCUSED_FAIL "<<e.what()<<"\n";return 1;}
}
