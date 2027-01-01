// Exact clean ECAW query executor performance helper, compiler-only source.
// Native execution requires separate reviewed protected runtime and external root authority.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <chrono>
#include <cerrno>
#include <cstdint>
#include <functional>
#include <iostream>
#include <initializer_list>
#include <memory>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#include <openssl/evp.h>
#include <unistd.h>
#if defined(TRIPLEBIT_EXACT_CONVERGED_ASK_WITNESS) && TRIPLEBIT_EXACT_CONVERGED_ASK_WITNESS != 1
#error "exact clean ECAW macro absent or 1"
#endif
#if defined(TRIPLEBIT_BUFFERED_HUB_EXACT_SCHEDULE) || defined(TRIPLEBIT_ECAW_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_ECPP_FOCUSED_DIAGNOSTIC) || defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC)
#error "no unrelated feature or diagnostic macro in role-neutral helper"
#endif
namespace {
using triplebit::Store;
using triplebit::Query;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
using Clock=std::chrono::steady_clock;
void need(bool value,const char* why){if(!value)throw std::logic_error(why);}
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

constexpr std::size_t warmups=32,sampled=1024;
constexpr std::uint64_t nano_cap=180000000000ULL,aggregate_cap=175000000000ULL;
struct Spec {
    unsigned id,group;
    const char* label;
    std::size_t n,rows;
    unsigned k;
    std::vector<unsigned> head;
    bool mixed,ask;
    const char* strategy;
    std::size_t edges;
    const char *data_sha,*query_sha,*ordered_sha,*bag_sha,*sample_sha;
};
std::vector<Spec> all_specs(){return {
    {0,0,"dense8_full",4096,256,8,{2,2,2,2,2,2,2,2},false,false,"MergeJoin",16,"0e0900fd3e7eaad6f330e4cd71ee56c3bb273681bede3b1c7ee9db93bcf16d94","0e2ae68ed6513011daec721aa42793e43b22d2fc4b378375ca3afbf574cfbd74","368874f99294687fd88e97faae3f654d76861e767ff2beca1fa9b9ee4309a0ed","368874f99294687fd88e97faae3f654d76861e767ff2beca1fa9b9ee4309a0ed","d02461ff0730bbe4b3cfe23194c161e8446238d384c15708959161dbb33a8ece"},
    {1,0,"dense16_mixed",16384,32,16,{2,2,2,2,2},true,false,"MergeJoin",21,"88c06f4527845e59164701b781c7213e72f123491e24725755636e62ca4bf71f","0a84bbe266710b7c039c93f27a1d047199ed9974e6bf44a4b9b38539b0bbfe7c","560cfa881144209d2cde41bc873445de74e32fc27789f051b182878fe8ce32b2","42c64a604b4823bd790d3fe01ef1a97695bcdcd65415699c4c853bf576ecd9fb","58dec2ed1759af4952bb613b3111d90c6e5f454e5daa7aac267cef0255f99af1"},
    {2,0,"dense32_mixed",16384,32,32,{2,2,2,2,2},true,false,"MergeJoin",37,"521a72443a42b4eaf40532d4d1febb722cfbda5cf5ae1f1c3c5718a5dcb2fd7c","a225e4b77a66d1e00f4017dfe593f24d7c43836fe7724596261cf92254b4cc5d","c9ae7ac20102b953dd817741cbccd382d35b56448e8b2b15062c7b505c65acb4","b78a22a34bbd85df5899c6c335a75142af05d86816931a543c25478548ec99ce","58dec2ed1759af4952bb613b3111d90c6e5f454e5daa7aac267cef0255f99af1"},
    {3,0,"boundary16",16384,32,8,{2,2,2,2,2},false,false,"MergeJoin",13,"6a8a0758803198caa4c06a6983e158e0c78ff2d894ac715c2534ac6217bd5c88","0e2ae68ed6513011daec721aa42793e43b22d2fc4b378375ca3afbf574cfbd74","136e6c294b3a9233a32d67a41c60e47553b66414819e8c8f58bacf411247aab9","136e6c294b3a9233a32d67a41c60e47553b66414819e8c8f58bacf411247aab9","58dec2ed1759af4952bb613b3111d90c6e5f454e5daa7aac267cef0255f99af1"},
    {4,1,"boundary15",16384,75,8,{3,5,5},false,false,"MergeJoin",18,"6a72121567d66390238e0dced2a3da428b154d9c1ced453d20531d1d660c65dd","0e2ae68ed6513011daec721aa42793e43b22d2fc4b378375ca3afbf574cfbd74","62bc3d918898c2b87e4a3fd027943145df6acf2f80ce773e7c26929154079208","62bc3d918898c2b87e4a3fd027943145df6acf2f80ce773e7c26929154079208","58dec2ed1759af4952bb613b3111d90c6e5f454e5daa7aac267cef0255f99af1"},
    {5,1,"boundary18",16384,54,8,{2,3,3,3},false,false,"MergeJoin",15,"4562c9ce9c102c62d6ad4270c27ae8c1c9a17fc93f11f30139aa9d6b2886895f","0e2ae68ed6513011daec721aa42793e43b22d2fc4b378375ca3afbf574cfbd74","abe1228c220db448f6fa05bf9eabfaba4573c801ff533144e3c418a3c1a75411","abe1228c220db448f6fa05bf9eabfaba4573c801ff533144e3c418a3c1a75411","58dec2ed1759af4952bb613b3111d90c6e5f454e5daa7aac267cef0255f99af1"},
    {6,1,"sparse_singletons",65536,1,8,{},false,false,"MergeJoin",8,"446780affe7dd8acd4942e7d1ce3eca67b7225c98289435cc02f7ffde988e777","0e2ae68ed6513011daec721aa42793e43b22d2fc4b378375ca3afbf574cfbd74","8282517270f35a5303e4af01a62311d9b1c7929523bc3c11228fe46f244f9f5b","8282517270f35a5303e4af01a62311d9b1c7929523bc3c11228fe46f244f9f5b","725d683fcd778e8c69429cf6e3da5c3767b70234a2576bf1e1018262dbdf9b7e"},
    {7,1,"single_wide",32768,12,8,{12},false,false,"MergeJoin",19,"56c206081e8ea32d446310d296cfd54a5ea6e35fbc23b17828f8cdab10b22217","0e2ae68ed6513011daec721aa42793e43b22d2fc4b378375ca3afbf574cfbd74","1a8f4737a32813269d23aa19998132c30c06d914b745fda187dd812418831e9d","72c585ea7aac89bd3ba4eceb5aeea441dd7f3d7cf001b553641ad245311011dc","6d8b6c8b65f14b0d963b9d822c02734cdbea227e28d5dd3dcd6f337ba17dd151"},
    {8,2,"k7",8192,128,7,{2,2,2,2,2,2,2},false,false,"MergeJoin",14,"79bc3c3ddc31cdbb2be00fb69830b964ff74f162f7c95e13c4de8d049b61c666","9c4ab67d97a03f15c40aed2e47cad30d342393c1734d428a19b12de0ace3b7ac","c08bd2481a6b0bb339e88fa8322a4d0c1a8d5655a0b7dd1d7340a5a4c1fc325f","c08bd2481a6b0bb339e88fa8322a4d0c1a8d5655a0b7dd1d7340a5a4c1fc325f","4388b8cc243f03402b1dae3a8eb5f287e2326a50615f8288de8e002acf488b0e"},
    {9,2,"k33",16384,32,33,{2,2,2,2,2},false,false,"MergeJoin",38,"82fe9b322622b30c149fca94cf542ea36a297b9370ae7d3dc16a71fdb3d947dc","2f0b037344c8c7dd1d61f006ec32dd12f66b4f3aef5e83b6ac05f97972b0d46c","5b327c6a468895fe77ea82e4c5a9584d2e6a6b30d387468376b0750e1956d9e2","5b327c6a468895fe77ea82e4c5a9584d2e6a6b30d387468376b0750e1956d9e2","58dec2ed1759af4952bb613b3111d90c6e5f454e5daa7aac267cef0255f99af1"},
    {10,2,"shared_leaf_empty",65536,0,8,{2,2,2,2,2},false,false,"MergeJoin",13,"6a8a0758803198caa4c06a6983e158e0c78ff2d894ac715c2534ac6217bd5c88","95375352fe07caef967377ef3edb217f8e0df930277a8c33651e7e81259d6d33","af5570f5a1810b7af78caf4bc70a660f0df51e42baf91d4de5b2328de0e83dfc","af5570f5a1810b7af78caf4bc70a660f0df51e42baf91d4de5b2328de0e83dfc","725d683fcd778e8c69429cf6e3da5c3767b70234a2576bf1e1018262dbdf9b7e"},
    {11,2,"repeated_hub",32768,16,8,{2,2,2,2,2},false,false,"MergeJoin",14,"7b769b1c465aee5aecd6b397c81310fdd90302b11cd936ceea9fbee94a7c4a7f","4ba6dc9324cfad58396693149f2043d5c040ff4af5c5e7e073a550a3cb1cdffd","8507e23038d5238fa793ee3f81d5783b1178a24529d49846b4478244c99509e9","8507e23038d5238fa793ee3f81d5783b1178a24529d49846b4478244c99509e9","6d8b6c8b65f14b0d963b9d822c02734cdbea227e28d5dd3dcd6f337ba17dd151"},
    {12,3,"dense8_ask",65536,1,8,{2,2,2,2,2,2,2,2},false,true,"MergeJoin",16,"0e0900fd3e7eaad6f330e4cd71ee56c3bb273681bede3b1c7ee9db93bcf16d94","3dc3a85cbddf85f465371f34a8cd2a8b2398c5dca51de9492c967eeca1147c09","05874d260666e999d8ab66cbfad277236dc8422aa0cf27961bc933e3126ef50a","05874d260666e999d8ab66cbfad277236dc8422aa0cf27961bc933e3126ef50a","725d683fcd778e8c69429cf6e3da5c3767b70234a2576bf1e1018262dbdf9b7e"},
    {13,3,"dense8_offset2_limit5",32768,5,8,{2,2,2,2,2,2,2,2},false,false,"MergeJoin",16,"0e0900fd3e7eaad6f330e4cd71ee56c3bb273681bede3b1c7ee9db93bcf16d94","43128141d5838785570d1f51d61913b62581e75c4935fa650a0f09c58cdf1313","e85b4e109f43acf8043b49260b8a0cc0239eb5848f66039273da069df01a8675","e85b4e109f43acf8043b49260b8a0cc0239eb5848f66039273da069df01a8675","6d8b6c8b65f14b0d963b9d822c02734cdbea227e28d5dd3dcd6f337ba17dd151"},
    {14,3,"one_streamed_ask",8192,1,8,{513,40,40,40,40,40,40,40},false,true,"MergeJoin",793,"d3a3956c663f9498de630dd064c0117499d9ca431688882d493239341eefa1e9","3dc3a85cbddf85f465371f34a8cd2a8b2398c5dca51de9492c967eeca1147c09","05874d260666e999d8ab66cbfad277236dc8422aa0cf27961bc933e3126ef50a","05874d260666e999d8ab66cbfad277236dc8422aa0cf27961bc933e3126ef50a","4388b8cc243f03402b1dae3a8eb5f287e2326a50615f8288de8e002acf488b0e"},
    {15,3,"two_streamed_ask",8192,1,8,{513,513,40,40,40,40,40,40},false,true,"MergeJoin",1266,"52a1ef0bf611b75c2797d1344b9c7e21df05be0afa743b073c8d81a5a4e8406c","3dc3a85cbddf85f465371f34a8cd2a8b2398c5dca51de9492c967eeca1147c09","05874d260666e999d8ab66cbfad277236dc8422aa0cf27961bc933e3126ef50a","05874d260666e999d8ab66cbfad277236dc8422aa0cf27961bc933e3126ef50a","4388b8cc243f03402b1dae3a8eb5f287e2326a50615f8288de8e002acf488b0e"},
    {16,3,"chain8_32paths",16384,32,8,{},false,false,"SemiJoin",256,"e8d8a5176add706ae6ae3bd6f333ebc11b39dd2501a3594222769a62de6d8e37","2793af79387cb4355ec6c6f534476e6f268aa5e7aa93621337cfe6e6352fb37b","301a744e59fef3ae5ef24487ea0be5a8873245eb1c7b99285671a0e13884d929","3d51c54a48ddf73dc056ba1a0b3a156fe4debec2c3214f90fe474f94660d4482","58dec2ed1759af4952bb613b3111d90c6e5f454e5daa7aac267cef0255f99af1"},
};}
std::string iri(std::string x){return "<urn:bhes:"+x+">";}
std::string leaf(unsigned i,unsigned j){return iri("leaf"+std::to_string(i)+"_"+std::to_string(j));}
std::string var(unsigned i){return "v"+std::to_string(i);}
void put64(std::string& v,std::uint64_t n){for(unsigned i=0;i<8;++i)v.push_back(static_cast<char>((n>>(8*i))&255U));}
std::string rowwire(const Rows& rows){
    std::string out;put64(out,rows.size());
    for(const auto& row:rows){put64(out,row.size());for(const auto& term:row){put64(out,term.size());out+=term;}}
    return out;
}
struct Prepared {
    std::string data,query;
    Rows expected;
    bool ask=false;
    Strategy strategy=Strategy::MergeJoin;
};
Prepared prepare(const Spec& x){
    const std::string_view label=x.label;
    Prepared out;out.ask=x.ask;
    if(label=="chain8_32paths"){
        out.strategy=Strategy::SemiJoin;
        std::string projection,where;
        for(unsigned i=0;i<=8;++i){if(i)projection+=' ';projection+="?"+var(i);}
        for(unsigned j=0;j<32;++j){
            std::vector<std::string> row;
            for(unsigned i=0;i<=8;++i)row.push_back(iri("chain"+std::to_string(j)+"_"+std::to_string(i)));
            for(unsigned i=0;i<8;++i)out.data+=row[i]+" "+iri("cp"+std::to_string(i))+" "+row[i+1]+" .\n";
            out.expected.push_back(std::move(row));
        }
        for(unsigned i=0;i<8;++i)where+="?"+var(i)+" "+iri("cp"+std::to_string(i))+" ?"+var(i+1)+" . ";
        out.query="SELECT "+projection+" WHERE { "+where+" } ";
        return out;
    }
    const auto n=x.k;need(x.head.size()<=n,"exact bounded fanout vector");
    std::vector<unsigned> sizes(n,1),sequence(n);std::copy(x.head.begin(),x.head.end(),sizes.begin());
    std::vector<bool> reverse(n),constant(n);
    std::iota(sequence.begin(),sequence.end(),0U);
    if(x.mixed)std::reverse(sequence.begin(),sequence.end());
    const auto hub=iri("hub");std::string where,projection="?h";
    for(unsigned i=0;i<n;++i){
        reverse[i]=x.mixed&&i%2!=0;constant[i]=x.mixed&&sizes[i]==1&&i%3==0;
        const bool hidden=(label=="shared_leaf_empty"&&i==1)||(label=="repeated_hub"&&i==0);
        if(!constant[i]&&!hidden)projection+=" ?"+var(i);
        const auto p=iri("p"+std::to_string(i));
        for(unsigned j=0;j<sizes[i];++j)
            out.data+=(reverse[i]?leaf(i,j)+" "+p+" "+hub:hub+" "+p+" "+leaf(i,j))+" .\n";
    }
    for(const auto i:sequence){
        auto term=constant[i]?leaf(i,0):"?"+var(i);
        if(label=="shared_leaf_empty"&&i==1)term="?v0";
        if(label=="repeated_hub"&&i==0)term="?h";
        const auto p=iri("p"+std::to_string(i));
        where+=(reverse[i]?term+" "+p+" ?h":"?h "+p+" "+term)+" . ";
    }
    if(label=="repeated_hub"){out.data+=hub+" "+iri("p0")+" "+hub+" .\n";sizes[0]=1;}
    const std::string suffix=label=="dense8_offset2_limit5"?"OFFSET 2 LIMIT 5":"";
    out.query=(out.ask?"ASK":"SELECT "+projection)+" WHERE { "+where+" } "+suffix;
    if(out.ask){out.expected={{"true"}};return out;}
    if(label=="shared_leaf_empty")return out;
    auto order=sequence;
    std::stable_sort(order.begin(),order.end(),[&](unsigned a,unsigned b){
        if(sizes[a]!=sizes[b])return sizes[a]<sizes[b];
        return constant[a]&&!constant[b];
    });
    std::vector<unsigned> chosen(n);
    const auto rec=[&](auto&& self,std::size_t depth)->void{
        if(depth==order.size()){
            std::vector<std::string> row{hub};
            for(unsigned i=0;i<n;++i)if(!constant[i]&&!(label=="repeated_hub"&&i==0))row.push_back(leaf(i,chosen[i]));
            out.expected.push_back(std::move(row));return;
        }
        const auto i=order[depth];
        for(unsigned j=0;j<sizes[i];++j){chosen[i]=j;self(self,depth+1);}
    };
    rec(rec,0);
    if(!suffix.empty()){
        const auto first=std::min<std::size_t>(2,out.expected.size()),last=std::min(first+5,out.expected.size());
        out.expected=Rows(out.expected.begin()+first,out.expected.begin()+last);
    }
    return out;
}
Query parse(const std::string& text,unsigned k){
    std::istringstream in(text);auto q=triplebit::parse_query(in);
    need(!q.group&&q.patterns.size()==k,"exact basic parsed query");return q;
}
Rows selected(const Store& store,const Query& q){
    Rows rows;store.select(q,[&](const Store::Row& row){std::vector<std::string> a;for(const auto& v:row)a.emplace_back(v);rows.push_back(std::move(a));});return rows;
}
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    need(n>0&&static_cast<std::uint64_t>(n)<nano_cap,"exact positive bounded clock");return static_cast<std::uint64_t>(n);
}
void extra_dense_checks(const Store& store,const Query& q,const Prepared& p){
    std::stop_source stop;stop.request_stop();bool caught=false;
    try{store.select_parallel(q,[](const Store::Row&){throw std::logic_error("unexpected precancel row");},1,stop.get_token());}
    catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught,"exact precancel");
    std::stop_source later;std::size_t seen=0;caught=false;
    try{store.select_parallel(q,[&](const Store::Row& row){need(!row.empty(),"nonempty cancellation row");++seen;later.request_stop();},1,later.get_token());}
    catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught&&seen==1&&selected(store,q)==p.expected,"exact callback cancellation and immutable next query");
    const auto start=p.query.find(" WHERE ");need(start!=std::string::npos,"exact SELECT prefix");
    const auto distinct=parse("SELECT DISTINCT ?h"+p.query.substr(start),8);
    need(selected(store,distinct)==Rows{{iri("hub")}},"exact DISTINCT projection");
}
std::uint64_t run(const Spec& x){
    auto p=prepare(x);
    need(sha(p.data)==x.data_sha&&sha(p.query)==x.query_sha&&p.expected.size()==x.rows&&sha(rowwire(p.expected))==x.ordered_sha,"exact independent fixture and ordered oracle SHA");
    auto bag=p.expected;std::sort(bag.begin(),bag.end());
    need(sha(rowwire(bag))==x.bag_sha,"exact independently frozen lexical bag digest");
    std::istringstream in(p.data);const auto store=Store::build(in);
    need(store.size()==x.edges,"exact input edge count");
    const auto q=parse(p.query,x.k);
    need(store.explain(q,1).strategy==p.strategy,"exact observed natural plan preflight");
    need((p.strategy==Strategy::MergeJoin&&std::string_view(x.strategy)=="MergeJoin")||(p.strategy==Strategy::SemiJoin&&std::string_view(x.strategy)=="SemiJoin"),"exact fixed natural plan label");
    const auto preflight=[&]{if(p.ask)need(store.ask(q)&&p.expected==Rows{{"true"}},"exact preflight ASK");else need(selected(store,q)==p.expected,"exact full preflight ordered result");};
    preflight();if(std::string_view(x.label)=="dense8_full")extra_dense_checks(store,q,p);
    need(x.n>=sampled&&x.n%sampled==0,"exact fixed sample count");
    const auto stride=x.n/sampled;std::string ord;
    for(std::size_t i=0;i<sampled;++i){if(i)ord+=' ';ord+=std::to_string((i+1)*stride-1);}
    ord+='\n';need(sha(ord)==x.sample_sha,"exact fixed sampled ordinals");
    std::size_t observed=0;
    const std::function<void(const Store::Row&)> emit=[&](const auto& row){
        need(observed<p.expected.size()&&row.size()==p.expected[observed].size(),"exact callback ordered row width and count");
        for(std::size_t j=0;j<row.size();++j)need(row[j]==p.expected[observed][j],"exact callback lexical ordered term");
        ++observed;
    };
    const auto reset=[&]{observed=0;};
    const auto invoke=[&]{if(p.ask){need(store.ask(q),"exact ASK true");observed=1;}else store.select(q,emit);};
    const auto verify=[&]{need(observed==x.rows,"exact complete result count each invocation");};
    for(std::size_t i=0;i<warmups;++i){reset();invoke();verify();}
    std::array<std::uint64_t,sampled> samples{};std::uint64_t sum=0,total_rows=0;std::size_t sample_index=0;
    const auto wb=Clock::now();
    for(std::size_t i=0;i<x.n;++i){
        reset();const auto a=Clock::now();invoke();const auto b=Clock::now();
        const auto one=ns(a,b);need(one<=nano_cap-sum,"bounded direct sum");sum+=one;verify();
        total_rows+=observed;
        if((i+1)%stride==0){need(sample_index<samples.size(),"exact sample bound");samples[sample_index++]=one;}
    }
    const auto wall=ns(wb,Clock::now());
    need(wall>=sum&&sum<nano_cap&&sample_index==samples.size()&&total_rows==x.n*x.rows,"exact full wall and sum/counts");
    preflight();need(store.explain(q,1).strategy==p.strategy,"unchanged natural plan postflight");
    std::string wire;
    for(const auto v:{std::uint64_t(x.group),std::uint64_t(x.id),std::uint64_t(x.rows),std::uint64_t(warmups),std::uint64_t(x.n),total_rows,sum,wall})put64(wire,v);
    wire+=x.data_sha;wire+=x.query_sha;wire+=x.ordered_sha;wire+=x.bag_sha;wire+=x.sample_sha;
    for(auto v:samples)put64(wire,v);
    need(wire.size()==8*8+5*64+8*sampled,"exact bounded canonical class frame");
    std::cout<<"BHES_QUERY_CLASS_V1\n";std::cout.write(wire.data(),static_cast<std::streamsize>(wire.size()));
    need(static_cast<bool>(std::cout),"exact class receipt write");return wall;
}
}
int main(int argc,char** argv){
    if(argc!=2||argv[1][0]!='0'||argv[1][1]<'0'||argv[1][1]>'3'||argv[1][2]!=0)return 78;
    if(!prework_barrier())return 78;
    try{
        const auto group=static_cast<unsigned>(argv[1][1]-'0');std::uint64_t total=0;std::size_t count=0;
        for(const auto& x:all_specs())if(x.group==group){
            const auto w=run(x);need(w<=aggregate_cap-total,"original aggregate class wall cap");total+=w;++count;
        }
        need(count==std::array<std::size_t,4>{4,4,4,5}[group],"exact group class count");
        std::cout<<"BHES_QUERY_TERMINAL_V1 "<<group<<' '<<count<<"\n";
        return std::cout?0:1;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
