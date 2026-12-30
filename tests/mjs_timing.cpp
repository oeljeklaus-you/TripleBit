// Compile-only synthetic MJS timing helper. Execution requires independent protected CI.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <map>
#include <random>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

using Store=triplebit::Store;
using Query=triplebit::Query;
using Rows=std::vector<std::vector<std::string>>;
using RowsByKey=std::map<unsigned,std::vector<std::string>>;
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string key(unsigned n){std::ostringstream o;o<<"<urn:k"<<std::setw(8)<<std::setfill('0')<<n<<'>';return o.str();}
std::string value(char c,unsigned n){std::ostringstream o;o<<"<urn:"<<c<<std::setw(8)<<std::setfill('0')<<n<<'>';return o.str();}
Query parse(const std::string& q){std::istringstream i(q);return triplebit::parse_query(i);}
struct Fixture {
    RowsByKey p,q;
    unsigned max_key=0;
    bool incoming=false;
    void add(unsigned k,unsigned p_count,unsigned q_count){
        max_key=std::max(max_key,k);
        for(unsigned v=0;v<p_count;++v)p[k].push_back(value('p',v));
        for(unsigned v=0;v<q_count;++v)q[k].push_back(value('q',v));
    }
    std::size_t row_count()const{std::size_t n=0;for(const auto& [k,v]:p){(void)k;n+=v.size();}for(const auto& [k,v]:q){(void)k;n+=v.size();}return n;}
    Store build()const{
        std::ostringstream s;
        // Preserve dictionary insertion order independent of physical direction.
        // This unrelated predicate is never scanned by the tested BGP.
        for(unsigned i=1;i<=max_key;++i)s<<"<urn:seed> <urn:order> "<<key(i)<<" .\n";
        const auto emit=[&](const RowsByKey& rows,const char* pred){
            for(const auto& [k,vals]:rows)for(const auto& v:vals){
                if(incoming)s<<v<<' '<<pred<<' '<<key(k)<<" .\n";
                else s<<key(k)<<' '<<pred<<' '<<v<<" .\n";
            }
        };
        emit(p,"<urn:p>");emit(q,"<urn:q>");
        std::istringstream i(s.str());return Store::build(i);
    }
    std::string bgp()const {
        return incoming?"?a <urn:p> ?k . ?b <urn:q> ?k":"?k <urn:p> ?a . ?k <urn:q> ?b";
    }
    Rows keys(std::size_t offset=0,std::size_t limit=0,bool distinct=false)const{
        Rows out;
        for(const auto& [k,vals]:p){
            const auto it=q.find(k);if(it==q.end())continue;
            const auto n=distinct?1:vals.size()*it->second.size();
            for(std::size_t j=0;j<n;++j){
                if(offset){--offset;continue;}
                out.push_back({key(k)});
                if(limit&&out.size()==limit)return out;
            }
        }
        return out;
    }
    Rows full_bag()const{
        Rows out;
        for(const auto& [k,v]:p){auto it=q.find(k);if(it==q.end())continue;for(auto& a:v)for(auto& b:it->second)out.push_back({key(k),a,b});}
        std::sort(out.begin(),out.end());return out;
    }
};
Fixture gap_case(bool incoming){
    Fixture f;f.incoming=incoming;
    // Equal cardinality, disjoint alternating 512-key runs with small exact
    // intersection. Both normal and explicit MergeJoin should select the
    // same orientation. Last shared key forces full cursor consumption.
    for(unsigned k=1;k<=8192;++k){
        const bool left=((k-1)/512)%2==0;
        const bool common=k%512==0;
        f.add(k,left||common?1:0,!left||common?1:0);
    }
    return f;
}
#include <chrono>
#include <cstdint>
#include <cerrno>
#include <unistd.h>
#include <iomanip>
#include <limits>
#if defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS) || defined(TRIPLEBIT_MERGE_SKIP_WORK_COUNTERS)
#error Timing build must not contain diagnostic work hooks
#endif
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


constexpr unsigned warmups=32;
constexpr std::array<unsigned,8> sample_counts{8192,8192,2048,2048,2048,2048,2048,2048};
constexpr unsigned total_samples=28672;
static_assert(2*8192+6*2048==total_samples);
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    for(const auto& row:rows){
        require(row.size()==1,"one projected key");
        for(unsigned char c:row.front()){h^=c;h*=1099511628211ULL;}
        h^=0;h*=1099511628211ULL;
    }
    return h;
}
Fixture make_case(unsigned cls){
    if(cls<2)return gap_case(cls==1);
    Fixture f;f.incoming=cls==3;
    if(cls==2||cls==3||cls==6){
        for(unsigned k=1;k<=2048;++k)f.add(k,1,1);
    }else if(cls==4||cls==5){
        const unsigned gap=cls==4?33:41;
        for(unsigned k=1;k<=gap*256;++k){
            const bool left=((k-1)/gap)%2==0;
            const bool common=k%gap==0;
            f.add(k,left||common?1:0,!left||common?1:0);
        }
    }else{
        require(cls==7,"exact fixture class");
        f.add(1,1023,0);f.add(2,1025,2);f.add(3,2050,2051);
    }
    return f;
}
void run_class(unsigned cls){
    const auto f=make_case(cls);
    const auto store=f.build();
    const std::string bgp=cls==6
        ?"?k <urn:p> "+value('p',0)+" . ?k <urn:q> "+value('q',0)
        :f.bgp();
    const auto q=parse("SELECT ?k { "+bgp+" }"+(cls==7?" LIMIT 2069":""));
    const bool ordered=cls!=6;
    auto expected=f.keys(0,cls==7?2069:0);
    if(!ordered)std::sort(expected.begin(),expected.end());
    const std::array<unsigned,8> expected_counts{16,16,2048,2048,256,256,2048,2069};
    require(expected.size()==expected_counts.at(cls),"exact independent expected cardinality");
    Rows actual;
    auto emit=[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());};
    auto check=[&](){if(!ordered)std::sort(actual.begin(),actual.end());require(actual==expected,"exact complete projection");};
    const auto p=store.profile_runtime(q,emit);check();
    require(p.patterns.size()==2,"exact two-pattern profile");
    if(cls!=6)require(p.actual_strategy==triplebit::QueryPlan::Strategy::MergeJoin,"natural MergeJoin qualification");
    if(cls==7)require(p.merge_streamed_groups>0,"natural streamed duplicate group");
    const auto hash=fingerprint(expected);
    std::cout<<"CLASS "<<cls<<" "<<expected.size()<<" "<<hash<<" "<<warmups<<" "<<sample_counts.at(cls)
             <<" "<<static_cast<unsigned>(p.actual_strategy)<<" "<<p.merge_streamed_groups<<" "<<f.row_count()<<"\n";
    for(unsigned i=0;i<2;++i){
        const auto& stat=p.patterns[i].merge;
        std::cout<<"P "<<cls<<" "<<i<<" "<<stat.rows<<" "<<stat.decoded_bytes<<"\n";
    }
    for(unsigned i=0;i<warmups;++i){
        actual.clear();store.select(q,emit);check();
    }
    // No cross-class setup in timed section. Keep materialization in timed
    // select; do not recycle the vector's capacity across measured calls.
    constexpr unsigned per_block=64;
    require(sample_counts.at(cls)%per_block==0&&sample_counts.at(cls)<=8192,"exact receipt block size");
    // Preallocate the entire chronological class; emit no sample receipt
    // between calls, preserving fixed counts and exact clock boundaries.
    std::array<std::uint64_t,8192> timings{};
    for(unsigned i=0;i<sample_counts.at(cls);++i){
        Rows fresh;actual.swap(fresh);
        const auto start=std::chrono::steady_clock::now();
        store.select(q,emit);
        const auto end=std::chrono::steady_clock::now();
        check();
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        require(ns>0&&ns<1000000000LL,"fixed nine-digit duration bound");
        timings[i]=static_cast<std::uint64_t>(ns);
    }
    for(unsigned base=0;base<sample_counts.at(cls);base+=per_block){
        std::cout<<"B "<<cls<<" "<<base<<" "<<per_block<<" "<<expected.size()<<" "<<hash;
        for(unsigned i=0;i<per_block;++i)std::cout<<" "<<timings[base+i];
        std::cout<<"\n";
    }
}
int main(){
    if(!prework_barrier())return 2;
    try{
        std::cout<<"MJS TIMING V1\n";
        const auto start=std::chrono::steady_clock::now();
        for(unsigned cls=0;cls<sample_counts.size();++cls)run_class(cls);
        const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
        require(wall>0,"positive complete wall");
        std::cout<<"DONE 8 "<<total_samples<<" "<<wall<<"\n";
        return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
