// Static qualification draft for immutable-memory Domain-Chunk Coalescing.
// Native correctness execution is a separate approved CI stage.
#include <triplebit.hpp>
#include "storage/domain_chunk_test.hpp"
#include "storage/graph.hpp"
#include <unordered_set>
#include <algorithm>
#include <array>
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
#if defined(TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL) && TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL == 1
constexpr bool paid_enabled=true;
#else
constexpr bool paid_enabled=false;
#endif
void require(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string id(const char* p,unsigned n){return std::string("<urn:")+p+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream s(q);return triplebit::parse_query(s);}
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
thread_local std::array<std::size_t,static_cast<unsigned>(S::PaidSpanMembership)+1> counters{};
thread_local std::stop_source* cancel_probe=nullptr;
thread_local S cancel_stage=S::PlanningLookup;
thread_local std::size_t cancel_at=1;
std::size_t c(S stage){return counters.at(static_cast<unsigned>(stage));}
struct Hook{
    decltype(triplebit::detail::domain_chunk_test_hook) old;
    Hook():old(triplebit::detail::domain_chunk_test_hook){
        counters.fill(0);
        triplebit::detail::domain_chunk_test_hook=[](S stage,std::size_t count){
            counters.at(static_cast<unsigned>(stage))+=count;
            if(cancel_probe&&stage==cancel_stage&&counters.at(static_cast<unsigned>(stage))>=cancel_at)cancel_probe->request_stop();
        };
    }
    ~Hook(){triplebit::detail::domain_chunk_test_hook=old;cancel_probe=nullptr;cancel_stage=S::PlanningLookup;cancel_at=1;}
};
void no_paid(){
    for(unsigned stage=static_cast<unsigned>(S::PaidSpanRun);stage<=static_cast<unsigned>(S::PaidSpanMembership);++stage)
        require(c(static_cast<S>(stage))==0,"non-target route has no paid span work");
}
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
enum class Shape{Cluster,Sparse,Broad,Boundary,SparseMissing,BoundaryAbsent};
Fixture make_fixture(bool incoming,Shape shape){
    Fixture f{incoming};
    unsigned nblocks=shape==Shape::Cluster?16:(shape==Shape::Sparse||shape==Shape::SparseMissing)?8:shape==Shape::Broad?4:2;
    const auto n=nblocks*1024;
    // Reserve B endpoint IDs in exactly ascending input order. Predicate and
    // dummy IDs only interrupt the first insertion, not B key ordering.
    for(unsigned j=0;j<n;++j)f.add(id("b",j),"<urn:id-seed>","<urn:dummy>");
    // A split-boundary B hub has over one block of false witnesses before
    // its late true witness. Intern outside IDs before the eight true A IDs.
    if((shape==Shape::Boundary||shape==Shape::BoundaryAbsent))for(unsigned j=0;j<1500;++j)
        f.add(id("outside",j),"<urn:id-seed>","<urn:dummy>");
    for(unsigned j=0;j<8;++j){
        auto a=id("a",j);f.as.insert(a);f.add(a,"<urn:a-seed>","<urn:yes>");
    }
    for(unsigned j=0;j<n;++j){
        auto b=id("b",j);
        if(shape==Shape::SparseMissing&&j%1024==100)continue;
        f.edge(j%2==0&&!((shape==Shape::Boundary||shape==Shape::BoundaryAbsent)&&j==0)?id("a",(j/2)%8):"<urn:outsider>",b);
    }
    if((shape==Shape::Boundary||shape==Shape::BoundaryAbsent)){
        for(unsigned j=0;j<1500;++j)f.edge(id("outside",j),id("b",0));
        if(shape!=Shape::BoundaryAbsent)f.edge(id("a",0),id("b",0));
    }
    const auto candidate=[&](unsigned i){auto b=id("b",i);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");};
    for(unsigned j=0;j<nblocks;++j){
        if(shape==Shape::Cluster)for(unsigned k=128;k<256;++k)candidate(j*1024+k);
        if(shape==Shape::Sparse||shape==Shape::SparseMissing)for(unsigned k=0;k<8;++k)candidate(j*1024+100+64*k);
        if(shape==Shape::Broad)for(unsigned k=0;k<16;++k)candidate(j*1024+16+63*k);
    }
    if((shape==Shape::Boundary||shape==Shape::BoundaryAbsent)){candidate(0);for(unsigned j=20;j<83;++j)candidate(j);}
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
        no_paid();no_coalesced();require(c(S::DomainCandidates)==0&&c(S::PlanningLookup)==0&&c(S::BoundarySeekRows)==0,
            "candidate disabled zero branch");
        require(c(S::PointProbe)==8+f.bs.size(),"exact baseline point probe count");
    }else if(shape==Shape::Cluster){
        require(c(S::AdmittedCluster)==2048&&c(S::PlanningLookup)==16,"exact sixteen dense interior clusters");
        require(c(S::PointProbe)==8&&c(S::SequentialDecodeRows)>0&&c(S::WitnessChecks)>0,
                "exact elimination of target repeated probes");
    }else if(shape==Shape::Broad&&paid_enabled){
        no_coalesced();
        require(c(S::RejectedCluster)==64&&c(S::PlanningLookup)==4&&c(S::PointProbe)==8,"exact broad admitted residual replaces 64 point probes");
        require(c(S::PaidSpanRun)==4&&c(S::PaidSpanKey)==64&&c(S::PaidSpanFirstAnchorAvoid)==4,"exact paid broad routing");
        require(c(S::PaidSpanAnchor)==420&&c(S::PaidSpanPrefix)+c(S::PaidSpanRow)==348&&c(S::PaidSpanMembership)==64,"actual modeled work receipt, both orientations");
        std::uint64_t opens=0,chunks=0,rows=0,bytes=0;
        for(const auto& p:profile.patterns){opens+=p.reduction.opens;chunks+=p.reduction.chunks;rows+=p.reduction.rows;bytes+=p.reduction.decoded_bytes;}
        require(opens>=64&&chunks>=68&&rows>=64&&bytes>0,"actual QueryProfile reduction counters include paid scan work");
        std::cout<<"paid-profile opens "<<opens<<" chunks "<<chunks<<" rows "<<rows<<" bytes "<<bytes<<'\\n';
    }else if(shape==Shape::Sparse||shape==Shape::SparseMissing||shape==Shape::Broad){
        no_coalesced();require(c(S::PointProbe)==8+f.bs.size()&&c(S::PlanningLookup)<=f.bs.size()/8,
                "bounded adverse planning with original point probes");
        if(shape==Shape::Broad)require(c(S::RejectedCluster)==f.bs.size(),"exact broad-span rejection");
    }else{
        require(c(S::PointProbe)>=9,"boundary/split-key exact point fallback");
    }
    if(!paid_enabled||shape!=Shape::Broad)no_paid();
    if(shape==Shape::Cluster||shape==Shape::Sparse){
        require(c(S::LearnedRangeLookup)>0,"actual fitted ID-Chunk index was used, not raw headers");
    }
    std::cout<<"shape "<<static_cast<int>(shape)<<" orientation "<<incoming<<" rows "<<result.size()
             <<" points "<<c(S::PointProbe)<<" range "<<c(S::ChunkRangeLookup)<<" learned "<<c(S::LearnedRangeLookup)
             <<" raw "<<c(S::HeaderRangeLookup)<<" boundary_decodes "<<c(S::BoundarySeekRows)
             <<" sequential_decodes "<<c(S::SequentialDecodeRows)<<" witnesses "<<c(S::WitnessChecks)
             <<" paid-runs "<<c(S::PaidSpanRun)<<" paid-keys "<<c(S::PaidSpanKey)<<" paid-anchor "<<c(S::PaidSpanAnchor)<<" paid-prefix "<<c(S::PaidSpanPrefix)<<" paid-rows "<<c(S::PaidSpanRow)<<" paid-membership "<<c(S::PaidSpanMembership)
             <<" admitted "<<c(S::AdmittedCluster)<<" rejected "<<c(S::RejectedCluster)<<"\n";
#endif
}

#if !defined(TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK)
using Graph=triplebit::detail::Graph;
using Id=triplebit::Id;
using Decision=Graph::DomainProbeDecision;
// Direct immutable Graph fixture: no planner shape heuristics or projected-row
// timing. Every completed decision independently matches exact source triples.
void direct_case(const Fixture& f,const Graph& graph,const std::vector<unsigned>& key_numbers,
                 std::size_t expected_paid,std::size_t expected_cluster,
                 bool exact_broad=false){
    std::vector<Id> keys;
    std::unordered_set<Id> opposite;
    std::map<Id,bool> truth;
    for(const auto& a:f.as)opposite.insert(graph.lookup(a));
    for(auto i:key_numbers){
        const auto b=id("b",i);const auto k=graph.lookup(b);
        require(k!=0,"fixture candidate interned");
        keys.push_back(k);truth[k]=false;
        for(const auto& a:f.as)if(f.edges.contains({a,b}))truth[k]=true;
    }
    std::sort(keys.begin(),keys.end());
    const auto before_keys=keys;const auto before_opposite=opposite;
    std::vector<Decision> decisions(keys.size(),Decision::Unresolved);
    triplebit::QueryProfile::Scan profile;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    Hook hook;
#endif
    const auto admitted=graph.coalesce_domain_clusters(graph.lookup("<urn:join>"),f.incoming,
        keys,opposite,decisions,&profile,{});
    std::size_t resolved=0;
    for(std::size_t i=0;i<keys.size();++i)if(decisions[i]!=Decision::Unresolved){
        ++resolved;
        require((decisions[i]==Decision::Witness)==truth.at(keys[i]),"direct exact witness decision");
    }
    require(keys==before_keys&&opposite==before_opposite,"immutable input domains");
    require(resolved==expected_cluster+(paid_enabled?expected_paid:0)&&admitted==(resolved!=0),"exact resolved route count");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    require(c(S::AdmittedCluster)==expected_cluster,"direct original cluster count");
    require(c(S::PaidSpanKey)==(paid_enabled?expected_paid:0),"direct paid route count");
    if(!paid_enabled||!expected_paid)no_paid();
    if(exact_broad&&paid_enabled){
        require(c(S::PaidSpanRun)==4&&c(S::PaidSpanFirstAnchorAvoid)==4&&c(S::PlanningLookup)==4,"direct four paid certificates");
        require(c(S::PaidSpanAnchor)==420&&c(S::PaidSpanPrefix)+c(S::PaidSpanRow)==348&&c(S::PaidSpanMembership)==64,"direct real decoder counts");
        require(profile.opens>=64&&profile.chunks>=68&&profile.rows>=64&&profile.decoded_bytes>0,"direct actual profile scan accounting");
    }
    std::cout<<"direct route keys "<<keys.size()<<" resolved "<<resolved<<" paid "<<c(S::PaidSpanKey)
             <<" cluster "<<c(S::AdmittedCluster)<<" opens "<<profile.opens<<" chunks "<<profile.chunks
             <<" rows "<<profile.rows<<" bytes "<<profile.decoded_bytes<<'\n';
#endif
}

void invalid_direct(const Fixture& f,const Graph& graph){
    std::vector<Id> full;
    std::unordered_set<Id> opposite;
    for(const auto& b:f.bs)full.push_back(graph.lookup(b));
    for(const auto& a:f.as)opposite.insert(graph.lookup(a));
    std::sort(full.begin(),full.end());
    require(full.size()==64&&full.front()!=0&&opposite.size()==8,"invalid fixture setup");
    const auto predicate=graph.lookup("<urn:join>");
    using D=Decision;
    const auto reject=[&](const char* name,Id p,std::vector<Id> keys,std::unordered_set<Id> other,std::vector<D> decisions){
        const auto oldkeys=keys;const auto oldother=other;const auto olddec=decisions;
        triplebit::QueryProfile::Scan profile;
        profile.opens=7;profile.rows=11;profile.chunks=13;profile.disk_reads=17;profile.disk_hits=19;profile.decoded_bytes=23;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
        Hook hook;
#endif
        require(!graph.coalesce_domain_clusters(p,f.incoming,keys,other,decisions,&profile,{}),name);
        require(keys==oldkeys&&other==oldother&&decisions==olddec,"invalid call leaves domains and decisions unchanged");
        require(profile.opens==7&&profile.rows==11&&profile.chunks==13&&profile.disk_reads==17&&profile.disk_hits==19&&profile.decoded_bytes==23,"invalid call leaves actual profile unchanged");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
        for(unsigned stage=0;stage<=static_cast<unsigned>(S::PaidSpanMembership);++stage)
            require(c(static_cast<S>(stage))==0,"invalid input does no measured work");
#endif
        std::cout<<"invalid direct "<<name<<" rejected\n";
    };
    const std::vector<D> decisions(full.size(),D::Unresolved);
    reject("zero predicate",0,full,opposite,decisions);
    const auto absent_bucket=graph.lookup("<urn:dummy>");
    require(absent_bucket!=0&&absent_bucket!=predicate,"interned term without predicate bucket");
    reject("absent predicate bucket",absent_bucket,full,opposite,decisions);
    reject("empty keys",predicate,{},opposite,{});
    reject("small domain63",predicate,std::vector<Id>(full.begin(),full.end()-1),opposite,std::vector<D>(63,D::Unresolved));
    std::vector<Id> too_many;
    for(unsigned i=0;i<4096;++i)too_many.push_back(graph.lookup(id("b",i)));
    too_many.push_back(graph.lookup(id("a",0)));
    std::sort(too_many.begin(),too_many.end());
    require(too_many.size()==4097&&too_many.front()!=0&&std::adjacent_find(too_many.begin(),too_many.end())==too_many.end(),"oversize domain is valid interned distinct IDs");
    reject("oversized domain4097",predicate,too_many,opposite,std::vector<D>(too_many.size(),D::Unresolved));
    reject("mismatched decisions",predicate,full,opposite,std::vector<D>(63,D::Unresolved));
    reject("empty opposite",predicate,full,{},decisions);
    auto zero=full;zero.front()=0;reject("zero candidate",predicate,zero,opposite,decisions);
    auto unsorted=full;std::swap(unsorted[0],unsorted[1]);reject("unsorted candidates",predicate,unsorted,opposite,decisions);
    auto duplicate=full;duplicate[1]=duplicate[0];reject("duplicate candidates",predicate,duplicate,opposite,decisions);
    auto stale=decisions;stale[0]=D::Witness;reject("stale witness decision",predicate,full,opposite,stale);
    stale=decisions;stale[0]=D::Absent;reject("stale absent decision",predicate,full,opposite,stale);
}
void budget_exhausted(bool incoming){
    // 32 strict boundary misses consume exactly the original capped survey.
    // The next 224 broad keys are never surveyed and must use old point probes.
    Fixture f{incoming};
    for(unsigned i=0;i<36*1024;++i)f.add(id("b",i),"<urn:id-seed>","<urn:dummy>");
    for(unsigned i=0;i<8;++i){auto a=id("a",i);f.as.insert(a);f.add(a,"<urn:a-seed>","<urn:yes>");}
    for(unsigned i=0;i<36*1024;++i)f.edge(i%2==0?id("a",(i/2)%8):"<urn:outsider>",id("b",i));
    std::vector<unsigned> candidates;
    for(unsigned b=0;b<32;++b)candidates.push_back(b*1024);
    for(unsigned b=32;b<36;++b)for(unsigned i=0;i<56;++i)candidates.push_back(b*1024+16+16*i);
    for(auto i:candidates){auto b=id("b",i);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");}
    require(candidates.size()==256&&f.bs.size()==256,"exact capped survey fixture");
    std::istringstream data(f.input);const auto graph=Graph::build(data);
    {
        std::vector<Id> keys;std::unordered_set<Id> other;
        for(auto i:candidates)keys.push_back(graph.lookup(id("b",i)));
        for(const auto& a:f.as)other.insert(graph.lookup(a));
        std::sort(keys.begin(),keys.end());
        std::vector<Decision> d(keys.size(),Decision::Unresolved);const auto old=d;
        triplebit::QueryProfile::Scan profile;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
        Hook hook;
#endif
        require(!graph.coalesce_domain_clusters(graph.lookup("<urn:join>"),incoming,keys,other,d,&profile,{})&&d==old,"budget exhaustion leaves all decisions unresolved");
        require(profile.opens==0&&profile.chunks==0&&profile.rows==0&&profile.decoded_bytes==0,"boundary-only survey does not decode rows");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
        require(c(S::DomainCandidates)==256&&c(S::PlanningLookup)==32&&c(S::BoundarySeekRows)==0,"actual capped survey count");
        no_paid();no_coalesced();
#endif
    }
    // Actual public runtime follows unchanged unresolved path after helper returns false.
    std::istringstream original(f.input);const auto store=Store::build(original);
    Rows rows;
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    Hook hook;
#endif
    const auto profile=store.profile_runtime(parse(f.query()),[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
    std::sort(rows.begin(),rows.end());
    require(rows==f.expected()&&profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,"unsurveyed original public fallback exact bag");
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    require(c(S::PlanningLookup)==32&&c(S::PointProbe)==264,"actual old point probes for all256 plus8 opposite");
    no_paid();no_coalesced();
#endif
}
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
void partial_cancel(const Fixture& f,const Graph& graph,const std::vector<unsigned>& candidates){
    std::vector<Id> keys;std::unordered_set<Id> opposite;
    for(auto i:candidates)keys.push_back(graph.lookup(id("b",i)));
    for(const auto& a:f.as)opposite.insert(graph.lookup(a));
    std::sort(keys.begin(),keys.end());const auto saved_keys=keys;const auto saved_opposite=opposite;
    std::vector<Decision> d(keys.size(),Decision::Unresolved);triplebit::QueryProfile::Scan profile;
    {
        Hook hook;std::stop_source stop;cancel_probe=&stop;cancel_stage=S::PaidSpanKey;cancel_at=17;
        bool cancelled=false;
        try{graph.coalesce_domain_clusters(graph.lookup("<urn:join>"),f.incoming,keys,opposite,d,&profile,stop.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
        require(cancelled&&c(S::PaidSpanKey)==17,"stop after a complete private paid run");
        for(std::size_t i=0;i<d.size();++i)require((d[i]!=Decision::Unresolved)==(i<16),"only first16 scratch decisions resolved before stop");
        require(keys==saved_keys&&opposite==saved_opposite,"partial scratch never mutates domains");
    }
    direct_case(f,graph,candidates,64,0,true);
    std::istringstream data(f.input);const auto store=Store::build(data);const auto q=parse(f.query());
    {
        Hook hook;std::stop_source stop;cancel_probe=&stop;cancel_stage=S::PaidSpanKey;cancel_at=17;std::size_t output=0;bool cancelled=false;
        try{store.profile_runtime(q,[&](const Store::Row&){++output;},1,stop.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
        require(cancelled&&output==0&&c(S::PaidSpanKey)==17,"partial reduction publishes no client rows");
    }
    Hook hook;Rows rows;
    store.profile_runtime(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
    std::sort(rows.begin(),rows.end());
    require(rows==f.expected()&&c(S::PaidSpanKey)==64,"fresh completion after partial scratch stop");
}
#endif

void direct_shapes(bool incoming){
    const auto f=make_fixture(incoming,Shape::Broad);
    std::istringstream input(f.input);
    const auto graph=Graph::build(input);
    std::vector<unsigned> broad;
    for(unsigned b=0;b<4;++b)for(unsigned i=0;i<16;++i)broad.push_back(b*1024+16+63*i);
    direct_case(f,graph,broad,64,0,true);
    invalid_direct(f,graph);
    budget_exhausted(incoming);
    for(unsigned k:{15u,16u,64u,65u}){
        std::vector<unsigned> keys;
        const unsigned stride=k>=64?15:63;
        for(unsigned i=0;i<k;++i)keys.push_back(16+stride*i);
        // The small first run is followed by exact dense cluster support;
        // this keeps the overall 64-domain gate constant without affecting
        // the first block certificate.
        const unsigned padding=k<64?64-k:0;
        for(unsigned i=0;i<padding;++i)keys.push_back(1024+128+i);
        direct_case(f,graph,keys,k==16||k==64?k:0,padding);
    }
    for(unsigned extra:{0u,1u}){
        std::vector<unsigned> keys;
        for(unsigned i=0;i<15;++i)keys.push_back(16+8*i);
        keys.push_back(143+extra); // exact span128 or129 for 16 candidate keys
        for(unsigned i=0;i<48;++i)keys.push_back(1024+128+i);
        direct_case(f,graph,keys,extra?16:0,48+(extra?0:16));
    }
    // A separate immutable Graph must not leave any block/cursor cache behind.
    auto other=f;other.edge(id("a",1),id("b",79));
    std::istringstream alternate(other.input);const auto newer=Graph::build(alternate);
    // A later graph with changed witness cannot affect the still-live old graph.
    require(newer.size()==graph.size()+1,"new graph independently materialized");
    std::istringstream newer_data(other.input);const auto newer_store=Store::build(newer_data);
    Rows newer_rows;newer_store.profile_runtime(parse(other.query()),[&](const Store::Row& r){newer_rows.emplace_back(r.begin(),r.end());});
    std::sort(newer_rows.begin(),newer_rows.end());require(newer_rows==other.expected(),"new graph exact bag, no cached old witness");
    direct_case(f,graph,broad,64,0,true);
#ifdef TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS
    if(paid_enabled){
        partial_cancel(f,graph,broad);
        std::vector<unsigned> shifted;
        for(unsigned b=0;b<4;++b)for(unsigned i=0;i<16;++i)shifted.push_back(b*1024+17+63*i);
        Fixture shifted_fixture=f;
        shifted_fixture.bs.clear();
        // Use a new fixture with only shifted b-seed triples; the join data
        // is otherwise identical, and first row17 incurs restart prefix.
        shifted_fixture.input.clear();shifted_fixture.triples.clear();
        for(const auto& edge:f.triples)if(edge[1]!="<urn:b-seed>") {
            shifted_fixture.triples.insert(edge);
        }
        // Keep original insertion order for the id-seed columns.
        std::istringstream original(f.input);std::string line;
        while(std::getline(original,line))if(line.find(" <urn:b-seed> ")==std::string::npos)shifted_fixture.input+=line+"\n";
        for(auto i:shifted){auto b=id("b",i);shifted_fixture.bs.insert(b);shifted_fixture.add(b,"<urn:b-seed>","<urn:yes>");}
        std::istringstream shifted_data(shifted_fixture.input);
        const auto shifted_store=Store::build(shifted_data);
        const auto q=parse(shifted_fixture.query());
        for(auto stage:{S::PlanningLookup,S::BoundarySeekRows,S::PaidSpanKey,S::PaidSpanAnchor,S::PaidSpanPrefix,S::PaidSpanRow,S::PaidSpanMembership}){
            Hook hook;std::stop_source stop;cancel_probe=&stop;cancel_stage=stage;
            std::size_t output=0;bool cancelled=false;
            try{shifted_store.profile_runtime(q,[&](const Store::Row&){++output;},1,stop.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&output==0&&c(stage)>0,"each planner/paid cursor cancellation boundary, no output");
        }
        // A full query after all cancellation injections must return the
        // independent bag on the same unchanged immutable store.
        Hook hook;Rows rows;
        shifted_store.profile_runtime(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
        std::sort(rows.begin(),rows.end());
        require(rows==shifted_fixture.expected(),"restart-prefix path and fresh cursor after cancellation");
        require(c(S::PaidSpanRun)==4&&c(S::PaidSpanKey)==64&&c(S::PaidSpanFirstAnchorAvoid)==4&&c(S::PaidSpanAnchor)==420&&c(S::PaidSpanPrefix)==4&&c(S::PaidSpanRow)==380&&c(S::PaidSpanMembership)==64,"shifted exact real decode counters");
    }
#endif
}
#endif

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
    no_paid();no_coalesced();require(c(S::PlanningLookup)==0,"ineligible shape never enters DCC");
#endif
}
int main(){
    try{
        for(bool incoming:{false,true})for(auto shape:{Shape::Cluster,Shape::Sparse,Shape::Broad,Shape::Boundary,Shape::SparseMissing,Shape::BoundaryAbsent})
            shape_check(incoming,shape);
#if !defined(TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK)
        for(bool incoming:{false,true})direct_shapes(incoming);
#endif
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
        std::cout<<"domain-chunk exact qualification passed (no latency assertion)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
