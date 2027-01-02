// FCR cycle certificate matched focused correctness only; no timing.
#include <triplebit.hpp>
#include "observer.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
namespace {
using triplebit::Store;
namespace fd=triplebit::detail::fcr_cycle_diag;
using Row=std::array<fd::Word,4>;
using Pair=std::array<std::string,2>;
void need(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::string iri(std::string s){return "<urn:fcr:"+s+">";}
std::string a(unsigned i){return iri("a:"+std::to_string(i));}
std::string b(unsigned i){return iri("b:"+std::to_string(i));}
std::string c(unsigned i){return iri("c:"+std::to_string(i));}
std::string z(unsigned i,unsigned j){return iri("z:"+std::to_string(i)+":"+std::to_string(j));}
enum Kind:fd::Word{Missing=1,Positive=2,Alternating=3,Mixed=4,DatasetSuppressed=5,FilterFalse=6,InnerMixed=7};
struct Fixture {
    std::vector<std::string> terms{""};
    std::map<std::string,fd::Word,std::less<>> ids;
    std::array<fd::Word,4> pred{};
    std::ostringstream input;
    std::vector<Row> expected;
    unsigned rows=0;
    fd::Word intern(const std::string& name){
        if(const auto it=ids.find(name);it!=ids.end())return it->second;
        need(terms.size()<=fd::na,"term id overflow");
        const auto id=static_cast<fd::Word>(terms.size());
        terms.push_back(name);ids.emplace(name,id);return id;
    }
    fd::Word lookup(std::string_view name)const{
        const auto it=ids.find(name);need(it!=ids.end(),"lexical term outside fixture");return it->second;
    }
    void add(const Pair& pair,unsigned i){
        constexpr std::array<const char*,4> pn{"p","q","r","l"};
        const auto p=iri(pn[i]);intern(pair[0]);pred[i]=intern(p);intern(pair[1]);
        input<<pair[0]<<' '<<p<<' '<<pair[1]<<" .\n";++rows;
    }
    Fixture(unsigned f,Kind kind){
        const Kind graph_kind=kind==DatasetSuppressed?Missing:kind==FilterFalse?Positive:kind;
        std::array<std::vector<Pair>,4> patterns;
        patterns[0]={{a(1),b(1)},{a(2),b(2)}};
        patterns[1]={{a(1),c(1)},{a(2),c(2)}};
        if(graph_kind==Positive)patterns[2]={{b(1),c(1)},{b(2),c(2)}};
        else if(graph_kind==Mixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(2),c(2)}};
        else if(graph_kind==InnerMixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(1),c(1)}};
        else patterns[2]={{b(1),c(2)},{b(2),c(1)}};
        if(graph_kind==Alternating){
            patterns[1].push_back({a(1),c(3)});patterns[1].push_back({a(2),c(4)});
            patterns[2].push_back({b(1),c(4)});patterns[2].push_back({b(2),c(3)});
        }
        for(unsigned i=1;i<=2;++i)for(unsigned j=0;j<f;++j)patterns[3].push_back({a(i),z(i,j)});
        for(unsigned i=0;i<3;++i)while(patterns[i].size()<2*f+2+i){
            const auto n=std::to_string(patterns[i].size()),p=std::to_string(i);
            patterns[i].push_back({iri("decoy:s:"+p+":"+n),iri("decoy:o:"+p+":"+n)});
        }
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        need(rows==8*f+9&&terms.size()<=fd::na,"fixture row/term count");
        if(kind==Positive||kind==Mixed||kind==InnerMixed){
            for(unsigned i=kind==Mixed?2:1;i<=(kind==InnerMixed?1:2);++i)for(unsigned j=0;j<f;++j)
                expected.push_back({lookup(a(i)),lookup(b(i)),lookup(c(i)),lookup(z(i,j))});
        }
    }
    explicit Fixture(const std::array<std::vector<Pair>,4>& patterns,const std::vector<std::array<std::string,4>>& output){
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        for(const auto& row:output)expected.push_back({lookup(row[0]),lookup(row[1]),lookup(row[2]),lookup(row[3])});
    }
};

triplebit::Query query(std::string text){
    std::istringstream in(text);return triplebit::parse_query(in);
}
std::string plain(std::string projection="?a ?b ?c ?z",std::string r="r",std::string suffix=""){
    return "SELECT "+projection+" WHERE { ?a <urn:fcr:p> ?b . ?a <urn:fcr:q> ?c . ?b <urn:fcr:"+r+"> ?c . ?a <urn:fcr:l> ?z . } "+suffix;
}
Store make_store(const Fixture& f,bool analyzed=false){
    std::istringstream in(f.input.str());auto store=analyzed?Store::fcr_focus_build_analyzed(in):Store::build(in);need(store.size()==f.rows,"exact immutable graph size");return store;
}
#if defined(TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE) && TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE == 1
constexpr unsigned mode=1;
#else
constexpr unsigned mode=0;
#endif
struct Deliberate final:std::exception{const char* what()const noexcept override{return "FCR deliberate callback";}};
struct Result {
 fd::Trace trace;
 std::vector<Row> output;
 unsigned terminal=0,owner=0;
};
void accept(Result& r,const Fixture& f,const Store::Row& row){
 need(r.output.size()<f.expected.size()&&row.size()==4,"exact callback count/width");
 Row actual{};for(unsigned i=0;i<4;++i){actual[i]=f.lookup(row[i]);need(actual[i]==f.expected[r.output.size()][i]&&row[i]==f.terms[actual[i]],"exact actual ordered lexical row");}
 r.output.push_back(actual);
}
unsigned records=0;
void print(std::string_view label,const Fixture& f,const Result& r,unsigned expected){
 const auto& t=r.trace;need(fd::active==nullptr&&r.output.size()==expected,"exact case closure");
 std::cout<<"CASE "<<label<<' '<<f.rows<<' '<<r.output.size()<<' '<<r.terminal<<' '<<r.owner;
 for(auto x:{t.force,t.generic,t.special,t.proof,t.gate,t.probes,t.present,t.absent,t.unknown,t.budget,t.staged,t.committed,t.erased,t.complete,t.unchanged,t.kept,t.before[0],t.before[1],t.before[2],t.after[0],t.after[1],t.after[2],t.bound,t.per_bound})std::cout<<' '<<x;
 std::cout<<'\n';
 if(t.proof)for(unsigned slot=0;slot<3;++slot){
  const auto row=[&](const fd::DomainCopy& d){const auto i=std::find_if(d.begin(),d.end(),[&](const auto& x){return x.first==slot;});if(i==d.end()){std::cout<<" 0";return;}std::cout<<' '<<i->second.size();for(auto v:i->second)std::cout<<' '<<v;};
  std::cout<<"DOMAIN "<<slot;row(t.original);row(t.current);std::cout<<'\n';
 }
 for(const auto& row:r.output){std::cout<<"ROW";for(auto x:row)std::cout<<' '<<x;std::cout<<'\n';}
 ++records;
}
void call(Result& r,const Fixture& f,const Store& store,const triplebit::Query& q,unsigned path=0,unsigned force=0,bool throws=false){
 r.trace.force=force;
 try{fd::Arm arm(r.trace);const auto cb=[&](const Store::Row& row){accept(r,f,row);if(throws)throw Deliberate{};};
  if(path==1)store.select_parallel(q,cb,1);
  else if(path==2){triplebit::Dataset dataset(store);dataset.select(q,cb,1);}
  else if(path==3){std::stop_source stop;stop.request_stop();store.select_parallel(q,cb,1,stop.get_token());}
  else store.select(q,cb);
 }catch(const Deliberate& x){need(throws&&std::string_view(x.what())=="FCR deliberate callback","typed callback throw");r.terminal=1;}
 catch(const std::runtime_error& x){need(path==3&&std::string_view(x.what())=="query cancelled","typed public cancel");r.terminal=2;}
 need(store.size()==f.rows&&r.trace.graph&&fd::active==nullptr,"exact unchanged graph and owner closure");
}
void baseline(){
 for(unsigned f:{16U,64U,256U})for(Kind k:{Missing,Positive,Alternating,Mixed}){
  Fixture x(f,k);auto st=make_store(x);Result r;call(r,x,st,query(plain()));
  const std::array<const char*,4> names{"missing","positive","alternating","mixed"};
  print(std::string(names[k-1])+std::to_string(f),x,r,unsigned(x.expected.size()));
 }
 for(Kind k:{DatasetSuppressed,FilterFalse}){
  Fixture x(16,k);auto st=make_store(x);Result r;
  const auto q= k==FilterFalse?query(plain().substr(0,plain().size()-2)+" FILTER(false) }"):query(plain());
  call(r,x,st,q,k==DatasetSuppressed?2:0);print(k==DatasetSuppressed?"dataset_suppressed":"filter_false",x,r,0);
 }
}
void controls(){
 for(unsigned id=1;id<=5;++id){
  Fixture f(16,id==4?Positive:Missing);auto store=make_store(f,id==2);auto q=query(id==3?plain("?b ?a ?c ?z"):id==4?plain("?a ?b ?c ?z","r","LIMIT 1"):id==5?plain("?a ?b ?c ?z","missing"):plain());Result r;
  call(r,f,store,q,id==1?1:0);print(std::string("control_")+char('A'+id-1),f,r,id==4?1:0);
 }
 {
  const std::string z0=iri("z:s");
  const std::array<std::vector<Pair>,4> edges{{{{a(1),b(2)},{a(1),b(3)},{a(2),b(2)}},{{a(1),c(2)},{a(2),c(1)},{a(2),c(2)},{a(3),c(3)}},{{b(1),c(2)},{b(1),c(3)},{b(2),c(1)},{b(2),c(3)},{b(3),c(2)}},{{a(1),z0},{a(2),z0},{a(3),z0}}}};
  Fixture f(edges,{{a(1),b(3),c(2),z0},{a(2),b(2),c(1),z0}});auto store=make_store(f);Result r;
  call(r,f,store,query(plain()));print("control_F",f,r,2);
 }
 {
  Fixture positive(1,Mixed),missing(16,Missing);auto old=make_store(positive);auto fresh=make_store(missing);auto q=query(plain());Result a,b,c;
  call(a,positive,old,q,0,0,true);call(b,positive,old,q);call(c,missing,fresh,q);
  need(a.terminal==1&&a.trace.graph==b.trace.graph&&c.trace.graph!=a.trace.graph,"same old owner and distinct fresh owner");
  a.owner=b.owner=c.owner=1;print("control_G_throw",positive,a,1);print("control_G_old",positive,b,1);print("control_G_fresh",missing,c,0);
 }
 {
  Fixture outer_f(1,Mixed),inner_f(1,InnerMixed);auto outer=make_store(outer_f);auto inner=make_store(inner_f);auto q=query(plain());Result a,b;
  {fd::Arm arm(a.trace);outer.select(q,[&](const Store::Row& row){accept(a,outer_f,row);
   {fd::Arm nested(b.trace);inner.select(q,[&](const Store::Row& r){accept(b,inner_f,r);});}
   need(fd::active==&a.trace&&a.trace.graph&&b.trace.graph&&a.trace.graph!=b.trace.graph,"exact reentrant owner restoration");});}
  need(outer.size()==outer_f.rows&&inner.size()==inner_f.rows,"immutable nested graphs");a.owner=b.owner=1;
  print("control_H_outer",outer_f,a,1);print("control_H_inner",inner_f,b,1);
 }
}
void new_controls(){
 Fixture missing(16,Missing),positive(16,Positive);auto neg=make_store(missing);auto pos=make_store(positive);auto q=query(plain());
 for(unsigned f:{1U,2U}){Result r;call(r,missing,neg,q,0,f);print(f==1?"proof_unknown":"proof_budget",missing,r,0);}
 {
  Result r;auto wrong=query("SELECT ?a ?b ?c ?z WHERE { ?a <urn:fcr:q> ?c . ?a <urn:fcr:p> ?b . ?b <urn:fcr:r> ?c . ?a <urn:fcr:l> ?z . }");call(r,missing,neg,wrong);print("wrong_topology",missing,r,0);
 }
 {
  std::array<std::vector<Pair>,4> edges;std::vector<std::array<std::string,4>> output;
  edges[0]={{a(1),b(1)},{a(2),b(2)},{b(1),c(1)},{b(2),c(2)}};edges[1]={{a(1),c(1)},{a(2),c(2)}};
  for(unsigned i=1;i<=2;++i)for(unsigned j=0;j<16;++j){edges[3].push_back({a(i),z(i,j)});output.push_back({a(i),b(i),c(i),z(i,j)});}
  for(unsigned i=0;i<3;++i)while(edges[i].size()<34+i){const auto n=std::to_string(edges[i].size()),p=std::to_string(i);edges[i].push_back({iri("decoy:s:"+p+":"+n),iri("decoy:o:"+p+":"+n)});}
  Fixture f(edges,output);auto store=make_store(f);Result r;call(r,f,store,query(plain("?a ?b ?c ?z","p")));print("repeat_predicate",f,r,32);
 }
 {Result r;call(r,positive,pos,q,3);need(r.terminal==2,"exact pre-cancel");print("generic_precancel",positive,r,0);}
 {
  Fixture f(1,Positive);auto store=make_store(f);Result r;call(r,f,store,q);print("low_fanout",f,r,2);
 }
 {
  Fixture f(16,Mixed),empty(16,Missing);auto old=make_store(f);const Store pinned=old;
  std::istringstream edit("DELETE DATA { "+b(2)+" <urn:fcr:r> "+c(2)+" . }");
  auto changed=triplebit::experimental::MemorySession::stage(old,edit,{});
  need(changed.changes.deleted==1&&changed.changes.inserted==0&&changed.store.size()+1==old.size(),"exact admitted old/new snapshot mutation");
  empty.rows=unsigned(changed.store.size());Result a0,a1,a2;
  call(a0,f,pinned,q,0,0,true);call(a1,f,pinned,q);call(a2,empty,changed.store,q);
  need(a0.terminal==1&&a0.trace.graph==a1.trace.graph&&a2.trace.graph!=a1.trace.graph&&pinned.size()==f.rows&&old.size()==f.rows,"exact admitted old pin after callback throw and mutation");
  a0.owner=a1.owner=a2.owner=1;
  print("admitted_throw",f,a0,1);print("admitted_old",f,a1,16);print("admitted_new_missing",empty,a2,0);
 }
 {
  Fixture of(16,Mixed),inf(16,Positive);auto outer=make_store(of);auto inner=make_store(inf);Result a0,a1;
  {fd::Arm arm(a0.trace);outer.select(q,[&](const Store::Row& row){accept(a0,of,row);
   if(a0.output.size()==1){ {fd::Arm nested(a1.trace);inner.select(q,[&](const Store::Row& r){accept(a1,inf,r);});}
    need(fd::active==&a0.trace&&a0.trace.graph&&a1.trace.graph&&a0.trace.graph!=a1.trace.graph,"exact admitted nested owner restoration");}
  });}
  need(outer.size()==of.rows&&inner.size()==inf.rows,"both admitted immutable graph owners");a0.owner=a1.owner=1;
  print("admitted_nested_outer",of,a0,16);print("admitted_nested_inner",inf,a1,32);
 }
 {
  std::array<std::vector<Pair>,4> edges;std::vector<std::array<std::string,4>> output;
  for(unsigned i=1;i<=5;++i){edges[0].push_back({a(i),b(i)});edges[1].push_back({a(i),c(i)});edges[2].push_back({b(i),c(i)});for(unsigned j=0;j<32;++j){edges[3].push_back({a(i),z(i,j)});output.push_back({a(i),b(i),c(i),z(i,j)});}}
  for(unsigned i=0;i<3;++i)while(edges[i].size()<162+i){const auto n=std::to_string(edges[i].size()),p=std::to_string(i);edges[i].push_back({iri("decoy:s:"+p+":"+n),iri("decoy:o:"+p+":"+n)});}
  Fixture f(edges,output);auto store=make_store(f);Result r;call(r,f,store,q);print("domain_gt4",f,r,160);
 }
}
}
int main(int argc,char**){try{need(argc==1,"fixed zero argv");std::cout<<"FCR_CYCLE_FOCUS_V1 "<<mode<<" 37\n";baseline();controls();new_controls();need(records==37,"fixed original22 top-level plus9 new,37 individual records");std::cout<<"DONE 37\n";std::cout.flush();need(bool(std::cout),"complete bounded receipt");return 0;}catch(const std::exception& x){std::cerr<<"FCR cycle correctness failed: "<<x.what()<<"\n";return 1;}}
