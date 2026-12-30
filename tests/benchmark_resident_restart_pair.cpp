// Paired resident Cursor benchmark: no profile hooks, no allocation in timed query.
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <unistd.h>
#include <string_view>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <limits>
#include <numeric>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#if defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS) || defined(TRIPLEBIT_PRIVATE_RESIDENT_RESTART_KEY)
#error Benchmark helper must not contain diagnostic hooks or product feature flags
#endif
namespace {
bool prework_barrier() noexcept {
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
using triplebit::Id;
using triplebit::detail::Graph;
using triplebit::detail::Triple;
using Clock=std::chrono::steady_clock;
struct Raw { std::string s,p,o; };
struct Probe {Triple pattern;std::vector<Triple> expected;};
struct Series {std::string name;std::vector<Probe> probes;};
void require(bool b,const char* why) {if(!b)throw std::runtime_error(why);}
std::string term(const std::string& ns,const std::string& part,unsigned i=0) {
    return "<urn:rrk-pair:"+ns+":"+part+":"+std::to_string(i)+">";
}
std::uint64_t ns_between(Clock::time_point a,Clock::time_point b) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
}
void execute(Graph::Cursor& cursor,const Graph& graph,const Probe& probe,std::vector<Triple>& actual) {
    // Default null QueryProfile::Scan and DegreeCache. Materialize all rows.
    cursor.reset(graph,probe.pattern,false);Triple row{};
    while(cursor.next(row))actual.push_back(row);
}
void check_exact(std::vector<Triple>& actual,const Probe& probe) {
    std::sort(actual.begin(),actual.end());
    require(actual==probe.expected,"exact sorted bag mismatch");
}
std::uint64_t fingerprint(const Graph& graph,const Series& series) {
    std::uint64_t h=14695981039346656037ULL;
    const auto byte=[&](unsigned char b){h^=b;h*=1099511628211ULL;};
    // Lexical canonical bag per probe, with a separate delimiter even for empty bags.
    for(const auto& probe:series.probes){
        std::vector<std::array<std::string_view,3>> lexical;
        lexical.reserve(probe.expected.size());
        for(const auto& t:probe.expected)lexical.push_back({graph.term(t[0]),graph.term(t[1]),graph.term(t[2])});
        std::sort(lexical.begin(),lexical.end());
        for(const auto& t:lexical)for(const auto& term:t){for(unsigned char c:term)byte(c);byte(0);}
        byte(255);
    }
    return h;
}
constexpr std::size_t sampled_per_class=4096;
struct LongSpec {std::string_view name;std::size_t stride;};
constexpr std::array<LongSpec,20> long_plan{{
    {"SO_near_hit",103},
    {"SO_near_miss",125},
    {"SO_far_hit",101},
    {"SO_far_miss",123},
    {"SO_high_fanout",41},
    {"SO_same_key_no_anchor",3},
    {"SO_tiny_small_bucket",217},
    {"SO_short",171},
    {"SO_both_bound",119},
    {"SO_full_scan",3},
    {"OS_near_hit",101},
    {"OS_near_miss",125},
    {"OS_far_hit",103},
    {"OS_far_miss",125},
    {"OS_high_fanout",41},
    {"OS_same_key_no_anchor",3},
    {"OS_tiny_small_bucket",221},
    {"OS_short",175},
    {"OS_both_bound",117},
    {"OS_full_scan",3},
 }};
std::size_t sample_total=0,call_total=0,class_index=0;
void run(const Graph& graph,const Series& series) {
    require(!series.probes.empty(),"empty series");
    Graph::Cursor cursor;
    std::size_t maximum=0,cycle_rows=0;
    for(const auto& probe:series.probes){maximum=std::max(maximum,probe.expected.size());cycle_rows+=probe.expected.size();}
    std::vector<Triple> actual;actual.reserve(maximum);
    const auto n=series.probes.size();
    // Fixed odd stride from minimum duration of all four prior guarded arms,
    // target >=130ms at that observed rate. No runtime adaptation or policy-based tuning.
    require(class_index<long_plan.size()&&series.name==long_plan[class_index].name,"fixed class order");
    const auto stride=long_plan[class_index++].stride;
    const std::size_t samples=sampled_per_class,calls=samples*stride;
    // Probe counts are powers of two; odd strides visit all probe indices uniformly.
    require(stride%2==1&&std::gcd(stride,n)==1&&samples%n==0&&calls<=2000000,"fixed bounded round-robin samples");
    const auto capacity=actual.capacity();
    for(unsigned warm=0;warm<4;++warm)for(const auto& probe:series.probes){
        actual.clear();execute(cursor,graph,probe,actual);check_exact(actual,probe);
        require(actual.capacity()==capacity,"warmup capacity changed");
    }
    const auto hash=fingerprint(graph,series);
    std::vector<std::uint64_t> times;times.reserve(samples);
    std::uint64_t all_ns=0;
    for(std::size_t i=0;i<calls;++i){
        const auto& probe=series.probes[i%n];
        actual.clear();const auto begin=Clock::now();
        execute(cursor,graph,probe,actual);
        const auto end=Clock::now();
        // Check EVERY exact bag, including unsampled calls, outside measured clock.
        check_exact(actual,probe);
        require(actual.capacity()==capacity,"measured result capacity changed");
        const auto ns=ns_between(begin,end);
        require(ns>0&&ns<10000000000ULL,"sample bound");
        require(all_ns<180000000000ULL-ns,"bounded total all-call ns");
        all_ns+=ns;
        if(i%stride==0)times.push_back(ns); // deterministic uniform round-robin across every probe
    }
    require(times.size()==samples,"exact deterministic raw sample count");
    // Raw per-query sampled latency; all-call time and exact call count separately.
    std::cout<<"CLASS "<<series.name<<" "<<n<<" "<<cycle_rows<<" "<<hash<<" "<<4*n
             <<" "<<calls<<" "<<samples<<" "<<stride<<" "<<all_ns<<"\nNS";
    for(auto ns:times)std::cout<<" "<<ns;
    std::cout<<"\n";
    sample_total+=samples;call_total+=calls;

}
void fixture(bool os) {
    const std::string ns=os?"OS":"SO";
    const auto key=[&](unsigned i){return term(ns,"key",i);};
    const auto val=[&](const std::string& part,unsigned i){return term(ns,part,i);};
    const auto pred=[&](const std::string& part){return term(ns,"pred-"+part);};
    std::ostringstream rdf;std::vector<Raw> raw;
    const auto add=[&](std::string k,std::string p,std::string v){
        if(os)std::swap(k,v);
        rdf<<k<<" "<<p<<" "<<v<<" .\n"; raw.push_back({std::move(k),std::move(p),std::move(v)});
    };
    // Seed paired IDs close together for low-width deltas, including absent odd keys.
    for(unsigned i=0;i<4096;++i)add(key(i),pred("seed"),val("near",i));
    for(unsigned i=0;i<4096;i+=2)add(key(i),pred("near"),val("near",i));
    // Separate far vocabulary ensures a wider zigzag delta; IDs already interned first.
    for(unsigned i=0;i<32768;++i)add(key(0),pred("pad"),val("far-pad",i));
    for(unsigned i=0;i<4096;i+=2)add(key(i),pred("far"),val("far-pad",i+16384));
    // High fanout, shared key spanning chunks, and small bucket controls.
    for(unsigned i=0;i<128;i+=2)for(unsigned j=0;j<96;++j)add(key(i),pred("fanout"),val("far-pad",i*96+j));
    for(unsigned j=0;j<1300;++j)add(key(2000),pred("same"),val("far-pad",j));
    for(unsigned i=0;i<7;++i)add(key(i*2),pred("tiny"),val("near",i*2));
    for(unsigned i=0;i<17;++i)add(key(i*2),pred("short"),val("near",i*2));
    // RDF duplicate semantic witness.
    add(key(0),pred("near"),val("near",0));
    std::istringstream input(rdf.str());const auto graph=Graph::build(input);
    std::set<Triple> unique;
    for(const auto& r:raw){
        Triple t{graph.lookup(r.s),graph.lookup(r.p),graph.lookup(r.o)};
        require(t[0]&&t[1]&&t[2],"fixture ID missing");unique.insert(t);
    }
    require(graph.size()==unique.size()&&!graph.on_disk(),"fixture resident exact count");
    auto query=[&](unsigned k,const std::string& p,std::string v=""){
        Triple t{graph.lookup(key(k)),graph.lookup(pred(p)),v.empty()?0:graph.lookup(v)};
        if(os)std::swap(t[0],t[2]);return t;
    };
    std::vector<Series> classes;
    auto add_series=[&](const std::string& name,const std::vector<Triple>& patterns){
        Series s{ns+"_"+name,{}};
        for(const auto& p:patterns){
            Probe probe{p,{}};
            for(const auto& t:unique)
                if((!p[0]||p[0]==t[0])&&(!p[1]||p[1]==t[1])&&(!p[2]||p[2]==t[2])){
                    probe.expected.push_back(t);
                }
            s.probes.push_back(std::move(probe));
        }
        classes.push_back(std::move(s));
    };
    for(std::string shape:{"near","far"}){
        std::vector<Triple> hits,misses;
        for(unsigned i=0;i<256;++i){const auto k=(i*1543)%2048*2;hits.push_back(query(k,shape));misses.push_back(query(k+1,shape));}
        add_series(shape+"_hit",hits);add_series(shape+"_miss",misses);
    }
    std::vector<Triple> fanout,tiny,short_,both;
    for(unsigned i=0;i<128;++i){
        fanout.push_back(query((i*97)%128,"fanout"));
        tiny.push_back(query((i*11)%14,"tiny"));short_.push_back(query((i*19)%34,"short"));
        const auto k=(i*1543)%2048*2;
        both.push_back(query(k,"near",val("near",k+(i%2))));
    }
    add_series("high_fanout",fanout);add_series("same_key_no_anchor",{query(2000,"same")});
    add_series("tiny_small_bucket",tiny);add_series("short",short_);add_series("both_bound",both);
    add_series("full_scan",{{0,graph.lookup(pred("near")),0}});
    for(const auto& series:classes)run(graph,series);
}
}
int main(){
    if(!prework_barrier())return 125;
    try {
        const auto start=Clock::now();
        std::cout<<"RRK LONG V1\n";
        fixture(false);fixture(true);
        const auto wall=ns_between(start,Clock::now());
        require(class_index==20&&sample_total==81920&&call_total==8273920&&wall>0&&wall<180000000000ULL,"complete bounded receipt");
        std::cout<<"DONE 20 "<<call_total<<" "<<sample_total<<" "<<wall<<"\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
