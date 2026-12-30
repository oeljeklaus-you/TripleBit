// Exact four-class genuine public resident Explain benchmark source only.
// The first action is the existing G+EOF protection handshake; no execution authorized.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>
#if defined(TRIPLEBIT_TEST_SEPE) || defined(TRIPLEBIT_EXPERIMENTAL_SEPE) || defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error Helper must be byte-identical public nohook and macro-free; only core build flags differ.
#endif
namespace {
using triplebit::Store;
using triplebit::QueryPlan;
using Rows=std::vector<std::vector<std::string>>;
using Triple=std::array<std::string,3>;
void need(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
bool gate() noexcept {
    constexpr char marker[]="B1_WORKLOAD_READY_V1\n";ssize_t n;unsigned char g=0,e=0;
    do{n=::write(STDOUT_FILENO,marker,sizeof(marker)-1);}while(n<0&&errno==EINTR);
    if(n!=static_cast<ssize_t>(sizeof(marker)-1))return false;
    do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);if(n!=1||g!='G')return false;
    do{n=::read(STDIN_FILENO,&e,1);}while(n<0&&errno==EINTR);return n==0;
}
constexpr unsigned classes=4,warm=16,samples=32768,frame=256;
constexpr std::int64_t max_ns=180000000000LL;
constexpr std::array<std::string_view,classes> names{"chain32","dense32","wide33","no-stats32"};
std::string iri(const std::string&t){return "<urn:sepe-resident:"+t+">";}
std::string v(unsigned i){return "v"+std::to_string(i);}
std::uint64_t hash(std::string_view s,std::uint64_t h=14695981039346656037ULL){for(unsigned char c:s){h^=c;h*=1099511628211ULL;}return h;}
std::uint64_t bag_hash(const Rows& rows){auto h=std::uint64_t{14695981039346656037ULL};for(const auto&r:rows){for(const auto&t:r){h=hash(t,h);h=hash(std::string_view("\0",1),h);}h=hash(std::string_view("\xff",1),h);}return h;}
struct Fixture {
    unsigned count;bool analyzed,star;
    std::set<Triple> data;std::set<std::string> columns;
    std::vector<Triple> patterns;
    std::string nt,sql;Rows expected;
    explicit Fixture(unsigned cls):count(cls==2?33:32),analyzed(cls!=3),star(cls==1){
        need(cls<classes,"fixed class");
        for(unsigned i=0;i<count;++i){
            auto s=star?std::string("root"):v(i),o=star?v(i):v(i+1),p="p"+std::to_string(i);
            patterns.push_back({s,p,o});columns.insert(s);columns.insert(o);data.insert({iri(s),iri(p),iri(o)});
        }
        for(const auto&t:data)nt+=t[0]+" "+t[1]+" "+t[2]+" .\n";
        sql="SELECT ";for(const auto&x:columns)sql+="?"+x+" ";
        sql+="WHERE { ";for(const auto&p:patterns)sql+="?"+p[0]+" "+iri(p[1])+" ?"+p[2]+" . ";sql+="}";
        // Every unique predicate has exactly one triple, same symbol corresponds to same IRI.
        // This is a separate exact lexical oracle, not based on graph or planner output.
        std::vector<std::string> row;for(const auto&x:columns)row.push_back(iri(x));expected.push_back(std::move(row));
        need(data.size()==count&&expected.front().size()==count+1,"fixed exact RDF and lexical projection");
    }
};
using Strategy=QueryPlan::Strategy;
struct ExpectedPlan {
    unsigned cls,predicates;bool stats,pair,merge;Strategy strategy;
    explicit ExpectedPlan(unsigned i):cls(i),predicates(i==2?33:32),stats(i!=3),pair(i<2),merge(i==1),strategy(i==1?Strategy::MergeJoin:Strategy::SemiJoin){}
    // All fields individually checked outside the public API clock. No plan string
    // allocation for per-call validation; plans from actual all5 focused receipts.
    void check(const QueryPlan& p)const{
        need(p.strategy==strategy&&p.workers==1&&p.patterns.size()==predicates&&p.operators.empty(),"exact complete public strategy and pattern count");
        need(bool(p.first_pattern)==!merge&&(!p.first_pattern||*p.first_pattern==0),"exact public first pattern");
        need(bool(p.estimated_join)==pair&&(!p.estimated_join||(p.estimated_join->first==0&&p.estimated_join->second==1&&p.estimated_join->rows==1)),"exact public estimated pair");
        for(const auto&x:p.patterns){
            need(x.estimated_rows==1&&x.so_chunks==1&&x.os_chunks==0&&bool(x.subjects)==stats&&bool(x.objects)==stats,"exact public pattern stats and chunks");
            if(stats)need(x.subjects->distinct==1&&x.subjects->peak==1&&x.objects->distinct==1&&x.objects->peak==1,"exact actual analyzed endpoint metadata");
        }
    }
    std::string canonical(const QueryPlan&p)const{
        check(p);std::ostringstream s;s<<unsigned(p.strategy)<<','<<p.workers<<',';
        if(p.first_pattern)s<<*p.first_pattern;else s<<'-';s<<',';
        if(p.estimated_join)s<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else s<<'-';
        for(const auto&x:p.patterns){s<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';
            if(x.subjects)s<<x.subjects->distinct<<':'<<x.subjects->peak;else s<<'-';s<<',';
            if(x.objects)s<<x.objects->distinct<<':'<<x.objects->peak;else s<<'-';
        }
        for(const auto&op:p.operators)s<<'|'<<op;
        return s.str();
    }
};
void check_bag(const Store& s,const triplebit::Query& q,const Fixture& f,const ExpectedPlan& plan){
    Rows got;auto emit=[&](const Store::Row&r){need(got.empty()&&r.size()==f.expected.front().size(),"exact bounded callback");got.emplace_back(r.begin(),r.end());};
    const auto profile=s.profile_runtime(q,emit,1);
    plan.check(profile.plan);need(profile.actual_strategy==plan.strategy&&profile.workers==1&&profile.output_rows==1&&got==f.expected,"exact actual profiled result");
    got.clear();s.select(q,emit);need(got==f.expected,"exact natural SELECT lexical bag");
}
void cancel_check(const Store& s,const triplebit::Query& q){
    std::stop_source stop;stop.request_stop();unsigned n=0;bool cancelled=false;
    try{s.select_parallel(q,[&](const Store::Row&){++n;},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    need(cancelled&&n==0,"actual pre-cancel before any output");
}
void run(unsigned cls){
    const Fixture f(cls);const ExpectedPlan want(cls);
    std::istringstream input(f.nt),query_text(f.sql);
    const auto store=f.analyzed?Store::build_analyzed(input,f.count):Store::build(input);
    need(store.size()==f.count,"exact immutable RDF cardinality");
    const auto q=triplebit::parse_query(query_text);
    // Actual public Explain plus actual natural profiled and ordinary query before clock.
    const auto plan=want.canonical(store.explain(q,1));
    check_bag(store,q,f,want);cancel_check(store,q);
    std::cout<<"CLASS "<<cls<<' '<<names.at(cls)<<' '<<samples<<' '<<warm<<' '<<f.count<<' '<<unsigned(f.analyzed)<<' '<<f.expected.front().size()<<' '<<hash(f.nt)<<' '<<hash(f.sql)<<' '<<bag_hash(f.expected)<<'\n';
    std::cout<<"PLAN "<<cls<<' '<<plan<<'\n';
    std::cout<<"BAG "<<cls<<" ROW";for(const auto&t:f.expected.front())std::cout<<' '<<t;
    std::cout<<'\n'<<std::flush;
    std::vector<std::uint64_t> ns(samples);
    std::chrono::steady_clock::time_point class_begin;
    for(unsigned i=0;i<warm+samples;++i){
        if(i==warm)class_begin=std::chrono::steady_clock::now();
        const auto begin=std::chrono::steady_clock::now();
        const auto returned=store.explain(q,1);
        const auto end=std::chrono::steady_clock::now();
        // Complete exact public plan validation outside API interval, inside class wall.
        want.check(returned);
        if(i>=warm){
            const auto dt=std::chrono::duration_cast<std::chrono::nanoseconds>(end-begin).count();
            need(dt>0&&dt<max_ns,"bounded positive API duration");ns[i-warm]=static_cast<std::uint64_t>(dt);
        }
        // plan allocation teardown also outside API interval, inside class wall.
    }
    const auto class_end=std::chrono::steady_clock::now();
    const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(class_end-class_begin).count();
    std::uint64_t sum=0;
    for(auto dt:ns){need(dt>0&&dt<static_cast<std::uint64_t>(max_ns)&&sum<=UINT64_MAX-dt,"exact bounded sum");sum+=dt;}
    need(wall>0&&wall<max_ns&&static_cast<std::uint64_t>(wall)>=sum,"direct class wall encompasses all API intervals and checking");
    // Postclock source-authentic natural query and same immutable plan. No profile in either clock.
    check_bag(store,q,f,want);cancel_check(store,q);
    const auto post=want.canonical(store.explain(q,1));need(post==plan,"identical verified postclock public plan");
    // Whole-class buffer flush only after actual measured clock ends.
    std::cout<<"WALL "<<cls<<' '<<wall<<' '<<sum<<'\n';
    for(unsigned offset=0;offset<samples;offset+=frame){
        std::array<char,frame*6> bytes{};std::size_t len=0;
        for(unsigned j=0;j<frame;++j){auto x=ns[offset+j];do{const auto b=static_cast<unsigned char>(x&127);x>>=7;need(len<bytes.size(),"bounded canonical ULEB128 frame");bytes[len++]=static_cast<char>(b|(x?128:0));}while(x);}
        std::cout<<"TIMES "<<cls<<' '<<offset<<' '<<frame<<' '<<len<<'\n';
        std::cout.write(bytes.data(),static_cast<std::streamsize>(len));std::cout<<'\n';
    }
    std::cout<<"POST "<<cls<<' '<<post<<'\n'<<std::flush;
    need(bool(std::cout),"complete exact bounded class output");
}
}
int main(){
    if(!gate())return 2;
    try{
        std::cout<<"SCOPE SEPE-GENUINE-RESIDENT-EXPLAIN-U64-ULEB128-V1\n";
        for(unsigned cls=0;cls<classes;++cls)run(cls);
        std::cout<<"DONE 4 131072\n"<<std::flush;
        return std::cout?0:2;
    }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
}
