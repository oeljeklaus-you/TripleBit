// Clean MDNP performance helper, compile-only source candidate; no native authority.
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
#include <stop_token>
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE) && TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE != 1
#error "exact macro absent or 1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_CALLBACK) || defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_TEST_HOOK) || defined(TRIPLEBIT_PRIVATE_MEMORY_MISSING_DELETE_PRECLONE) || defined(TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_TEST_HOOK) || defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_TEST_HOOK) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE)
#error "no unrelated or diagnostic feature macro"
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "exact matched S2=1 role"
#endif
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple=std::array<std::string,3>;
using Rows=std::set<Triple>;
using Clock=std::chrono::steady_clock;
using Receipt=std::pair<unsigned char,unsigned char>;
struct Spec {
  unsigned group; const char *label,*kind; std::size_t count,initial_count,deleted,inserted;
  Triple probe; std::array<std::string,2> requests; std::array<Receipt,2> receipt;
  const char *seed_sha,*final_sha,*receipt_sha,*sample_sha;
};
std::vector<Spec> all_specs(){return {
  {0,"T01_missing_subject","small",65536,6,0,0,{"<https://mdnp.invalid/unknown_s>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","d9dbf941275cfdc3cd9ba7b93d002e652aa172829c7a5ae69ea0ffa2234c25bc","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {0,"T02_missing_object","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/unknown_o>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/unknown_o> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/unknown_o> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","cd1ff3e1893c50a521c98ba03b802a8d75da655804718da9a49ec4650b81d8e4","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {0,"T03_missing_predicate","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/unknown_p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/b> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","bf1f17de3b3137d9ca3444509862abda6d36263a8d4107ea41d4e3a8efa4407b","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {0,"T04_all_missing","small",65536,6,0,0,{"<https://mdnp.invalid/unknown_s>","<https://mdnp.invalid/unknown_p>","<https://mdnp.invalid/unknown_o>"},{"DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/unknown_o> .\n }","DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/unknown_o> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","596b90facd3a003267ee5d61cf02522ca5ac4c43ec021e45d26ef6bbb9a207de","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {0,"T05_predicate_only_as_subject","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/only_s>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_s> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_s> <https://mdnp.invalid/b> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","3216f61a66d6a248593fc33e07e8b1b887859ca90806029e4d01c3a8e71bf3be","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {0,"T06_predicate_only_as_object","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/only_o>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_o> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_o> <https://mdnp.invalid/b> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","917cd339c1eb95ae28ed154ee3d3fc896c2671bc1a778e0cbceaac63f72eacde","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {0,"T07_emptied","emptied",65536,5,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/emptied>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/emptied> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/emptied> <https://mdnp.invalid/b> .\n }"},{{{0,0},{0,0}}},"4bd7dfa52fa3c3b00d05867c5d9c7c2c5e4f07c460ea95360db68b4bece4bf62","4bd7dfa52fa3c3b00d05867c5d9c7c2c5e4f07c460ea95360db68b4bece4bf62","6f9f02186a8d91842666573ba13529ce8752c451d77424170dd69bf73a934b9c","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {1,"T08_dense_missing_subject","dense",65536,4096,0,0,{"<https://mdnp.invalid/missing_dense>","<https://mdnp.invalid/p>","<https://mdnp.invalid/o0>"},{"DELETE DATA { <https://mdnp.invalid/missing_dense> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }","DELETE DATA { <https://mdnp.invalid/missing_dense> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }"},{{{0,0},{0,0}}},"cbbca14c6bbfb86c5060d94d090b2180b784a8b58f9b0dba7b33e40d7bb5edf6","cbbca14c6bbfb86c5060d94d090b2180b784a8b58f9b0dba7b33e40d7bb5edf6","346c31f96473520e9179b2569fa821ac07960b76e6b8f0679a31823c5e812ac8","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {1,"C01_dense_known_absent","dense",4096,4096,0,0,{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p>","<https://mdnp.invalid/s1>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/s1> .\n }","DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/s1> .\n }"},{{{0,0},{0,0}}},"cbbca14c6bbfb86c5060d94d090b2180b784a8b58f9b0dba7b33e40d7bb5edf6","cbbca14c6bbfb86c5060d94d090b2180b784a8b58f9b0dba7b33e40d7bb5edf6","9213be0775c03b141809fb25204a95f1d2657a04250eeb46e6382e7a369b37de","11a233d8f7f780397f6f3f12c40c2576f372b6daa4cbb38b35225718699b7751"},
  {1,"C02_dense_changed","dense",4096,4096,2048,2048,{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p>","<https://mdnp.invalid/o0>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }","INSERT DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }"},{{{1,0},{0,1}}},"cbbca14c6bbfb86c5060d94d090b2180b784a8b58f9b0dba7b33e40d7bb5edf6","cbbca14c6bbfb86c5060d94d090b2180b784a8b58f9b0dba7b33e40d7bb5edf6","f04231ba4be3e2a4202d50bd8bd474c93fc5023b36a7d8e00c7c7b794d779135","11a233d8f7f780397f6f3f12c40c2576f372b6daa4cbb38b35225718699b7751"},
  {2,"T09_sparse_missing_object","sparse",65536,4096,0,0,{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p0>","<https://mdnp.invalid/missing_sparse>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/missing_sparse> .\n }","DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/missing_sparse> .\n }"},{{{0,0},{0,0}}},"2f40c03c37502775ba46671246acd75d639cce716d75e1e9cbf5dda4a11fbb39","2f40c03c37502775ba46671246acd75d639cce716d75e1e9cbf5dda4a11fbb39","70dc8a03582471ea52453cddeef8894555001c46d1af390b8bf8aced379c54c8","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {2,"C03_sparse_known_absent","sparse",4096,4096,0,0,{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p0>","<https://mdnp.invalid/o1>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o1> .\n }","DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o1> .\n }"},{{{0,0},{0,0}}},"2f40c03c37502775ba46671246acd75d639cce716d75e1e9cbf5dda4a11fbb39","2f40c03c37502775ba46671246acd75d639cce716d75e1e9cbf5dda4a11fbb39","1a303bc0633ea68305652a360518bbd76f90621555c0d1770e23ca13a5388043","11a233d8f7f780397f6f3f12c40c2576f372b6daa4cbb38b35225718699b7751"},
  {2,"C04_sparse_changed","sparse",4096,4096,2048,2048,{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p0>","<https://mdnp.invalid/o0>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o0> .\n }","INSERT DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o0> .\n }"},{{{1,0},{0,1}}},"2f40c03c37502775ba46671246acd75d639cce716d75e1e9cbf5dda4a11fbb39","2f40c03c37502775ba46671246acd75d639cce716d75e1e9cbf5dda4a11fbb39","5836d60880895367728841f8a0e8d98e0acf34d8f39eddeeb0795f554286ddb0","11a233d8f7f780397f6f3f12c40c2576f372b6daa4cbb38b35225718699b7751"},
  {3,"C05_known_absent","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/a>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/a> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/a> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","99b4d90aae1ea8369bbfc73587a684f1ea838e583154e11ea845d7a3c32a8899","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {3,"C06_literal_fallback","small",65536,6,0,0,{"<https://mdnp.invalid/unknown_s>","<https://mdnp.invalid/p>","\"never\""},{"DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> \"never\" .\n }","DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> \"never\" .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","e2d690f573ac1a0c6a620f850b13550e74f1a4c0b9bf8118f19c2778c3b0a59b","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {3,"C07_nonascii_fallback","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/nonascii-é>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/nonascii-é> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/nonascii-é> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","712c25419d441e1075440ce7310bd58444b0fc3e8ddf5dae83c27d5ebb48a028","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {3,"C08_small_changed","small",65536,6,32768,32768,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},{{{1,0},{0,1}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","936ab0e025bec0a4afa51b389becbdd435cf1b99d72da401d2d92e34ef225f05","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {3,"C09_set_missing_two","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/missing1> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n<https://mdnp.invalid/missing2> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/missing1> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n<https://mdnp.invalid/missing2> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","52cac8c0b422b54d21ad9d46085bbf29a9bb714bc7fb3de2dd2fd0169e00b11c","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {3,"C10_multi_net_zero","small",65536,6,65536,65536,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }; INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }; INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},{{{1,1},{1,1}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","d43179bcb50e6ef34941ebe589204656d08b661702894d72f90162e77069236c","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
  {3,"C11_duplicate_insert","small",65536,6,0,0,{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},{{{0,0},{0,0}}},"b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","b030c07038bd880bf769489ba3a7511db1c86848526f59cb7661a97adddd6e1d","20ff9a5d50fc5ce5225cea45caf592548b52d94e40f6ab8b2152f85037b4c822","215544b360e4ab8f4eccba14ef8eb512f72b3c80f107cbbdf23c7bf7f52651db"},
};}
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string iri(std::string_view x){return "<https://mdnp.invalid/"+std::string(x)+">";}
Triple t(std::string_view s,std::string_view p,std::string_view o){return {iri(s),iri(p),iri(o)};}
std::string line(const Triple& x){return x[0]+" "+x[1]+" "+x[2]+" .\n";}
std::string text(const Rows& rows){std::string s;for(const auto& x:rows)s+=line(x);return s;}
std::string req(bool insert,const Rows& rows){return std::string(insert?"INSERT DATA { ":"DELETE DATA { ")+text(rows)+" }";}
triplebit::Query query(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
Rows read(const Store& g){
    Rows rows;std::uint64_t n=0;
    g.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==3,"exact row width");rows.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])});++n;
    });
    need(n==rows.size()&&n==g.size(),"exact full lexical set and count");return rows;
}
Store build(const Rows& rows){std::istringstream in(text(rows));auto g=Store::build(in);need(read(g)==rows,"exact seed");return g;}
void endpoints(const Store& g,const Rows& expected,const Triple& x){
    std::multiset<std::array<std::string,2>> so,os,wso,wos;
    for(const auto& r:expected){
        if(r[0]==x[0])wso.insert({r[1],r[2]});
        if(r[2]==x[2])wos.insert({r[0],r[1]});
    }
    g.select(query("SELECT ?p ?o WHERE { "+x[0]+" ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==2,"SO width");so.insert({std::string(r[0]),std::string(r[1])});
    });
    g.select(query("SELECT ?s ?p WHERE { ?s ?p "+x[2]+" }"),[&](const Store::Row& r){
        need(r.size()==2,"OS width");os.insert({std::string(r[0]),std::string(r[1])});
    });
    need(so==wso&&os==wos,"exact endpoint sets");
    need(g.ask(query("ASK WHERE { "+line(x)+" }"))==expected.contains(x),"exact membership");
}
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

Rows seed(std::string_view kind){
  if(kind=="dense"){Rows r;for(unsigned i=0;i<64;++i)for(unsigned j=0;j<64;++j)r.insert(t("s"+std::to_string(i),"p","o"+std::to_string(j)));return r;}
  if(kind=="sparse"){Rows r;for(unsigned i=0;i<4096;++i)r.insert(t("s"+std::to_string(i),"p"+std::to_string(i%8),"o"+std::to_string(i)));return r;}
  need(kind=="small"||kind=="emptied","exact seed kind");
  return {t("a","p","b"),t("b","p","a"),t("a","emptied","b"),t("only_s","marker","a"),t("a","marker","only_o"),{iri("a"),iri("p"),"\"typed\""}};
}
void verify(const Store& g,const Rows& expected,const Triple& probe){
  need(read(g)==expected,"exact full lexical graph");endpoints(g,expected,probe);
  std::size_t n=0;g.select(query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"),[&](const Store::Row& r){need(r.size()==1&&r[0]=="\""+std::to_string(expected.size())+"\"^^<http://www.w3.org/2001/XMLSchema#integer>","exact COUNT");++n;});need(n==1,"exact count row");
}
Store setup(const Spec& x,Rows& base){
  base=seed(x.kind);auto g=build(base);
  if(std::string_view(x.kind)=="emptied"){auto e=t("a","emptied","b");std::istringstream q(req(false,{e}));auto st=MemorySession::stage(g,q,{});need(st.changes.deleted==1&&st.changes.inserted==0,"exact emptied dictionary seed");base.erase(e);g=std::move(st.store);}
  need(base.size()==x.initial_count&&sha(text(base))==x.seed_sha,"exact seed digest");verify(g,base,x.probe);return g;
}
void replay(const Spec& x,Rows& r,std::size_t i){
  const auto expected=x.receipt[i%2];
  if(expected==Receipt{1,0})need(r.erase(x.probe)==1,"model exact changed delete");
  else if(expected==Receipt{0,1})need(r.insert(x.probe).second,"model exact changed insert");
  else if(expected==Receipt{1,1}){need(r.erase(x.probe)==1&&r.insert(x.probe).second,"model exact net-zero");}
  else need(expected==Receipt{0,0},"exact no-op model");
}
std::vector<std::size_t> sampled(const Spec& x){
  std::vector<std::size_t> r;for(unsigned p=0;p<2;++p)for(std::size_t j=0;j<512;++j)r.push_back(2*((2*j+1)*(x.count/2)/1024)+p);
  std::sort(r.begin(),r.end());need(r.size()==1024&&std::adjacent_find(r.begin(),r.end())==r.end()&&r.back()<x.count,"exact sample ordinals");
  std::string b;for(auto i:r){if(!b.empty())b+=' ';b+=std::to_string(i);}b+='\n';need(sha(b)==x.sample_sha,"exact sample ordinal digest");return r;
}
std::uint64_t ns(Clock::duration t){auto v=std::chrono::duration_cast<std::chrono::nanoseconds>(t).count();need(v>0,"positive monotonic duration");return static_cast<std::uint64_t>(v);}
struct Sample{std::size_t ordinal;std::uint64_t direct,full;unsigned d,a;};
void emit_le(std::uint64_t v,unsigned bytes){for(unsigned i=0;i<bytes;++i)std::cout.put(static_cast<char>((v>>(8*i))&255));}
void run(const Spec& x){
  Rows base;
  {auto warm=setup(x,base);const Store pinned=warm;Rows expected=base;
  for(std::size_t i=0;i<32;++i){std::istringstream q(x.requests[i%2]);auto st=MemorySession::stage(warm,q,{});const auto [d,a]=x.receipt[i%2];need(st.changes.deleted==d&&st.changes.inserted==a,"exact warmup receipt");replay(x,expected,i);warm=std::move(st.store);if(i<2||i==31)verify(warm,expected,x.probe);}
  verify(pinned,base,x.probe);}
  auto current=setup(x,base);const Store pinned=current;Rows expected=base;
  const auto ordinals=sampled(x);std::size_t next=0;std::vector<Sample> samples;samples.reserve(ordinals.size());
  std::vector<Receipt> receipts(x.count);std::uint64_t direct=0,d_total=0,a_total=0;
  const auto start=Clock::now();
  for(std::size_t i=0;i<x.count;++i){
    const auto full_start=Clock::now();std::istringstream q(x.requests[i%2]);
    const auto direct_start=Clock::now();auto staged=MemorySession::stage(current,q,{});const auto direct_end=Clock::now();
    auto d=staged.changes.deleted,a=staged.changes.inserted;
    const auto [want_d,want_a]=x.receipt[i%2];need(d==want_d&&a==want_a,"exact accepted typed timed receipt");
    receipts[i]={static_cast<unsigned char>(d),static_cast<unsigned char>(a)};d_total+=d;a_total+=a;
    current=std::move(staged.store);const auto full_end=Clock::now();
    const auto dn=ns(direct_end-direct_start);direct+=dn;
    if(next<ordinals.size()&&ordinals[next]==i){samples.push_back({i,dn,ns(full_end-full_start),static_cast<unsigned>(d),static_cast<unsigned>(a)});++next;}
  }
  const auto wall=ns(Clock::now()-start);need(d_total==x.deleted&&a_total==x.inserted&&next==1024&&direct<=wall,"exact accepted totals/clocks");
  Sha transcript;for(std::size_t i=0;i<x.count;++i){const auto [d,a]=x.receipt[i%2];need(receipts[i]==x.receipt[i%2],"exact replay receipt");replay(x,expected,i);const auto& t=x.requests[i%2];transcript.update(std::to_string(i)+"|"+std::to_string(d)+"|"+std::to_string(a)+"|"+std::to_string(t.size())+"|");transcript.update(t);transcript.update("\n");}
  need(expected.size()==base.size()&&sha(text(expected))==x.final_sha&&transcript.finish()==x.receipt_sha,"exact graph and transcript");
  verify(current,expected,x.probe);verify(pinned,base,x.probe);
  std::cout<<"DSDM_CLASS "<<x.label<<' '<<x.count<<' '<<d_total<<' '<<a_total<<' '<<direct<<' '<<wall<<' '<<x.seed_sha<<' '<<x.final_sha<<' '<<x.receipt_sha<<' '<<samples.size()<<"\n";
  for(auto s:samples){emit_le(s.ordinal,4);emit_le(s.direct,8);emit_le(s.full,8);emit_le(s.d,1);emit_le(s.a,1);}std::cout<<"\n";
}
void untimed(){
  const auto a=t("a","p","b"),empty=t("a","emptied","b"),novel=t("novel","p","b"),m=t("missing1","p","b");const Triple literal{iri("a"),iri("p"),"\"typed\""};
  const Rows rows=seed("small");const Store g=build(rows);
  unsigned total=0;
  auto accepted=[&](std::string_view label,const std::string& request,Rows after,Receipt receipt,const Triple& probe){std::istringstream in(request);auto st=MemorySession::stage(g,in,{});need(st.changes.deleted==receipt.first&&st.changes.inserted==receipt.second,"exact untimed accepted receipt");verify(st.store,after,probe);verify(g,rows,probe);std::cout<<"MDNP_UNTIMED "<<label<<" "<<unsigned(receipt.first)<<" "<<unsigned(receipt.second)<<" 0\n";++total;};
  auto minus=rows;minus.erase(literal);accepted("changed_literal_delete",req(false,{literal}),minus,{1,0},literal);
  minus=rows;minus.erase(empty);accepted("empty_bucket_changed_delete",req(false,{empty}),minus,{1,0},empty);
  minus=rows;minus.erase(a);accepted("set_mixed",req(false,{a,m}),minus,{1,0},a);accepted("multi_delete_unknown_then_known",req(false,{m})+"; "+req(false,{a}),minus,{1,0},a);
  auto plus=rows;plus.insert(novel);accepted("novel_insert",req(true,{novel}),plus,{0,1},novel);
  {std::istringstream b("INSERT DATA { "+iri("a")+" "+iri("p")+" _:fresh . }");auto st=MemorySession::stage(g,b,{});auto r=read(st.store);for(const auto& x:rows)need(r.erase(x)==1,"blank preserves originals");need(r.size()==1&&(*r.begin())[0]==iri("a")&&(*r.begin())[1]==iri("p")&&(*r.begin())[2].starts_with("_:")&&st.changes.deleted==0&&st.changes.inserted==1,"exact scoped blank");verify(g,rows,a);std::cout<<"MDNP_UNTIMED blank_insert 0 1 0\n";++total;}
  auto rejected=[&](std::string_view label,const std::string& request,std::stop_token token={},std::string_view diagnostic={}){bool bad=false;try{std::istringstream in(request);auto st=MemorySession::stage(g,in,token);(void)st;}catch(const std::exception& ex){need(diagnostic.empty()||std::string_view(ex.what()).find(diagnostic)!=std::string_view::npos,"exact rejection message");bad=true;}need(bad,"exact untimed rejection");verify(g,rows,a);std::cout<<"MDNP_UNTIMED "<<label<<" 0 0 1\n";++total;};
  rejected("unsupported_where","DELETE WHERE { ?s ?p ?o }");rejected("malformed_input","DELETE DATA { "+iri("a")+" "+iri("p")+" ");
  std::string over="DELETE DATA { ";for(unsigned i=0;i<4096;++i)over+=line(m);over+=" }";rejected("original_workspace_budget",over,{},"SPARQL Update request exceeds its parser workspace");
  std::stop_source pre;pre.request_stop();rejected("pre_cancel",req(false,{t("unknown_s","p","b")}),pre.get_token(),"query cancelled");need(total==10,"exact untimed count");std::cout<<"MDNP_UNTIMED_TERMINAL 10\n";
}

// Qualification body only. The original 00-03 timing path and its timer
// remain byte-for-byte unchanged, and this route requires the same prework grant.
void qualify_original(){
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY)
  constexpr unsigned s2=1;
#else
  constexpr unsigned s2=0;
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE)
  constexpr unsigned mdnp=1;
#else
  constexpr unsigned mdnp=0;
#endif
  std::cout<<"MDNP_QUALIFY_V1 "<<s2<<' '<<mdnp<<" 20 40\n";
  std::size_t ordinal=0,stages=0;
  for(const auto& x:all_specs()){
    Rows base;auto current=setup(x,base);const Store pinned=current;Rows expected=base;
    for(std::size_t i=0;i<2;++i){
      std::istringstream q(x.requests[i]);auto staged=MemorySession::stage(current,q,{});
      const auto [d,a]=x.receipt[i];
      need(staged.changes.deleted==d&&staged.changes.inserted==a,"exact untimed original fixture typed receipt");
      replay(x,expected,i);
      verify(staged.store,expected,x.probe);verify(pinned,base,x.probe);
      const auto now=read(staged.store),old=read(pinned);
      need(now==expected&&old==base,"exact intermediate and retained lexical sets");
      std::cout<<"MDNP_QUALIFY_STAGE "<<ordinal<<' '<<x.group<<' '<<x.label<<' '<<i<<' '
        <<staged.changes.deleted<<' '<<staged.changes.inserted<<' '<<now.size()<<' '<<old.size()<<' '
        <<sha(text(now))<<' '<<sha(text(old))<<' '<<sha(x.requests[i])<<"\n";
      current=std::move(staged.store);++stages;
    }
    need(expected==base&&sha(text(read(current)))==x.final_sha,"exact two-step restored original graph");
    ++ordinal;
  }
  need(ordinal==20&&stages==40,"exact original qualification roster");
  untimed(); // Existing original ten fallback/rejection controls, no timer loop.
  std::cout<<"MDNP_QUALIFY_TERMINAL 20 40 10\n";
}
}
int main(int argc,char** argv){
  if(argc==2&&std::string_view(argv[1])=="--qualify"){
    if(!prework_barrier())return 78;
    try{qualify_original();return std::cout?0:1;}
    catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
  }
  if(argc!=2||argv[1][0]!='0'||argv[1][1]<'0'||argv[1][1]>'3'||argv[1][2]!=0)return 78;
  if(!prework_barrier())return 78;
  try{const unsigned group=static_cast<unsigned>(argv[1][1]-'0');if(group==3)untimed();std::size_t n=0;for(const auto& x:all_specs())if(x.group==group){run(x);++n;}need(n==std::array<std::size_t,4>{7,3,3,7}[group],"exact group count");std::cout<<"DSDM_CLEAN_STAGE_TERMINAL "<<group<<' '<<n<<"\n";return std::cout?0:1;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
