// RMWG separate CLEAN timing helper candidate; not the prior untimed driver.
// Fixed public APIs, no diagnostic hooks, no files; untimed --qualify or no-argument timing.
#include <triplebit.hpp>
#include "fixtures.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <functional>
#include <iostream>
#include <limits>
#include <numeric>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
namespace {
using namespace rmwg_focus;
using triplebit::Store;
using triplebit::Query;
using Rows=std::vector<Row>;
using Clock=std::chrono::steady_clock;
constexpr std::size_t samples=384,warmups=32,case_count=37,metadata=56;
constexpr std::uint64_t measured_calls=1413120;
constexpr std::uint64_t all_calls=1414304;
constexpr std::size_t record_size=metadata+4*samples,header_size=64,trailer_size=32;
constexpr std::size_t wire_size=header_size+case_count*record_size+trailer_size;
constexpr std::size_t qual_wire_size=header_size+case_count*metadata+trailer_size;
constexpr std::uint64_t qual_calls=3*case_count;
static_assert(qual_wire_size==2168&&qual_calls==111);
static_assert(Clock::is_steady&&wire_size==59000&&wire_size<=65536);
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP) && TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP == 1
constexpr unsigned role=1;
#elif !defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP)
constexpr unsigned role=0;
#else
#error fixed clean matched role
#endif
unsigned fixed_inner(std::string_view id,std::size_t rows){
    // Frozen roster, based solely on fixture class, never observed timing.
    for(auto s:{"explain","K1","K33","pre_cancel","missing_predicate","limit","ask","bound_endpoint","filter","repeated_leaf"})
        if(id==s)return 256;
    return rows>=128?32:64;
}
std::uint64_t wall_ns(Clock::time_point a,Clock::time_point b){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    if(n<=0)throw std::logic_error("positive class wall");
    return static_cast<std::uint64_t>(n);
}
void need(bool b,const char* why){if(!b)throw std::logic_error(why);}
Query parsed(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Store make_store(const Fixture& f){
    std::istringstream in(triples(f));auto store=Store::build(in);
    std::uint64_t count=anchors(f);for(const auto& s:f.streams)count+=s.size();
    need(store.size()==count,"exact unique triples");return store;
}
// Complete canonical lexical form, exactly five ASCII digits, injective
// conversion to the same fixture IDs. Never allocate a string in the sink.
N exact_id(std::string_view raw){
    constexpr std::string_view prefix="<urn:rmwg:e";
    need(raw.starts_with(prefix)&&raw.size()==prefix.size()+6&&raw.back()=='>',"exact lexical term");
    N token=0;
    for(char c:raw.substr(prefix.size(),5)){need(c>='0'&&c<='9',"exact lexical digit");token=10*token+static_cast<N>(c-'0');}
    need(token!=0,"nonzero lexical term");return ident(token);
}
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto word=[&](N n){for(unsigned j=0;j<4;++j){h^=(n>>(8*j))&255U;h*=1099511628211ULL;}};
    for(const auto& row:rows){word(static_cast<N>(row.size()));for(auto x:row)word(x);}return h;
}
struct Sink {
    Rows reference;const bool bag;const std::size_t width;
    std::vector<N> slot;std::vector<std::size_t> order;std::size_t seen=0;
    Sink(Rows rows,bool unordered):reference(std::move(rows)),bag(unordered),width(reference.empty()?0:reference.front().size()),
        slot(bag?reference.size()*width:0),order(bag?reference.size():0){
        need(reference.size()<=4096&&width<=34,"fixed expected shape");
        for(const auto& r:reference)need(r.size()==width,"expected row width");
        if(bag)std::sort(reference.begin(),reference.end());
    }
    void reset() noexcept {seen=0;}
    void add(const Store::Row& row){
        need(seen<reference.size()&&row.size()==width,"exact callback count/width");
        for(std::size_t j=0;j<width;++j){
            const auto id=exact_id(row[j]);
            if(bag)slot[seen*width+j]=id;
            else need(id==reference[seen][j],"exact ordered lexical row");
        }
        ++seen;
    }
    // Untimed per-call bag verification. No callback view escapes. Reuses
    // preallocated order vector and numeric row storage, no sort allocation.
    void verify(){
        need(seen==reference.size(),"exact callback closure");
        if(!bag)return;
        std::iota(order.begin(),order.end(),std::size_t{0});
        auto first=[&](std::size_t i){return slot.begin()+i*width;};
        std::sort(order.begin(),order.end(),[&](std::size_t a,std::size_t b){
            return std::lexicographical_compare(first(a),first(a)+width,first(b),first(b)+width);
        });
        for(std::size_t i=0;i<order.size();++i)
            need(std::equal(first(order[i]),first(order[i])+width,reference[i].begin()),"exact bag lexical row/multiplicity");
    }
};
Fixture small(unsigned k){Fixture f{"fixed_small",{},{}};for(unsigned i=0;i<k;++i){f.streams.push_back(seq(1,2));f.roles.push_back(i%2?128:0);}return f;}
std::string select(std::string where,std::string projection="?h ?x0 ?x1 "){return "SELECT "+projection+"WHERE { "+where+" }";}
enum class Api:unsigned { Select,Worker2,Profile,Explain,Forced,Ask,Dataset,PreCancel };
struct Prepared {Query q;Rows ref;bool bag=false;Api api=Api::Select;int plan=-1;bool named=false;};
Prepared prepare(const Fixture& f,std::string_view id){
    Prepared p{parsed(query(f)),expected(f)};
    if(id=="worker2"){p.bag=true;p.api=Api::Worker2;}
    else if(id=="profile"){p.bag=true;p.api=Api::Profile;p.plan=6;}
    else if(id=="explain"){p.ref.clear();p.api=Api::Explain;p.plan=6;}
    else if(id=="forced_indexed"){p.bag=true;p.api=Api::Forced;p.plan=4;}
    else if(id=="ask"){p.ref.clear();p.api=Api::Ask;p.plan=-3;p.q=parsed("ASK WHERE { "+where(f)+" }");}
    else if(id=="distinct"){p.bag=true;p.q=parsed("SELECT DISTINCT ?h ?x0 ?x1 WHERE { "+where(f)+" }");}
    else if(id=="limit"){p.ref.resize(1);p.q=parsed(query(f)+" LIMIT 1");}
    else if(id=="offset"){p.ref.erase(p.ref.begin());p.q=parsed(query(f)+" OFFSET 1");}
    else if(id=="order_desc"){std::reverse(p.ref.begin(),p.ref.end());p.q=parsed(query(f)+" ORDER BY DESC(?h)");}
    else if(id=="filter"){p.ref.resize(1);p.q=parsed(select(where(f)+"FILTER(?h=<urn:rmwg:e01900>)"));}
    else if(id=="repeated_leaf"){p.ref.clear();p.q=parsed(select("?h "+predicate(0)+" ?x . ?x "+predicate(1)+" ?h .","?h ?x "));}
    else if(id=="bound_endpoint"){p.ref={Row{p.ref[0][0],p.ref[0][2]}};p.q=parsed(select("?h "+predicate(0)+" "+term(1900)+" . ?x1 "+predicate(1)+" ?h .","?h ?x1 "));}
    else if(id=="subquery"){p.bag=true;p.q=parsed(select("{ SELECT ?h ?x0 WHERE { ?h "+predicate(0)+" ?x0 . } } ?x1 "+predicate(1)+" ?h ."));}
    else if(id=="from_named"||id=="graph_named"){
        p.bag=true;p.api=Api::Dataset;p.named=true;
        if(id=="from_named")p.q=parsed("SELECT ?h ?x0 ?x1 FROM <urn:rmwg:n> WHERE { "+where(f)+" }");
        else p.q=parsed(select("GRAPH <urn:rmwg:n> { "+where(f)+" }"));
    }
    else if(id=="K33")p.bag=true;
    else if(id=="default_dataset_delegate")p.api=Api::Dataset;
    else if(id=="repeated_projection"){p.q.projection={"h","h"};for(auto& r:p.ref)r={r[0],r[0]};}
    else if(id=="omitted_projection"){p.q.projection={"h","x1"};for(auto& r:p.ref)r={r[0],r[2]};}
    else if(id=="missing_predicate"){p.ref.clear();p.q=parsed(select("?h "+predicate(0)+" ?x0 . ?x1 <urn:rmwg:missing> ?h ."));}
    else if(id=="pre_cancel"){p.ref.clear();p.api=Api::PreCancel;p.plan=-2;}
    else need(id==f.name||id=="K1","unknown fixed timing case");
    return p;
}
std::uint32_t ns(Clock::time_point start,Clock::time_point end,bool zero=false){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
    need(n>=0&&(zero||n>0)&&static_cast<std::uint64_t>(n)<=std::numeric_limits<std::uint32_t>::max(),"bounded monotonic nanoseconds");
    return static_cast<std::uint32_t>(n);
}
struct Packet {
    std::array<unsigned char,wire_size> bytes{};std::size_t cases=0,callback_checks=0;std::uint64_t checked_calls=0;
    void put(std::size_t off,std::uint64_t v,unsigned n){
        need(n<=8&&off+n<=bytes.size(),"packet bounds");
        for(unsigned i=0;i<n;++i){bytes[off+i]=static_cast<unsigned char>(v&255);v>>=8;}need(v==0,"packet integer bounds");
    }
    void text(std::size_t at,std::string_view s){need(at+s.size()<=bytes.size(),"packet text bounds");for(char c:s)bytes[at++]=static_cast<unsigned char>(c);}
    void init(bool qualify){
        if(qualify){
            text(0,"RMWGQ001");put(8,1,2);put(10,role,2);put(12,case_count,2);put(18,6,2);put(20,metadata,2);put(40,qual_calls,8);return;
        }
        text(0,"RMWGP002");put(8,2,2);put(10,role,2);put(12,case_count,2);put(14,samples,2);put(16,warmups,2);put(18,6,2);put(20,record_size,2);
        std::array<std::uint32_t,4096> clocks{};
        for(auto& v:clocks){auto a=Clock::now();auto b=Clock::now();v=ns(a,b,true);}
        std::sort(clocks.begin(),clocks.end());need(clocks[2047]>0,"clock granularity");
        put(24,clocks.front(),4);put(28,clocks[2047],4);put(32,clocks[4055],4);
        put(40,all_calls,8);put(48,measured_calls,8);
    }
    void run(const Fixture& f,std::string_view id,bool qualify){
        need(cases<case_count,"fixed case cap");
        const auto store=make_store(f);const auto count=store.size();
        auto p=prepare(f,id);Sink sink(std::move(p.ref),p.bag);
        std::optional<triplebit::Dataset> ds;
        if(p.api==Api::Dataset){ds.emplace(store);if(p.named)ds->add_graph("<urn:rmwg:n>",store);}
        std::stop_source stopped;stopped.request_stop();
        const std::function<void(const Store::Row&)> cb=[&](const Store::Row& row){sink.add(row);};
        const auto invoke=[&]()->int{
            switch(p.api){
                case Api::Select:store.select_parallel(p.q,cb,1);return -1;
                case Api::Worker2:store.select_parallel(p.q,cb,2);return -1;
                case Api::Profile:return static_cast<int>(store.profile(p.q,cb).plan.strategy);
                case Api::Explain:return static_cast<int>(store.explain(p.q).strategy);
                case Api::Forced:return static_cast<int>(store.profile_join(p.q,Store::JoinAlgorithm::Indexed,cb).plan.strategy);
                case Api::Ask:need(store.ask(p.q),"exact ASK answer");return -3;
                case Api::Dataset:ds->select(p.q,cb);return -1;
                case Api::PreCancel:
                    try{store.select_parallel(p.q,cb,1,stopped.get_token());}
                    catch(const std::runtime_error& e){need(std::string_view(e.what())=="query cancelled","exact pre-cancel terminal");return -2;}
                    throw std::logic_error("pre-cancel absent");
            }throw std::logic_error("bad fixed API");
        };
        const auto checked=[&](bool timed){
            sink.reset();auto a=Clock::now();const int plan=invoke();auto b=Clock::now();
            // Timer encloses query call and its sink, not full bag replay.
            sink.verify();need(plan==p.plan&&store.size()==count,"exact plan/control result and immutable graph");
            ++checked_calls;return timed?ns(a,b):0;
        };
        if(qualify){
            // Same public invocation and exact lexical sink; no timer, warmup, or measured loop.
            for(unsigned phase=0;phase<3;++phase){
                sink.reset();const int plan=invoke();sink.verify();
                need(plan==p.plan&&store.size()==count,"exact qualification plan/control and immutable graph");++checked_calls;
            }
        }else for(std::size_t i=0;i<warmups;++i)checked(false);
        const auto at=header_size+cases*(qualify?metadata:record_size);
        put(at,cases,2);put(at+2,static_cast<unsigned>(p.api),2);put(at+4,p.bag?1:0,2);put(at+6,sink.width,2);
        put(at+8,sink.reference.size(),4);put(at+12,count,4);put(at+16,static_cast<std::uint16_t>(p.plan),2);
        put(at+18,qualify?0:warmups,2);put(at+20,qualify?0:samples,2);put(at+24,fingerprint(sink.reference),8);
        const unsigned inner=fixed_inner(id,sink.reference.size());
        if(qualify){put(at+48,inner,4);put(at+52,3,4);++cases;return;}
        std::uint64_t total=0;
        const auto class_start=Clock::now();
        for(std::size_t i=0;i<samples;++i){
            // Rotate a predeclared sample position; store one actual query
            // duration, not a batch average or a selected best time.
            for(unsigned j=0;j<inner;++j){
                const auto d=checked(true);total+=d;
                if(j==i%inner)put(at+metadata+4*i,d,4);
            }
        }
        const auto elapsed=wall_ns(class_start,Clock::now());
        need(elapsed>=total,"class wall encloses all API intervals");
        put(at+32,total,8);put(at+40,elapsed,8);put(at+48,inner,4);put(at+52,samples*inner,4);++cases;
    }
    // Untimed exact clean callback sentinel controls; no injected cursor hook.
    void closure(const Fixture& f,std::size_t stop_at,bool throwing){
        const auto store=make_store(f);const auto before=store.size();const auto q=parsed(query(f));
        auto ref=expected(f);need(stop_at>0&&stop_at<=ref.size(),"fixed stop ordinal");
        ref.resize(stop_at);Sink sink(std::move(ref),false);
        std::stop_source stop;bool seen=false;
        const std::function<void(const Store::Row&)> cb=[&](const Store::Row& row){
            sink.add(row);if(sink.seen==stop_at){if(throwing)throw std::runtime_error("RMWG exact callback sentinel");stop.request_stop();}
        };
        try{store.select_parallel(q,cb,1,stop.get_token());}
        catch(const std::runtime_error& e){need(std::string_view(e.what())==(throwing?"RMWG exact callback sentinel":"query cancelled"),"exact callback terminal");seen=true;}
        need(seen&&store.size()==before,"callback termination and immutable graph");sink.verify();++callback_checks;
    }
    void finish(bool qualify){
        need(cases==case_count&&callback_checks==12&&checked_calls==(qualify?qual_calls:all_calls),"complete fixed query and callback roster");
        const auto size=qualify?qual_wire_size:wire_size;
        put(36,callback_checks,2);text(size-trailer_size,qualify?"RMWG_QUAL_CLOSED_V1":"RMWG_TIMING_CLOSED_V2");
        std::cout.write(reinterpret_cast<const char*>(bytes.data()),static_cast<std::streamsize>(size));
        need(static_cast<bool>(std::cout),"raw receipt write");
    }
};
}
int main(int argc,char** argv){
    try{
        const bool qualify=argc==2&&std::string_view(argv[1])=="--qualify";
        need(argc==1||qualify,"fixed native argv");Packet packet;packet.init(qualify);auto all=fixtures();
        const auto& sparse=all.at(1);const auto& dup=all.at(12);const auto& streamed=all.at(14);
        auto callbacks=[&]{
            packet.closure(sparse,1,false);packet.closure(sparse,75,false);packet.closure(sparse,149,false);
            packet.closure(dup,13,false);packet.closure(sparse,1,true);packet.closure(dup,13,true);
        };
        callbacks();
        for(const auto& f:all)packet.run(f,f.name,qualify);
        for(const auto* id:{"worker2","profile","explain","forced_indexed","ask","distinct","limit","offset","order_desc","filter","repeated_leaf","bound_endpoint","subquery","from_named","graph_named"})packet.run(sparse,id,qualify);
        for(unsigned k:{1U,33U}){auto f=small(k);packet.run(f,k==1?"K1":"K33",qualify);}
        packet.run(sparse,"default_dataset_delegate",qualify);packet.run(dup,"repeated_projection",qualify);packet.run(streamed,"omitted_projection",qualify);
        packet.run(sparse,"missing_predicate",qualify);packet.run(sparse,"pre_cancel",qualify);
        callbacks();packet.finish(qualify);return 0;
    }catch(const std::exception& e){std::cerr<<"RMWG timing correctness HOLD: "<<e.what()<<'\n';return 1;}
}
