// Independent exact bag/control qualification of bounded reactive domains.
// No wall-time assertions and no native benchmark.
#include <triplebit.hpp>
#include "query/reactive_domain_test.hpp"
#include "storage/memory_session.hpp"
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
using Store=triplebit::Store;
using Query=triplebit::Query;
using Triple=std::array<std::string,3>;
using Set=std::set<Triple>;
using Rows=std::vector<std::vector<std::string>>;
#ifdef TRIPLEBIT_PRIVATE_QUERY_REACTIVE_DOMAINS
[[maybe_unused]] constexpr bool enabled=true;
#else
[[maybe_unused]] constexpr bool enabled=false;
#endif
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::string term(const char* prefix,unsigned n){return std::string("<urn:")+prefix+std::to_string(n)+">";}
Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
std::string serialize(const Set& triples){
    std::string text;for(const auto& t:triples)text+=t[0]+" "+t[1]+" "+t[2]+" .\n";return text;
}
Store build(const Set& triples){std::istringstream in(serialize(triples));return Store::build(in);}
Rows oracle(const Set& triples,const Query& q){
    // Independent lexical BGP binding oracle. Intersect constants first,
    // then perform the full candidate join and retain projection multiplicity.
    using Binding=std::map<std::string,std::string>;
    std::vector<Binding> states(1);
    for(const auto& pat:q.patterns){
        const std::array terms{pat.subject,pat.predicate,pat.object};
        std::vector<const Triple*> candidates;
        for(const auto& t:triples){
            bool ok=true;
            for(unsigned i=0;i<3;++i)if(!terms[i].variable&&terms[i].text!=t[i])ok=false;
            if(ok)candidates.push_back(&t);
        }
        if(states.empty())break;
        std::vector<unsigned> bound_positions;
        for(unsigned i=0;i<3;++i)if(terms[i].variable&&states.front().contains(terms[i].text))
            bound_positions.push_back(i);
        std::map<std::vector<std::string>,std::vector<const Triple*>> index;
        for(const auto* t:candidates){
            std::vector<std::string> key;for(auto i:bound_positions)key.push_back((*t)[i]);
            index[std::move(key)].push_back(t);
        }
        std::vector<Binding> next;
        for(const auto& old:states){
            std::vector<std::string> key;for(auto i:bound_positions)key.push_back(old.at(terms[i].text));
            const auto found=index.find(key);if(found==index.end())continue;
            for(const auto* t:found->second){
                auto b=old;bool good=true;
                for(unsigned i=0;i<3&&good;++i)if(terms[i].variable){
                    auto [at,inserted]=b.emplace(terms[i].text,(*t)[i]);
                    good=inserted||at->second==(*t)[i];
                }
                if(good)next.push_back(std::move(b));
            }
        }
        states=std::move(next);
    }
    Rows out;
    for(const auto& b:states){auto& row=out.emplace_back();for(const auto& name:q.projection)row.push_back(b.at(name));}
    std::sort(out.begin(),out.end());if(q.distinct)out.erase(std::unique(out.begin(),out.end()),out.end());
    return out;
}
#ifdef TRIPLEBIT_REACTIVE_DOMAIN_WORK_COUNTERS
using Diagnostic=triplebit::detail::ReactiveDomainDiagnostic;
thread_local std::stop_source* cancel_row=nullptr;
struct Hook {
    Diagnostic result{};
    Diagnostic* old;
    decltype(triplebit::detail::reactive_domain_row_hook) old_row;
    Hook():old(triplebit::detail::reactive_domain_diagnostic),old_row(triplebit::detail::reactive_domain_row_hook){
        triplebit::detail::reactive_domain_diagnostic=&result;
        triplebit::detail::reactive_domain_row_hook=[] {if(cancel_row)cancel_row->request_stop();};
    }
    ~Hook(){triplebit::detail::reactive_domain_diagnostic=old;triplebit::detail::reactive_domain_row_hook=old_row;cancel_row=nullptr;}
};
#endif
enum class Admit{Never,Reactive,Cap};
void check(const char* name,const Store& store,const Set& triples,const std::string& query,Admit admit,bool disk=false){
    const auto q=parse(query);Rows actual;
#ifdef TRIPLEBIT_REACTIVE_DOMAIN_WORK_COUNTERS
    Hook hook;
#endif
    auto emit=[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());};
    auto profile=disk?store.profile_runtime(q,emit):store.profile_join(q,Store::JoinAlgorithm::Candidate,emit);
    (void)profile;
    std::sort(actual.begin(),actual.end());require(actual==oracle(triples,q),"exact independent BGP multiset");
#ifdef TRIPLEBIT_REACTIVE_DOMAIN_WORK_COUNTERS
    const auto& d=hook.result;
    require(d.charged_probes<=1024&&d.visited_rows<=1024&&d.pending_peak<=96&&d.phases<=1,"bounded optional work");
    if(!enabled||disk||admit==Admit::Never){
        require(d.arcs==0&&d.charged_probes==0&&d.visited_rows==0&&d.removed==0,"no reactive probes in control/fallback");
    }else{
        require(d.phases==1&&d.initial_shrunk>0&&d.arcs>0&&d.charged_probes>0&&d.visited_rows>0&&d.removed>0,"actual strict shrink reactivation admitted");
        require(d.initial_scan_left>=d.remaining_scan&&d.initial_probe_left>=d.remaining_probe&&
                d.initial_scan_left-d.remaining_scan==d.visited_rows&&
                d.initial_probe_left-d.remaining_probe==d.charged_probes,"original remaining budgets debited without reset");
        if(admit==Admit::Cap)require(d.visited_rows==1024&&d.cap_stops==1,"partial unknown candidate retained at actual row cap");
    }
    std::cout<<"REACTIVE_DOMAIN case="<<name<<" rows="<<actual.size()<<" phases="<<d.phases<<" shrunk="<<d.initial_shrunk
             <<" arcs="<<d.arcs<<" probes="<<d.charged_probes<<" visits="<<d.visited_rows<<" removed="<<d.removed
             <<" cap_stops="<<d.cap_stops<<" scan_left="<<d.initial_scan_left<<"/"<<d.remaining_scan
             <<" probe_left="<<d.initial_probe_left<<"/"<<d.remaining_probe<<" queue_peak="<<d.pending_peak<<"\n";
#else
    (void)admit;std::cout<<"REACTIVE_DOMAIN case="<<name<<" rows="<<actual.size()<<" ordinary exact bag\n";
#endif
}
Set skew(unsigned n,unsigned fan,unsigned out,unsigned rare){
    Set t;
    for(unsigned i=0;i<n;++i)for(unsigned j=0;j<fan;++j)t.insert({term("x",i),"<urn:seed>",term("a",j)});
    for(unsigned i=0;i<n;++i)for(unsigned j=0;j<out;++j)t.insert({term("x",i),"<urn:bridge>",term("y",i*out+j)});
    for(unsigned i=0;i<rare;++i)for(unsigned j=0;j<n*out/rare;++j)t.insert({term("y",i),"<urn:tail>",term("b",j)});
    return t;
}
constexpr auto chain="SELECT ?x ?y ?a ?b { ?x <urn:seed> ?a . ?x <urn:bridge> ?y . ?y <urn:tail> ?b }";
struct Temp{
    std::filesystem::path root;
    Temp(){std::random_device rng;for(unsigned i=0;i<64;++i){
        auto p=std::filesystem::temp_directory_path()/("triplebit-reactive-"+std::to_string(rng())+"-"+std::to_string(i));
        if(std::filesystem::create_directory(p)){root=std::move(p);return;}
    }throw std::runtime_error("temp dir");}
    ~Temp(){std::error_code e;std::filesystem::remove_all(root,e);}
};
int main(){
    try{
        auto t=skew(128,4,8,8);auto store=build(t);
        check("skew",store,t,chain,Admit::Reactive);
        check("skew-projection-bag",store,t,"SELECT ?x { ?x <urn:seed> ?a . ?x <urn:bridge> ?y . ?y <urn:tail> ?b }",Admit::Reactive);
        check("skew-distinct",store,t,"SELECT DISTINCT ?x { ?x <urn:seed> ?a . ?x <urn:bridge> ?y . ?y <urn:tail> ?b }",Admit::Reactive);
        auto cap=skew(64,4,32,2);check("cap-partial",build(cap),cap,chain,Admit::Cap);
        auto hi=skew(32,1,32,8);check("adverse-high-fanout",build(hi),hi,chain,Admit::Never);
        auto lo=skew(128,1,8,8);check("adverse-low-fanout",build(lo),lo,chain,Admit::Never);
        Set sparse,star,cycle;
        for(unsigned i=0;i<16;++i){
            sparse.insert({term("x",i),"<urn:seed>",term("a",i)});
            sparse.insert({term("x",i),"<urn:bridge>",term("y",i)});
            sparse.insert({term("y",i),"<urn:tail>",term("b",i)});
            star.insert({term("x",i),"<urn:seed>",term("a",i)});
            star.insert({term("x",i),"<urn:bridge>",term("y",i)});
            star.insert({term("x",i),"<urn:tail>",term("b",i)});
            cycle.insert({term("x",i),"<urn:seed>",term("y",i)});
            cycle.insert({term("y",i),"<urn:bridge>",term("z",i)});
            cycle.insert({term("z",i),"<urn:tail>",term("x",(i+1)%16)});
        }
        check("sparse",build(sparse),sparse,chain,Admit::Never);
        check("star",build(star),star,"SELECT ?x { ?x <urn:seed> ?a . ?x <urn:bridge> ?y . ?x <urn:tail> ?b }",Admit::Never);
        check("balanced-cycle-empty",build(cycle),cycle,"SELECT ?x { ?x <urn:seed> ?y . ?y <urn:bridge> ?z . ?z <urn:tail> ?x }",Admit::Never);
        Set repeated{{"<urn:x0>","<urn:seed>","<urn:x0>"},{"<urn:x0>","<urn:seed>","<urn:x1>"},{"<urn:x0>","<urn:bridge>","<urn:y0>"},{"<urn:y0>","<urn:tail>","<urn:b0>"}};
        check("repeated-slot",build(repeated),repeated,"SELECT ?x { ?x <urn:seed> ?x . ?x <urn:bridge> ?y . ?y <urn:tail> ?b }",Admit::Never);
        // Disk strategy remains indexed and must never enter reactive probing.
        Temp tmp;const auto path=tmp.root/"skew.tb";store.save(path);
        check("disk-indexed",Store::open_disk(path,2*1024*1024),t,chain,Admit::Never,true);
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY)
        // A changed volatile stage over >16,384 unique term slots freezes the
        // dictionary; the query and its pinned prior generation remain exact.
        auto large=t;
        for(unsigned i=0;i<9000;++i)large.insert({term("fs",i),"<urn:filler>",term("fo",i)});
        const auto prior=build(large);
        const Triple extra{"<urn:x0>","<urn:other>","<urn:y0>"};
        std::istringstream update("INSERT DATA { "+extra[0]+" "+extra[1]+" "+extra[2]+" . }");
        auto stage=triplebit::experimental::MemorySession::stage(prior,update,{});
        require(stage.changes.inserted==1&&stage.changes.deleted==0,"volatile frozen stage receipt");large.insert(extra);
        check("frozen-volatile",stage.store,large,chain,Admit::Reactive);
        large.erase(extra);check("old-pinned-generation",prior,large,chain,Admit::Reactive);
#endif
        // Existing and optional cancellation must not emit incomplete result.
        {
            std::stop_source stop;stop.request_stop();std::size_t rows=0;bool cancelled=false;
            try{store.profile_join(parse(chain),Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++rows;},stop.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&rows==0,"pre-cancellation preserved");
        }
#ifdef TRIPLEBIT_REACTIVE_DOMAIN_WORK_COUNTERS
        if(enabled){
            Hook hook;std::stop_source stop;cancel_row=&stop;std::size_t rows=0;bool cancelled=false;
            try{store.profile_join(parse(chain),Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++rows;},stop.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&rows==0&&hook.result.visited_rows==1,"reactive row cancellation exact");
        }
#endif
        std::cout<<"reactive-domain exact qualification passed (no latency assertion)\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
