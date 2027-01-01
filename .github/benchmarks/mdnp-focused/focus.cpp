// MDNP validation-only exact route helper. No launch/compile authority.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_MDNP_TEST_HOOK) || TRIPLEBIT_PRIVATE_MEMORY_MDNP_TEST_HOOK != 1
#error "MDNP focused validation requires separate diagnostic source overlay"
#endif
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple = std::array<std::string,3>;
using Rows = std::set<Triple>;
thread_local std::array<unsigned,4> route{};
thread_local bool forced_mismatch=false;
thread_local std::stop_source* proof_cancel=nullptr;
unsigned records=0;
#if defined(TRIPLEBIT_PRIVATE_MEMORY_MISSING_DELETE_PRECLONE) && TRIPLEBIT_PRIVATE_MEMORY_MISSING_DELETE_PRECLONE == 1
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
    std::set<std::array<std::string,2>> so,os,wso,wos;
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
void reset(){route.fill(0);forced_mismatch=false;proof_cancel=nullptr;}
void record(const char* name,unsigned fast,unsigned clone,unsigned proof,std::uint64_t d,std::uint64_t a,bool rejected){
    need(route==std::array<unsigned,4>{0,fast,clone,proof},"exact focused route");
    std::cout<<"MDNP_CASE "<<++records<<" "<<name<<" fast="<<fast<<" clone="<<clone
        <<" proof="<<proof<<" deleted="<<d<<" inserted="<<a<<" rejected="<<(rejected?1:0)<<"\n";
}
Store run(const char* name,const Store& base,const Rows& before,const std::string& request,
          const Rows& after,std::uint64_t d,std::uint64_t a,bool eligible,Triple probe,bool mismatch=false){
    reset();forced_mismatch=mismatch;
    std::istringstream in(request);auto staged=MemorySession::stage(base,in,{});
    need(staged.changes.deleted==d&&staged.changes.inserted==a,"exact typed change receipt");
    need(read(base)==before&&read(staged.store)==after,"exact current and pinned old lexical sets");
    endpoints(staged.store,after,probe);
    endpoints(base,before,probe);
    const unsigned proof=(enabled&&eligible)?1:0;
    const unsigned fast=(enabled&&eligible&&!mismatch)?1:0;
    record(name,fast,1-fast,proof,d,a,false);return std::move(staged.store);
}
void rejected(const char* name,const Store& base,const Rows& before,const std::string& request,
              std::stop_token token={},std::string_view diagnostic={}){
    reset();bool bad=false;try{std::istringstream in(request);auto x=MemorySession::stage(base,in,token);(void)x;}
    catch(const std::exception& ex){need(diagnostic.empty()||std::string_view(ex.what()).find(diagnostic)!=std::string_view::npos,"exact expected rejection diagnostic");bad=true;}
    need(bad&&read(base)==before,"exact rejection and pinned graph");record(name,0,0,0,0,0,true);
}
}
namespace triplebit {
void mdnp_test_route(unsigned n) noexcept {
    if(n<route.size())++route[n];
    if(n==3&&proof_cancel)proof_cancel->request_stop();
}
bool mdnp_test_mismatch() noexcept {return forced_mismatch;}
}
namespace {
void focused(){
    const auto a=t("a","p","b"),b=t("b","p","a"),empty=t("a","emptied","b");
    const auto s_only=t("only_s","marker","a"),o_only=t("a","marker","only_o");
    const Triple literal{iri("a"),iri("p"),"\"typed\""};
    const Rows rows{a,b,empty,s_only,o_only,literal};const Store g=build(rows);
    auto absent=[&](const char* name,Triple x,bool eligible=true,bool mismatch=false){(void)run(name,g,rows,req(false,{x}),rows,0,0,eligible,x,mismatch);};
    absent("missing_subject",t("unknown_s","p","b"));
    absent("missing_object",t("a","p","unknown_o"));
    absent("missing_predicate",t("a","unknown_p","b"));
    absent("all_missing",t("unknown_s","unknown_p","unknown_o"));
    absent("predicate_only_as_subject",t("a","only_s","b"));
    absent("predicate_only_as_object",t("a","only_o","b"));
    absent("known_absent_pair_existing_bucket",t("a","p","a"),false);
    absent("unknown_subject_invalid_literal",{iri("unknown_s"),iri("p"),"\"never\""},false);
    absent("unknown_object_nonascii_iri", {iri("a"),iri("p"),iri("nonascii-\xc3\xa9")},false);
    absent("proof_mismatch",t("unknown_s","p","b"),true,true);
    Rows minus=rows;minus.erase(a);
    (void)run("changed_known_delete",g,rows,req(false,{a}),minus,1,0,false,a);
    Rows minus_lit=rows;minus_lit.erase(literal);
    (void)run("changed_literal_delete",g,rows,req(false,{literal}),minus_lit,1,0,false,literal);
    Rows e=rows;e.erase(empty);const Store emptied=run("empty_bucket_changed_delete",g,rows,req(false,{empty}),e,1,0,false,empty);
    (void)run("retained_dictionary_emptied_bucket",emptied,e,req(false,{empty}),e,0,0,true,empty);
    (void)run("set_missing_two",g,rows,req(false,{t("missing1","p","b"),t("missing2","p","b")}),rows,0,0,false,a);
    (void)run("set_mixed",g,rows,req(false,{a,t("missing1","p","b")}),minus,1,0,false,a);
    (void)run("multi_delete_unknown_then_known",g,rows,req(false,{t("missing1","p","b")})+"; "+req(false,{a}),minus,1,0,false,a);
    (void)run("multi_nonzero_net_zero",g,rows,req(false,{a})+"; "+req(true,{a}),rows,1,1,false,a);
    (void)run("duplicate_insert",g,rows,req(true,{a}),rows,0,0,false,a);
    auto novel=t("novel","p","b");Rows plus=rows;plus.insert(novel);
    (void)run("novel_insert",g,rows,req(true,{novel}),plus,0,1,false,novel);
    reset();std::istringstream blank("INSERT DATA { "+iri("a")+" "+iri("p")+" _:fresh . }");
    const auto staged=MemorySession::stage(g,blank,{});auto blank_rows=read(staged.store);
    for(const auto& x:rows)need(blank_rows.erase(x)==1,"blank insertion preserves originals");
    need(blank_rows.size()==1&&(*blank_rows.begin())[0]==iri("a")&&(*blank_rows.begin())[1]==iri("p")&&(*blank_rows.begin())[2].starts_with("_:")&&read(g)==rows&&staged.changes.inserted==1&&staged.changes.deleted==0,"exact blank shape and unchanged base");
    record("blank_insert",0,1,0,0,1,false);
    rejected("unsupported_where",g,rows,"DELETE WHERE { ?s ?p ?o }");
    rejected("malformed_input",g,rows,"DELETE DATA { "+iri("a")+" "+iri("p")+" ");
    std::string over="DELETE DATA { ";for(unsigned i=0;i<4096;++i)over+=line(t("missing1","p","b"));over+=" }";
    rejected("original_workspace_budget",g,rows,over,{},"SPARQL Update request exceeds its parser workspace");
    std::stop_source pre;pre.request_stop();rejected("pre_cancel",g,rows,req(false,{t("unknown_s","p","b")}),pre.get_token(),"query cancelled");
    reset();std::stop_source during;proof_cancel=&during;
    bool cancelled=false;try{std::istringstream in(req(false,{t("unknown_s","p","b")}));auto st=MemorySession::stage(g,in,during.get_token());need(st.changes.deleted==0&&st.changes.inserted==0&&read(st.store)==rows,"OFF exact noncancelled fallback");}
    catch(const std::runtime_error& ex){need(std::string_view(ex.what())=="query cancelled","exact cancellation error");cancelled=true;}
    proof_cancel=nullptr;need(cancelled==enabled&&read(g)==rows,"exact proof-time test cancellation and pinned graph");
    record("proof_cancel_seam",0,enabled?0:1,enabled?1:0,0,0,cancelled);
    Rows dense,sparse;for(unsigned i=0;i<64;++i)for(unsigned j=0;j<64;++j)dense.insert(t("s"+std::to_string(i),"p","o"+std::to_string(j)));
    for(unsigned i=0;i<4096;++i)sparse.insert(t("s"+std::to_string(i),"p"+std::to_string(i%8),"o"+std::to_string(i)));
    const Store d=build(dense),s=build(sparse);
    const auto md=t("missing_dense","p","o0"),ms=t("s0","p0","missing_sparse");
    (void)run("dense_missing_subject",d,dense,req(false,{md}),dense,0,0,true,md);
    (void)run("sparse_missing_object",s,sparse,req(false,{ms}),sparse,0,0,true,ms);
}
}
int main(int argc,char**){
    try{
        need(argc==1,"no arbitrary argv");
        focused();
        need(records==28,"exact fixed case count");
        std::cout<<"MDNP_TERMINAL "<<records<<"\n";return 0;
    }catch(const std::exception& ex){std::cerr<<ex.what()<<"\n";return 1;}
}
