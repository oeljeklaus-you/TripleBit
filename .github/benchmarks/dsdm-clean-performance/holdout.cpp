// DSDM tiny-dispatch fixed holdout helper, source-only HARD candidate.
// Exact compiler-only candidate: native launch needs a separate protected runtime review.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "sparql/syntax.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <map>
#include <memory>
#include <numeric>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>
#include <utility>
#include <openssl/evp.h>
#include <unistd.h>
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE != 1
#error "exact both-role clean DSDM ON"
#endif
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP)
#error "no diagnostic or unrelated feature macro in clean performance helper"
#endif
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Edge=std::tuple<std::size_t,std::size_t,std::size_t>;
using Rows=std::set<Edge>;
using Lex=std::tuple<std::string,std::string,std::string>;
using LexRows=std::set<Lex>;
using Pairs=std::multiset<std::pair<std::string,std::string>>;
using Clock=std::chrono::steady_clock;
void need(bool b,const char* m){if(!b)throw std::runtime_error(m);}
// Generated from exact predeclared pure oracle; no runtime input or role flag.
struct Op { bool ins; Rows rows; };
using Ops=std::vector<Op>;
struct Spec {
 unsigned group; const char *label,*kind; std::size_t initial_count,count,deleted,inserted,anchors;
 std::array<Ops,2> ops;
 const char *input_sha,*anchor_req_sha,*seed_sha,*final_sha,*receipt_sha,*sample_sha;
};
static std::vector<Spec> all_specs(){return {
  {4,"H01_tiny64_changed","sparse",64,8192,4096,4096,64,std::array<Ops,2>{Ops{Op{false,Rows{Edge{0,0,0}}}},Ops{Op{true,Rows{Edge{0,0,0}}}}},"6d05d3937330de24ddc50655069f2c9de359c5ab4f33e87f07662ec05a29b99f","7440b093e74b44a13dc2011daf3d93131cfac876932e4f532a0757fbef2a1609","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","90902bc34e3c868f613f88390564d95b6a7746e597c2e6a286a893839d4eac14","75bd8c528d8c5148d8a852b4f0e9cee6fe4328ffc3a25a2e9317d8ae744e2c36"},
  {4,"H02_tiny64_writer_known_noop","sparse",64,32768,0,0,64,std::array<Ops,2>{Ops{Op{true,Rows{Edge{0,0,0}}}},Ops{Op{false,Rows{Edge{0,0,1}}}}},"6d05d3937330de24ddc50655069f2c9de359c5ab4f33e87f07662ec05a29b99f","7440b093e74b44a13dc2011daf3d93131cfac876932e4f532a0757fbef2a1609","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","87d2198ce1bfc38484811fd034345925c406631d6b09840f83951122ee701457","71b93d19724791eda8128b860747825bbf375a164270d8202c78fb30f13e1448"},
  {4,"H03_tiny64_multiop_change_noop","sparse",64,8192,8192,8192,64,std::array<Ops,2>{Ops{Op{false,Rows{Edge{0,0,0}}},Op{true,Rows{Edge{0,0,1}}},Op{true,Rows{Edge{1,0,1}}},Op{false,Rows{Edge{0,0,2}}}},Ops{Op{false,Rows{Edge{0,0,1}}},Op{true,Rows{Edge{0,0,0}}},Op{true,Rows{Edge{1,0,1}}},Op{false,Rows{Edge{0,0,2}}}}},"6d05d3937330de24ddc50655069f2c9de359c5ab4f33e87f07662ec05a29b99f","7440b093e74b44a13dc2011daf3d93131cfac876932e4f532a0757fbef2a1609","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","dd9a922e7ff27bd498c9f96cd2750f47a8f6ff06f3b4f1cef47f7c9f9b637e45","75bd8c528d8c5148d8a852b4f0e9cee6fe4328ffc3a25a2e9317d8ae744e2c36"},
  {5,"H04_boundary_up_4095_4096","sparse",4095,1024,1024,1024,4095,std::array<Ops,2>{Ops{Op{true,Rows{Edge{0,0,1}}},Op{false,Rows{Edge{0,0,1}}}},Ops{Op{true,Rows{Edge{0,0,2}}},Op{false,Rows{Edge{0,0,2}}}}},"27fd1b9f6239daa5be5b3913db52328eb69cba2f154ae3f2455a3619a2492918","aa40df35f5dde651c857656d9cba8ce0568e5b711255a8696c0132b6734dd114","e3474ee3de4fb637b20acaebd150e5c9f2a905b03ed5eb60bd7cb1f67130588e","e3474ee3de4fb637b20acaebd150e5c9f2a905b03ed5eb60bd7cb1f67130588e","ebbb56ed4f05023aeb46e4bbf65e9e1450b14ef0ff915d429d3ae1d929552378","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {5,"H05_boundary_down_4096_4095","sparse",4096,1024,1024,1024,4096,std::array<Ops,2>{Ops{Op{false,Rows{Edge{0,0,0}}},Op{true,Rows{Edge{0,0,0}}}},Ops{Op{false,Rows{Edge{1,0,1}}},Op{true,Rows{Edge{1,0,1}}}}},"a5993388c166fbd223a4607ae11c644bbab317d2ed73352dc926e22ec24a93a3","cc66296c5a155a142b4ee0f6c5e8a14bd1e2f47645bf5245ea57e5fc5eeed436","eed40b689825f76b96ee98dd17fb97fe3924342d14b914f7a7ce51f2021ce07e","eed40b689825f76b96ee98dd17fb97fe3924342d14b914f7a7ce51f2021ce07e","30c86c798edc0c9c4f9f22ae03e92386cee81ff33c90650a3e83761d643956a5","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {5,"H06_dense_bucket_below_boundary","densehole",4095,1024,512,512,64,std::array<Ops,2>{Ops{Op{true,Rows{Edge{63,0,63}}}},Ops{Op{false,Rows{Edge{63,0,63}}}}},"62d3e57f337e44ae41611b916a1647c15a96f1189810e34a1ceae00626589293","7440b093e74b44a13dc2011daf3d93131cfac876932e4f532a0757fbef2a1609","01185505adb720d81714527fc4c0b129872224627a2c3d177b746c1455c39d48","01185505adb720d81714527fc4c0b129872224627a2c3d177b746c1455c39d48","2206c034274c680e1ea5275ec8cbe16ed51dbe0642ec92b4d653487079134b8d","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {6,"H07_jump_cross_multiop","sparse",4094,1024,3072,3072,4094,std::array<Ops,2>{Ops{Op{true,Rows{Edge{0,0,1},Edge{0,0,2}}},Op{true,Rows{Edge{0,0,3}}},Op{false,Rows{Edge{0,0,1},Edge{0,0,2},Edge{0,0,3}}}},Ops{Op{true,Rows{Edge{1,0,0},Edge{1,0,2}}},Op{true,Rows{Edge{1,0,3}}},Op{false,Rows{Edge{1,0,0},Edge{1,0,2},Edge{1,0,3}}}}},"ba2630a7d035a9da1f5d4949325c015f9bb4cd43b430584c5a0d9fd11ed4ac3d","0c5b653d8dca2ad65c75beb75d975c7e488c7186e66385bc08fc2ffd09e37ea0","581ad5aba8f8ad715ebd57d2627adff384bca63cb6cd71197576d5f119086457","581ad5aba8f8ad715ebd57d2627adff384bca63cb6cd71197576d5f119086457","03147c973e6df05963aace6f9b74a75b0ddd331b3417fbcb8a748d115ea2fedb","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {6,"H08_tiny_bucket_large_graph","large_tiny",4098,1024,512,512,4096,std::array<Ops,2>{Ops{Op{false,Rows{Edge{0,1,0}}}},Ops{Op{true,Rows{Edge{0,1,0}}}}},"837d571c084356f371b0ca9de4c8ed4f218c0c63ab7478414749f10b1b9839f1","cc66296c5a155a142b4ee0f6c5e8a14bd1e2f47645bf5245ea57e5fc5eeed436","170e80f1cba545d44dfb2ffb7091b66a93edb296397761ed84c60c513852a087","170e80f1cba545d44dfb2ffb7091b66a93edb296397761ed84c60c513852a087","74fd53ee8473542434662e369e5d4d6d26384cc56887a015085eb859c49232e3","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {6,"H09_many_predicates_boundary","many",4095,1024,1024,1024,4095,std::array<Ops,2>{Ops{Op{true,Rows{Edge{0,1,1}}},Op{false,Rows{Edge{0,1,1}}}},Ops{Op{true,Rows{Edge{0,2,2}}},Op{false,Rows{Edge{0,2,2}}}}},"9d729922cd189c8f692db2e0eef2ee1a2f701a478b29b6327b3487e60dfd0320","aa40df35f5dde651c857656d9cba8ce0568e5b711255a8696c0132b6734dd114","4c2a2147b98cb5bcdba403788bbd19d316556fe4d42c988050583f360bece0a8","4c2a2147b98cb5bcdba403788bbd19d316556fe4d42c988050583f360bece0a8","2237f565a8d5eb21ce35d71d64b29faf0c27a325b6b0ed0858b02a3039ec23c3","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {7,"H10_boundary_known_noop","sparse",4096,2048,0,0,4096,std::array<Ops,2>{Ops{Op{true,Rows{Edge{0,0,0}}}},Ops{Op{false,Rows{Edge{0,0,1}}}}},"a5993388c166fbd223a4607ae11c644bbab317d2ed73352dc926e22ec24a93a3","cc66296c5a155a142b4ee0f6c5e8a14bd1e2f47645bf5245ea57e5fc5eeed436","eed40b689825f76b96ee98dd17fb97fe3924342d14b914f7a7ce51f2021ce07e","eed40b689825f76b96ee98dd17fb97fe3924342d14b914f7a7ce51f2021ce07e","c0a477a5b6d1d270b09726002cc5e86dddf41f0bddb2a31894d4b7b9b0d22b51","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {7,"H11_tiny_unknown_delete","sparse",64,32768,0,0,64,std::array<Ops,2>{Ops{Op{false,Rows{Edge{999999,0,0}}}},Ops{Op{false,Rows{Edge{0,0,999999}}}}},"6d05d3937330de24ddc50655069f2c9de359c5ab4f33e87f07662ec05a29b99f","7440b093e74b44a13dc2011daf3d93131cfac876932e4f532a0757fbef2a1609","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","50b47692153add8337982a351b953d2bdfd80d1cad93ce56808c06839ff96c29","93393a9f9793505d62d85b499f8a01b0a1ca322bbf95d859be641a80b16bfbe9","71b93d19724791eda8128b860747825bbf375a164270d8202c78fb30f13e1448"},
};}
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
std::string term(std::size_t n){need(n<100000000,"term range");auto d=std::to_string(n);return "<urn:dsdm:v"+std::string(8-d.size(),'0')+d+">";}
std::string pred(std::size_t p){return "<urn:dsdm:p"+std::to_string(p)+">";}
Lex lex(Edge e){return {term(std::get<0>(e)),pred(std::get<1>(e)),term(std::get<2>(e))};}
std::string row(Edge e){auto [s,p,o]=lex(e);return s+" "+p+" "+o+" .";}
std::string bag(const Rows& rs){std::string s;for(auto e:rs)s+=row(e)+"\n";return s;}
std::string request(bool in,const Rows& rs){std::string s=in?"INSERT DATA { ":"DELETE DATA { ";for(auto e:rs)s+=row(e)+" ";return s+"}";}
std::string request_list(const Ops& ops){
  std::string text;
  for(const auto& op:ops){if(!text.empty())text+="; ";text+=request(op.ins,op.rows);}
  return text;
}
Rows seed(const Spec& x){
  Rows r;const std::string_view kind=x.kind;
  if(kind=="densehole"){for(std::size_t s=0;s<64;++s)for(std::size_t o=0;o<64;++o)if(s!=63||o!=63)r.emplace(s,0,o);}
  else if(kind=="large_tiny"){for(std::size_t i=0;i<4096;++i)r.emplace(i,0,i);r.emplace(0,1,0);r.emplace(1,1,1);}
  else if(kind=="many"){for(std::size_t i=0;i<4095;++i)r.emplace(i,i%8,i);}
  else{need(kind=="sparse","exact holdout seed shape");for(std::size_t i=0;i<x.initial_count;++i)r.emplace(i,0,i);}
  need(r.size()==x.initial_count,"exact initial holdout size");return r;
}
std::vector<std::size_t> sampled(const Spec& x){
  std::vector<std::size_t> r;for(unsigned p=0;p<2;++p)for(std::size_t j=0;j<512;++j)r.push_back(2*((2*j+1)*(x.count/2)/1024)+p);
  std::sort(r.begin(),r.end());need(r.size()==1024&&std::adjacent_find(r.begin(),r.end())==r.end()&&r.back()<x.count,"sample ordinals");
  std::string text;for(auto i:r){if(!text.empty())text+=' ';text+=std::to_string(i);}text+='\n';need(sha(text)==x.sample_sha,"exact sample ordinal digest");return r;
}
triplebit::Query query(const std::string& text){std::istringstream s(text);return triplebit::parse_query(s);}
LexRows all(const Store& graph){
  LexRows rows;std::size_t n=0;
  graph.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){need(r.size()==3,"exact full width");rows.emplace(r[0],r[1],r[2]);++n;});
  need(n==rows.size()&&n==graph.size(),"exact graph cardinality");return rows;
}
Pairs endpoint(const Store& g,const std::string& q){
  Pairs r;g.select(query(q),[&](const Store::Row& v){need(v.size()==2,"endpoint width");r.emplace(v[0],v[1]);});return r;
}
void verify(const Store& g,const Rows& expected,const Rows& probes){
  LexRows rows;for(auto e:expected)rows.insert(lex(e));need(all(g)==rows,"exact full lexical graph");
  for(auto e:probes){const auto [s,p,o]=lex(e);Pairs so,os;for(const auto& [a,b,c]:rows){if(a==s)so.emplace(b,c);if(c==o)os.emplace(a,b);}
    need(endpoint(g,"SELECT ?p ?o WHERE { "+s+" ?p ?o }")==so,"exact SO posting bag");
    need(endpoint(g,"SELECT ?s ?p WHERE { ?s ?p "+o+" }")==os,"exact OS posting bag");
    need(g.ask(query("ASK WHERE { "+row(e)+" }"))==expected.contains(e),"exact ASK");
  }
  std::size_t count=0;g.select(query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"),[&](const Store::Row& r){need(r.size()==1,"count width");need(r[0]=="\""+std::to_string(expected.size())+"\"^^<http://www.w3.org/2001/XMLSchema#integer>","exact COUNT");++count;});need(count==1,"count row");
}
Rows probes(const Spec& x,const Rows& base){
  Rows r;need(!base.empty(),"nonempty holdout base");r.insert(*base.begin());r.insert(*base.rbegin());
  for(const auto& ops:x.ops)for(const auto& op:ops)r.insert(op.rows.begin(),op.rows.end());return r;
}
// Exact unchanged parser source uses one 64-byte charge per input byte,
// one 4*sizeof(Step) and subject/predicate lexical copies (8x) per plain triple,
// one UpdateOperation/group/template fixed charge. Absolute IRIs have no BASE,
// prefix expansion, list, blank, variable, graph-name or shorthand charges.
constexpr std::size_t anchor_batch=128;
constexpr std::size_t stage_workspace=4*1024*1024;
static_assert(sizeof(triplebit::Query::Step)<=512);
static_assert(sizeof(triplebit::Query::Group)<=128);
static_assert(sizeof(triplebit::detail::UpdateOperation)<=1024);
static_assert(sizeof(triplebit::detail::UpdateTemplate)<=128);
void bound_anchor_request(std::size_t rows,std::size_t bytes){
  need(rows>0&&rows<=anchor_batch&&bytes==15+58*rows,"exact bounded plain anchor DELETE DATA grammar");
  const auto actual_abi_upper=64*bytes+rows*(4*sizeof(triplebit::Query::Step)+8*(20+13))+4*(sizeof(triplebit::detail::UpdateOperation)+sizeof(triplebit::Query::Group)+sizeof(triplebit::Query::Step))+2*sizeof(triplebit::detail::UpdateTemplate);
  const auto conservative=64*bytes+rows*(4*512+8*(20+13))+4*(1024+128+512)+2*128;
  need(actual_abi_upper<=conservative&&conservative<=778944&&conservative<stage_workspace&&rows*58<stage_workspace,"exact parser and bounded in-memory staging workspace");
}
void bound_request_list(const Ops& ops,const std::string& text){
  std::size_t rows=0;for(const auto& op:ops)rows+=op.rows.size();
  need(!ops.empty()&&ops.size()<=4&&rows>0&&rows<=8,"fixed plain multi-operation grammar");
  const auto fixed=4*(sizeof(triplebit::detail::UpdateOperation)+sizeof(triplebit::Query::Group)+sizeof(triplebit::Query::Step))+2*sizeof(triplebit::detail::UpdateTemplate);
  const auto actual=64*text.size()+rows*(4*sizeof(triplebit::Query::Step)+8*(20+13))+ops.size()*fixed;
  const auto upper=64*text.size()+rows*(4*512+8*(20+13))+ops.size()*(4*(1024+128+512)+2*128);
  need(actual<=upper&&upper<=60016&&upper<stage_workspace&&rows*58<stage_workspace,"exact bounded multi-operation parser/stage charge");
}
Store ready_seed(const Spec& x,const Rows& base){
  std::set<std::size_t> ns;Rows anchors;for(auto [s,p,o]:base){ns.insert(s);ns.insert(o);}
  for(auto v:ns)anchors.emplace(v,9,v);
  need(anchors.size()==x.anchors&&base.size()==x.initial_count&&sha(bag(base))==x.seed_sha,"fixed seed and anchors");
  auto graph=[&]{std::string in=bag(anchors)+bag(base);need(sha(in)==x.input_sha,"exact anchor-first source bytes");std::istringstream stream(in);return Store::build(stream);}(); // Release setup text before any anchor staging.
  need(graph.size()==base.size()+anchors.size(),"exact setup graph count");
  Sha receipt;Rows chunk;std::size_t removed=0;
  auto flush=[&]{if(chunk.empty())return;auto t=request(false,chunk);bound_anchor_request(chunk.size(),t.size());receipt.update(t);receipt.update("\n");std::istringstream q(t);auto staged=MemorySession::stage(graph,q,{});need(staged.changes.deleted==chunk.size()&&staged.changes.inserted==0,"exact setup anchor delete");removed+=chunk.size();graph=std::move(staged.store);chunk.clear();};
  for(auto e:anchors){chunk.insert(e);if(chunk.size()==anchor_batch)flush();}flush();
  need(removed==anchors.size()&&receipt.finish()==x.anchor_req_sha,"exact anchor cleanup transcript");
  verify(graph,base,probes(x,base));return graph;
}
void expected_step(Rows& r,const Ops& ops,std::uint64_t& d,std::uint64_t& a){
  d=a=0;for(const auto& op:ops)for(auto v:op.rows){if(op.ins)a+=r.insert(v).second;else d+=r.erase(v);}
}
std::uint64_t ns(Clock::duration t){auto v=std::chrono::duration_cast<std::chrono::nanoseconds>(t).count();need(v>0,"positive monotonic duration");return static_cast<std::uint64_t>(v);}
struct Sample{std::size_t ordinal;std::uint64_t direct,full;unsigned d,a;};
void emit_le(std::uint64_t v,unsigned bytes){for(unsigned i=0;i<bytes;++i)std::cout.put(static_cast<char>((v>>(8*i))&255));}
void run(const Spec& x){
  const Rows base=seed(x);const auto probe=probes(x,base);
  const std::array<std::string,2> text{request_list(x.ops[0]),request_list(x.ops[1])};
  for(unsigned parity=0;parity<2;++parity)bound_request_list(x.ops[parity],text[parity]);
  std::array<std::pair<unsigned,unsigned>,2> expected_receipts{};
  {auto expected=base;for(unsigned i=0;i<2;++i){std::uint64_t d,a;expected_step(expected,x.ops[i],d,a);need(d<=255&&a<=255,"bounded exact per-request count");expected_receipts[i]={static_cast<unsigned>(d),static_cast<unsigned>(a)};}need(expected==base,"exact parity cycle restores graph");}
  // Same original two setup builds and 32 unmeasured warmups on independent graph.
  {auto w=ready_seed(x,base);auto expected=base;for(std::size_t i=0;i<32;++i){std::uint64_t d,a;expected_step(expected,x.ops[i%2],d,a);std::istringstream q(text[i%2]);auto st=MemorySession::stage(w,q,{});need(st.changes.deleted==d&&st.changes.inserted==a,"exact holdout warmup");w=std::move(st.store);}verify(w,expected,probe);}
  auto current=ready_seed(x,base);const Store pinned=current;Rows expected=base;
  const auto ordinals=sampled(x);std::size_t next=0;std::vector<Sample> samples;samples.reserve(ordinals.size());
  std::vector<std::pair<unsigned char,unsigned char>> receipts(x.count);
  std::uint64_t direct=0,d_total=0,a_total=0;
  const auto start=Clock::now();
  for(std::size_t i=0;i<x.count;++i){
    const auto full_start=Clock::now();
    std::istringstream q(text[i%2]);
    const auto direct_start=Clock::now();auto staged=MemorySession::stage(current,q,{});const auto direct_end=Clock::now();
    auto d=staged.changes.deleted,a=staged.changes.inserted;
    need(d==expected_receipts[i%2].first&&a==expected_receipts[i%2].second,"exact holdout timed operation receipt");
    receipts[i]={static_cast<unsigned char>(d),static_cast<unsigned char>(a)};d_total+=d;a_total+=a;
    current=std::move(staged.store);const auto full_end=Clock::now();
    const auto dn=ns(direct_end-direct_start);need(dn<=UINT64_MAX-direct,"bounded direct sum");direct+=dn;
    if(next<ordinals.size()&&ordinals[next]==i){samples.push_back({i,dn,ns(full_end-full_start),static_cast<unsigned>(d),static_cast<unsigned>(a)});++next;}
  }
  const auto wall=ns(Clock::now()-start);
  need(d_total==x.deleted&&a_total==x.inserted&&next==1024&&direct<=wall,"exact holdout accepted totals and clocks");
  Sha transcript;for(std::size_t i=0;i<x.count;++i){std::uint64_t d,a;expected_step(expected,x.ops[i%2],d,a);need(receipts[i]==std::pair{static_cast<unsigned char>(d),static_cast<unsigned char>(a)},"exact off-clock independent receipt replay");const auto& t=text[i%2];transcript.update(std::to_string(i)+"|"+std::to_string(d)+"|"+std::to_string(a)+"|"+std::to_string(t.size())+"|");transcript.update(t);transcript.update("\n");}
  need(expected.size()==x.initial_count&&sha(bag(expected))==x.final_sha&&transcript.finish()==x.receipt_sha,"exact holdout canonical graph and request/receipt hash");
  verify(current,expected,probe);verify(pinned,base,probe);
  std::cout<<"DSDM_CLASS "<<x.label<<' '<<x.count<<' '<<d_total<<' '<<a_total<<' '<<direct<<' '<<wall<<' '<<x.seed_sha<<' '<<x.final_sha<<' '<<x.receipt_sha<<' '<<samples.size()<<"\n";
  for(auto s:samples){emit_le(s.ordinal,4);emit_le(s.direct,8);emit_le(s.full,8);emit_le(s.d,1);emit_le(s.a,1);}std::cout<<"\n";
}
} // namespace
int main(int argc,char**argv){
  if(argc!=2||argv[1][0]!='0'||argv[1][1]<'4'||argv[1][1]>'7'||argv[1][2]!=0)return 78;
  if(!prework_barrier())return 78;
  try{const unsigned group=static_cast<unsigned>(argv[1][1]-'0');std::size_t n=0;for(const auto& x:all_specs())if(x.group==group){run(x);++n;}need(n==std::array<std::size_t,4>{3,3,3,2}[group-4],"exact holdout group class count");std::cout<<"DSDM_CLEAN_STAGE_TERMINAL "<<group<<' '<<n<<"\n";return std::cout?0:1;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
