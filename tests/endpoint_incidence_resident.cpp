// Distinct genuine resident analyzed EEIE union correctness (ordinary isolated file reference only). No timing.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include <array>
#include <map>
#include <set>
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
#include "query/eeie_test.hpp"
#endif
#include <algorithm>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

namespace {
using triplebit::Query;
using triplebit::Store;
using Strategy = triplebit::QueryPlan::Strategy;
using Rows = std::vector<std::vector<std::string>>;
using Edges = std::vector<std::pair<std::size_t, std::size_t>>;
constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_ENDPOINT_INCIDENCE
    true;
#else
    false;
#endif
void need(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }
struct Temp {
    std::filesystem::path root = std::filesystem::temp_directory_path() /
        ("triplebit-eeie-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    Temp() { need(std::filesystem::create_directory(root), "owned temp directory"); }
    ~Temp() { std::error_code ec; std::filesystem::remove_all(root, ec); }
};
std::string term(const char* kind, std::size_t v) { return "<urn:eeie:" + std::string(kind) + ":" + std::to_string(v) + ">"; }
std::string variable(std::size_t v) { return "v" + std::to_string(v); }
Edges chain(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(i,i+1); return e;
}
Edges star(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(0,i+1); return e;
}
Edges disjoint(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(2*i,2*i+1); return e;
}
Edges cycle(std::size_t n) {
    auto e=chain(n);e.back().second=0;return e;
}
Edges two_hubs(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(i%2,i+2); return e;
}
Edges reversed(std::size_t n) {
    Edges e;for (std::size_t i=0;i<n;++i)e.emplace_back(i%2,1-i%2);return e;
}
std::vector<std::pair<std::size_t,std::size_t>> oracle_pairs(const Edges& edges) {
    std::vector<std::pair<std::size_t,std::size_t>> out;
    for (std::size_t i=0;i<edges.size();++i) for (std::size_t j=i+1;j<edges.size();++j) {
        const auto [a,b]=edges[i];const auto [c,d]=edges[j];
        if ((a==c||a==d)!=(b==c||b==d)) out.emplace_back(i,j);
    }
    return out;
}
Rows bag(Rows r) { std::sort(r.begin(),r.end()); return r; }
std::uint64_t digest(const Rows& r) {
    std::uint64_t h=14695981039346656037ULL;
    auto add=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:r){for(const auto& c:row){for(unsigned char v:c)add(v);add(0);}add(255);}
    return h;
}
struct Fixture {
    Query query;
    std::string data, body;
    Rows expected;
    explicit Fixture(const Edges& edges,bool skew=false) {
        for(std::size_t i=0;i<edges.size();++i) {
            const auto [a,b]=edges[i];
            query.patterns.push_back({{true,variable(a)},{false,term("p",i)},{true,variable(b)}});
            data+=term("v",a)+" "+term("p",i)+" "+term("v",b)+" .\n";
            body+="?"+variable(a)+" "+term("p",i)+" ?"+variable(b)+" . ";
        }
        if(skew) {
            // One p0 subject fans out to 48 dead-end object IDs. Remaining
            // predicates admit only the canonical chain, so exact bag stays 1.
            for(std::size_t j=0;j<48;++j) data+=term("v",edges.front().first)+" "+term("p",0)+" "+term("dead",j)+" .\n";
        }
        // Projection intentionally reverses endpoint order and repeats a slot.
        query.projection={variable(edges.back().second),variable(edges.front().first),variable(edges.front().first)};
        expected={{term("v",edges.back().second),term("v",edges.front().first),term("v",edges.front().first)}};
    }
};

using Graph=triplebit::detail::Graph;
using Id=triplebit::Id;
using Count=std::array<std::uint64_t,9>;
Count counters() {
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    const auto c=triplebit::detail::eeie_counts();
    return {c.calls,c.rejected,c.legacy,c.dense,c.wide_slots,c.xor_calls,c.identical,c.visits,c.eligible};
#else
    return {};
#endif
}
void reset() {
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    triplebit::detail::eeie_reset();
#endif
}
void expect_counts(const Count& actual,const Count& expected) {
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    need(actual==expected,"exact resident planner diagnostic route/work");
#else
    (void)actual;(void)expected;
#endif
}
Count valid_counts(const Edges& edges,int route) {
    auto eligible=oracle_pairs(edges).size();
    const auto n=edges.size();
    if(n>32)return {1,1,0,0,0,0,0,0,0};
    const bool use=enabled&&(route==3||route==4);
    return {1,0,!use,enabled&&route==2,0,enabled&&route==4,enabled&&route==3,use?eligible:n*(n-1)/2,eligible};
}
Count rejected(std::uint64_t calls=1) {return {calls,calls,0,0,0,0,0,0,0};}
bool same_stats(const std::optional<triplebit::QueryPlan::PatternPlan::EndpointStats>& a,
                const std::optional<triplebit::QueryPlan::PatternPlan::EndpointStats>& b) {
    return bool(a)==bool(b)&&(!a||(a->distinct==b->distinct&&a->peak==b->peak));
}
void same_plan(const triplebit::QueryPlan& a,const triplebit::QueryPlan& b) {
    need(a.strategy==b.strategy&&a.workers==b.workers&&a.first_pattern==b.first_pattern&&a.operators==b.operators,"exact actual public plan routes/operators");
    need(bool(a.estimated_join)==bool(b.estimated_join),"exact estimate presence");
    if(a.estimated_join)need(a.estimated_join->first==b.estimated_join->first&&a.estimated_join->second==b.estimated_join->second&&a.estimated_join->rows==b.estimated_join->rows,"exact ordered seed estimate");
    need(a.patterns.size()==b.patterns.size(),"exact pattern count");
    for(std::size_t i=0;i<a.patterns.size();++i) {
        const auto& x=a.patterns[i];const auto& y=b.patterns[i];
        need(x.estimated_rows==y.estimated_rows&&x.so_chunks==y.so_chunks&&x.os_chunks==y.os_chunks&&same_stats(x.subjects,y.subjects)&&same_stats(x.objects,y.objects),"exact pattern endpoint statistics and estimates");
    }
}
struct Observed {
    triplebit::QueryPlan plan,profile_plan;
    Strategy route;
    Rows rows;
    Count counts;
};
Observed observe(const Store& store,const Query& q,const Rows& expected,Strategy route) {
    reset();const auto plan=store.explain(q);const auto count=counters();
    need(plan.strategy==route,"natural expected route");
    Rows rows;
    auto emit=[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());};
    const auto profile=store.profile(q,emit,1);
    need(profile.actual_strategy==route&&profile.plan.strategy==route&&profile.output_rows==expected.size()&&bag(rows)==bag(expected),"natural profiled lexical bag");
    const auto ordered=rows;rows.clear();store.select(q,emit);
    need(rows==ordered,"same exact actual natural ordered lexical result");
    return {plan,profile.plan,profile.actual_strategy,rows,count};
}
void receipt(const std::string& label,const Observed& x) {
    std::cout<<"EEIE_RESIDENT_RESULT "<<label<<' '<<static_cast<unsigned>(x.route)<<' ';
    if(x.plan.estimated_join)std::cout<<x.plan.estimated_join->first<<':'<<x.plan.estimated_join->second<<':'<<x.plan.estimated_join->rows;
    else std::cout<<'-';
    std::cout<<' '<<x.rows.size()<<' '<<digest(x.rows)<<' '<<digest(bag(x.rows))<<' '<<x.plan.patterns.size()<<'\n';
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    std::cout<<"EEIE_RESIDENT_COUNT "<<label;
    for(auto v:x.counts)std::cout<<' '<<v;
    std::cout<<'\n';
#endif
}
void compare(const std::string& label,const Store& resident,const Store& reference,const Query& q,const Rows& expected,Strategy route,const Count& count) {
    const auto a=observe(resident,q,expected,route);const auto b=observe(reference,q,expected,route);
    same_plan(a.plan,b.plan);same_plan(a.profile_plan,b.profile_plan);
    need(a.rows==b.rows&&a.counts==b.counts,"resident and opened reference exact ordered output and diagnostics");
    expect_counts(a.counts,count);
    receipt(label,a);
}
std::map<Id,std::set<std::pair<Id,Id>>> lexical_pairs(const Graph& graph,const std::string& text) {
    std::map<Id,std::set<std::pair<Id,Id>>> rows;
    std::istringstream in(text);std::string subj,pred,obj,dot;
    while(in>>subj) {
        need(bool(in>>pred>>obj>>dot)&&dot==".","independent lexical input exactly triples");
        const auto s=graph.lookup(subj),p=graph.lookup(pred),o=graph.lookup(obj);
        need(s&&p&&o,"exact dictionary terms from lexical fixture");
        rows[p].insert({s,o});
    }
    return rows;
}
Graph::EndpointStats endpoint_oracle(const std::set<std::pair<Id,Id>>& pairs,bool object) {
    std::map<Id,std::uint64_t> seen;
    for(auto [s,o]:pairs)++seen[object?o:s];
    Graph::EndpointStats out;
    out.distinct=static_cast<Id>(seen.size());
    for(auto [id,count]:seen)if(count>out.peak){out.mode=id;out.peak=static_cast<Id>(count);}
    return out;
}
void stats_oracle(const std::string& label,const Graph& graph,const std::string& input,std::size_t cap,std::uint64_t minimum) {
    need(!graph.on_disk(),"genuine immutable resident graph, not disk cursor");
    const auto rows=lexical_pairs(graph,input);
    std::vector<std::pair<Id,std::uint64_t>> ranked;
    std::size_t total=0;
    for(const auto& [p,pairs]:rows) {
        total+=pairs.size();
        if(pairs.size()>=minimum)ranked.emplace_back(p,pairs.size());
    }
    std::sort(ranked.begin(),ranked.end(),[](auto a,auto b){return a.second!=b.second?a.second>b.second:a.first<b.first;});
    if(ranked.size()>cap)ranked.resize(cap);
    std::set<Id> chosen;
    for(auto x:ranked)chosen.insert(x.first);
    need(graph.size()==total&&graph.has_statistics()==!chosen.empty(),"exact unique triple count and stats presence");
    std::size_t retained=0,retained_rows=0;
    std::uint64_t h=14695981039346656037ULL;
    auto add=[&](std::uint64_t value){for(int i=0;i<8;++i){h^=static_cast<unsigned char>(value>>(i*8));h*=1099511628211ULL;}};
    for(const auto& [p,pairs]:rows) {
        const auto* actual=graph.statistics(p);
        need(bool(actual)==chosen.contains(p),"exact selected predicate stats");
        if(!actual)continue;
        ++retained;retained_rows+=pairs.size();
        need(actual->predicate==p&&actual->rows==pairs.size(),"exact predicate rows");
        const auto s=endpoint_oracle(pairs,false),o=endpoint_oracle(pairs,true);
        need(actual->subjects.distinct==s.distinct&&actual->subjects.mode==s.mode&&actual->subjects.peak==s.peak&&actual->objects.distinct==o.distinct&&actual->objects.mode==o.mode&&actual->objects.peak==o.peak,"exact endpoints incl modal ID/tie oracle");
        for(auto value:std::array<std::uint64_t,8>{p,actual->rows,s.distinct,s.mode,s.peak,o.distinct,o.mode,o.peak})add(value);
    }
    need(retained==chosen.size(),"exact retained count");
    std::cout<<"EEIE_RESIDENT_STATS "<<label<<' '<<rows.size()<<' '<<total<<' '<<retained<<' '<<retained_rows<<' '<<h<<'\n';
}
Store opened_reference(const std::filesystem::path& root,const std::string& label,const std::string& data,std::size_t predicates) {
    // Ordinary isolated correctness reference; never part of protected timing.
    const auto path=root/(label+".tb");
    std::istringstream in(data);
    Store::build(in).save(path);
    need(Store::analyze(path)==predicates,"exact genuine old persisted-analyze predicate count");
    return Store::open(path); // eager resident reference, NOT open_disk.
}
void cancel(const Store& store,const Query& q) {
    std::stop_source before;before.request_stop();bool caught=false;
    try{store.select_parallel(q,[](const auto&){throw std::logic_error("pre-cancel emitted");},1,before.get_token());}
    catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught,"pre-cancel exact");
    std::stop_source during;std::size_t callbacks=0;caught=false;
    try{store.select_parallel(q,[&](const auto&){++callbacks;during.request_stop();},1,during.get_token());}
    catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught&&callbacks==1,"callback cancel exact");
}
void compare_forced(const std::string& label,const Store& resident,const Store& reference,const Fixture& f,
                    Store::JoinAlgorithm method,Strategy route,const Count& expected_count) {
    auto obs=[&](const Store& store) {
        reset();Rows rows;
        const auto profile=store.profile_join(f.query,method,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
        need(profile.actual_strategy==route&&profile.plan.strategy==route&&bag(rows)==bag(f.expected),"exact forced route and lexical bag");
        return Observed{profile.plan,profile.plan,profile.actual_strategy,rows,counters()};
    };
    const auto a=obs(resident),b=obs(reference);
    same_plan(a.plan,b.plan);need(a.rows==b.rows&&a.counts==b.counts,"forced resident exact");
    expect_counts(a.counts,expected_count);receipt(label,a);
}
void run(const std::filesystem::path& root,const std::string& label,const Edges& e,Strategy route,int branch,bool skew=false) {
    Fixture f(e,skew);
    std::istringstream gi(f.data);
    const auto graph=Graph::build_analyzed(gi,e.size(),{});
    stats_oracle(label,graph,f.data,e.size(),1);
    std::istringstream in(f.data);
    const auto resident=Store::build_analyzed(in,e.size());
    const auto reference=opened_reference(root,label,f.data,e.size());
    compare(label,resident,reference,f.query,f.expected,route,valid_counts(e,branch));
    if(label=="chain16") {
        compare_forced("forced-index",resident,reference,f,Store::JoinAlgorithm::Indexed,Strategy::IndexedJoin,valid_counts(e,4));
        compare_forced("forced-candidate",resident,reference,f,Store::JoinAlgorithm::Candidate,Strategy::SemiJoin,valid_counts(e,4));
        cancel(resident,f.query);cancel(reference,f.query);
        const auto nested_data=f.data+"<urn:eeie:outer> <urn:eeie:outerp> <urn:eeie:outerv> .\n";
        std::istringstream ngi(nested_data);const auto ng=Graph::build_analyzed(ngi,e.size()+1,{});stats_oracle("nested-optional",ng,nested_data,e.size()+1,1);
        std::istringstream ni(nested_data);
        const auto nested=Store::build_analyzed(ni,e.size()+1);
        const auto nested_reference=opened_reference(root,"nested",nested_data,e.size()+1);
        std::istringstream q("SELECT ?x ?v16 WHERE { <urn:eeie:outer> <urn:eeie:outerp> ?x . OPTIONAL { "+f.body+" } }");
        const auto query=triplebit::parse_query(q);
        // Top-level explain of algebra does not cost the nested BGP; execution does.
        const auto a=observe(nested,query,Rows{{"<urn:eeie:outerv>",term("v",16)}},Strategy::Algebra);
        const auto b=observe(nested_reference,query,Rows{{"<urn:eeie:outerv>",term("v",16)}},Strategy::Algebra);
        same_plan(a.plan,b.plan);same_plan(a.profile_plan,b.profile_plan);need(a.rows==b.rows&&a.counts==b.counts,"nested plan exact");
        receipt("nested-optional",a);
        reset();Rows ar;nested.select(query,[&](const auto& r){ar.emplace_back(r.begin(),r.end());});const auto ac=counters();
        reset();Rows br;nested_reference.select(query,[&](const auto& r){br.emplace_back(r.begin(),r.end());});const auto bc=counters();
        need(ar==br&&ar==a.rows&&ac==bc,"nested actual costing identical");
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
        need(ac[0]>=1&&(enabled?ac[5]>=1:ac[2]>=1),"actual nested resident eligible route");
        std::cout<<"EEIE_RESIDENT_NESTED";for(auto value:ac)std::cout<<' '<<value;std::cout<<'\n';
#endif
        cancel(nested,query);cancel(nested_reference,query);
        auto missing=f.query;missing.patterns[0].predicate.text="<urn:eeie:absent>";
        compare("missing",resident,reference,missing,{},Strategy::Empty,rejected(0));
        auto bound=f.query;bound.patterns[0].subject={false,term("v",0)};bound.projection={variable(16),variable(1),variable(1)};
        compare("known-bound-endpoint",resident,reference,bound,Rows{{term("v",16),term("v",1),term("v",1)}},Strategy::SemiJoin,rejected());
        auto vp=f.query;vp.patterns[0].predicate={true,"pred"};compare("variable-predicate",resident,reference,vp,f.expected,Strategy::SemiJoin,rejected());
        auto same=f.query;same.patterns[0].object=same.patterns[0].subject;compare("same-endpoint",resident,reference,same,{},Strategy::SemiJoin,rejected());
        std::istringstream none(f.data);const auto no_stats=Store::build(none);
        const auto no=observe(no_stats,f.query,f.expected,Strategy::SemiJoin);need(!no.plan.estimated_join,"ordinary no stats unchanged");expect_counts(no.counts,rejected());receipt("no-stats",no);
        std::istringstream fg(f.data);const auto full_graph=Graph::build_analyzed_budgeted(fg,e.size(),1,{});stats_oracle("budget-full",full_graph,f.data,e.size(),1);
        std::istringstream full(f.data);const auto budget_full=Store::build_analyzed_budgeted(full,e.size(),1);
        compare("budget-full",budget_full,reference,f.query,f.expected,Strategy::SemiJoin,valid_counts(e,4));
        for(const auto [cap,min]:std::array<std::pair<std::size_t,std::uint64_t>,2>{{{1,1},{e.size(),2}}}) {
            const bool partial=cap==1;const std::string name=partial?"budget-partial":"budget-empty";
            std::istringstream bg(f.data);const auto budget_graph=Graph::build_analyzed_budgeted(bg,cap,min,{});
            stats_oracle(name,budget_graph,f.data,cap,min);
            std::istringstream bi(f.data);const auto budget=Store::build_analyzed_budgeted(bi,cap,min);
            const auto observed=observe(budget,f.query,f.expected,Strategy::SemiJoin);need(!observed.plan.estimated_join,"exact budget fallback no costed pair");
            auto retained=std::count_if(observed.plan.patterns.begin(),observed.plan.patterns.end(),[](const auto& p){return p.subjects.has_value()&&p.objects.has_value();});
            need(retained==(partial?1:0),"actual budgeted planner statistics count");
            if(!partial)same_plan(observed.plan,no.plan);
            expect_counts(observed.counts,rejected());receipt(name,observed);
        }
        // Duplicate input proves exact unique graph rows rather than input line count.
        const auto duplicate=f.data+term("v",0)+" "+term("p",0)+" "+term("v",1)+" .\n";
        std::istringstream di(duplicate);const auto dg=Graph::build_analyzed(di,e.size(),{});stats_oracle("duplicate-input",dg,duplicate,e.size(),1);
        std::istringstream du(duplicate);const auto ds=Store::build_analyzed(du,e.size());
        compare("duplicate-input",ds,reference,f.query,f.expected,Strategy::SemiJoin,valid_counts(e,4));
        auto fails=[&](std::size_t cap,std::stop_token stop,bool limit) {
            bool caught=false;
            try{std::istringstream bad(f.data);(void)Store::build_analyzed(bad,cap,stop);}
            catch(const std::length_error&){caught=limit;}
            catch(const std::invalid_argument&){caught=cap==0;}
            catch(const std::runtime_error& x){caught=stop.stop_requested()&&std::string_view(x.what())=="query cancelled";}
            need(caught,"actual resident analyzed limit/cancel");
        };
        fails(0,{},false);fails(1,{},true);std::stop_source stop;stop.request_stop();fails(e.size(),stop.get_token(),false);
        std::cout<<"EEIE_RESIDENT_CAP_CANCEL exact\n";
    }
    if(label=="identical-reversed32") {
        auto rp=f.query;rp.patterns[2].predicate=rp.patterns[0].predicate;
        compare("repeated-predicate",resident,reference,rp,f.expected,Strategy::MergeJoin,valid_counts(e,3));
    }
    if(label=="star16")compare_forced("forced-merge",resident,reference,f,Store::JoinAlgorithm::Merge,Strategy::MergeJoin,valid_counts(e,2));
}
} // namespace
int main() {
    Temp t;
    run(t.root,"chain2",chain(2),Strategy::MergeJoin,0);
    run(t.root,"chain8",chain(8),Strategy::SemiJoin,0);
    run(t.root,"chain15",chain(15),Strategy::SemiJoin,0);
    run(t.root,"chain16",chain(16),Strategy::SemiJoin,4);
    run(t.root,"chain17",chain(17),Strategy::SemiJoin,4);
    run(t.root,"chain31",chain(31),Strategy::SemiJoin,4);
    run(t.root,"chain32",chain(32),Strategy::SemiJoin,4);
    run(t.root,"cycle32",cycle(32),Strategy::SemiJoin,4);
    run(t.root,"disjoint32",disjoint(32),Strategy::SemiJoin,4);
    run(t.root,"disjoint33-old-cutoff",disjoint(33),Strategy::SemiJoin,0);
    run(t.root,"star16",star(16),Strategy::MergeJoin,2);
    run(t.root,"star32",star(32),Strategy::MergeJoin,2);
    run(t.root,"two-hubs32",two_hubs(32),Strategy::SemiJoin,4);
    run(t.root,"identical-reversed32",reversed(32),Strategy::MergeJoin,3);
    auto duplicated=star(16);duplicated.back().second=duplicated[1].second;
    run(t.root,"dense-repeated-opposite",duplicated,Strategy::MergeJoin,4);
    run(t.root,"skew-chain16",chain(16),Strategy::SemiJoin,4,true);
    std::cout<<"EEIE genuine analyzed resident vs old analyzed eager reference exact PASS; no protected disk or timing claim\n";
}
