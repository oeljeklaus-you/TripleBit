// Private exact synthetic matcher for PSDC-C1; no product hooks, no timing in build CI.
#include "storage/memory_generation.hpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <exception>
#include <iostream>
#include <latch>
#include <map>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <tuple>
#include <vector>
#include <unistd.h>

namespace {
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Clock=std::chrono::steady_clock;
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;
using Numeric=std::tuple<std::size_t,std::size_t,std::size_t>;
using Projection=std::array<std::string_view,3>;
constexpr std::size_t edits=128,point_reads=8192,scan_reads=256,chunk=64;
constexpr auto full_query="SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
void need(bool x,const char* reason){if(!x)throw std::runtime_error(reason);}
std::uint64_t ns(Clock::time_point s,Clock::time_point e){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(e-s).count();
    need(n>0,"nonpositive clock interval");return static_cast<std::uint64_t>(n);
}
std::string iri(char role,std::size_t p,std::size_t i){
    return "<urn:c1:"+std::string(1,role)+":"+std::to_string(p)+":"+std::to_string(i)+">";
}
std::string line(const Triple& t){return std::get<0>(t)+" "+std::get<1>(t)+" "+std::get<2>(t)+" . ";}
Triple row(std::size_t p,std::size_t i,std::size_t obj){return {iri('s',p,i),iri('p',p,0),iri('o',p,obj)};}
std::string swap_body(const Triple& old,const Triple& fresh){
    return "DELETE DATA { "+line(old)+"}; INSERT DATA { "+line(fresh)+"}";
}
struct Shape{std::string_view name;std::size_t preds,per;};
Shape shape(std::string_view s){
    if(s=="small")return {s,8,32};
    if(s=="single")return {s,1,8192};
    throw std::invalid_argument("small|single");
}
struct Edit{Triple old,fresh;std::string body;};
Edit make_edit(Shape f,std::size_t id){
    const auto p=f.name=="small"?id/16:0;
    const auto i=f.name=="small"?id%16:id;
    need(id<edits&&p<f.preds&&i+1<f.per,"edit fixture bound");
    auto old=row(p,i,i),fresh=row(p,i,i+1);
    return {old,fresh,swap_body(old,fresh)};
}
Edit warm_edit(Shape f){
    auto old=row(f.preds-1,f.per-1,f.per-1),fresh=row(f.preds-1,f.per-1,0);
    return {old,fresh,swap_body(old,fresh)};
}
void apply_edit_oracle(Rows& r,const Edit& e){
    need(r.erase(e.old)==1&&r.insert(e.fresh).second,"independent edit oracle");
}
Rows all(const Owner::ReadPin& pin){
    Rows r;std::size_t n=0;
    pin.select(full_query,[&](const triplebit::Store::Row& v){
        need(v.size()==3,"full projection");++n;
        need(r.emplace(v[0],v[1],v[2]).second,"duplicate full row");
    });
    need(n==r.size()&&n==pin.size(),"exact full row count");return r;
}
struct Initialized{Rows rows;Owner::Version base,warm;};
Initialized initialize(Owner& owner,Shape f){
    std::vector<Triple> ordered;ordered.reserve(f.preds*f.per);
    Rows expected;
    for(std::size_t p=0;p<f.preds;++p)for(std::size_t i=0;i<f.per;++i){
        ordered.push_back(row(p,i,i));need(expected.insert(ordered.back()).second,"seed uniqueness");
    }
    auto v=owner.version();need(v.revision==0,"fresh owner");
    for(std::size_t off=0;off<ordered.size();off+=chunk){
        auto end=std::min(off+chunk,ordered.size());
        std::string body="INSERT DATA { ";
        for(std::size_t i=off;i<end;++i)body+=line(ordered[i]);
        body+="}";need(body.size()<=8192,"bounded seed body");
        auto r=owner.update(body,v);
        need(r.previous==v&&r.current.epoch==v.epoch&&r.current.revision==v.revision+1&&
             r.changes.inserted==end-off&&!r.changes.deleted,"seed exact receipt");
        v=r.current;
    }
    need(v.revision==(ordered.size()+chunk-1)/chunk&&all(owner.pin())==expected,"seed full bag");
    auto warm=warm_edit(f);auto r=owner.update(warm.body,v);
    need(r.previous==v&&r.current.epoch==v.epoch&&r.current.revision==v.revision+1&&
         r.changes.deleted==1&&r.changes.inserted==1,"warm exact receipt");
    apply_edit_oracle(expected,warm);need(all(owner.pin())==expected,"warm exact bag");
    return {std::move(expected),v,r.current};
}
std::size_t decimal(std::string_view s){
    need(!s.empty()&&(s.size()==1||s.front()!='0'),"canonical decimal");
    std::size_t n=0;auto [p,e]=std::from_chars(s.data(),s.data()+s.size(),n);
    need(e==std::errc{}&&p==s.data()+s.size(),"numeric IRI");return n;
}
std::pair<std::size_t,std::size_t> decode(std::string_view x,char role){
    const auto prefix="<urn:c1:"+std::string(1,role)+":";
    need(x.starts_with(prefix)&&x.ends_with(">"),"IRI prefix/suffix");
    x.remove_prefix(prefix.size());x.remove_suffix(1);
    auto split=x.find(':');need(split!=std::string_view::npos,"IRI delimiter");
    return {decimal(x.substr(0,split)),decimal(x.substr(split+1))};
}
void emit_rows(std::string_view label,const Rows& rows,Shape f){
    std::vector<Numeric> out;out.reserve(rows.size());
    for(const auto& [s,p,o]:rows){
        const auto [sp,si]=decode(s,'s');const auto [pp,pi]=decode(p,'p');const auto [op,oi]=decode(o,'o');
        need(sp==pp&&op==pp&&pi==0&&pp<f.preds&&si<f.per&&oi<f.per,"numeric row scope");
        need(row(pp,si,oi)==Triple{s,p,o},"exact lexical row");
        out.emplace_back(pp,si,oi);
    }
    std::sort(out.begin(),out.end());need(std::adjacent_find(out.begin(),out.end())==out.end(),"numeric duplicate");
    for(const auto& [p,s,o]:out)std::cout<<label<<' '<<p<<' '<<s<<' '<<o<<'\n';
}
const char* compiled_mode(){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_C1_BLOCK_PAYLOADS
    return "on";
#else
    return "off";
#endif
}
void header(Shape f,std::string_view op,const Initialized& seed){
    std::cout<<"C1_V1 "<<compiled_mode()<<' '<<f.name<<' '<<op<<' '<<f.preds<<' '<<f.per
             <<' '<<seed.base.revision<<' '<<seed.warm.revision;
    for(auto w:seed.warm.epoch)std::cout<<' '<<w;std::cout<<'\n';
}
struct WriteSample{std::uint64_t latency=0;std::optional<Owner::Commit> receipt;std::string_view outcome="none";};
void write_case(Shape f){
    Owner owner({8,3,f.preds*f.per+64,16*1024*1024});
    auto seed=initialize(owner,f);const auto old=owner.pin();need(old.version()==seed.warm,"retained baseline");
    std::array<Edit,edits> script;Rows expected=seed.rows;
    for(std::size_t i=0;i<edits;++i){script[i]=make_edit(f,i);apply_edit_oracle(expected,script[i]);}
    std::array<WriteSample,edits> samples;
    auto version=seed.warm;auto wall_start=Clock::now();std::size_t attempted=0;
    for(std::size_t i=0;i<edits;++i){
        auto& a=samples[i];const auto start=Clock::now();
        try{a.receipt=owner.update(script[i].body,version);a.outcome="accepted";}
        catch(const Owner::Busy&){a.outcome="busy";}
        catch(const Owner::Stale&){a.outcome="stale";}
        catch(const std::bad_alloc&){a.outcome="oom";}
        catch(...){a.outcome="other";}
        a.latency=ns(start,Clock::now());++attempted;
        if(!a.receipt)break;
        version=a.receipt->current;
    }
    auto wall=ns(wall_start,Clock::now());header(f,"write",seed);
    for(std::size_t i=0;i<attempted;++i){
        const auto& a=samples[i];std::cout<<"W "<<i<<' '<<a.outcome<<' '<<a.latency;
        if(a.receipt){const auto& r=*a.receipt;std::cout<<' '<<r.previous.revision<<' '<<r.current.revision<<' '<<r.changes.deleted<<' '<<r.changes.inserted;}
        std::cout<<'\n';
    }
    std::cout<<std::flush;need(attempted==edits,"matched write incomplete");
    auto prior=seed.warm;
    for(const auto& a:samples){
        need(a.receipt.has_value(),"write rejected");
        const auto& r=*a.receipt;
        need(r.previous==prior&&r.current.epoch==prior.epoch&&r.current.revision==prior.revision+1&&r.changes.deleted==1&&r.changes.inserted==1,"exact serial write receipt");
        prior=r.current;
    }
    need(owner.version()==prior&&old.version()==seed.warm,"write version chain");
    auto actual_old=all(old),actual_final=all(owner.pin());
    need(actual_old==seed.rows&&actual_final==expected,"matched old/final RDF bag");
    emit_rows("OLD",actual_old,f);emit_rows("FINAL",actual_final,f);
    std::cout<<"PASS_WRITE "<<edits<<' '<<wall<<' '<<prior.revision<<"\n"<<std::flush;
}
enum class Family{Ask,Subject,Object,Predicate,Full};
const char* family(Family f){
    switch(f){case Family::Ask:return "ask";case Family::Subject:return "subject";case Family::Object:return "object";
    case Family::Predicate:return "predicate";case Family::Full:return "full";}
    throw std::logic_error("family");
}
// One immutable oracle per graph; projections reference stable seed rows.
// Each query owns its own bounded seen bitset and latency sample. No repeated
// 8192-row expected-vector allocations in the 8-worker read cohort.
struct ReadOracle{
    std::map<std::string_view,std::vector<Projection>> subjects,objects;
    std::vector<Projection> predicate,full,empty;
    explicit ReadOracle(const Rows& rows){
        for(const auto& [s,p,o]:rows){
            subjects[s].push_back({p,o,{}});
            objects[o].push_back({s,p,{}});
            predicate.push_back({s,o,{}});
            full.push_back({s,p,o});
        }
        const auto normalize=[](auto& v){
            std::sort(v.begin(),v.end());
            need(std::adjacent_find(v.begin(),v.end())==v.end(),"projection uniqueness");
        };
        for(auto& [key,v]:subjects)normalize(v);
        for(auto& [key,v]:objects)normalize(v);
        normalize(predicate);normalize(full);
    }
};
struct ReadSpec{
    Family family{};std::string query;
    bool ask_expected=false,ask_actual=false;
    std::size_t width=0,seen_count=0;
    const std::vector<Projection>* expected=nullptr;
    std::vector<unsigned char> seen;
    std::uint64_t latency=0;
};
ReadSpec read_spec(std::size_t id,bool scan,const Rows& rows,const ReadOracle& oracle){
    need(id<(scan?scan_reads:point_reads),"read ID");ReadSpec r;
    constexpr std::size_t p=0,per=8192;
    const auto i=(id*7)%per;
    const auto s=iri('s',p,i),pred=iri('p',p,0),o=iri('o',p,i);
    if(!scan&&id<4096){
        r.family=Family::Ask;auto t=row(p,i,id%2?(i+2)%per:i);
        r.query="ASK WHERE { "+line(t)+"}";r.ask_expected=rows.contains(t);return r;
    }
    if(!scan&&id<6144){
        r.family=Family::Subject;r.width=2;r.query="SELECT ?p ?o WHERE { "+s+" ?p ?o }";
        const auto it=oracle.subjects.find(s);
        r.expected=it==oracle.subjects.end()?&oracle.empty:&it->second;
    }else if(!scan){
        r.family=Family::Object;r.width=2;r.query="SELECT ?s ?p WHERE { ?s ?p "+o+" }";
        const auto it=oracle.objects.find(o);
        r.expected=it==oracle.objects.end()?&oracle.empty:&it->second;
    }else if(id<128){
        r.family=Family::Predicate;r.width=2;r.query="SELECT ?s ?o WHERE { ?s "+pred+" ?o }";
        r.expected=&oracle.predicate;
    }else{
        r.family=Family::Full;r.width=3;r.query=full_query;r.expected=&oracle.full;
    }
    r.seen.resize((r.expected->size()+7)/8);return r;
}
void read_one(const Owner::ReadPin& pin,ReadSpec& r){
    auto start=Clock::now();
    if(r.family==Family::Ask)r.ask_actual=pin.ask(r.query);
    else pin.select(r.query,[&](const triplebit::Store::Row& v){
        need(v.size()==r.width&&r.expected,"read projection width");Projection key{};
        for(std::size_t j=0;j<v.size();++j)key[j]=v[j];
        const auto it=std::lower_bound(r.expected->begin(),r.expected->end(),key);
        need(it!=r.expected->end()&&*it==key,"unexpected read result");
        const auto index=static_cast<std::size_t>(it-r.expected->begin());const auto mask=static_cast<unsigned char>(1u<<(index%8));
        need(!(r.seen[index/8]&mask),"duplicate read result");
        r.seen[index/8]|=mask;++r.seen_count;
    });
    r.latency=ns(start,Clock::now());
}
void emit_read(std::size_t id,const ReadSpec& r){
    std::cout<<"R "<<id<<' '<<family(r.family)<<' '<<r.latency<<' ';
    if(r.family==Family::Ask){
        need(r.ask_actual==r.ask_expected,"ASK exact result");
        std::cout<<(r.ask_actual?1:0)<<" -\n";return;
    }
    need(r.expected&&r.seen_count==r.expected->size(),"read complete exact bag");
    for(std::size_t i=0;i<r.expected->size();++i)need(r.seen[i/8]&(1u<<(i%8)),"missing read result");
    std::cout<<r.seen_count<<' ';
    constexpr char hex[]="0123456789abcdef";
    if(r.seen.empty())std::cout<<'-';
    else for(auto b:r.seen)std::cout<<hex[b>>4]<<hex[b&15];
    std::cout<<'\n';
}
void read_case(Shape f,std::size_t n,bool scan){
    need(f.name=="single"&&(n==1||n==8),"fixed read shape/workers");
    Owner owner({8,3,f.preds*f.per+64,16*1024*1024});auto seed=initialize(owner,f);
    const auto count=scan?scan_reads:point_reads;
    const ReadOracle oracle(seed.rows);
    std::vector<ReadSpec> specs;specs.reserve(count);
    for(std::size_t i=0;i<count;++i)specs.push_back(read_spec(i,scan,seed.rows,oracle));
    std::latch ready(static_cast<std::ptrdiff_t>(n)),go(1);
    std::atomic<bool> abort{false};
    std::array<std::exception_ptr,8> errors{};
    std::vector<std::jthread> workers;workers.reserve(n);
    try{
        for(std::size_t j=0;j<n;++j)workers.emplace_back([&,j]{
            std::optional<Owner::ReadPin> pin;
            try{pin.emplace(owner.pin());need(pin->version()==seed.warm,"read exact version");}
            catch(...){errors[j]=std::current_exception();}
            ready.count_down();go.wait();
            if(abort.load(std::memory_order_acquire)||errors[j])return;
            try{for(std::size_t i=j;i<count;i+=n)read_one(*pin,specs[i]);}
            catch(...){errors[j]=std::current_exception();}
        });
    }catch(...){abort.store(true,std::memory_order_release);go.count_down();throw;}
    ready.wait();auto start=Clock::now();go.count_down();for(auto& w:workers)w.join();
    auto wall=ns(start,Clock::now());
    for(std::size_t j=0;j<n;++j)if(errors[j])std::rethrow_exception(errors[j]);
    header(f,scan?(n==1?"scan1":"scan8"):(n==1?"point1":"point8"),seed);
    for(std::size_t i=0;i<count;++i){need(specs[i].latency>0,"read incomplete");emit_read(i,specs[i]);}
    need(owner.version()==seed.warm,"read-only version");
    auto actual=all(owner.pin());need(actual==seed.rows,"read-only exact graph");
    emit_rows("FINAL",actual,f);std::cout<<"PASS_READ "<<n<<' '<<count<<' '<<wall<<"\n"<<std::flush;
}
} // namespace
// Source-pinned CI-only pre-work protocol; no argument parsing, fixture,
// graph, worker, seed or timed operation before exact G followed by EOF.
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
    try{
        need(argc==3,"exact shape and operation required");auto f=shape(argv[1]);std::string_view op=argv[2];
        if(op=="write")write_case(f);
        else if(op=="point1")read_case(f,1,false);
        else if(op=="point8")read_case(f,8,false);
        else if(op=="scan1")read_case(f,1,true);
        else if(op=="scan8")read_case(f,8,true);
        else throw std::invalid_argument("write|point1|point8|scan1|scan8");
        return 0;
    }catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 1;}
}
