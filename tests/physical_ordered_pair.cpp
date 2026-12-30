#include <triplebit.hpp>
#include "storage/ordered_probe_test.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
#include <unistd.h>

namespace {
using triplebit::Store;
using triplebit::QueryProfile;
using triplebit::detail::OrderedProbeStage;
using Rows=std::vector<std::vector<std::string>>;
void require(bool yes,const char* msg){if(!yes)throw std::runtime_error(msg);}
struct Route {
    std::array<std::uint64_t,9> stages{};
    std::uint64_t get(OrderedProbeStage stage)const{return stages.at(static_cast<std::size_t>(stage));}
};
thread_local Route reached;
struct Observe {
    decltype(triplebit::detail::ordered_probe_test_hook) old;
    Observe():old(triplebit::detail::ordered_probe_test_hook){
        reached={};
        triplebit::detail::ordered_probe_test_hook=[](OrderedProbeStage stage){
            ++reached.stages.at(static_cast<std::size_t>(stage));
        };
    }
    ~Observe(){triplebit::detail::ordered_probe_test_hook=old;}
};
triplebit::Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Rows raw(const Store& store,const std::string& q){
    Rows result;store.select(parse(q),[&](const auto& row){result.emplace_back(row.begin(),row.end());});return result;
}
Rows bag(Rows rows){std::sort(rows.begin(),rows.end());return rows;}
std::string iri(const char* name,unsigned i){return "<urn:"+std::string(name)+":"+std::to_string(i)+">";}
struct Result {
    Rows rows;
    QueryProfile profile;
    Route route;
};
Result measured(const Store& store,const std::string& q){
    Observe observe;
    Result out;
    out.profile=store.profile_runtime(parse(q),[&](const auto& row){out.rows.emplace_back(row.begin(),row.end());});
    out.route=reached;
    return out;
}
std::uint64_t digest(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    const auto step=[&](unsigned char b){h^=b;h*=1099511628211ULL;};
    for(const auto& row:rows){
        for(const auto& value:row){for(unsigned char b:value)step(b);step(0);}
        step(255);
    }
    return h;
}
void receipt(const std::string& label,const Result& result,bool admitted,
             bool seed_lookup,bool target_lookup) {
    const auto& r=result.route;
    require(r.get(OrderedProbeStage::Pair)==(admitted?1:0),"actual ordered pair dispatch");
#ifdef TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR
    require(r.get(OrderedProbeStage::PlanAttempt)==1,"one root ordered decision attempt");
    require(r.get(OrderedProbeStage::PlanSeedEstimate)==(seed_lookup?1:0),"exact seed estimate calls at admission");
    require(r.get(OrderedProbeStage::PlanTargetEstimate)==(target_lookup?1:0),"exact target estimate calls at admission");
    require(r.get(OrderedProbeStage::PlanAccepted)==(admitted?1:0),"actual plan admission");
    require(r.get(OrderedProbeStage::PlanForcedRejected)==0,"no forced mismatch in public fixture");
#else
    (void)seed_lookup;(void)target_lookup;
#endif
    require(result.profile.actual_strategy==triplebit::QueryPlan::Strategy::IndexedJoin,"existing public root strategy");
    std::cout<<"PHYS_PAIR "<<label<<" rows "<<result.rows.size()<<" hash "<<digest(result.rows);
    for(auto n:r.stages)std::cout<<' '<<n;
    require(result.profile.patterns.size()==2,"two runtime pattern receipts");
    for(const auto& p:result.profile.patterns){
        const auto& s=p.probe;
        std::cout<<" probe "<<s.opens<<' '<<s.rows<<' '<<s.chunks<<' '<<s.disk_reads<<' '<<s.disk_hits<<' '<<s.decoded_bytes;
    }
    std::cout<<"\n";
}
void fixture(const std::filesystem::path& path,unsigned seed_count,bool incoming,bool small_target,bool equal_target){
    constexpr std::size_t memory=8*1024*1024;
    const unsigned target_count=small_target?seed_count-1:equal_target?seed_count:seed_count+4096;
    std::ostringstream data;
    // Key iteration sorted by assigned graph IDs. For broad targets include
    // misses and a multi-valued key spanning compressed block boundaries.
    for(unsigned i=0;i<target_count;++i){
        if(!small_target&&!equal_target&&i<seed_count&&i%7==0)continue;
        const unsigned values=!small_target&&!equal_target&&i==1?1300:1;
        for(unsigned j=0;j<values;++j){
            const auto k=iri("k",i),v=iri("v",i==1&&values>1?target_count+j:i);
            data<<(incoming?v:k)<<" <urn:target> "<<(incoming?k:v)<<" .\n";
        }
    }
    for(unsigned i=0;i<seed_count;++i){
        const auto k=iri("k",i);
        data<<(incoming?std::string("<urn:hub>"):k)<<" <urn:seed> "
            <<(incoming?k:std::string("<urn:hub>"))<<" .\n";
    }
    std::istringstream input(data.str());const auto eager=Store::build(input);eager.save(path);
    if(seed_count==1024&&!small_target&&!equal_target)
        require(Store::analyze(path)==2,"actual two-predicate analyzed fixture");
    const auto disk=Store::open_disk(path,memory);
    const std::string left=incoming?"<urn:hub> <urn:seed> ?k":"?k <urn:seed> <urn:hub>";
    const std::string right=incoming?"?v <urn:target> ?k":"?k <urn:target> ?v";
    const auto text="SELECT ?k ?v { "+left+" . "+right+" }";
    const auto label=(incoming?std::string("os"):std::string("so"))+"-"+std::to_string(seed_count)+(small_target?"-small":equal_target?"-equal":"-wide");
    Rows expected;
    // Independent ordinary one-pattern probes, no ordered pair.
    for(const auto& key:raw(disk,"SELECT ?k { "+left+" }")){
        const auto target=incoming?"?v <urn:target> "+key[0]:key[0]+" <urn:target> ?v";
        for(const auto& value:raw(disk,"SELECT ?v { "+target+" }"))expected.push_back({key[0],value[0]});
    }
    const bool admitted=seed_count>=1024&&!small_target;
    const auto actual=measured(disk,text);
    require(bag(actual.rows)==bag(expected)&&bag(actual.rows)==bag(raw(eager,text)),"independent exact bag");
    if(!small_target)require(actual.rows==expected,"exact seed-first raw order");
    if(admitted){
        require(actual.route.get(OrderedProbeStage::Key)==seed_count,"exact keys reached");
        require(actual.profile.patterns[1].probe.opens==1,"one admitted target cursor");
    }
    receipt(label,actual,admitted,true,seed_count>=1024);
    if(seed_count==1024&&!small_target&&!equal_target){
        const auto swapped=measured(disk,"SELECT ?k ?v { "+right+" . "+left+" }");
        require(swapped.rows==expected&&swapped.profile.patterns[0].probe.opens==1,"reversed pattern order exact");
        receipt(label+"-swapped",swapped,true,true,true);
        const auto from=incoming?"<urn:hub> ?p ?k":"?k ?p <urn:hub>";
        const auto variable="SELECT ?k ?v { "+std::string(from)+" . "+right+" }";
        const auto v=measured(disk,variable);
        require(bag(v.rows)==bag(raw(eager,variable)),"variable predicate fallback exact");
        receipt(label+"-variable",v,false,false,false);
        const std::string unbound_left=incoming?"?hub <urn:seed> ?k":"?k <urn:seed> ?hub";
        const auto allvar="SELECT ?k ?v { "+unbound_left+" . "+right+" }";
        // costed_pair can force a first seed in this analyzed all-variable
        // shape, but neither operand has a bound opposite endpoint at root.
        const auto intent=disk.explain(parse(allvar));
        require(intent.estimated_join.has_value()&&intent.first_pattern.has_value(),"actual costed root first pattern");
        const auto av=measured(disk,allvar);
        require(bag(av.rows)==bag(expected),"costed all-unbound legacy bag");
        receipt(label+"-costed-allvar",av,false,false,false);
        const auto repeated="SELECT ?k ?v { "+left+" . "+std::string("?v <urn:target> ?v")+" }";
        // This repeated target shape shares no eligible endpoint; dataset has
        // no self edges. Project ?v is syntactically bound.
        const auto rep=measured(disk,repeated);
        require(rep.rows.empty()&&raw(eager,repeated).empty(),"repeated target fallback exact");
        receipt(label+"-repeated",rep,false,false,false);
        {
            Observe observe;
            const auto one=raw(disk,"SELECT ?k { "+left+" }");
            require(one.size()==seed_count&&reached.get(OrderedProbeStage::Pair)==0,"single pattern no ordered pair");
#ifdef TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR
            require(reached.get(OrderedProbeStage::PlanAttempt)==0,"tiny single pattern no plan attempt");
#endif
        }
        require(raw(disk,text+" LIMIT 9 OFFSET 1021")==Rows(expected.begin()+1021,expected.begin()+1030),"exact bounded order");
        require(disk.ask(parse("ASK { "+left+" . "+right+" }")),"exact early ASK");
        std::stop_source stop;unsigned emitted=0;bool canceled=false;
        try{disk.select_parallel(parse(text),[&](const auto&){++emitted;stop.request_stop();},1,stop.get_token());}
        catch(const std::runtime_error& e){canceled=std::string_view(e.what())=="query cancelled";}
        require(canceled&&emitted==1,"cancel before second emit");
        const auto k=iri("k",0),vnew=std::string("<urn:wal-value>");
        std::istringstream insert((incoming?vnew:k)+" <urn:target> "+(incoming?k:vnew)+" .");
        auto writer=Store::begin_disk(path,memory);writer.apply(insert,Store::Edit::Insert);writer.commit();
        const auto latest=Store::open_disk(path,memory);const auto wal=measured(latest,text);
        auto expected_after=expected;expected_after.push_back({k,vnew});
        require(bag(wal.rows)==bag(expected_after)&&raw(disk,text)==expected,"WAL exact fallback and old pin");
        receipt(label+"-wal",wal,false,false,false);
        Store::checkpoint(path,memory);const auto folded=measured(Store::open_disk(path,memory),text);
        require(bag(folded.rows)==bag(expected_after)&&raw(disk,text)==expected,"checkpoint activates same order path and old pin");
        receipt(label+"-folded",folded,true,true,true);
    }
}
}
int main(){
    try{
        const auto path=std::filesystem::temp_directory_path()/("triplebit-physical-pair-"+std::to_string(::getpid()));
        require(std::filesystem::create_directory(path),"fresh tmp");
        struct Cleanup {std::filesystem::path p;~Cleanup(){std::error_code e;std::filesystem::remove_all(p,e);}} cleanup{path};
        for(bool incoming:{false,true}){
            const auto tag=incoming?"os":"so";
            for(unsigned n:{1023U,1024U,1025U})fixture(path/(std::string(tag)+"-wide-"+std::to_string(n)+".tb"),n,incoming,false,false);
            fixture(path/(std::string(tag)+"-small.tb"),1024,incoming,true,false);
            fixture(path/(std::string(tag)+"-equal.tb"),1024,incoming,false,true);
        }
        std::cout<<"PHYS_PAIR_EXACT_DONE 22\n";
        return 0;
    }catch(const std::exception& error){std::cerr<<error.what()<<"\n";return 1;}
}
