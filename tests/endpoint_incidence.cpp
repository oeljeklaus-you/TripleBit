// Source-only exact correctness test. No timing or performance claim.
#include <triplebit.hpp>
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
void reset() {
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    triplebit::detail::eeie_reset();
#endif
}
void tally(const std::string& label, std::size_t visits,std::size_t eligible,int route) {
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    auto c=triplebit::detail::eeie_counts();
    need(c.calls==1 && c.rejected==0,"one actual valid planner call");
    need(c.visits==visits && c.eligible==eligible,"exact actual ordered pair visits and eligible costs");
    if(!enabled) need(c.legacy==1 && c.xor_calls==0 && c.identical==0,"disabled legacy");
    else if(route==4) need(c.xor_calls==1 && c.legacy==0,"actual XOR route");
    else if(route==3) need(c.identical==1 && c.legacy==0,"actual identical endpoint route");
    else if(route==2) need(c.dense==1 && c.legacy==1,"actual dense bypass");
    else need(c.legacy==1 && c.xor_calls==0,"actual old fallback");
    std::cout<<"EEIE_COUNT "<<label<<' '<<c.calls<<' '<<c.rejected<<' '<<c.legacy<<' '<<c.dense<<' '<<c.wide_slots<<' '<<c.xor_calls<<' '<<c.identical<<' '<<c.visits<<' '<<c.eligible<<'\n';
#else
    (void)label;(void)visits;(void)eligible;(void)route;
#endif
}
void rejection_count(const std::string& label,std::uint64_t calls,std::uint64_t rejected) {
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    auto c=triplebit::detail::eeie_counts();
    need(c.calls==calls && c.rejected==rejected && c.visits==0 && c.eligible==0 && c.xor_calls==0 && c.identical==0,"actual unchanged invalid/no-work planner");
    std::cout<<"EEIE_REJECT "<<label<<' '<<c.calls<<' '<<c.rejected<<'\n';
#else
    (void)label;(void)calls;(void)rejected;
#endif
}
void receipt(const std::string& label,const triplebit::QueryPlan& p,const Rows& rows) {
    std::cout<<"EEIE_RESULT "<<label<<' '<<static_cast<unsigned>(p.strategy)<<' ';
    if(p.estimated_join)std::cout<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;
    else std::cout<<'-';
    std::cout<<' '<<rows.size()<<' '<<digest(rows)<<' '<<digest(bag(rows))<<'\n';
}
void exact(const std::string& label,const Store& store,const Query& query,const Rows& expected,Strategy route,
           bool check_tie=false,bool wants_pair=false) {
    auto plan=store.explain(query);
    need(plan.strategy==route,"natural exact strategy");
    if(check_tie) {
        need(static_cast<bool>(plan.estimated_join)==wants_pair,"exact eligible pair presence");
        if(wants_pair)need(plan.estimated_join->first==0 && plan.estimated_join->second==1 && plan.estimated_join->rows==1,"stable first equal-cost pair");
    }
    Rows rows;
    auto emit=[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());};
    const auto profile=store.profile(query,emit,1);
    need(profile.actual_strategy==route && profile.plan.strategy==route && profile.output_rows==expected.size() && bag(rows)==bag(expected),"profile natural bag");
    const auto order=rows;rows.clear();store.select(query,emit);need(rows==order,"same actual ordered natural rows");
    receipt(label,plan,rows);
}
void forced(const std::string& label,const Store& store,const Fixture& f,Store::JoinAlgorithm method,Strategy expected_route) {
    reset();
    Rows rows;
    const auto p=store.profile_join(f.query,method,[&](const Store::Row& row){rows.emplace_back(row.begin(),row.end());});
    need(p.plan.strategy==expected_route && p.actual_strategy==expected_route && bag(rows)==bag(f.expected),"forced exact route and bag");
    receipt(label,p.plan,rows);
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    const auto c=triplebit::detail::eeie_counts();
    need(c.calls==1 && c.rejected==0,"actual forced planner call");
    if(enabled && label!="forced-merge")need(c.xor_calls==1,"forced caller actual XOR");
    else need(c.legacy==1,"forced legacy");
#endif
}
void cancel(const Store& store,const Query& query) {
    std::stop_source before;before.request_stop();
    bool caught=false;
    try { store.select_parallel(query,[](const auto&){throw std::logic_error("pre-cancel emitted");},1,before.get_token()); }
    catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught,"pre-cancel exact");
    std::stop_source during;std::size_t callbacks=0;caught=false;
    try { store.select_parallel(query,[&](const auto&){++callbacks;during.request_stop();},1,during.get_token()); }
    catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught && callbacks==1,"callback cancellation exact");
}
void run(const std::filesystem::path& root,const std::string& label,const Edges& e,Strategy route,int branch,bool skew=false) {
    const auto path=root/(label+".tb");Fixture f(e,skew);
    std::istringstream in(f.data);Store::build(in).save(path);
    need(Store::analyze(path)==e.size(),"all genuine predicate statistics");
    const auto store=Store::open(path);
    const auto pairs=oracle_pairs(e);
    const auto old_visits=e.size()*(e.size()-1)/2;
    if(e.size()>32) {
        reset();auto plan=store.explain(f.query);
        need(plan.strategy==route && !plan.estimated_join,"old maximum planner rejection");
        rejection_count(label,1,1);
        exact(label,store,f.query,f.expected,route,true,false);
        return;
    }
    reset();auto plan=store.explain(f.query);
    need(plan.strategy==route,"counted natural strategy");
    tally(label,enabled && (branch==3||branch==4)?pairs.size():old_visits,pairs.size(),branch);
    // First eligible pair is not necessarily 0,1 for split hubs.
    exact(label,store,f.query,f.expected,route,!skew && (pairs.empty()||pairs.front()==std::pair<std::size_t,std::size_t>{0,1}),!pairs.empty());
    if(label=="chain16") {
        forced("forced-index",store,f,Store::JoinAlgorithm::Indexed,Strategy::IndexedJoin);
        forced("forced-candidate",store,f,Store::JoinAlgorithm::Candidate,Strategy::SemiJoin);
        cancel(store,f.query);
        // Independent outer triple/variable, nested 16-pattern BGP remains
        // unbound at entry. Genuine algebra caller, not an invented route.
        std::istringstream with_outer(f.data+"<urn:eeie:outer> <urn:eeie:outerp> <urn:eeie:outerv> .\n");
        auto nested_path=root/"nested.tb";Store::build(with_outer).save(nested_path);
        need(Store::analyze(nested_path)==e.size()+1,"nested actual statistics");
        auto nested=Store::open(nested_path);
        std::istringstream q("SELECT ?x ?v16 WHERE { <urn:eeie:outer> <urn:eeie:outerp> ?x . OPTIONAL { "+f.body+" } }");
        auto query=triplebit::parse_query(q);
        exact("nested-optional",nested,query,Rows{{"<urn:eeie:outerv>",term("v",16)}},Strategy::Algebra);
        cancel(nested,query);
        reset();Rows nested_rows;
        nested.select(query,[&](const Store::Row& row){nested_rows.emplace_back(row.begin(),row.end());});
        need(nested_rows==Rows{{"<urn:eeie:outerv>",term("v",16)}},"actual nested exact row");
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
        const auto nc=triplebit::detail::eeie_counts();
        need(nc.calls>=1 && (enabled?nc.xor_calls>=1:nc.legacy>=1),"nested actual resident costed-pair caller");
        std::cout<<"EEIE_NESTED "<<nc.calls<<' '<<nc.xor_calls<<' '<<nc.legacy<<'\n';
#endif
        // Genuine disk legacy (4 MiB); no comparison with resident timing.
        auto disk=Store::open_disk(path,4*1024*1024);
        reset();auto dp=disk.explain(f.query);need(dp.strategy==Strategy::IndexedJoin,"disk legacy route");
        tally("disk",old_visits,pairs.size(),0);
        exact("disk",disk,f.query,f.expected,Strategy::IndexedJoin);
        // Unanalyzed actual store retains exact result, no costed pair.
        std::istringstream raw(f.data);auto nostats=Store::build(raw);
        reset();auto np=nostats.explain(f.query);need(!np.estimated_join,"no stats no pair");
        rejection_count("no-stats",1,1);
        exact("no-stats",nostats,f.query,f.expected,Strategy::SemiJoin,true,false);
        auto missing=f.query;missing.patterns[0].predicate.text="<urn:eeie:absent>";
        reset();auto mp=store.explain(missing);need(mp.strategy==Strategy::Empty && !mp.estimated_join,"absent constant");
        rejection_count("missing",0,0);exact("missing",store,missing,{},Strategy::Empty,true,false);
        // Existing, known bound endpoint in an otherwise 16-pattern fully
        // analyzed BGP. Unlike an absent URI, this enters old preflight and
        // rejects costing because the endpoint is constant; result is nonempty.
        auto bound=f.query;bound.patterns[0].subject={false,term("v",0)};
        bound.projection={variable(16),variable(1),variable(1)};
        reset();auto bp=store.explain(bound);need(bp.strategy==Strategy::SemiJoin && !bp.estimated_join,"known bound endpoint no costed pair");
        rejection_count("known-bound-endpoint",1,1);
        exact("known-bound-endpoint",store,bound,Rows{{term("v",16),term("v",1),term("v",1)}},Strategy::SemiJoin,true,false);
        auto variable_p=f.query;variable_p.patterns[0].predicate={true,"pred"};
        reset();auto vp=store.explain(variable_p);need(!vp.estimated_join,"variable predicate no pair");
        rejection_count("variable-predicate",1,1);
        exact("variable-predicate",store,variable_p,f.expected,Strategy::SemiJoin,true,false);
        auto repeated_end=f.query;repeated_end.patterns[0].object=repeated_end.patterns[0].subject;
        reset();auto ep=store.explain(repeated_end);need(!ep.estimated_join,"same endpoint no pair");
        rejection_count("same-endpoint",1,1);exact("same-endpoint",store,repeated_end,{},Strategy::SemiJoin,true,false);
    }
    if(label=="identical-reversed32") {
        auto repeated_pred=f.query;repeated_pred.patterns[2].predicate=repeated_pred.patterns[0].predicate;
        exact("repeated-predicate",store,repeated_pred,f.expected,Strategy::MergeJoin,true,false);
    }
    if(label=="star16") forced("forced-merge",store,f,Store::JoinAlgorithm::Merge,Strategy::MergeJoin);
}
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
void inspect(const Edges& e,int route) {
    using triplebit::detail::JoinPattern;
    std::vector<JoinPattern> patterns;
    for(auto [a,b]:e)patterns.push_back(JoinPattern{{{a,0,true},{0,1,false},{b,0,true}}});
    std::vector<std::pair<std::size_t,std::size_t>> got;
    const auto r=triplebit::detail::eeie_inspect_slots(patterns,got);
    need(r==(enabled?route:0),"exact shape-only helper route");
    if(enabled && (r==4||r==3))need(got==oracle_pairs(e),"exact shape-only ordered pair sequence");
    else need(got.empty(),"legacy helper did not enumerate");
}
#endif
}  // namespace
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
#ifdef TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS
    auto high=disjoint(32);high.back()={63,0};inspect(high,4);
    high.back()={64,0};inspect(high,1); // direct helper boundary, not a public graph route
    inspect(disjoint(33),0);inspect(chain(15),0);
    inspect(reversed(32),3);inspect(star(32),2);inspect(duplicated,4);
    std::cout<<"EEIE_SHAPE exact slot63/64, bit31, small/wide, dense and reversed controls PASS\n";
#endif
    std::cout<<"EEIE exact resident/legacy/forced/nested/cancel correctness PASS\n";
}
