// Clean DSDM performance helper, compile-only source candidate; no native authority.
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
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || (TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE != 0 && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE != 1)
#error "exact clean OFF/ON mode"
#endif
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP)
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
// Generated from exact independently pure Python fixture certificate; no runtime input.
struct Spec {
 unsigned group; const char *label,*kind; std::size_t n,k,count; bool first;
 Rows edits; Edge absent; std::size_t anchors,disorder,initial_count,final_count,deleted,inserted;
 const char *input_sha,*anchor_req_sha,*seed_sha,*final_sha,*receipt_sha,*sample_sha;
};
static std::vector<Spec> all_specs(){return {
  {0,"T01_sparse_permuted_4096_k1","sparse",4096,1,2048,true,{{0,0,22}},{0,0,0},4096,4096,4096,4096,1024,1024,"886a157bc3c77947ace907a9a0573a66ae3f68c0d53dcc4691e3d069073a2ce9","cc66296c5a155a142b4ee0f6c5e8a14bd1e2f47645bf5245ea57e5fc5eeed436","9ac2a73316072d2aadf3010b0d2477875928ad23d88c8de53c234a7d99e59846","9ac2a73316072d2aadf3010b0d2477875928ad23d88c8de53c234a7d99e59846","15bf0dfb6567d4c18252cdb9cc0b9bb901cd07165c70435a7e82282d13ebcc9a","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {0,"T02_sparse_permuted_8192_k2","sparse",8192,2,2048,true,{{0,0,22},{4096,0,4118}},{0,0,0},8192,8192,8192,8192,2048,2048,"2e366d699976d1f8faef600671831bcb5e64ecd515f78427e746d1db75dae52d","b6562f897b8c1af56d103a05164a0a962da26b7c5b41418039a8021cfea5131e","d4afe56bf3d53a6ce2fbb07ebaa08a99cda706a78086327949526fd24193ca6e","d4afe56bf3d53a6ce2fbb07ebaa08a99cda706a78086327949526fd24193ca6e","d56e383ea8651eaab1ab0e1566c6d21231dc1a26fbba2f8bf2b514e6a3b0d6c7","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {0,"T03_dense_8192_k4","densehole",8192,4,2048,true,{{1,0,0},{2,0,1},{3,0,2},{4,0,3}},{0,0,0},129,8190,8192,8192,4096,4096,"e6af0f713f2d4974b27bb1d4103d9281426cf905b12a4fcb15f479d00c9397c5","a5c201fa3c28d7054a056b32d1908c0218313fdfa7a45e46c1fe1bac45c04efc","1ad409ff8fe98eab6c167c560be7d7d067016d40529711e6c2c824e8cb799bc7","1ad409ff8fe98eab6c167c560be7d7d067016d40529711e6c2c824e8cb799bc7","88c3bc87131c7f65a4fa7abb59c15da89676edbbbd362984dc1770e315ed3675","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {0,"T04_skew_16384_k2","skew",16384,2,1536,false,{{0,0,2},{8194,0,1}},{0,0,0},20482,12288,16384,16384,1536,1536,"da99e320ddfa0ced993ebfe07e6f13a2756ea9402d52fd89ebfced47919f1f50","c6e5ce9e7d2ef4cb938176ef8f5d5fd3db3181469c30d698891d250410172d23","370d4e34b3068db2fbf292fa2a8c604092c5112f0c42b942f26c46ac811a534f","370d4e34b3068db2fbf292fa2a8c604092c5112f0c42b942f26c46ac811a534f","72b29cf8276898314b9868f1ab832707296e1e1ba920dee92f2e2c7a76cb76ac","f224eb3eda5c0c1c083ea84ecf2d53335947e99002313b3799737fcd1cc44d36"},
  {0,"T05_block_cross_16384_k4","block",16384,4,1536,false,{{406,0,2047},{1023,0,5132},{1024,0,5137},{3683,0,2048}},{0,0,0},16384,16384,16384,16384,3072,3072,"08e84dbc1b7d825dac1e6c49417e2ce2d961ce54b02a94db6fd20a329d72e4f2","655cd10b1a8588db73741d139f6a18f3c1eef53ed31fff286adf180258980f22","869302978114477153d5d3807075fd1477f3ddece80d3dcb95d02542d0fb8e77","869302978114477153d5d3807075fd1477f3ddece80d3dcb95d02542d0fb8e77","4e51a5ea7b471c535185fe2ed9039541a27d3ec77e65d4eba503d909b99d808d","f224eb3eda5c0c1c083ea84ecf2d53335947e99002313b3799737fcd1cc44d36"},
  {1,"T06_sparse_32768_k4","sparse",32768,4,1024,false,{{0,0,17},{8192,0,8209},{16384,0,16401},{24576,0,24593}},{0,0,0},32768,32768,32768,32768,2048,2048,"2e64f122c209a5201c9f3ac5385a0277678588fc59c2a0fccb91924ce15e3718","8540c6fcf022fbfd418fb04cbbcfad9c9d13ea6c6c9f261bf54968c78c7873b2","facb041d092af45b624068cbf4af271e1d3d5e36566ecd27f6e1cd824adc8243","facb041d092af45b624068cbf4af271e1d3d5e36566ecd27f6e1cd824adc8243","85fa7fc8a7e5433bbd4b804fff62445a08a59b6f159190282f9831317419f1ba","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {1,"T07_dense_65536_k1","dense",65536,1,1024,false,{{128,0,128}},{0,0,0},256,65280,65536,65536,512,512,"fd29773a176eab073196a14e8fd266e0b9c2d2face9a91a2fbc9adc751217f80","c95b3736d437bbc66ab9472988eaf714390af45633f7e718348f8908b78310fa","fb82e112020382615c89c494cb976567696deeef049fc7b4cda4b8710d4093f3","fb82e112020382615c89c494cb976567696deeef049fc7b4cda4b8710d4093f3","64e6ade114a91e5572bc63cc9d56a783c9e37076ad42cbdd6be6c44459b2af0f","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {1,"T08_skew_65536_k4","skew",65536,4,1024,false,{{0,0,2},{0,0,32769},{32770,0,1},{49154,0,49155}},{0,0,0},81922,49152,65536,65536,2048,2048,"6b27fc14a8cce766b6470d6eba46e9cc3498fe6736a3cf600baa8cc979a87163","cab50fe022a5f43d61fbee05f3f64ca6536926c116267774e299d94e25ee66ce","31dc73fd041fed2007859531a3e24014b12f77fd715bd962bb2e6544f37040da","31dc73fd041fed2007859531a3e24014b12f77fd715bd962bb2e6544f37040da","001638e69235be221bfe6ca01923af46854219b9883724d30b98dea27e98894e","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {2,"C01_above_upper_65538_k1","sparse",65538,1,1024,false,{{0,0,17}},{0,0,0},65538,65538,65538,65538,512,512,"edd29c2db191260e6c1ce11adb0b6587261aaa10d08e7221adcfa1197f744185","5c2b965ec6275fb336f6be88e2a5a91a3640b1eb7ea0b378154697ece2da494d","7bb42f6bf07d795803b04422ab7477201403ffd9d6d697880c701d513ec5d600","7bb42f6bf07d795803b04422ab7477201403ffd9d6d697880c701d513ec5d600","a26bc46206a2792eb6a5e56b07ae5e1569d5528aace6a853ce2563505fa25443","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {2,"C02_sorted_32768_k1","sorted",32768,1,1024,false,{{0,0,0}},{0,0,0},32768,0,32768,32768,512,512,"d69534eed92958c1a1e505e5a401e627616de073ca0b8006fcb74bb852b7be71","8540c6fcf022fbfd418fb04cbbcfad9c9d13ea6c6c9f261bf54968c78c7873b2","be7df635e434f785e798663a784dcf7735459d0164776938e78ff15cc1354a71","be7df635e434f785e798663a784dcf7735459d0164776938e78ff15cc1354a71","6e08c11e9c296fd2bdacf4ea6d363069bbf6c6ee405c04d886e601fd3b744385","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {2,"C03_reverse_32768_k1","reverse",32768,1,1024,false,{{0,0,32767}},{0,0,0},32768,32768,32768,32768,512,512,"9ab7908968a262e9430f49b129cc13ef21bf094156780ec4d09ddada3ae9e475","8540c6fcf022fbfd418fb04cbbcfad9c9d13ea6c6c9f261bf54968c78c7873b2","b78cab87f7ac66f337a04f647d48d790f3becf10c72fdd5bc6b3c4418faa2e1a","b78cab87f7ac66f337a04f647d48d790f3becf10c72fdd5bc6b3c4418faa2e1a","94137553f74b91fb60f8cb7b545308f9e0ea34514cf619e99ef106d52b277b21","93848844c368889f8a6e98a84cb568f77857e4498db7041480fa6ae5c91f7530"},
  {3,"C04_tiny_changed_n2","tiny",2,1,65536,false,{{0,0,0}},{0,0,0},2,0,2,2,32768,32768,"5c9b720ebf834b0b73f053a5b931a6f44ac033b4cb04b615f67fecd036934367","5520bf35855c33748a6f5fe8ff1de75130131fafd087d2bae3414cf7fc687116","0f874bc4dd6ecba386cd6b05d595d91ffd90b7e8956885c85f6d456bc9d4977f","0f874bc4dd6ecba386cd6b05d595d91ffd90b7e8956885c85f6d456bc9d4977f","8b09d9d1a6cb9e875beaecafcccdcd3d270ef34a48e601c3751da80b4b289a75","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {3,"C05_below_lower_4095_k1","sparse",4095,1,4096,false,{{0,0,17}},{0,0,0},4095,4095,4095,4095,2048,2048,"1c3ad8f494b1852fe5247f58c6e0668fd2eba2dd7a883ee95cd3c6f2510cbace","aa40df35f5dde651c857656d9cba8ce0568e5b711255a8696c0132b6734dd114","2601ef42f4481d46ea931f8a3925e1ee4638b5f6c16fd526e3af3bf5501f9311","2601ef42f4481d46ea931f8a3925e1ee4638b5f6c16fd526e3af3bf5501f9311","3bc53681bf937495e4c19c52e0f2dd7d1eb455dd0bf1b5bb8c04d16b32622596","11a233d8f7f780397f6f3f12c40c2576f372b6daa4cbb38b35225718699b7751"},
  {3,"C06_known_noop_8192","noop",8192,0,8192,false,{},{0,0,22},8192,8192,8192,8192,0,0,"2e366d699976d1f8faef600671831bcb5e64ecd515f78427e746d1db75dae52d","b6562f897b8c1af56d103a05164a0a962da26b7c5b41418039a8021cfea5131e","d4afe56bf3d53a6ce2fbb07ebaa08a99cda706a78086327949526fd24193ca6e","d4afe56bf3d53a6ce2fbb07ebaa08a99cda706a78086327949526fd24193ca6e","0a653d0c1b9246885a35ca3f50504af68f593a31c03185ec4962ad3a6418596d","75bd8c528d8c5148d8a852b4f0e9cee6fe4328ffc3a25a2e9317d8ae744e2c36"},
  {3,"C07_novel_8192","novel",8192,1,2048,true,{},{0,0,0},8192,8192,8192,10240,0,2048,"2e366d699976d1f8faef600671831bcb5e64ecd515f78427e746d1db75dae52d","b6562f897b8c1af56d103a05164a0a962da26b7c5b41418039a8021cfea5131e","d4afe56bf3d53a6ce2fbb07ebaa08a99cda706a78086327949526fd24193ca6e","2673f1062e5e90aeea2b2a980a6bee098ba29bdcc9cffd08d1741539e74e09a4","34c20b12a6d1ee2249552a997b4e5c50f84e0eae32a6792378269c27c1441c3d","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {3,"C08_multipred_8192_k2","multi",8192,2,2048,false,{{0,0,17},{0,1,17}},{0,0,0},8192,8192,16384,16384,2048,2048,"67ef3239fc7745580301cd168dc76740590cbdcd65d8a3033bc803cc68bbde54","b6562f897b8c1af56d103a05164a0a962da26b7c5b41418039a8021cfea5131e","a7236801ddfb2248ca353fbb273aa28da55b2f1ea53fd580217dd6a6a111731b","a7236801ddfb2248ca353fbb273aa28da55b2f1ea53fd580217dd6a6a111731b","3f52e6d0bcb036bbd8e6db1b2090ba7e2aa45556677c0838d513c3588e4fef73","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {3,"C09_effective_over4_8192","wide",8192,5,2048,false,{{0,0,17},{1,0,22},{2,0,27},{3,0,32},{4,0,37}},{0,0,0},8192,8192,8192,8192,5120,5120,"2e366d699976d1f8faef600671831bcb5e64ecd515f78427e746d1db75dae52d","b6562f897b8c1af56d103a05164a0a962da26b7c5b41418039a8021cfea5131e","d4afe56bf3d53a6ce2fbb07ebaa08a99cda706a78086327949526fd24193ca6e","d4afe56bf3d53a6ce2fbb07ebaa08a99cda706a78086327949526fd24193ca6e","2966ae3b63db63f04e67a8cb1ff5763bd83ef5c61978f3695c0c99f0bf8ba580","cd154b3c3b354edcd51780bbdb60b0c64b602056374a234ad7582af85d23aa64"},
  {3,"C10_tiny_noop_n2","tiny_noop",2,0,262144,false,{},{0,0,1},2,0,2,2,0,0,"5c9b720ebf834b0b73f053a5b931a6f44ac033b4cb04b615f67fecd036934367","5520bf35855c33748a6f5fe8ff1de75130131fafd087d2bae3414cf7fc687116","0f874bc4dd6ecba386cd6b05d595d91ffd90b7e8956885c85f6d456bc9d4977f","0f874bc4dd6ecba386cd6b05d595d91ffd90b7e8956885c85f6d456bc9d4977f","8d35c0270ebe4c4463c73c9670207a87b049ad00de3df7291552ef2dd589f79f","fccfc618663dcd5a3b1ed64887d47f35ea71a47bcce74b2fffe10fecaa1f772a"},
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
  std::string_view k=x.kind;Rows r;
  if(k=="tiny"||k=="tiny_noop")return {{0,0,0},{1,0,1}};
  if(k=="dense"||k=="densehole"){
    const unsigned sn=k=="dense"?256:129,on=k=="dense"?256:64;
    for(unsigned s=0;s<sn;++s)for(unsigned o=0;o<on;++o)if(k=="dense"||s!=1+o%127)r.emplace(s,0,o);
  }else if(k=="skew"){
    auto q=x.n/4;
    for(std::size_t i=0;i<2*q;++i)r.emplace(0,0,2+i);
    for(std::size_t i=0;i<q;++i){r.emplace(2+2*q+i,0,1);r.emplace(2+3*q+2*i,0,3+3*q+2*i);}
  }else{
    std::size_t a=5;while(std::gcd(a,x.n)!=1)a+=2;
    for(std::size_t i=0;i<x.n;++i){
      auto o=k=="sorted"?i:k=="reverse"?x.n-1-i:(a*i+17)%x.n;
      r.emplace(i,0,o);if(k=="multi")r.emplace(i,1,o);
    }
  }
  return r;
}
std::vector<std::size_t> sampled(const Spec& x){
  std::vector<std::size_t> r;for(unsigned p=0;p<2;++p)for(std::size_t j=0;j<512;++j)r.push_back(2*((2*j+1)*(x.count/2)/1024)+p);
  std::sort(r.begin(),r.end());need(r.size()==1024&&std::adjacent_find(r.begin(),r.end())==r.end()&&r.back()<x.count,"sample ordinals");
  std::string text;for(auto i:r){if(!text.empty())text+=' ';text+=std::to_string(i);}text+='\n';need(sha(text)==x.sample_sha,"exact sample ordinal digest");return r;
}
std::pair<bool,Rows> operation(const Spec& x,const Rows& base,std::size_t i){
  std::string_view k=x.kind;
  if(k=="novel")return {true,{{0,0,x.n+i}}};
  if(k=="noop"||k=="tiny_noop")return i%2==0?std::pair<bool,Rows>{true,{*base.begin()}}:std::pair<bool,Rows>{false,{x.absent}};
  return {(i%2==0)==x.first,x.edits};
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
  if(std::string_view(x.kind)=="novel"){r.emplace(0,0,x.n);r.emplace(0,0,x.n+x.count-1);}
  if(std::string_view(x.kind)=="noop"||std::string_view(x.kind)=="tiny_noop")r.insert(x.absent);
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
  std::set<std::size_t> ns;Rows anchors;for(auto [s,p,o]:base){ns.insert(s);ns.insert(o);}
  for(auto v:ns)anchors.emplace(v,9,v);
  need(anchors.size()==x.anchors&&base.size()==x.initial_count&&sha(bag(base))==x.seed_sha,"fixed seed and anchors");
  std::vector<Edge> so,os;for(auto e:base)if(std::get<1>(e)==0)so.push_back(e);os=so;
  std::sort(os.begin(),os.end(),[](auto a,auto b){return std::pair{std::get<2>(a),std::get<0>(a)}<std::pair{std::get<2>(b),std::get<0>(b)};});
  need(so.size()==x.n,"exact affected bucket");std::size_t disorder=0;for(std::size_t i=0;i<so.size();++i)disorder+=so[i]!=os[i];need(disorder==x.disorder,"exact encoded SO/OS rank disorder model");
  if(std::string_view(x.kind)=="block")need(x.edits==Rows{so[1023],so[1024],os[2047],os[2048]},"exact block crossing edit ranks");
  auto graph=[&]{std::string in=bag(anchors)+bag(base);need(sha(in)==x.input_sha,"exact anchor-first source bytes");std::istringstream stream(in);return Store::build(stream);}(); // Release setup text before any anchor staging.
  need(graph.size()==base.size()+anchors.size(),"exact setup graph count");
  Sha receipt;Rows chunk;std::size_t removed=0;
  auto flush=[&]{if(chunk.empty())return;auto t=request(false,chunk);bound_anchor_request(chunk.size(),t.size());receipt.update(t);receipt.update("\n");std::istringstream q(t);auto staged=MemorySession::stage(graph,q,{});need(staged.changes.deleted==chunk.size()&&staged.changes.inserted==0,"exact setup anchor delete");removed+=chunk.size();graph=std::move(staged.store);chunk.clear();};
  for(auto e:anchors){chunk.insert(e);if(chunk.size()==anchor_batch)flush();}flush();
  need(removed==anchors.size()&&receipt.finish()==x.anchor_req_sha,"exact anchor cleanup transcript");
  verify(graph,base,probes(x,base));return graph;
}
void expected_step(Rows& r,bool insert,const Rows& e,std::uint64_t& d,std::uint64_t& a){d=a=0;for(auto v:e){if(insert)a+=r.insert(v).second;else d+=r.erase(v);}}
std::uint64_t ns(Clock::duration t){auto v=std::chrono::duration_cast<std::chrono::nanoseconds>(t).count();need(v>0,"positive monotonic duration");return static_cast<std::uint64_t>(v);}
struct Sample{std::size_t ordinal;std::uint64_t direct,full;unsigned d,a;};
void emit_le(std::uint64_t v,unsigned bytes){for(unsigned i=0;i<bytes;++i)std::cout.put(static_cast<char>((v>>(8*i))&255));}
void run(const Spec& x){
  const Rows base=seed(x);auto probe=probes(x,base);
  // Fixed 32 warmup calls on separate graph, no timed receipt and no publication.
  {auto w=ready_seed(x,base);auto expected=base;for(std::size_t i=0;i<32;++i){auto [ins,e]=operation(x,base,i);if(std::string_view(x.kind)=="novel")e={{0,0,x.n+x.count+i}};std::uint64_t d,a;expected_step(expected,ins,e,d,a);auto t=request(ins,e);std::istringstream q(t);auto st=MemorySession::stage(w,q,{});need(st.changes.deleted==d&&st.changes.inserted==a,"exact warmup");w=std::move(st.store);}verify(w,expected,probe);}
  auto current=ready_seed(x,base);const Store pinned=current;
  Rows expected=base;std::vector<std::string> text;
  // Fixed requests computed off-clock; repetitive classes need only two immutable strings.
  const bool novel=std::string_view(x.kind)=="novel";
  for(std::size_t i=0;i<(novel?x.count:2);++i){auto [ins,e]=operation(x,base,i);text.push_back(request(ins,e));}
  const auto ordinals=sampled(x);std::size_t next=0;std::vector<Sample> samples;samples.reserve(ordinals.size());
  std::vector<std::pair<unsigned char,unsigned char>> receipts(x.count);
  std::uint64_t direct=0,d_total=0,a_total=0;
  const auto start=Clock::now();
  for(std::size_t i=0;i<x.count;++i){
    const auto full_start=Clock::now();
    std::istringstream q(text[novel?i:i%2]);
    const auto direct_start=Clock::now();auto staged=MemorySession::stage(current,q,{});const auto direct_end=Clock::now();
    auto d=staged.changes.deleted,a=staged.changes.inserted;
    const bool noop=std::string_view(x.kind)=="noop"||std::string_view(x.kind)=="tiny_noop";
    const bool ins=novel||(noop?i%2==0:(i%2==0)==x.first);
    need(d==(ins?0:x.k)&&a==(ins?x.k:0),"exact timed operation receipt");
    receipts[i]={static_cast<unsigned char>(d),static_cast<unsigned char>(a)};d_total+=d;a_total+=a;
    current=std::move(staged.store);const auto full_end=Clock::now();
    const auto dn=ns(direct_end-direct_start);direct+=dn;
    if(next<ordinals.size()&&ordinals[next]==i){samples.push_back({i,dn,ns(full_end-full_start),static_cast<unsigned>(d),static_cast<unsigned>(a)});++next;}
  }
  const auto wall=ns(Clock::now()-start);
  need(d_total==x.deleted&&a_total==x.inserted&&next==1024&&direct<=wall,"exact accepted totals and clocks");
  // Independent expected replay and full user-visible canonical graph off-clock.
  Sha transcript;for(std::size_t i=0;i<x.count;++i){auto [ins,e]=operation(x,base,i);std::uint64_t d,a;expected_step(expected,ins,e,d,a);need(receipts[i]==std::pair{static_cast<unsigned char>(d),static_cast<unsigned char>(a)},"exact off-clock independent receipt replay");const auto& t=text[novel?i:i%2];transcript.update(std::to_string(i)+"|"+std::to_string(d)+"|"+std::to_string(a)+"|"+std::to_string(t.size())+"|");transcript.update(t);transcript.update("\n");}
  need(expected.size()==x.final_count&&sha(bag(expected))==x.final_sha&&transcript.finish()==x.receipt_sha,"exact expected graph and ordered receipt digest");
  verify(current,expected,probe);verify(pinned,base,probe);
  // Fixed text class header then 1024 packed 22-byte samples. Terminal receiver separate.
  std::cout<<"DSDM_CLASS "<<x.label<<' '<<x.count<<' '<<d_total<<' '<<a_total<<' '<<direct<<' '<<wall<<' '<<x.seed_sha<<' '<<x.final_sha<<' '<<x.receipt_sha<<' '<<samples.size()<<"\n";
  for(auto s:samples){emit_le(s.ordinal,4);emit_le(s.direct,8);emit_le(s.full,8);emit_le(s.d,1);emit_le(s.a,1);}std::cout<<"\n";
}
} // namespace
int main(int argc,char**argv){
  // Compiler-only current scope does not invoke main. Future protected runtime
  // requires separately reviewed physical custody and exact G+EOF.
  if(argc!=2||argv[1][0]!='0'||argv[1][1]<'0'||argv[1][1]>'3'||argv[1][2]!=0)return 78;
  if(!prework_barrier())return 78;
  try{const unsigned group=static_cast<unsigned>(argv[1][1]-'0');std::size_t n=0;for(const auto& x:all_specs())if(x.group==group){run(x);++n;}need(n==std::array<std::size_t,4>{5,3,3,7}[group],"exact group class count");std::cout<<"DSDM_CLEAN_STAGE_TERMINAL "<<group<<' '<<n<<"\n";return std::cout?0:1;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
