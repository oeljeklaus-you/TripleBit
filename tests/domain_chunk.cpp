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
void require(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string id(const char* p,unsigned n){return std::string("<urn:")+p+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream s(q);return triplebit::parse_query(s);}
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
thread_local std::array<std::size_t,static_cast<unsigned>(S::TemporaryInlinePayloadBytes)+1> counters{};
thread_local std::stop_source* cancel_probe=nullptr;
std::size_t c(S stage){return counters.at(static_cast<unsigned>(stage));}
struct Hook{
    decltype(triplebit::detail::domain_chunk_test_hook) old;
    Hook():old(triplebit::detail::domain_chunk_test_hook){
        counters.fill(0);
        triplebit::detail::domain_chunk_test_hook=[](S stage,std::size_t count){
            counters.at(static_cast<unsigned>(stage))+=count;
            if(cancel_probe&&stage==S::PlanningLookup)cancel_probe->request_stop();
        };
    }
    ~Hook(){triplebit::detail::domain_chunk_test_hook=old;cancel_probe=nullptr;}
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
Fixture make_fixture(bool incoming,Shape shape,int sparse_adjust=0){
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
        f.edge(j%2==0&&!(shape==Shape::Boundary&&j==0)?id("a",(j/2)%8):"<urn:outsider>",b);
    }
    if(shape==Shape::Boundary){
        for(unsigned j=0;j<1500;++j)f.edge(id("outside",j),id("b",0));
        f.edge(id("a",0),id("b",0));
    }
    const auto candidate=[&](unsigned i){auto b=id("b",i);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");};
    for(unsigned j=0;j<nblocks;++j){
        if(shape==Shape::Cluster)for(unsigned k=128;k<256;++k)candidate(j*1024+k);
        if(shape==Shape::Sparse)for(unsigned k=0;k<8;++k) {
            if(sparse_adjust<0&&j==nblocks-1&&k==7)continue;
            candidate(j*1024+100+64*k);
        }
        if(shape==Shape::Broad)for(unsigned k=0;k<16;++k)candidate(j*1024+16+63*k);
    }
    if(shape==Shape::Sparse&&sparse_adjust>0)candidate((nblocks-1)*1024+600);
    if(shape==Shape::Boundary){candidate(0);for(unsigned j=20;j<83;++j)candidate(j);}
    return f;
}
void shape_check(bool incoming,Shape shape,int sparse_adjust=0){
    const auto f=make_fixture(incoming,shape,sparse_adjust);std::istringstream input(f.input);const auto store=Store::build(input);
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
        no_coalesced();require(c(S::PointProbe)==8+f.bs.size()&&c(S::PlanningLookup)<=f.bs.size()/8,
                "bounded adverse planning with original point probes");
        if(shape==Shape::Broad)require(c(S::RejectedCluster)==f.bs.size(),"exact broad-span rejection");
    }else{
        require(c(S::PointProbe)>=9,"boundary/split-key exact point fallback");
    }
    // The counters describe exact planner storage requests, not allocator bytes.
    if (!enabled || f.bs.size()<64) {
        require(c(S::TemporaryHeapBuffers)==0&&c(S::TemporaryHeapPayloadBytes)==0&&
                c(S::TemporaryInlineBuffers)==0&&c(S::TemporaryInlinePayloadBytes)==0,
                "DCC disabled/ineligible, no experimental planner storage");
    } else {
#if defined(TRIPLEBIT_EXPERIMENTAL_DCC_INLINE_64)
        const bool expect_inline=f.bs.size()==64;
#else
        const bool expect_inline=false;
#endif
        require(c(S::TemporaryHeapBuffers)==(expect_inline?0:2)&&
                c(S::TemporaryInlineBuffers)==(expect_inline?2:0),
                "exact two storage buffers, one planner invocation");
        const auto payload=f.bs.size()*(sizeof(triplebit::Id)+sizeof(std::uint8_t));
        require(expect_inline ? c(S::TemporaryHeapPayloadBytes)==0&&c(S::TemporaryInlinePayloadBytes)==payload
                              : c(S::TemporaryInlinePayloadBytes)==0&&c(S::TemporaryHeapPayloadBytes)==payload,
                "exact selected storage class");
    }
    if(shape==Shape::Cluster||shape==Shape::Sparse){
        require(c(S::LearnedRangeLookup)>0,"actual fitted ID-Chunk index was used, not raw headers");
    }
    std::cout<<"shape "<<static_cast<int>(shape)<<" orientation "<<incoming<<" rows "<<result.size()
             <<" points "<<c(S::PointProbe)<<" range "<<c(S::ChunkRangeLookup)<<" learned "<<c(S::LearnedRangeLookup)
             <<" raw "<<c(S::HeaderRangeLookup)<<" boundary_decodes "<<c(S::BoundarySeekRows)
             <<" sequential_decodes "<<c(S::SequentialDecodeRows)<<" witnesses "<<c(S::WitnessChecks)
             <<" admitted "<<c(S::AdmittedCluster)<<" rejected "<<c(S::RejectedCluster)
             <<" heap_buffers "<<c(S::TemporaryHeapBuffers)<<" heap_payload "<<c(S::TemporaryHeapPayloadBytes)
             <<" inline_buffers "<<c(S::TemporaryInlineBuffers)<<" inline_payload "<<c(S::TemporaryInlinePayloadBytes)
             <<" candidates "<<f.bs.size()<<"\n";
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
    no_coalesced();require(c(S::PlanningLookup)==0,"ineligible shape never enters DCC");
#endif
}
int main(){
    try{
        for(bool incoming:{false,true})for(auto shape:{Shape::Cluster,Shape::Sparse,Shape::Broad,Shape::Boundary})
            shape_check(incoming,shape);
        for(bool incoming:{false,true}) {
            shape_check(incoming,Shape::Sparse,-1);
            shape_check(incoming,Shape::Sparse,1);
        }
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
        // Pre-cancel for both modes; exercise during-planning cancellation
        // on both large heap and exact 64-key inline/heap domains.
        for(auto cancel_shape:{Shape::Cluster,Shape::Boundary}) {
            auto positive=make_fixture(false,cancel_shape);std::istringstream data(positive.input);const auto clustered=Store::build(data);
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
        std::cout<<"domain-chunk exact qualification passed (no latency assertion)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
