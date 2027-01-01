// Adaptive MDNP focused validation-only helper. No launch/compile authority.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <new>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_TEST_HOOK) || TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_TEST_HOOK != 1
#error "MDNP focused validation requires separate diagnostic source overlay"
#endif
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple = std::array<std::string,3>;
using Rows = std::set<Triple>;
thread_local std::array<unsigned,8> route{};
thread_local unsigned forced_mismatch=0;
thread_local std::stop_source* proof_cancel=nullptr;
thread_local bool clone_fault=false;
unsigned records=0;
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_CALLBACK) && TRIPLEBIT_PRIVATE_MEMORY_ADAPTIVE_DELETE_CALLBACK == 1
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string iri(std::string_view x){return "<https://mdnp.invalid/"+std::string(x)+">";}
Triple t(std::string_view s,std::string_view p,std::string_view o){return {iri(s),iri(p),iri(o)};}
std::string line(const Triple& x){return x[0]+" "+x[1]+" "+x[2]+" .\n";}
std::string text(const Rows& rows){std::string s;for(const auto& x:rows)s+=line(x);return s;}
std::string req(bool insert,const Rows& rows){return std::string(insert?"INSERT DATA { ":"DELETE DATA { ")+text(rows)+" }";}
triplebit::Query query(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
Rows read(const Store& g){
    Rows rows;std::uint64_t n=0;
    g.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==3,"exact row width");rows.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])});++n;
    });
    need(n==rows.size()&&n==g.size(),"exact full lexical set and count");return rows;
}
Store build(const Rows& rows){std::istringstream in(text(rows));auto g=Store::build(in);need(read(g)==rows,"exact seed");return g;}
void endpoints(const Store& g,const Rows& expected,const Triple& x){
    std::multiset<std::array<std::string,2>> so,os,wso,wos;
    for(const auto& r:expected){
        if(r[0]==x[0])wso.insert({r[1],r[2]});
        if(r[2]==x[2])wos.insert({r[0],r[1]});
    }
    g.select(query("SELECT ?p ?o WHERE { "+x[0]+" ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==2,"SO width");so.insert({std::string(r[0]),std::string(r[1])});
    });
    g.select(query("SELECT ?s ?p WHERE { ?s ?p "+x[2]+" }"),[&](const Store::Row& r){
        need(r.size()==2,"OS width");os.insert({std::string(r[0]),std::string(r[1])});
    });
    need(so==wso&&os==wos,"exact endpoint sets");
    need(g.ask(query("ASK WHERE { "+line(x)+" }"))==expected.contains(x),"exact membership");
}
using Route=std::array<unsigned,8>;
constexpr Route ordinary{0,0,0,0,0,1,1,0};
constexpr Route negative{0,1,1,1,0,0,0,0};
constexpr Route reuse{0,1,1,0,1,0,1,0};
constexpr Route none{};
constexpr Route mismatch_row{0,1,1,0,0,1,1,1};
constexpr Route mismatch_zero{0,1,1,1,0,1,1,1};
constexpr Route mismatch_after_clone{0,1,1,0,1,1,2,1};
constexpr Route callback_cancel{0,1,1,0,0,0,0,0};
void reset(){route.fill(0);forced_mismatch=0;proof_cancel=nullptr;clone_fault=false;}
void record(const std::string& name,const Route& expected,std::uint64_t d,std::uint64_t a,bool rejected){
    need(route==expected,"exact adaptive route");
    std::cout<<"AMDNP_CASE "<<++records<<" "<<name;
    for(unsigned i=1;i<route.size();++i)std::cout<<" "<<route[i];
    std::cout<<" "<<d<<" "<<a<<" "<<(rejected?1:0)<<"\n";
}
Store run(const std::string& name,const Store& base,const Rows& before,const std::string& request,
          const Rows& after,std::uint64_t d,std::uint64_t a,Route predicted,const Triple& probe,
          unsigned mismatch=0){
    reset();forced_mismatch=mismatch;
    std::istringstream in(request);auto staged=MemorySession::stage(base,in,{});
    need(staged.changes.deleted==d&&staged.changes.inserted==a,"exact typed change receipt");
    need(read(base)==before&&read(staged.store)==after,"exact current and pinned old lexical sets");
    endpoints(staged.store,after,probe);endpoints(base,before,probe);
    std::size_t n=0;
    staged.store.select(query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==1&&r[0]=="\""+std::to_string(after.size())+"\"^^<http://www.w3.org/2001/XMLSchema#integer>","exact typed count");
        ++n;
    });
    need(n==1,"one count row");
    record(name,enabled?predicted:ordinary,d,a,false);
    return std::move(staged.store);
}
void rejected(const std::string& name,const Store& base,const Rows& before,const std::string& request,
              std::stop_token token={},std::string_view diagnostic={}){
    reset();bool bad=false;
    try{std::istringstream in(request);auto x=MemorySession::stage(base,in,token);(void)x;}
    catch(const std::exception& ex){
        need(diagnostic.empty()||std::string_view(ex.what()).find(diagnostic)!=std::string_view::npos,"exact expected rejection diagnostic");bad=true;
    }
    need(bad&&read(base)==before,"exact rejection and pinned graph");record(name,none,0,0,true);
}
}
namespace triplebit {
void adaptive_mdnp_test_route(unsigned n) {
    if(n<route.size())++route[n];
    if(n==2&&proof_cancel)proof_cancel->request_stop();
    if(n==6&&clone_fault)throw std::bad_alloc();
}
unsigned adaptive_mdnp_test_mismatch() noexcept {return forced_mismatch;}
}
namespace {
Rows seed(std::string_view kind,unsigned n=4096){
    if(kind=="dense"){
        Rows r;for(unsigned i=0;i<n;++i)r.insert(t("s"+std::to_string(i/64),"p","o"+std::to_string(i%64)));return r;
    }
    if(kind=="sparse"){
        Rows r;for(unsigned i=0;i<n;++i)r.insert(t("s"+std::to_string(i),"p"+std::to_string(i%8),"o"+std::to_string(i)));return r;
    }
    need(kind=="small"||kind=="emptied","fixed seed kind");
    return {t("a","p","b"),t("b","p","a"),t("a","emptied","b"),
            t("only_s","marker","a"),t("a","marker","only_o"),{iri("a"),iri("p"),"\"typed\""}};
}
struct Spec{
    const char* name;const char* kind;Triple probe;std::array<std::string,2> requests;
    std::uint64_t d0,a0,d1,a1;
};
const std::array<Spec,20> specs{{
    {"T01_missing_subject","small",{"<https://mdnp.invalid/unknown_s>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},0,0,0,0},
    {"T02_missing_object","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/unknown_o>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/unknown_o> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/unknown_o> .\n }"},0,0,0,0},
    {"T03_missing_predicate","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/unknown_p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/b> .\n }"},0,0,0,0},
    {"T04_all_missing","small",{"<https://mdnp.invalid/unknown_s>","<https://mdnp.invalid/unknown_p>","<https://mdnp.invalid/unknown_o>"},{"DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/unknown_o> .\n }","DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/unknown_p> <https://mdnp.invalid/unknown_o> .\n }"},0,0,0,0},
    {"T05_predicate_only_as_subject","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/only_s>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_s> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_s> <https://mdnp.invalid/b> .\n }"},0,0,0,0},
    {"T06_predicate_only_as_object","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/only_o>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_o> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/only_o> <https://mdnp.invalid/b> .\n }"},0,0,0,0},
    {"T07_emptied","emptied",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/emptied>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/emptied> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/emptied> <https://mdnp.invalid/b> .\n }"},0,0,0,0},
    {"T08_dense_missing_subject","dense",{"<https://mdnp.invalid/missing_dense>","<https://mdnp.invalid/p>","<https://mdnp.invalid/o0>"},{"DELETE DATA { <https://mdnp.invalid/missing_dense> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }","DELETE DATA { <https://mdnp.invalid/missing_dense> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }"},0,0,0,0},
    {"C01_dense_known_absent","dense",{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p>","<https://mdnp.invalid/s1>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/s1> .\n }","DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/s1> .\n }"},0,0,0,0},
    {"C02_dense_changed","dense",{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p>","<https://mdnp.invalid/o0>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }","INSERT DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p> <https://mdnp.invalid/o0> .\n }"},1,0,0,1},
    {"T09_sparse_missing_object","sparse",{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p0>","<https://mdnp.invalid/missing_sparse>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/missing_sparse> .\n }","DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/missing_sparse> .\n }"},0,0,0,0},
    {"C03_sparse_known_absent","sparse",{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p0>","<https://mdnp.invalid/o1>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o1> .\n }","DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o1> .\n }"},0,0,0,0},
    {"C04_sparse_changed","sparse",{"<https://mdnp.invalid/s0>","<https://mdnp.invalid/p0>","<https://mdnp.invalid/o0>"},{"DELETE DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o0> .\n }","INSERT DATA { <https://mdnp.invalid/s0> <https://mdnp.invalid/p0> <https://mdnp.invalid/o0> .\n }"},1,0,0,1},
    {"C05_known_absent","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/a>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/a> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/a> .\n }"},0,0,0,0},
    {"C06_literal_fallback","small",{"<https://mdnp.invalid/unknown_s>","<https://mdnp.invalid/p>","\"never\""},{"DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> \"never\" .\n }","DELETE DATA { <https://mdnp.invalid/unknown_s> <https://mdnp.invalid/p> \"never\" .\n }"},0,0,0,0},
    {"C07_nonascii_fallback","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/nonascii-é>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/nonascii-é> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/nonascii-é> .\n }"},0,0,0,0},
    {"C08_small_changed","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},1,0,0,1},
    {"C09_set_missing_two","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/missing1> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n<https://mdnp.invalid/missing2> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/missing1> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n<https://mdnp.invalid/missing2> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},0,0,0,0},
    {"C10_multi_net_zero","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }; INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","DELETE DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }; INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},1,1,1,1},
    {"C11_duplicate_insert","small",{"<https://mdnp.invalid/a>","<https://mdnp.invalid/p>","<https://mdnp.invalid/b>"},{"INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }","INSERT DATA { <https://mdnp.invalid/a> <https://mdnp.invalid/p> <https://mdnp.invalid/b> .\n }"},0,0,0,0},
}};
void original_cases(){
    for(unsigned j=0;j<specs.size();++j){
        const auto& x=specs[j];Rows before=seed(x.kind);auto g=build(before);
        if(std::string_view(x.kind)=="emptied"){
            const auto e=t("a","emptied","b");std::istringstream in(req(false,{e}));
            auto st=MemorySession::stage(g,in,{});
            need(st.changes.deleted==1&&!st.changes.inserted,"retained dictionary setup");
            before.erase(e);need(read(st.store)==before,"exact emptied seed");g=std::move(st.store);
        }
        for(unsigned k=0;k<2;++k){
            const auto d=k?x.d1:x.d0,a=k?x.a1:x.a0;
            Rows after=before;
            if(d&&!a)need(after.erase(x.probe)==1,"model delete");
            if(a&&!d)need(after.insert(x.probe).second,"model insert");
            const Route predicted=(j==7||j==10)?negative:
                ((j==8||j==11||((j==9||j==12)&&k==0))?reuse:ordinary);
            g=run(std::string(x.name)+"_"+std::to_string(k),g,before,x.requests[k],after,d,a,predicted,x.probe);
            before=std::move(after);
        }
    }
}
void expanded(){
    for(const std::string_view kind:{"dense","sparse"})for(unsigned n:{4095U,4096U,4097U}){
        const auto rows=seed(kind,n);const auto g=build(rows);
        const auto probe=t("missing",kind=="dense"?"p":"p0","o0");
        (void)run("size_"+std::string(kind)+"_"+std::to_string(n),g,rows,req(false,{probe}),rows,0,0,n<4096?ordinary:negative,probe);
    }
    const auto rows=seed("dense");const auto g=build(rows);
    for(unsigned i=0;i<3;++i){
        auto probe=t("s0","p","o0");probe[i]=iri("missing");
        (void)run("large_missing_"+std::to_string(i),g,rows,req(false,{probe}),rows,0,0,negative,probe);
    }
    const auto missing=t("missing","p","o0");
    // Real parser normalizes an escaped IRI alias before the generated row.
    const Triple alias{missing[0],missing[1],"<https://mdnp.invalid/\\u006F0>"};
    (void)run("canonical_escaped_alias",g,rows,req(false,{alias}),rows,0,0,negative,missing);
    const Triple literal{missing[0],missing[1],"\"never\""};
    const Triple utf8{missing[0],missing[1],iri("nonascii-\xc3\xa9")};
    (void)run("large_negative_literal",g,rows,req(false,{literal}),rows,0,0,reuse,literal);
    (void)run("large_negative_utf8",g,rows,req(false,{utf8}),rows,0,0,reuse,utf8);
    const auto edge=t("s0","p","o0");auto plus=rows;auto extra=t("s0","retired_predicate","o0");plus.insert(extra);
    const auto old=build(plus);auto current=run("retire_last_bucket",old,plus,req(false,{extra}),rows,1,0,reuse,extra);
    (void)run("retained_bucket_missing",current,rows,req(false,{extra}),rows,0,0,negative,extra);
    need(read(old)==plus,"retained prior graph after later no-op");
    auto minus=rows;minus.erase(edge);
    (void)run("proof_row_mismatch",g,rows,req(false,{missing}),rows,0,0,mismatch_row,missing,1);
    (void)run("proof_zero_callback_model",g,rows,req(false,{missing}),rows,0,0,mismatch_zero,missing,2);
    (void)run("proof_extra_callback_after_clone_model",g,rows,req(false,{edge}),minus,1,0,mismatch_after_clone,edge,3);
    rejected("unsupported_where",g,rows,"DELETE WHERE { ?s ?p ?o }");
    rejected("malformed_input",g,rows,"DELETE DATA { "+iri("s0")+" "+iri("p")+" ");
    std::stop_source pre;pre.request_stop();rejected("pre_cancel",g,rows,req(false,{missing}),pre.get_token(),"query cancelled");
    reset();std::stop_source during;proof_cancel=&during;bool cancelled=false;
    try{std::istringstream in(req(false,{missing}));const auto st=MemorySession::stage(g,in,during.get_token());
        need(!st.changes.deleted&&!st.changes.inserted&&read(st.store)==rows,"OFF exact noncancelled fallback");
    }catch(const std::runtime_error& ex){need(std::string_view(ex.what())=="query cancelled","exact cancel");cancelled=true;}
    proof_cancel=nullptr;need(cancelled==enabled&&read(g)==rows,"exact seam cancellation and retained graph");
    record("callback_cancel",enabled?callback_cancel:ordinary,0,0,cancelled);
    reset();clone_fault=true;bool failed=false;
    try{std::istringstream in(req(false,{edge}));auto st=MemorySession::stage(g,in,{});(void)st;}
    catch(const std::bad_alloc&){failed=true;}
    clone_fault=false;need(failed&&read(g)==rows,"allocation failure leaves original");
    record("clone_bad_alloc",enabled?reuse:ordinary,0,0,true);
}
}
int main(int argc,char**){
    try{
        need(argc==1,"no arbitrary argv");original_cases();expanded();
        need(records==62,"fixed cases");
        std::cout<<"AMDNP_TERMINAL "<<records<<"\n";return 0;
    }catch(const std::exception& ex){std::cerr<<ex.what()<<"\n";return 1;}
}
