// MDNP IRI-length fence focused validation-only helper. No launch/compile authority.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "storage/graph.hpp"
#include <algorithm>
#include <filesystem>
#include <cstdlib>
#include <cstring>
#include <system_error>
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
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_TEST_HOOK) || TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_TEST_HOOK != 1
#error "MDNP length fence focused validation requires separate diagnostic-only overlay"
#endif
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple = std::array<std::string,3>;
using Rows = std::set<Triple>;
thread_local std::array<unsigned,13> route{};
thread_local bool active=false, force_mismatch=false, clone_fault=false, owner_seen=false;
thread_local unsigned bound_seen=65535, cancel_event=0;
thread_local std::stop_source* proof_cancel=nullptr;
unsigned records=0;
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE) && TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE == 1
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
using Route=std::array<unsigned,13>;
constexpr Route ordinary_delete{0,1,1,0,0,3,0,0};
constexpr Route ordinary_insert{0,1,1,0,0,0,0,0};
constexpr Route ordinary_two_deletes{0,1,1,0,0,6,0,0};
constexpr Route ordinary_delete_insert{0,1,2,0,0,3,0,0};
constexpr Route negative{0,0,0,1,1,3,1,1,1,0,1};
constexpr Route ordinary_cold_reject{0,1,1,0,0,3,0,0,1,1,0};
constexpr Route none{};
constexpr Route callback_cancel{0,0,0,1,1,0,0,0,1,0,0};
constexpr Route post_cancel{0,0,0,1,1,3,1,0,1,0,0};
constexpr Route ordinary_cancel{0,1,1,0,0,0,0,0};
constexpr Route clone_cancel{0,1,0,0,0,0,0,0};
Route small_accepted(Route r){r[12]=1;return r;}
Route small_attempt(Route r){r[11]=1;return r;}
Route small_proof(Route r){return small_attempt(small_accepted(r));}
void reset(){route.fill(0);active=false;bound_seen=65535;owner_seen=false;force_mismatch=false;clone_fault=false;cancel_event=0;proof_cancel=nullptr;}
void record(const std::string& name,const Route& wanted,std::uint64_t d,std::uint64_t a,bool rejected,unsigned bound=65535){
    need(!active&&route==wanted,"exact length-fence route and lookup count");
    need((enabled&&bound!=65535)?bound_seen==bound:(!enabled?bound_seen==65535:true),"exact bound witness");
    std::cout<<"LF_CASE "<<++records<<" "<<name;
    for(unsigned i=1;i<route.size();++i)std::cout<<" "<<route[i];
    std::cout<<" "<<d<<" "<<a<<" "<<(rejected?1:0)<<" "<<bound_seen<<"\n";
}
Store run(const std::string& name,const Store& base,const Rows& before,const std::string& request,
          const Rows& after,std::uint64_t d,std::uint64_t a,Route offRoute,Route onRoute,const Triple& probe,
          unsigned bound=65535){
    reset();std::istringstream in(request);active=true;auto staged=MemorySession::stage(base,in,{});active=false;
    need(staged.changes.deleted==d&&staged.changes.inserted==a,"exact typed change receipt");
    need(read(base)==before&&read(staged.store)==after,"exact current and pinned old lexical sets");
    endpoints(staged.store,after,probe);endpoints(base,before,probe);
    std::size_t n=0;
    staged.store.select(query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==1&&r[0]=="\""+std::to_string(after.size())+"\"^^<http://www.w3.org/2001/XMLSchema#integer>","exact typed count");++n;
    });
    need(n==1,"one count row");
    if(enabled&&base.size()<4096)onRoute=small_attempt(onRoute);
    record(name,enabled?onRoute:offRoute,d,a,false,bound);return std::move(staged.store);
}
void rejected(const std::string& name,const Store& base,const Rows& before,const std::string& request,
              const Route& wanted,std::stop_token token={},std::string_view diagnostic={}){
    bool bad=false;active=true;
    try{std::istringstream in(request);auto x=MemorySession::stage(base,in,token);(void)x;}
    catch(const std::exception& ex){need(diagnostic.empty()||std::string_view(ex.what()).find(diagnostic)!=std::string_view::npos,"exact expected rejection diagnostic");bad=true;}
    active=false;need(bad&&read(base)==before,"exact rejection and pinned graph");record(name,wanted,0,0,true);
}
}
namespace triplebit {
void mdnp_length_test_event(unsigned n){
    if(!active)return;
    if(n>=route.size())throw std::logic_error("unexpected diagnostic event");
    // The target-only helper returned null before ordinary clone or
    // returned the typed proof before stage returns, never replaying it.
    if(n==1&&route[8])need(route[9]==1&&!route[10],"cold nullopt returned before ordinary clone");
    if(n==7)need(route[8]==1&&!route[9]&&route[10]==1,"cold proof returned before stage success");
    if(n==9||n==10)need(route[8]==1&&!route[9]&&!route[10],"single cold helper return");
    if(n==11)need(!route[11]&&!route[12]&&!route[1]&&!route[8],"small gate before any helper or clone");
    if(n==12)need(route[11]==1&&!route[12]&&!route[1]&&!route[8],"small certificate before any helper or clone");
    if(n==8&&route[11])need(route[12]==1,"small cold entry only after strong certificate");
    ++route[n];
    if(n==cancel_event&&proof_cancel)proof_cancel->request_stop();
    if(n==1&&clone_fault)throw std::bad_alloc();
}
void mdnp_length_test_bound(unsigned n){if(active)bound_seen=n;}
void mdnp_length_test_owner(bool b){if(active)owner_seen=b;}
bool mdnp_length_test_force_mismatch() noexcept{return active&&force_mismatch;}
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
            const Route baseline=(j==18)?ordinary_delete_insert:
                ((j==17)?ordinary_two_deletes:
                ((j==19||((j==9||j==12||j==16)&&k==1))?ordinary_insert:ordinary_delete));
            const Route predicted=j==3?small_accepted(negative):(j==7||j==10)?negative:baseline;
            g=run(std::string(x.name)+"_"+std::to_string(k),g,before,x.requests[k],after,d,a,baseline,predicted,x.probe,j==3?30U:65535U);
            before=std::move(after);
        }
    }
}
void expanded(){
    for(const std::string_view kind:{"dense","sparse"})for(unsigned n:{4095U,4096U,4097U}){
        const auto rows=seed(kind,n);const auto g=build(rows);
        const auto probe=t("missing",kind=="dense"?"p":"p0","o0");
        (void)run("size_"+std::string(kind)+"_"+std::to_string(n),g,rows,req(false,{probe}),rows,0,0,
            ordinary_delete,n<4096?ordinary_delete:negative,probe,kind=="dense"?26:28);
    }
    const auto rows=seed("dense");const auto g=build(rows);
    for(unsigned i=0;i<3;++i){
        auto probe=t("s0","p","o0");probe[i]=iri("missing");
        (void)run("large_missing_"+std::to_string(i),g,rows,req(false,{probe}),rows,0,0,ordinary_delete,negative,probe,26);
    }
    for(const Triple probe:{t("s99","p","o0"),t("z","p","o0")}){
        (void)run(probe[0]==iri("s99")?"equal_length_missing":"short_missing",g,rows,req(false,{probe}),rows,0,0,ordinary_delete,ordinary_delete,probe,26);
    }
    const Triple long_known{"<urn:arbitrary:"+std::string(100,'x')+">",iri("p"),iri("o0")};
    const Triple long_equal{"<urn:arbitrary:"+std::string(100,'q')+">",iri("p"),iri("o0")};
    const Triple long_missing{"<urn:arbitrary:"+std::string(101,'z')+">",iri("p"),iri("o0")};
    const auto longer_bound=static_cast<unsigned>(long_known[0].size());auto plus=rows;plus.insert(long_known);
    auto added=run("insert_cross_ceiling",g,rows,req(true,{long_known}),plus,0,1,ordinary_insert,ordinary_insert,long_known,26);
    (void)run("equal_long_missing",added,plus,req(false,{long_equal}),plus,0,0,ordinary_delete,ordinary_delete,long_equal,longer_bound);
    (void)run("longer_arbitrary_missing",added,plus,req(false,{long_missing}),plus,0,0,ordinary_delete,negative,long_missing,longer_bound);
    auto retired=run("delete_highest_known",added,plus,req(false,{long_known}),rows,1,0,ordinary_delete,ordinary_delete,long_known,longer_bound);
    const auto old_target=t("missing_dense","p","o0");
    (void)run("orphan_ceiling_stays",retired,rows,req(false,{old_target}),rows,0,0,ordinary_delete,ordinary_delete,old_target,longer_bound);
    (void)run("old_root_ceiling_retained",g,rows,req(false,{old_target}),rows,0,0,ordinary_delete,negative,old_target,26);
    // Alias of known IRI; parser may canonicalize it before callback.
    // Either canonicalization or the strict lexical guard must retain ordinary clone.
    auto alias=long_known;alias[0]="<urn:arbitrary:\\u0078"+std::string(99,'x')+">";
    (void)run("known_long_escaped_alias",added,plus,req(false,{alias}),rows,1,0,ordinary_delete,ordinary_delete,long_known,longer_bound);
    const auto literal=Triple{iri("missing_dense"),iri("p"),"\"never\""};
    const auto utf8=Triple{iri("missing_dense"),iri("p"),iri("nonascii-\xc3\xa9")};
    (void)run("literal_fallback",g,rows,req(false,{literal}),rows,0,0,ordinary_delete,ordinary_cold_reject,literal,26);
    (void)run("utf8_fallback",g,rows,req(false,{utf8}),rows,0,0,ordinary_delete,ordinary_cold_reject,utf8,26);
    const Triple v255{"<urn:"+std::string(249,'a')+">",iri("p"),iri("o0")};
    const Triple v256{"<urn:"+std::string(250,'b')+">",iri("p"),iri("o0")};
    const Triple v257{"<urn:"+std::string(251,'c')+">",iri("p"),iri("o0")};
    need(v255[0].size()==255&&v256[0].size()==256&&v257[0].size()==257,"fixed saturation lengths");
    auto rows255=rows;rows255.insert(v255);auto a255=run("insert_255",g,rows,req(true,{v255}),rows255,0,1,ordinary_insert,ordinary_insert,v255,26);
    (void)run("miss_256_before_saturation",a255,rows255,req(false,{v256}),rows255,0,0,ordinary_delete,negative,v256,255);
    auto rows256=rows255;rows256.insert(v256);auto a256=run("insert_256",a255,rows255,req(true,{v256}),rows256,0,1,ordinary_insert,ordinary_insert,v256,255);
    (void)run("saturated_missing",a256,rows256,req(false,{v257}),rows256,0,0,ordinary_delete,ordinary_delete,v257,256);
    (void)run("known_256",a256,rows256,req(false,{v256}),rows255,1,0,ordinary_delete,ordinary_delete,v256,256);
    // Cancellation/failure diagnostics are separate from performance source.
    reset();rejected("unsupported_where",g,rows,"DELETE WHERE { ?s ?p ?o }",none);
    reset();rejected("malformed",g,rows,"DELETE DATA { "+iri("s0")+" "+iri("p")+" ",none);
    reset();std::stop_source pre;pre.request_stop();rejected("pre_cancel",g,rows,req(false,{old_target}),none,pre.get_token(),"query cancelled");
    const auto edge=t("s0","p","o0");
    reset();clone_fault=true;rejected("clone_bad_alloc",g,rows,req(false,{edge}),clone_cancel);
    reset();std::stop_source ordinaryStop;proof_cancel=&ordinaryStop;cancel_event=2;rejected("ordinary_callback_cancel",g,rows,req(false,{edge}),ordinary_cancel,ordinaryStop.get_token(),"query cancelled");
    reset();std::stop_source proofStop;proof_cancel=&proofStop;cancel_event=enabled?4:2;
    rejected("proof_callback_cancel",g,rows,req(false,{old_target}),enabled?callback_cancel:ordinary_cancel,proofStop.get_token(),"query cancelled");
    // OFF has no proof-specific final hook; its original normal no-op remains exact.
    if(enabled){
        reset();std::stop_source postStop;proof_cancel=&postStop;cancel_event=6;
        rejected("proof_post_cancel",g,rows,req(false,{old_target}),post_cancel,postStop.get_token(),"query cancelled");
        reset();force_mismatch=true;rejected("proof_mismatch_no_replay",g,rows,req(false,{old_target}),callback_cancel,{},"MDNP length fence lexical invariant");
    }else{
        (void)run("proof_post_cancel",g,rows,req(false,{old_target}),rows,0,0,ordinary_delete,negative,old_target,26);
        (void)run("proof_mismatch_no_replay",g,rows,req(false,{old_target}),rows,0,0,ordinary_delete,negative,old_target,26);
    }
}
void shared_owner_stage(){
    auto rows=seed("sparse",8192);const auto g=build(rows);
    const auto edge=t("s0","p0","o0");auto minus=rows;minus.erase(edge);
    auto frozen=run("large_owner_freeze_stage",g,rows,req(false,{edge}),minus,1,0,ordinary_delete,ordinary_delete,edge,28);
    need(!owner_seen,"initial eager source not frozen");
    const Triple missing{"<urn:owner:"+std::string(80,'m')+">",iri("p0"),iri("o0")};
    (void)run("large_owner_missing",frozen,minus,req(false,{missing}),minus,0,0,ordinary_delete,negative,missing,28);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    constexpr bool owner_expected=true;
#else
    constexpr bool owner_expected=false;
#endif
    need(owner_seen==owner_expected,"actual next generation frozen owner route");
    const Triple novel{"<urn:owner:"+std::string(100,'n')+">",iri("p0"),iri("o0")};
    auto plus=minus;plus.insert(novel);
    auto changed=run("large_owner_novel_insert",frozen,minus,req(true,{novel}),plus,0,1,ordinary_insert,ordinary_insert,novel,28);
    need(owner_seen==owner_expected,"novel insertion begins from expected owner");
    (void)run("large_owner_inserted_known",changed,plus,req(false,{novel}),minus,1,0,ordinary_delete,ordinary_delete,novel,static_cast<unsigned>(novel[0].size()));
    need(owner_seen==owner_expected&&read(frozen)==minus&&read(g)==rows,"materialization/refreeze and old snapshots");
}
void small_all_three_cases(){
    const Triple known=t("a","p","b"),all=t("unknown_s","unknown_p","unknown_o");
    const Rows one{known};const auto g=build(one);const auto empty=build({});
    need(known[0].size()==24&&all[0].size()==32&&all[1].size()==32&&all[2].size()==32,"exact small all-three lengths");
    (void)run("small_empty_all_three",empty,{},req(false,{all}),{},0,0,ordinary_delete,ordinary_delete,all,0);
    (void)run("small_size1_all_three",g,one,req(false,{all}),one,0,0,ordinary_delete,small_accepted(negative),all,24);
    const auto oneLong=t("unknown_s","p","b"),twoLong=t("unknown_s","unknown_p","b");
    (void)run("small_one_long",g,one,req(false,{oneLong}),one,0,0,ordinary_delete,ordinary_delete,oneLong,24);
    (void)run("small_two_long",g,one,req(false,{twoLong}),one,0,0,ordinary_delete,ordinary_delete,twoLong,24);
    const Triple literal{all[0],all[1],"\""+std::string(40,'l')+"\""};
    const Triple utf8{all[0],all[1],iri("unknown_utf8-\xc3\xa9")};
    (void)run("small_long_literal_fallback",g,one,req(false,{literal}),one,0,0,ordinary_delete,small_accepted(ordinary_cold_reject),literal,24);
    (void)run("small_long_utf8_fallback",g,one,req(false,{utf8}),one,0,0,ordinary_delete,small_accepted(ordinary_cold_reject),utf8,24);
    const Triple knownEscaped{"<https://mdnp.invalid/\\u0061>",all[1],all[2]};
    const Triple knownCanonical{known[0],all[1],all[2]};
    (void)run("small_escaped_known_canonical",g,one,req(false,{knownEscaped}),one,0,0,ordinary_delete,ordinary_delete,knownCanonical,24);
    const Triple absentEscaped{"<https://mdnp.invalid/unknown_\\u0073>",all[1],all[2]};
    (void)run("small_escaped_absent_canonical",g,one,req(false,{absentEscaped}),one,0,0,ordinary_delete,small_accepted(negative),all,24);
    reset();rejected("small_variable_data",g,one,"DELETE DATA { ?s "+all[1]+" "+all[2]+" . }",none);
    reset();rejected("small_malformed_data",g,one,"DELETE DATA { "+all[0]+" "+all[1]+" ",none);
    auto plus=one;plus.insert(all);
    (void)run("small_insert_all_three",g,one,req(true,{all}),plus,0,1,ordinary_insert,ordinary_insert,all,24);
    (void)run("small_multi_all_three",g,one,req(false,{all})+"; "+req(true,{known}),one,0,0,ordinary_delete_insert,ordinary_delete_insert,all,24);
    const auto more=t("unknown_s2","unknown_p2","unknown_o2");
    (void)run("small_two_delete_rows",g,one,req(false,{all,more}),one,0,0,ordinary_two_deletes,ordinary_two_deletes,all,24);
    const Triple hist{"<urn:history:"+std::string(90,'h')+">",known[1],known[2]};
    auto hrows=one;hrows.insert(hist);const auto hb=static_cast<unsigned>(hist[0].size());
    auto high=run("small_history_insert",g,one,req(true,{hist}),hrows,0,1,ordinary_insert,ordinary_insert,hist,24);
    auto retired=run("small_history_delete",high,hrows,req(false,{hist}),one,1,0,ordinary_delete,ordinary_delete,hist,hb);
    (void)run("small_history_conservative",retired,one,req(false,{all}),one,0,0,ordinary_delete,ordinary_delete,all,hb);
    (void)run("small_old_root_bound",g,one,req(false,{all}),one,0,0,ordinary_delete,small_accepted(negative),all,24);
    const Triple sat{"<urn:"+std::string(250,'s')+">",known[1],known[2]};
    const Triple satMissing{"<urn:"+std::string(251,'u')+">","<urn:"+std::string(251,'v')+">","<urn:"+std::string(251,'w')+">"};
    auto satRows=one;satRows.insert(sat);need(sat[0].size()==256&&satMissing[0].size()==257,"exact small saturation lengths");
    auto saturated=run("small_saturated_insert",g,one,req(true,{sat}),satRows,0,1,ordinary_insert,ordinary_insert,sat,24);
    (void)run("small_saturated_all_three",saturated,satRows,req(false,{satMissing}),satRows,0,0,ordinary_delete,ordinary_delete,satMissing,256);
    for(unsigned n:{4095U,4096U}){
        const auto rows=seed("dense",n);const auto large=build(rows);
        (void)run("small_all_three_size_"+std::to_string(n),large,rows,req(false,{all}),rows,0,0,ordinary_delete,
            n<4096?small_accepted(negative):negative,all,26);
    }
    reset();std::stop_source pre;pre.request_stop();
    rejected("small_pre_cancel",g,one,req(false,{all}),none,pre.get_token(),"query cancelled");
    reset();clone_fault=true;
    rejected("small_clone_bad_alloc",g,one,req(false,{oneLong}),enabled?small_attempt(clone_cancel):clone_cancel);
    reset();std::stop_source cb;proof_cancel=&cb;cancel_event=enabled?4:2;
    rejected("small_proof_callback_cancel",g,one,req(false,{all}),enabled?small_proof(callback_cancel):ordinary_cancel,cb.get_token(),"query cancelled");
    if(enabled){
        reset();std::stop_source post;proof_cancel=&post;cancel_event=6;
        rejected("small_proof_post_cancel",g,one,req(false,{all}),small_proof(post_cancel),post.get_token(),"query cancelled");
        reset();force_mismatch=true;
        rejected("small_proof_mismatch_no_replay",g,one,req(false,{all}),small_proof(callback_cancel),{},"MDNP length fence lexical invariant");
    }else{
        (void)run("small_proof_post_cancel",g,one,req(false,{all}),one,0,0,ordinary_delete,small_accepted(negative),all,24);
        (void)run("small_proof_mismatch_no_replay",g,one,req(false,{all}),one,0,0,ordinary_delete,small_accepted(negative),all,24);
    }
}
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_PERSISTENCE_TEST) && TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_PERSISTENCE_TEST == 1
struct TempDir {
    std::filesystem::path path;
    TempDir(){
        // Dedicated focused-only private synthetic scratch, no arbitrary caller path.
        char name[]="/tmp/triplebit-mdnp-length-focus-XXXXXX";
        const char* p=::mkdtemp(name);if(!p)throw std::runtime_error("mkdtemp focused scratch");
        path=p;
    }
    void cleanup(){std::error_code ec;std::filesystem::remove_all(path,ec);need(!ec&&!std::filesystem::exists(path),"focused scratch removed");path.clear();}
    ~TempDir(){if(!path.empty()){std::error_code ec;std::filesystem::remove_all(path,ec);}}
};
void persistence(){
    TempDir tmp;const auto path=tmp.path/"synthetic.tb";
    {
    auto rows=seed("sparse");
    const Triple known{"<urn:persisted:"+std::string(95,'k')+">",iri("p0"),iri("o0")};rows.insert(known);
    const Triple missing{"<urn:persisted:"+std::string(96,'m')+">",iri("p0"),iri("o0")};
    const auto g=build(rows);g.save(path);const auto loaded=Store::open(path);
    need(read(loaded)==rows,"eager snapshot dictionary/rows");
    const auto bound=static_cast<unsigned>(known[0].size());
    (void)run("eager_snapshot_missing",loaded,rows,req(false,{missing}),rows,0,0,ordinary_delete,negative,missing,bound);
    auto removed=rows;removed.erase(known);
    (void)run("eager_snapshot_known",loaded,rows,req(false,{known}),removed,1,0,ordinary_delete,ordinary_delete,known,bound);
    const Triple walKnown{"<urn:wal:"+std::string(140,'w')+">",iri("p0"),iri("o0")};
    const Triple walMissing{"<urn:wal:"+std::string(141,'m')+">",iri("p0"),iri("o0")};
    {
        auto tx=Store::begin(path);std::istringstream in(req(true,{walKnown}));
        const auto receipt=tx.apply_sparql(in);need(receipt.inserted==1&&!receipt.deleted,"one novel persisted term");
        const auto committed=tx.commit();need(committed.inserted==1&&!committed.deleted,"one committed WAL row");
    }
    auto walRows=rows;walRows.insert(walKnown);const auto replayed=Store::open(path);
    need(read(replayed)==walRows&&read(loaded)==rows,"exact WAL replay and retained eager dictionary");
    const auto walBound=static_cast<unsigned>(walKnown[0].size());
    (void)run("eager_wal_missing",replayed,walRows,req(false,{walMissing}),walRows,0,0,ordinary_delete,negative,walMissing,walBound);
    auto walRemoved=walRows;walRemoved.erase(walKnown);
    (void)run("eager_wal_known",replayed,walRows,req(false,{walKnown}),walRemoved,1,0,ordinary_delete,ordinary_delete,walKnown,walBound);
    const auto disk=Store::open_disk(path,16U*1024U*1024U);
    reset();rejected("disk_not_admitted",disk,walRows,req(false,{walMissing}),none,{},"memory session requires a standalone eager graph");
    need(read(g)==rows,"source graph remains pinned");
    }
    tmp.cleanup();
}
#endif
}
namespace triplebit::detail {
struct MdnpLengthFenceTestAccess {
    static bool bound_sound(const Graph& g){
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE) && TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE == 1
        for(const auto& term:g.dictionary_view())if(term.size()>=2&&term.front()=='<'&&term.back()=='>'){
            if(std::min<std::size_t>(256,term.size())>g.mdnp_max_iri_bytes_)return false;
        }
#else
        (void)g;
#endif
        return true;
    }
    static void run(){
        Graph graph;
        graph.canonical_terms_=false;
        const std::string raw="<urn:raw:\\u0030>";const std::string normalized="<urn:raw:0>";
        graph.intern(raw);graph.intern("_:original");
        need(bound_sound(graph),"raw dictionary length certificate");graph.normalize_terms();
        need(graph.lookup(normalized)!=0&&bound_sound(graph),"normalized dictionary certificate");
        const std::string replaced="<urn:translated:"+std::string(75,'t')+">";
        graph.translate_blanks([&](std::string_view){return replaced;});
        need(graph.lookup(replaced)!=0&&bound_sound(graph),"translated key length certificate");
        Graph retained=graph;const std::string more="<urn:new:"+std::string(130,'n')+">";
        graph.intern(more);need(graph.lookup(more)!=0&&retained.lookup(more)==0&&bound_sound(graph)&&bound_sound(retained),"copied graph certificate and retained key set");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
        retained.freeze_inline_dictionary();Graph shared=retained;
        shared.intern(more);
        need(shared.lookup(more)!=0&&retained.lookup(more)==0&&shared.frozen_dictionary_==nullptr&&retained.frozen_dictionary_!=nullptr&&bound_sound(shared)&&bound_sound(retained),"frozen owner and materialize certificate");
        std::cout<<"LF_LIFECYCLE 1\n";
#else
        std::cout<<"LF_LIFECYCLE 0\n";
#endif
    }
};
}
int main(int argc,char**){
    try{
        need(argc==1,"no arbitrary argv");original_cases();expanded();shared_owner_stage();small_all_three_cases();
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_PERSISTENCE_TEST) && TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_PERSISTENCE_TEST == 1
        persistence();
#endif
        triplebit::detail::MdnpLengthFenceTestAccess::run();
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_PERSISTENCE_TEST) && TRIPLEBIT_PRIVATE_MEMORY_MDNP_LENGTH_PERSISTENCE_TEST == 1
        need(records==108,"fixed persistence opt-in cases");
#else
        need(records==103,"fixed no-persistence cases");
#endif
        std::cout<<"LF_TERMINAL "<<records<<"\n";return 0;
    }catch(const std::exception& ex){std::cerr<<ex.what()<<"\n";return 1;}
}
