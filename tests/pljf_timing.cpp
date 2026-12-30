// Exact no-hook single-writer ordered DATA request helper. Build CI never launches it.
#include "storage/memory_generation.hpp"
#include <array>
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tuple>
#include <unistd.h>
#include <vector>
#if defined(TRIPLEBIT_PLJF_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS) || defined(TRIPLEBIT_REACTIVE_DOMAIN_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS)
#error No diagnostic hooks in timing pair
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error Hold shared frozen dictionary only in both timing controls
#endif
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Store=triplebit::Store;
using Row=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Row>;
using Op=std::pair<bool,std::vector<Row>>;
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
constexpr unsigned n=8192,warm=8;
constexpr std::array<unsigned,8> samples{128,128,128,64,64,128,128,64};
const std::string p="<urn:pljf:p>",q="<urn:pljf:q>";
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string s(unsigned x){return "<urn:pljf:s"+std::to_string(x)+">";}
std::string o(unsigned x){return "<urn:pljf:o"+std::to_string(x)+">";}
Row row(unsigned a,unsigned b,const std::string& pred=p){return {s(a),pred,o(b)};}
std::string nt(const Row& t){return std::get<0>(t)+" "+std::get<1>(t)+" "+std::get<2>(t)+" . ";}
std::string request(const std::vector<Op>& ops){
    std::string text;
    for(const auto& [add,rows]:ops){if(!text.empty())text+=';';text+=add?"INSERT DATA { ":"DELETE DATA { ";
        for(const auto& t:rows)text+=nt(t);text+='}';}
    return text;
}
Rows initial(){
    Rows a;for(unsigned i=0;i<n;++i)a.insert(row(i,i));a.insert(row(1,0,q));return a;
}
std::vector<Op> workload(unsigned cls,unsigned i){
    std::vector<Op> ops;
    const auto swap=[&](const Row& old,const Row& fresh){ops.push_back({false,{i%2?fresh:old}});ops.push_back({true,{i%2?old:fresh}});};
    const auto net=[&](const Row& t,unsigned pairs){for(unsigned k=0;k<pairs;++k){ops.push_back({false,{t}});ops.push_back({true,{t}});}};
    if(cls==0||cls==3){for(unsigned j=1;j<=8;++j)swap(row(j,j),row(j,j+1024));
        if(cls==3)swap(row(1,0,q),row(2,1,q));}
    else if(cls==1)net(row(9,9),8);
    else if(cls==2)swap(row(1,1),row(1,1025));
    else if(cls==4){
        const Row novel{s(100),p,"<urn:pljf:novel"+std::to_string(i)+">"};
        ops={{true,{novel}},{false,{novel}},{false,{row(4,4)}},{true,{row(4,4)}}};
    }else if(cls==5)net(row(1,0,q),8);
    else if(cls==6){for(unsigned k=0;k<8;++k){ops.push_back({true,{row(1,1)}});ops.push_back({false,{row(1,1025)}});}}
    else if(cls==7){
        for(unsigned chunk=0;chunk<2;++chunk){
            std::vector<Row> old,fresh;
            for(unsigned j=1+chunk*8;j<=8+chunk*8;++j){
                old.push_back(row(j,j));old.push_back(row(j,j));
                fresh.push_back(row(j,j+1024));fresh.push_back(row(j,j+1024));
            }
            ops.push_back({false,i%2?fresh:old});ops.push_back({true,i%2?old:fresh});
        }
    }else throw std::logic_error("unknown workload class");
    return ops;
}
struct Counts {std::uint64_t deleted=0,inserted=0;};
Counts oracle(Rows& rows,const std::vector<Op>& ops){
    Counts c;for(const auto& [add,raw]:ops){const Rows u(raw.begin(),raw.end());for(const auto& t:u){
        if(add)c.inserted+=rows.insert(t).second;else c.deleted+=rows.erase(t);}}
    return c;
}
std::uint64_t hash_text(std::string_view text,std::uint64_t h=14695981039346656037ULL){
    for(unsigned char c:text){h^=c;h*=1099511628211ULL;}return h;
}
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    for(const auto& t:rows){h=hash_text(std::get<0>(t),h);h=hash_text(std::string_view("\0",1),h);
        h=hash_text(std::get<1>(t),h);h=hash_text(std::string_view("\0",1),h);
        h=hash_text(std::get<2>(t),h);h=hash_text(std::string_view("\0",1),h);}
    return h;
}
void verify(Owner& owner,const Rows& expected){
    auto pin=owner.pin();Rows actual;std::size_t count=0;
    pin.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const Store::Row& r){
        need(r.size()==3,"row width");actual.emplace(r[0],r[1],r[2]);++count;});
    need(actual==expected&&count==actual.size()&&count==pin.size()&&pin.version()==owner.version(),"exact full RDF and current pin");
}
void seed(Owner& owner,const Rows& rows){
    const std::vector<Row> items(rows.begin(),rows.end());
    for(std::size_t j=0;j<items.size();j+=512){
        const auto end=std::min(items.size(),j+512);std::vector<Row> part(items.begin()+j,items.begin()+end);
        auto v=owner.version();auto r=owner.update(request({{true,part}}),v);
        need(r.previous==v&&r.current.epoch==v.epoch&&r.current.revision==v.revision+1&&r.changes.inserted==part.size()&&!r.changes.deleted,"exact seed commit");
    }verify(owner,rows);
}
struct Receipt {std::uint64_t index,ns,inserted,deleted,previous,current,rows,bag,req;};
void run(unsigned cls){
    Owner owner({2,2,10000,4*1024*1024});Rows expected=initial();seed(owner,expected);
    need(owner.version().revision==17,"17 accepted seed requests");
    std::cout<<"CLASS "<<cls<<" "<<warm<<" "<<samples[cls]<<" "<<owner.version().revision<<"\n"<<std::flush;
    std::vector<Receipt> rec;rec.reserve(warm+samples[cls]);
    for(unsigned i=0;i<warm+samples[cls];++i){
        const auto ops=workload(cls,i);const auto text=request(ops);const auto want=oracle(expected,ops);const auto prior=owner.version();
        const auto start=std::chrono::steady_clock::now();
        const auto commit=owner.update(text,prior);
        const auto end=std::chrono::steady_clock::now();
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        need(ns>0&&ns<10000000000LL,"bounded positive native interval");
        need(commit.previous==prior&&commit.current.epoch==prior.epoch&&owner.version()==commit.current&&
             commit.current.revision==prior.revision+(bool(want.inserted||want.deleted)?1:0)&&
             commit.changes.inserted==want.inserted&&commit.changes.deleted==want.deleted,"exact ordered accepted revision and receipts");
        verify(owner,expected);
        rec.push_back({i,i<warm?0:static_cast<std::uint64_t>(ns),want.inserted,want.deleted,prior.revision,
                       commit.current.revision,expected.size(),fingerprint(expected),hash_text(text)});
    }
    for(const auto& a:rec)std::cout<<"TX "<<cls<<" "<<a.index<<" "<<a.ns<<" "<<a.inserted<<" "<<a.deleted<<" "<<a.previous<<" "<<a.current<<" "<<a.rows<<" "<<a.bag<<" "<<a.req<<"\n";
    std::cout<<std::flush;need(bool(std::cout),"complete buffered receipts");
}
int main(){
    if(!prework_barrier())return 2;
    try{std::cout<<"SCOPE PLJF\n";unsigned total=0;
        for(unsigned cls=0;cls<samples.size();++cls){run(cls);total+=samples[cls];}
        std::cout<<"DONE 8 "<<total<<"\n";return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 2;}
}
