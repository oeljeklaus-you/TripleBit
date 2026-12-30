// Independent exact-domain incident qualification; no latency assertion.
#include <triplebit.hpp>
#include "query/domain_incident_test.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

using Store=triplebit::Store;using Query=triplebit::Query;
using Triple=std::array<std::string,3>;using Rows=std::vector<std::vector<std::string>>;
using S=triplebit::detail::DomainIncidentStage;
#ifdef TRIPLEBIT_EXPERIMENTAL_LAZY_INCIDENT_MEMBERSHIP
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
void require(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string id(const char* p,unsigned n){return std::string("<urn:")+p+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream s(q);return triplebit::parse_query(s);}
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
thread_local std::array<std::size_t,static_cast<unsigned>(S::LegacyRow)+1> counts{};
thread_local std::stop_source* cancel_probe=nullptr;
thread_local S cancel_stage=S::ProbeLookup;
std::size_t c(S stage){return counts.at(static_cast<unsigned>(stage));}
struct Hook{
    decltype(triplebit::detail::domain_incident_test_hook) old;
    Hook():old(triplebit::detail::domain_incident_test_hook){
        counts.fill(0);
        triplebit::detail::domain_incident_test_hook=[](S s,std::size_t n){
            counts.at(static_cast<unsigned>(s))+=n;
            if(cancel_probe&&s==cancel_stage)cancel_probe->request_stop();
        };
    }
    ~Hook(){triplebit::detail::domain_incident_test_hook=old;cancel_probe=nullptr;cancel_stage=S::ProbeLookup;}
};
#endif
struct Fixture{
    explicit Fixture(bool reverse):incoming(reverse){}
    bool incoming;
    std::set<Triple> triples;
    std::string input;
    std::set<std::string> as,bs;
    std::set<std::pair<std::string,std::string>> edges;
    void add(std::string a,std::string p,std::string b){
        if(triples.insert({a,p,b}).second)input+=a+" "+p+" "+b+" .\n";
    }
    void edge(const std::string& a,const std::string& b){
        edges.emplace(a,b);
        if(incoming)add(a,"<urn:join>",b);else add(b,"<urn:join>",a);
    }
    std::string query()const{
        return std::string("SELECT ?a { ?a <urn:a-seed> <urn:yes> . ?b <urn:b-seed> <urn:yes> . ")+
            (incoming?"?a <urn:join> ?b }":"?b <urn:join> ?a }");
    }
    Rows expected()const{
        Rows result;for(const auto& [a,b]:edges)if(as.contains(a)&&bs.contains(b))result.push_back({a});
        std::sort(result.begin(),result.end());return result;
    }
};
enum class Shape{Probe,Seed,Missing,SplitLate,SplitAbsent};
Fixture make_fixture(bool incoming,Shape shape){
    Fixture f{incoming};
    const bool split=shape==Shape::SplitLate||shape==Shape::SplitAbsent;
    // B IDs first; outside IDs preceding the true A IDs make the split
    // key's only late witness genuinely follow 1500 rejected candidates.
    for(unsigned j=0;j<128;++j)f.add(id("b",j),"<urn:id-seed>","<urn:dummy>");
    if(split)for(unsigned j=0;j<1500;++j)f.add(id("outside",j),"<urn:id-seed>","<urn:dummy>");
    for(unsigned j=0;j<8;++j){auto a=id("a",j);f.as.insert(a);f.add(a,"<urn:a-seed>","<urn:yes>");}
    auto nseed=shape==Shape::Seed?128u:64u;
    for(unsigned j=0;j<nseed;++j){auto b=id("b",j);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");}
    auto njoin=shape==Shape::Seed?64u:128u;
    for(unsigned j=0;j<njoin;++j){
        if((shape==Shape::Missing&&j<8)||(split&&j==0))continue;
        f.edge(j<64&&j%2==0?id("a",(j/2)%8):"<urn:outsider>",id("b",j));
    }
    if(split){
        for(unsigned j=0;j<1500;++j)f.edge(id("outside",j),id("b",0));
        if(shape==Shape::SplitLate)f.edge(id("a",0),id("b",0));
    }
    return f;
}
void shape_check(bool incoming,Shape shape){
    auto f=make_fixture(incoming,shape);std::istringstream in(f.input);const auto store=Store::build(in);
    auto q=parse(f.query());Rows rows;
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
    Hook hook;
#endif
    const auto profile=store.profile_runtime(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
    std::sort(rows.begin(),rows.end());
    require(rows==f.expected()&&profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,
            "normal exact independent projected multiset and semijoin");
    const unsigned expected_rows=shape==Shape::Missing?28:shape==Shape::SplitAbsent?31:32;
    require(rows.size()==expected_rows,"exact structured fixture cardinality");
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
    const bool seed=shape==Shape::Seed;
    const unsigned target=shape==Shape::Missing?56:shape==Shape::SplitLate?1564:shape==Shape::SplitAbsent?1563:64;
    require(c(S::SeedMembership)==(seed?64:0)&&c(S::ProbeMembership)==(seed?0:target),
            "exact opposite-domain membership comparisons unchanged");
    require(c(S::SeedLookup)==(seed?(enabled?1:64):0),
            "seed actual lazy map lookup count");
    require(c(S::ProbeLookup)==(enabled?(seed?1:2):(seed?8:8+target)),
            "probe actual lazy map lookup count");
    require(c(S::SeedFastRow)==(enabled&&seed?64:0)&&c(S::SeedReuse)==(enabled&&seed?63:0),
            "seed exact reusable incident rows");
    require(c(S::ProbeFastRow)==(enabled?(seed?8:8+target):0)&&
            c(S::ProbeReuse)==(enabled?(seed?7:6+target):0),
            "probe exact reusable incident rows");
    std::uint64_t decoded=0;for(const auto& p:profile.patterns)decoded+=p.reduction.decoded_bytes;
    require(decoded>0,"actual compressed reduction work retained");
    std::cout<<"shape "<<static_cast<unsigned>(shape)<<" orientation "<<incoming<<" rows "<<rows.size()
      <<" seed_lookup "<<c(S::SeedLookup)<<" probe_lookup "<<c(S::ProbeLookup)
      <<" seed_membership "<<c(S::SeedMembership)<<" probe_membership "<<c(S::ProbeMembership)
      <<" seed_reuse "<<c(S::SeedReuse)<<" probe_reuse "<<c(S::ProbeReuse)
      <<" seed_fast "<<c(S::SeedFastRow)<<" probe_fast "<<c(S::ProbeFastRow)
      <<" reduction_bytes "<<decoded<<"\n";
#endif
}
// Independent tiny BGP oracle includes exact repeated-slot equality and bag.
Rows oracle(const std::set<Triple>& triples,const Query& q){
    using Binding=std::map<std::string,std::string>;
    std::vector<Binding> states(1);
    for(const auto& p:q.patterns){
        std::vector<Binding> next;const std::array terms{p.subject,p.predicate,p.object};
        for(const auto& b:states)for(const auto& t:triples){
            auto copy=b;bool good=true;
            for(unsigned i=0;i<3;++i){
                if(!terms[i].variable)good=good&&terms[i].text==t[i];
                else{auto [pos,inserted]=copy.emplace(terms[i].text,t[i]);good=good&&(inserted||pos->second==t[i]);}
                if(!good)break;
            }
            if(good)next.push_back(std::move(copy));
        }
        states=std::move(next);
    }
    Rows result;
    for(const auto& b:states){auto& r=result.emplace_back();for(const auto& x:q.projection)r.push_back(b.at(x));}
    std::sort(result.begin(),result.end());return result;
}
void tiny_check(bool present){
    Fixture f{true};f.add("<urn:x>","<urn:seed>","<urn:yes>");
    f.add(present?"<urn:x>":"<urn:z>","<urn:join>","<urn:y>");
    f.add("<urn:z>","<urn:join>","<urn:z>");
    std::istringstream in(f.input);const auto store=Store::build(in);
    auto q=parse("SELECT ?x { ?x <urn:seed> <urn:yes> . ?x <urn:join> ?y }");Rows rows;
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
    Hook hook;
#endif
    store.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
    std::sort(rows.begin(),rows.end());require(rows==oracle(f.triples,q)&&rows.size()==(present?1u:0u),"one/zero actual witness bag");
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
    require(c(S::ProbeLookup)==(present?1u:0u)&&c(S::ProbeMembership)==0&&c(S::ProbeReuse)==0&&
        c(S::ProbeFastRow)==(present&&enabled?1u:0u),"one/zero lookup no structural regression");
    std::cout<<"tiny "<<present<<" rows "<<rows.size()<<" lookup "<<c(S::ProbeLookup)
      <<" membership "<<c(S::ProbeMembership)<<" reuse "<<c(S::ProbeReuse)<<" fast "<<c(S::ProbeFastRow)<<"\n";
#endif
}
void fallback_check(const Store& store,const Fixture& f,const std::string& text,bool disk=false){
    Query q=parse(text);Rows rows;
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
    Hook hook;
#endif
    auto emit=[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());};
    if(disk)store.profile_runtime(q,emit);else store.profile_join(q,Store::JoinAlgorithm::Candidate,emit);
    std::sort(rows.begin(),rows.end());require(rows==oracle(f.triples,q),"exact negative-shape/disk bag");
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
    require(c(S::SeedFastRow)==0&&c(S::ProbeFastRow)==0&&c(S::SeedReuse)==0&&c(S::ProbeReuse)==0,
            "nonadmitted shape keeps legacy matcher");
#endif
}
int main(){
    try{
        for(bool incoming:{false,true})for(auto shape:{Shape::Probe,Shape::Seed,Shape::Missing,Shape::SplitLate,Shape::SplitAbsent})
            shape_check(incoming,shape);
        tiny_check(false);tiny_check(true);
        Fixture f{false};
        for(unsigned i=0;i<8;++i){
            auto b=id("b",i);f.add(b,"<urn:b-seed>","<urn:yes>");
            f.edge(id("a",i%2),b);if(i%3==0)f.add(b,"<urn:join>",b);
        }
        for(unsigned i=0;i<2;++i)f.add(id("a",i),"<urn:a-seed>","<urn:yes>");
        std::istringstream in(f.input);const auto store=Store::build(in);
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> <urn:a0> }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> ?b }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b ?p ?a }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:missing> ?a }");
        struct Temp{
            std::filesystem::path p;
            Temp(){auto root=std::filesystem::temp_directory_path();std::random_device rd;
                for(unsigned i=0;i<16;++i){auto t=root/("triplebit-lim-audit-"+std::to_string(rd())+"-"+std::to_string(i));
                    if(std::filesystem::create_directory(t)){p=std::move(t);return;}}
                throw std::runtime_error("scratch directory creation");}
            ~Temp(){std::error_code e;std::filesystem::remove_all(p,e);}
        } temp;
        auto path=temp.p/"graph.tb";store.save(path);
        std::istringstream change("<urn:b0> <urn:join> <urn:a1> .\n");
        require(Store::edit_snapshot(path,change,Store::Edit::Insert,64*1024*1024)==1,"actual overlay insertion");
        f.add("<urn:b0>","<urn:join>","<urn:a1>");
        const auto disk=Store::open_disk(path,64*1024*1024);
        fallback_check(disk,f,f.query(),true);
        auto positive=make_fixture(false,Shape::Probe);std::istringstream data(positive.input);const auto graph=Store::build(data);
        const auto q=parse(positive.query());
        auto check_cancel=[&](std::stop_source& token){
            bool cancelled=false;std::size_t emitted=0;
            try{graph.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++emitted;},token.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&emitted==0,"cancellation before output");
        };
        std::stop_source before;before.request_stop();check_cancel(before);
#ifdef TRIPLEBIT_DOMAIN_INCIDENT_WORK_COUNTERS
        {
            Hook hook;std::stop_source during;cancel_probe=&during;cancel_stage=S::ProbeLookup;check_cancel(during);
            require(c(S::ProbeLookup)==1,"same lookup-boundary cancellation");
        }
        if(enabled){
            Hook hook;std::stop_source during;cancel_probe=&during;cancel_stage=S::ProbeReuse;check_cancel(during);
            require(c(S::ProbeReuse)==1,"lazy reuse-boundary cancellation");
        }
#endif
        std::cout<<"domain-incident exact qualification passed (no latency assertion)\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
