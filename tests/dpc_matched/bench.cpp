// Validation-only serial private eager staging benchmark, no product hooks.
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <unistd.h>

namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Clock=std::chrono::steady_clock;
using Row=std::array<std::string,3>;
using Views=std::array<std::string_view,3>;
using Bitmap=std::vector<unsigned char>;
constexpr std::size_t Samples=128;
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
std::uint64_t elapsed(Clock::time_point a,Clock::time_point b){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    need(n>0,"nonpositive clock");return static_cast<std::uint64_t>(n);
}
struct Shape {
    std::string_view name;
    std::vector<unsigned> sizes;
    unsigned target;
    enum Variant { Toggle, Duplicate, Missing } variant;
};
Shape shape(std::string_view name){
    std::vector<unsigned> dominant{8193,128,128,128,128,128,128,128};
    if(name=="dominant-cold")return {name,dominant,0,Shape::Toggle};
    if(name=="cold-target")return {name,dominant,1,Shape::Toggle};
    if(name=="many-small")return {name,std::vector<unsigned>(40,128),0,Shape::Toggle};
    if(name=="duplicate-noop")return {name,dominant,0,Shape::Duplicate};
    if(name=="missing-noop")return {name,dominant,0,Shape::Missing};
    throw std::invalid_argument("unknown fixed shape");
}
std::string term(char role,unsigned p,unsigned i){
    return "<urn:dpc-match:"+std::string(1,role)+":"+std::to_string(p)+":"+std::to_string(i)+">";
}
Row row(unsigned p,unsigned i){return {term('s',p,i),term('p',p,0),term('o',p,i)};}
std::string line(const Row& r){return r[0]+" "+r[1]+" "+r[2]+" . ";}
std::string body(bool insert,const Row& r){return std::string(insert?"INSERT DATA { ":"DELETE DATA { ")+line(r)+"}";}
Views views(const Row& r){return {r[0],r[1],r[2]};}
std::size_t position(const std::vector<Row>& universe,Views key){
    const auto it=std::lower_bound(universe.begin(),universe.end(),key,[](const Row& a,const Views& b){return views(a)<b;});
    need(it!=universe.end()&&views(*it)==key,"row outside exact universe");
    return static_cast<std::size_t>(it-universe.begin());
}
bool bit(const Bitmap& b,std::size_t i){return (b.at(i/8)&(1u<<(i%8)))!=0;}
void assign(Bitmap& b,std::size_t i,bool yes){
    auto& x=b.at(i/8);const auto mask=static_cast<unsigned char>(1u<<(i%8));
    if(yes)x=static_cast<unsigned char>(x|mask);else x=static_cast<unsigned char>(x&~mask);
}
void emit_bitmap(const Bitmap& bits){
    constexpr char hex[]="0123456789abcdef";
    for(unsigned char b:bits)std::cout<<hex[b>>4]<<hex[b&15];
}
struct Snapshot {std::uint64_t rows{};Bitmap bits;};
Snapshot snapshot(const Store& store,const triplebit::Query& query,const std::vector<Row>& universe){
    Snapshot r{0,Bitmap((universe.size()+7)/8)};
    store.select(query,[&](const Store::Row& v){
        need(v.size()==3,"full bag projection width");
        const auto pos=position(universe,Views{v[0],v[1],v[2]});
        need(!bit(r.bits,pos),"duplicate row in exact bag");assign(r.bits,pos,true);++r.rows;
    });
    need(store.size()==r.rows,"exact store count");return r;
}
struct Edit{bool insert{};std::string request;std::size_t id{};};
struct Sample{std::uint64_t ns{},deleted{},inserted{},rows{};Bitmap bits;};
Store initialize(const std::vector<Row>& rows){
    std::ostringstream nt;for(const auto& r:rows)nt<<line(r)<<'\n';
    std::istringstream input(nt.str());return Store::build(input);
}
void warm(Store& current,const Row& r){
    for(bool insert:{false,true}){
        std::istringstream input(body(insert,r));auto next=MemorySession::stage(current,input,{});
        need(next.changes.deleted==(insert?0u:1u)&&next.changes.inserted==(insert?1u:0u),"warm exact receipt");
        current=std::move(next.store);
    }
}
void run(const Shape& f){
    std::vector<Row> ordered;
    for(unsigned p=0;p<f.sizes.size();++p)for(unsigned i=0;i<f.sizes[p];++i)ordered.push_back(row(p,i));
    const auto editrow=f.variant==Shape::Missing?row(f.target,100000):row(f.target,0);
    std::vector<Row> universe=ordered;universe.push_back(editrow);
    std::sort(universe.begin(),universe.end());universe.erase(std::unique(universe.begin(),universe.end()),universe.end());
    need(universe.size()<=9090&&ordered.size()<=9089,"exact universe bound");
    Bitmap expectation((universe.size()+7)/8);
    for(const auto& r:ordered){const auto pos=position(universe,views(r));need(!bit(expectation,pos),"fixture duplicate");assign(expectation,pos,true);}
    const Bitmap initial=expectation;
    std::uint64_t expected_rows=ordered.size();
    auto current=initialize(ordered);
    std::istringstream query_text("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");const auto query=triplebit::parse_query(query_text);
    auto seed=snapshot(current,query,universe);need(seed.rows==expected_rows&&seed.bits==initial,"seed exact bag");
    warm(current,row(static_cast<unsigned>(f.sizes.size()-1),f.sizes.back()-1));
    auto warmed=snapshot(current,query,universe);need(warmed.rows==expected_rows&&warmed.bits==initial,"warm exact bag");
    const Store pin=current; // single retained original; never accumulate stages
    std::array<Edit,Samples> edits;
    for(std::size_t i=0;i<Samples;++i){
        const bool insert=f.variant==Shape::Duplicate||(f.variant==Shape::Toggle&&i%2==1);
        edits[i]={insert,body(insert,editrow),position(universe,views(editrow))};need(edits[i].request.size()<512,"fixed request bound");
    }
    std::array<Sample,Samples> samples;
    const auto wall_start=Clock::now();
    for(std::size_t i=0;i<Samples;++i){
        const auto& e=edits[i];const bool present=bit(expectation,e.id);
        const std::uint64_t deleted=(!e.insert&&present)?1:0,inserted=(e.insert&&!present)?1:0;
        // Parse/update itself belongs to the stage API; stream allocation and verification do not.
        std::istringstream input(e.request);
        const auto start=Clock::now();auto next=MemorySession::stage(current,input,{});
        const auto end=Clock::now();
        need(next.changes.deleted==deleted&&next.changes.inserted==inserted,"exact accepted stage receipt");
        assign(expectation,e.id,e.insert);expected_rows=expected_rows-deleted+inserted;
        auto actual=snapshot(next.store,query,universe);
        need(actual.rows==expected_rows&&actual.bits==expectation,"exact post-stage bag");
        samples[i]={elapsed(start,end),next.changes.deleted,next.changes.inserted,actual.rows,std::move(actual.bits)};
        current=std::move(next.store); // previous current released each iteration; pin + current + next at most
    }
    const auto wall=elapsed(wall_start,Clock::now());
    auto old=snapshot(pin,query,universe),final=snapshot(current,query,universe);
    need(old.rows==ordered.size()&&old.bits==initial&&final.rows==expected_rows&&final.bits==expectation,"pinned original and final exact bags");
    // Only after all stages and semantic validation, no per-call I/O.
    std::cout<<"DPC_MATCH_V1 "<<f.name<<' '<<Samples<<' '<<universe.size()<<' '<<old.rows<<'\n';
    std::cout<<"OLD "<<old.rows<<' ';emit_bitmap(old.bits);std::cout<<'\n';
    for(std::size_t i=0;i<Samples;++i){
        auto& a=samples[i];std::cout<<"S "<<i<<' '<<a.ns<<' '<<a.deleted<<' '<<a.inserted<<' '<<a.rows<<' ';emit_bitmap(a.bits);std::cout<<'\n';
    }
    std::cout<<"FINAL "<<final.rows<<' ';emit_bitmap(final.bits);std::cout<<'\n';
    std::cout<<"DPC_MATCH_PASS "<<Samples<<' '<<wall<<'\n'<<std::flush;
}
} // namespace
// Exact samegraph source-pinned READY->G+EOF before any argument, fixture or graph.
static bool prework_barrier() noexcept {
    constexpr char ready[]="SG_WORKLOAD_READY_V1\n";
    unsigned char grant=0,extra=0;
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
int main(int argc,char** argv){
    if(!prework_barrier())return 2;
    try{need(argc==2,"one fixed cohort");run(shape(argv[1]));return 0;}
    catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<'\n';return 1;}
}
