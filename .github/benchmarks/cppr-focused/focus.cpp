// Prospective CPPR focused clean public semantics. Never invoke in source-only review.
#include "triplebit.hpp"
#include "observer.hpp"
#include "query/query_functions.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <iostream>
#include <filesystem>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE) && TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE == 1
constexpr const char* role="ON";
#elif !defined(TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE) || TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE == 0
constexpr const char* role="OFF";
#else
#error unexpected CPPR role
#endif
namespace {
using triplebit::Store;
using Rows=std::vector<std::vector<std::string>>;
void req(bool x,const char* why){if(!x)throw std::runtime_error(why);}
Store build(const std::string& text){std::istringstream in(text);return Store::build(in);}
triplebit::Query query(std::string_view text){std::istringstream in{std::string(text)};return triplebit::parse_query(in);}
void hex(std::string_view text){constexpr char h[]="0123456789abcdef";for(unsigned char c:text)std::cout<<h[c>>4]<<h[c&15];}
Rows sorted(Rows v){std::sort(v.begin(),v.end());return v;}
std::string iri(std::string_view s){return "<urn:"+std::string(s)+">";}
std::string edge(std::string_view a,std::string_view p,std::string_view b){return iri(a)+" "+iri(p)+" "+iri(b)+" .\n";}
std::string tags(unsigned n=4){std::string s;for(unsigned i=0;i<n;++i)s+=edge("a","seed","tag"+std::to_string(i));return s;}
const std::string Q="SELECT ?tag ?t WHERE { ?s <urn:seed> ?tag . ?s <urn:p>+ ?t . }";
const std::string QB="SELECT ?tag ?t WHERE { ?s <urn:seed> ?tag . ?t <urn:p>+ ?s . }";
Rows expected(const std::vector<std::string>& targets,unsigned n=4){Rows r;for(unsigned i=0;i<n;++i)for(const auto& x:targets)r.push_back({iri("tag"+std::to_string(i)),iri(x)});return r;}
enum Mode{Plain,Workers,Profile,Stoppable,CancelAfter,ThrowAfter,PreCancel};
unsigned cases=0;
void trace_wire(const char* label,const cppr_diag::Trace& trace){
    req(!trace.overflow&&!trace.in_root,"closed bounded actual root events");
    std::cout<<" |"<<label;
    for(std::size_t i=0;i<trace.size;++i){const auto& e=trace.events[i];
        std::cout<<' '<<static_cast<unsigned>(e.kind)<<','<<e.a<<','<<e.b<<','<<e.lexical.size()<<':';hex(e.lexical);
    }
}
void run(const char* id,const Store& store,std::string_view qtext,const Rows& want,
         Mode mode=Plain,bool ordered=true,std::size_t cut=0,const Store* inner=nullptr,std::size_t inner_at=11,
         const triplebit::Dataset* dataset=nullptr,const triplebit::Query* direct=nullptr){
    auto q=direct?*direct:query(qtext);Rows got;std::string err;std::stop_source stop;
    if(mode==PreCancel)stop.request_stop();
    const auto size=store.size();
    cppr_diag::Trace trace{}, nested{}; bool entered=false; Rows nested_rows;
    cppr_diag::Arm arm(trace);
    using Functions=triplebit::detail::QueryFunctions;
    const auto before=Functions::diagnostic_active_pointer();
    req(before==nullptr,"no preexisting top-level TLS context");
    const void* outer_context=nullptr;
    const auto emit=[&](const Store::Row& row){
        const auto now=Functions::diagnostic_active_pointer();
        req(now!=nullptr,"actual callback active TLS");
        if(!outer_context)outer_context=now;
        req(outer_context==now,"stable outer TLS for all actual callbacks");
        got.emplace_back(row.begin(),row.end());
        cppr_diag::callback(got.size());
        if(inner && got.size()==inner_at) {
            req(!entered,"exact once reentrant callback"); entered=true;
            cppr_diag::Arm inner_arm(nested);
            auto iq=query(Q);
            const void* inner_context=nullptr;
            inner->select(iq,[&](const Store::Row& row){
                const auto current=Functions::diagnostic_active_pointer();
                req(current&&current!=outer_context,"nested TLS distinct from outer");
                if(!inner_context)inner_context=current;
                req(current==inner_context,"nested TLS stable");
                nested_rows.emplace_back(row.begin(),row.end());cppr_diag::callback(nested_rows.size());
            });
            req(inner_context&&Functions::diagnostic_active_pointer()==outer_context,"nested restoration");
            req(nested_rows==expected({"q"}) && inner->size()==5,"exact nested lexical and immutable graph");
        }
        if(mode==CancelAfter&&got.size()==cut)stop.request_stop();
        if(mode==ThrowAfter&&got.size()==cut)throw std::runtime_error("cppr-fixture-throw");
    };
    try {
        if(dataset){req(mode==Plain,"dataset only plain route");dataset->select(q,emit);}
        else if(mode==Profile)store.profile(q,emit);
        else if(mode==Workers)store.select_parallel(q,emit,2);
        else if(mode==Stoppable||mode==CancelAfter||mode==PreCancel)store.select_parallel(q,emit,1,stop.get_token());
        else store.select(q,emit);
    }catch(const std::runtime_error& e){err=e.what();}
    req(Functions::diagnostic_active_pointer()==before,"outer TLS restored on return or throw");
    if(mode==CancelAfter||mode==PreCancel)req(err=="query cancelled"&&got.size()==cut,"exact cancellation prefix");
    else if(mode==ThrowAfter)req(err=="cppr-fixture-throw"&&got.size()==cut,"exact callback throw prefix");
    else req(err.empty(),"unexpected exception");
    req(ordered?got==want:sorted(got)==sorted(want),"exact expected public rows or bag");
    req(store.size()==size && entered==(inner!=nullptr),"immutable graph and exact reentrant invocation");
    ++cases;std::cout<<"CASE "<<id<<' '<<size<<' '<<got.size()<<' '<<err.size()<<':';hex(err);
    for(auto value:trace)std::cout<<' '<<value;
    std::cout<<' '<<entered;
    for(auto value:nested)std::cout<<' '<<value;
    std::cout<<' '<<trace.execute_edges<<' '<<trace.dataset_edges<<' '<<trace.wrapper_calls<<' '<<trace.generic_calls;
    std::cout<<' '<<nested.execute_edges<<' '<<nested.dataset_edges<<' '<<nested.wrapper_calls<<' '<<nested.generic_calls;
    std::cout<<' '<<trace.wrapper_flags<<' '<<trace.generic_flags<<' '<<nested.wrapper_flags<<' '<<nested.generic_flags;
    std::cout<<' '<<bool(outer_context)<<' '<<bool(Functions::diagnostic_active_pointer()==before);
    for(const auto& row:got){std::cout<<" |"<<row.size();for(const auto& t:row){std::cout<<':'<<t.size()<<':';hex(t);}}
    if(entered) {
        std::cout<<" |N";
        for(const auto& row:nested_rows){std::cout<<" |"<<row.size();for(const auto& t:row){std::cout<<':'<<t.size()<<':';hex(t);}}
    }
    trace_wire("E",trace);trace_wire("NE",nested);
    std::cout<<'\n';
}
std::pair<Store,Rows> chain(unsigned n){
    std::string text=tags();std::vector<std::string> target;
    std::string from="a";
    for(unsigned i=1;i<=n;++i){auto to="n"+std::to_string(i);text+=edge(from,"p",to);target.push_back(to);from=to;}
    return {build(text),expected(target)};
}
}
int main(int argc,char**){
    try{
        req(argc==1,"zero args");std::cout<<"CPPR_ROOT_V4 "<<role<<" 42\n";
        const auto store=build(tags()+edge("a","p","b")+edge("a","p","e")+edge("b","p","c")+edge("c","p","a")+edge("c","p","d"));
        const auto forward=expected({"b","e","c","a","d"}),backward=expected({"c","b","a"});
        const auto inner=build(tags()+edge("a","p","q"));
        run("forward_cycle",store,Q,forward,Plain,true,0,&inner);
        run("backward_cycle",store,QB,backward);
        Rows repeat;for(const auto& row:forward)repeat.push_back({row[1]});
        run("projection_multiplicity",store,"SELECT ?t WHERE { ?s <urn:seed> ?tag . ?s <urn:p>+ ?t . }",repeat);
        const auto [s32,r32]=chain(32);const auto [s33,r33]=chain(33);
        run("cap32",s32,Q,r32);run("overflow33",s33,Q,r33);
        const auto empty=build(tags()+edge("other","p","leaf"));
        run("empty_positive",empty,Q,{});run("missing_predicate",store,"SELECT ?tag ?t WHERE { ?s <urn:seed> ?tag . ?s <urn:absent>+ ?t . }",{});
        run("limit",store,Q+" LIMIT 2",Rows(forward.begin(),forward.begin()+2));
        run("offset",store,Q+" OFFSET 2",Rows(forward.begin()+2,forward.end()));
        Rows distinct;for(const auto& t:{"a","b","c","d","e"})distinct.push_back({iri(t)});
        run("distinct",store,"SELECT DISTINCT ?t WHERE { ?s <urn:seed> ?tag . ?s <urn:p>+ ?t . }",distinct,Plain,false);
        run("profile",store,Q,forward,Profile);
        run("workers2",store,Q,forward,Workers);
        run("stoppable_unrequested",store,Q,forward,Stoppable);
        run("cancel_after_one",store,Q,Rows(forward.begin(),forward.begin()+1),CancelAfter,true,1);
        run("throw_first_replay_row",store,Q,Rows(forward.begin(),forward.begin()+11),ThrowAfter,true,11);
        const Store old_pin=store;
        std::istringstream edit("DELETE DATA { <urn:c> <urn:p> <urn:d> . }");
        const auto staged=triplebit::experimental::MemorySession::stage(store,edit,{});
        req(staged.changes.deleted==1&&staged.changes.inserted==0,"exact standalone staged change");
        run("new_snapshot",staged.store,Q,expected({"b","e","c","a"}));
        run("old_snapshot_pin",old_pin,Q,forward);
        const auto another=build(tags()+edge("a","p","q"));
        run("fresh_query_same_ids",another,Q,expected({"q"}));
        Rows filter;for(const auto& row:forward)if(row[0]==iri("tag1"))filter.push_back(row);
        run("filter_scope_fallback",store,"SELECT ?tag ?t WHERE { ?s <urn:seed> ?tag . ?s <urn:p>+ ?t . FILTER(sameTerm(?tag,<urn:tag1>)) }",filter,Plain,false);
        run("star_scope_fallback",store,"SELECT ?tag ?t WHERE { ?s <urn:seed> ?tag . ?s <urn:p>* ?t . }",expected({"a","b","e","c","d"}),Plain,false);
        run("sequence_scope_fallback",store,"SELECT ?tag ?t WHERE { ?s <urn:seed> ?tag . ?s <urn:p>/<urn:p> ?t . }",expected({"c"}),Plain,false);
        run("both_bound_fallback",store,"SELECT ?s ?t WHERE { ?s <urn:seed> ?t . ?s <urn:p>+ ?t . }",{});
        Rows values;for(unsigned i=0;i<2;++i)for(const auto& t:{"b","e","c","a","d"})values.push_back({iri(t)});
        run("values_scope_fallback",store,"SELECT ?t WHERE { VALUES ?s { <urn:a> <urn:a> } ?s <urn:p>+ ?t . }",values,Plain,false);
        run("optional_scope_fallback",store,"SELECT ?tag ?t WHERE { ?s <urn:seed> ?tag . OPTIONAL { ?s <urn:p>+ ?t . } }",forward,Plain,false);
        // Historical cut11 now interrupts the third capture, not replay.
        // Separate first replay throw, reentry within replay and exact hit fences.
        run("throw_first_true_replay_row",store,Q,Rows(forward.begin(),forward.begin()+16),ThrowAfter,true,16);
        run("reentry_first_true_replay",store,Q,forward,Plain,true,0,&inner,16);
        for(unsigned n=1;n<=3;++n){
            const auto small=build(tags(n)+edge("a","p","q"));
            const std::array ids{"repeat1","repeat2","repeat3"};
            run(ids[n-1],small,Q,expected({"q"},n));
        }
        const auto self=build(tags()+edge("a","p","a"));
        run("self_loop_four",self,Q,expected({"a"}));
        const auto alternating=build(edge("tag0","seed","a")+edge("tag1","seed","b")+edge("tag2","seed","a")+edge("tag3","seed","b")+edge("a","p","x")+edge("b","p","y"));
        Rows alt{{iri("tag0"),iri("x")},{iri("tag1"),iri("y")},{iri("tag2"),iri("x")},{iri("tag3"),iri("y")}};
        run("alternating_keys",alternating,"SELECT ?tag ?t WHERE { ?tag <urn:seed> ?s . ?s <urn:p>+ ?t . }",alt);
        run("pre_cancel",store,Q,{},PreCancel,true,0);
        // A genuine Dataset::run call (registered named graph), and a separate
        // FROM-only call with named span empty but explicit dataset clause.
        triplebit::Dataset named(store);named.add_graph(iri("g"),inner);
        run("dataset_named",store,Q,forward,Plain,true,0,nullptr,11,&named);
        auto from=query(Q);from.from_graphs={iri("g")};
        run("dataset_from",inner,Q,expected({"q"}),Plain,true,0,nullptr,11,&named,&from);
        // Direct AST duplicate output slots are legal to the legacy executor.
        auto duplicates=query(Q);duplicates.projection={"t","t"};
        Rows duplicated;for(const auto& row:forward)duplicated.push_back({row[1],row[1]});
        run("duplicate_projection",store,Q,duplicated,Plain,true,0,nullptr,11,nullptr,&duplicates);
        auto unknown=query(Q);unknown.projection={"tag","unbound"};
        Rows unbound;for(const auto& row:forward)unbound.push_back({row[0],""});
        run("unbound_projection_fallback",store,Q,unbound,Plain,true,0,nullptr,11,nullptr,&unknown);
        auto malformed=query(Q);auto malformed_group=std::make_shared<triplebit::Query::Group>(*malformed.group);
        malformed_group->steps[1].target="unused-direct-payload";malformed.group=malformed_group;
        run("extra_payload_fallback",store,Q,forward,Plain,true,0,nullptr,11,nullptr,&malformed);
        auto no_seed=query(Q);auto no_seed_group=std::make_shared<triplebit::Query::Group>(*no_seed.group);
        no_seed_group->steps[0].pattern.predicate.text=iri("unknownseed");no_seed.group=no_seed_group;
        run("missing_seed",store,Q,{},Plain,true,0,nullptr,11,nullptr,&no_seed);
        const auto same_seed=build(edge("a","seed","a")+edge("a","p","q"));
        run("equal_seed_variables_fallback",same_seed,"SELECT ?s ?t WHERE { ?s <urn:seed> ?s . ?s <urn:p>+ ?t . }",{{iri("a"),iri("q")}});
        // Small, fixed existing fixture; original FSIZE/AS protections apply.
        // Scope owns only this fresh local directory and removes it before
        // the enclosing native output inventory is accepted.
        const auto scratch=std::filesystem::path("cppr-v4-fixed-snapshot");
        req(!std::filesystem::exists(scratch)&&std::filesystem::create_directory(scratch),"fresh bounded scratch");
        struct Scratch { std::filesystem::path path; ~Scratch(){std::error_code ec;std::filesystem::remove_all(path,ec);} } owner{scratch};
        const auto snapshot=scratch/"source.tb";
        std::istringstream in(tags()+edge("a","p","b")+edge("a","p","e")+edge("b","p","c")+edge("c","p","a")+edge("c","p","d"));
        Store::build_snapshot(in,snapshot);
        req(Store::analyze(snapshot)>0,"actual analyzed predicate records");
        {
            const auto analyzed=Store::open(snapshot);
            run("analyzed_fallback",analyzed,Q,forward,Plain,true);
            const auto disk=Store::open_disk(snapshot,4*1024*1024);
            run("disk_fallback",disk,Q,forward,Plain,true);
        }
        const auto blank=build(tags()+edge("a","p","q")+"_:" "b <urn:unrelated> <urn:q> .\n");
        const auto dataset_path=scratch/"blank-dataset";
        triplebit::DatasetStore::create(dataset_path,triplebit::Dataset(blank));
        {
            const auto visible=triplebit::DatasetStore::open(dataset_path);
            bool default_seen=false;
            visible.visit_graphs([&](std::string_view name,const Store& view){
                req(name.empty()&&!default_seen,"single default exposed blank graph");default_seen=true;
                run("dataset_blank_fallback",view,Q,expected({"q"}));
            });
            req(default_seen,"actual exposed default view");
        }
        std::size_t files=0,bytes=0;
        for(const auto& e:std::filesystem::recursive_directory_iterator(scratch)){
            const auto st=e.symlink_status();req(std::filesystem::is_regular_file(st)||std::filesystem::is_directory(st),"ordinary local scratch members");
            if(std::filesystem::is_regular_file(st)){++files;bytes+=e.file_size();req(e.file_size()<=65536&&files<=32&&bytes<=1024*1024,"bounded scratch closure");}
        }
        req(files>0&&bytes>0&&std::filesystem::remove_all(scratch)>0&&!std::filesystem::exists(scratch),"exact scratch removal");
        std::cout<<"SCRATCH "<<files<<' '<<bytes<<" 1\n";
        req(cases==42,"exact roster");std::cout<<"DONE 42\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"CPPR clean failure: "<<e.what()<<'\n';return 2;}
}
