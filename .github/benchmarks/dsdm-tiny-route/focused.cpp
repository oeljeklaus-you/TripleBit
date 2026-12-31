// HARD validation-only current private graph tiny-dispatch trace.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "storage/dsdm_tiny_dispatch_diagnostic.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#if !defined(TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC) || TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC != 1
#error "exact validation-only trace macro required"
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || (TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE != 0 && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE != 1)
#error "exact numeric uniform DSDM role"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) || defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC)
#error "isolated tiny route trace only"
#endif
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
namespace diag=triplebit::detail::dsdm_tiny_focused;
constexpr bool enabled=TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE==1;
using Triple=std::array<unsigned,3>;
using Rows=std::set<Triple>;
using Lex=std::array<std::string,3>;
using Bag=std::set<Lex>;
using Endpoint=std::multiset<std::pair<std::string,std::string>>;
struct Op{bool insertion;std::vector<Triple> rows;};
struct Expect{std::uint64_t before,after,changed;bool insertion;};
struct Spec{std::string label;Rows initial;std::vector<Op> ops;std::vector<Expect> expected;};
void need(bool x,const char* why){if(!x)throw std::runtime_error(why);}
Rows seed(unsigned n,unsigned p=0){Rows out;for(unsigned i=0;i<n;++i)out.insert({i,p,i});return out;}
Rows plus(Rows a,const Rows& b){a.insert(b.begin(),b.end());return a;}
Op I(std::initializer_list<Triple> r){return {true,r};}
Op D(std::initializer_list<Triple> r){return {false,r};}
std::string v(unsigned i){return "<urn:dsdmtiny:v"+std::to_string(i)+">";}
std::string p(unsigned i){return "<urn:dsdmtiny:p"+std::to_string(i)+">";}
Lex lex(Triple row){return {v(row[0]),p(row[1]),v(row[2])};}
std::string rdf(Triple row){auto t=lex(row);return t[0]+" "+t[1]+" "+t[2]+" .";}
std::string request(const Op& op){
    std::string x=op.insertion?"INSERT DATA { ":"DELETE DATA { ";
    for(auto t:op.rows)x+=rdf(t)+" ";
    return x+"}";
}
Store build(const Rows& rows){
    std::string x;for(auto t:rows)x+=rdf(t)+"\n";
    std::istringstream in(x);auto s=Store::build(in);need(s.size()==rows.size(),"exact seed");return s;
}
triplebit::Query q(const std::string& t){std::istringstream s(t);return triplebit::parse_query(s);}
Bag expected(const Rows& rs){Bag r;for(auto t:rs)r.insert(lex(t));return r;}
Endpoint endpoint(const Store& store,const std::string& text){
    Endpoint r;store.select(q(text),[&](const Store::Row& row){need(row.size()==2,"endpoint width");r.emplace(row[0],row[1]);});return r;
}
void verify(const Store& store,const Rows& rs,const Rows& probes){
    auto want=expected(rs);Bag got;std::size_t n=0;
    store.select(q("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& row){
        need(row.size()==3,"full width");got.insert({std::string(row[0]),std::string(row[1]),std::string(row[2])});++n;
    });need(got==want&&n==want.size()&&store.size()==want.size(),"exact complete typed graph");
    for(auto t:probes){
        auto term=lex(t);Endpoint so,os;
        for(const auto& r:want){if(r[0]==term[0])so.emplace(r[1],r[2]);if(r[2]==term[2])os.emplace(r[0],r[1]);}
        need(endpoint(store,"SELECT ?p ?o WHERE { "+term[0]+" ?p ?o }")==so,"exact outgoing bag");
        need(endpoint(store,"SELECT ?s ?p WHERE { ?s ?p "+term[2]+" }")==os,"exact incoming bag");
        need(store.ask(q("ASK WHERE { "+rdf(t)+" }"))==rs.contains(t),"exact edge witness");
    }
    std::size_t counts=0;
    store.select(q("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"),[&](const Store::Row& row){
        need(row.size()==1&&row[0]=="\""+std::to_string(want.size())+"\"^^<http://www.w3.org/2001/XMLSchema#integer>","exact typed COUNT");++counts;
    });need(counts==1,"exact count row");
}
std::uint64_t edit(Rows& rs,const Op& op){
    std::uint64_t changed=0;
    for(auto t:op.rows)changed+=op.insertion?rs.insert(t).second:rs.erase(t);
    return changed;
}
std::vector<Spec> cases(){
    return {
    {"tiny_changed",seed(2),{D({{0,0,0}}),I({{0,0,0}})},{{2,1,1,false},{1,2,1,true}}},
    {"tiny_known_noop",seed(2),{I({{0,0,0}}),D({{0,0,1}})},{{2,2,0,true},{2,2,0,false}}},
    {"up_cross",seed(4095),{I({{0,0,1}}),I({{0,0,2}}),D({{0,0,1}})},{{4095,4096,1,true},{4096,4097,1,true},{4097,4096,1,false}}},
    {"down_cross",seed(4096),{D({{0,0,0}}),D({{1,0,1}}),I({{0,0,0}}),I({{1,0,1}}),I({{0,0,1}})},{{4096,4095,1,false},{4095,4094,1,false},{4094,4095,1,true},{4095,4096,1,true},{4096,4097,1,true}}},
    {"jump_up_multirow",seed(4094),{I({{0,0,1},{0,0,2}}),I({{0,0,3}})},{{4094,4096,2,true},{4096,4097,1,true}}},
    {"jump_down_multirow",seed(4097),{D({{0,0,0},{1,0,1},{2,0,2}}),I({{0,0,0}})},{{4097,4094,3,false},{4094,4095,1,true}}},
    {"exact_boundary_noop",seed(4096),{I({{0,0,0}}),D({{0,0,1}}),D({{0,0,0}})},{{4096,4096,0,true},{4096,4096,0,false},{4096,4095,1,false}}},
    {"tiny_bucket_large_graph",plus(seed(4096),seed(2,1)),{D({{0,1,0}}),I({{0,1,0}})},{{4098,4097,1,false},{4097,4098,1,true}}},
    {"tiny_graph_many_buckets",plus(seed(2047),seed(2048,1)),{I({{0,0,1}}),D({{0,1,0}})},{{4095,4096,1,true},{4096,4095,1,false}}},
    {"novel_at_threshold",seed(4095),{I({{0,0,10000}}),I({{0,0,10001}}),D({{0,0,99999}})},{{4095,4096,1,true},{4096,4097,1,true},{4097,4097,0,false}}},
    {"duplicate_request_rows",seed(4095),{I({{0,0,1},{0,0,1}}),I({{0,0,2},{0,0,2}})},{{4095,4096,1,true},{4096,4097,1,true}}},
    {"empty_staged_buffers",seed(4095),{I({}),D({}),I({{0,0,1}}),D({}),I({{0,0,2}})},{{4095,4096,1,true},{4096,4097,1,true}}},
    {"multi_predicate_callback",plus(seed(4095),seed(1,1)),{I({{0,0,1},{0,1,1}}),D({{0,0,1},{0,1,1}})},{{4096,4098,2,true},{4098,4096,2,false}}},
    {"tiny_unknown_delete",seed(2),{D({{9000,0,9000}}),D({{0,9,0}})},{{2,2,0,false},{2,2,0,false}}},
    {"tiny_empty_graph",{}, {I({{0,0,0}}),D({{0,0,0}})},{{0,1,1,true},{1,0,1,false}}}
    };
}
struct Scope{
    explicit Scope(diag::Trace& t){need(diag::active==nullptr,"nested trace");diag::active=&t;}
    ~Scope(){diag::active=nullptr;}
    Scope(const Scope&)=delete;Scope& operator=(const Scope&)=delete;
};
void run(const Spec& x,std::size_t& total){
    Rows probes;for(auto& op:x.ops)for(auto t:op.rows)probes.insert(t);
    if(!x.initial.empty()){probes.insert(*x.initial.begin());probes.insert(*x.initial.rbegin());}
    auto initial=build(x.initial);verify(initial,x.initial,probes);
    auto oracle=x.initial;std::string text;std::uint64_t d=0,i=0;
    for(auto& op:x.ops){if(!text.empty())text+="; ";text+=request(op);auto c=edit(oracle,op);(op.insertion?i:d)+=c;}
    std::istringstream in(text);diag::Trace trace;
    auto staged=[&]{Scope scope(trace);return MemorySession::stage(initial,in,{});}();
    need(staged.changes.deleted==d&&staged.changes.inserted==i&&trace.count==x.expected.size(),"exact multi-op receipt/callback count");
    verify(staged.store,oracle,probes);verify(initial,x.initial,probes);
    for(std::size_t j=0;j<trace.count;++j){
        auto got=trace.callbacks[j];auto w=x.expected[j];
        need(got.before==w.before&&got.after==w.after&&got.changed==w.changed&&got.insertion==w.insertion&&got.stage==(enabled&&w.before>=4096),"exact current private outer dispatch");
        std::cout<<"TINY_ROUTE "<<x.label<<' '<<j<<' '<<got.before<<' '<<got.after<<' '<<got.changed<<' '<<got.insertion<<' '<<got.stage<<'\n';
        ++total;
    }
    // Separate untraced correctness replay publishes each DATA operation into a
    // private retained value; does not claim an intermediate multi-op graph query.
    auto replay=initial;auto step=x.initial;std::uint64_t rd=0,ri=0;
    for(auto& op:x.ops){
        const Store pin=replay;const auto prior=step;auto c=edit(step,op);std::istringstream req(request(op));
        auto next=MemorySession::stage(replay,req,{});
        need(next.changes.deleted==(op.insertion?0:c)&&next.changes.inserted==(op.insertion?c:0),"exact replay receipt");
        replay=std::move(next.store);verify(replay,step,probes);verify(pin,prior,probes);(op.insertion?ri:rd)+=c;
    }
    need(step==oracle&&rd==d&&ri==i,"exact independent one-op replay");
    std::cout<<"TINY_CASE "<<x.label<<' '<<d<<' '<<i<<' '<<oracle.size()<<' '<<trace.count<<'\n';
}
}
int main(int argc,char**){
    if(argc!=1)return 2;
    try{
        std::size_t total=0;auto specs=cases();need(specs.size()==15,"exact cases");
        for(const auto& x:specs)run(x,total);
        need(total==36,"exact callback count");
        // Pre-cancel must reject before any trace callback.
        auto s=build(seed(2));std::istringstream in("INSERT DATA { "+rdf({0,0,1})+" }");
        std::stop_source stop;stop.request_stop();diag::Trace trace;bool rejected=false;
        try{Scope scope(trace);(void)MemorySession::stage(s,in,stop.get_token());}
        catch(const std::runtime_error& e){rejected=std::string(e.what())=="query cancelled";}
        need(rejected&&trace.count==0,"exact pre-cancel no callback");verify(s,seed(2),seed(2));
        std::cout<<"TINY_CANCEL 1 0\n";
        std::cout<<"TINY_TERMINAL "<<enabled<<" 15 36 1\n";
        return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
