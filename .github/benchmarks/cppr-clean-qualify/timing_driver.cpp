// Clean matched CPPR qualification and timing: same exact binary, no observer.
#include "triplebit.hpp"
#include "fixtures.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <iostream>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE) && TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE == 1
constexpr unsigned role=1;
#elif !defined(TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE)
constexpr unsigned role=0;
#else
#error exact clean role
#endif
namespace {
using U=std::uint64_t; using triplebit::Store; using triplebit::Query;
using Clock=std::chrono::steady_clock;
using Row=std::vector<std::string>; using Rows=std::vector<Row>;
constexpr unsigned samples=256,warmups=32,ncase=14; constexpr U qsize=29880,tsize=53536;
static_assert(Clock::is_steady);
void req(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
void put(std::vector<unsigned char>& out,U n,unsigned width=8){
    req(width==8||(width==4&&n<=UINT32_MAX),"exact wire width");
    for(unsigned i=0;i<width;++i)out.push_back(static_cast<unsigned char>(n>>(i*8)));
}
void plus(U& a,U b){req(b<=std::numeric_limits<U>::max()-a,"bounded sum");a+=b;}
U ns(Clock::time_point a,Clock::time_point b){auto x=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();req(x>=0,"steady clock");return static_cast<U>(x);}
std::string node(unsigned r,unsigned k){return "<urn:cp:root"+std::to_string(r)+"n"+std::to_string(k)+">";}
std::string tag(unsigned r,unsigned k){return "<urn:cp:root"+std::to_string(r)+"tag"+std::to_string(k)+">";}
struct Prepared {
    Store store;Query query;Rows oracle;
    explicit Prepared(const Spec& s){
        std::ostringstream nt;std::string_view kind=s.kind,mode=s.mode;
        const unsigned nodes=kind=="chain"?s.n+1:s.n;
        std::vector<std::vector<unsigned>> forward(nodes),backward(nodes);
        for(unsigned a=0;a<nodes;++a){
            if(kind=="dense"){for(unsigned b=0;b<nodes;++b)if(a!=b)forward[a].push_back(b);}
            else if(kind=="cycle")forward[a].push_back((a+1)%nodes);
            else if(a+1<nodes)forward[a].push_back(a+1);
        }
        for(unsigned a=0;a<nodes;++a)for(auto b:forward[a])backward[b].push_back(a);
        const unsigned start=mode=="backward"?nodes-1:0;
        const auto& adj=mode=="backward"?backward:forward;
        std::set<unsigned> reached;
        if(mode=="sequence"){
            for(auto a:adj[start])for(auto b:adj[a])reached.insert(b);
        }else{
            std::vector<unsigned> queue=adj[start];
            if(mode=="star")reached.insert(start);
            for(std::size_t i=0;i<queue.size();++i)if(reached.insert(queue[i]).second)
                for(auto b:adj[queue[i]])queue.push_back(b);
        }
        for(unsigned r=0;r<s.roots;++r){
            for(unsigned t=0;t<s.tags;++t)nt<<node(r,start)<<" <urn:cp:seed> "<<tag(r,t)<<" .\n";
            for(unsigned a=0;a<nodes;++a)for(auto b:forward[a])nt<<node(r,a)<<" <urn:cp:p> "<<node(r,b)<<" .\n";
            for(unsigned t=0;t<s.tags;++t){
                if(mode=="filter"&&(r||t))continue;
                if(mode=="distinct"&&t)continue;
                for(auto b:reached){
                    if(s.width==1)oracle.push_back({node(r,b)});
                    else oracle.push_back({tag(r,t),node(r,b)});
                }
            }
        }
        std::sort(oracle.begin(),oracle.end());
        std::istringstream in(nt.str());store=Store::build(in);
        std::string text="SELECT ";
        if(mode=="distinct")text+="DISTINCT ";
        text+=s.width==1?"?t ":"?tag ?t ";
        text+="WHERE { ?s <urn:cp:seed> ?tag . ";
        if(mode=="backward")text+="?t <urn:cp:p>+ ?s . ";
        else if(mode=="star")text+="?s <urn:cp:p>* ?t . ";
        else if(mode=="sequence")text+="?s <urn:cp:p>/<urn:cp:p> ?t . ";
        else text+="?s <urn:cp:p>+ ?t . ";
        if(mode=="filter")text+="FILTER(sameTerm(?tag,"+tag(0,0)+")) ";
        std::istringstream input(text+"}");query=triplebit::parse_query(input);
        req(store.size()==s.graph&&oracle.size()==s.rows&&query.projection.size()==s.width,"exact graph/lexical oracle");
        if(s.target)req(query.group&&query.group->steps.size()==2&&query.group->filters.empty()&&!query.distinct,"exact target query admission shape");
    }
    void call(const Spec& s,const std::function<void(const Store::Row&)>& emit)const{
        if(std::string_view(s.mode)=="workers")store.select_parallel(query,emit,2);
        else store.select(query,emit);
    }
};
bool same(const Store::Row& row,const Row& expected){return row.size()==expected.size()&&std::equal(row.begin(),row.end(),expected.begin());}
struct Witness {
    const Prepared& f;const Spec& s;Rows reference;std::vector<U> codes;
    Witness(const Prepared& p,const Spec& spec):f(p),s(spec){
        reference.reserve(s.rows);codes.reserve(s.rows);
        f.call(s,[&](const Store::Row& row){
            req(reference.size()<s.rows&&row.size()==s.width,"bounded exact pre rows");
            Row copy(row.begin(),row.end());auto it=std::lower_bound(f.oracle.begin(),f.oracle.end(),copy);
            req(it!=f.oracle.end()&&*it==copy,"independent full lexical oracle row");
            codes.push_back(static_cast<U>(it-f.oracle.begin()));reference.push_back(std::move(copy));
        });
        auto bag=reference;std::sort(bag.begin(),bag.end());req(bag==f.oracle,"exact complete pre lexical multiplicity");
        req(reference.size()==s.rows,"exact row count");
    }
    void checked_call()const{
        std::size_t cursor=0;
        f.call(s,[&](const Store::Row& row){req(cursor<reference.size()&&same(row,reference[cursor]),"exact lexical row order");++cursor;});
        req(cursor==s.rows&&f.store.size()==s.graph,"exact callback closure");
    }
    void payload(std::vector<unsigned char>& raw,unsigned ix)const{
        for(U n:std::array<U,4>{ix,s.graph,s.rows,s.width})put(raw,n);
        for(U n:codes)put(raw,n,4);
    }
};
void qualify(std::vector<unsigned char>& raw){
    for(char c:std::string_view("CPPRQ001"))raw.push_back(c);
    put(raw,role);put(raw,ncase);put(raw,qsize);
    U rows=0;
    for(unsigned i=0;i<ncase;++i){const auto& s=cases[i];Prepared f(s);Witness w(f,s);w.checked_call();w.payload(raw,i);plus(rows,s.rows);}
    put(raw,rows);put(raw,2*rows);put(raw,qsize);
    req(rows==7344&&raw.size()==qsize,"exact untimed full closure");
}
void timing(std::vector<unsigned char>& raw){
    for(char c:std::string_view("CPPRT001"))raw.push_back(c);
    put(raw,role);put(raw,ncase);put(raw,tsize);
    for(unsigned i=0;i<1024;++i){auto a=Clock::now();auto b=Clock::now();put(raw,ns(a,b));}
    U calls_total=0,rows_total=0,codes_total=0;
    for(unsigned ix=0;ix<ncase;++ix){
        const auto setup=Clock::now();const auto& s=cases[ix];Prepared f(s);const auto before=Clock::now();Witness w(f,s);
        const auto warmed=Clock::now();
        std::size_t pos=0;
        const std::function<void(const Store::Row&)> sink=[&](const Store::Row& row){req(pos<w.reference.size()&&same(row,w.reference[pos]),"exact timed lexical row");++pos;};
        auto call=[&]{pos=0;f.call(s,sink);};
        auto check=[&]{req(pos==s.rows,"exact callback return");};
        for(unsigned i=0;i<warmups;++i){call();check();}
        const auto wall0=Clock::now();U api=0,calls=0,rows=0;std::array<U,samples> d{};
        for(unsigned i=0;i<samples;++i)for(unsigned j=0;j<s.inner;++j){
            pos=0;auto a=Clock::now();f.call(s,sink);auto b=Clock::now();U dt=ns(a,b);
            req(dt>0&&dt<=UINT32_MAX,"exact API duration");plus(api,dt);check();plus(calls,1);plus(rows,pos);
            if(j==(i*131+ix)%s.inner)d[i]=dt;
        }
        const auto end=Clock::now();const U wall=ns(wall0,end);w.checked_call();const auto post=Clock::now();
        req(wall>=api&&calls==U{samples}*s.inner&&rows==calls*s.rows,"exact measured denominator");
        for(U n:std::array<U,14>{ix,s.graph,s.rows,s.width,s.inner,calls,rows,api,wall,ns(setup,before),ns(before,warmed),ns(warmed,wall0),ns(end,post),warmups})put(raw,n);
        for(auto v:d)put(raw,v,4);for(auto v:w.codes)put(raw,v,4);
        plus(calls_total,calls);plus(rows_total,rows);plus(codes_total,s.rows);
    }
    for(U n:{calls_total,rows_total,codes_total,tsize})put(raw,n);
    req(calls_total==65536&&rows_total==28213248&&codes_total==7344&&raw.size()==tsize,"exact timing full closure");
}
}
int main(int argc,char** argv){
    try{
        const bool q=argc==2&&std::string_view(argv[1])=="--qualify";
        req((argc==1||q)&&std::size(cases)==ncase&&std::filesystem::is_empty(std::filesystem::current_path()),"fixed fresh empty cwd and argv");
        std::vector<unsigned char> raw;raw.reserve(q? qsize:tsize);if(q)qualify(raw);else timing(raw);
        req(std::filesystem::is_empty(std::filesystem::current_path()),"no unexpected scratch");
        std::cout.write(reinterpret_cast<const char*>(raw.data()),static_cast<std::streamsize>(raw.size()));std::cout.flush();req(bool(std::cout),"bounded full packet");
        return 0;
    }catch(const std::exception& e){std::cerr<<"CPPR clean failure: "<<e.what()<<'\n';return 2;}
}
