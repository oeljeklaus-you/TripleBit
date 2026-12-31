// Validation-only Stage0 complete fresh-analyzed owner marker diagnostics.
// No planner callsite changes and no timing. This TU directly verifies the
// named deleter type across the factory storage.cpp and this TU.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/fresh_analyzed_owner.hpp"
#include "storage/memory_session.hpp"
#include "storage/recovery_test.hpp"
#include <filesystem>
#include <fstream>
#include <memory>
#include <typeinfo>
#include <type_traits>
#include <tuple>
#include <string>
#include <utility>
#include <stop_token>
#define main residual_overlap_calibration_baseline_main
#include "residual_overlap_calibration.cpp"
#undef main

namespace triplebit::detail {
struct FreshAnalyzedMarkerDiagnostic {
    using Pin=std::shared_ptr<const Graph>;
    static Pin pin(const Store& store) { return store.graph_; }
    static Store wrap(Pin graph) { return Store(std::move(graph)); }
    static bool same(const Pin& a,const Pin& b) {
        return a.get()==b.get()&&!a.owner_before(b)&&!b.owner_before(a);
    }
    static std::pair<bool,bool> inspect(const Pin& graph) {
        const auto* marker=std::get_deleter<FreshAnalyzedDelete>(graph);
        const bool direct=graph&&marker&&marker->owns(graph.get());
        if(direct!=is_complete_fresh_analyzed_owner(graph))
            throw std::logic_error("cross-TU typed marker mismatch");
        return {marker!=nullptr,direct};
    }
};
}
namespace {
namespace fs=std::filesystem;
using Access=triplebit::detail::FreshAnalyzedMarkerDiagnostic;
using Graph=triplebit::detail::Graph;
using Marker=triplebit::detail::FreshAnalyzedDelete;
using Stage=triplebit::detail::RecoveryStage;
using triplebit::Dataset;
using triplebit::DatasetStore;
using triplebit::DiskReader;
using triplebit::experimental::MemorySession;
static_assert(sizeof(Store)==sizeof(Access::Pin),"no Store layout field");
static_assert(sizeof(Marker)==sizeof(const Graph*),"single owner pointer marker");
static_assert(!std::is_copy_assignable_v<Marker> && !std::is_move_assignable_v<Marker>);
static_assert(std::is_copy_constructible_v<Marker> && std::is_move_constructible_v<Marker>);

struct Scratch {
    fs::path path;
    explicit Scratch(const fs::path& requested):path(requested) {
        need(path.is_absolute(),"scratch absolute");
        need(!fs::exists(path)&&!fs::is_symlink(path),"scratch must not exist");
        need(fs::create_directory(path),"fresh isolated scratch directory");
    }
    ~Scratch(){std::error_code ec;fs::remove_all(path,ec);}
    Scratch(const Scratch&)=delete;
};
struct Hook {
    using Fn=void(*)(Stage);
    Fn previous;
    explicit Hook(Fn fn):previous(triplebit::detail::recovery_test_hook) {
        triplebit::detail::recovery_test_hook=fn;
    }
    ~Hook(){triplebit::detail::recovery_test_hook=previous;}
    Hook(const Hook&)=delete;
};
thread_local std::stop_source* collecting_stop=nullptr;
thread_local unsigned collect_calls=0,replay_calls=0,managed_calls=0;
void hook(Stage stage) {
    if(stage==Stage::DatasetStatisticsCollectBlock){
        ++collect_calls;
        if(collecting_stop)collecting_stop->request_stop();
    }
    if(stage==Stage::DiskReaderReplaySuffix)++replay_calls;
    if(stage==Stage::ManagedDefaultReplaySuffix)++managed_calls;
}
struct StopReset {
    ~StopReset(){collecting_stop=nullptr;}
};

void marker(const char* label,const Access::Pin& pin,bool typed,bool proven) {
    const auto got=Access::inspect(pin);
    need(got.first==typed&&got.second==proven,"exact typed/owner marker");
    std::cout<<"MARKER "<<label<<' '<<got.first<<' '<<got.second<<'\n';
}
void marker(const char* label,const Store& store,bool typed,bool proven) {
    marker(label,Access::pin(store),typed,proven);
}
Rows select_rows(const Store& st,const Query& q) {
    Rows result;st.select_parallel(q,[&](const auto& x){capture(result,x);},1);return result;
}
std::string verify_bag(const Store& store,const Query& query,const Rows& expected) {
    const auto plan=store.explain(query,1);
    Rows profiled;auto profile=store.profile(query,[&](const auto& x){capture(profiled,x);},1);
    const auto actual=select_rows(store,query);
    need(actual==profiled&&bag(actual)==bag(expected)&&profile.output_rows==expected.size(),
         "exact lexical bag and same-mode callback order");
    need(profile.workers==1&&plan_wire(profile.plan)==plan_wire(plan),
         "same natural plan and worker");
    return plan_wire(plan);
}
Query all_query() {
    Query q;q.patterns={{{true,"s"},{true,"p"},{true,"o"}}};q.projection={"s","p","o"};return q;
}
void compare_failure(const char* label,const std::string& data,std::size_t cap,
                     bool stopped,bool during_collection,bool budgeted=false,std::uint64_t minimum=1) {
    auto trial=[&](bool factory){
        std::istringstream in(data);
        std::stop_source stop;
        if(stopped)stop.request_stop();
        collect_calls=0;
        Hook scope(hook);
        StopReset reset;
        collecting_stop=during_collection?&stop:nullptr;
        const auto before=in.peek();
        // Match actual unchanged donor Graph factory failure type/message and
        // stream consumption, not a guessed generic error classification.
        try {
            if(budgeted) {
                if(factory){auto s=Store::build_analyzed_budgeted(in,cap,minimum,stop.get_token());(void)s;}
                else {auto g=Graph::build_analyzed_budgeted(in,cap,minimum,stop.get_token());(void)g;}
            } else if(factory){auto s=Store::build_analyzed(in,cap,stop.get_token());(void)s;}
            else {auto g=Graph::build_analyzed(in,cap,stop.get_token());(void)g;}
        } catch(const std::exception& e) {
            const auto consumed=(in.peek()!=before || in.eof());
            return std::tuple{std::string(typeid(e).name()),std::string(e.what()),
                              consumed,collect_calls};
        }
        throw std::logic_error("expected donor admission failure");
    };
    auto old=trial(false),now=trial(true);
    need(old==now,"marker factory does not alter donor failure contract");
    const auto& [type,message,consumed,calls]=now;
    if(stopped||cap==0||(budgeted&&!minimum))need(!consumed&&calls==0,"early admission/cancellation no input consumption");
    if(during_collection)need(consumed&&calls==1&&message=="query cancelled","collect stop before marker");
    std::cout<<"ADMISSION "<<label<<' '<<consumed<<' '<<calls<<'\n';
}
void owners_and_lifetime(const Fixture& f) {
    auto build=[&](){std::istringstream in(f.data);return Store::build_analyzed(in,4);};
    const auto q=f.chain(true,false);
    const auto expected=f.expected(true);
    std::weak_ptr<const Graph> weak_a,weak_other;
    {
        const auto fresh=build();
        const auto fresh_pin=Access::pin(fresh);
        weak_a=fresh_pin;
        need(weak_a.use_count()==2,"fresh store + pin, no strong marker cycle");
        marker("complete",fresh_pin,true,true);
        need(fresh_pin->has_statistics()&&!fresh_pin->on_disk(),"fresh genuine analyzed eager");
        const auto plan=verify_bag(fresh,q,expected);
        need(fresh.explain(q,1).estimated_join.has_value(),"fresh old analyzed plan");
        {
            const auto copy=fresh;
            const auto pin=Access::pin(copy);
            need(Access::same(fresh_pin,pin),"copied Store same control block and pointer");
            marker("store_copy",pin,true,true);
        }
        need(weak_a.use_count()==2,"copy pin released");
        {
            const Access::Pin same_alias(fresh_pin,fresh_pin.get());
            need(Access::same(fresh_pin,same_alias),"same-pointer alias same owner");
            marker("alias_same",same_alias,true,true);
            const Access::Pin null_alias(fresh_pin,nullptr);
            marker("alias_null",null_alias,true,false);
        }
        {
            const auto other=build();
            const auto other_pin=Access::pin(other);
            weak_other=other_pin;
            need(!Access::same(fresh_pin,other_pin)&&fresh_pin.get()!=other_pin.get(),
                 "separate fresh owner control block");
            marker("other_complete",other_pin,true,true);
            const Access::Pin wrong_alias(fresh_pin,other_pin.get());
            need(!fresh_pin.owner_before(wrong_alias)&&!wrong_alias.owner_before(fresh_pin)&&
                 wrong_alias.get()!=fresh_pin.get(),"alias wrong object same old control block");
            marker("alias_wrong_graph",wrong_alias,true,false);
            // No Store is made from the mismatched alias. Other remains alive.
            need(verify_bag(other,q,expected)==plan,"same data independent fresh owner");
        }
        need(weak_other.expired()&&weak_a.use_count()==2,"independent owner lifetime and release");
        {
            const auto copied_graph=std::make_shared<const Graph>(*fresh_pin);
            need(copied_graph->has_statistics()&&!Access::same(fresh_pin,copied_graph),"value copy retains stats, distinct control");
            marker("graph_copy",copied_graph,false,false);
            const auto copied_store=Access::wrap(copied_graph);
            need(verify_bag(copied_store,q,expected)==plan,"untagged copied graph retains old analyzed plan");
        }
        {
            std::istringstream in(f.data);const auto ordinary=Store::build(in);
            marker("ordinary_rebuild",ordinary,false,false);
            need(!Access::pin(ordinary)->has_statistics(),"ordinary no stats");
            (void)verify_bag(ordinary,q,expected);
        }
        {
            std::istringstream in(f.data);const auto budgeted=Store::build_analyzed_budgeted(in,4,1);
            marker("budgeted_all",budgeted,false,false);
            need(Access::pin(budgeted)->has_statistics()&&verify_bag(budgeted,q,expected)==plan,
                 "budgeted all stats unmarked, same old plan");
            std::istringstream lo(f.data);const auto subset=Store::build_analyzed_budgeted(lo,1,1);
            marker("budgeted_subset",subset,false,false);
            need(!subset.explain(q,1).estimated_join,"budgeted subset old planner fallback");
            (void)verify_bag(subset,q,expected);
            std::istringstream none(f.data);const auto no_stats=Store::build_analyzed_budgeted(none,4,f.triples.size()+1);
            marker("budgeted_none",no_stats,false,false);
            need(!Access::pin(no_stats)->has_statistics(),"budgeted zero selected stats");
            (void)verify_bag(no_stats,q,expected);
        }
        {
            const auto duplicate=term("a",0)+" "+p+" "+term("h",0)+" .";
            std::istringstream noop("INSERT DATA { "+duplicate+" }");
            const auto retained=MemorySession::stage(fresh,noop,{});
            need(retained.changes.inserted==0&&retained.changes.deleted==0&&
                 Access::same(fresh_pin,Access::pin(retained.store)),"actual no-op same generation");
            marker("generation_noop",retained.store,true,true);
            const auto row=term("a",33)+" "+p+" "+term("h",2)+" .";
            std::istringstream removal("DELETE DATA { "+row+" }");
            const auto changed=MemorySession::stage(fresh,removal,{});
            need(changed.changes.deleted==1&&changed.changes.inserted==0&&
                 changed.store.size()+1==fresh.size()&&
                 !Access::same(fresh_pin,Access::pin(changed.store)),"actual changed generation distinct owner");
            marker("generation_changed",changed.store,false,false);
            need(!Access::pin(changed.store)->has_statistics(),"changed clears stats");
            Rows reduced=expected;
            std::erase_if(reduced,[&](const auto& x){return x[0]==term("a",33)&&x[1]==term("h",2);});
            need(reduced.size()+32==expected.size(),"independent removed lexical rows");
            (void)verify_bag(changed.store,q,reduced);
            marker("generation_old_pin",fresh_pin,true,true);
            need(verify_bag(fresh,q,expected)==plan,"old immutable marked owner remains exact");
        }
        need(weak_a.use_count()==2,"no hidden marker strong owner after controls");
    }
    need(weak_a.expired()&&!weak_a.lock()&&weak_other.expired(),"last strong release, no strong cycle");
    std::cout<<"MARKER_LIFETIME expired_both 1\n";
}
void loaded_controls(const Fixture& f,const fs::path& root) {
    std::istringstream in(f.data);const auto fresh=Store::build_analyzed(in,4);
    const auto q=f.chain(true,false);const auto expected=f.expected(true);
    const auto baseline=verify_bag(fresh,q,expected);
    const auto file=root/"analyzed.tb";
    // Persist the marked graph through ordinary existing save; marker is
    // control-block metadata only, never serialized.
    fresh.save(file);
    const auto before_analyze=Store::open(file);
    marker("loaded_eager_before_analyze",before_analyze,false,false);
    need(!Access::pin(before_analyze)->has_statistics(),"fresh marker does not serialize stats sidecar");
    (void)verify_bag(before_analyze,q,expected);
    need(Store::analyze(file)==4,"genuine sidecar all four predicates");
    const auto loaded=Store::open(file);
    marker("loaded_eager_sidecar",loaded,false,false);
    need(Access::pin(loaded)->has_statistics()&&verify_bag(loaded,q,expected)==baseline,
         "loaded eager genuine same stats/old plan");
    constexpr std::size_t budget=1024*1024;
    const auto disk=Store::open_disk(file,budget);
    marker("loaded_disk_sidecar",disk,false,false);
    need(Access::pin(disk)->on_disk()&&Access::pin(disk)->has_statistics(),"actual disk loaded sidecar");
    (void)verify_bag(disk,q,expected);
    auto tx=Store::begin(file);
    marker("transaction_view",tx.view(),false,false);
    const auto deletion=term("a",33)+" "+p+" "+term("h",2)+" .\n";
    std::istringstream cut(deletion);need(tx.apply(cut,Store::Edit::Delete)==1,"test-only durable transaction delete");
    const auto view=tx.view();
    marker("transaction_changed_view",view,false,false);
    Rows reduced=expected;
    std::erase_if(reduced,[&](const auto& x){return x[0]==term("a",33)&&x[1]==term("h",2);});
    (void)verify_bag(view,q,reduced);
    tx.rollback();
    need(verify_bag(Store::open(file),q,expected)==baseline,"rollback retains committed bag/plan");
    std::istringstream real(deletion);
    need(Store::edit_snapshot(file,real,Store::Edit::Delete,budget)==1,"isolated scratch WAL delete");
    const auto wal=Store::open(file);
    marker("loaded_eager_wal",wal,false,false);
    (void)verify_bag(wal,q,reduced);
    const auto disk_wal=Store::open_disk(file,budget);
    marker("loaded_disk_wal",disk_wal,false,false);
    (void)verify_bag(disk_wal,q,reduced);
    need(verify_bag(loaded,q,expected)==baseline&&verify_bag(fresh,q,expected)==baseline,
         "old loaded and marked owners unaffected by file change");
    marker("loaded_old_marked_pin",fresh,true,true);
    std::cout<<"MARKER_LOADED genuine_stats 1 rollback 1 old_pins 1\n";
}

void cache_controls(const fs::path& root) {
    constexpr std::size_t budget=1024*1024;
    const auto all=all_query();
    Hook scope(hook);
    replay_calls=managed_calls=0;
    {
        const auto file=root/"cache.tb";
        std::istringstream seed("<urn:seed> <urn:p> <urn:v> .\n");
        const auto tagged=Store::build_analyzed(seed,1);
        tagged.save(file);
        auto edit=[&](const char* fact,Store::Edit op=Store::Edit::Insert){
            std::istringstream data(fact);
            need(Store::edit_snapshot(file,data,op,budget)==1,"isolated standalone append");
        };
        edit("<urn:a> <urn:p> <urn:v> .");
        DiskReader reader(file,budget);
        auto matches=[&](const char* label) {
            const auto view=reader.view();
            marker(label,view,false,false);
            return bag(select_rows(view,all))==bag(select_rows(Store::open_disk(file,budget),all));
        };
        need(matches("disk_cache_cold")&&replay_calls==0,"cold no suffix extension");
        edit("<urn:b> <urn:p> <urn:v> .");
        edit("<urn:a> <urn:p> <urn:v> .",Store::Edit::Delete);
        need(matches("disk_cache_extended")&&replay_calls==1,"actual sole-owned suffix extension unmarked");
        {
            const auto pinned=reader.view();const auto before=bag(select_rows(pinned,all));
            edit("<urn:c> <urn:p> <urn:v> .");
            need(matches("disk_cache_new_pin")&&replay_calls==1&&bag(select_rows(pinned,all))==before,
                 "retained disk pin forces fresh owner");
            marker("disk_cache_old_pin",pinned,false,false);
        }
        marker("disk_cache_origin_still_marked",tagged,true,true);
        need(tagged.size()==1,"marked source not mutated by disk cache");
    }
    {
        const auto path=root/"managed";
        std::istringstream seed("<urn:seed> <urn:p> <urn:v> .\n");
        const auto tagged=Store::build_analyzed(seed,1);
        DatasetStore::create(path,Dataset(tagged));
        auto edit=[&](const char* fact,Store::Edit op=Store::Edit::Insert){
            auto tx=DatasetStore::begin_graph_edits(path,budget);
            std::istringstream data(fact);need(tx.apply("",data,op)==1,"isolated managed append");
            tx.commit();
        };
        DatasetStore::DefaultReadCache cache;
        auto matches=[&](const char* label){
            const auto pair=DatasetStore::open_cached_default_disk(path,budget,cache);
            marker(label,pair.first,false,false);
            return bag(select_rows(pair.first,all))==bag(select_rows(DatasetStore::open_graph(path,"",budget),all));
        };
        edit("<urn:a> <urn:p> <urn:v> .");
        need(matches("managed_cache_cold")&&managed_calls==0,"managed cold");
        edit("<urn:b> <urn:p> <urn:v> .");
        edit("<urn:a> <urn:p> <urn:v> .",Store::Edit::Delete);
        need(matches("managed_cache_extended")&&managed_calls==1,"actual sole-owned managed suffix unmarked");
        {
            const auto prior=DatasetStore::open_cached_default_disk(path,budget,cache).first;
            const auto before=bag(select_rows(prior,all));
            edit("<urn:c> <urn:p> <urn:v> .");
            need(matches("managed_cache_new_pin")&&managed_calls==1&&bag(select_rows(prior,all))==before,
                 "retained managed pin forces fresh owner");
            marker("managed_cache_old_pin",prior,false,false);
        }
        marker("managed_cache_origin_still_marked",tagged,true,true);
        need(tagged.size()==1,"marked source not mutated by managed cache");
    }
    std::cout<<"MARKER_CACHE actual_disk_suffix "<<replay_calls<<" actual_managed_suffix "<<managed_calls<<'\n';
}
}

int main(int argc,char** argv) {
    try {
        need(argc==2,"exact scratch argument");
        Scratch scratch(argv[1]);
        // Exact original 26 baseline records, existing test source unchanged.
        need(residual_overlap_calibration_baseline_main()==0,"preserved baseline");
        std::cout<<"MARKER_LAYOUT "<<sizeof(Store)<<' '<<sizeof(Graph)<<' '<<sizeof(Access::Pin)<<' '<<sizeof(Marker)<<' '<<sizeof(const Graph*)<<'\n';
        const Fixture fixture(1,false);
        compare_failure("zero_cap",fixture.data,0,false,false);
        compare_failure("small_cap",fixture.data,3,false,false);
        compare_failure("pre_cancel",fixture.data,4,true,false);
        compare_failure("collect_cancel",fixture.data,4,false,true);
        compare_failure("malformed","<urn:a> <urn:p> .\n",4,false,false);
        compare_failure("budget_zero_cap",fixture.data,0,false,false,true,1);
        compare_failure("budget_zero_min",fixture.data,4,false,false,true,0);
        marker("empty_pointer",Access::Pin{},false,false);
        {
            std::istringstream empty;const auto complete_empty=Store::build_analyzed(empty,1);
            marker("complete_empty",complete_empty,true,true);
            need(complete_empty.size()==0&&!Access::pin(complete_empty)->has_statistics(),"complete empty analyzed owner has no rows or stats");
            need(select_rows(complete_empty,all_query()).empty(),"empty complete owner exact result");
        }
        owners_and_lifetime(fixture);
        loaded_controls(fixture,scratch.path);
        cache_controls(scratch.path);
        std::cout<<"MARKER_END 1\n";
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
