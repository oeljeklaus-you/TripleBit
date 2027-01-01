#pragma once
// B1 W clean source-only performance helper common component.
// No compiler or native authority. Future exact matched compiler-only source
// and separately proven protected no-file timing guard are required.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cerrno>
#include <cstdint>
#include <iostream>
#include <memory>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#include <openssl/evp.h>
#include <unistd.h>
#if !defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) || TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 0
#error "fixed MCS=0"
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "fixed S2=1"
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION != 1
#error "fixed B1=1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_B1_DUAL_POSTING_OVERRIDES) && TRIPLEBIT_PRIVATE_MEMORY_B1_DUAL_POSTING_OVERRIDES != 1
#error "exact dual posting macro absent or 1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) || defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC) || defined(TRIPLEBIT_ECPP_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS) || defined(TRIPLEBIT_PRIVATE_MEMORY_MISSING_DELETE_PRECLONE) || defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_TEST_HOOK) || defined(TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_CALLBACK) || defined(TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_TEST_HOOK) || defined(TRIPLEBIT_B1_PHASE_DIAGNOSTIC)
#error "no other candidate or diagnostic macro"
#endif
namespace {
using triplebit::Store;
using triplebit::Query;
using triplebit::experimental::MemorySession;
using Triple=std::array<std::string,3>;
using Rows=std::set<Triple>;
using Clock=std::chrono::steady_clock;
void need(bool b,const char* m){if(!b)throw std::runtime_error(m);}
static bool prework_barrier() noexcept {
  constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
  unsigned char grant=0, extra=0;
  ssize_t k;
  do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
  if(k!=0)return false;
  do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
  if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
  do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
  if(k!=1||grant!='G')return false;
  do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
  return k==0;
}
struct Sha {
  std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> ctx{EVP_MD_CTX_new(),EVP_MD_CTX_free};
  Sha(){need(ctx&&EVP_DigestInit_ex(ctx.get(),EVP_sha256(),nullptr)==1,"SHA256 init");}
  void update(std::string_view data){need(EVP_DigestUpdate(ctx.get(),data.data(),data.size())==1,"SHA256 update");}
  std::string finish(){std::array<unsigned char,EVP_MAX_MD_SIZE> out{};unsigned n=0;need(EVP_DigestFinal_ex(ctx.get(),out.data(),&n)==1&&n==32,"SHA256 finish");std::string s;for(unsigned i=0;i<n;++i){constexpr char h[]="0123456789abcdef";s+=h[out[i]>>4];s+=h[out[i]&15];}return s;}
};
std::string sha(std::string_view s){Sha h;h.update(s);return h.finish();}

struct Spec {
 unsigned group;const char *label,*kind;unsigned n,hubs;bool original,low;
 Triple old_row,new_row;std::size_t count,input_rows,slots,seed_rows,odd_rows,changed,deleted,inserted;
 unsigned parity[2][2];
 const char *input_sha,*setup_sha,*seed_sha,*odd_sha,*final_sha,*receipt_sha,*sample_sha;
};
static std::vector<Spec> all_specs(){return {
  {0,"W1","swap",4096,512,true,false,{"<urn:b1m:s0511>","<urn:b1m:p>","<urn:b1m:o0511>"},{"<urn:b1m:s0512>","<urn:b1m:p>","<urn:b1m:alt0511>"},1024,11264,17413,11265,11265,1024,1024,1024,{{1,1},{1,1}},"749d7e8ac57bbc52bd59fa2bbcabf7a49e235b945f13eab6a5db45ab90aee6fc","bbfb28ab24ec4875f604f38a29a0196e3b7d39a68d4cfb5c1439692af4784e21","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","0006cf105c3d68603472d7ac5d3624eb8918f9d7568250625e5d520bac5cbcf6","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","ed005146314471daf62ac4c18342e4018eed83238c1b1d4c8ca062fe7eb0e456","6cb2db886f031035ec3558e6ab2dd8ce73e092803de8556a0694825e81a5f625"},
  {0,"W2","swap",8192,1024,false,false,{"<urn:b1m:s4095>","<urn:b1m:p>","<urn:b1m:o4095>"},{"<urn:b1m:s4094>","<urn:b1m:p>","<urn:b1m:alt4095>"},1024,20480,30725,20481,20481,1024,1024,1024,{{1,1},{1,1}},"2eeb486e0514e748346ec00198545f064867b9c1d9dae722fd5ea3a2d22bbfc1","bbfb28ab24ec4875f604f38a29a0196e3b7d39a68d4cfb5c1439692af4784e21","b60f35bf2721fa58e4e92ac67eed40023f89a252c31efe37043e71ca0028067f","97b0706a6c27df39cce6694af9c3b11ecb2e53278cc2de5c26950738425286a0","b60f35bf2721fa58e4e92ac67eed40023f89a252c31efe37043e71ca0028067f","3ee1df93aa8a56c893464e39505d5404f4cd5e8ace10b18222698fd1f0b40712","6cb2db886f031035ec3558e6ab2dd8ce73e092803de8556a0694825e81a5f625"},
  {0,"W3","swap",4097,512,false,false,{"<urn:b1m:s4096>","<urn:b1m:p>","<urn:b1m:o4096>"},{"<urn:b1m:s4096>","<urn:b1m:p>","<urn:b1m:alt4096>"},1024,11266,17416,11267,11267,1024,1024,1024,{{1,1},{1,1}},"df3792faef9e1244e5df62f4a77709a740d92112caa5ce65d2b8d32a7f2bd5ff","bbfb28ab24ec4875f604f38a29a0196e3b7d39a68d4cfb5c1439692af4784e21","81e64d1ba1652a852afcdaa7baaaeec6532a4a3f510a92a69e1b8f1a34b7947e","08853d68d58f1b6580b001815d60bb0c432b10d44fa6d1045d0e3200aa5ce651","81e64d1ba1652a852afcdaa7baaaeec6532a4a3f510a92a69e1b8f1a34b7947e","a0a32dc737fda0604a0fad9228fbae3b28bc357c32d00ad14fda95e531afc5e9","6cb2db886f031035ec3558e6ab2dd8ce73e092803de8556a0694825e81a5f625"},
  {0,"W4","swap",4096,512,true,false,{"<urn:b1m:s0511>","<urn:b1m:p>","<urn:b1m:o0511>"},{"<urn:b1m:s0511>","<urn:b1m:p>","<urn:b1m:alt1025>"},1024,11264,17413,11265,11265,1024,1024,1024,{{1,1},{1,1}},"749d7e8ac57bbc52bd59fa2bbcabf7a49e235b945f13eab6a5db45ab90aee6fc","bbfb28ab24ec4875f604f38a29a0196e3b7d39a68d4cfb5c1439692af4784e21","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","d06e6b8d1d170706a63f8e75812c2d3499f22f3492fb5e378fc842315ba2e435","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","545ce3410c274884aab892c21ec1d2d6021b0fa56679388bade628ad9abdf809","6cb2db886f031035ec3558e6ab2dd8ce73e092803de8556a0694825e81a5f625"},
  {1,"W5","swap",4096,512,true,false,{"<urn:b1m:s0511>","<urn:b1m:p>","<urn:b1m:o0511>"},{"<urn:b1m:s1025>","<urn:b1m:p>","<urn:b1m:alt0511>"},1024,11264,17413,11265,11265,1024,1024,1024,{{1,1},{1,1}},"749d7e8ac57bbc52bd59fa2bbcabf7a49e235b945f13eab6a5db45ab90aee6fc","bbfb28ab24ec4875f604f38a29a0196e3b7d39a68d4cfb5c1439692af4784e21","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","859845d874c9daa86ab84f160aa736771a595c9e4e06e2760e3cbd998109b364","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","c97f9bcc6870e9b85a1b32277dbd148e28e73afc49519487baf8d114173af007","6cb2db886f031035ec3558e6ab2dd8ce73e092803de8556a0694825e81a5f625"},
  {1,"W6","swap",4096,512,true,true,{"<urn:b1m:s0511>","<urn:b1m:p>","<urn:b1m:o0511>"},{"<urn:b1m:s0512>","<urn:b1m:p>","<urn:b1m:alt0511>"},1024,11264,17413,11264,11264,1024,1024,1024,{{1,1},{1,1}},"749d7e8ac57bbc52bd59fa2bbcabf7a49e235b945f13eab6a5db45ab90aee6fc","9ec428be4281616f43c85fc510cf0f6a89fe755b22587cefb207467b88df7e1a","742a039b60e0bd220fc1192fdb484882c997a51366b5d6172b930783bb9ff34f","234fba50bcc39765e6405260aa811fc45a8859edbf879b44cc5e20d436246008","742a039b60e0bd220fc1192fdb484882c997a51366b5d6172b930783bb9ff34f","ed005146314471daf62ac4c18342e4018eed83238c1b1d4c8ca062fe7eb0e456","6cb2db886f031035ec3558e6ab2dd8ce73e092803de8556a0694825e81a5f625"},
  {1,"W7","oneop",4096,512,true,false,{"<urn:b1m:s0002>","<urn:b1m:p>","<urn:b1m:o0002>"},{"<urn:b1m:s0002>","<urn:b1m:p>","<urn:b1m:o0002>"},1024,11264,17413,11265,11264,1024,512,512,{{1,0},{0,1}},"749d7e8ac57bbc52bd59fa2bbcabf7a49e235b945f13eab6a5db45ab90aee6fc","bbfb28ab24ec4875f604f38a29a0196e3b7d39a68d4cfb5c1439692af4784e21","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","742a039b60e0bd220fc1192fdb484882c997a51366b5d6172b930783bb9ff34f","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","b571a375804f09665df6eea6e3b87029016524113d89cf31faed4236cb6b9ec4","6cb2db886f031035ec3558e6ab2dd8ce73e092803de8556a0694825e81a5f625"},
  {1,"W8","noop",4096,512,true,false,{"<urn:b1m:s0123>","<urn:b1m:p>","<urn:b1m:alt0123>"},{"<urn:b1m:s0000>","<urn:b1m:p>","<urn:b1m:o0000>"},8192,11264,17413,11265,11265,0,0,0,{{0,0},{0,0}},"749d7e8ac57bbc52bd59fa2bbcabf7a49e235b945f13eab6a5db45ab90aee6fc","bbfb28ab24ec4875f604f38a29a0196e3b7d39a68d4cfb5c1439692af4784e21","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","7e38b903c7dc34ec0463bd058616b1de163d65c0ecc0fec2fe7184c3e2b83502","b1de0d77d4bde5c5802ad414eda45362f8592f2df592c554d19533723f73ffe4","82d8b8e5d3169495e1970e181b2a43e480bcea19f68b057363f59a35dd30ed3a"},
};}
std::string iri(std::string_view x){return "<urn:b1m:"+std::string(x)+">";}
std::string slot(std::string_view x,unsigned i){const auto d=std::to_string(i);need(d.size()<=4,"fixed ordinal");return iri(std::string(x)+std::string(4-d.size(),'0')+d);}
std::string number(unsigned n){return "\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
const std::string a=iri("a"),p=iri("p"),q=iri("q"),r=iri("r");
std::string line(const Triple& t){return t[0]+" "+t[1]+" "+t[2]+" .";}
std::string bag(const Rows& rows){std::string b;for(const auto& t:rows)b+=line(t)+"\n";return b;}
Triple triple(unsigned si,unsigned oi,bool alias=false){return {slot("s",si),p,slot(alias?"alt":"o",oi)};}
const Triple trigger{slot("x",0),a,slot("y",1)},lowrow=triple(2,2);
std::vector<Triple> ordered(const Spec& x){
  std::vector<Triple> out;
  for(unsigned i=0;i<x.n;++i){
    out.push_back({slot("s",i),a,slot("alt",i)});out.push_back(triple(i,i));
    if(i<x.hubs){
      if(x.original){out.push_back({slot("s",i),q,i==7?number(7):slot("q",i)});out.push_back({slot("o",i),r,slot("r",i)});}
      else {auto d=std::to_string(i);need(d.size()<=4,"fixed ordinal");d=std::string(4-d.size(),'0')+d;out.push_back({slot("s",i),q,iri("q"+d+"-00")});out.push_back({slot("o",i),r,iri("r"+d+"-00")});}
    }
  }
  for(unsigned i=0;i<2048;++i)out.push_back({slot("x",i),a,slot("y",i)});
  return out;
}
struct Operation{std::optional<Triple> erase,insert;};
Operation operation(const Spec& x,std::size_t i){
  if(std::string_view(x.kind)=="swap")return i%2==0?Operation{x.old_row,x.new_row}:Operation{x.new_row,x.old_row};
  if(std::string_view(x.kind)=="oneop")return i%2==0?Operation{x.old_row,std::nullopt}:Operation{std::nullopt,x.old_row};
  need(std::string_view(x.kind)=="noop","fixed kind");return {x.old_row,x.new_row};
}
std::string request(const Operation& op){
  std::string out;
  if(op.erase)out="DELETE DATA { "+line(*op.erase)+" }";
  if(op.insert){if(!out.empty())out+="; ";out+="INSERT DATA { "+line(*op.insert)+" }";}
  need(!out.empty()&&out.size()<512,"fixed request");return out;
}
std::pair<unsigned,unsigned> update_oracle(Rows& rows,const Operation& op){
  const unsigned d=op.erase?static_cast<unsigned>(rows.erase(*op.erase)):0;
  const unsigned i=op.insert?static_cast<unsigned>(rows.insert(*op.insert).second):0;
  return {d,i};
}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
void exact_graph(const Store& graph,const Rows& want,const char* digest){
  Rows found;std::size_t count=0;
  graph.select(parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"),[&](const Store::Row& row){
    need(row.size()==3,"exact typed triple width");found.insert(Triple{std::string(row[0]),std::string(row[1]),std::string(row[2])});++count;
  });
  need(count==found.size()&&count==graph.size()&&found==want&&sha(bag(want))==digest,"exact full typed lexical graph");
}
Store ready(const Spec& x,Rows& base){
  const auto input=ordered(x);std::set<std::string> ids;std::string text;
  for(const auto& t:input){need(base.insert(t).second,"unique ordered seed");for(const auto& v:t)ids.insert(v);text+=line(t)+"\n";}
  need(input.size()==x.input_rows&&ids.size()+1==x.slots&&x.slots>=16384&&sha(text)==x.input_sha,"exact ordered seed/dictionary slots");
  auto g=[&]{std::istringstream in(text);return Store::build(in);}();
  std::string{}.swap(text);
  need(g.size()==base.size(),"exact root graph");
  for(const auto& v:trigger)need(ids.contains(v),"known freeze trigger");
  for(const auto* t:{&x.old_row,&x.new_row})for(const auto& v:*t)need(ids.contains(v),"known fixed operation terms");
  std::string setup;
  auto stage=[&](const Operation& op){const auto want=update_oracle(base,op);auto req=request(op);setup+=req+"\n";std::istringstream in(req);auto st=MemorySession::stage(g,in,{});need(st.changes.deleted==want.first&&st.changes.inserted==want.second,"exact freeze/lower setup");g=std::move(st.store);};
  stage({std::nullopt,trigger});if(x.low)stage({lowrow,std::nullopt});
  need(sha(setup)==x.setup_sha&&base.size()==x.seed_rows,"exact setup receipt");exact_graph(g,base,x.seed_sha);return g;
}
std::vector<std::size_t> sampled(const Spec& x){
  std::vector<std::size_t> out;for(unsigned p0=0;p0<2;++p0)for(std::size_t j=0;j<256;++j)out.push_back(2*((2*j+1)*(x.count/2)/512)+p0);
  std::sort(out.begin(),out.end());need(out.size()==512&&std::adjacent_find(out.begin(),out.end())==out.end()&&out.back()<x.count,"exact fixed ordinals");
  std::string text;for(auto i:out){if(!text.empty())text+=' ';text+=std::to_string(i);}text+='\n';need(sha(text)==x.sample_sha,"fixed ordinal digest");return out;
}
std::uint64_t ns(Clock::duration t){const auto v=std::chrono::duration_cast<std::chrono::nanoseconds>(t).count();need(v>0,"positive monotonic nanoseconds");return static_cast<std::uint64_t>(v);}
struct Sample{std::size_t ordinal;std::uint64_t direct,full;unsigned d,a;};
void emit_le(std::uint64_t v,unsigned bytes){for(unsigned i=0;i<bytes;++i)std::cout.put(static_cast<char>((v>>(8*i))&255));}
void run(const Spec& x){
  Rows base;auto current=ready(x,base);
  Rows odd=base,back;const auto d0=update_oracle(odd,operation(x,0));back=odd;const auto d1=update_oracle(back,operation(x,1));
  need(back==base&&odd.size()==x.odd_rows&&sha(bag(odd))==x.odd_sha&&d0==std::pair{x.parity[0][0],x.parity[0][1]}&&d1==std::pair{x.parity[1][0],x.parity[1][1]},"exact parity graphs and receipts");
  const std::array<std::string,2> requests{request(operation(x,0)),request(operation(x,1))};
  const auto ask_old=parse("ASK WHERE { "+line(x.old_row)+" }");
  const auto ask_new=parse("ASK WHERE { "+line(x.new_row)+" }");
  const bool same=x.old_row==x.new_row;
  const auto probes=[&](const Store& g,const Rows& want){
    need(g.size()==want.size()&&g.ask(ask_old)==want.contains(x.old_row),"exact cardinality/old probe");
    if(!same)need(g.ask(ask_new)==want.contains(x.new_row),"exact new probe");
  };
  // Exactly two fixed untimed warm stages return the initial graph.
  for(unsigned i=0;i<2;++i){const Store prev=current;std::istringstream in(requests[i]);auto st=MemorySession::stage(current,in,{});need(st.changes.deleted==x.parity[i][0]&&st.changes.inserted==x.parity[i][1],"exact warm receipt");probes(prev,i==0?base:odd);current=std::move(st.store);probes(current,i==0?odd:base);}
  exact_graph(current,base,x.seed_sha);
  const auto ordinals=sampled(x);std::size_t next=0;std::vector<Sample> samples;samples.reserve(ordinals.size());
  std::vector<std::pair<unsigned char,unsigned char>> receipts(x.count);
  std::uint64_t direct=0,d_total=0,a_total=0,changed=0;
  const auto start=Clock::now();
  for(std::size_t i=0;i<x.count;++i){
    const auto parity=i%2;const auto full_start=Clock::now();
    std::uint64_t dn,d,a0;
    {
      const Store previous=current;
      std::istringstream in(requests[parity]);
      const auto direct_start=Clock::now();auto staged=MemorySession::stage(current,in,{});const auto direct_end=Clock::now();
      dn=ns(direct_end-direct_start);d=staged.changes.deleted;a0=staged.changes.inserted;
      need(d==x.parity[parity][0]&&a0==x.parity[parity][1],"exact timed change receipt");
      receipts[i]={static_cast<unsigned char>(d),static_cast<unsigned char>(a0)};d_total+=d;a_total+=a0;changed+=bool(d||a0);
      probes(previous,parity?odd:base);current=std::move(staged.store);probes(current,parity?base:odd);
    }
    const auto full_end=Clock::now();direct+=dn;
    if(next<ordinals.size()&&ordinals[next]==i){samples.push_back({i,dn,ns(full_end-full_start),static_cast<unsigned>(d),static_cast<unsigned>(a0)});++next;}
    // Periodic complete graph checks are in enclosing wall, not in sampled
    // full window. Every 128 accepted attempts returns the exact seed graph.
    if((i+1)%128==0)exact_graph(current,base,x.seed_sha);
  }
  const auto wall=ns(Clock::now()-start);
  need(d_total==x.deleted&&a_total==x.inserted&&changed==x.changed&&next==512&&direct<=wall,"exact full accepted work and clocks");
  Rows expected=base;Sha transcript;
  for(std::size_t i=0;i<x.count;++i){const auto op=operation(x,i);const auto [d,a0]=update_oracle(expected,op);need(receipts[i]==std::pair{static_cast<unsigned char>(d),static_cast<unsigned char>(a0)},"independent ordered exact receipt replay");const auto& t=requests[i%2];transcript.update(std::to_string(i)+"|"+std::to_string(d)+"|"+std::to_string(a0)+"|"+std::to_string(t.size())+"|");transcript.update(t);transcript.update("\n");}
  need(expected==base&&transcript.finish()==x.receipt_sha,"exact terminal ordered receipt and seed");exact_graph(current,expected,x.final_sha);
  std::cout<<"DSDM_CLASS "<<x.label<<' '<<x.count<<' '<<d_total<<' '<<a_total<<' '<<direct<<' '<<wall<<' '<<x.seed_sha<<' '<<x.final_sha<<' '<<x.receipt_sha<<' '<<samples.size()<<"\n";
  for(auto s:samples){emit_le(s.ordinal,4);emit_le(s.direct,8);emit_le(s.full,8);emit_le(s.d,1);emit_le(s.a,1);}std::cout<<"\n";
}
int fixed_main(unsigned group,int argc){
  if(argc!=1||group>1)return 78;
  if(!prework_barrier())return 78;
  try{std::size_t n=0;for(const auto& x:all_specs())if(x.group==group){run(x);++n;}need(n==4,"exact WA/WB class inventory");std::cout<<"DSDM_CLEAN_STAGE_TERMINAL "<<group<<' '<<n<<"\n";return std::cout?0:1;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
} // namespace
