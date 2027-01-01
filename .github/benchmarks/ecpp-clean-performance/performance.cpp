// Exact clean ECPP matched performance helper, compiler-only source.
// Native execution requires separate protected runtime and root authority.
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
#include <stop_token>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>
#include <utility>
#include <openssl/evp.h>
#include <unistd.h>
#if defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS != 1
#error "exact clean ECPP macro absent or 1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) && TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "exact fixed S2 macro absent or 1"
#endif
#if defined(TRIPLEBIT_ECPP_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP)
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
// Generated from exact independent pure fixture certificate; no runtime input.
struct Spec {
 unsigned group;const char *label,*kind,*shape;std::size_t edges,predicates,n,count;bool first,retained;
 Rows edits;Edge absent;std::size_t anchors,dictionary_slots,initial_count,final_count,deleted,inserted;
 const char *input_sha,*anchor_req_sha,*seed_sha,*final_sha,*receipt_sha,*sample_sha;
};
static std::vector<Spec> all_specs(){return {
  {0,"T01_dense4096","changed","dense",4096,1,64,2048,false,false,{{0,0,100}},{0,0,50000},0,130,4096,4096,1024,1024,"74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","f6535944af44112098567969d730d8f067026a87b47ad92228a13820e4e8ed8a","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {0,"T02_dense8192_p8_wah","changed","dense",8192,8,32,1024,false,false,{{0,0,100}},{0,0,50000},0,73,8192,8192,512,512,"e9c450d4dc76473b014b58eb324c2eee809bc0bbab8a77f4f1821be14968c329","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","9f8cc0fe519be32d3c370ff763febd54afd9673b36a743c9a5e462a6af587c2e","9f8cc0fe519be32d3c370ff763febd54afd9673b36a743c9a5e462a6af587c2e","7b76f6487972224dcb3423ca22b2e26ddec2137706729e934732ca9f01af48aa","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {0,"T03_threshold_above_2080_2081","changed","dense",2080,1,64,2048,true,false,{{32,0,100}},{32,0,100},0,130,2080,2080,1024,1024,"a037a3100051d7d7e9e4ca2f26244e372fb38a028f4284c01246df495c60084e","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","a037a3100051d7d7e9e4ca2f26244e372fb38a028f4284c01246df495c60084e","a037a3100051d7d7e9e4ca2f26244e372fb38a028f4284c01246df495c60084e","533caff1122234df9b6379912755dc41dd1d46ad73b69942ec6125b4eba7529a","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {0,"C01_threshold_cross_2079_2080","changed","dense",2079,1,64,2048,true,false,{{31,0,163}},{31,0,163},0,130,2079,2079,1024,1024,"ce8ad2e924ffc5ffbd021771f8754ac041c7ac73403259d0d6dfe4f06883b3a4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","ce8ad2e924ffc5ffbd021771f8754ac041c7ac73403259d0d6dfe4f06883b3a4","ce8ad2e924ffc5ffbd021771f8754ac041c7ac73403259d0d6dfe4f06883b3a4","a9de60ca30f02c0889e3e5e80d3cd833b9f81956567a35fba0de1989d590c570","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {1,"C02_sparse4096","changed","sparse",4096,1,4096,2048,false,false,{{0,0,20000}},{0,0,20001},0,8194,4096,4096,1024,1024,"3bdd986bc1bfa5fa5ae0a766e2e00a94a6c4e65db418a773434fa748802ab675","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","3bdd986bc1bfa5fa5ae0a766e2e00a94a6c4e65db418a773434fa748802ab675","3bdd986bc1bfa5fa5ae0a766e2e00a94a6c4e65db418a773434fa748802ab675","79f2af180886bd14d5da88742b41b495a6a13fe014527629798ad96d6f9015bc","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {1,"C03_threshold_below_2078_2079","changed","dense",2079,1,64,2048,false,false,{{0,0,100}},{31,0,163},0,130,2079,2079,1024,1024,"ce8ad2e924ffc5ffbd021771f8754ac041c7ac73403259d0d6dfe4f06883b3a4","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","ce8ad2e924ffc5ffbd021771f8754ac041c7ac73403259d0d6dfe4f06883b3a4","ce8ad2e924ffc5ffbd021771f8754ac041c7ac73403259d0d6dfe4f06883b3a4","f6535944af44112098567969d730d8f067026a87b47ad92228a13820e4e8ed8a","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {1,"C04_known_noop4095","noop","dense",4095,1,64,4096,false,false,{{0,0,100}},{63,0,162},0,130,4095,4095,0,0,"e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","1573ec875cc28d11b9ada4b3264f1e954465a625d666e5f2d868c78cb195ed5c","11a233d8f7f780397f6f3f12c40c2576f372b6daa4cbb38b35225718699b7751"},
  {1,"C05_novel4096","novel","dense",4096,1,64,1024,true,false,{{0,0,100}},{0,0,50000},0,130,4096,5120,0,1024,"74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","e3258de5c45e75abc6d47fa49198c6393ed823d0db523cbd424cecadea270a15","9aff54eac5ae79f9ca840093f2ecada8a48b47ca8816e78c7958149d1ab074cc","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {1,"C06_multi_row4096","multirow","dense",4096,1,64,2048,false,false,{{0,0,100},{1,0,101}},{0,0,50000},0,130,4096,4096,2048,2048,"74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","2099296eac2819a0166af34a342d9c2898050e5e906ea48355a1af2777d6a2f6","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {1,"C07_multi_op4095","multiop","dense",4095,1,64,2048,false,false,{{0,0,100}},{63,0,162},0,130,4095,4095,2048,2048,"e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","fc08a4e0bcd8f0eed580288e2723b8d508c0fd51fe9073b2de4cba4e76305334","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {2,"T04_retained_dense4096","changed","dense",4096,1,64,2048,false,true,{{0,0,100}},{0,0,50000},8192,16515,4096,4096,1024,1024,"05441cb0a8e1c1b0bc6a77272e4ca812b443c5ef7d4167862036bc178602571f","d93c5426c799186742f2b174331ada94be4418f63b1ebf1016f02f3375d04dbe","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","f6535944af44112098567969d730d8f067026a87b47ad92228a13820e4e8ed8a","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {2,"T05_retained_dense8192_p8","changed","dense",8192,8,32,1024,false,true,{{0,0,100}},{0,0,50000},8192,16458,8192,8192,512,512,"a1d3a0d4100fcdf4cdd0a5011f2ca2dff4239588520a1d22cf0c1c562c09fc71","d93c5426c799186742f2b174331ada94be4418f63b1ebf1016f02f3375d04dbe","9f8cc0fe519be32d3c370ff763febd54afd9673b36a743c9a5e462a6af587c2e","9f8cc0fe519be32d3c370ff763febd54afd9673b36a743c9a5e462a6af587c2e","7b76f6487972224dcb3423ca22b2e26ddec2137706729e934732ca9f01af48aa","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {2,"C08_retained_known_noop4095","noop","dense",4095,1,64,4096,false,true,{{0,0,100}},{63,0,162},8192,16515,4095,4095,0,0,"a9f1ee0a1016f2a19ef28b8369b3bd59ba9f241bf0ef64663570467bee20bd58","d93c5426c799186742f2b174331ada94be4418f63b1ebf1016f02f3375d04dbe","e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","e41338c611443402aab754d339ffc0ecdc0f5f89e5f490e85bf6a8f9c80e12fd","1573ec875cc28d11b9ada4b3264f1e954465a625d666e5f2d868c78cb195ed5c","11a233d8f7f780397f6f3f12c40c2576f372b6daa4cbb38b35225718699b7751"},
  {2,"C09_retained_novel4096","novel","dense",4096,1,64,1024,true,true,{{0,0,100}},{0,0,50000},8192,16515,4096,5120,0,1024,"05441cb0a8e1c1b0bc6a77272e4ca812b443c5ef7d4167862036bc178602571f","d93c5426c799186742f2b174331ada94be4418f63b1ebf1016f02f3375d04dbe","74f26c51a327f774cb6aeb1f53b89fbf3dcf2c42ef16a4185645052b0d3b5b84","e3258de5c45e75abc6d47fa49198c6393ed823d0db523cbd424cecadea270a15","9aff54eac5ae79f9ca840093f2ecada8a48b47ca8816e78c7958149d1ab074cc","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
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
Rows seed(const Spec& x){
  Rows r;
  if(std::string_view(x.shape)=="sparse"){
    for(std::size_t i=0;i<4096;++i)r.emplace(i,0,20000+(17*i)%4096);
  }else{
    for(std::size_t p=0;p<x.predicates;++p)for(std::size_t i=0;i<x.n;++i)r.emplace(i,p,100+i);
    for(std::size_t p=0;p<x.predicates&&r.size()<x.edges;++p)
      for(std::size_t i=0;i<x.n&&r.size()<x.edges;++i)
        for(std::size_t j=0;j<x.n&&r.size()<x.edges;++j)r.emplace(i,p,100+j);
  }
  need(r.size()==x.edges,"exact dense/sparse seed");return r;
}
Rows anchors(const Spec& x){
  Rows r;if(x.retained)for(std::size_t i=0;i<8192;++i)r.emplace(10000+2*i,9,10001+2*i);
  return r;
}
std::string input_text(const Spec& x,const Rows& base,const Rows& filler){
  Rows rest=base;std::string in;
  // Introduce one common pair per predicate before the sorted remainder:
  // exact p0..p7 IDs 2,4,5,6,7,8,9,10 for the compact WAH fixture.
  if(std::string_view(x.shape)=="dense")for(std::size_t p=0;p<x.predicates;++p){
    Edge e{0,p,100};need(rest.erase(e)==1,"exact predicate-head input");in+=row(e)+"\n";
  }
  in+=bag(rest);in+=bag(filler);return in;
}
std::vector<std::size_t> sampled(const Spec& x){
  std::vector<std::size_t> r;for(unsigned p=0;p<2;++p)for(std::size_t j=0;j<512;++j)r.push_back(2*((2*j+1)*(x.count/2)/1024)+p);
  std::sort(r.begin(),r.end());need(r.size()==1024&&std::adjacent_find(r.begin(),r.end())==r.end()&&r.back()<x.count,"sample ordinals");
  std::string text;for(auto i:r){if(!text.empty())text+=' ';text+=std::to_string(i);}text+='\n';need(sha(text)==x.sample_sha,"exact sample ordinal digest");return r;
}
struct Operation{Rows erase,insert;};
Operation operation(const Spec& x,const Rows& base,std::size_t i){
  std::string_view k=x.kind;
  if(k=="novel")return {{},{{0,0,50000+i}}};
  if(k=="noop")return i%2==0?Operation{{},{*base.begin()}}:Operation{{x.absent},{}};
  if(k=="multiop")return i%2==0?Operation{x.edits,{x.absent}}:Operation{{x.absent},x.edits};
  return (i%2==0)==x.first?Operation{{},x.edits}:Operation{x.edits,{}};
}
std::string request(const Operation& op){
  need(!op.erase.empty()||!op.insert.empty(),"nonempty exact operation");
  if(!op.erase.empty()&&!op.insert.empty())return request(false,op.erase)+" ; "+request(true,op.insert);
  return op.erase.empty()?request(true,op.insert):request(false,op.erase);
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
  Rows r=x.edits;need(!base.empty(),"nonempty base");r.insert(*base.begin());r.insert(*base.rbegin());
  if(std::string_view(x.kind)=="novel"){r.emplace(0,0,50000);r.emplace(0,0,50000+x.count-1);}
  if(std::string_view(x.kind)=="noop"||std::string_view(x.kind)=="multiop")r.insert(x.absent);
  return r;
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
Store ready_seed(const Spec& x,const Rows& base){
  const auto filler=anchors(x);
  need(filler.size()==x.anchors&&base.size()==x.initial_count&&sha(bag(base))==x.seed_sha,"fixed seed and filler");
  std::set<std::size_t> endpoints,predicates;
  for(const auto* rows:{&base,&filler})for(auto [s,p,o]:*rows){endpoints.insert(s);endpoints.insert(o);predicates.insert(p);}
  need(1+endpoints.size()+predicates.size()==x.dictionary_slots,"exact modeled lexical dictionary slots");
  auto graph=[&]{auto in=input_text(x,base,filler);need(sha(in)==x.input_sha,"exact compact-predicate and filler input bytes");std::istringstream stream(in);return Store::build(stream);}();
  need(graph.size()==base.size()+filler.size(),"exact setup graph count");
  Sha receipt;Rows chunk;std::size_t removed=0;
  auto flush=[&]{if(chunk.empty())return;auto t=request(false,chunk);bound_anchor_request(chunk.size(),t.size());receipt.update(t);receipt.update("\n");std::istringstream q(t);auto staged=MemorySession::stage(graph,q,{});need(staged.changes.deleted==chunk.size()&&staged.changes.inserted==0,"exact setup filler delete");removed+=chunk.size();graph=std::move(staged.store);chunk.clear();};
  for(auto e:filler){chunk.insert(e);if(chunk.size()==anchor_batch)flush();}flush();
  need(removed==filler.size()&&receipt.finish()==x.anchor_req_sha,"exact filler cleanup transcript");
  verify(graph,base,probes(x,base));return graph;
}
void expected_step(Rows& r,const Operation& op,std::uint64_t& d,std::uint64_t& a){
  d=a=0;for(auto e:op.erase)d+=r.erase(e);for(auto e:op.insert)a+=r.insert(e).second;
}
std::pair<unsigned,unsigned> expected_receipt(const Spec& x,std::size_t i){
  std::string_view k=x.kind;
  if(k=="novel")return {0,1};
  if(k=="noop")return {0,0};
  if(k=="multiop")return {1,1};
  const auto n=static_cast<unsigned>(x.edits.size());
  return (i%2==0)==x.first?std::pair<unsigned,unsigned>{0,n}:std::pair<unsigned,unsigned>{n,0};
}
std::uint64_t ns(Clock::duration t){auto v=std::chrono::duration_cast<std::chrono::nanoseconds>(t).count();need(v>0,"positive monotonic duration");return static_cast<std::uint64_t>(v);}
struct Sample{std::size_t ordinal;std::uint64_t direct,full;unsigned d,a;};
void emit_le(std::uint64_t v,unsigned bytes){for(unsigned i=0;i<bytes;++i)std::cout.put(static_cast<char>((v>>(8*i))&255));}
void run(const Spec& x){
  const Rows base=seed(x);auto probe=probes(x,base);
  // Fixed 32 warmups are separate and untimed; exact pre-cancel on a
  // retained seed is also untimed. No diagnostic fault hook or race.
  {auto w=ready_seed(x,base);auto expected=base;
   {std::stop_source stop;stop.request_stop();std::istringstream q(request(operation(x,base,0)));bool caught=false;
    try{(void)MemorySession::stage(w,q,stop.get_token());}catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught,"exact pre-cancel");verify(w,base,probe);}
   for(std::size_t i=0;i<32;++i){auto op=operation(x,base,i);if(std::string_view(x.kind)=="novel")op=operation(x,base,x.count+i);std::uint64_t d,a;expected_step(expected,op,d,a);auto t=request(op);std::istringstream q(t);auto st=MemorySession::stage(w,q,{});need(st.changes.deleted==d&&st.changes.inserted==a,"exact warmup");w=std::move(st.store);}verify(w,expected,probe);}
  auto current=ready_seed(x,base);const Store pinned=current;
  Rows expected=base;std::vector<std::string> text;
  const bool novel=std::string_view(x.kind)=="novel";
  for(std::size_t i=0;i<(novel?x.count:2);++i)text.push_back(request(operation(x,base,i)));
  const auto ordinals=sampled(x);std::size_t next=0;std::vector<Sample> samples;samples.reserve(ordinals.size());
  std::vector<std::pair<unsigned char,unsigned char>> receipts(x.count);
  std::uint64_t direct=0,d_total=0,a_total=0;
  const auto start=Clock::now();
  for(std::size_t i=0;i<x.count;++i){
    const auto full_start=Clock::now();
    std::istringstream q(text[novel?i:i%2]);
    const auto direct_start=Clock::now();auto staged=MemorySession::stage(current,q,{});const auto direct_end=Clock::now();
    auto d=staged.changes.deleted,a=staged.changes.inserted;
    const auto [want_d,want_a]=expected_receipt(x,i);
    need(d==want_d&&a==want_a,"exact timed operation receipt");
    receipts[i]={static_cast<unsigned char>(d),static_cast<unsigned char>(a)};d_total+=d;a_total+=a;
    current=std::move(staged.store);const auto full_end=Clock::now();
    const auto dn=ns(direct_end-direct_start);direct+=dn;
    if(next<ordinals.size()&&ordinals[next]==i){samples.push_back({i,dn,ns(full_end-full_start),static_cast<unsigned>(d),static_cast<unsigned>(a)});++next;}
  }
  const auto wall=ns(Clock::now()-start);
  need(d_total==x.deleted&&a_total==x.inserted&&next==1024&&direct<=wall,"exact accepted totals and clocks");
  Sha transcript;for(std::size_t i=0;i<x.count;++i){auto op=operation(x,base,i);std::uint64_t d,a;expected_step(expected,op,d,a);need(receipts[i]==std::pair{static_cast<unsigned char>(d),static_cast<unsigned char>(a)},"exact off-clock independent receipt replay");const auto& t=text[novel?i:i%2];transcript.update(std::to_string(i)+"|"+std::to_string(d)+"|"+std::to_string(a)+"|"+std::to_string(t.size())+"|");transcript.update(t);transcript.update("\n");}
  need(expected.size()==x.final_count&&sha(bag(expected))==x.final_sha&&transcript.finish()==x.receipt_sha,"exact expected graph and ordered receipt digest");
  verify(current,expected,probe);verify(pinned,base,probe);
  // Original DSDM frame grammar and 1024 packed 22-byte samples retained.
  std::cout<<"DSDM_CLASS "<<x.label<<' '<<x.count<<' '<<d_total<<' '<<a_total<<' '<<direct<<' '<<wall<<' '<<x.seed_sha<<' '<<x.final_sha<<' '<<x.receipt_sha<<' '<<samples.size()<<"\n";
  for(auto s:samples){emit_le(s.ordinal,4);emit_le(s.direct,8);emit_le(s.full,8);emit_le(s.d,1);emit_le(s.a,1);}std::cout<<"\n";
}
} // namespace
int main(int argc,char**argv){
  // Compiler-only current scope does not invoke main. Future protected runtime
  // requires separately reviewed physical custody and exact G+EOF.
  if(argc!=2||argv[1][0]!='0'||argv[1][1]<'0'||argv[1][1]>'2'||argv[1][2]!=0)return 78;
 #ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
  if(argv[1][1]!='2')return 78;
 #endif
  if(!prework_barrier())return 78;
  try{const unsigned group=static_cast<unsigned>(argv[1][1]-'0');std::size_t n=0;for(const auto& x:all_specs())if(x.group==group){run(x);++n;}need(n==std::array<std::size_t,3>{4,6,4}[group],"exact group class count");std::cout<<"DSDM_CLEAN_STAGE_TERMINAL "<<group<<' '<<n<<"\n";return std::cout?0:1;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
