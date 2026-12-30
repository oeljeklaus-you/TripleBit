// Genuine public analyzed resident SPM correctness only; no native timing, forced route or disk.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

namespace {
using triplebit::Store;
using triplebit::Query;
using Strategy = triplebit::QueryPlan::Strategy;
using Rows = std::vector<std::vector<std::string>>;
using Degrees = std::map<unsigned, unsigned>;
constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE
    true;
#else
    false;
#endif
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
void exact(const std::string& label,const Degrees& left,const Degrees& right,bool lo,bool ro,
           Strategy off_route,Strategy on_route,bool analyzed=true,bool distinct=false,bool stream=false){
    const Fixture f(left,right,lo,ro);
    std::istringstream input(f.data);
    const auto graph=analyzed?Store::build_analyzed(input,2):Store::build(input);
    const auto expect=std::array{stats(left,lo),stats(right,ro)};
    need(graph.size()==expect[0][0]+expect[1][0],"real graph exact RDF cardinality");
    auto query=parse(distinct?"SELECT DISTINCT ?l ?r WHERE "+f.body:f.sql());
    const auto route=enabled?on_route:off_route;
    const auto p=graph.explain(query,1);
    need(p.strategy==route&&p.workers==1&&p.patterns.size()==2&&bool(p.estimated_join)==analyzed,"real analyzed natural route");
    for(std::size_t i=0;i<2;++i){
        auto s=expect[i];const auto& x=p.patterns[i];
        need(x.estimated_rows==s[0]&&bool(x.subjects)==analyzed&&bool(x.objects)==analyzed,"actual public stats");
        if(analyzed)need(x.subjects->distinct==s[1]&&x.subjects->peak==s[2]&&x.objects->distinct==s[3]&&x.objects->peak==s[4],"exact independent endpoint stats");
    }
    Rows rows;auto emit=[&](const Store::Row&r){rows.emplace_back(r.begin(),r.end());};
    const auto profile=graph.profile_runtime(query,emit,1);
    need(profile.actual_strategy==route&&profile.workers==1&&full_plan(profile.plan)==full_plan(p),"actual public root descriptor");
    need(bag(std::move(rows))==f.expected&&profile.output_rows==f.expected.size(),"exact lexical profile bag");
    const bool streaming=stream&&route==Strategy::MergeJoin;
    need(profile.merge_streamed_groups==std::size_t(streaming)&&profile.merge_streamed_rows==(streaming?2049:0)&&profile.merge_peak_buffer_rows<=4096,"bounded actual merge payload/streaming");
    rows.clear();graph.select(query,emit);
    auto ordinary=bag(std::move(rows));need(ordinary==f.expected,"exact lexical ordinary bag, no forced route");
    need(full_plan(graph.explain(query,1))==full_plan(p),"exact immutable plan");
    std::cout<<"SPM_RESIDENT_CASE "<<label<<" rows="<<ordinary.size()<<" hash="<<digest(ordinary)<<" actual="<<unsigned(profile.actual_strategy)
             <<" analyzed="<<unsigned(analyzed)<<" groups="<<profile.merge_streamed_groups<<" streamed="<<profile.merge_streamed_rows<<" peak="<<profile.merge_peak_buffer_rows<<" plan="<<full_plan(p)<<'\n';
}
void run(){
    using S=Strategy;
    for(bool lo:{false,true})for(bool ro:{false,true}){
        exact(std::string("hot-")+char('0'+lo)+char('0'+ro),singles(0,3072),peak(0,3072,2049),lo,ro,S::IndexedJoin,S::MergeJoin,true,false,true);
    }
    exact("reverse",peak(0,3072,2049),singles(0,3073),false,false,S::IndexedJoin,S::MergeJoin,true,false,true);
    exact("disjoint",singles(10000,3072),peak(0,3072,2049),false,true,S::IndexedJoin,S::MergeJoin);
    exact("cap-boundary",peak(10000,3072,2048),peak(0,3072,2049),true,false,S::IndexedJoin,S::MergeJoin);
    exact("double-hot",peak(10000,3072,2049),peak(0,3072,2049),false,false,S::IndexedJoin,S::IndexedJoin);
    exact("cap-equal",singles(0,3072),peak(0,3072,2048),true,true,S::MergeJoin,S::MergeJoin);
    exact("balanced",singles(0,3072),singles(0,3072),true,true,S::MergeJoin,S::MergeJoin);
    exact("tiny-seed",singles(0,8),peak(0,3072,2049),false,false,S::IndexedJoin,S::IndexedJoin);
    exact("no-stats",singles(0,3072),peak(0,3072,2049),false,false,S::MergeJoin,S::MergeJoin,false,false,true);
    exact("distinct-control",singles(0,3072),peak(0,3072,2049),false,false,S::IndexedJoin,S::IndexedJoin,true,true);
    std::cout<<"SPM_RESIDENT_NATIVE_CORRECTNESS_ONLY PASS 13\n";
}
}
int main(){try{run();return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
