// Fixed synthetic, natural serial SELECT only. No files, threads, fake stats or
// PROFILE inside measured calls. Compile this helper with uniform trace flag.
#include <triplebit.hpp>
#include "query/select_trace.hpp"
#include <algorithm>
#include <cerrno>
#include <unistd.h>
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <map>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using triplebit::Store;
using Clock = std::chrono::steady_clock;
using Key = std::array<unsigned,2>;
using Edge = std::array<unsigned,3>;
constexpr unsigned nil=~0u;
// Exact same first-work gate already used by the qualified TPS helper.
bool prework_barrier() noexcept {
    constexpr std::string_view ready="B1_WORKLOAD_READY_V1\n";
    unsigned char g=0,x=0;ssize_t n;
    do{n=::read(STDIN_FILENO,&g,0);}while(n<0&&errno==EINTR);if(n!=0)return false;
    do{n=::write(STDOUT_FILENO,ready.data(),ready.size());}while(n<0&&errno==EINTR);
    if(n!=static_cast<ssize_t>(ready.size()))return false;
    do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);if(n!=1||g!='G')return false;
    do{n=::read(STDIN_FILENO,&x,1);}while(n<0&&errno==EINTR);return n==0;
}
void require(bool b) { if(!b) throw std::runtime_error("diagnostic exact check failed"); }
std::uint64_t ns(Clock::time_point a,Clock::time_point b) {
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count());
}
std::string node(unsigned n) { return "<urn:v:"+std::to_string(n)+">"; }
std::string pred(unsigned p) { return "<urn:p:"+std::to_string(p)+">"; }
unsigned id(std::string_view v) {
    require(v.starts_with("<urn:v:")&&v.ends_with(">"));
    v.remove_prefix(7);v.remove_suffix(1);
    unsigned n=0;
    const auto result=std::from_chars(v.data(),v.data()+v.size(),n);
    require(result.ec==std::errc{}&&result.ptr==v.data()+v.size()&&n!=nil);
    return n;
}
std::vector<Edge> edges() {
    std::vector<Edge> e;
    for(unsigned i=0;i<32;++i){
        e.push_back({i,i,i+1}); e.push_back({100,32+i,101+i});
    }
    require(e.size()==64); return e;
}
struct Case { std::string label,query; unsigned columns, samples; std::map<Key,unsigned> expected; };
std::vector<Case> cases() {
    std::vector<Case> out;
    for(unsigned n:{16u,32u})for(bool star:{false,true}){
        Case c{(star?"star":"chain")+std::to_string(n),"SELECT ?v0 WHERE {",1,64,{}};
        for(unsigned i=0;i<n;++i){
            std::string x=star?"?v0":"?v"+std::to_string(i);
            std::string o="?v"+std::to_string(i+1);
            c.query+=" "+x+" "+pred(i+(star?32:0))+" "+o+" .";
        }
        c.query+=" }";c.expected[{star?100u:0u,nil}]=1;out.push_back(std::move(c));
    }
    return out;
}
struct Check {
    std::vector<Key> keys;
    std::vector<unsigned> want,seen;
    unsigned columns;
    explicit Check(const Case& c):columns(c.columns) {
        for(auto const& [k,v]:c.expected){keys.push_back(k);want.push_back(v);}
        seen.resize(keys.size());
    }
    void reset(){std::fill(seen.begin(),seen.end(),0);}
    void row(const Store::Row& r) {
        require(r.size()==columns);
        Key k={id(r[0]),columns==2?id(r[1]):nil};
        const auto it=std::lower_bound(keys.begin(),keys.end(),k);
        require(it!=keys.end()&&*it==k);
        const auto idx=static_cast<std::size_t>(it-keys.begin());
        require(++seen[idx]<=want[idx]);
    }
    void finish(){require(seen==want);}
    unsigned rows()const{return std::accumulate(want.begin(),want.end(),0u);}
};
void run(const Store& db,const Case& c,bool analyzed) {
    // Parse in its own interval; input stream construction reported separately.
    const auto t0=Clock::now(); std::istringstream input(c.query);
    const auto t1=Clock::now(); const auto query=triplebit::parse_query(input);
    const auto t2=Clock::now();
    Check check(c);
    const std::function<void(const Store::Row&)> emit=[&](const auto& row){check.row(row);};
    check.reset();db.select(query,emit);check.finish();
    // Explicit PROFILE and Explain remain untimed independent route/work.
    check.reset();const auto profile=db.profile(query,emit);check.finish();
    const auto plan=db.explain(query);
    require(profile.output_rows==check.rows());
    const bool star=c.label.starts_with("star");
    const unsigned count=c.label.ends_with("16")?16u:32u;
    const auto expected_strategy=star?triplebit::QueryPlan::Strategy::MergeJoin:triplebit::QueryPlan::Strategy::SemiJoin;
    auto check_plan=[&](const triplebit::QueryPlan& p) {
        require(p.strategy==expected_strategy&&p.workers==1&&p.patterns.size()==count);
        require(p.first_pattern==(star?std::optional<std::size_t>{}:std::optional<std::size_t>{0}));
        require(p.estimated_join.has_value()==analyzed);
        if(analyzed)require(p.estimated_join->first==0&&p.estimated_join->second==1&&p.estimated_join->rows==1);
        for(const auto& item:p.patterns){
            require(item.estimated_rows==1&&item.so_chunks==1&&item.os_chunks==0);
            require(item.subjects.has_value()==analyzed&&item.objects.has_value()==analyzed);
            if(analyzed)require(item.subjects->distinct==1&&item.subjects->peak==1&&item.objects->distinct==1&&item.objects->peak==1);
        }
    };
    check_plan(plan);check_plan(profile.plan);
    require(plan.operators==profile.plan.operators&&profile.actual_strategy==expected_strategy&&profile.workers==1);
    // Fixed receipt storage for both modes. Do not write stdout between timed
    // calls, including the parse samples; avoid trace-mode output pacing tax.
    constexpr std::size_t max_samples=64, stages=15;
    struct ParseSample { std::uint64_t setup,parse,api,whole; };
    struct CallSample {
        std::uint64_t wall=0, elapsed=0, switches=0, callbacks=0;
        std::array<std::uint64_t,stages> ns{},entries{};
    };
    std::array<ParseSample,max_samples> parse_samples{};
    std::array<std::array<CallSample,4>,max_samples> call_samples{};
    require(c.samples<=max_samples);
    // Separate parse and parse+public execution samples; no trace active.
    for(unsigned sample=0;sample<c.samples;++sample){
        check.reset();
        const auto p0=Clock::now();std::istringstream fresh(c.query);
        const auto p1=Clock::now();const auto parsed=triplebit::parse_query(fresh);
        const auto p2=Clock::now();db.select(parsed,emit);
        const auto p3=Clock::now();check.finish();
        parse_samples[sample]={ns(p0,p1),ns(p1,p2),ns(p2,p3),ns(p0,p3)};
    }
    // Same query and callback both arms; one observation per fixed sample pair.
    // ABBA at call level; perturbation is descriptive (no speed claim).
    for(unsigned sample=0;sample<c.samples;++sample){
        for(unsigned arm=0;arm<4;++arm){
            [[maybe_unused]] const bool trace=arm==1||arm==2;
            auto& out=call_samples[sample][arm];
            check.reset();
#if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
            triplebit::detail::select_trace::Record record;
            static_assert(stages==static_cast<std::size_t>(triplebit::detail::select_trace::Stage::Count));
#endif
            const auto start=Clock::now();
#if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
            if(trace){triplebit::detail::select_trace::Session session(record);db.select(query,emit);session.finish();}
            else db.select(query,emit);
#else
            db.select(query,emit);
#endif
            const auto stop=Clock::now();check.finish();
            out.wall=ns(start,stop);
#if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
            if(trace){
                require(record.elapsed<=out.wall);
                require(std::accumulate(record.ns.begin(),record.ns.end(),std::uint64_t{})==record.elapsed);
                require(record.callbacks==check.rows());
                out.elapsed=record.elapsed;out.switches=record.switches;out.callbacks=record.callbacks;
                out.ns=record.ns;out.entries=record.entries;
            }
#endif
        }
    }
    // All timings completed for this class. Serialize the fixed receipt now.
    std::cout<<"CASE "<<c.label<<" "<<check.rows()<<" "<<c.samples<<" "<<ns(t0,t1)<<" "<<ns(t1,t2)
             <<" "<<static_cast<unsigned>(plan.strategy)<<" "<<static_cast<unsigned>(profile.actual_strategy)<<"\n";
    std::cout<<"PLAN "<<plan.workers<<" "<<(plan.first_pattern?std::to_string(*plan.first_pattern):"-")
             <<" "<<(plan.estimated_join?std::to_string(plan.estimated_join->first):"-")
             <<" "<<(plan.estimated_join?std::to_string(plan.estimated_join->second):"-")
             <<" "<<(plan.estimated_join?std::to_string(plan.estimated_join->rows):"-")<<"\n";
    for(std::size_t i=0;i<plan.patterns.size();++i){
        const auto& p=plan.patterns[i];
        std::cout<<"STATS "<<i<<" "<<p.estimated_rows<<" "<<p.so_chunks<<" "<<p.os_chunks;
        for(const auto* a:{&p.subjects,&p.objects}){
            std::cout<<" "<<(*a?std::to_string((*a)->distinct):"-")<<" "<<(*a?std::to_string((*a)->peak):"-");
        }
        std::cout<<"\n";
    }
    for(std::size_t i=0;i<profile.patterns.size();++i){
        const auto& p=profile.patterns[i];
        std::cout<<"PHYSICAL "<<i;
        for(const auto* scan:{&p.reduction,&p.merge,&p.probe,&p.parallel})
            std::cout<<" "<<scan->opens<<" "<<scan->rows<<" "<<scan->chunks<<" "<<scan->decoded_bytes;
        std::cout<<" "<<p.intermediate_rows<<" "<<p.group_opens<<" "<<p.group_rows<<"\n";
    }
    for(unsigned sample=0;sample<c.samples;++sample){
        const auto& out=parse_samples[sample];
        std::cout<<"PARSE "<<sample<<" "<<out.setup<<" "<<out.parse<<" "<<out.api<<" "<<out.whole<<"\n";
    }
    for(unsigned sample=0;sample<c.samples;++sample)for(unsigned arm=0;arm<4;++arm){
        const auto& out=call_samples[sample][arm];
        std::cout<<"CALL "<<sample<<" "<<arm<<" "<<out.wall;
#if defined(TRIPLEBIT_PRIVATE_SELECT_TRACE) && TRIPLEBIT_PRIVATE_SELECT_TRACE
        if(arm==1||arm==2){
            std::cout<<" "<<out.elapsed<<" "<<out.switches<<" "<<out.callbacks;
            for(auto n:out.ns)std::cout<<" "<<n;
            for(auto n:out.entries)std::cout<<" "<<n;
        }
#endif
        std::cout<<"\n";
    }
    std::cout<<"END "<<c.label<<"\n";
}
}
int main(int argc,char** argv){
    // Before fixture construction, require sole actual external controller grant.
    if(!prework_barrier()) return 2;
    try {
        require(argc==2&&std::string_view(argv[1]).size()==1&&argv[1][0]>='0'&&argv[1][0]<='1');
        const unsigned shape=argv[1][0]-'0';
        auto e=edges();auto tests=cases();
        std::ostringstream data;
        for(auto t:e)data<<node(t[0])<<' '<<pred(t[1])<<' '<<node(t[2])<<" .\n";
        std::istringstream source(data.str());
        const auto db=shape==1?Store::build_analyzed(source,64):Store::build(source);require(db.size()==e.size());
        std::cout<<"SHAPE "<<shape<<" "<<db.size()<<"\n";
        for(auto const& c:tests)run(db,c,shape==1);
        std::cout<<"DONE\n";std::cout.flush();
        require(bool(std::cout));return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 3;}
}
