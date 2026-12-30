#include "storage/memory_session.hpp"
#include "storage/pljf_test.hpp"
#if defined(__linux__)
#include "storage/memory_generation.hpp"
#endif
#include <algorithm>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string_view>
#include <tuple>
#include <vector>
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Row=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Row>;
using Op=std::pair<bool,std::vector<Row>>;
constexpr unsigned n=8192;
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
std::string s(unsigned x){return "<urn:pljf:s"+std::to_string(x)+">";}
std::string o(unsigned x){return "<urn:pljf:o"+std::to_string(x)+">";}
const std::string p="<urn:pljf:p>",q="<urn:pljf:q>";
Row row(unsigned a,unsigned b,const std::string& pred=p){return {s(a),pred,o(b)};}
std::string nt(const Row& t){return std::get<0>(t)+" "+std::get<1>(t)+" "+std::get<2>(t)+" . ";}
std::string request(const std::vector<Op>& ops){
    std::string text;
    for(const auto& [add,rows]:ops){
        if(!text.empty())text+=';';
        text+=add?"INSERT DATA { ":"DELETE DATA { ";
        for(const auto& t:rows)text+=nt(t);
        text+='}';
    }
    return text;
}
Rows initial(){
    Rows a;
    for(unsigned i=0;i<n;++i)a.insert(row(i,i));
    a.insert(row(1,0,q));
    return a;
}
Store store(const Rows& a){
    std::string text;for(const auto& t:a)text+=nt(t)+"\n";
    std::istringstream in(text);return Store::build(in);
}
MemorySession::Staged stage(const Store& g,const std::string& text,std::stop_token stop={}){
    std::istringstream in(text);return MemorySession::stage(g,in,stop);
}
Rows full(const Store& g){
    std::istringstream q("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    Rows a;unsigned total=0;g.select(triplebit::parse_query(q),[&](const Store::Row& r){
        need(r.size()==3,"projected row width");a.emplace(r[0],r[1],r[2]);++total;
    });need(a.size()==total&&a.size()==g.size(),"exact RDF bag");return a;
}
struct Expected {Rows rows;std::uint64_t deleted=0,inserted=0;};
Expected oracle(Rows rows,const std::vector<Op>& ops){
    Expected e{std::move(rows)};
    for(const auto& [add,raw]:ops){
        const Rows unique(raw.begin(),raw.end());
        for(const auto& t:unique){
            if(add)e.inserted+=e.rows.insert(t).second;else e.deleted+=e.rows.erase(t);
        }
    }return e;
}
void batch(const Store& before,const Rows& old,const std::vector<Op>& ops,bool admitted,
           unsigned callbacks=0,unsigned probes=0,unsigned rebuilds=0,unsigned zeros=0,
           std::uint64_t decoded=0,std::uint64_t encoded=0){
    const auto wanted=oracle(old,ops);
#ifdef TRIPLEBIT_PLJF_WORK_COUNTERS
    triplebit::experimental::pljf_test::reset();
#endif
    const auto got=stage(before,request(ops));
    need(got.changes.deleted==wanted.deleted&&got.changes.inserted==wanted.inserted,
         "ordered receipt exact");
    need(full(got.store)==wanted.rows&&full(before)==old,"exact new and old RDF");
#ifdef TRIPLEBIT_PLJF_WORK_COUNTERS
    const auto w=triplebit::experimental::pljf_test::read();
#if defined(TRIPLEBIT_PRIVATE_MEMORY_PLJF) && defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY)
    if(admitted){
        need(w.admitted==1&&w.callbacks==callbacks&&w.probes==probes&&w.changed==wanted.deleted+wanted.inserted,
             "exact admitted work");
        need(w.rebuilt==rebuilds&&w.net_zero_buckets==zeros&&w.full_decode_rows==decoded&&
             w.full_encode_rows==encoded,"exact final materialization work");
    }else
#endif
    need(w.admitted==0&&w.callbacks==0&&w.probes==0&&w.rebuilt==0,"fallback or macro-off no work");
#else
    (void)admitted;(void)callbacks;(void)probes;(void)rebuilds;(void)zeros;(void)decoded;(void)encoded;
#endif
}
void cases(){
    auto seed=initial();
    // First changed stage establishes the frozen dictionary owner. ID count
    // already exceeds 16,384. Include several existing IDs under both predicates.
    auto base=stage(store(seed),request({{true,{row(0,1)}}})).store;
    seed.insert(row(0,1));
    need(full(base)==seed,"exact seed stage");
    const std::vector<Op> changed={{false,{row(1,1),row(1,1)}},{true,{row(1,2)}},{false,{row(2,2)}},{true,{row(2,3)}}};
    batch(base,seed,changed,true,4,4,1,0,n+1,2*(n+1));
    const std::vector<Op> net={{false,{row(1,1)}},{true,{row(1,1)}},{false,{row(1,1)}},{true,{row(1,1)}}};
    batch(base,seed,net,true,4,1,0,1,0,0);
    const std::vector<Op> noop={{true,{row(1,1)}},{false,{row(1,3)}},{true,{row(2,2)}},{false,{row(1,3)}}};
    batch(base,seed,noop,true,4,3,0,1,0,0);
    // Multi-predicate, empty then reinsert q; p enough repeated decoded work.
    auto multi=changed;multi.push_back({false,{row(1,0,q)}});multi.push_back({true,{row(2,1,q)}});
    batch(base,seed,multi,true,6,6,2,0,n+2,2*(n+2));
    auto erase=changed;erase.push_back({false,{row(1,0,q)}});
    batch(base,seed,erase,true,5,5,2,0,n+2,2*(n+1));
    // Existing two-op B1/P1, new term, literal, short request, cap: original path.
    batch(base,seed,{{false,{row(1,1)}},{true,{row(1,2)}}},false);
    auto novel=changed;novel.push_back({true,{{s(1),p,"<urn:pljf:novel>"}}});batch(base,seed,novel,false);
    auto literal=changed;literal.push_back({true,{{s(1),p,"\"literal\""}}});batch(base,seed,literal,false);
    auto over=net;while(over.size()<=64)over.push_back({true,{row(1,1)}});batch(base,seed,over,false);
    batch(base,seed,{{false,{row(1,0,q)}},{true,{row(1,0,q)}},{false,{row(1,0,q)}}},false);
    std::stop_source cancelled;cancelled.request_stop();bool stopped=false;
    try{(void)stage(base,request(changed),cancelled.get_token());}catch(const std::runtime_error& e){stopped=std::string_view(e.what())=="query cancelled";}
    need(stopped&&full(base)==seed,"pre-cancelled preserves immutable base");
}
#if defined(__linux__)
void generations(){
    using Owner=triplebit::experimental::MemoryGenerationOwner;
    Owner owner({2,2,10000,4*1024*1024});
    auto data=initial();std::vector<Row> allrows(data.begin(),data.end());
    for(unsigned i=0;i<allrows.size();i+=512){
        auto e=std::min<std::size_t>(allrows.size(),i+512);
        std::vector<Row> block(allrows.begin()+i,allrows.begin()+e);
        const auto r=owner.update(request({{true,block}}),owner.version());
        need(r.changes.inserted==block.size(),"owner seed");
    }
    auto v=owner.version();
    const std::vector<Op> net={{false,{row(1,1)}},{true,{row(1,1)}},{false,{row(1,1)}},{true,{row(1,1)}}};
    const auto net_result=owner.update(request(net),v);
    need(net_result.changes.deleted==2&&net_result.changes.inserted==2&&net_result.current!=v,"net-zero positive generation");
    v=owner.version();
    const auto noop=owner.update(request({{true,{row(1,1)}},{true,{row(1,1)}},{true,{row(1,1)}},{true,{row(1,1)}}}),v);
    need(noop.changes.deleted==0&&noop.changes.inserted==0&&owner.version()==v,"all-noop no generation");
}
#endif
}
int main(){
    try{cases();
#if defined(__linux__)
        generations();
#endif
        std::cout<<"PASS PLJF exact RDF receipts, old pins, positive net-zero generation, no-op and bounded fallback\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
