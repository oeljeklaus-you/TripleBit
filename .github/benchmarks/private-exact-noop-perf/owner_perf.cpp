// Clean no-hook Owner performance source; matched compiler-only draft.
// Runtime requires an independently authorized protected controller. No standalone launch path.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "storage/memory_generation.hpp"
#include <openssl/evp.h>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <limits>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/resource.h>
#include <unistd.h>
#include <utility>
#include <vector>

#if !defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP)
#error "exact clean mode numeric 0 or 1 required"
#endif
#if TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP != 0 && TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP != 1
#error "exact binary mode"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP_TEST_HOOK) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error "clean performance helper has no private diagnostic or extra optimization flags"
#endif

// Exact prior protected READY, one ASCII G, then EOF. No fixture/clock before grant.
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
namespace {
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Triple=std::array<std::string,3>;
using Rows=std::set<Triple>;
using Clock=std::chrono::steady_clock;
using U=std::uint64_t;
static_assert(Clock::is_steady);
constexpr unsigned mode=TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP;
constexpr U samples_per_class=5000, sample_blocks=625, cap=1048576;
constexpr U total_attempts=114688, total_samples=40000;
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
void add(U& n,U d){need(d<=std::numeric_limits<U>::max()-n,"overflow");n+=d;}
U duration(Clock::time_point a,Clock::time_point b){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    need(n>0,"nonpositive duration");return static_cast<U>(n);
}
struct Spec {
    const char* name;const char* graph;const char* request_sha;const char* ack_sha;const char* ordinal_sha;
    U attempts,seed_rows,seed_batches,seed_max,seed_bytes,request_bytes,max_request,committed,initial_revision,final_revision;
};
constexpr std::array<Spec,8> specs{{
    {"duplicate-existing", "0e415b68b34716abdd299865a114a46f0c4483805dbc90ee125216105425beb4", "60a12c24a4ea40e184acbb842ef4b8add8abfb0c1454aa726a53a86c0cd840ae", "b1316b540d8e407b29bd196a3080290ca02c8370b7c6bd7996c9361240583fd4", "94e9983cf74b1daec2155633e161ef782fba08c73b5dd1aef816f99e1fdf69d4", 32768, 4098, 65, 4081, 259247, 2588672, 79, 259247, 65, 65},
    {"delete-known-missing", "0e415b68b34716abdd299865a114a46f0c4483805dbc90ee125216105425beb4", "c9c22013bc16b7e0e8d999255ac43bccf5a58e1c7e957d281a6f0b21b200645b", "b1316b540d8e407b29bd196a3080290ca02c8370b7c6bd7996c9361240583fd4", "94e9983cf74b1daec2155633e161ef782fba08c73b5dd1aef816f99e1fdf69d4", 32768, 4098, 65, 4081, 259247, 2588672, 79, 259247, 65, 65},
    {"changed-existing-pair", "0e415b68b34716abdd299865a114a46f0c4483805dbc90ee125216105425beb4", "52be07aededf22ea135a3a7405ed5d6c8ed983f664e93ea2771db6e6a4e3426e", "fc8359df24c6f3ba94df5995ffe5a54b8816f7d020cffaa97e2b8ae89ff43e5d", "c1132f3f4fffa7ea7449f10c4743e6ccd6c9ded5eca0593ac1bf944454e86b6d", 8192, 4098, 65, 4081, 259247, 647168, 79, 906415, 65, 8257},
    {"novel-insert-delete-pair", "0e415b68b34716abdd299865a114a46f0c4483805dbc90ee125216105425beb4", "509483a891db05d87ff10c2cb8bec8dfcada6f4a079700131915c33bfd2b216e", "fc8359df24c6f3ba94df5995ffe5a54b8816f7d020cffaa97e2b8ae89ff43e5d", "c1132f3f4fffa7ea7449f10c4743e6ccd6c9ded5eca0593ac1bf944454e86b6d", 8192, 4098, 65, 4081, 259247, 671744, 82, 930991, 65, 8257},
    {"compound-noop", "0e415b68b34716abdd299865a114a46f0c4483805dbc90ee125216105425beb4", "9ba0b64e71ff0788b08ecdc67160d5821f63507785ce9897bdfc8e4a2ad2bf30", "8e152f7c87cf8accea9dd90ab3232d95544bd71db700c98af68b55951e35c7a0", "c1132f3f4fffa7ea7449f10c4743e6ccd6c9ded5eca0593ac1bf944454e86b6d", 8192, 4098, 65, 4081, 259247, 1163264, 142, 259247, 65, 65},
    {"split-subject-noop", "a1f6fadf45f4df461a95b5343587f2bde63f279a37459d76beab53865238d509", "f12b76dff493bb4a9de36c9e4260cefede4a4314ef11deae410c41a293cc260e", "7dae2eed95633935a6ea58ad389421bfacf07b08414ff6a8c1f661338b48785e", "c1132f3f4fffa7ea7449f10c4743e6ccd6c9ded5eca0593ac1bf944454e86b6d", 8192, 4096, 64, 4304, 271356, 663552, 81, 271356, 64, 64},
    {"tiny-noop", "2f24acdf56b34d69b54d760b73f3a2cf916a5c9742db991cf437debd02163fd6", "12aaf5169e9f6e0c1fd23449129cb66bfb8f70183c85cb072a4d2cab5db19ae8", "e6614d6f6fe77203a061f016aaefecd1719bd0a0db63df949e2e95936cf611e2", "c1132f3f4fffa7ea7449f10c4743e6ccd6c9ded5eca0593ac1bf944454e86b6d", 8192, 2, 1, 142, 142, 647168, 79, 142, 1, 1},
    {"mixed-accepted", "0e415b68b34716abdd299865a114a46f0c4483805dbc90ee125216105425beb4", "774dbc1d5610c1dd32ed6d9469e7db8b754f622765fb1aeee72b49fae8069de8", "e6110d10ee2311cce3d301121edf98e1d433ac0e7d317fc604ff87c73634b0db", "c1132f3f4fffa7ea7449f10c4743e6ccd6c9ded5eca0593ac1bf944454e86b6d", 8192, 4098, 65, 4081, 259247, 717824, 142, 421039, 65, 2113},
}};
struct Digest {
    struct Free {void operator()(EVP_MD_CTX* p)const noexcept{EVP_MD_CTX_free(p);}};
    std::unique_ptr<EVP_MD_CTX,Free> m{EVP_MD_CTX_new()};
    Digest(){need(m&&EVP_DigestInit_ex(m.get(),EVP_sha256(),nullptr)==1,"sha init");}
    void bytes(const void* p,std::size_t n){need(EVP_DigestUpdate(m.get(),p,n)==1,"sha update");}
    void text(std::string_view s){bytes(s.data(),s.size());}
    template<unsigned N>void word(U n){
        static_assert(N==4||N==8);if constexpr(N==4)need(n<=0xffffffffULL,"u32 range");
        std::array<unsigned char,N> b{};for(unsigned i=0;i<N;++i)b[i]=static_cast<unsigned char>(n>>(8*i));bytes(b.data(),b.size());
    }
    std::string finish(){std::array<unsigned char,32> b{};unsigned n=0;need(EVP_DigestFinal_ex(m.get(),b.data(),&n)==1&&n==32,"sha finish");
        constexpr char hex[]="0123456789abcdef";std::string s; s.reserve(64);
        for(auto x:b){s.push_back(hex[x>>4]);s.push_back(hex[x&15]);}return s;}
};
std::string pad(std::string_view prefix,U n,unsigned width){auto v=std::to_string(n);need(v.size()<=width,"fixed number width");return std::string(prefix)+std::string(width-v.size(),'0')+v;}
std::string iri(std::string_view v){return "<urn:noop-bench:"+std::string(v)+">";}
Triple triple(std::string_view s,std::string_view p,std::string_view o){return {iri(s),iri(p),iri(o)};}
Triple pair(std::string_view s,std::string_view o){return triple(s,"p",o);}
std::string line(const Triple& t){return t[0]+" "+t[1]+" "+t[2]+" .\n";}
template<class C>std::string request(bool insert,const C& ts){std::string s=insert?"INSERT DATA { ":"DELETE DATA { ";for(const auto& t:ts)s+=line(t);s+=" }";return s;}
Rows fixture(unsigned id){
    Rows r;
    if(id==6){r.insert(pair("s00","o00"));r.insert(pair("s01","o01"));return r;}
    if(id==5){for(U i=0;i<2050;++i)r.insert(pair("s00",pad("o",i,4)));for(U i=0;i<2046;++i)r.insert(pair(pad("x",i,4),"o0000"));return r;}
    for(U i=0;i<64;++i)for(U j=0;j<64;++j)r.insert(pair(pad("s",i,2),pad("o",j,2)));
    r.insert(triple("marker-s","marker","o64"));r.insert(triple("marker-s","marker","unused-predicate"));return r;
}
std::string graph_hash(const Rows& r){Digest d;for(const auto& t:r)d.text(line(t));return d.finish();}
Rows read_pin(const Owner::ReadPin& pin){Rows r;U seen=0;pin.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const triplebit::Store::Row& row){
    need(row.size()==3,"graph width");need(r.insert({std::string(row[0]),std::string(row[1]),std::string(row[2])}).second,"unique lexical row");++seen;});
    need(seen==r.size()&&seen==pin.size(),"complete exact graph rows");return r;}
void exact_views(const Owner::ReadPin& pin,const Rows& rows,const Triple& t){
    std::multiset<std::string> so,os,actual_so,actual_os;
    for(const auto& x:rows){if(x[0]==t[0]&&x[1]==t[1])so.insert(x[2]);if(x[1]==t[1]&&x[2]==t[2])os.insert(x[0]);}
    pin.select("SELECT ?o WHERE { "+t[0]+" "+t[1]+" ?o }",[&](const triplebit::Store::Row& r){need(r.size()==1,"SO width");actual_so.insert(std::string(r[0]));});
    pin.select("SELECT ?s WHERE { ?s "+t[1]+" "+t[2]+" }",[&](const triplebit::Store::Row& r){need(r.size()==1,"OS width");actual_os.insert(std::string(r[0]));});
    need(so==actual_so&&os==actual_os&&pin.ask("ASK WHERE { "+line(t)+" }")==rows.contains(t),"exact point/endpoint bags");
}
struct Op{std::string text;U inserted=0,deleted=0;};
Op single(bool ins,Triple t,U a=0,U d=0){return {request(ins,std::array<Triple,1>{std::move(t)}),a,d};}
Op compound(){return {request(true,std::array<Triple,2>{pair("s00","o00"),pair("s00","o01")}),0,0};}
Op operation(unsigned id,U i){
    const U b=i/8,k=i%8;const auto s=pad("s",(b*7+k*9)%64,2),o=pad("o",(b*11+k*5)%64,2);
    switch(id){
    case 0:return single(true,pair(s,o));
    case 1:return single(false,pair(s,"o64"));
    case 2:return single(k%2==0,pair("s00","o64"),k%2==0,k%2==1);
    case 3:return single(k%2==0,pair("s00",pad("n",i/2,5)),k%2==0,k%2==1);
    case 4:return compound();
    case 5:return single(true,pair("s00",pad("o",(b*7+k*9)%2050,4)));
    case 6:return single(true,k%2==0?pair("s00","o00"):pair("s01","o01"));
    case 7:switch(k){
        case 0:return single(true,pair(s,o));case 1:return single(false,pair("s00","o64"));
        case 2:return single(true,pair("s00","o64"),1,0);case 3:return single(true,pair("s00","o64"));
        case 4:return single(false,pair("s00","o64"),0,1);case 5:return single(false,pair("s00","o64"));
        case 6:return compound();case 7:return single(false,pair("s00","not-known"));
        }break;
    }throw std::runtime_error("class/phase");
}
struct Sample{U ordinal,direct,loop;};
struct Output{
    U written=sizeof("B1_WORKLOAD_READY_V1\n")-1;
    void bytes(const void* p,std::size_t n){need(n<=cap-written,"output cap");const auto* b=static_cast<const unsigned char*>(p);std::size_t left=n;
        while(left){ssize_t k;do{k=::write(STDOUT_FILENO,b,left);}while(k<0&&errno==EINTR);need(k>0&&static_cast<std::size_t>(k)<=left,"output failure");b+=k;left-=static_cast<std::size_t>(k);}written+=n;
    }
    void text(std::string_view s){bytes(s.data(),s.size());}
    template<unsigned N>void word(U n){static_assert(N==4||N==8);if constexpr(N==4)need(n<=0xffffffffULL,"sample ordinal u32");std::array<unsigned char,N> b{};for(unsigned i=0;i<N;++i)b[i]=static_cast<unsigned char>(n>>(8*i));bytes(b.data(),b.size());}
};
void ack(Digest& d,Digest& e,U i,const Owner::Commit& c){
    for(auto v:c.previous.epoch)e.word<4>(v);for(auto v:c.current.epoch)e.word<4>(v);
    for(U v:{i,c.previous.revision,c.current.revision,c.changes.inserted,c.changes.deleted}){d.word<8>(v);e.word<8>(v);}
}
struct Result {
    U seed_max=0,seed_bytes=0,seed_batches=0,request_bytes=0,max_request=0,committed=0,inserted=0,deleted=0,zeros=0;
    U direct_sum=0,loop_sum=0,elapsed=0,initial=0,final=0;
    std::array<std::uint32_t,4> epoch{};std::array<std::array<U,3>,8> phase{};
    std::string initial_graph,old_graph,final_graph,request_sha,ack_sha,epoch_ack_sha,ordinals_sha;
    std::vector<Sample> samples;
};
Result run_class(unsigned id){
    const auto& spec=specs.at(id);const Rows rows=fixture(id);need(rows.size()==spec.seed_rows,"seed rows");
    Result r;Owner owner(Owner::Limits{});const auto initial=owner.version();need(initial.revision==0,"fresh owner revision");auto version=initial;
    std::vector<Triple> batch;batch.reserve(64);
    auto flush=[&]{if(batch.empty())return;const auto text=request(true,batch);need(text.size()<16384,"seed request cap");
        r.seed_max=std::max<U>(r.seed_max,text.size());add(r.seed_bytes,text.size());++r.seed_batches;
        const auto c=owner.update(text,version);need(c.previous==version&&c.current.epoch==version.epoch&&c.current.revision==version.revision+1&&c.changes.inserted==batch.size()&&c.changes.deleted==0,"seed exact ack");
        version=c.current;need(owner.version()==version,"seed version readback");batch.clear();};
    for(const auto& t:rows){batch.push_back(t);if(batch.size()==64)flush();}flush();
    need(r.seed_max==spec.seed_max&&r.seed_bytes==spec.seed_bytes&&r.seed_batches==spec.seed_batches&&version.revision==spec.initial_revision,"exact seed inventory");
    r.initial=version.revision;r.epoch=version.epoch;r.committed=r.seed_bytes;
    auto old=owner.pin();const auto initial_rows=read_pin(old);need(old.version()==version&&initial_rows==rows,"initial exact graph");r.initial_graph=graph_hash(initial_rows);need(r.initial_graph==spec.graph,"expected graph digest");
    const Triple present=id==5?pair("s00","o0000"):pair("s00","o00");const Triple absent=pair("s00","o64");
    exact_views(old,rows,present);exact_views(old,rows,absent);
    std::vector<Op> ops;ops.reserve(spec.attempts);Digest request_digest,ordinal_digest;
    std::vector<unsigned char> sample_bit(spec.attempts,0);std::array<U,8> sampled_phases{};
    for(U j=0;j<sample_blocks;++j)for(U k=0;k<8;++k){const U i=(j*(spec.attempts/8)/sample_blocks)*8+k;need(i<spec.attempts&&!sample_bit[i],"sample unique");sample_bit[i]=1;ordinal_digest.word<4>(i);++sampled_phases[k];}
    need(std::all_of(sampled_phases.begin(),sampled_phases.end(),[](U n){return n==sample_blocks;}),"balanced fixed samples");r.ordinals_sha=ordinal_digest.finish();need(r.ordinals_sha==spec.ordinal_sha,"ordinal pin");
    for(U i=0;i<spec.attempts;++i){auto op=operation(id,i);need(!op.text.empty()&&op.text.size()<16384,"fixed request bounds");add(r.request_bytes,op.text.size());r.max_request=std::max<U>(r.max_request,op.text.size());request_digest.word<8>(i);request_digest.word<4>(op.text.size());request_digest.text(op.text);ops.push_back(std::move(op));}
    r.request_sha=request_digest.finish();need(r.request_sha==spec.request_sha&&r.request_bytes==spec.request_bytes&&r.max_request==spec.max_request,"exact ordered request corpus");
    r.samples.reserve(samples_per_class);Digest ack_digest,epoch_digest;
    const auto batch_start=Clock::now();
    for(U i=0;i<spec.attempts;++i){
        const auto loop_start=Clock::now();const auto& op=ops.at(i);const auto start=Clock::now();const auto c=owner.update(op.text,version);const auto stop=Clock::now();const U direct=duration(start,stop);
        need(c.previous==version&&c.current.epoch==r.epoch&&c.previous.epoch==r.epoch&&c.changes.inserted==op.inserted&&c.changes.deleted==op.deleted,"exact measured ACK");
        const bool changed=op.inserted||op.deleted;need(c.current.revision==version.revision+static_cast<U>(changed),"exact measured revision");version=c.current;need(owner.version()==version,"measured version readback");
        add(r.inserted,c.changes.inserted);add(r.deleted,c.changes.deleted);if(!changed)++r.zeros;else add(r.committed,op.text.size());
        auto& phase=r.phase[i%8];if(op.inserted)++phase[1];else if(op.deleted)++phase[2];else ++phase[0];ack(ack_digest,epoch_digest,i,c);
        const U loop=duration(loop_start,Clock::now());need(loop>=direct,"clock nesting");add(r.direct_sum,direct);add(r.loop_sum,loop);
        if(sample_bit[i])r.samples.push_back({i,direct,loop});
    }
    r.elapsed=duration(batch_start,Clock::now());need(r.direct_sum<=r.loop_sum&&r.loop_sum<=r.elapsed,"clock aggregate nesting");
    r.final=version.revision;r.ack_sha=ack_digest.finish();r.epoch_ack_sha=epoch_digest.finish();
    need(r.samples.size()==samples_per_class&&r.final==spec.final_revision&&r.ack_sha==spec.ack_sha&&r.committed==spec.committed&&r.committed+r.max_request<16*1024*1024,"exact final ACK and budget");
    need(r.inserted+r.deleted+ r.zeros==spec.attempts,"all accepted and accounted");
    auto current=owner.pin();need(old.version().epoch==r.epoch&&old.version().revision==r.initial&&current.version()==version&&owner.version()==version,"exact old/current version");
    const auto old_rows=read_pin(old),final_rows=read_pin(current);need(old_rows==rows&&final_rows==rows,"exact old/current graph bags");
    r.old_graph=graph_hash(old_rows);r.final_graph=graph_hash(final_rows);need(r.old_graph==spec.graph&&r.final_graph==spec.graph,"exact final graph digests");
    exact_views(old,rows,present);exact_views(old,rows,absent);exact_views(current,rows,present);exact_views(current,rows,absent);
    U sd=0,sl=0,last=0;bool first=true;for(const auto& x:r.samples){need((first||x.ordinal>last)&&x.ordinal<spec.attempts&&sample_bit[x.ordinal]&&x.direct>0&&x.loop>=x.direct,"exact sample order");first=false;last=x.ordinal;add(sd,x.direct);add(sl,x.loop);}
    need(sd<=r.direct_sum&&sl<=r.loop_sum&&r.direct_sum-sd>=spec.attempts-samples_per_class&&r.loop_sum-sl>=spec.attempts-samples_per_class,"positive unsampled clock work");
    return r;
}
void emit(Output& out,unsigned id,const Result& r){
    const auto& s=specs.at(id);std::ostringstream h;h<<"NOOP_OWNER_CLASS_V1 "<<id<<' '<<s.name<<' '<<s.attempts<<' '<<r.samples.size()<<' '
        <<r.seed_batches<<' '<<s.seed_rows<<' '<<r.seed_max<<' '<<r.seed_bytes<<' '<<r.request_bytes<<' '<<r.max_request<<' '<<r.committed<<' '
        <<r.initial<<' '<<r.final<<' '<<r.inserted<<' '<<r.deleted<<' '<<r.zeros<<' '<<r.direct_sum<<' '<<r.loop_sum<<' '<<r.elapsed;
    for(auto v:r.epoch)h<<' '<<v;for(const auto& p:r.phase)for(auto v:p)h<<' '<<v;
    h<<' '<<r.initial_graph<<' '<<r.old_graph<<' '<<r.final_graph<<' '<<r.request_sha<<' '<<r.ack_sha<<' '<<r.epoch_ack_sha<<' '<<r.ordinals_sha<<'\n';
    const auto text=h.str();need(text.size()<4096,"class frame cap");out.text(text);
    for(const auto& x:r.samples){out.word<4>(x.ordinal);out.word<8>(x.direct);out.word<8>(x.loop);}out.text("\n");
}
void stage_checks(){
    // Separate untimed clean-stage semantic witness; not part of Owner performance.
    const Rows rows=fixture(0);std::string bytes;for(const auto& t:rows)bytes+=line(t);std::istringstream input(bytes);auto store=triplebit::Store::build(input);
    auto read=[&](const triplebit::Store& st){Rows found;U seen=0;std::istringstream q("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");st.select(triplebit::parse_query(q),[&](const triplebit::Store::Row& x){need(x.size()==3,"stage width");need(found.insert({std::string(x[0]),std::string(x[1]),std::string(x[2])}).second,"stage unique");++seen;});need(seen==st.size()&&seen==found.size(),"stage exact count");return found;};
    const auto missing=pair("s00","o64");const std::array<Op,4> work{single(true,pair("s00","o00")),single(false,missing),single(true,missing,1,0),single(false,missing,0,1)};
    Rows expected=rows;need(read(store)==rows,"clean stage baseline");const auto original=store;
    for(std::size_t i=0;i<work.size();++i){const auto& op=work[i];std::istringstream in(op.text);const auto staged=triplebit::experimental::MemorySession::stage(store,in,{});
        if(i==2)expected.insert(missing);if(i==3)expected.erase(missing);need(staged.changes.inserted==op.inserted&&staged.changes.deleted==op.deleted&&read(staged.store)==expected&&read(original)==rows,"clean stage exact graph and receipt");store=staged.store;}
    need(expected==rows&&read(store)==rows,"clean stage final graph");
}
}
int main(int argc,char**){
    if(argc!=1||!prework_barrier())return 2;
    try{
        Output out;stage_checks();out.text("NOOP_OWNER_STAGE_EXACT_V1 4\n");
        out.text("NOOP_OWNER_BENCH_V1 "+std::to_string(mode)+" 8 114688 40000\n");
        U attempts=0,samples=0;for(unsigned id=0;id<specs.size();++id){const auto r=run_class(id);emit(out,id,r);add(attempts,specs[id].attempts);add(samples,r.samples.size());}
        need(attempts==total_attempts&&samples==total_samples,"entire arm exact inventory");
        rusage usage{};need(::getrusage(RUSAGE_SELF,&usage)==0&&usage.ru_maxrss>0,"resource RSS readback");
        out.text("NOOP_OWNER_BENCH_DONE_V1 "+std::to_string(attempts)+" "+std::to_string(samples)+" "+std::to_string(usage.ru_maxrss)+"\n");return 0;
    }catch(...){constexpr char error[]="NOOP_OWNER_BENCH_HOLD\n";const auto ignored=::write(STDERR_FILENO,error,sizeof error-1);(void)ignored;return 3;}
}
