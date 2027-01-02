// Exact clean SIGA staged-write synthetic arm. No test hooks or external data.
// The separate static-only guard never invokes this executable.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

using triplebit::Store;
using triplebit::experimental::MemorySession;
#if defined(TRIPLEBIT_TEST_SIGA_EAGER) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY)
#error clean isolated SIGA role only
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS != 1
#error exact SIGA macro value
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS)
constexpr std::string_view role="ON";
#else
constexpr std::string_view role="OFF";
#endif
namespace {
constexpr unsigned warmups=4,samples=64;
enum class Kind { One, Eight, Nine, Noop, Raw65 };
struct Fixture { const char* id; unsigned endpoints,degree; Kind kind; };
constexpr std::array<Fixture,14> fixtures{{
    {"S1024_ONE",1024,1,Kind::One},{"S1024_EIGHT",1024,1,Kind::Eight},
    {"S1024_NINE",1024,1,Kind::Nine},{"S1024_NOOP",1024,1,Kind::Noop},
    {"S8192_ONE",4096,2,Kind::One},{"S8192_EIGHT",4096,2,Kind::Eight},
    {"S8192_NINE",4096,2,Kind::Nine},{"S8192_NOOP",4096,2,Kind::Noop},
    {"D32768_ONE",2048,16,Kind::One},{"D32768_EIGHT",2048,16,Kind::Eight},
    {"D32768_NINE",2048,16,Kind::Nine},{"D32768_NOOP",2048,16,Kind::Noop},
    {"D8704_HIGH17",512,17,Kind::One},{"S8192_RAW65",4096,2,Kind::Raw65}
}};
void need(bool b,const char* message){if(!b)throw std::logic_error(message);}
unsigned count(Kind kind){
    switch(kind){case Kind::Eight:return 8;case Kind::Nine:return 9;default:return 1;}
}
std::string term(char tag,unsigned n){return "<urn:siga-clean:"+std::string(1,tag)+std::to_string(n)+">";}
std::string triple(unsigned s,unsigned p,unsigned o){return term('s',s)+" "+term('p',p)+" "+term('o',o)+" .\n";}
unsigned number(std::string_view t,char tag,unsigned bound){
    const std::string prefix="<urn:siga-clean:"+std::string(1,tag);
    need(t.starts_with(prefix)&&t.ends_with('>')&&t.size()>prefix.size()+1,"exact fixture lexical prefix");
    auto body=t.substr(prefix.size(),t.size()-prefix.size()-1);
    need(body.size()==1||body.front()!='0',"canonical fixture index");
    unsigned n=0;auto r=std::from_chars(body.data(),body.data()+body.size(),n);
    need(r.ec==std::errc{}&&r.ptr==body.data()+body.size()&&n<bound,"exact fixture lexical index");
    return n;
}
Store make_store(const Fixture& f){
    std::string rows;
    for(unsigned s=0;s<f.endpoints;++s)for(unsigned p=0;p<f.degree;++p)rows+=triple(s,p,(s+p)%f.endpoints);
    std::istringstream in(std::move(rows));return Store::build(in);
}
void verify(const Store& store,const Fixture& f,bool added){
    const unsigned n=f.endpoints*f.degree,k=count(f.kind),extra=added&&f.kind!=Kind::Noop?k:0;
    std::vector<bool> seen(n+extra,false);std::size_t called=0;
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    const auto query=triplebit::parse_query(in);
    store.select(query,[&](const Store::Row& row){
        need(row.size()==3,"exact result width");
        const auto s=number(row[0],'s',f.endpoints),p=number(row[1],'p',f.degree),o=number(row[2],'o',f.endpoints);
        std::size_t index=0;
        if((s+p)%f.endpoints==o)index=std::size_t(s)*f.degree+p;
        else{
            need(extra&&s<extra&&p==0&&o==s+1,"only exact inserted cross endpoint rows");
            index=n+s;
        }
        need(index<seen.size()&&!seen[index],"exact distinct public row");
        seen[index]=true;++called;
    });
    need(called==seen.size()&&called==store.size(),"exact complete public row set");
}
std::string request(const Fixture& f,bool insertion){
    std::string q=insertion?"INSERT DATA {\n":"DELETE DATA {\n";
    const auto k=count(f.kind);
    const auto raw=f.kind==Kind::Raw65?65:k;
    for(unsigned j=0;j<raw;++j){
        const unsigned s=f.kind==Kind::Raw65?0:j;
        q+=triple(s,0,(f.kind==Kind::Noop&&insertion)?s:s+1);
    }
    q+="}\n";return q;
}
std::uint64_t edit(Store& current,const Fixture& f,const std::string& text,bool insertion){
    using Clock=std::chrono::steady_clock;
    static_assert(Clock::is_steady);
    std::istringstream input(text);
    const auto start=Clock::now();
    auto staged=MemorySession::stage(current,input,std::stop_token{});
    const auto changed=staged.changes;
    current=std::move(staged.store);
    const auto finish=Clock::now();
    const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(finish-start).count();
    const auto k=f.kind==Kind::Noop?0:count(f.kind);
    need(elapsed>0&&elapsed<=175000000000LL,"positive bounded monotonic measured call");
    need(changed.inserted==(insertion?k:0)&&changed.deleted==(insertion?0:k),"exact staged write counts");
    need(current.size()==f.endpoints*f.degree+(insertion?k:0),"exact published size");
    return static_cast<std::uint64_t>(elapsed);
}
void run_case(const Fixture& f){
    auto current=make_store(f);const Store old_pin=current;
    const auto add=request(f,true),del=request(f,false);
    verify(current,f,false);verify(old_pin,f,false);
    std::array<std::array<std::uint64_t,2>,samples> measured{};
    for(unsigned i=0;i<warmups+samples;++i){
        const auto a=edit(current,f,add,true);
        if(i==0||i==warmups-1||i==warmups||i==warmups+samples-1)verify(current,f,true);
        const auto d=edit(current,f,del,false);
        if(i==0||i==warmups-1||i==warmups||i==warmups+samples-1){
            verify(current,f,false);verify(old_pin,f,false);
        }
        if(i>=warmups)measured[i-warmups]={a,d};
    }
    verify(current,f,false);verify(old_pin,f,false);
    std::cout<<"CASE "<<f.id<<" "<<f.endpoints*f.degree<<" "<<f.degree<<" "<<count(f.kind)<<" "<<warmups<<" "<<samples<<"\n";
    for(unsigned i=0;i<samples;++i)std::cout<<"PAIR "<<i<<" "<<measured[i][0]<<" "<<measured[i][1]<<"\n";
}
// Untimed qualification of the SAME binary later used for measured arms.
// Exact lexical membership and retained snapshots; no clock is read here.
struct Witness {std::size_t rows=0;std::uint64_t sum=0,fold=0;};
std::uint64_t ordinal_mix(std::uint64_t v){
    v+=0x9e3779b97f4a7c15ULL;
    v=(v^(v>>30))*0xbf58476d1ce4e5b9ULL;
    v=(v^(v>>27))*0x94d049bb133111ebULL;
    return v^(v>>31);
}
Witness qualify_verify(const Store& store,const Fixture& f,bool added){
    const unsigned n=f.endpoints*f.degree,k=count(f.kind),extra=added&&f.kind!=Kind::Noop?k:0;
    std::vector<bool> seen(n+extra,false);Witness w;
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    const auto query=triplebit::parse_query(in);
    store.select(query,[&](const Store::Row& row){
        need(row.size()==3,"qualification exact result width");
        const auto s=number(row[0],'s',f.endpoints),p=number(row[1],'p',f.degree),o=number(row[2],'o',f.endpoints);
        std::size_t index=0;
        if((s+p)%f.endpoints==o)index=std::size_t(s)*f.degree+p;
        else{
            need(extra&&s<extra&&p==0&&o==s+1,"qualification exact inserted cross endpoint row");
            index=n+s;
        }
        need(index<seen.size()&&!seen[index],"qualification exact distinct public row");
        seen[index]=true;++w.rows;
        const auto mixed=ordinal_mix(static_cast<std::uint64_t>(index));
        w.sum+=mixed;w.fold^=mixed;
    });
    need(w.rows==seen.size()&&w.rows==store.size(),"qualification exact complete lexical row set");
    return w;
}
Store::UpdateResult qualify_edit(Store& current,const Fixture& f,const std::string& text,bool insertion){
    std::istringstream input(text);
    auto staged=MemorySession::stage(current,input,std::stop_token{});
    const auto changed=staged.changes;
    current=std::move(staged.store);
    const auto k=f.kind==Kind::Noop?0:count(f.kind);
    need(changed.inserted==(insertion?k:0)&&changed.deleted==(insertion?0:k),"qualification exact staged write counts");
    need(current.size()==f.endpoints*f.degree+(insertion?k:0),"qualification exact published size");
    return changed;
}
void qualify_cancel(const Store& current,const std::string& text){
    std::istringstream input(text);std::stop_source stop;
    need(stop.request_stop(),"fresh pre-cancel");
    bool caught=false;
    try{(void)MemorySession::stage(current,input,stop.get_token());}
    catch(const std::runtime_error& e){
        need(std::string_view(e.what())=="query cancelled","exact pre-cancel identity");
        caught=true;
    }
    need(caught,"pre-cancel must not publish");
}
void emit_witness(std::string_view label,const Witness& w){
    std::cout<<"STATE "<<label<<" "<<w.rows<<" "<<w.sum<<" "<<w.fold<<"\n";
}
void qualify_case(const Fixture& f){
    auto current=make_store(f);const Store old_pin=current;
    const auto add=request(f,true),del=request(f,false);
    const auto initial=qualify_verify(current,f,false);
    qualify_cancel(current,add);
    const auto canceled_add=qualify_verify(current,f,false);
    const auto inserted=qualify_edit(current,f,add,true);
    const Store inserted_pin=current;
    const auto after_add=qualify_verify(current,f,true);
    const auto old_after_add=qualify_verify(old_pin,f,false);
    qualify_cancel(current,del);
    const auto canceled_del=qualify_verify(current,f,true);
    const auto deleted=qualify_edit(current,f,del,false);
    const auto final=qualify_verify(current,f,false);
    const auto old_final=qualify_verify(old_pin,f,false);
    const auto inserted_final=qualify_verify(inserted_pin,f,true);
    std::cout<<"QCASE "<<f.id<<" "<<f.endpoints*f.degree<<" "<<f.degree<<" "<<count(f.kind)<<" "
             <<inserted.inserted<<" "<<inserted.deleted<<" "<<deleted.inserted<<" "<<deleted.deleted<<" 2\n";
    emit_witness("initial",initial);
    emit_witness("canceled_add",canceled_add);
    emit_witness("after_add",after_add);
    emit_witness("old_after_add",old_after_add);
    emit_witness("canceled_del",canceled_del);
    emit_witness("final",final);
    emit_witness("old_final",old_final);
    emit_witness("inserted_final",inserted_final);
}

}
int main(int argc,char** argv){
    if(argc==2&&std::string_view(argv[1])=="--qualify-siga-fixed-arm"){
        try{
            std::cout<<"SIGA_CLEAN_QUALIFY_V1 "<<role<<" "<<fixtures.size()<<" 8 2\n";
            for(const auto& f:fixtures)qualify_case(f);
            std::cout<<"QDONE "<<fixtures.size()<<" 112 28\n";return 0;
        }catch(const std::exception& e){
            std::cerr<<"SIGA clean qualification failed: "<<e.what()<<"\n";return 2;
        }
    }
    if(argc!=2||std::string_view(argv[1])!="--measure-siga-fixed-arm")return 125;
    try{
        std::cout<<"SIGA_CLEAN_WRITE_V1 "<<role<<" "<<fixtures.size()<<" "<<warmups<<" "<<samples<<"\n";
        for(const auto& f:fixtures)run_case(f);
        std::cout<<"DONE "<<fixtures.size()<<"\n";return 0;
    }catch(const std::exception& e){
        std::cerr<<"SIGA clean fixed arm failed: "<<e.what()<<"\n";return 2;
    }
}
