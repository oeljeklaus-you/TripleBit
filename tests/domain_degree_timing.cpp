// Static qualification draft: exact SP/OP existential-domain reduction.
// Native execution requires separately approved independent CI.
#include <triplebit.hpp>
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
using Rows=std::vector<std::vector<std::string>>;
using Set=std::set<Triple>;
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

#include <chrono>
#include <cstdint>
#include <cerrno>
#include <unistd.h>
#include <iomanip>
#include <limits>
#if defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS)
#error Timing build must not contain diagnostic work hooks
#endif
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

constexpr unsigned rounds=256, warmups=64;
constexpr std::array<unsigned,6> block_sizes{32,32,16,128,16,16};
constexpr unsigned total_samples=61440;
static_assert(rounds*(32+32+16+128+16+16)==total_samples);
// Canonical supplementary fingerprint. Exact equality to the independent
// string multiset is checked on EVERY warmup/sample, not hash-only.
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto byte=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){require(row.size()==1,"one projected endpoint");
        for(unsigned char c:row.front())byte(c);byte(0);}
    return h;
}
void prepare_class(unsigned cls,const Store& store,const Query& q,const Rows& expected){
    Rows plan_rows;
    const auto profile=store.profile_runtime(q,[&](const Store::Row& x){plan_rows.emplace_back(x.begin(),x.end());});
    std::sort(plan_rows.begin(),plan_rows.end());
    require(plan_rows==expected&&profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,
            "normal SemiJoin and exact warm profile");
    require(profile.patterns.size()==q.patterns.size(),"exact profile pattern inventory");
    const auto hash=fingerprint(expected);
    std::cout<<"CLASS "<<cls<<" "<<expected.size()<<" "<<hash<<" "<<warmups
             <<" "<<(rounds*block_sizes.at(cls))<<" "<<profile.patterns.size()<<"\n";
    for(unsigned p=0;p<profile.patterns.size();++p){
        const auto& stat=profile.patterns[p].reduction;
        std::cout<<"P "<<cls<<" "<<p<<" "<<stat.opens<<" "<<stat.decoded_bytes<<"\n";
    }
    for(unsigned i=0;i<warmups;++i){
        Rows actual;
        store.select(q,[&](const Store::Row& x){actual.emplace_back(x.begin(),x.end());});
        std::sort(actual.begin(),actual.end());
        require(actual==expected,"exact warmup projected multiset");
    }
}

// Each class owns a contiguous fixed slice; all 61,440 samples are
// retained in original per-class round order. No output during sampling.
constexpr unsigned class_offset(unsigned cls){
    unsigned offset=0;
    for(unsigned c=0;c<cls;++c)offset+=rounds*block_sizes[c];
    return offset;
}
static_assert(class_offset(6)==total_samples);
void run_block(unsigned round,unsigned cls,const Store& store,const Query& q,const Rows& expected,
               std::vector<std::uint64_t>& timings){
    const auto offset=class_offset(cls)+round*block_sizes.at(cls);
    const auto count=block_sizes.at(cls);
    for(unsigned i=0;i<count;++i){
        Rows actual;
        const auto start=std::chrono::steady_clock::now();
        store.select(q,[&](const Store::Row& x){actual.emplace_back(x.begin(),x.end());});
        const auto end=std::chrono::steady_clock::now();
        std::sort(actual.begin(),actual.end());
        require(actual==expected,"exact complete projected multiset");
        const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        // Fixed 9-digit duration bound keeps maximum output below 1 MiB.
        require(ns>0&&ns<1000000000LL,"bounded positive sample time");
        timings.at(offset+i)=static_cast<std::uint64_t>(ns);
    }
}
void emit_block(unsigned round,unsigned cls,const Rows& expected,const std::vector<std::uint64_t>& timings){
    const auto count=block_sizes.at(cls);
    const auto offset=class_offset(cls)+round*count;
    std::cout<<"B "<<round<<" "<<cls<<" "<<(round*count)<<" "<<count<<" "
             <<expected.size()<<" "<<fingerprint(expected);
    for(unsigned i=0;i<count;++i)std::cout<<" "<<timings.at(offset+i);
    std::cout<<"\n";
}

int main(){
    if(!prework_barrier())return 2;
    try {
        std::cout<<"DEGREE LONG V1\n";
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
        triples.insert({"<urn:yes>","<urn:end>","<urn:ok>"});
        std::istringstream input(serialize(triples));const auto store=Store::build(input);

        const std::string prefix="SELECT ?a { ?a <urn:seed> ?c . ?c <urn:end> <urn:ok> . ";
        const std::array<std::string,6> queries{
            prefix+"?a <urn:p> ?b }",prefix+"?b <urn:q> ?a }",
            prefix+"?a <urn:p> <urn:b0> }",prefix+"?a <urn:p> ?a }",
            prefix+"?a ?p ?b }",prefix+"?a <urn:p> ?b . ?b <urn:tail> <urn:yes> }"};
        const auto wall=std::chrono::steady_clock::now();
        std::vector<Query> parsed;
        std::vector<Rows> expected;
        for(unsigned i=0;i<queries.size();++i){
            parsed.push_back(parse(queries[i]));
            expected.push_back(oracle(triples,parsed.back()));
            prepare_class(i,store,parsed.back(),expected.back());
        }
        // Preallocate all samples after the required G/EOF and before timing.
        // The 491,520-byte fixed-size vector does not allocate during sampling.
        std::vector<std::uint64_t> timings(total_samples,0);
        // Predeclared rotation distributes short control blocks throughout
        // each arm, including the repeated-variable focus. Identical both arms.
        for(unsigned round=0;round<rounds;++round)
            for(unsigned step=0;step<queries.size();++step){
                const unsigned cls=(round+step)%queries.size();
                run_block(round,cls,store,parsed[cls],expected[cls],timings);
            }
        // Emit the exact original chronological frames only when ALL calls
        // completed, eliminating measurement interference from receipt I/O.
        for(unsigned round=0;round<rounds;++round)
            for(unsigned step=0;step<queries.size();++step){
                const unsigned cls=(round+step)%queries.size();
                emit_block(round,cls,expected[cls],timings);
            }
        const auto wall_ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-wall).count();
        require(wall_ns>0,"positive total wall");
        std::cout<<"DONE 6 "<<total_samples<<" "<<wall_ns<<"\n";return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
