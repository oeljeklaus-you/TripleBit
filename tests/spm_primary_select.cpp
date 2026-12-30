// Source-only SPM matched resident SELECT helper proposal; not compiled or executed.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>
#include <unistd.h>
#if defined(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE) || defined(TRIPLEBIT_TEST_SINGLE_PEAK_MERGE) || defined(TRIPLEBIT_EXPERIMENTAL_SEPE) || defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error Helper must be nohook and macro-free.
#endif
namespace {
using triplebit::Store;
using triplebit::Query;
using Strategy = triplebit::QueryPlan::Strategy;
using Rows = std::vector<std::vector<std::string>>;
using Degrees = std::map<unsigned, unsigned>;
const std::string p = "<urn:spm:p>", q = "<urn:spm:q>";
void need(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
Query parse(const std::string& text) { std::istringstream in(text); return triplebit::parse_query(in); }
std::string iri(char kind, unsigned i, unsigned j = 0) {
    return "<urn:spm:" + std::string(1, kind) + ":" + std::to_string(i) + ":" + std::to_string(j) + ">";
}
std::string triple(const std::string& s, const std::string& pred, const std::string& o) {
    return s + " " + pred + " " + o + " .\n";
}
Rows bag(Rows rows) { std::sort(rows.begin(), rows.end()); return rows; }
std::string pattern(bool object, const char* free, const std::string& pred) {
    return object ? std::string(free) + " " + pred + " ?h . " : "?h " + pred + " " + free + " . ";
}
struct Fixture {
    std::string data, body;
    Rows expected;
    Fixture(const Degrees& left, const Degrees& right, bool lo, bool ro) {
        body = "{ " + pattern(lo, "?l", p) + pattern(ro, "?r", q) + "}";
        for (const auto& [key, n] : left) {
            for (unsigned i = 0; i < n; ++i) {
                const auto hub = iri('h', key), leaf = iri('l', key, i);
                data += lo ? triple(leaf, p, hub) : triple(hub, p, leaf);
                if (auto at = right.find(key); at != right.end())
                    for (unsigned j = 0; j < at->second; ++j) expected.push_back({leaf, iri('r', key, j)});
            }
        }
        for (const auto& [key, n] : right)
            for (unsigned j = 0; j < n; ++j) {
                const auto hub = iri('h', key), leaf = iri('r', key, j);
                data += ro ? triple(leaf, q, hub) : triple(hub, q, leaf);
            }
        expected = bag(std::move(expected));
    }
    std::string sql() const { return "SELECT ?l ?r WHERE " + body; }
};
Degrees singles(unsigned start, unsigned n) {
    Degrees out;
    for (unsigned i = 0; i < n; ++i) out[start + i] = 1;
    return out;
}
Degrees peak(unsigned start, unsigned n, unsigned heavy) {
    auto out = singles(start + 1, n - heavy);
    out[start] = heavy;
    return out;
}
std::uint64_t digest(const Rows& sorted) {
    std::uint64_t h = 14695981039346656037ULL;
    const auto add = [&](unsigned char c) { h ^= c; h *= 1099511628211ULL; };
    for (const auto& row : sorted) {
        for (const auto& cell : row) {
            for (unsigned char c : cell) add(c);
            add(0);
        }
        add(255);
    }
    return h;
}

std::string full_plan(const triplebit::QueryPlan&p){
    std::ostringstream s;s<<unsigned(p.strategy)<<','<<p.workers<<',';
    if(p.first_pattern)s<<*p.first_pattern;else s<<'-';s<<',';
    if(p.estimated_join)s<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else s<<'-';
    for(const auto& x:p.patterns){s<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';
        if(x.subjects)s<<x.subjects->distinct<<':'<<x.subjects->peak;else s<<'-';s<<',';
        if(x.objects)s<<x.objects->distinct<<':'<<x.objects->peak;else s<<'-';
    }
    for(const auto& op:p.operators)s<<'|'<<op;
    return s.str();
}
std::array<std::size_t,5> stats(const Degrees& d,bool hub_object){
    std::size_t rows=0,peak=0;
    for(const auto& [k,n]:d){rows+=n;peak=std::max(peak,std::size_t(n));}
    return hub_object?std::array<std::size_t,5>{rows,rows,1,d.size(),peak}:std::array<std::size_t,5>{rows,d.size(),peak,rows,1};
}
bool gate() noexcept {
    constexpr char marker[]="B1_WORKLOAD_READY_V1\n";ssize_t n;unsigned char g=0,e=0;
    do{n=::write(STDOUT_FILENO,marker,sizeof(marker)-1);}while(n<0&&errno==EINTR);
    if(n!=static_cast<ssize_t>(sizeof(marker)-1))return false;
    do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);if(n!=1||g!='G')return false;
    do{n=::read(STDIN_FILENO,&e,1);}while(n<0&&errno==EINTR);return n==0;
}

struct Recd{unsigned route,groups,streamed,peak;const char*plan;};
struct Case{const char*name;unsigned samples,rows,triples;std::uint64_t hash;Recd off,on;};
constexpr std::array<Case,7> cases{{
{"hot-00",256,3072,6144,8006758776657721577ULL,Recd{4,0,0,0,"4,1,0,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1"},Recd{6,1,2049,2049,"6,1,-,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1"}},
{"reverse",256,3072,6145,14869164884633238699ULL,Recd{4,0,0,0,"4,1,0,0:1:3072;3072,3,0,1024:2049,3072:1;3073,4,0,3073:1,3073:1"},Recd{6,1,2049,2049,"6,1,-,0:1:3072;3072,3,0,1024:2049,3072:1;3073,4,0,3073:1,3073:1"}},
{"double-hot",1024,0,6144,14695981039346656037ULL,Recd{4,0,0,0,"4,1,0,0:1:1023;3072,3,0,1024:2049,3072:1;3072,3,0,1024:2049,3072:1"},Recd{4,0,0,0,"4,1,0,0:1:1023;3072,3,0,1024:2049,3072:1;3072,3,0,1024:2049,3072:1"}},
{"balanced",256,3072,6144,3221228897411568851ULL,Recd{6,0,0,2,"6,1,-,0:1:3072;3072,0,3,3072:1,3072:1;3072,0,3,3072:1,3072:1"},Recd{6,0,0,2,"6,1,-,0:1:3072;3072,0,3,3072:1,3072:1;3072,0,3,3072:1,3072:1"}},
{"tiny-seed",256,2056,3080,1207013362952359935ULL,Recd{4,0,0,0,"4,1,0,0:1:2056;8,1,0,8:1,8:1;3072,3,0,1024:2049,3072:1"},Recd{4,0,0,0,"4,1,0,0:1:2056;8,1,0,8:1,8:1;3072,3,0,1024:2049,3072:1"}},
{"no-stats",256,3072,6144,8006758776657721577ULL,Recd{6,1,2049,2049,"6,1,-,-;3072,3,0,-,-;3072,3,0,-,-"},Recd{6,1,2049,2049,"6,1,-,-;3072,3,0,-,-;3072,3,0,-,-"}},
{"distinct-control",256,3072,6144,8006758776657721577ULL,Recd{4,0,0,0,"4,1,0,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1"},Recd{4,0,0,0,"4,1,0,0:1:3072;3072,3,0,3072:1,3072:1;3072,3,0,1024:2049,3072:1"}}
}};
Fixture fixture(unsigned i){
    auto d=singles(0,3072),h=peak(0,3072,2049);
    if(i==1)return Fixture(h,singles(0,3073),false,false);
    if(i==2)return Fixture(peak(10000,3072,2049),h,false,false);
    if(i==3)return Fixture(d,d,true,true);
    if(i==4)return Fixture(singles(0,8),h,false,false);
    return Fixture(d,h,false,false);
}
using Tuple=std::array<std::string_view,2>;
struct PairHash{std::size_t operator()(const Tuple& t)const noexcept{
    return std::hash<std::string_view>{}(t[0]) ^ (std::hash<std::string_view>{}(t[1])<<1);
}};
struct BagOracle{
    const Rows& expected;
    std::unordered_map<Tuple,std::size_t,PairHash> ordinal;
    std::vector<unsigned> seen;
    std::vector<std::array<std::string,2>> got;
    unsigned stamp=0;std::size_t used=0;
    explicit BagOracle(const Rows& e):expected(e),seen(e.size()),got(e.size()){
        ordinal.reserve(e.size());
        for(std::size_t j=0;j<e.size();++j){
            need(e[j].size()==2,"exact oracle arity");
            need(ordinal.emplace(Tuple{e[j][0],e[j][1]},j).second,"exact unique lexical pair");
        }
        for(auto&r:got)for(auto&s:r)s.reserve(64);
    }
    void reset(){used=0;need(stamp<UINT32_MAX,"bounded stamp");++stamp;}
    void emit(const Store::Row&r){
        need(r.size()==2&&used<got.size(),"bounded exact callback");
        need(r[0].size()<=64&&r[1].size()<=64,"bounded lexical terms");
        got[used][0].assign(r[0]);got[used][1].assign(r[1]);++used;
    }
    void finish(){
        need(used==expected.size(),"exact callback cardinality");
        for(std::size_t j=0;j<used;++j){
            const Tuple t{got[j][0],got[j][1]};const auto at=ordinal.find(t);
            need(at!=ordinal.end()&&seen[at->second]!=stamp,"exact tuple equality and no duplicate");
            seen[at->second]=stamp;
        }
    }
};
void audit(const Store&s,const Query&q,const Recd&r,BagOracle& oracle){
    need(full_plan(s.explain(q,1))==r.plan,"exact actual canonical plan");
    oracle.reset();const auto prof=s.profile_runtime(q,[&](const Store::Row&row){oracle.emit(row);},1);oracle.finish();
    need(unsigned(prof.actual_strategy)==r.route&&prof.workers==1&&full_plan(prof.plan)==r.plan&&
         prof.output_rows==oracle.expected.size()&&prof.merge_streamed_groups==r.groups&&
         prof.merge_streamed_rows==r.streamed&&prof.merge_peak_buffer_rows==r.peak,"exact natural profile");
    oracle.reset();s.select(q,[&](const Store::Row&row){oracle.emit(row);});oracle.finish();
    std::stop_source stop;stop.request_stop();unsigned n=0;bool cancelled=false;
    try{s.select_parallel(q,[&](const Store::Row&){++n;},1,stop.get_token());}
    catch(const std::runtime_error&e){cancelled=std::string_view(e.what())=="query cancelled";}
    need(cancelled&&n==0,"actual pre-cancel");
}
void run(unsigned i,bool on){
    const auto& c=cases.at(i);const auto& r=on?c.on:c.off;
    const auto f=fixture(i);need(f.expected.size()==c.rows&&digest(f.expected)==c.hash,"independent exact RDF lexical oracle");
    const bool analyzed=i!=5;
    std::istringstream input(f.data);
    const auto s=analyzed?Store::build_analyzed(input,2):Store::build(input);
    need(s.size()==c.triples,"exact immutable graph size");
    const auto q=parse(i==6?"SELECT DISTINCT ?l ?r WHERE "+f.body:f.sql());
    BagOracle oracle(f.expected);audit(s,q,r,oracle);
    auto emit=[&](const Store::Row&row){oracle.emit(row);};
    std::cout<<"CLASS "<<i<<' '<<c.name<<' '<<c.samples<<" 16 "<<c.rows<<' '<<c.triples<<' '<<c.hash<<' '<<unsigned(analyzed)<<'\n';
    std::cout<<"PLAN "<<i<<' '<<r.plan<<'\n'<<std::flush;
    std::vector<std::uint64_t> ns(c.samples);
    std::chrono::steady_clock::time_point wall_begin;
    for(unsigned j=0;j<c.samples+16;++j){
        if(j==16)wall_begin=std::chrono::steady_clock::now();
        oracle.reset();const auto begin=std::chrono::steady_clock::now();
        s.select(q,emit);
        const auto end=std::chrono::steady_clock::now();oracle.finish();
        if(j>=16){const auto dt=std::chrono::duration_cast<std::chrono::nanoseconds>(end-begin).count();
            need(dt>0&&dt<180000000000LL,"positive bounded API duration");ns[j-16]=static_cast<std::uint64_t>(dt);}
    }
    const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-wall_begin).count();
    std::uint64_t sum=0;for(auto dt:ns){need(sum<=UINT64_MAX-dt,"bounded sum");sum+=dt;}
    need(wall>0&&wall<180000000000LL&&static_cast<std::uint64_t>(wall)>=sum,"direct class wall covers measured API");
    audit(s,q,r,oracle);
    std::cout<<"WALL "<<i<<' '<<wall<<' '<<sum<<'\n';
    for(unsigned off=0;off<c.samples;off+=256){
        std::array<char,1536> bytes{};std::size_t len=0;
        for(unsigned j=0;j<256;++j){auto x=ns[off+j];do{const auto b=static_cast<unsigned char>(x&127);x>>=7;
            need(len<bytes.size(),"bounded canonical frame");bytes[len++]=static_cast<char>(b|(x?128:0));}while(x);}
        std::cout<<"TIMES "<<i<<' '<<off<<" 256 "<<len<<'\n';std::cout.write(bytes.data(),static_cast<std::streamsize>(len));std::cout<<'\n';
    }
    std::cout<<"POST "<<i<<' '<<r.plan<<'\n'<<std::flush;need(bool(std::cout),"complete bounded output");
}
}
int main(int argc,char**argv){
    if(!gate())return 2;
    try{need(argc==2,"fixed pinned arm mode");
        const std::string_view mode=argv[1];need(mode=="off"||mode=="on","fixed pinned arm mode");
        std::cout<<"SCOPE SPM-GENUINE-RESIDENT-SELECT-U64-ULEB128-V1 "<<mode<<'\n';
        for(unsigned i=0;i<cases.size();++i)run(i,mode=="on");
        std::cout<<"DONE 7 2560\n"<<std::flush;return std::cout?0:2;
    }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
}
