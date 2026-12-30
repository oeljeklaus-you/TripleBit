// Exact serial MemorySession stage timing helper; compile-only CI never runs it.
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unistd.h>
#include <vector>
#if defined(TRIPLEBIT_HPRF_WORK_COUNTERS) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error HPRF timing requires all other write opt-ins and diagnostic hooks off
#endif
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple=std::array<std::string,3>;
using Rows=std::set<Triple>;
using Binding=std::vector<std::string>;
using Bag=std::multiset<Binding>;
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
constexpr unsigned warm=8;
constexpr std::array<unsigned,7> samples{256,256,128,512,256,1024,2048};
void need(bool x,const char* why){if(!x)throw std::runtime_error(why);}
std::string id(char c,unsigned n){
    auto d=std::to_string(n);return "<urn:hprf:"+std::string(1,c)+std::string(6-d.size(),'0')+d+">";
}
std::string nt(const Triple&t){return t[0]+" "+t[1]+" "+t[2]+" . ";}
std::string edit(const Triple&t,bool ins){return std::string(ins?"INSERT DATA { ":"DELETE DATA { ")+nt(t)+" }";}
Store build(const Rows& rows){std::ostringstream out;for(const auto&t:rows)out<<nt(t)<<"\n";std::istringstream in(out.str());return Store::build(in);}
MemorySession::Staged stage(const Store&s,const std::string& text){
    std::istringstream in(text);return MemorySession::stage(s,in,{});
}
std::uint64_t hash_text(std::string_view s,std::uint64_t h=14695981039346656037ULL){
    for(unsigned char c:s){h^=c;h*=1099511628211ULL;}return h;
}
std::uint64_t fingerprint(const Rows& rows){std::uint64_t h=14695981039346656037ULL;
    for(const auto&t:rows)for(const auto& term:t){h=hash_text(term,h);h=hash_text(std::string_view("\0",1),h);}return h;}
struct Fixture { Rows rows; Triple key; };
Fixture fixture(unsigned cls){
    Rows rows;const auto p=id('p',0),hub=id('h',0);Triple key{hub,p,id('o',0)};
    if(cls==0||cls==1||cls==4){
        for(unsigned i=0;i<8192;++i){
            if(cls==0)rows.insert({hub,p,id('o',i)});
            else if(cls==1)rows.insert({id('s',i),p,hub});
            else rows.insert({id('s',i),p,id('o',i)});
        }
        if(cls==1)key={id('s',0),p,hub};
        if(cls==4)key={id('s',0),p,id('o',0)};
    }else if(cls==2){
        for(unsigned pred=0;pred<12;++pred)for(unsigned i=0;i<2048;++i)rows.insert({hub,id('p',pred),id('o',i)});
    }else if(cls==3||cls==5){
        rows.insert({id('a',0),p,id('o',6000)});
        for(unsigned i=0;i<(cls==3?2500:1024);++i)rows.insert({hub,p,id('o',i)});
        for(unsigned i=0;i<(cls==3?1200:1023);++i)rows.insert({id('z',0),p,id('o',3000+i)});
    }else if(cls==6){
        for(unsigned i=0;i<1023;++i)rows.insert({hub,p,id('o',i)});
    }else throw std::logic_error("class");
    return {std::move(rows),std::move(key)};
}
struct Check {triplebit::Query query;Bag wanted;};
Check check_for(const Rows& expected,const Triple& constants){
    constexpr std::array<const char*,3> vars{"?s","?p","?o"};
    std::string text="SELECT";for(unsigned i=0;i<3;++i)if(constants[i].empty())text+=" "+std::string(vars[i]);
    text+=" WHERE { ";for(unsigned i=0;i<3;++i)text+=(constants[i].empty()?vars[i]:constants[i])+" ";
    text+="}";std::istringstream in(text);Bag b;
    for(const auto&t:expected){bool match=true;Binding row;
        for(unsigned i=0;i<3;++i)if(constants[i].empty())row.push_back(t[i]);else if(constants[i]!=t[i])match=false;
        if(match)b.insert(std::move(row));}
    return {triplebit::parse_query(in),std::move(b)};
}
std::vector<Check> checks(const Rows& rows,const Triple& k){
    std::vector<Check> r;for(const auto& v:std::array<Triple,6>{
        Triple{},Triple{k[0],"",""},Triple{"","",k[2]},Triple{k[0],"",k[2]},Triple{k[0],k[1],""},Triple{"",k[1],k[2]}})
        r.push_back(check_for(rows,v));
    return r;
}
void verify(const Store&s,std::size_t count,const std::vector<Check>& cs){
    need(s.size()==count,"exact RDF cardinality");
    for(const auto& c:cs){Bag got;
        s.select(c.query,[&](const Store::Row&r){got.emplace(r.begin(),r.end());});
        need(got==c.wanted,"exact complete RDF and bound projected bags");
    }
}
struct Receipt {unsigned index;std::uint64_t ns,inserted,deleted,previous,current,rows,bag,req;};
void run(unsigned cls){
    const auto f=fixture(cls);const Triple marker{id('m',0),id('q',0),id('m',1)};
    Rows inserted=f.rows;need(inserted.insert(marker).second,"fresh marker");
    const auto absent=checks(f.rows,f.key),present=checks(inserted,f.key);
    const auto h0=fingerprint(f.rows),h1=fingerprint(inserted);
    const auto add=edit(marker,true),del=edit(marker,false);
    auto current=build(f.rows);verify(current,f.rows.size(),absent);
    {auto seed=stage(current,add);need(seed.changes.inserted==1&&!seed.changes.deleted,"seed marker add");verify(seed.store,inserted.size(),present);
      auto rem=stage(seed.store,del);need(rem.changes.deleted==1&&!rem.changes.inserted,"seed marker remove");verify(rem.store,f.rows.size(),absent);current=std::move(rem.store);}
    std::optional<Store> pinned(current);
    std::cout<<"CLASS "<<cls<<" "<<warm<<" "<<samples[cls]<<" 2 "<<f.rows.size()<<"\n"<<std::flush;
    std::vector<Receipt> rec;rec.reserve(warm+samples[cls]);
    for(unsigned i=0;i<warm+samples[cls];++i){
        const bool ins=(i%2==0);const auto& text=ins?add:del;
        std::istringstream input(text);
        const auto start=std::chrono::steady_clock::now();
        auto candidate=MemorySession::stage(current,input,{});
        const auto end=std::chrono::steady_clock::now();
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        need(ns>0&&ns<10000000000LL,"positive bounded stage time");
        need(candidate.changes.inserted==unsigned(ins)&&candidate.changes.deleted==unsigned(!ins),"exact accepted stage edits");
        current=std::move(candidate.store);
        verify(current,ins?inserted.size():f.rows.size(),ins?present:absent);
        if(i<2){need(pinned.has_value(),"retained old generation");verify(*pinned,f.rows.size(),absent);if(i==1)pinned.reset();}
        rec.push_back({i,i<warm?0:static_cast<std::uint64_t>(ns),unsigned(ins),unsigned(!ins),i+2,i+3,
                       ins?inserted.size():f.rows.size(),ins?h1:h0,hash_text(text)});
    }
    need(!pinned.has_value(),"released old generation");
    for(const auto& r:rec)std::cout<<"TX "<<cls<<" "<<r.index<<" "<<r.ns<<" "<<r.inserted<<" "<<r.deleted<<" "<<r.previous<<" "<<r.current<<" "<<r.rows<<" "<<r.bag<<" "<<r.req<<"\n";
    std::cout<<"PIN "<<cls<<" 2 "<<f.rows.size()<<" "<<h0<<"\n"<<std::flush;
    need(bool(std::cout),"complete buffered receipts");
}
int main(){
    if(!prework_barrier())return 2;
    try{std::cout<<"SCOPE HPRF_SERIAL_STAGE\n";unsigned total=0;
        for(unsigned cls=0;cls<samples.size();++cls){run(cls);total+=samples[cls];}
        std::cout<<"DONE 7 "<<total<<"\n";return std::cout?0:2;
    }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 2;}
}
