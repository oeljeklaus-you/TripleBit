// HARD validation-only compact-header DSDM route/correctness fixture.
// Original 34-case diagnostic proof remains separate; no timing or native authority.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "dsdm_focused_diagnostic.hpp"
#include <algorithm>
#include <array>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>

#if !defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) || TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC != 1
#error "This helper requires the validation-only diagnostic macro in all translation units"
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || (TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE != 0 && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE != 1)
#error "Select uniform DSDM=0 or DSDM=1 in all translation units"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO)
#error "Focused DSDM lane is isolated; combined prerequisite and B1 cases are separate"
#endif
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
namespace diag = triplebit::detail::dsdm_focused;
using diag::Witness;
constexpr bool enabled = TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1;
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;
using Pairs=std::multiset<std::pair<std::string,std::string>>;
std::size_t reports=0;
void need(bool okay,const char* why){if(!okay)throw std::runtime_error(why);}
std::string id(char kind,std::size_t n){return "<urn:dsdm:"+std::string(1,kind)+std::to_string(n)+">";}
Triple edge(std::size_t s,std::size_t p,std::size_t o){return {id('s',s),id('p',p),id('o',o)};}
std::string rdf(const Triple& t){return std::get<0>(t)+" "+std::get<1>(t)+" "+std::get<2>(t)+" .";}
std::string request(bool insertion,const Rows& rows){
    std::string text=insertion?"INSERT DATA { ":"DELETE DATA { ";
    for(const auto& t:rows)text+=rdf(t)+" ";
    return text+"}";
}
Store build(const Rows& rows){
    std::ostringstream text;
    for(const auto& t:rows)text<<rdf(t)<<'\n';
    std::istringstream in(text.str());return Store::build(in);
}
triplebit::Query query(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Rows all(const Store& graph){
    Rows rows;std::size_t count=0;
    graph.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==3,"exact full row width");rows.emplace(r[0],r[1],r[2]);++count;
    });
    need(count==rows.size()&&count==graph.size(),"exact full cardinality");
    return rows;
}
Pairs endpoint(const Store& graph,const std::string& text){
    Pairs rows;
    graph.select(query(text),[&](const Store::Row& r){need(r.size()==2,"exact endpoint row");rows.emplace(r[0],r[1]);});
    return rows;
}
void verify(const Store& graph,const Rows& expected,const std::vector<Triple>& probes){
    need(all(graph)==expected,"full exact lexical bag");
    for(const auto& t:probes){
        const auto& [s,p,o]=t;Pairs so,os;
        for(const auto& [a,b,c]:expected){
            if(a==s)so.emplace(b,c);
            if(c==o)os.emplace(a,b);
        }
        need(endpoint(graph,"SELECT ?p ?o WHERE { "+s+" ?p ?o }")==so,"exact outgoing posting bag");
        need(endpoint(graph,"SELECT ?s ?p WHERE { ?s ?p "+o+" }")==os,"exact incoming posting bag");
        need(graph.ask(query("ASK WHERE { "+rdf(t)+" }"))==expected.contains(t),"exact edge witness");
    }
}
struct Scope {
    explicit Scope(Witness& w){need(diag::active==nullptr,"nested diagnostic scope");diag::active=&w;}
    ~Scope(){diag::active=nullptr;}
    Scope(const Scope&)=delete;
    Scope& operator=(const Scope&)=delete;
};
// Fields are frozen in this order for the independent receiver.
auto counters(const Witness& w){
    return std::array<std::uint64_t,21>{
        w.callbacks,w.private_callbacks,w.journal_callbacks,w.gate_callbacks,
        w.empty_groups,w.novel_callbacks,w.multiple_callbacks,w.existing_callbacks,w.noop_groups,
        w.attempts,w.admitted,w.declined,w.old_exact,w.new_exact,w.fallback_exact,
        w.scratch_released,w.so_encoded,w.both_encoded,w.damaged_copies,w.injected_faults,w.stop_requests};
}
Witness single(){Witness w;w.callbacks=w.private_callbacks=w.gate_callbacks=w.existing_callbacks=1;return w;}
Witness accepted(){
    auto w=single();
    w.attempts=w.admitted=w.old_exact=w.new_exact=w.scratch_released=w.so_encoded=w.both_encoded=1;
    return w;
}
Witness declined(bool damaged=false){
    auto w=single();w.attempts=w.declined=w.old_exact=w.fallback_exact=1;
    w.damaged_copies=w.scratch_released=damaged?1:0;
    return w;
}
Witness noop(){auto w=single();w.noop_groups=1;return w;}
Witness novel(){auto w=single();w.existing_callbacks=0;w.novel_callbacks=1;return w;}
Witness multi(){auto w=single();w.existing_callbacks=0;w.multiple_callbacks=1;return w;}
Witness unknown(){auto w=single();w.existing_callbacks=0;w.empty_groups=1;return w;}
Witness two_accepted(){
    auto w=accepted();
    w.callbacks=w.private_callbacks=w.gate_callbacks=w.existing_callbacks=2;
    w.attempts=w.admitted=w.old_exact=w.new_exact=w.scratch_released=w.so_encoded=w.both_encoded=2;
    return w;
}
void report(std::string_view label,std::uint64_t deleted,std::uint64_t inserted,const Witness& actual,const Witness& expected){
    const auto observed=counters(actual),wanted=counters(enabled?expected:Witness{});
    if(observed!=wanted){
        std::cerr<<"DSDM_WITNESS_MISMATCH "<<label<<"\n";
        for(std::size_t i=0;i<observed.size();++i)
            if(observed[i]!=wanted[i])std::cerr<<i<<" "<<observed[i]<<" "<<wanted[i]<<'\n';
        throw std::runtime_error("exact native route witness mismatch");
    }
    std::cout<<"DSDM_CASE "<<label<<' '<<deleted<<' '<<inserted;
    for(auto x:observed)std::cout<<' '<<x;
    std::cout<<'\n';++reports;
}
void stage(std::string_view label,Store& graph,Rows& oracle,const std::string& text,
           const Rows& erased,const Rows& added,const std::vector<Triple>& probes,
           const Witness& expected,diag::Damage damage=diag::Damage::None){
    const Store pinned=graph;const Rows before=oracle;std::uint64_t d=0,i=0;
    for(const auto& t:erased)d+=oracle.erase(t);
    for(const auto& t:added)i+=oracle.insert(t).second;
    std::istringstream in(text);Witness w;w.damage=damage;
    auto staged=[&]{Scope scope(w);return MemorySession::stage(graph,in,{});}();
    need(staged.changes.deleted==d&&staged.changes.inserted==i,"exact per-request receipt");
    graph=std::move(staged.store);
    verify(graph,oracle,probes);verify(pinned,before,probes);
    report(label,d,i,w,expected);
}

// Shared lexical ID domain with explicit ascending anchors first. Anchors
// stay in graph at predicate 9, but only the hot predicate 0 is staged.
std::string v(std::size_t n){return "<urn:dsdm:adaptive:v"+std::to_string(n)+">";}
std::string predicate(unsigned p){return "<urn:dsdm:adaptive:p"+std::to_string(p)+">";}
Triple pair(std::size_t s,std::size_t o,unsigned p=0){return {v(s),predicate(p),v(o)};}
struct Fixture{Store graph;Rows rows;};
Fixture ordered(Rows hot,std::size_t max_id){
    std::ostringstream text;Rows rows;
    for(std::size_t i=0;i<=max_id;++i){auto t=pair(i,i,9);text<<rdf(t)<<'\n';rows.insert(t);}
    for(const auto& t:hot){need(rows.insert(t).second,"unique exact anchor/hot triple");text<<rdf(t)<<'\n';}
    std::istringstream in(text.str());auto graph=Store::build(in);
    need(graph.size()==rows.size(),"exact ordered anchor/hot graph");
    return {std::move(graph),std::move(rows)};
}
Rows ring(std::size_t n,std::size_t span){
    need(n%span==0&&n/span<=span,"exact uniform compact ring");
    Rows rows;
    for(std::size_t s=0;s<span;++s)for(std::size_t j=0;j<n/span;++j)
        rows.insert(pair(s+1,(s+j)%span+1));
    need(rows.size()==n,"exact ring cardinality");return rows;
}
Rows matrix(std::size_t n,unsigned mode){
    if(mode==0)return ring(n,n/32);
    Rows rows;
    for(std::size_t i=0;i<n;++i){
        const auto s=mode==1?i%(n/32)+1:i+1;
        const auto o=mode==2?i%(n/32)+1:i+1;
        rows.insert(pair(s,o));
    }
    need(rows.size()==n,"exact matrix cardinality");return rows;
}
Witness mixed_callbacks(){
    auto w=accepted();w.callbacks=w.private_callbacks=w.gate_callbacks=w.existing_callbacks=2;
    w.attempts=w.old_exact=2;w.declined=w.fallback_exact=1;
    return w;
}
void holdout_matrix(){
    for(std::size_t n:{4096U,8192U})for(unsigned mode=0;mode<4;++mode){
        const auto label=std::string("matrix_")+std::to_string(n)+"_"+std::to_string(mode);
        auto f=ordered(matrix(n,mode),n+1);auto a=pair(1,1),b=pair(2,2);
        stage(label+"_delete",f.graph,f.rows,request(false,{a}),{a},{},{a,b},mode==0?accepted():declined());
        stage(label+"_restore",f.graph,f.rows,request(true,{a}),{},{a},{a,b},mode==0&&n>4096?accepted():declined());
    }
}
void threshold_boundaries(){
    // Exact before spans 512/512; the first delete keeps endpoints present
    // but floor((8192-1)/16)=511. The second callback must re-evaluate its
    // actual *current* bucket and decline, not use frozen base size.
    auto a=pair(1,1),b=pair(512,512);
    {
        auto f=ordered(ring(8192,512),514);
        stage("dual512_delete",f.graph,f.rows,request(false,{a}),{a},{},{a,b},accepted());
        stage("dual512_restore8191",f.graph,f.rows,request(true,{a}),{},{a},{a,b},declined());
        stage("dual512_multiop_current",f.graph,f.rows,request(false,{a})+"; "+request(true,{a}),{a},{a},{a,b},mixed_callbacks());
    }
    for(unsigned mode=1;mode<=3;++mode){
        auto hot=ring(8192,512);need(hot.erase(b)==1,"move exact boundary pair");
        const auto moved=pair(mode&1?513:512,mode&2?513:512);
        need(hot.insert(moved).second,"unique displaced endpoint");
        auto f=ordered(std::move(hot),514);
        stage("span513_"+std::to_string(mode)+"_delete",f.graph,f.rows,request(false,{a}),{a},{},{a,moved},declined());
        stage("span513_"+std::to_string(mode)+"_restore",f.graph,f.rows,request(true,{a}),{},{a},{a,moved},declined());
    }
}
void controls(){
    auto a=pair(1,1),b=pair(1,64),novel_pair=pair(1,9000),other=pair(1,1,9);
    auto f=ordered(ring(8192,256),258);
    stage("compact_noop_insert",f.graph,f.rows,request(true,{a}),{},{a},{a,b},noop());
    stage("compact_missing_noop_delete",f.graph,f.rows,request(false,{b}),{b},{},{a,b},noop());
    stage("compact_novel_insert",f.graph,f.rows,request(true,{novel_pair}),{},{novel_pair},{a,novel_pair},novel());
    stage("compact_multi_pred_delete",f.graph,f.rows,request(false,{a,other}),{a,other},{},{a,other},multi());
    stage("compact_multi_pred_restore",f.graph,f.rows,request(true,{a,other}),{},{a,other},{a,other},multi());
    Rows five{pair(1,1),pair(1,2),pair(1,3),pair(1,4),pair(1,5)};
    stage("compact_effective_over4_delete",f.graph,f.rows,request(false,five),five,{}, {a,b},declined());
    stage("compact_effective_over4_restore",f.graph,f.rows,request(true,five),{},five,{a,b},declined());
    {
        auto f=ordered(ring(65536,256),258);
        const auto extra=pair(1,257);
        stage("compact_upper65536_insert",f.graph,f.rows,request(true,{extra}),{},{extra},{a,extra},accepted());
        stage("compact_upper65537_delete",f.graph,f.rows,request(false,{extra}),{extra},{},{a,extra},declined());
    }
}
void damaged_fallbacks(){
    // Exact semantic input; diagnostic seam damages only a private OS copy.
    // The real candidate must decline after releasing original scratch, and
    // actual installed fallback must still be canonical and exact.
    const std::array cases{
        std::pair{std::string_view("damage_min"),diag::Damage::Minimum},
        std::pair{std::string_view("damage_max"),diag::Damage::Maximum},
        std::pair{std::string_view("damage_restart"),diag::Damage::Restart},
        std::pair{std::string_view("damage_role"),diag::Damage::Role},
        std::pair{std::string_view("damage_count"),diag::Damage::RowCount},
        std::pair{std::string_view("damage_trailer"),diag::Damage::TrailingByte}};
    const auto f=ordered(ring(8192,256),258);const auto base_rows=f.rows;const auto pinned=f.graph;
    const auto a=pair(1,1),b=pair(2,2);
    for(const auto& [label,damage]:cases){
        auto rows=base_rows;auto graph=pinned;
        stage(label,graph,rows,request(false,{a}),{a},{},{a,b},declined(true),damage);
        verify(pinned,base_rows,{a,b});
    }
}
void stop_and_faults(){
    const auto f=ordered(ring(8192,256),258);const auto base_rows=f.rows,expected_rows=[&]{auto x=base_rows;x.erase(pair(1,1));return x;}();
    const auto graph=f.graph;const auto a=pair(1,1),b=pair(2,2);
    const std::vector<Triple> probes{a,b};
    {
        Witness w;std::stop_source source;source.request_stop();
        std::istringstream in(request(false,{a}));bool rejected=false;
        try{Scope scope(w);(void)MemorySession::stage(graph,in,source.get_token());}
        catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
        need(rejected,"pre-cancel exact error");verify(graph,base_rows,probes);
        report("precancel",0,0,w,{});
    }
    {
        Witness w;std::stop_source source;w.cancel_after_install=&source;
        std::istringstream in(request(false,{a}));bool rejected=false;
        try{
            auto result=[&]{Scope scope(w);return MemorySession::stage(graph,in,source.get_token());}();
            need(!enabled&&result.changes.deleted==1&&!result.changes.inserted,"OFF cancellation seam not entered");
            verify(result.store,expected_rows,probes);
        }catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";if(!rejected)throw;}
        need(rejected==enabled&&source.stop_requested()==enabled,"post-install stop exact outcome");
        verify(graph,base_rows,probes);auto w_expected=accepted();w_expected.stop_requests=1;
        // ON throws and has no successful public receipt; OFF returned exact stage.
        report("postinstall_cancel",enabled?0:1,0,w,w_expected);
    }
    const std::array faults{
        std::pair{std::string_view("bad_alloc_after_release"),diag::Fault::AfterScratchRelease},
        std::pair{std::string_view("bad_alloc_after_so"),diag::Fault::AfterSOEncode}};
    for(const auto& [label,fault]:faults){
        Witness w;w.fault=fault;std::istringstream in(request(false,{a}));bool rejected=false;
        try{
            auto result=[&]{Scope scope(w);return MemorySession::stage(graph,in,{});}();
            need(!enabled&&result.changes.deleted==1&&!result.changes.inserted,"OFF allocation seam not entered");
            verify(result.store,expected_rows,probes);
        }catch(const std::bad_alloc&){rejected=true;}
        need(rejected==enabled,"allocation seam exact outcome");verify(graph,base_rows,probes);
        auto w_expected=single();
        w_expected.attempts=w_expected.old_exact=w_expected.scratch_released=w_expected.injected_faults=1;
        w_expected.so_encoded=fault==diag::Fault::AfterSOEncode?1:0;
        report(label,enabled?0:1,0,w,w_expected);
    }
}
}
int main(int argc,char**){
    if(argc!=1)return 2;
    try{
        holdout_matrix();threshold_boundaries();controls();damaged_fallbacks();stop_and_faults();
        need(reports==44,"exact compact header diagnostic case count");
        std::cout<<"DSDM_ADAPTIVE_EXACT_CORRECTNESS_ONLY "<<(enabled?1:0)<<' '<<reports<<"\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
