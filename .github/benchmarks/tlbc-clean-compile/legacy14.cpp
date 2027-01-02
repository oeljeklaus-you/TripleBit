// Clean TLBC public end-to-end timing with fixed lossless semantic witness.
#include "fixtures.hpp"
#include "timing_specs.hpp"
#include <chrono>
#include <functional>
#include <limits>
#include <map>
#include <optional>
#include <utility>
#if defined(TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS) && TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS == 1
constexpr std::uint64_t role=1;
#elif !defined(TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS)
constexpr std::uint64_t role=0;
#else
#error unexpected role
#endif
namespace {
using namespace tlbc_clean;
using U=std::uint64_t;
using Clock=std::chrono::steady_clock;
static_assert(Clock::is_steady);
constexpr U samples=256,ticks_count=1024,packet=62208,qual_packet=38896,cases_count=14;
U elapsed(Clock::time_point a,Clock::time_point b){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    req(n>=0,"steady clock");return static_cast<U>(n);
}
void plus(U& a,U b){req(b<=std::numeric_limits<U>::max()-a,"u64 sum");a+=b;}
unsigned powi(unsigned a,unsigned b){unsigned r=1;for(unsigned i=0;i<b;++i)r*=a;return r;}
void put(std::vector<unsigned char>& raw,U n,unsigned width=8){
    req(width==8||(width==4&&n<=UINT32_MAX),"exact field width");
    for(unsigned i=0;i<width;++i)raw.push_back(static_cast<unsigned char>(n>>(i*8)));
}
std::string root(unsigned r){return "<urn:tlbc:r:"+std::to_string(r)+">";}
std::string term(unsigned r,unsigned slot,unsigned j,unsigned n){
    return "<urn:tlbc:t:"+std::to_string(r)+":"+std::to_string(slot)+":"+std::to_string(j)+":"+std::string(n,'x')+">";
}
struct Fixture {
    const Spec& s;std::string nt,query_text;std::vector<unsigned> cols;
    std::map<std::string,unsigned,std::less<>> root_ids;
    std::vector<std::map<std::string,std::pair<unsigned,unsigned>,std::less<>>> leaf_ids;
    std::vector<unsigned> expected;
    bool special=false;
    Fixture(const Spec& x):s(x),leaf_ids(x.steps){
        std::string_view mode=s.mode;
        special=mode=="analyzed"||mode=="disk";
        if(special){
            // Byte-equivalent original public 111-triple analyzed fixture.
            for(char a='a';a<='c';++a){
                for(char b='d';b<='e';++b)nt+=iri(a)+" <urn:p> "+iri(b)+" .\n";
                for(char b='f';b<='g';++b)nt+=iri(a)+" <urn:q> "+iri(b)+" .\n";
            }
            nt+=iri('a')+" <urn:v> "+val("02")+" .\n"+iri('b')+" <urn:v> "+val("not-an-integer")+" .\n"+iri('c')+" <urn:v> \"hi\"@en .\n";
            for(int i=0;i<32;++i){
                auto a="<urn:seed"+std::to_string(i)+">";
                nt+=a+" <urn:p> <urn:seedx> .\n"+a+" <urn:q> <urn:seedy> .\n"+a+" <urn:v> "+val("04")+" .\n";
            }
            query_text=query("?s","FILTER(sameTerm(?s,<urn:a>))");cols={0};expected.assign(4,0);return;
        }
        req(s.steps>=2&&s.steps<=8&&(s.mask&1)&&s.mask<(1U<<(s.steps+1)),"exact synthetic dimensions");
        for(unsigned r=0;r<s.roots;++r){
            const auto k=root(r);root_ids.emplace(k,r);
            for(unsigned i=0;i<s.steps;++i)for(unsigned j=0;j<s.fan;++j){
                auto v=term(r,i,j,s.long_chars);leaf_ids[i].emplace(v,std::pair{r,j});
                nt+=k+" <urn:tlbc:p:"+std::to_string(i)+"> "+v+" .\n";
            }
        }
        query_text="SELECT ";if(mode=="distinct")query_text+="DISTINCT ";
        cols.push_back(0);query_text+="?s ";
        for(unsigned i=0;i<s.steps;++i)if(s.mask&(2U<<i)){cols.push_back(i+1);query_text+="?x"+std::to_string(i)+" ";}
        query_text+="{ ";
        for(unsigned i=0;i<s.steps;++i)query_text+="?s <urn:tlbc:p:"+std::to_string(i)+"> ?x"+std::to_string(i)+" . ";
        if(mode=="unsupported")query_text+="FILTER(BOUND(?s)) ";
        else if(mode!="no_filter")query_text+="FILTER(sameTerm(?s,?s)) ";
        query_text+="}";
        const unsigned range=powi(s.fan,s.steps);
        for(unsigned r=0;r<s.roots;++r){
            if(mode=="distinct"){expected.push_back(r*range);continue;}
            for(unsigned full=0;full<range;++full){
                unsigned dig=full,code=r*range,mult=1;
                for(unsigned i=0;i<s.steps;++i){const auto j=dig%s.fan;dig/=s.fan;if(s.mask&(2U<<i))code+=j*mult;mult*=s.fan;}
                expected.push_back(code);
            }
        }
        std::sort(expected.begin(),expected.end());req(expected.size()==s.expected,"exact expected cardinality");
    }
    unsigned code(const Store::Row& row)const{
        req(row.size()==cols.size(),"exact projection columns");
        if(special){req(row[0]==iri('a'),"exact public analyzed/disk lexical");return 0;}
        const auto r=root_ids.find(row[0]);req(r!=root_ids.end(),"exact observed root lexical");
        unsigned value=r->second*powi(s.fan,s.steps);
        for(std::size_t i=1;i<cols.size();++i){
            unsigned slot=cols[i]-1;auto it=leaf_ids[slot].find(row[i]);
            req(it!=leaf_ids[slot].end()&&it->second.first==r->second,"exact observed leaf lexical/owner");
            value+=it->second.second*powi(s.fan,slot);
        }return value;
    }
};
void one(unsigned ix,const Spec& s,std::vector<unsigned char>& raw,U& total_calls,U& total_rows,U& total_codes,bool qualify){
    tlbc_focus::Scope route(tlbc_focus::matrix.at(ix));
    const auto setup_begin=qualify?Clock::time_point{}:Clock::now();Fixture f(s);auto q=parse(f.query_text);
    std::optional<Scratch> scratch;std::optional<Store> store;
    unsigned witness=0;U aux=0;
    if(f.special){
        scratch.emplace();std::istringstream input(f.nt);
        req(Store::build_snapshot(input,scratch->file())==111,"exact original snapshot");
        req(Store::analyze(scratch->file())==3,"exact original analyzed predicates");
        if(std::string_view(s.mode)=="disk"){store.emplace(Store::open_disk(scratch->file(),1024*1024));witness=2;}
        else{store.emplace(Store::open(scratch->file()));witness=1;}
        Rows profile_rows;const auto profile=store->profile(q,[&](const auto& row){append(profile_rows,row);});
        req(sorted(profile_rows)==repeat('a',4),"exact independent public profile rows");
        if(witness==1){aux=profile.algebra.filter_index_bindings;req(aux==1,"actual analyzed pre-binding");}
        else{aux=profile.algebra.scans.disk_reads+profile.algebra.scans.disk_hits;req(aux>0,"actual disk physical access");}
    }else store.emplace(build(f.nt));
    req(store->size()==s.graph,"exact immutable graph");
    const U setup_ns=qualify?0:elapsed(setup_begin,Clock::now());
    std::vector<std::string> reference;reference.reserve(static_cast<std::size_t>(s.expected)*f.cols.size());
    std::vector<unsigned> codes;codes.reserve(s.expected);
    using Emit=std::function<void(const Store::Row&)>;
    const auto pre_begin=qualify?Clock::time_point{}:Clock::now();
    const Emit capture=[&](const Store::Row& row){req(codes.size()<s.expected,"pre exact bound");codes.push_back(f.code(row));for(const auto& v:row)reference.emplace_back(v);};
    store->select(q,capture);
    auto bag=codes;std::sort(bag.begin(),bag.end());req(bag==f.expected&&reference.size()==codes.size()*f.cols.size(),"exact independent pre lexical bag");
    const U pre_ns=qualify?0:elapsed(pre_begin,Clock::now());
    U pos=0,calls=0,observed=0,api=0;std::array<U,samples> latency{};
    const Emit sink=[&](const Store::Row& row){
        req(pos<s.expected&&row.size()==f.cols.size(),"exact timed callback width/count");
        auto off=static_cast<std::size_t>(pos)*f.cols.size();
        for(std::size_t j=0;j<row.size();++j)req(row[j]==std::string_view(reference[off+j]),"exact timed lexical order");++pos;
    };
    U wall=0;
    if(qualify){pos=0;store->select(q,sink);req(pos==s.expected,"exact qualification callback return");calls=1;observed=pos;}
    else{
    const auto wall_begin=Clock::now();
    for(U i=0;i<samples;++i)for(U j=0;j<s.inner;++j){
        pos=0;auto a=Clock::now();store->select(q,sink);auto b=Clock::now();const U ns=elapsed(a,b);req(ns<=UINT32_MAX,"sample duration width");plus(api,ns);
        req(pos==s.expected,"exact timed callback return");plus(calls,1);plus(observed,pos);
        if(j==(i*131+ix)%s.inner)latency[i]=ns;
    }
    wall=elapsed(wall_begin,Clock::now());req(wall>=api&&calls==samples*s.inner&&observed==calls*s.expected,"exact timed totals");
    }
    const auto post_begin=qualify?Clock::time_point{}:Clock::now();pos=0;
    const Emit post=[&](const Store::Row& row){req(pos<codes.size()&&f.code(row)==codes[pos],"exact post ordinal");sink(row);};
    store->select(q,post);req(pos==s.expected&&store->size()==s.graph,"exact post graph and sequence");
    const U post_ns=qualify?0:elapsed(post_begin,Clock::now());
    if(scratch){store.reset();scratch->finish();scratch.reset();}
    if(qualify){for(U v:std::array<U,7>{ix,s.graph,calls,codes.size(),pos,witness,aux})put(raw,v);}
    else{
        for(U v:std::array<U,14>{ix,s.graph,s.inner,calls,observed,codes.size(),pos,api,wall,setup_ns,pre_ns,post_ns,witness,aux})put(raw,v);
        for(auto ns:latency)put(raw,ns,4);
    }
    for(auto v:codes)put(raw,v,4);
    plus(total_calls,calls);plus(total_rows,observed);plus(total_codes,codes.size());
}
}
int main(int argc,char** argv){
    try{
        const bool qualify=argc==2&&std::string_view(argv[1])=="--qualify";
        req((argc==1||qualify)&&std::filesystem::is_empty(std::filesystem::current_path()),"fixed native fresh cwd and argv");
        std::vector<unsigned char> raw;raw.reserve(packet);
        const U size=qualify?qual_packet:packet;
        for(char c:std::string_view(qualify?"TLBCQLF1":"TLBCTIM1"))raw.push_back(c);
        put(raw,role);put(raw,cases_count);put(raw,size);static_assert(std::size(specs)==cases_count);
        if(!qualify)for(U i=0;i<ticks_count;++i){const auto a=Clock::now();const auto b=Clock::now();put(raw,elapsed(a,b));}
        U calls=0,rows=0,codes=0;for(unsigned i=0;i<cases_count;++i)one(i,specs[i],raw,calls,rows,codes,qualify);
        req((qualify?(calls==14&&rows==9512):(calls==129536&&rows==15798272))&&codes==9512,"exact complete roster");
        put(raw,calls);put(raw,rows);put(raw,codes);put(raw,size);
        req(raw.size()==size&&std::filesystem::is_empty(std::filesystem::current_path()),"exact packet and scratch closure");
        std::cout.write(reinterpret_cast<const char*>(raw.data()),static_cast<std::streamsize>(raw.size()));std::cout.flush();req(bool(std::cout),"exact complete output");return 0;
    }catch(const std::exception& e){std::cerr<<"TLBC timing failure: "<<e.what()<<'\n';return 2;}
}
