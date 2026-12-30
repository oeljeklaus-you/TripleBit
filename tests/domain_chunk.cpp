// Static qualification draft for immutable-memory Domain-Chunk Coalescing.
// Native correctness execution is a separate approved CI stage.
#include <triplebit.hpp>
#include "storage/domain_chunk_test.hpp"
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
using S=triplebit::detail::DomainChunkStage;
#if !defined(TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK)
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
#if !defined(TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK) && defined(TRIPLEBIT_EXPERIMENTAL_DCC_RESIDUAL_WITNESS)
constexpr bool residual_enabled=true;
#else
constexpr bool residual_enabled=false;
#endif
void require(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string id(const char* p,unsigned n){return std::string("<urn:")+p+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream s(q);return triplebit::parse_query(s);}
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
thread_local std::array<std::size_t,static_cast<unsigned>(S::ResidualWitnessChecks)+1> counters{};
thread_local std::stop_source* cancel_probe=nullptr;
thread_local S cancel_stage=S::PlanningLookup;
std::size_t c(S stage){return counters.at(static_cast<unsigned>(stage));}
struct Hook{
    decltype(triplebit::detail::domain_chunk_test_hook) old;
    Hook():old(triplebit::detail::domain_chunk_test_hook){
        counters.fill(0);
        triplebit::detail::domain_chunk_test_hook=[](S stage,std::size_t count){
            counters.at(static_cast<unsigned>(stage))+=count;
            if(cancel_probe&&stage==cancel_stage)cancel_probe->request_stop();
        };
    }
    ~Hook(){triplebit::detail::domain_chunk_test_hook=old;cancel_probe=nullptr;cancel_stage=S::PlanningLookup;}
};
void no_coalesced(){
    require(c(S::AdmittedCluster)==0&&c(S::SequentialDecodeRows)==0&&c(S::WitnessChecks)==0,"no coalesced path");
}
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
        std::sort(result.begin(),result.end());return result; // projection multiplicity preserved
    }
};
enum class Shape{Cluster,Sparse,Broad,Boundary};
Fixture make_fixture(bool incoming,Shape shape,bool omit_some_sparse_candidates=false,bool split_absent=false){
    Fixture f{incoming};
    unsigned nblocks=shape==Shape::Cluster?16:shape==Shape::Sparse?8:shape==Shape::Broad?4:2;
    const auto n=nblocks*1024;
    // Reserve B endpoint IDs in exactly ascending input order. Predicate and
    // dummy IDs only interrupt the first insertion, not B key ordering.
    for(unsigned j=0;j<n;++j)f.add(id("b",j),"<urn:id-seed>","<urn:dummy>");
    // A split-boundary B hub has over one block of false witnesses before
    // its late true witness. Intern outside IDs before the eight true A IDs.
    if(shape==Shape::Boundary)for(unsigned j=0;j<1500;++j)
        f.add(id("outside",j),"<urn:id-seed>","<urn:dummy>");
    for(unsigned j=0;j<8;++j){
        auto a=id("a",j);f.as.insert(a);f.add(a,"<urn:a-seed>","<urn:yes>");
    }
    for(unsigned j=0;j<n;++j){
        auto b=id("b",j);
        if(omit_some_sparse_candidates&&shape==Shape::Sparse&&j%1024==100)continue;
        f.edge(j%2==0&&!(shape==Shape::Boundary&&j==0)?id("a",(j/2)%8):"<urn:outsider>",b);
    }
    if(shape==Shape::Boundary){
        for(unsigned j=0;j<1500;++j)f.edge(id("outside",j),id("b",0));
        if(!split_absent)f.edge(id("a",0),id("b",0));
    }
    const auto candidate=[&](unsigned i){auto b=id("b",i);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");};
    for(unsigned j=0;j<nblocks;++j){
        if(shape==Shape::Cluster)for(unsigned k=128;k<256;++k)candidate(j*1024+k);
        if(shape==Shape::Sparse)for(unsigned k=0;k<8;++k)candidate(j*1024+100+64*k);
        if(shape==Shape::Broad)for(unsigned k=0;k<16;++k)candidate(j*1024+16+63*k);
    }
    if(shape==Shape::Boundary){candidate(0);for(unsigned j=20;j<83;++j)candidate(j);}
    return f;
}
void shape_check(bool incoming,Shape shape){
    const auto f=make_fixture(incoming,shape);std::istringstream input(f.input);const auto store=Store::build(input);
    const auto query=parse(f.query());Rows result;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    Hook hook;
#endif
    const auto profile=store.profile_runtime(query,[&](const Store::Row& r){result.emplace_back(r.begin(),r.end());});
    std::sort(result.begin(),result.end());
    require(result==f.expected(),"exact independent RDF projection bag");
    require(profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,"normal current-code SemiJoin entry");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    if(!enabled){
        no_coalesced();require(c(S::DomainCandidates)==0&&c(S::PlanningLookup)==0&&c(S::BoundarySeekRows)==0,
            "candidate disabled zero branch");
        require(c(S::PointProbe)==8+f.bs.size(),"exact baseline point probe count");
    }else if(shape==Shape::Cluster){
        require(c(S::AdmittedCluster)==2048&&c(S::PlanningLookup)==16,"exact sixteen dense interior clusters");
        require(c(S::PointProbe)==8&&c(S::SequentialDecodeRows)>0&&c(S::WitnessChecks)>0,
                "exact elimination of target repeated probes");
    }else if(shape==Shape::Sparse||shape==Shape::Broad){
        no_coalesced();require(c(S::PointProbe)==8+(residual_enabled?0:f.bs.size())&&c(S::PlanningLookup)<=f.bs.size()/8,
                "bounded adverse planning with original point probes");
        if(shape==Shape::Broad)require(c(S::RejectedCluster)==f.bs.size(),"exact broad-span rejection");
    }else{
        require(residual_enabled ? c(S::PointProbe)==8 : c(S::PointProbe)>=9,"boundary/split-key exact witness fallback");
    }
    if(!residual_enabled || shape==Shape::Cluster) {
        require(c(S::ResidualCandidates)==0&&c(S::ResidualChunkLookup)==0&&
                c(S::ResidualBlockReuse)==0&&c(S::ResidualAnchorDecode)==0&&
                c(S::ResidualSequentialDecode)==0&&c(S::ResidualWitnessChecks)==0,
                "zero residual work for disabled or fully coalesced domain");
    } else if(shape==Shape::Sparse) {
        require(c(S::ResidualCandidates)==64&&c(S::ResidualChunkLookup)==8&&
                c(S::ResidualBlockReuse)==56&&c(S::ResidualAnchorDecode)==448&&
                c(S::ResidualSequentialDecode)==320&&c(S::ResidualWitnessChecks)==64,
                "exact sparse residual learned ranges and single-pass decode");
    } else if(shape==Shape::Broad) {
        require(c(S::ResidualCandidates)==64&&c(S::ResidualChunkLookup)==4&&
                c(S::ResidualBlockReuse)==60&&c(S::ResidualAnchorDecode)==448&&
                c(S::ResidualSequentialDecode)==384&&c(S::ResidualWitnessChecks)==64,
                "exact broad residual ranges and single-pass decode");
    } else {
        require(c(S::ResidualCandidates)==1&&c(S::ResidualChunkLookup)==1&&
                c(S::ResidualBlockReuse)==0&&c(S::ResidualWitnessChecks)>1024&&
                c(S::ResidualWitnessChecks)<=1502,
                "split key exact complete overlapping block witness");
    }
    if(shape==Shape::Cluster||shape==Shape::Sparse){
        require(c(S::LearnedRangeLookup)>0,"actual fitted ID-Chunk index was used, not raw headers");
    }
    std::uint64_t reduction_bytes=0;
    for(const auto& p:profile.patterns)reduction_bytes+=p.reduction.decoded_bytes;
    std::cout<<"shape "<<static_cast<int>(shape)<<" orientation "<<incoming<<" rows "<<result.size()
             <<" points "<<c(S::PointProbe)<<" range "<<c(S::ChunkRangeLookup)<<" learned "<<c(S::LearnedRangeLookup)
             <<" raw "<<c(S::HeaderRangeLookup)<<" boundary_decodes "<<c(S::BoundarySeekRows)
             <<" sequential_decodes "<<c(S::SequentialDecodeRows)<<" witnesses "<<c(S::WitnessChecks)
             <<" admitted "<<c(S::AdmittedCluster)<<" rejected "<<c(S::RejectedCluster)
             <<" residual_keys "<<c(S::ResidualCandidates)<<" residual_range "<<c(S::ResidualChunkLookup)
             <<" residual_reuse "<<c(S::ResidualBlockReuse)<<" residual_anchor "<<c(S::ResidualAnchorDecode)
             <<" residual_decode "<<c(S::ResidualSequentialDecode)<<" residual_witness "<<c(S::ResidualWitnessChecks)
             <<" reduction_bytes "<<reduction_bytes<<"\n";
#endif
}
void missing_sparse_check(bool incoming){
    const auto f=make_fixture(incoming,Shape::Sparse,true);
    std::istringstream input(f.input);const auto store=Store::build(input);
    const auto q=parse(f.query());Rows rows;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    Hook hook;
#endif
    auto profile=store.profile_runtime(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
    std::sort(rows.begin(),rows.end());
    require(rows==f.expected()&&rows.size()==56&&profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,
            "exact sparse missing-key bag in both orientations");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    no_coalesced();
    if(residual_enabled){
        require(c(S::ResidualCandidates)==64&&c(S::ResidualWitnessChecks)==56&&
                c(S::PointProbe)==8&&c(S::ResidualChunkLookup)+c(S::ResidualBlockReuse)==64,
                "exact missing and present witness decisions");
    }else require(c(S::ResidualCandidates)==0&&c(S::PointProbe)==72,"original missing-key point fallback");
    std::cout<<"missing orientation "<<incoming<<" rows "<<rows.size()<<" residual_keys "<<c(S::ResidualCandidates)
             <<" residual_witness "<<c(S::ResidualWitnessChecks)<<" points "<<c(S::PointProbe)<<"\n";
#endif
}
void split_absent_check(bool incoming){
    const auto f=make_fixture(incoming,Shape::Boundary,false,true);
    std::istringstream input(f.input);const auto store=Store::build(input);const auto q=parse(f.query());Rows rows;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    Hook hook;
#endif
    auto profile=store.profile_runtime(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
    std::sort(rows.begin(),rows.end());
    require(rows==f.expected()&&rows.size()==32&&profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,
            "exact split absence across all continuation blocks");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    if(residual_enabled){
        require(c(S::ResidualCandidates)==1&&c(S::ResidualChunkLookup)==1&&c(S::ResidualBlockReuse)==0&&
                c(S::ResidualWitnessChecks)==1501&&c(S::PointProbe)==8,
                "split absent witness examined every exact candidate-key row");
    }else require(c(S::ResidualCandidates)==0&&c(S::PointProbe)>=9,"original split absence point fallback");
    std::cout<<"split_absent orientation "<<incoming<<" rows "<<rows.size()<<" residual_keys "<<c(S::ResidualCandidates)
             <<" residual_witness "<<c(S::ResidualWitnessChecks)<<" points "<<c(S::PointProbe)<<"\n";
#endif
}
// Independent brute-force BGP oracle only for tiny fallback fixtures.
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
void fallback_check(const Store& store,const Fixture& f,const std::string& text,bool disk=false){
    Query q=parse(text);Rows rows;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    Hook hook;
#endif
    auto emit=[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());};
    if(disk)store.profile_runtime(q,emit);else store.profile_join(q,Store::JoinAlgorithm::Candidate,emit);
    std::sort(rows.begin(),rows.end());require(rows==oracle(f.triples,q),"exact negative-shape bag");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    no_coalesced();require(c(S::PlanningLookup)==0&&c(S::ResidualCandidates)==0&&c(S::ResidualChunkLookup)==0,
        "ineligible shape never enters DCC or residual witness");
#endif
}
int main(){
    try{
        for(bool incoming:{false,true})for(auto shape:{Shape::Cluster,Shape::Sparse,Shape::Broad,Shape::Boundary})
            shape_check(incoming,shape);
        for(bool incoming:{false,true}){missing_sparse_check(incoming);split_absent_check(incoming);}
        Fixture f{false};
        for(unsigned i=0;i<96;++i){
            auto b=id("b",i);f.add(b,"<urn:b-seed>","<urn:yes>");
            f.edge(id("a",i%8),b);if(i%11==0)f.add(b,"<urn:join>",b);
        }
        for(unsigned i=0;i<8;++i)f.add(id("a",i),"<urn:a-seed>","<urn:yes>");
        std::istringstream input(f.input);const auto store=Store::build(input);
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> ?a }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> <urn:a0> }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> ?b }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b ?p ?a }");
        // Disk overlay read: use actual WAL insertion instead of a clean-only base.
        struct Temp{
            std::filesystem::path p;
            Temp(){auto root=std::filesystem::temp_directory_path();std::random_device rd;
                for(unsigned i=0;i<16;++i){auto t=root/("triplebit-dcc-audit-"+std::to_string(rd())+"-"+std::to_string(rd()));
                    if(std::filesystem::create_directory(t)){p=std::move(t);return;}}
                throw std::runtime_error("scratch directory creation");}
            ~Temp(){std::error_code e;std::filesystem::remove_all(p,e);}
        } temp;
        auto path=temp.p/"graph.tb";store.save(path);
        std::istringstream change("<urn:b0> <urn:join> <urn:a1> .\n");
        require(Store::edit_snapshot(path,change,Store::Edit::Insert,64*1024*1024)==1,"actual overlay insertion");
        f.add("<urn:b0>","<urn:join>","<urn:a1>");
        const auto disk=Store::open_disk(path,64*1024*1024);
        fallback_check(disk,f,"SELECT ?a { ?a <urn:a-seed> <urn:yes> . ?b <urn:b-seed> <urn:yes> . ?b <urn:join> ?a }",true);
        // Pre-cancel for both modes, during-planning cancellation only enabled.
        {
            auto positive=make_fixture(false,Shape::Cluster);std::istringstream data(positive.input);const auto clustered=Store::build(data);
            const auto q=parse(positive.query());
            std::stop_source stop;stop.request_stop();bool cancelled=false;std::size_t output=0;
            try{clustered.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++output;},stop.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&output==0,"pre-cancel no output");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
            if(enabled){
                Hook hook;std::stop_source during;cancel_probe=&during;cancelled=false;output=0;
                try{clustered.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++output;},during.get_token());}
                catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
                require(cancelled&&output==0&&c(S::PlanningLookup)==1,"during DCC cancellation no output");
            }
#endif
        }
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
        if(residual_enabled){
            for(bool incoming:{false,true}){
                auto fixture=make_fixture(incoming,Shape::Sparse);std::istringstream data(fixture.input);
                const auto graph=Store::build(data);const auto q=parse(fixture.query());
                for(auto stage:{S::ResidualChunkLookup,S::ResidualAnchorDecode,S::ResidualSequentialDecode}){
                    Hook hook;std::stop_source stop;cancel_probe=&stop;cancel_stage=stage;
                    bool cancelled=false;std::size_t output=0;
                    try{graph.profile_join(q,Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++output;},stop.get_token());}
                    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
                    require(cancelled&&output==0&&c(stage)>0,"during residual cancellation emits no results");
                }
            }
        }
#endif
        std::cout<<"domain-chunk exact qualification passed (no latency assertion)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
