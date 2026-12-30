// Static qualification draft: exact SP/OP existential-domain reduction.
// Native execution requires separately approved independent CI.
#include <triplebit.hpp>
#include "query/domain_degree_test.hpp"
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
#include <string_view>
#include <vector>

using Store=triplebit::Store;
using Query=triplebit::Query;
using Triple=std::array<std::string,3>;
using Rows=std::vector<std::vector<std::string>>;
using Set=std::set<Triple>;
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_DEGREE
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
void require(bool b,const char* s){if(!b) throw std::runtime_error(s);}
std::string term(const char* prefix,unsigned n){return std::string("<urn:")+prefix+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream s(q);return triplebit::parse_query(s);}
std::string serialize(const Set& triples){
    std::string s;for(const auto& t:triples)s+=t[0]+" "+t[1]+" "+t[2]+" .\n";return s;
}
Rows oracle(const Set& triples,const Query& q){
    using Binding=std::map<std::string,std::string>;
    std::vector<Binding> states(1);
    for(const auto& p:q.patterns){
        std::vector<Binding> next;
        const std::array terms{p.subject,p.predicate,p.object};
        for(const auto& b:states)for(const auto& t:triples){
            auto copy=b;bool good=true;
            for(unsigned i=0;i<3;++i){
                if(!terms[i].variable){good=good&&terms[i].text==t[i];}
                else {auto [pos,inserted]=copy.emplace(terms[i].text,t[i]);good=good&&(inserted||pos->second==t[i]);}
                if(!good)break;
            }
            if(good)next.push_back(std::move(copy));
        }
        states=std::move(next);
    }
    Rows r;
    for(const auto& b:states){auto& row=r.emplace_back();for(const auto& name:q.projection)row.push_back(b.at(name));}
    std::sort(r.begin(),r.end());if(q.distinct)r.erase(std::unique(r.begin(),r.end()),r.end());
    return r;
}
#ifdef TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS
thread_local std::size_t degree_probes=0;
thread_local std::stop_source* cancel_probe=nullptr;
struct Hook {
    decltype(triplebit::detail::domain_degree_test_hook) old;
    Hook():old(triplebit::detail::domain_degree_test_hook) {
        degree_probes=0;
        triplebit::detail::domain_degree_test_hook=[] {++degree_probes;if(cancel_probe)cancel_probe->request_stop();};
    }
    ~Hook(){triplebit::detail::domain_degree_test_hook=old;cancel_probe=nullptr;}
};
#endif
triplebit::QueryProfile check(const Store& store,const Set& triples,const std::string& query,
                              std::size_t expected_probes,bool disk=false){
    const auto q=parse(query);Rows actual;
#ifdef TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS
    Hook hook;
#endif
    auto emit=[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());};
    auto profile=disk ? store.profile_runtime(q,emit) :
        store.profile_join(q,Store::JoinAlgorithm::Candidate,emit);
    std::sort(actual.begin(),actual.end());
    require(actual==oracle(triples,q),"exact independent BGP multiset");
#ifdef TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS
    require(degree_probes==(enabled?expected_probes:0),"exact degree shortcut admission/fallback count");
#endif
    return profile;
}
int main(){
    try {
        Set triples;
        for(unsigned i=0;i<128;++i){
            auto a=term("a",i);triples.insert({a,"<urn:seed>","<urn:yes>"});
            if(i%4!=0){
                triples.insert({a,"<urn:p>","<urn:b0>"});
                triples.insert({"<urn:b0>","<urn:q>",a});
                triples.insert({"<urn:b1>","<urn:q>",a});
                if(i%3==0)triples.insert({a,"<urn:p>","<urn:b1>"});
            }
            if(i%17==0)triples.insert({a,"<urn:p>",a});
        }
        triples.insert({"<urn:b0>","<urn:tail>","<urn:yes>"});
        triples.insert({"<urn:b1>","<urn:tail>","<urn:yes>"});
        std::istringstream input(serialize(triples));const auto store=Store::build(input);
        const std::string so="SELECT ?a { ?a <urn:seed> <urn:yes> . ?a <urn:p> ?b }";
        const std::string os="SELECT ?a { ?a <urn:seed> <urn:yes> . ?b <urn:q> ?a }";
        for(const auto& q:{so,os}){
            const auto p=check(store,triples,q,128);
            if(enabled)require(p.patterns[1].reduction.opens==0&&p.patterns[1].reduction.decoded_bytes==0,
                              "exact degree shortcut no target cursor or decode");
            else require(p.patterns[1].reduction.opens==128,"legacy candidate probes unchanged");
        }
        check(store,triples,"SELECT ?a { ?a <urn:seed> <urn:yes> . ?a <urn:p> <urn:b0> }",0);
        check(store,triples,"SELECT ?a { ?a <urn:seed> <urn:yes> . ?a <urn:p> ?a }",0);
        check(store,triples,"SELECT ?a { ?a <urn:seed> <urn:yes> . ?a ?p ?b }",0);
        check(store,triples,"SELECT ?a { ?a <urn:seed> <urn:yes> . ?a <urn:p> ?b . ?b <urn:tail> <urn:yes> }",0);
        // Independent exact magnitude boundary. Fixed seed estimate n,
        // hundreds of unrelated target rows prevent target from becoming seed.
        for(unsigned n : {1u,2u,7u,8u,9u,128u}){
            Set data;
            for(unsigned i=0;i<n;++i){
                const auto a=term("bound",i);
                data.insert({a,"<urn:seed>","<urn:yes>"});
                if(i+1<n){
                    data.insert({a,"<urn:p>","<urn:b0>"});
                    data.insert({a,"<urn:p>","<urn:b1>"});
                    data.insert({"<urn:b0>","<urn:q>",a});
                    data.insert({"<urn:b1>","<urn:q>",a});
                }
            }
            for(unsigned i=0;i<256;++i){
                const auto other=term("unseeded",i);
                data.insert({other,"<urn:p>","<urn:filler>"});
                data.insert({"<urn:filler>","<urn:q>",other});
            }
            std::istringstream fixture(serialize(data));const auto boundary=Store::build(fixture);
            for(const auto& text:{so,os}){
                const auto profile=check(boundary,data,text,n>=8?n:0);
                const auto& target=profile.patterns.at(1).reduction;
                if(enabled&&n>=8)require(target.opens==0&&target.decoded_bytes==0,"boundary exact degree opens/decode absent");
                else require(target.opens==n,"boundary exact legacy probe count");
                auto ordered=parse(text+" ORDER BY ?a LIMIT 3");
                Rows actual;boundary.select(ordered,[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());});
                auto expected=oracle(data,parse(text));
                // ORDER BY compares the RDF IRI lexical value, not the
                // surrounding serialization brackets (bound1 < bound10).
                const auto iri=[](const Rows::value_type& row){
                    require(row.size()==1&&row[0].size()>=2&&row[0].front()=='<'&&row[0].back()=='>',"one exact projected IRI");
                    return std::string_view(row[0]).substr(1,row[0].size()-2);
                };
                std::sort(expected.begin(),expected.end(),[&](const auto& lhs,const auto& rhs){return iri(lhs)<iri(rhs);});
                if(expected.size()>3)expected.resize(3);
                require(actual==expected,"exact RDF IRI lexical ORDER BY LIMIT including duplicates across threshold");
            }
            check(boundary,data,"SELECT ?a { ?a <urn:seed> <urn:yes> . ?a <urn:p> <urn:b0> }",0);
            check(boundary,data,"SELECT ?a { ?a <urn:seed> <urn:yes> . ?a <urn:p> ?a }",0);
            check(boundary,data,"SELECT ?a { ?a <urn:seed> <urn:yes> . ?a ?p ?b }",0);
            std::stop_source stopped;stopped.request_stop();std::size_t rows=0;bool cancelled=false;
            try{boundary.profile_join(parse(so),Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++rows;},stopped.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&rows==0,"boundary pre-cancellation preserves no output");
        }
        // Exact previously guarded six-class NATURAL timing fixture (no timing).
        // Seed-prefix physical work must remain legacy for every class;
        // only the two 128-candidate positive target checks may change.
        {
            Set natural_data=triples;
            natural_data.insert({"<urn:yes>","<urn:end>","<urn:ok>"});
            std::istringstream ni(serialize(natural_data));const auto natural=Store::build(ni);
            const std::string prefix="SELECT ?a { ?a <urn:seed> ?c . ?c <urn:end> <urn:ok> . ";
            const std::array<std::string,6> queries{
                prefix+"?a <urn:p> ?b }",prefix+"?b <urn:q> ?a }",
                prefix+"?a <urn:p> <urn:b0> }",prefix+"?a <urn:p> ?a }",
                prefix+"?a ?p ?b }",prefix+"?a <urn:p> ?b . ?b <urn:tail> <urn:yes> }"};
            const std::array<std::vector<std::uint64_t>,6> baseline_opens{{
                {2,1,128},{2,1,128},{97,1,1},{2,1,128},{2,1,128},{2,1,130,1}}};
            const std::array<std::vector<std::uint64_t>,6> baseline_decode{{
                {329,4,6504},{329,4,5718},{5505,4,272},{329,4,3127},{329,4,6994},{329,4,6578,4}}};
            for(unsigned c=0;c<queries.size();++c){
                const auto q=parse(queries[c]);Rows actual;
#ifdef TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS
                Hook hook;
#endif
                const auto profile=natural.profile_runtime(q,[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());});
                std::sort(actual.begin(),actual.end());
                require(actual==oracle(natural_data,q),"natural original exact BGP bag");
                require(profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin&&profile.patterns.size()==baseline_opens[c].size(),"natural actual semijoin and full profile");
                for(unsigned k=0;k<profile.patterns.size();++k){
                    const auto& r=profile.patterns[k].reduction;
                    const bool target=enabled&&c<2&&k==2;
                    require(r.opens==(target?0:baseline_opens[c][k])&&r.decoded_bytes==(target?0:baseline_decode[c][k]),"target-only change and tiny prefix exact legacy physical profile");
                }
#ifdef TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS
                require(degree_probes==(enabled&&c<2?128:0),"only large natural target admitted, no tiny prefix probe");
#endif
            }
        }
        // Disabled or enabled: pre-cancel and no output.
        {
            std::stop_source stop;stop.request_stop();std::size_t rows=0;bool cancelled=false;
            try{store.profile_join(parse(so),Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++rows;},stop.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&rows==0,"pre-cancellation preserved");
        }
#ifdef TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS
        if(enabled){
            Hook hook;std::stop_source stop;cancel_probe=&stop;std::size_t rows=0;bool cancelled=false;
            try{store.profile_join(parse(so),Store::JoinAlgorithm::Candidate,[&](const Store::Row&){++rows;},stop.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&rows==0&&degree_probes==1,"per-candidate cancellation");
        }
#endif
        // Actual disk/WAL read after one inserted triple, never eager shortcut.
        struct Temp {
            std::filesystem::path p;
            Temp(){
                auto root=std::filesystem::temp_directory_path();
                std::random_device random;
                for(unsigned i=0;i<16;++i){
                    auto trial=root/("triplebit-degree-audit-"+std::to_string(random())+"-"+std::to_string(random()));
                    if(std::filesystem::create_directory(trial)){p=std::move(trial);return;}
                }
                throw std::runtime_error("scratch directory creation");
            }
            ~Temp(){std::error_code e;std::filesystem::remove_all(p,e);}
        } temp;
        auto path=temp.p/"graph.tb";store.save(path);
        Triple inserted{term("a",4),"<urn:p>","<urn:new>"};
        std::istringstream patch(serialize(Set{inserted}));
        require(Store::edit_snapshot(path,patch,Store::Edit::Insert,64*1024*1024)==1,"overlay insertion");
        triples.insert(inserted);
        const auto disk=Store::open_disk(path,64*1024*1024);
        check(disk,triples,so,0,true);
        std::cout<<"domain-degree exact qualification passed (no latency assertion)\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
