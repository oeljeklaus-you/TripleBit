// UMPC focused ordinary correctness; no timing, no production hook.
#include <triplebit.hpp>
#ifdef TRIPLEBIT_TEST_UMPC_PROBE_BYPASS
#include "query/umpc_probe_bypass_test.hpp"
#endif
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
#include "query/two_pattern_stats_test.hpp"
#endif
#include <algorithm>
#include <array>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using triplebit::Store; using triplebit::Query; using triplebit::QueryPlan;
using Strategy=QueryPlan::Strategy;
using Dist=std::map<unsigned,unsigned>;
using Row=std::vector<std::string>;using Rows=std::vector<Row>;
constexpr bool enabled=
#ifdef TRIPLEBIT_EXPERIMENTAL_UNMATCHED_MODAL_PEAK
    true;
#else
    false;
#endif
#ifdef TRIPLEBIT_TEST_UMPC_PROBE_BYPASS
constexpr bool bypass =
#if defined(TRIPLEBIT_EXPERIMENTAL_UNMATCHED_MODAL_PEAK) && defined(TRIPLEBIT_EXPERIMENTAL_UMPC_PROBE_BYPASS)
    true;
#else
    false;
#endif
#endif
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
constexpr bool reuse_stats =
#ifdef TRIPLEBIT_EXPERIMENTAL_TWO_PATTERN_STATS_REUSE
    true;
#else
    false;
#endif
constexpr bool stats_bypass =
#if defined(TRIPLEBIT_EXPERIMENTAL_UNMATCHED_MODAL_PEAK) && defined(TRIPLEBIT_EXPERIMENTAL_UMPC_PROBE_BYPASS)
    true;
#else
    false;
#endif
#endif
void need(bool v,const char* msg){if(!v)throw std::runtime_error(msg);}
std::string iri(const std::string& s){return "<urn:umpc:"+s+">";}
std::string key(unsigned k){return iri("key:"+std::to_string(k));}
std::string leaf(unsigned side,unsigned k,unsigned i){return iri("leaf:"+std::to_string(side)+":"+std::to_string(k)+":"+std::to_string(i));}
std::string predicate(unsigned side){return iri("predicate:"+std::to_string(side));}
Dist distribution(unsigned mode,unsigned peak,unsigned start,unsigned n){
    Dist d{{mode,peak}}; for(unsigned i=0;i<n;++i)d.emplace(start+i,1);return d;
}
struct Scene{std::string name;Dist a,b;bool old_index,cert;};
std::vector<Scene> scenes(){
    auto positive=distribution(1,3500,100,512);positive.emplace(0,1);
    Dist dense;for(unsigned i=10;i<3343;++i)dense.emplace(i,1);
    return {
      {"both-unmatched",distribution(0,4097,100,777),distribution(1,3073,100,777),true,true},
      {"one-unmatched",distribution(0,2501,100,800),distribution(1,1601,100,800),true,true},
      {"same-mode",distribution(0,2501,100,64),distribution(0,2,100,2200),true,false},
      {"residual-uncertified",distribution(0,4600,100,2200),distribution(1,3900,100,2200),true,false},
      {"opposite-present-one",distribution(0,3600,100,512),positive,true,false},
      {"cheap-selective",{{100,1},{101,1}},distribution(1,3000,100,1000),true,false},
      {"dense",dense,dense,false,false},
      {"no-output",distribution(0,4097,100,101),distribution(1,3001,500,101),true,true},
      {"tied-peak",{{0,3000},{2,3000},{500,1}},{{1,3000},{2,1},{500,1}},true,false}
    };
}
unsigned count(const Dist& d){unsigned n=0;for(auto [k,v]:d){(void)k;n+=v;}return n;}
struct Fixture {
    std::string text;std::set<std::array<std::string,3>> triples;
    void add(const std::array<std::string,3>& t){text+=t[0]+" "+t[1]+" "+t[2]+" .\n";triples.insert(t);}
};
Fixture make(const Scene& s,unsigned orientation){
    Fixture f;
    for(unsigned side=0;side<2;++side)for(auto [k,n]:side?s.b:s.a)for(unsigned i=0;i<n;++i){
        auto h=key(k),v=leaf(side,k,i);
        std::array<std::string,3> t{h,predicate(side),v};
        if((orientation>>side)&1u)std::swap(t[0],t[2]);
        f.add(t);if(i==0)f.add(t); // duplicate RDF input, exact set semantics
    }
    return f;
}
Query::Pattern pat(unsigned side,unsigned orientation,std::string v){
    Query::Term h{true,"k"},l{true,std::move(v)},p{false,predicate(side)};
    return (orientation>>side)&1u?Query::Pattern{l,p,h}:Query::Pattern{h,p,l};
}
Query make_query(unsigned orientation,bool reverse){
    Query q;q.projection={"l","r"};
    q.patterns={pat(0,orientation,"l"),pat(1,orientation,"r")};
    if(reverse)std::swap(q.patterns[0],q.patterns[1]);return q;
}
Rows expected(const Scene& s,bool project_key=false){
    Rows result;
    for(auto [k,n]:s.a){auto it=s.b.find(k);if(it==s.b.end())continue;
        for(unsigned i=0;i<n;++i)for(unsigned j=0;j<it->second;++j)
            result.push_back(project_key?Row{key(k)}:Row{leaf(0,k,i),leaf(1,k,j)});
    }
    std::sort(result.begin(),result.end());return result;
}
Store build(const Fixture& f,unsigned mode){
    std::istringstream input(f.text);
    if(mode==0)return Store::build(input);
    if(mode==1)return Store::build_analyzed(input,2);
    return Store::build_analyzed_budgeted(input,mode==2?2:1,1);
}
Rows select(const Store& st,const Query& q,unsigned workers=1){
    Rows r;auto emit=[&](const Store::Row& v){r.emplace_back(v.begin(),v.end());};
    if(workers==1)st.select(q,emit);else st.select_parallel(q,emit,workers);
    std::sort(r.begin(),r.end());return r;
}
Rows profile(const Store& st,const Query& q,triplebit::QueryProfile& result,unsigned workers=1){
    Rows r;result=st.profile_runtime(q,[&](const Store::Row& v){r.emplace_back(v.begin(),v.end());},workers);
    std::sort(r.begin(),r.end());return r;
}
Rows force(const Store& st,const Query& q,Store::JoinAlgorithm alg,triplebit::QueryProfile& result){
    Rows r;result=st.profile_join(q,alg,[&](const Store::Row& v){r.emplace_back(v.begin(),v.end());});
    std::sort(r.begin(),r.end());return r;
}
bool estimated_equal(const QueryPlan& a,const QueryPlan& b){
    return a.estimated_join.has_value()==b.estimated_join.has_value()&&
        (!a.estimated_join||(a.estimated_join->first==b.estimated_join->first&&a.estimated_join->second==b.estimated_join->second&&a.estimated_join->rows==b.estimated_join->rows));
}
unsigned route_cases=0,changes=0,fallback_cases=0,reload_cases=0;
void main_case(const Scene& s,const Store& st,unsigned mode,unsigned orient,bool reverse,const Rows& expect){
    auto q=make_query(orient,reverse);
#ifdef TRIPLEBIT_TEST_UMPC_PROBE_BYPASS
    triplebit::detail::umpc_probe_bypass_reset();
#endif
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    triplebit::detail::two_pattern_stats_reset();
#endif
    auto plan=st.explain(q,1);triplebit::QueryProfile work;
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    const auto stats_work=triplebit::detail::two_pattern_stats_observed();
#endif
    const bool analyzed=mode==1||mode==2;
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    const auto lookup_count = analyzed ? (reuse_stats ? 2u : 4u)
        : mode==0 ? 0u : (plan.patterns[0].subjects.has_value() ? 2u : 1u);
    const bool different_modes=s.name!="same-mode"&&s.name!="dense";
    const auto opposite_count=analyzed&&different_modes ? 2u : 0u;
    const auto certificate_count=enabled&&analyzed&&different_modes&&
        !(stats_bypass&&s.name=="cheap-selective") ? 1u : 0u;
    need(stats_work==triplebit::detail::TwoPatternStatsCounters{lookup_count,opposite_count,certificate_count},
        "exact costed-pair explain lookup/opposite/certificate work");
#endif
#ifdef TRIPLEBIT_TEST_UMPC_PROBE_BYPASS
    const bool body = enabled && analyzed && s.name!="same-mode" && s.name!="dense" &&
        !(bypass && s.name=="cheap-selective");
    const auto observed = triplebit::detail::umpc_probe_bypass_certificate_bodies();
    need(observed==static_cast<unsigned>(body),"exact natural certificate-body count");
    std::cout<<"UMPC_CERTIFICATE "<<s.name<<' '<<mode<<' '<<orient<<' '<<reverse<<' '<<enabled<<' '<<bypass<<' '<<observed<<'\n';
#endif
    const auto l=count(s.a),r=count(s.b);const bool old_index=analyzed?s.old_index:(std::max(l,r)/std::min(l,r)>=16);
    const bool change=enabled&&analyzed&&s.cert;
    const auto strategy=old_index&&!change?Strategy::IndexedJoin:Strategy::MergeJoin;
    need(plan.strategy==strategy&&plan.workers==1&&plan.estimated_join.has_value()==analyzed,"natural plan route/stat presence");
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    triplebit::detail::two_pattern_stats_reset();
    need(select(st,q)==expect,"exact public lexical SELECT full bag");
    need(triplebit::detail::two_pattern_stats_observed()==stats_work,"exact SELECT costed-pair counts");
    triplebit::detail::two_pattern_stats_reset();
    need(profile(st,q,work)==expect,"exact public lexical profile full bag");
    need(triplebit::detail::two_pattern_stats_observed()==stats_work,"exact profile costed-pair counts");
    std::cout<<"TWO_PATTERN_STATS "<<s.name<<' '<<mode<<' '<<orient<<' '<<reverse<<' '<<reuse_stats<<' '
             <<stats_work.lookups<<' '<<stats_work.opposite_degrees<<' '<<stats_work.certificate_bodies<<'\n';
#else
    need(select(st,q)==expect&&profile(st,q,work)==expect,"exact public lexical full bag");
#endif
    need(work.actual_strategy==strategy&&work.workers==1&&work.output_rows==expect.size()&&estimated_equal(plan,work.plan),"natural runtime and estimate");
    // Using the same snapshot's independently forced old route is correctness
    // evidence only, never a timing comparison.
    if(analyzed&&s.cert){
        triplebit::QueryProfile index,merge;
        need(force(st,q,Store::JoinAlgorithm::Indexed,index)==expect&&force(st,q,Store::JoinAlgorithm::Merge,merge)==expect,"forced legacy routes exact");
        need(index.actual_strategy==Strategy::IndexedJoin&&merge.actual_strategy==Strategy::MergeJoin&&estimated_equal(plan,index.plan)&&estimated_equal(plan,merge.plan),"unchanged estimate and forced strategies");
        std::uint64_t probe_opens=0,merge_opens=0,probe_rows=0,merge_rows=0;
        for(const auto& p:index.patterns){probe_opens+=p.probe.opens;probe_rows+=p.probe.rows;}
        for(const auto& p:merge.patterns){merge_opens+=p.merge.opens;merge_rows+=p.merge.rows;}
        const bool seed_a=l<r||(l==r&&!reverse);
        const auto& seed=seed_a?s.a:s.b;const auto& other=seed_a?s.b:s.a;
        std::uint64_t matched_seed=0;
        for(auto [k,n]:seed)if(other.contains(k))matched_seed+=n;
        need(probe_opens==1+matched_seed&&probe_rows==count(seed)+expect.size(),"forced indexed exact opened/returned work");
        need(merge_opens==2&&merge_rows<=l+r&&merge.merge_streamed_groups==0&&merge.merge_peak_buffer_rows<=4096,"forced merge exact opens and bounded groups");
        for(unsigned i=0;i<work.patterns.size();++i){
            const auto& got=work.patterns[i];const auto& want=(enabled?merge:index).patterns[i];
            need(got.probe.opens==want.probe.opens&&got.probe.rows==want.probe.rows&&got.merge.opens==want.merge.opens&&got.merge.rows==want.merge.rows,"actual natural work equals certified route");
        }
        std::cout<<"UMPC_WORK "<<s.name<<' '<<mode<<' '<<orient<<' '<<reverse<<' '<<enabled<<' '<<expect.size()<<' '<<probe_opens<<' '<<probe_rows<<' '<<merge_opens<<' '<<merge_rows<<' '<<merge.merge_streamed_groups<<' '<<merge.merge_peak_buffer_rows<<'\n';
    }
    ++route_cases;if(change)++changes;
}
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
void stats_reuse_controls(){
    Fixture f;
    f.add({key(100),predicate(0),leaf(0,100,0)});
    f.add({key(100),predicate(1),leaf(1,100,0)});
    const auto st=build(f,1);
    const auto check=[&](const char* name,const Query& q,Rows expected,
                         triplebit::detail::TwoPatternStatsCounters counts,bool estimated){
        triplebit::detail::two_pattern_stats_reset();
        const auto plan=st.explain(q,1);
        need(plan.estimated_join.has_value()==estimated&&triplebit::detail::two_pattern_stats_observed()==counts,
             "exact fallback planning counters and pair eligibility");
        triplebit::detail::two_pattern_stats_reset();
        need(select(st,q)==expected&&triplebit::detail::two_pattern_stats_observed()==counts,
             "exact fallback SELECT counters and lexical rows");
        triplebit::QueryProfile work;
        triplebit::detail::two_pattern_stats_reset();
        need(profile(st,q,work)==expected&&triplebit::detail::two_pattern_stats_observed()==counts&&
             estimated_equal(plan,work.plan)&&plan.strategy==work.actual_strategy,
             "exact fallback profile route/estimate and lexical rows");
        std::cout<<"TWO_PATTERN_STATS_CONTROL "<<name<<' '<<reuse_stats<<' '
                 <<counts.lookups<<' '<<counts.opposite_degrees<<' '<<counts.certificate_bodies<<'\n';
    };
    const Rows pair_rows{{leaf(0,100,0),leaf(1,100,0)}};
    auto q=make_query(0,false);
    check("two-shared-one-key",q,pair_rows,{reuse_stats?2u:4u,0,0},true);
    auto disjoint=q;disjoint.patterns[1].subject.text="another";
    check("zero-shared",disjoint,pair_rows,{2,0,0},false);
    auto both=q;both.patterns[1].object.text="l";both.projection={"l"};
    check("two-shared-endpoints",both,{}, {2,0,0},false);
    auto repeated=q;repeated.patterns[1].predicate.text=predicate(0);
    check("same-predicate",repeated,{{leaf(0,100,0),leaf(0,100,0)}},{reuse_stats?2u:4u,0,0},true);
    auto longq=q;longq.patterns.push_back(q.patterns[0]);
    check("three-patterns",longq,pair_rows,{7,0,0},true);
    auto known=q;known.patterns[0].subject={false,key(100)};
    // Keep the common variable on pattern 1, but pattern 0 is now ineligible.
    check("known-bound",known,pair_rows,{0,0,0},false);
    auto variable=q;variable.patterns[0].predicate={true,"p"};
    check("variable-predicate",variable,{{leaf(0,100,0),leaf(1,100,0)},{leaf(1,100,0),leaf(1,100,0)}},{0,0,0},false);
    auto self=q;self.patterns[0].object.text="k";self.projection={"k","r"};
    check("same-slot",self,{}, {0,0,0},false);
    auto missing=q;missing.patterns[0].predicate.text=iri("missing");
    check("missing-predicate",missing,{}, {0,0,0},false);
}
#endif
void controls(const Scene& s,const Fixture& f,const Store& st){
    auto q=make_query(0,false);auto e=expected(s);need(e.size()>10,"positive control fixture");
    auto old_route=[&](const Query& x,Strategy expected_route){auto p=st.explain(x,1);need(p.strategy==expected_route,"ineligible route unchanged");++fallback_cases;};
    Query limit=q;limit.limit=3;limit.offset=1;
    old_route(limit,Strategy::IndexedJoin);
    triplebit::QueryProfile forced;
    auto got=select(st,limit);need(got.size()==3&&got==force(st,limit,Store::JoinAlgorithm::Indexed,forced)&&std::includes(e.begin(),e.end(),got.begin(),got.end()),"limited subset matches original exact forced order");
    Query offset=q;offset.offset=1;old_route(offset,Strategy::IndexedJoin);
    got=select(st,offset);need(got.size()+1==e.size()&&got==force(st,offset,Store::JoinAlgorithm::Indexed,forced),"offset fallback");
    Query distinct=q;distinct.projection={"k"};distinct.distinct=true;old_route(distinct,Strategy::IndexedJoin);
    auto ek=expected(s,true);ek.erase(std::unique(ek.begin(),ek.end()),ek.end());need(select(st,distinct)==ek,"distinct key bag");
    Query ask=q;ask.form=Query::Form::Ask;ask.projection.clear();old_route(ask,Strategy::IndexedJoin);need(st.ask(ask),"ASK remains exact");
    Query repeated=q;repeated.patterns[1].object.text="l";repeated.projection={"k","l"};
    need(!st.explain(repeated).estimated_join&&select(st,repeated).empty(),"two shared endpoints exact fallback");++fallback_cases;
    Query self;self.projection={"k"};self.patterns={{{true,"k"},{false,predicate(0)},{true,"k"}}};old_route(self,Strategy::SerialScan);need(select(st,self).empty(),"repeated same-slot exact");
    Query missing=q;missing.patterns[0].predicate.text=iri("missing");old_route(missing,Strategy::Empty);need(select(st,missing).empty(),"unknown predicate no callback");
    Query nested=q;auto group=std::make_shared<Query::Group>();for(const auto& x:q.patterns){Query::Step stp;stp.pattern=x;group->steps.push_back(std::move(stp));}
    nested.patterns.clear();nested.group=group;old_route(nested,Strategy::Algebra);need(select(st,nested)==e,"nested BGP exact bag");
    Query order=q;Query::Expression x;x.op=Query::Expression::Op::Term;x.term={true,"l"};order.order.push_back({x,false});old_route(order,Strategy::Algebra);need(select(st,order)==e,"ORDER algebra exact bag");
    Query three=q;three.patterns.push_back(q.patterns[0]);old_route(three,Strategy::MergeJoin);need(select(st,three)==e,"three triple fallback");
    triplebit::QueryProfile parallel;need(profile(st,q,parallel,2)==e&&parallel.actual_strategy==Strategy::IndexedJoin,"two workers fallback; seed below parallel threshold");++fallback_cases;
    std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{st.select_parallel(q,[](const Store::Row&){throw std::logic_error("unexpected cancelled row");},1,stop.get_token());}catch(const std::runtime_error&){cancelled=true;}
    need(cancelled,"pre-cancelled query");++fallback_cases;

    auto dir=std::filesystem::temp_directory_path()/("triplebit-umpc-correctness-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    need(std::filesystem::create_directory(dir),"fresh scratch");
    struct Cleanup{std::filesystem::path p;~Cleanup(){std::error_code ec;std::filesystem::remove_all(p,ec);}} cleanup{dir};
    auto path=dir/"fixture.tb";build(f,0).save(path);need(Store::analyze(path)==2,"genuine disk statistics");
    auto eager_pin=Store::open(path);
    const auto analyzed_route=enabled?Strategy::MergeJoin:Strategy::IndexedJoin;
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    triplebit::detail::two_pattern_stats_reset();
#endif
    auto ep=eager_pin.explain(q);
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    need(triplebit::detail::two_pattern_stats_observed().lookups==(reuse_stats?2u:4u),"old eager analyzed lookup reuse");
#endif
    need(ep.strategy==analyzed_route&&ep.estimated_join&&select(eager_pin,q)==e,"eager current sidecar exact analyzed route");++reload_cases;
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    auto disk=Store::open_disk(path,8u*1024u*1024u);
    triplebit::detail::two_pattern_stats_reset();
    const auto disk_plan=disk.explain(q);
    need(disk_plan.strategy==Strategy::IndexedJoin&&triplebit::detail::two_pattern_stats_observed().lookups==4&&
         select(disk,q)==e,"disk analyzed original lookup count and exact fallback");
    ++fallback_cases;
#else
    auto disk=Store::open_disk(path,8u*1024u*1024u);need(disk.explain(q).strategy==Strategy::IndexedJoin&&select(disk,q)==e,"disk analyzed fallback");++fallback_cases;
#endif
    // Insert isolated unjoined subject/object; both output bag and old snapshot stay exact.
    std::istringstream ins(iri("isolated-key")+" "+predicate(0)+" "+iri("isolated-leaf")+" .\n");
    need(Store::edit_snapshot(path,ins,Store::Edit::Insert,8u*1024u*1024u)==1,"new actual disk overlay edit");
    need(std::filesystem::is_directory(path.string()+".wal"),"actual WAL directory");
    auto newer=Store::open_disk(path,8u*1024u*1024u);
    need(newer.size()==disk.size()+1&&newer.explain(q).strategy==Strategy::IndexedJoin&&select(newer,q)==e&&select(disk,q)==e,"disk overlay/new generation fallback");++fallback_cases;
    // Same immutable eager store remains analyzed. A newly replayed eager
    // generation initially has stale sidecar metadata and must fall back.
    auto stale=Store::open(path);
    need(stale.size()==eager_pin.size()+1&&stale.explain(q).strategy==Strategy::MergeJoin&&!stale.explain(q).estimated_join&&select(stale,q)==e,"stale WAL-origin eager statistics rejected");++reload_cases;
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    triplebit::detail::two_pattern_stats_reset();
    const auto stale_plan=stale.explain(q);
    need(!stale_plan.estimated_join&&triplebit::detail::two_pattern_stats_observed().lookups==0,"stale eager stats do not reuse pointers");
    triplebit::detail::two_pattern_stats_reset();
    const auto old_plan=eager_pin.explain(q);
    need(old_plan.strategy==analyzed_route&&estimated_equal(ep,old_plan)&&
         triplebit::detail::two_pattern_stats_observed().lookups==(reuse_stats?2u:4u)&&select(eager_pin,q)==e,"old immutable eager pin retains original exact stats");
    ++reload_cases;
#else
    need(eager_pin.explain(q).strategy==analyzed_route&&estimated_equal(ep,eager_pin.explain(q))&&select(eager_pin,q)==e,"old immutable eager pin retains original exact stats");++reload_cases;
#endif
    need(Store::analyze(path)==2,"reanalyze current WAL generation");
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
    auto current=Store::open(path);
    triplebit::detail::two_pattern_stats_reset();
    const auto cp=current.explain(q);
    need(triplebit::detail::two_pattern_stats_observed().lookups==(reuse_stats?2u:4u),"re-analyzed current eager generation uses current local stats");
    std::cout<<"TWO_PATTERN_STATS_RELOAD "<<reuse_stats<<' '<<(reuse_stats?2u:4u)<<" 4 0 "<<(reuse_stats?2u:4u)<<' '<<(reuse_stats?2u:4u)<<'\n';
#else
    auto current=Store::open(path);const auto cp=current.explain(q);
#endif
    need(current.size()==stale.size()&&cp.strategy==analyzed_route&&cp.estimated_join&&select(current,q)==e,"current analyzed WAL-origin eager eligible");++reload_cases;
    triplebit::Dataset dataset(build(f,0));dataset.add_graph(iri("named"),st);
    Query named=nested;auto root=std::make_shared<Query::Group>();Query::Step graph;graph.kind=Query::Step::Kind::Graph;graph.graph={false,iri("named")};graph.group=group;root->steps.push_back(std::move(graph));named.group=root;
    Rows nr;dataset.select(named,[&](const Store::Row& row){nr.emplace_back(row.begin(),row.end());});std::sort(nr.begin(),nr.end());need(nr==e&&dataset.explain(named).strategy==Strategy::Algebra,"named graph fallback");++fallback_cases;
}
}
int main(){
    try{
        const auto suite=scenes();
        for(const auto& s:suite){const auto e=expected(s);
            for(unsigned orientation=0;orientation<4;++orientation){auto f=make(s,orientation);
                for(unsigned mode=0;mode<4;++mode){auto st=build(f,mode);need(st.size()==f.triples.size(),"input RDF set cardinality");
                    for(bool reverse:{false,true})main_case(s,st,mode,orientation,reverse,e);
                    if(s.name=="one-unmatched"&&orientation==0&&mode==1)controls(s,f,st);
                }
            }
        }
#ifdef TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE
        stats_reuse_controls();
#endif
        need(route_cases==288&&changes==(enabled?48u:0u)&&fallback_cases==15&&reload_cases==4,"exact coverage inventory");
        std::cout<<"UMPC_FOCUSED_EXACT "<<enabled<<' '<<route_cases<<' '<<changes<<' '<<fallback_cases<<' '<<reload_cases<<'\n';
    }catch(const std::exception& e){std::cerr<<"UMPC_ERROR "<<e.what()<<'\n';return 1;}
}
