// Fixed matched immutable REE full-class timing helper. Build CI never executes this binary.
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
#if defined(TRIPLEBIT_REE_WORK_COUNTERS) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error First isolated REE pair requires all other optional modes and diagnostics OFF
#endif
using triplebit::Store;using triplebit::Query;using triplebit::Dataset;
using Row=std::array<std::string,3>;using RDF=std::set<Row>;
using Bag=std::vector<std::vector<std::string>>;
using Answers=std::set<std::string>;
void need(bool x,const char* msg){if(!x)throw std::runtime_error(msg);}
std::string term(const std::string& tag,unsigned i){return "<urn:ree:"+tag+std::to_string(i)+">";}
std::string pred(unsigned i){return term("p",i);}
Store build(const RDF& rdf){std::ostringstream nt;for(const auto&r:rdf)nt<<r[0]<<" "<<r[1]<<" "<<r[2]<<" .\n";std::istringstream in(nt.str());return Store::build(in);}
Query parse(std::string text){std::istringstream in(std::move(text));return triplebit::parse_query(in);}
Query::Term var(const std::string& name){return {true,name};}
Query::Pattern edge(std::string a,unsigned p,std::string b){return {var(a),{false,pred(p)},var(b)};}
Query direct(std::vector<Query::Pattern> edges){Query q;q.distinct=true;q.projection={"root"};q.patterns=std::move(edges);return q;}
std::string syntax(const Query& q){
    std::string t="SELECT DISTINCT ?root WHERE { ";
    for(const auto& e:q.patterns)t+="?"+e.subject.text+" "+e.predicate.text+" ?"+e.object.text+" . ";
    return t+"}";
}
Bag collect(const Store&s,const Query&q,unsigned workers=1){Bag out;s.select_parallel(q,[&](const Store::Row&r){out.emplace_back(r.begin(),r.end());},workers);return out;}
Answers uniq(const Bag& rows){Answers a;for(const auto&r:rows)need(r.size()==1&&a.insert(r[0]).second,"exact single-column distinct result");return a;}
// Independent ordinary relational bag enumeration over lexical terms, not
// the production support/intersection algorithm. The test index is only for
// selecting the exact relevant RDF relation under already bound variables.
struct Brute {
    using Ref=const Row*;
    using Key=std::pair<std::string,std::string>;
    std::map<std::string,std::vector<Ref>> relation;
    std::map<Key,std::vector<Ref>> subjects,objects;
    explicit Brute(const RDF& rdf){for(const auto& t:rdf){relation[t[1]].push_back(&t);subjects[{t[1],t[0]}].push_back(&t);objects[{t[1],t[2]}].push_back(&t);}}
    using Binding=std::map<std::string,std::string>;
    Answers roots;std::uint64_t solutions=0;
    void visit(const Query&q,unsigned at,const Binding& b){
        if(at==q.patterns.size()){++solutions;roots.insert(b.at("root"));return;}
        const auto&e=q.patterns[at];const std::vector<Ref>* rows=nullptr;
        const auto a=b.find(e.subject.text),z=b.find(e.object.text);
        if(a!=b.end()){auto i=subjects.find({e.predicate.text,a->second});if(i!=subjects.end())rows=&i->second;}
        else if(z!=b.end()){auto i=objects.find({e.predicate.text,z->second});if(i!=objects.end())rows=&i->second;}
        else {auto i=relation.find(e.predicate.text);if(i!=relation.end())rows=&i->second;}
        if(!rows)return;
        for(const auto* r:*rows){
            if((a!=b.end()&&a->second!=(*r)[0])||(z!=b.end()&&z->second!=(*r)[2]))continue;
            Binding next=b;
            auto [s,ns]=next.try_emplace(e.subject.text,(*r)[0]);if(s->second!=(*r)[0])continue;
            auto [o,no]=next.try_emplace(e.object.text,(*r)[2]);if(o->second!=(*r)[2])continue;
            visit(q,at+1,next);
        }
    }
};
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

RDF fixture(unsigned roots=16,unsigned fan=4,bool wide=false){
    RDF x;for(unsigned r=0;r<roots;++r){
        const auto h=term("h",r);
        for(unsigned k=0;k<fan;++k){x.insert({h,pred(0),term("a",k)});x.insert({term("b",k),pred(1),h});}
        if(wide)for(unsigned k=20;k<28;++k)x.insert({h,pred(k),term("extra",0)});
    }
    return x;
}
std::vector<Query::Pattern> star(){return {edge("root",0,"a"),edge("b",1,"root")};}
struct Fixture { RDF rdf; Query q; unsigned repeats; };
Fixture timing_fixture(unsigned c){
    auto pattern=star();
    if(c==0)return {fixture(128,8),direct(pattern),8192};
    if(c==1){
        auto rdf=fixture(128,4);
        for(unsigned a=0;a<2;++a)for(unsigned k=0;k<2;++k){
            rdf.insert({term("a",a),pred(2),term("c",k)});rdf.insert({term("d",k),pred(3),term("a",a)});
            rdf.insert({term("c",k),pred(4),term("e",a)});rdf.insert({term("b",a),pred(5),term("f",k)});
        }
        pattern.push_back(edge("a",2,"c"));pattern.push_back(edge("d",3,"a"));pattern.push_back(edge("c",4,"e"));pattern.push_back(edge("b",5,"f"));
        return {std::move(rdf),direct(pattern),8192};
    }
    if(c==2)return {fixture(16,1),direct(pattern),65536};
    if(c==3)return {fixture(64,4,true),direct(pattern),4096};
    if(c==4)return {fixture(4097,4),direct(pattern),128};
    auto rdf=fixture();
    for(unsigned i=0;i<4;++i)rdf.insert({term("a",i),pred(2),term("b",i)});
    if(c==5)return {std::move(rdf),direct({pattern[0],edge("a",2,"b")}),32768};
    if(c==6)return {std::move(rdf),direct({pattern[0],pattern[1],edge("a",2,"b")}),8192};
    if(c==7)return {std::move(rdf),direct({pattern[0],pattern[0]}),32768};
    throw std::runtime_error("unexpected REE class");
}
constexpr unsigned warmups=16,group=256;
std::uint64_t fingerprint(const Answers& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto byte=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){for(unsigned char c:row)byte(c);byte(0);}
    return h;
}
void run_class(unsigned c,const Fixture& f){
    const auto store=build(f.rdf);const auto q=parse(syntax(f.q));
    need(!q.group&&q.distinct&&q.projection.size()==1&&q.patterns.size()==f.q.patterns.size(),"natural plain parsed DISTINCT projection");
    Brute brute(f.rdf);brute.visit(f.q,0,{});
    need(brute.solutions>0&&brute.roots.size()<=4097,"bounded nonempty independent lexical bag-to-set");
    need(uniq(collect(store,q))==brute.roots,"exact natural selection admission");
    std::cout<<"CLASS "<<c<<" "<<brute.solutions<<" "<<brute.roots.size()<<" "<<fingerprint(brute.roots)<<" "<<warmups<<" "<<f.repeats<<"\n"<<std::flush;
    need(f.repeats>0&&f.repeats<=65536,"bounded class buffer");
    std::vector<std::int64_t> times(f.repeats);
    for(unsigned i=0;i<warmups+f.repeats;++i){
        Bag actual;
        const auto start=std::chrono::steady_clock::now();
        store.select(q,[&](const Store::Row& x){actual.emplace_back(x.begin(),x.end());});
        const auto end=std::chrono::steady_clock::now();
        // Independent exact lexical set and duplicate rejection for every sample, outside clock.
        need(uniq(actual)==brute.roots,"complete exact DISTINCT projection, no duplicate or missing row");
        if(i<warmups)continue;
        const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        need(n>0&&n<10000000000LL,"bounded positive sample time");
        times[i-warmups]=n;
    }
    // Canonical unsigned LEB128, 1-5 bytes for each positive <10s
    // nanosecond sample. Preserve each individual value and sample order;
    // raw length framing avoids line/decimal expansion and ambiguous EOF.
    for(unsigned offset=0;offset<f.repeats;offset+=group){
        const auto used=std::min(group,f.repeats-offset);
        std::array<char,group*5> packed{};
        std::size_t size=0;
        for(unsigned k=0;k<used;++k){
            auto x=static_cast<std::uint64_t>(times[offset+k]);
            do{
                const auto byte=static_cast<unsigned char>(x&0x7f);x>>=7;
                need(size<packed.size(),"bounded canonical sample wire");
                packed[size++]=static_cast<char>(byte|(x?0x80:0));
            }while(x);
        }
        std::cout<<"TIMES "<<c<<" "<<offset<<" "<<used<<" "<<size<<"\n";
        std::cout.write(packed.data(),static_cast<std::streamsize>(size));
        std::cout<<"\n";
    }
    std::cout<<std::flush;need(bool(std::cout),"complete buffered class receipt");
}
int main(){
    if(!prework_barrier())return 2;
    try{
        std::cout<<"SCOPE REE LEB128-V1\n";unsigned total=0;
        for(unsigned c=0;c<8;++c){const auto f=timing_fixture(c);run_class(c,f);total+=f.repeats;}
        std::cout<<"DONE 8 "<<total<<"\n";
        return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
