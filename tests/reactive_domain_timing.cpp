// RDP build-only exact immutable query timing source. Never launched by build CI.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cerrno>
#include <unistd.h>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#if defined(TRIPLEBIT_REACTIVE_DOMAIN_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS)
#error Timing pair must contain no diagnostic hooks
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error First isolated RDP timing pair intentionally holds other optional modes OFF
#endif
using Store=triplebit::Store; using Query=triplebit::Query;
using Triple=std::array<std::string,3>;using Set=std::set<Triple>;using Rows=std::vector<std::vector<std::string>>;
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
Set skew(unsigned n,unsigned fan,unsigned out,unsigned rare){
    Set t;
    for(unsigned i=0;i<n;++i)for(unsigned j=0;j<fan;++j)t.insert({term("x",i),"<urn:seed>",term("a",j)});
    for(unsigned i=0;i<n;++i)for(unsigned j=0;j<out;++j)t.insert({term("x",i),"<urn:bridge>",term("y",i*out+j)});
    for(unsigned i=0;i<rare;++i)for(unsigned j=0;j<n*out/rare;++j)t.insert({term("y",i),"<urn:tail>",term("b",j)});
    return t;
}
constexpr auto chain="SELECT ?x ?y ?a ?b { ?x <urn:seed> ?a . ?x <urn:bridge> ?y . ?y <urn:tail> ?b }";
static bool prework_barrier() noexcept {
  constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
  unsigned char grant=0, extra=0;
  ssize_t k;
  do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
  if(k!=0)return false;
  do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
  if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
  do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
  if(k!=1||grant!='G')return false;
  do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
  return k==0;
}

struct Fixture {Set triples;std::string query;unsigned repeats;bool star=false;};
Fixture fixture(unsigned cls){
    const std::string projected="SELECT ?x { ?x <urn:seed> ?a . ?x <urn:bridge> ?y . ?y <urn:tail> ?b }";
    if(cls==0)return {skew(128,4,8,8),projected,512};
    if(cls==1)return {skew(64,4,32,2),projected,512};
    if(cls==6)return {skew(32,1,32,8),projected,1024};
    if(cls==7)return {skew(128,1,8,8),projected,1024};
    Set t;
    if(cls==5){
        t={{"<urn:x0>","<urn:seed>","<urn:x0>"},{"<urn:x0>","<urn:seed>","<urn:x1>"},{"<urn:x0>","<urn:bridge>","<urn:y0>"},{"<urn:y0>","<urn:tail>","<urn:b0>"}};
        return {t,"SELECT ?x { ?x <urn:seed> ?x . ?x <urn:bridge> ?y . ?y <urn:tail> ?b }",16384};
    }
    for(unsigned i=0;i<16;++i){
        if(cls==2){t.insert({term("x",i),"<urn:seed>",term("a",i)});t.insert({term("x",i),"<urn:bridge>",term("y",i)});t.insert({term("y",i),"<urn:tail>",term("b",i)});}
        else if(cls==3){t.insert({term("x",i),"<urn:seed>",term("a",i)});t.insert({term("x",i),"<urn:bridge>",term("y",i)});t.insert({term("x",i),"<urn:tail>",term("b",i)});}
        else if(cls==4){t.insert({term("x",i),"<urn:seed>",term("y",i)});t.insert({term("y",i),"<urn:bridge>",term("z",i)});t.insert({term("z",i),"<urn:tail>",term("x",(i+1)%16)});}
    }
    if(cls==2)return {t,projected,8192};
    if(cls==3)return {t,"SELECT ?x { ?x <urn:seed> ?a . ?x <urn:bridge> ?y . ?x <urn:tail> ?b }",8192,true};
    if(cls==4)return {t,"SELECT ?x { ?x <urn:seed> ?y . ?y <urn:bridge> ?z . ?z <urn:tail> ?x }",8192};
    throw std::logic_error("unexpected timing class");
}
constexpr unsigned warmups=16,group=64;
// Canonical supplementary fingerprint; full lexical sorted bag equality is
// checked after every sample. Empty bag has canonical offset fingerprint.
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto byte=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){require(row.size()==1,"one projected endpoint");
        for(unsigned char c:row.front())byte(c);byte(0);}
    return h;
}
void run_class(unsigned cls,const Fixture& f){
    const auto store=build(f.triples);const auto query=parse(f.query);const auto expected=oracle(f.triples,query);
    Rows plan_rows;const auto plan=store.profile_runtime(query,[&](const Store::Row& x){plan_rows.emplace_back(x.begin(),x.end());});
    std::sort(plan_rows.begin(),plan_rows.end());
    const auto strategy=f.star?triplebit::QueryPlan::Strategy::MergeJoin:triplebit::QueryPlan::Strategy::SemiJoin;
    require(plan_rows==expected&&plan.actual_strategy==strategy,"exact normal runtime strategy and admission bag");
    std::cout<<"CLASS "<<cls<<" "<<(f.star?"M":"S")<<" "<<expected.size()<<" "<<fingerprint(expected)<<" "<<warmups<<" "<<f.repeats<<"\n"<<std::flush;
    require(f.repeats>0&&f.repeats<=16384,"bounded per-class timing buffer");
    std::vector<std::int64_t> times(f.repeats);
    for(unsigned i=0;i<warmups+f.repeats;++i){
        Rows actual;
        const auto start=std::chrono::steady_clock::now();
        store.select(query,[&](const Store::Row& x){actual.emplace_back(x.begin(),x.end());});
        const auto end=std::chrono::steady_clock::now();
        // The timer includes query/row materialization, not sorting or exact
        // independent verification. Every warmup and sample is checked.
        std::sort(actual.begin(),actual.end());
        require(actual==expected,"exact projected bag on every execution");
        if(i<warmups)continue;
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        require(ns>0&&ns<10000000000LL,"bounded positive sample time");
        times[i-warmups]=ns;
    }
    // Emit only after all timed queries in this class finish, so the
    // receipt pipe and flushing cannot periodically perturb samples.
    for(unsigned offset=0;offset<f.repeats;offset+=group){
        const auto used=std::min(group,f.repeats-offset);
        std::cout<<"TIMES "<<cls<<" "<<offset<<" "<<used;
        for(unsigned k=0;k<used;++k)std::cout<<" "<<times[offset+k];
        std::cout<<"\n";
    }
    std::cout<<std::flush;
    require(bool(std::cout),"complete timing receipt output");
}
int main(){
    if(!prework_barrier())return 2;
    try{
        std::cout<<"SCOPE RDP\n";
        unsigned total=0;
        for(unsigned cls=0;cls<8;++cls){const auto f=fixture(cls);run_class(cls,f);total+=f.repeats;}
        std::cout<<"DONE 8 "<<total<<"\n";
        return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
