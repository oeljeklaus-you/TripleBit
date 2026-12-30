// Exact native-qualified PCM fixture: compile-only matched benchmarking helper.
// Runtime must pass independent protected prework and result gate.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <chrono>
#include <cerrno>
#include <cstdint>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <unistd.h>
#include <vector>
#if defined(TRIPLEBIT_PCM_DIAGNOSTIC) || defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS) || defined(TRIPLEBIT_MERGE_SKIP_WORK_COUNTERS)
#error matched timing contains no diagnostic observers
#endif
using Store=triplebit::Store;
using Rows=std::vector<std::vector<std::string>>;
using Triple=std::array<std::string,3>;
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string term(const char* prefix,unsigned n){return std::string("<urn:")+prefix+std::to_string(n)+">";}
std::string hub(unsigned n){return term("hub",n);}
std::string pred(unsigned n){return term("p",n);}
std::string val(unsigned p,unsigned v){return "<urn:v"+std::to_string(p)+"-"+std::to_string(v)+">";}
constexpr char seed[]="<urn:seed>",yes[]="<urn:yes>",ok[]="<urn:ok>",end[]="<urn:end>",order[]="<urn:order>",marker[]="<urn:marker>";
triplebit::Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
struct Data {
    bool incoming=false;
    unsigned hubs=128,targets=4;
    std::vector<Triple> facts;
    std::set<Triple> unique;
    void add(std::string a,std::string p,std::string b){Triple t{std::move(a),std::move(p),std::move(b)};if(unique.insert(t).second)facts.push_back(std::move(t));}
    void edge(unsigned h,unsigned p,unsigned v){auto a=hub(h),b=val(p,v);if(incoming)std::swap(a,b);add(a,pred(p),b);}
    Data(bool in,bool packed,unsigned n=128,unsigned k=4,bool all=false,bool first_single=false,bool generations=false):incoming(in),hubs(n),targets(k){
        // Seed dictionary with predicate terms in compact known order
        // (Graph::build interns in input order), even for incoming case.
        for(unsigned p=0;p<k;++p)add("<urn:root>",order,pred(p));
        for(unsigned p=0;p<8;++p)add("<urn:root>",order,term("f",p));
        for(unsigned h=0;h<n;++h)add(hub(h),seed,yes);
        add(yes,end,ok);add(yes,marker,ok);
        for(unsigned h=0;h<n;++h){
            for(unsigned p=0;p<k;++p){
                if(all||h<n/2||p!=h%k){
                    edge(h,p,0);if(!(first_single&&h==0&&p==0))edge(h,p,1);
                }
            }
            if(packed)for(unsigned p=0;p<8;++p){
                if(incoming)add(val(90,p),term("f",p),hub(h));
                else add(hub(h),term("f",p),val(90,p));
            }
        }
        if(generations)for(unsigned i=0;i<8192;++i)add(term("bulk-a",i),"<urn:bulk>",term("bulk-b",i));
    }
    std::string input()const{std::ostringstream s;for(const auto& t:facts)s<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";return s.str();}
    Store store()const{std::istringstream s(input());return Store::build(s);}
    std::string chain()const{return "?hub <urn:seed> ?z . ?z <urn:end> <urn:ok> . ";}
    std::string leaf(unsigned p,const std::string& other)const{
        return incoming?other+" "+pred(p)+" ?hub . ":"?hub "+pred(p)+" "+other+" . ";
    }
    std::string bgp()const{auto s=chain();for(unsigned p=0;p<targets;++p)s+=leaf(p,"?l"+std::to_string(p));return s;}
    Rows bag(bool full=false)const{
        Rows out;
        for(unsigned h=0;h<hubs;++h){
            Rows current{{hub(h)}};
            for(unsigned p=0;p<targets;++p){
                Rows next;
                for(unsigned v=0;v<2;++v){
                    Triple t=incoming?Triple{val(p,v),pred(p),hub(h)}:Triple{hub(h),pred(p),val(p,v)};
                    if(!unique.contains(t))continue;
                    for(auto row:current){if(full)row.push_back(val(p,v));next.push_back(std::move(row));}
                }
                current=std::move(next);
            }
            out.insert(out.end(),current.begin(),current.end());
        }
        std::sort(out.begin(),out.end());return out;
    }
};
std::string full_query(const Data& d){
    auto q=std::string("SELECT ?hub");for(unsigned p=0;p<d.targets;++p)q+=" ?l"+std::to_string(p);
    return q+" { "+d.bgp()+" }";
}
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



constexpr unsigned warmups=32,block_size=64;
constexpr std::array<unsigned,8> counts{2048,2048,8192,8192,2048,2048,2048,8192};
constexpr unsigned total_samples=34816;
static_assert(5*2048+3*8192==total_samples);

std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto byte=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){
        for(const auto& cell:row){for(unsigned char c:cell)byte(c);byte(0);}
        byte(255);
    }
    return h;
}
struct Case {
    unsigned cls;
    Data data;
    std::string text;
    Rows expected;
    explicit Case(unsigned c):cls(c),data(c==1||c==3||c==5,c!=4&&c!=5){
        if(c==0||c==1||c==4||c==5){text=full_query(data);expected=data.bag(true);}
        else if(c==2||c==3){text="SELECT ?z { "+data.bgp()+" } LIMIT 5 OFFSET 3";expected=Rows(5,{yes});}
        else if(c==6){text="SELECT ?z { "+data.chain()+"?hub <urn:p0> ?a . ?hub <urn:p1> ?b . ?hub <urn:p1> ?c . }";expected=Rows(768,{yes});}
        else{need(c==7,"exact fallback class");text="SELECT ?z { "+data.chain()+"?hub <urn:p0> ?hub . ?hub <urn:p1> ?a . }";}
        constexpr std::array<unsigned,8> rows{1024,1024,5,5,1024,1024,768,0};
        need(expected.size()==rows.at(c),"exact independent output cardinality");
    }
};
void exact(Rows& actual,const Rows& expected){
    std::sort(actual.begin(),actual.end());need(actual==expected,"exact complete RDF projected multiset");
}
void run_class(unsigned cls){
    const Case c(cls);
    const auto store=c.data.store();
    const auto q=parse(c.text);
    Rows actual;
    const auto profile=store.profile_runtime(q,[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());});
    exact(actual,c.expected);
    need(profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,"actual natural SemiJoin");
    need(profile.patterns.size()==(cls<6?6U:cls==6?5U:4U),"exact profile inventory");
    constexpr std::array<unsigned,4> baseline{128,112,96,80};
    if(cls<6){
        bool all_cover=true,all_legacy=true;
        for(unsigned i=0;i<4;++i){
            const auto& p=profile.patterns[i+2].reduction;
            all_cover=all_cover&&p.opens==0&&p.decoded_bytes==0;
            all_legacy=all_legacy&&p.opens==baseline[i]&&p.decoded_bytes>0;
        }
        need(all_cover||all_legacy,"exact full or LIMIT profile route, no partial");
    }else if(cls==6){
        for(unsigned i=0;i<3;++i)need(profile.patterns[i+2].reduction.opens==baseline[i],"duplicate exact fallback profile");
    }else{
        need(profile.patterns[2].reduction.opens==128&&profile.patterns[3].reduction.opens==0,"repeated zero-result exact fallback profile");
    }
    const auto hash=fingerprint(c.expected);
    std::cout<<"CLASS "<<cls<<" "<<c.expected.size()<<" "<<hash<<" "<<warmups<<" "<<counts.at(cls)<<" "<<profile.patterns.size()<<" "<<static_cast<unsigned>(profile.actual_strategy)<<"\n";
    for(unsigned i=0;i<profile.patterns.size();++i){
        const auto& p=profile.patterns[i].reduction;
        std::cout<<"P "<<cls<<" "<<i<<" "<<p.opens<<" "<<p.decoded_bytes<<"\n";
    }
    for(unsigned i=0;i<warmups;++i){
        Rows rows;store.select(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});exact(rows,c.expected);
    }
    need(counts.at(cls)%block_size==0&&counts.at(cls)<=8192,"fixed block sample count");
    // Keep the complete chronological class in fixed preallocated storage.
    // No stdout or receipt sorting/flush can interleave the timed calls.
    std::array<std::uint64_t,8192> times{};
    for(unsigned i=0;i<counts.at(cls);++i){
        Rows rows;
        const auto start=std::chrono::steady_clock::now();
        store.select(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
        const auto end=std::chrono::steady_clock::now();
        exact(rows,c.expected);
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        need(ns>0&&ns<1000000000LL,"fixed bounded positive nanoseconds");
        times[i]=static_cast<std::uint64_t>(ns);
    }
    for(unsigned base=0;base<counts.at(cls);base+=block_size){
        std::cout<<"B "<<cls<<" "<<base<<" "<<block_size<<" "<<c.expected.size()<<" "<<hash;
        for(unsigned i=0;i<block_size;++i)std::cout<<" "<<times[base+i];
        std::cout<<"\n";
    }
}
int main(){
    if(!prework_barrier())return 2;
    try{
        std::cout<<"PCM TIMING V1\n";
        const auto start=std::chrono::steady_clock::now();
        for(unsigned cls=0;cls<counts.size();++cls)run_class(cls);
        const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
        need(wall>0,"positive complete wall");
        std::cout<<"DONE 8 "<<total_samples<<" "<<wall<<"\n";return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
