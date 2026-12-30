// Fixed synthetic no-hook matched DPR pair. No diagnostic timing hooks.
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
#include <unistd.h>
#include <openssl/sha.h>
#include <array>
#if defined(TRIPLEBIT_TEST_POSTING_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS)
#error No diagnostic timing hooks
#endif
namespace {
using Clock=std::chrono::steady_clock;
using triplebit::Store;
using triplebit::detail::Graph;
using triplebit::experimental::MemorySession;
using Row=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Row>;
using Projection=std::vector<std::string>;
using Bag=std::set<Projection>;
void need(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
bool barrier() noexcept {
    constexpr char marker[]="SG_WORKLOAD_READY_V1\n";
    unsigned char grant=0,e=0;ssize_t k;
    do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
    if(k!=0)return false;
    do{k=::write(STDOUT_FILENO,marker,sizeof marker-1);}while(k<0&&errno==EINTR);
    if(k!=static_cast<ssize_t>(sizeof marker-1))return false;
    do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
    if(k!=1||grant!='G')return false;
    do{k=::read(STDIN_FILENO,&e,1);}while(k<0&&errno==EINTR);
    return k==0;
}
std::uint64_t elapsed(Clock::time_point t){auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-t).count();need(n>0,"time");return static_cast<std::uint64_t>(n);}
std::string p(unsigned i){return "<urn:dpr:p"+std::to_string(i)+">";}
std::string s(unsigned i){return "<urn:dpr:s"+std::to_string(i)+">";}
constexpr const char* common="<urn:dpr:common>";
constexpr const char* head="<urn:dpr:head>";
constexpr const char* tail="<urn:dpr:tail>";
struct Shape{unsigned pp,ss;bool scattered;};
Shape shape(const std::string& x){
 if(x=="dense")return {64,128,true};
 if(x=="contiguous")return {64,128,false};
 if(x=="small")return {8,64,true};
 if(x=="sparse")return {64,0,true};
 if(x=="low")return {64,20,true};
 throw std::invalid_argument("shape");
}
std::string line(const Row& r){return std::get<0>(r)+" "+std::get<1>(r)+" "+std::get<2>(r)+" .\n";}
struct Fixture{Shape f;std::string rdf;Rows rows;};
Fixture fixture(Shape f){
 Fixture x{f,{},{}};
 auto add=[&](Row r){x.rdf+=line(r);need(x.rows.insert(std::move(r)).second,"seed duplicate");};
 if(!f.scattered)for(unsigned i=0;i<f.pp;++i)add({head,p(i),tail});
 else for(unsigned j=0;j<f.pp;++j)for(unsigned i=0;i<32;++i){
    auto t=std::to_string(j)+":"+std::to_string(i);
    add({"<urn:dpr:seed-s:"+t+">",p(j),"<urn:dpr:seed-o:"+t+">"});
 }
 for(unsigned i=0;i<f.ss;++i)for(unsigned j=0;j<f.pp;++j)add({s(i),p(j),common});
 return x;
}
Store store(const Fixture& f){std::istringstream in(f.rdf);return Store::build(in);}
Rows all(const Store& st){
 Rows r;std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
 st.select(triplebit::parse_query(in),[&](const Store::Row& a){
   need(a.size()==3,"full width");need(r.emplace(a[0],a[1],a[2]).second,"full duplicate");
 });need(r.size()==st.size(),"full length");return r;
}
std::string sha256(const std::string& bytes){
 std::array<unsigned char,SHA256_DIGEST_LENGTH> d{};
 need(SHA256(reinterpret_cast<const unsigned char*>(bytes.data()),bytes.size(),d.data())!=nullptr,"SHA256");
 constexpr char hex[]="0123456789abcdef";std::string out;out.reserve(64);
 for(auto c:d){out+=hex[c>>4];out+=hex[c&15];}return out;
}
std::string row_digest(const Rows& rows){std::string bytes;for(const auto& r:rows)bytes+=line(r);return sha256(bytes);}
std::string bag_digest(const Bag& rows){std::string bytes;for(const auto& r:rows){for(const auto& x:r)bytes+=std::to_string(x.size())+":"+x;bytes+="\n";}return sha256(bytes);}
struct Sample{unsigned id;std::uint64_t duration;std::size_t count;std::string digest="-";};
void output(const std::string& sh,const std::string& op,const std::vector<Sample>& samples,std::uint64_t wall,std::size_t rows,const std::string& before,const std::string& after){
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
 constexpr auto mode="on";
#else
 constexpr auto mode="off";
#endif
 std::ostringstream out;out<<"DPR_PAIR_V1 "<<mode<<' '<<sh<<' '<<op<<' '<<rows<<' '<<before<<' '<<after<<'\n';
 for(auto x:samples)out<<"S "<<x.id<<' '<<x.duration<<' '<<x.count<<' '<<x.digest<<'\n';
 out<<"PASS "<<samples.size()<<' '<<wall<<'\n';
 auto bytes=out.str();need(bytes.size()+sizeof("SG_WORKLOAD_READY_V1\n")-1<=1048576,"stdout cap");
 std::cout<<bytes<<std::flush;
}
struct Request{std::string query;Bag expected;bool ask=false,answer=false;};
Request request(const Fixture& f,const std::string& op,unsigned i){
 auto j=i%f.f.pp;
 // Sparse controls use seeded lexical row, not a missing synthetic dense subject.
 auto qsubject=f.f.ss?s(i%f.f.ss):"<urn:dpr:seed-s:"+std::to_string(j)+":"+std::to_string(i%32)+">";
 auto qobject=f.f.ss?common:"<urn:dpr:seed-o:"+std::to_string(j)+":"+std::to_string(i%32)+">";
 Request r;
 if(op=="subject")r.query="SELECT ?p ?o WHERE { "+qsubject+" ?p ?o }";
 else if(op=="dual")r.query="SELECT ?p WHERE { "+qsubject+" ?p "+qobject+" }";
 else if(op=="object")r.query="SELECT ?s ?p WHERE { ?s ?p "+qobject+" }";
 else if(op=="ask-positive"||op=="ask-negative"){
    r.ask=true;r.answer=op=="ask-positive";
    // Negative uses an existing, wrong-role term, avoiding missing-ID shortcut.
    r.query="ASK WHERE { "+qsubject+" "+p(j)+" "+(r.answer?qobject:qsubject)+" }";return r;
 }else throw std::invalid_argument("read op");
 for(const auto& [a,b,c]:f.rows){
   if(op=="subject"&&a==qsubject)r.expected.insert({b,c});
   if(op=="dual"&&a==qsubject&&c==qobject)r.expected.insert({b});
   if(op=="object"&&c==qobject)r.expected.insert({a,b});
 }
 need(!r.expected.empty(),"empty read expected");return r;
}
void read_case(const Fixture& f,const std::string& sh,const std::string& op){
 const auto st=store(f);need(all(st)==f.rows,"initial exact RDF");
 const unsigned count=op=="object"?128:(op.starts_with("ask-")?8192:4096);
 // Use exactly bounded rotating query identities. Oracle bags built once before timing.
 const unsigned period=op=="object"?(f.f.ss?1:64):128;
 std::vector<Request> req;req.reserve(period);
 for(unsigned i=0;i<period;++i)req.push_back(request(f,op,i));
 std::vector<Sample> samples;samples.reserve(count);
 auto wall=Clock::now();
 for(unsigned i=0;i<count;++i){
   const auto& r=req[i%period];std::istringstream in(r.query);const auto q=triplebit::parse_query(in);
   std::vector<Projection> actual;actual.reserve(r.expected.size());bool yes=false;
   auto start=Clock::now();
   if(r.ask)yes=st.ask(q);
   else st.select(q,[&](const Store::Row& a){Projection z;z.reserve(a.size());for(auto x:a)z.emplace_back(x);actual.push_back(std::move(z));});
   const auto dt=elapsed(start);
   std::string digest="-";
   if(r.ask)need(yes==r.answer,"ASK exact");
   else{Bag bag(actual.begin(),actual.end());need(bag==r.expected&&actual.size()==bag.size(),"read exact bag");digest=bag_digest(bag);}
   samples.push_back({i,dt,r.ask?static_cast<std::size_t>(yes):actual.size(),std::move(digest)});
 }
 const auto total=elapsed(wall);need(all(st)==f.rows,"post-read exact RDF");output(sh,op,samples,total,f.rows.size(),row_digest(f.rows),row_digest(all(st)));
}
void build_case(const Fixture& f,const std::string& sh){
 std::vector<Sample> samples;
 auto wall=Clock::now();
 for(unsigned i=0;i<16;++i){
    std::istringstream in(f.rdf);auto start=Clock::now();const auto st=Store::build(in);auto dt=elapsed(start);
    need(all(st)==f.rows,"build exact RDF");samples.push_back({i,dt,st.size(),row_digest(all(st))});
 }
 output(sh,"build",samples,elapsed(wall),f.rows.size(),row_digest(f.rows),row_digest(f.rows));
}
void write_case(const Fixture& f,const std::string& sh){
 need(f.f.ss&&f.f.pp>1,"write shape");const auto before=store(f);auto current=before;
 auto wanted=f.rows;need(all(current)==wanted,"initial exact RDF");
 // Fixed same-count existing-term object swaps, 128 serial stages. No publish/parallel writer claim.
 std::vector<Sample> samples;
 auto wall=Clock::now();
 for(unsigned i=0;i<128;++i){
   unsigned sj=i%f.f.ss,pj=i/f.f.ss;need(pj<f.f.pp,"edit coverage");
   Row old{s(sj),p(pj),common},fresh{s(sj),p(pj),s((sj+1)%f.f.ss)};
   need(wanted.erase(old)==1&&wanted.insert(fresh).second,"write oracle");
   std::istringstream in("DELETE DATA { "+line(old)+" }; INSERT DATA { "+line(fresh)+" }");
   auto start=Clock::now();auto staged=MemorySession::stage(current,in,{});auto dt=elapsed(start);
   need(staged.changes.deleted==1&&staged.changes.inserted==1,"write edit receipt");
   current=std::move(staged.store);need(current.size()==wanted.size(),"write count");
   samples.push_back({i,dt,2});
 }
 auto total=elapsed(wall);need(all(before)==f.rows&&all(current)==wanted,"old/final exact RDF");
 output(sh,"write-stage",samples,total,wanted.size(),row_digest(all(before)),row_digest(all(current)));
}
void rebuild_case(const Fixture& f,const std::string& sh){
 need(f.f.ss&&f.f.pp>1,"rebuild shape");std::istringstream in(f.rdf);const auto before=Graph::build(in);auto g=before;
 std::vector<Sample> samples;auto wall=Clock::now();
 // Separately measure Graph apply_changes plus posting rebuild for existing-term topology-preserving edits.
 for(unsigned i=0;i<128;++i){
   unsigned sj=i%f.f.ss,pj=i/f.f.ss;
   auto a=s(sj),b=p(pj),c=s((sj+1)%f.f.ss);
   std::istringstream del(line({a,b,common})),add(line({a,b,c}));
   auto start=Clock::now();auto d=g.apply_changes(del,Store::Edit::Delete),ins=g.apply_changes(add,Store::Edit::Insert);g.rebuild_postings();auto dt=elapsed(start);
   need(d==1&&ins==1,"rebuild edit");auto si=g.lookup(a),pi=g.lookup(b),oi=g.lookup(c),ci=g.lookup(common);
   need(si&&pi&&oi&&ci&&g.eager_count(si,pi,ci)==0&&g.eager_count(si,pi,oi)==1&&before.eager_count(before.lookup(a),before.lookup(b),before.lookup(common))==1,"rebuild exact targeted");
   samples.push_back({i,dt,2});
 }
 auto total=elapsed(wall);
 // Exhaustively scan numeric triples and match lexical independent oracle.
 Rows wanted=f.rows;
 for(unsigned i=0;i<128;++i){unsigned sj=i%f.f.ss,pj=i/f.f.ss;need(wanted.erase({s(sj),p(pj),common})==1&&wanted.insert({s(sj),p(pj),s((sj+1)%f.f.ss)}).second,"rebuild oracle");}
 std::string before_digest,after_digest;
 for(const auto* gg:{&before,static_cast<const Graph*>(&g)}){
   const auto& expected=gg==&before?f.rows:wanted;
   Graph::Cursor cur;cur.reset(*gg,{0,0,0});triplebit::detail::Triple t;Rows got;
   // Graph public term dictionary accessor, verified source below.
   while(cur.next(t))need(got.emplace(gg->term(t[0]),gg->term(t[1]),gg->term(t[2])).second,"rebuild duplicate");
   need(got==expected,"rebuild exact full RDF");if(gg==&before)before_digest=row_digest(got);else after_digest=row_digest(got);
 }
 output(sh,"rebuild",samples,total,wanted.size(),before_digest,after_digest);
}
}
int main(int argc,char** argv){
 if(!barrier())return 2;
 try{
  need(argc==3,"shape op");const std::string sh=argv[1],op=argv[2];const auto f=fixture(shape(sh));
  if(op=="build")build_case(f,sh);
  else if(op=="write-stage")write_case(f,sh);
  else if(op=="rebuild")rebuild_case(f,sh);
  else read_case(f,sh,op);
  return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
