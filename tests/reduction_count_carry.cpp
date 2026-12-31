// Source-only logical qualification: exact natural resident query and fallback controls.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
#include "query/reduction_count_carry_test.hpp"
#endif
#include <array>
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
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
struct Counts{
    std::uint64_t admissions=0,reduction=0,visits=0,unbound=0,hits=0,bound=0,reduction_sequence=14695981039346656037ULL,sequence=14695981039346656037ULL;
    bool operator==(const Counts&)const=default;
};
constexpr bool enabled=
#ifdef TRIPLEBIT_EXPERIMENTAL_REDUCTION_COUNT_CARRY
true;
#else
false;
#endif
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
void reset(){
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
    triplebit::detail::rcc_reset();
#endif
}
Counts counts(){
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
    const auto c=triplebit::detail::rcc_counts();
    return {c.admissions,c.reduction_lookups,c.visits,c.unbound_lookups,c.carried,c.bound_lookups,c.reduction_sequence,c.sequence};
#else
    return {};
#endif
}
void reduce_observe(Counts& c,std::size_t i,std::uint64_t n){
    ++c.reduction;
    for(auto v:{std::uint64_t(i),n}){c.reduction_sequence^=v;c.reduction_sequence*=1099511628211ULL;}
}
void observe(Counts& c,std::size_t i,std::uint64_t n,unsigned bound,bool hit){
    ++c.visits;
    if(bound==1){if(hit)++c.hits;else ++c.unbound;}
    else ++c.bound;
    for(auto v:{std::uint64_t(i),n,std::uint64_t(bound)}){
        c.sequence^=v;c.sequence*=1099511628211ULL;
    }
}
void check_counts(const Counts& expected){
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
    need(counts()==expected,"exact RCC candidate ordering/estimate counters");
#else
    (void)expected;
#endif
}
std::string vertex(std::size_t layer,std::size_t lane=0){
    return "<urn:upc:v:"+std::to_string(layer)+":"+std::to_string(lane)+">";
}
std::string predicate(std::size_t i){return "<urn:upc:p:"+std::to_string(i)+">";}
std::string var(std::size_t i){return "v"+std::to_string(i);}
void triple(std::string& data,const std::string& s,const std::string& p,const std::string& o){
    data+=s+" "+p+" "+o+" .\n";
}
struct Chain {
    std::size_t k,width;
    bool dense,skew;
    std::string data;
    Query q;
    explicit Chain(std::size_t n,std::size_t w=1,bool d=false,bool s=false):k(n),width(w),dense(d),skew(s){
        for(std::size_t i=0;i<k;++i){
            q.patterns.push_back({{true,var(i)},{false,predicate(i)},{true,var(i+1)}});
            for(std::size_t a=0;a<width;++a){
                if(dense)for(std::size_t b=0;b<width;++b)triple(data,vertex(i,a),predicate(i),vertex(i+1,b));
                else triple(data,vertex(i,a),predicate(i),vertex(i+1,a));
            }
        }
        if(skew)for(std::size_t i=1;i<32;++i)
            triple(data,"<urn:upc:dead-s:"+std::to_string(i)+">",predicate(0),"<urn:upc:dead-o:"+std::to_string(i)+">");
        // Full projection for the branching dense witness; endpoint order
        // and duplicate projection witness for long and skew cases.
        if(dense)for(std::size_t i=0;i<=k;++i)q.projection.push_back(var(i));
        else q.projection={var(k),var(0),var(0)};
    }
    Store build()const{std::istringstream in(data);return Store::build(in);}
    Rows expected()const{
        Rows r;
        if(!dense){
            for(std::size_t j=0;j<width;++j)r.push_back({vertex(k,j),vertex(0,j),vertex(0,j)});
            return r;
        }
        need(width==2&&k==8,"bounded dense fixture");
        for(std::size_t mask=0;mask<(std::size_t{1}<<(k+1));++mask){
            std::vector<std::string> row;
            for(std::size_t i=0;i<=k;++i)row.push_back(vertex(i,(mask>>(k-i))&1));
            r.push_back(std::move(row));
        }
        return r;
    }
    Counts expected_counts(bool forced_seed=false)const{
        Counts out;
        if(k<8||k>32)return out;
        out.admissions=1;
        for(std::size_t i=0;i<k;++i)reduce_observe(out,i,skew&&i==0?32U:dense?width*width:width);
        // Closed fixture-specific depth schedule. No product lookup or
        // query planner in the oracle. p1 seeds the skew chain; all other
        // fixtures seed p0 then grow strictly in ordinal order.
        std::vector<bool> chosen(k);
        std::vector<bool> bound_vertices(k+1);
        auto walk=[&](auto&& self,std::size_t depth)->void{
            if(depth==k)return;
            const auto chosen_i=skew&&depth<2?1-depth:depth;
            if(!forced_seed||depth!=0)for(std::size_t i=0;i<k;++i){
                if(chosen[i])continue;
                const auto b=1U+unsigned(bound_vertices[i])+unsigned(bound_vertices[i+1]);
                const auto n=b==1?(skew&&i==0?32U:dense?width*width:width):(dense?width:1U);
                const bool hit=enabled&&b==1;
                observe(out,i,n,b,hit);
            }
            const bool old_s=bound_vertices[chosen_i],old_o=bound_vertices[chosen_i+1];
            chosen[chosen_i]=true;bound_vertices[chosen_i]=bound_vertices[chosen_i+1]=true;
            const auto children=depth==0?(dense?width*width:width):(dense?width:1U);
            for(std::size_t i=0;i<children;++i)self(self,depth+1);
            chosen[chosen_i]=false;bound_vertices[chosen_i]=old_s;bound_vertices[chosen_i+1]=old_o;
        };
        walk(walk,0);
        return out;
    }
};
Rows run(const Store& store,const Query& q,std::size_t workers=1){
    Rows r;
    store.select_parallel(q,[&](const Store::Row& row){r.emplace_back(row.begin(),row.end());},workers);
    return r;
}
std::uint64_t digest(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto put=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){for(const auto& col:row){for(unsigned char ch:col)put(ch);put(0);}put(255);}
    return h;
}
void check_chain(const Chain& c,const Store& store,bool analyzed=false){
    const auto plan=store.explain(c.q);
    // The two-pattern chain shares v1 across every pattern and has equal bucket counts.
    // It is a natural MergeJoin control, not a no-hub SemiJoin.
    const auto expected_strategy=c.k==2?Strategy::MergeJoin:Strategy::SemiJoin;
    need(plan.strategy==expected_strategy&&plan.workers==1,"actual natural resident chain strategy");
    if(analyzed){
        need(plan.estimated_join&&plan.estimated_join->first==0&&plan.estimated_join->second==1&&plan.estimated_join->rows==1&&plan.first_pattern==0,"actual analyzed fixed chain seed");
        need(plan.patterns.size()==c.k,"actual analyzed pattern inventory");
        for(const auto& p:plan.patterns)need(p.subjects&&p.objects&&p.subjects->distinct==1&&p.subjects->peak==1&&p.objects->distinct==1&&p.objects->peak==1,"actual resident analyzed endpoint stats");
    }else need(!plan.estimated_join,"actual ordinary no-stats fixture");
    reset();
    const auto actual=run(store,c.q);
    need(actual==c.expected(),"exact ordered resident chain output");
    check_counts(c.expected_counts(analyzed));
    const auto n=counts();
    std::cout<<"RCC_CHAIN "<<c.k<<' '<<c.width<<' '<<c.dense<<' '<<c.skew<<' '<<analyzed<<' '<<actual.size()<<' '<<digest(actual)
             <<' '<<n.admissions<<' '<<n.reduction<<' '<<n.visits<<' '<<n.unbound<<' '<<n.hits<<' '<<n.bound<<' '<<n.reduction_sequence<<' '<<n.sequence<<'\n';
}
void check_chain(const Chain& c){check_chain(c,c.build());}
struct Temp {
    std::filesystem::path root=std::filesystem::temp_directory_path()/
        ("triplebit-upc-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    Temp(){need(std::filesystem::create_directory(root),"owned isolated temp");}
    ~Temp(){std::error_code ec;std::filesystem::remove_all(root,ec);}
};
void analyzed_reload(){
    const Chain c(16);
    Temp temp;const auto path=temp.root/"analyzed.tb";
    c.build().save(path);
    need(Store::analyze(path)==c.k,"actual persisted analyze inventory");
    const auto store=Store::open(path);
    check_chain(c,store,true);
}
void fallback_and_lifetime(){
    const Chain c(8);
    auto store=c.build();
    auto q=c.q;
    auto fallback=[&](const Query& v,const Rows& expected){
        reset();need(run(store,v)==expected,"exact fallback");check_counts({});
    };
    q.distinct=true;fallback(q,c.expected());
    q=c.q;q.limit=1;fallback(q,c.expected());
    q=c.q;q.limit=0;fallback(q,{});
    q=c.q;q.offset=1;fallback(q,{});
    q=c.q;q.patterns[0].predicate={false,"<urn:upc:missing>"};fallback(q,{});
    q=c.q;q.patterns[0].subject={false,vertex(0)};q.projection={var(8)};
    fallback(q,{{vertex(8)}});
    q=c.q;q.patterns[0].object=q.patterns[0].subject;fallback(q,{});
    q=c.q;q.patterns[0].predicate={true,"p"};fallback(q,c.expected());
    q=c.q;
    reset();need(run(store,q,2)==c.expected(),"requested parallel fallback");check_counts({});
    reset();need(store.explain(q).strategy==Strategy::SemiJoin,"plan fallback");check_counts({});
    reset();Rows prof;store.profile(q,[&](const Store::Row& row){prof.emplace_back(row.begin(),row.end());});
    need(prof==c.expected(),"profile fallback exact");check_counts({});
    reset();prof.clear();store.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const Store::Row& row){prof.emplace_back(row.begin(),row.end());});
    need(prof==c.expected(),"forced profile fallback");check_counts({});
    q=c.q;q.form=Query::Form::Ask;
    reset();need(store.ask(q),"ASK fallback");check_counts({});
    const std::string body="?v0 <urn:upc:p:0> ?v1 . ?v1 <urn:upc:p:1> ?v2 . ?v2 <urn:upc:p:2> ?v3 . ?v3 <urn:upc:p:3> ?v4 . ?v4 <urn:upc:p:4> ?v5 . ?v5 <urn:upc:p:5> ?v6 . ?v6 <urn:upc:p:6> ?v7 . ?v7 <urn:upc:p:7> ?v8 . ";
    std::istringstream algebra("SELECT ?v8 WHERE { "+body+"FILTER (?v0 = <urn:upc:v:0:0>) }");
    fallback(triplebit::parse_query(algebra),{{vertex(8)}});
    std::istringstream ordered("SELECT ?v8 WHERE { "+body+"} ORDER BY ?v8");
    fallback(triplebit::parse_query(ordered),{{vertex(8)}});
    q=c.q;
    // Literal known as a term but never a predicate; reduction rejects
    // before choose_pattern, no false positive or cached zero side effect.
    std::string zero_data=c.data;triple(zero_data,vertex(0),predicate(0),"<urn:upc:no-bucket>");
    std::istringstream zi(zero_data);const auto known=Store::build(zi);
    q.patterns[0].predicate={false,"<urn:upc:no-bucket>"};
    reset();need(run(known,q).empty(),"known predicate with no bucket");
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
    Counts no_bucket;no_bucket.admissions=1;reduce_observe(no_bucket,0,0);check_counts(no_bucket);
#endif
    // Known empty bucket at last pattern means all prior counts paid but no join.
    q=c.q;q.patterns.back().predicate={false,"<urn:upc:no-bucket>"};
    reset();need(run(known,q).empty(),"last known predicate with no bucket");
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
    Counts late_zero;late_zero.admissions=1;
    for(std::size_t i=0;i<c.k;++i)reduce_observe(late_zero,i,i+1==c.k?0U:(i==0?2U:1U));
    check_counts(late_zero);
#endif
    q=c.q;
    std::stop_source stop;stop.request_stop();
    reset();bool cancelled=false;
    try{store.select_parallel(q,[](const Store::Row&){throw std::logic_error("emitted after cancellation");},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    need(cancelled,"pre-cancel exact");check_counts({});
    // Real mid-callback cancellation, no cache reuse beyond this call.
    std::stop_source during;std::size_t emitted=0;cancelled=false;
    const Chain dense(8,2,true);auto ds=dense.build();reset();
    try{ds.select_parallel(dense.q,[&](const Store::Row&){++emitted;during.request_stop();},1,during.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    need(cancelled&&emitted==1,"callback stop exact");
#ifdef TRIPLEBIT_TEST_REDUCTION_COUNT_CARRY
    {const auto n=counts();const auto expected=dense.expected_counts();need(n.admissions==1&&n.reduction==dense.k&&n.reduction_sequence==expected.reduction_sequence&&n.visits>0&&(enabled?n.unbound==0:n.hits==0),"callback stop carried reduction before choose");}
#endif
    // Old immutable pin remains correct after a staged new generation.
    std::string ins="INSERT DATA { ";for(std::size_t i=0;i<c.k;++i)
        triple(ins,vertex(i,1),predicate(i),vertex(i+1,1));
    ins+=" }";
    std::istringstream request(ins);
    const auto staged=triplebit::experimental::MemorySession::stage(store,request,{});
    reset();need(run(store,c.q)==c.expected(),"old immutable graph exact");check_counts(c.expected_counts());
    const Chain twice(8,2);
    reset();need(run(staged.store,c.q)==twice.expected(),"new immutable graph exact");check_counts(twice.expected_counts());
    Temp temp;const auto path=temp.root/"graph.tb";store.save(path);
    {
        const auto disk=Store::open_disk(path,1U<<20);
        reset();need(run(disk,c.q)==c.expected(),"disk exact fallback");check_counts({});
    }
    // A WAL mutation is independently verified through a fresh disk view.
    std::istringstream append(ins);Store::sparql_update(path,append,1U<<20);
    auto wal=Store::open_disk(path,1U<<20);
    reset();need(run(wal,c.q)==twice.expected(),"WAL exact fallback");check_counts({});
    // Merge star and skewed indexed star never enter this memo.
    for(bool skew:{false,true}){
        Query star;std::string data;
        for(std::size_t i=0;i<8;++i){
            star.patterns.push_back({{true,"h"},{false,predicate(i)},{true,var(i+1)}});
            triple(data,vertex(0),predicate(i),vertex(i+1));
        }
        if(skew)for(std::size_t i=1;i<32;++i)
            triple(data,"<urn:upc:star-dead:"+std::to_string(i)+">",predicate(0),vertex(1));
        star.projection={"h"};std::istringstream input(data);auto ss=Store::build(input);
        need(ss.explain(star).strategy==(skew?Strategy::IndexedJoin:Strategy::MergeJoin),"actual star strategy");
        reset();need(run(ss,star)==Rows{{vertex(0)}},"exact star fallback");check_counts({});
    }
    std::cout<<"RCC_FALLBACKS_AND_PIN_PASS\n";
}
}
int main(){
    for(std::size_t k:{2U,7U,8U,16U,32U,33U})check_chain(Chain(k));
    check_chain(Chain(8,2));check_chain(Chain(8,2,true));check_chain(Chain(32,1,false,true));
    analyzed_reload();
    fallback_and_lifetime();
}
