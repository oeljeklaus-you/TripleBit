// Private A0 structural and exact dispatch fixture. Opt-in only.
#include "query/adaptive_point_index.hpp"
#include "storage/memory_generation.hpp"
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <stdlib.h>

using namespace triplebit;
using namespace triplebit::detail;
namespace ap=triplebit::detail::adaptive_point;
using experimental::MemoryGenerationOwner;
namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    static auto current(const MemoryGenerationOwner& owner){return owner.current_.load();}
};
}
void need(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string term(char c,unsigned i){return "<urn:a0:"+std::string(1,c)+":"+std::to_string(i)+">";}
std::string nt(const std::string& s,const std::string& p,const std::string& o){return s+" "+p+" "+o+" .\n";}
ap::Heat hot(Id p){
    ap::Heat h;h.predicate=p;h.rows=1024;h.probes=8192;h.samples=512;h.bytes=512*64;
    h.distinct=~std::uint64_t{0};h.queries=64;return h;
}
void admit(ap::State& st,Id p){
    st.current[0]=hot(p);st.complete_window();need(!st.pending.predicate,"one window cannot admit");
    st.current[0]=hot(p);st.complete_window();need(st.pending.predicate==p,"stable two-window admission");
}
void cold(ap::State& st,Id p){
    for(unsigned i=0;i<4;++i){
        auto h=hot(p);h.probes=64;h.samples=4;h.bytes=64;st.current[0]=h;st.complete_window();
        need(!st.pending.predicate,"cold cannot admit");
    }
}
int main(){
    try{
        constexpr unsigned n=1024;
        const std::string p="<urn:a0:p>",seed="<urn:a0:seed>",balanced="<urn:a0:seed-balanced>";
        std::ostringstream raw;
        std::vector<std::array<std::string,2>> expected,balanced_expected;
        for(unsigned i=0;i<n;++i)raw<<nt(term('s',i),p,term('o',i));
        for(unsigned i=0;i<64;++i){
            unsigned k=(i*37+13)%n;
            // Preserve the original 128-row seed as a natural MergeJoin control.
            raw<<nt(term('s',k),balanced,term('o',k))<<nt(term('s',k),balanced,term('o',(k+3)%n));
            balanced_expected.push_back({term('s',k),term('o',k)});
            // 1024/64 reaches the stock IndexedJoin choice without forcing it.
            if(i<32){
                raw<<nt(term('s',k),seed,term('o',k))<<nt(term('s',k),seed,term('o',(k+3)%n));
                expected.push_back({term('s',k),term('o',k)});
            }
        }
        const auto input=raw.str();std::istringstream graw(input),sraw(input);
        auto graph=Graph::build(graw);auto store=Store::build(sraw);
        const auto predicate=graph.lookup(p);need(predicate&&graph.estimate(0,predicate,0)==n,"fixture predicate");
        auto budget=std::make_shared<ap::Budget>();
        {ap::State state(budget);cold(state,predicate);need(!state.index&&budget->tables.load()==0,"cold budget");}
        {
            ap::State state(budget);admit(state,predicate);
            ap::Scope context(state,{});
            ap::Probe hit;context.prepare(graph,{graph.lookup(term('s',13)),predicate,graph.lookup(term('o',13))},hit);
            need(hit.answer==ap::Answer::Hit&&state.index&&budget->tables.load()==1,"exact admitted hit");
            context.record(hit);context.record(hit);need(hit.heat->hits==1&&hit.heat->probes==1,"single accounting");
            for(unsigned i=0;i<n;++i){
                need(state.index->contains(graph.lookup(term('s',i)),graph.lookup(term('o',i)))==ap::Answer::Hit,"all indexed hits");
                const auto miss=state.index->contains(graph.lookup(term('s',i)),graph.lookup(term('o',(i+3)%n)));
                need(miss!=ap::Answer::Hit,"no false hit");
            }
            context.finish();
        }
        need(budget->tables.load()==0,"released generation budget");
        {
            // Real sampled compressed point-probe work, not injected heat.
            // Select high-byte interior keys once, untimed, for deterministic
            // admission boundary coverage; not a representative benchmark.
            std::vector<Triple> high;
            Graph::Cursor cursor;
            for(unsigned i=0;i<n;++i){
                Triple v{graph.lookup(term('s',i)),predicate,graph.lookup(term('o',i))},got{};
                QueryProfile::Scan stats;
                cursor.reset(graph,v,false,&stats);
                need(cursor.next(got)&&got==v&&!cursor.next(got),"baseline point exact");
                if(stats.decoded_bytes>=24)high.push_back(v);
            }
            std::uint64_t bitmap=0;
            for(const auto& v:high)bitmap|=std::uint64_t{1}<<(ap::mix(ap::key(v[0],v[2]))&63);
            need(high.size()>=64&&std::popcount(bitmap)>=32,"actual expensive point fixture");
            ap::State state(budget);
            for(unsigned q=0;q<128;++q){
                ap::Scope context(state,{});
                for(unsigned i=0;i<128;++i){
                    const auto v=high[(q*128+i)%high.size()];ap::Probe probe;
                    context.prepare(graph,v,probe);
                    need(!probe.handled(),"no index before two complete windows");
                    Triple got{};
                    cursor.reset(graph,v,false,probe.sampled?&probe.sample:nullptr);
                    need(cursor.next(got)&&got==v,"exact real probe");
                    context.record(probe);need(!cursor.next(got),"one point row");
                }
                context.finish();
                if(q<127)need(!state.pending.predicate&&!state.index,"no early admission");
                if(q==63)need(state.window==1,"first complete window");
            }
            need(state.window==2&&state.pending.predicate==predicate&&state.counters.sampled>=64&&
                 state.counters.sampled_bytes>0,"real sampled two-window admission");
            {ap::Scope context(state,{});ap::Probe probe;context.prepare(graph,high.front(),probe);
             need(probe.answer==ap::Answer::Hit&&state.index&&state.counters.builds==1,"next read builds");
             context.record(probe);context.finish();}
        }
        need(budget->tables.load()==0,"real heat generation released");
        {
            // Deliberately exercise a normal-size layout whose strict insertion
            // bound is exceeded: refusing the complete table is intentional.
            need(budget->acquire(),"reserve collision table");
            auto x=std::make_shared<ap::Index>(predicate,2048,64,graph,budget);
            bool refused=false;
            for(unsigned i=0;i<2048;++i){
                const Id s=i==0?1:2*i+2,o=i==0?3:2*i+3;
                if(!x->insert(s,o)){refused=true;break;}
            }
            need(refused,"bounded build must refuse long chain");
        }
        need(budget->tables.load()==0,"collision table token released");
        {
            ap::State state(budget);admit(state,predicate);
            std::stop_source stop;stop.request_stop();bool cancelled=false;
            try{
                ap::Scope context(state,stop.get_token());ap::Probe probe;
                context.prepare(graph,{graph.lookup(term('s',13)),predicate,graph.lookup(term('o',13))},probe);
            }catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
            need(cancelled&&!state.index&&budget->tables.load()==0&&!state.building.load(),"cancelled build no publication");
        }
        {
            std::vector<std::shared_ptr<ap::Index>> retained;
            for(unsigned i=0;i<ap::max_tables;++i){
                need(budget->acquire(),"reserve index token");
                retained.push_back(std::make_shared<ap::Index>(predicate,n,64,graph,budget));
            }
            need(!budget->acquire(),"global token cap");
            ap::State state(budget);admit(state,predicate);
            ap::Scope context(state,{});ap::Probe probe;
            context.prepare(graph,{graph.lookup(term('s',0)),predicate,graph.lookup(term('o',0))},probe);
            need(!probe.handled()&&!state.index&&budget->tables.load()==ap::max_tables,"token overflow fallback");
            auto& x=*retained.front();Id a=1,b=1;
            auto j=static_cast<std::size_t>(ap::mix(ap::key(a,b)))&(x.slots-1);
            for(unsigned i=0;i<ap::probe_limit;++i)x.entries[(j+i)&(x.slots-1)]=ap::key(2,i+1);
            need(x.contains(a,b)==ap::Answer::Unknown,"capped collision must be unknown");
            retained.clear();need(budget->tables.load()==0,"all retained tokens released");
        }
        {
            // Negative control: the original fixture takes stock MergeJoin,
            // which must neither build nor consume an adaptive point table.
            ap::State state(budget);admit(state,predicate);
            const auto query="SELECT ?s ?o { ?s "+balanced+" ?o . ?s "+p+" ?o }";
            std::istringstream ep(query);
            need(store.explain(parse_query(ep)).strategy==QueryPlan::Strategy::MergeJoin,"natural balanced MergeJoin");
            std::istringstream q(query);std::vector<std::array<std::string,2>> got;
            {ap::Scope context(state,{});store.select(parse_query(q),[&](const Store::Row& row){
                need(row.size()==2,"balanced projection");got.push_back({std::string(row[0]),std::string(row[1])});
            });context.finish();}
            std::sort(got.begin(),got.end());std::sort(balanced_expected.begin(),balanced_expected.end());
            need(got==balanced_expected&&!state.index&&state.pending.predicate==predicate&&state.counters.builds==0,
                 "balanced MergeJoin exact stock fallback");
        }
        {
            // Test actual normally planned JoinState dispatch and real heat.
            // No synthetic pending state: two complete read windows must admit it.
            ap::State state(budget);
            const auto query="SELECT ?s ?o { ?s "+seed+" ?o . ?s "+p+" ?o }";
            std::istringstream ep(query);
            need(store.explain(parse_query(ep)).strategy==QueryPlan::Strategy::IndexedJoin,"natural selective IndexedJoin");
            auto collect=[&] {
                std::istringstream q(query);std::vector<std::array<std::string,2>> rows;
                store.select(parse_query(q),[&](const Store::Row& row){
                    need(row.size()==2,"projection");rows.push_back({std::string(row[0]),std::string(row[1])});
                });std::sort(rows.begin(),rows.end());return rows;
            };
            std::sort(expected.begin(),expected.end());need(collect()==expected,"stock exact bag");
            for(unsigned i=0;i<128;++i){
                ap::Scope context(state,{});need(collect()==expected,"naturally indexed cold bag");context.finish();
                need(!state.index&&state.counters.builds==0,"no indexed build before two windows");
                if(i<127)need(!state.pending.predicate,"no early natural admission");
            }
            need(state.window==2&&state.pending.predicate==predicate&&state.counters.probes==8192&&
                 state.counters.sampled==512&&state.counters.sampled_bytes>=24*512,
                 "natural JoinState probes qualify two complete windows");
            {ap::Scope context(state,{});need(collect()==expected,"indexed exact bag");context.finish();}
            need(state.counters.builds==1&&state.counters.hits>0&&state.counters.misses>0,"actual fixed point dispatch");
            // No profile/public behavior assumptions: original non-owner query still stock.
            need(collect()==expected,"scope restored");
            const auto prior=state.index;
            state.current={};state.complete_window();state.current={};state.complete_window();
            need(!state.index&&prior&&budget->tables.load()==1,"stale index retained by old reader");
        }
        need(budget->tables.load()==0,"dispatch generation released");
        {
            ap::State state(budget);admit(state,predicate);
            const auto broad="SELECT ?s ?o { ?s "+p+" ?o }";
            const auto variable="SELECT ?s ?q ?o { ?s "+seed+" ?o . ?s ?q ?o }";
            const auto range="SELECT ?o { "+term('s',13)+" "+p+" ?o }";
            auto rows=[&](const std::string& text){
                std::istringstream q(text);std::vector<std::vector<std::string>> result;
                store.select(parse_query(q),[&](const Store::Row& row){result.emplace_back(row.begin(),row.end());});
                std::sort(result.begin(),result.end());return result;
            };
            for(const auto& text:{broad,variable,range}){
                const auto truth=rows(text);ap::Scope context(state,{});need(rows(text)==truth,"ineligible exact");
                context.finish();need(!state.index&&state.counters.builds==0&&state.pending.predicate==predicate,
                                      "broad/variable/one-bound no build");
            }
            const auto query="SELECT ?s ?o { ?s "+seed+" ?o . ?s "+p+" ?o }";
            {
                ap::Scope context(state,{});std::istringstream q(query);
                std::vector<std::array<std::string,2>> got;
                const auto prof=store.profile(parse_query(q),[&](const Store::Row& row){
                    got.push_back({std::string(row[0]),std::string(row[1])});
                });std::sort(got.begin(),got.end());context.finish();
                need(got==expected&&prof.output_rows==expected.size()&&!state.index,"public profile untouched");
            }
            auto name=(std::filesystem::temp_directory_path()/"tb-a0-disk-XXXXXX").string();
            need(::mkdtemp(name.data())!=nullptr,"mkdtemp");
            struct Temp {std::filesystem::path path;~Temp(){std::error_code e;std::filesystem::remove_all(path,e);}} temp{name};
            const auto path=temp.path/"base.tb";store.save(path);
            auto disk=Store::open_disk(path,8*1024*1024);
            {
                ap::Scope context(state,{});std::istringstream q(query);
                std::vector<std::array<std::string,2>> got;
                disk.select(parse_query(q),[&](const Store::Row& row){got.push_back({std::string(row[0]),std::string(row[1])});});
                std::sort(got.begin(),got.end());context.finish();
                need(got==expected&&!state.index&&state.pending.predicate==predicate,"disk fallback exact");
            }
            std::istringstream del(nt(term('s',13),p,term('o',13))),ins("");
            const auto edit=Store::update_snapshot(path,del,ins,8*1024*1024);
            need(edit.deleted==1&&edit.inserted==0,"live WAL receipt");
            auto live=Store::open_disk(path,8*1024*1024);
            {
                auto less=expected;auto found=std::find(less.begin(),less.end(),std::array<std::string,2>{term('s',13),term('o',13)});need(found!=less.end(),"known oracle hit");less.erase(found);
                ap::Scope context(state,{});std::istringstream q(query);
                std::vector<std::array<std::string,2>> got;
                live.select(parse_query(q),[&](const Store::Row& row){got.push_back({std::string(row[0]),std::string(row[1])});});
                std::sort(got.begin(),got.end());context.finish();need(got==less&&!state.index,"WAL fallback exact");
            }
        }
        {
            MemoryGenerationOwner owner(MemoryGenerationOwner::Limits{});
            std::istringstream lines(input);std::string line,request="INSERT DATA { ";unsigned count=0;
            const auto flush=[&]{
                if(!count)return;
                const auto commit=owner.update(request+" }",owner.version());
                need(commit.changes.inserted==count&&commit.changes.deleted==0,"bounded owner seed receipt");
                count=0;request="INSERT DATA { ";
            };
            while(std::getline(lines,line)){request+=line+" ";if(++count==64)flush();}flush();
            const auto version=owner.version();
            auto pin=owner.pin();auto old=experimental::MemoryGenerationTestAccess::current(owner);
            const auto query="SELECT ?s ?o { ?s "+seed+" ?o . ?s "+p+" ?o }";
            const auto collect=[&](const auto& reader){
                std::vector<std::array<std::string,2>> got;
                reader.select(query,[&](const Store::Row& row){got.push_back({std::string(row[0]),std::string(row[1])});});
                std::sort(got.begin(),got.end());return got;
            };
            for(unsigned i=0;i<128;++i){
                need(collect(pin)==expected&&!old->adaptive.index,"owner natural cold window");
                if(i<127)need(!old->adaptive.pending.predicate,"owner no early admission");
            }
            need(old->adaptive.window==2&&old->adaptive.pending.predicate==predicate&&
                 old->adaptive.counters.probes==8192&&old->adaptive.counters.sampled==512,
                 "owner real two-window admission");
            need(collect(pin)==expected&&old->adaptive.index,"actual owner retained index");
            const auto held=old->adaptive.index;
            const auto hit=nt(term('s',13),p,term('o',13));
            const auto noop=owner.update("INSERT DATA { "+hit+" }",owner.version());
            need(noop.current==version&&experimental::MemoryGenerationTestAccess::current(owner)==old&&old->adaptive.index==held,"noop retains actual index");
            const auto change=owner.update("DELETE DATA { "+hit+" }",owner.version());
            auto now=experimental::MemoryGenerationTestAccess::current(owner);
            need(change.current!=version&&now!=old&&now->adaptive.window==0&&!now->adaptive.index,
                 "changed generation fresh state");
            need(collect(pin)==expected&&old->adaptive.index==held,"old pin exact old index");
            auto less=expected;auto found=std::find(less.begin(),less.end(),std::array<std::string,2>{term('s',13),term('o',13)});need(found!=less.end(),"known oracle hit");less.erase(found);
            auto current=owner.pin();need(collect(current)==less&&!now->adaptive.index,"new pin exact fallback");
        }
        std::cout<<"PASS A0 fixed-predicate adaptive index structure, exact fallback, dispatch and generation\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
