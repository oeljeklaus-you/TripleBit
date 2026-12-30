// Private fixed single-graph, single-writer volatile P1 comparison.
// Device, limits and runtime admission belong to the separate Linux guard.
#include "storage/memory_generation.hpp"
#include <openssl/sha.h>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <set>
#include <string>
#include <string_view>
#include <unistd.h>

namespace {
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Clock=std::chrono::steady_clock;
constexpr unsigned rows=8192,seeds=16,warm=16,measured=512;
constexpr char request_sha[]="8c243691047243d2dbdb3063d9460a49fac263786378449b466e7075b973f4f3";
constexpr char seed_sha[]="ee89c4345e19609c042518ba8ae3754e6de5cb7fc9f558a8ccd8896c80cf1c04";
constexpr char warm_sha[]="9dee754febfc2bef080ad787dce9862b712a15506287377e17ea5af4169cda04";
constexpr char final_sha[]="d0dc1527b22f91a886f98c166d1dde5f6829dfca67ccf6c22d5707036b702213";
void need(bool b,const char* s){if(!b)throw std::runtime_error(s);}
std::string digest(std::string_view s){
    unsigned char h[SHA256_DIGEST_LENGTH];
    need(SHA256(reinterpret_cast<const unsigned char*>(s.data()),s.size(),h)!=nullptr,"sha256");
    constexpr char hex[]="0123456789abcdef";std::string out;
    for(auto v:h){out+=hex[v>>4];out+=hex[v&15];}return out;
}
std::string iri(char kind,unsigned i){
    char b[40];std::snprintf(b,sizeof b,"<urn:w0:l0:%c%05u>",kind,i);return b;
}
std::string triple(unsigned i,unsigned j){return iri('s',i)+" <urn:w0:l0:p00> "+iri('o',j)+" .";}
using Requests=std::array<std::string,seeds+warm+measured>;
Requests fixture(){
    Requests r;
    for(unsigned k=0;k<seeds;++k){
        auto& q=r[k];q="INSERT DATA { ";
        for(unsigned i=k*512;i<(k+1)*512;++i){if(i!=k*512)q+=' ';q+=triple(i,i);}
        q+=" }";
    }
    for(unsigned j=0;j<warm+measured;++j){
        unsigned t=2*((31*j)%4096);
        r[seeds+j]="DELETE DATA { "+triple(t,t)+" }; INSERT DATA { "+triple(t,t+1)+" }";
    }
    std::string hashes;std::size_t bytes=0;
    for(const auto& q:r){bytes+=q.size();hashes+=digest(q);}
    need(bytes==535024&&digest(hashes)==request_sha,"request fixture mismatch");
    return r;
}
std::string bag(Owner& owner,Owner::Version v,const char* expected){
    std::string actual_digest;
    {
        auto pin=owner.pin();need(pin.version()==v&&pin.size()==rows,"bag version/count");
        std::set<std::array<std::string,3>> actual;std::size_t emitted=0;
        pin.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const triplebit::Store::Row& r){
            need(r.size()==3,"row shape");++emitted;
            need(actual.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])}).second,"duplicate row");
        });
        need(emitted==rows&&actual.size()==rows,"full bag size");
        std::string joined;
        for(auto& r:actual){if(!joined.empty())joined+='\n';joined+=r[0]+'\t'+r[1]+'\t'+r[2];}
        actual_digest=digest(joined);need(actual_digest==expected,"RDF bag mismatch");
    }
    need(owner.version()==v,"read changed revision");return actual_digest;
}
void receipt(const Owner::Commit& r,Owner::Version old,unsigned d,unsigned i){
    need(r.previous==old&&r.current.epoch==old.epoch&&r.current.revision==old.revision+1&&
         r.changes.deleted==d&&r.changes.inserted==i,"receipt mismatch");
}
long long ns(Clock::duration d){return std::chrono::duration_cast<std::chrono::nanoseconds>(d).count();}
struct Event{std::uint64_t previous=0,current=0,deleted=0,inserted=0;long long elapsed=0;};
int run(){
    const auto req=fixture();Owner owner({2,2,rows,1024*1024});
    auto v=owner.version();need(v.revision==0&&(v.epoch[0]||v.epoch[1]||v.epoch[2]||v.epoch[3]),"initial version");
    for(unsigned k=0;k<seeds;++k){auto r=owner.update(req[k],v);receipt(r,v,0,512);v=r.current;}
    need(v.revision==16,"seed revision");const auto seeded=bag(owner,v,seed_sha);
    for(unsigned k=0;k<warm;++k){auto r=owner.update(req[seeds+k],v);receipt(r,v,1,1);v=r.current;}
    need(v.revision==32,"warm revision");const auto warmed=bag(owner,v,warm_sha);
    std::array<Event,measured> events{};unsigned issued=0,returned=0,valid=0;
    const auto start=Clock::now();
    for(unsigned k=0;k<measured;++k){
        ++issued;auto& e=events[k];
        const auto begin=Clock::now();const auto r=owner.update(req[seeds+warm+k],v);const auto finish=Clock::now();
        ++returned;receipt(r,v,1,1);e={r.previous.revision,r.current.revision,r.changes.deleted,r.changes.inserted,ns(finish-begin)};
        need(e.elapsed>0&&e.previous==32+k&&e.current==33+k,"ordered timed receipt");v=r.current;++valid;
    }
    const auto end=Clock::now();need(end>start&&issued==512&&returned==512&&valid==512&&v.revision==544,"timed accounting");
    const auto final=bag(owner,v,final_sha);
    std::cout<<"ACCOUNT 1 512 "<<issued<<" "<<returned<<" "<<valid<<" 1\n";
    std::cout<<"SEED 16 8192 0 "<<seeded<<"\nWARM 16 16 16 "<<warmed<<"\n";
    std::cout<<"LANE 0";for(auto word:v.epoch)std::cout<<" "<<word;std::cout<<" "<<v.revision<<" "<<final<<"\n";
    for(unsigned k=0;k<measured;++k){const auto& e=events[k];std::cout<<"EVENT "<<k<<" "<<e.previous<<" "<<e.current<<" "<<e.deleted<<" "<<e.inserted<<" "<<e.elapsed<<"\n";}
    std::cout<<"PASS "<<ns(end-start)<<"\n";return 0;
}
// Exact B1 source-pinned prework protocol: no graph, fixture or thread until G+EOF.
static bool prework_barrier() noexcept {
    constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
    unsigned char grant=0,extra=0;ssize_t k;
    do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
    if(k!=0)return false;
    do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
    if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
    do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
    if(k!=1||grant!='G')return false;
    do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
    return k==0;
}
}
int main(){
    if(!prework_barrier())return 2;
    try{return run();}catch(const Owner::Busy&){std::cerr<<"HOLD BUSY\n";}
    catch(const Owner::Stale&){std::cerr<<"HOLD STALE\n";}
    catch(const std::bad_alloc&){std::cerr<<"HOLD OOM\n";}
    catch(const std::exception&){std::cerr<<"HOLD EXCEPTION\n";}
    catch(...){std::cerr<<"HOLD UNKNOWN\n";}
    return 2;
}
