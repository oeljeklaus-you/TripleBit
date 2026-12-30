// Source-only focused correctness draft. No clock or benchmark.
#include "storage/graph.hpp"
#include "storage/wah_run_intersection_test.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <filesystem>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <system_error>
#include <vector>
#include <sys/stat.h>

namespace {
using triplebit::Id;
using triplebit::detail::Triple;
using triplebit::Store;
using triplebit::detail::Graph;
using Lex = std::array<std::string,3>;
namespace fs=std::filesystem;
void need(bool value,const char* why){if(!value)throw std::runtime_error(why);}
std::string term(std::string_view x){return "<urn:wri:"+std::string(x)+">";}
std::string pred(unsigned i){return term("p"+std::to_string(i));}
struct Fixture {
    std::set<Lex> rows;
    std::string rdf;
    void add(std::string s,std::string p,std::string o){
        rdf+=s+" "+p+" "+o+" .\n";
        rows.insert({std::move(s),std::move(p),std::move(o)});
    }
};
Fixture make(){
    Fixture f;
    // Fixed start/end terms; after the first row all predicate IDs are contiguous.
    for(unsigned i=0;i<16384;++i)f.add(term("seed-s"),pred(i),term("seed-o"));
    for(unsigned i=7;i<2048;++i){
        // False pair coincidence as well as direct rows; orientation varies.
        if(i%11!=0)f.add(term("dense-s"),pred(i),term("dense-o"));
        else{f.add(term("dense-s"),pred(i),term("extra-o"));f.add(term("extra-s"),pred(i),term("dense-o"));}
        if(i%3==0)f.add(term("dense-s"),pred(i),term("degree-o"));
        if(i%3==1)f.add(term("degree-s"),pred(i),term("dense-o"));
    }
    f.add(term("dense-s"),pred(7),term("dense-o")); // input duplicate
    for(unsigned i=3000;i<5000;++i){
        if(i%2==0)f.add(term("even-s"),pred(i),term("even-o"));
        else f.add(term("odd-s"),pred(i),term("odd-o"));
    }
    for(unsigned i=5000;i<6500;++i){
        if(i<6000)f.add(term("partial-s"),pred(i),i>=5500?term("partial-o"):term("extra-o"));
        if(i>=6000)f.add(term("extra-s"),pred(i),term("partial-o"));
    }
    for(unsigned i=7000;i<7008;++i)f.add(term("tiny-s"),pred(i),term("tiny-o"));
    for(unsigned i=0;i<16;++i)f.add(term("gap-s"),pred(i*500+7),term("gap-o"));
    for(unsigned i=0;i<8;++i)f.add(term("raw-s"),pred(i*2000+7),term("raw-o"));
    for(unsigned i=7010;i<7017;++i)f.add(term("small-s"),pred(i),term("small-o"));
    for(unsigned i=7010;i<7018;++i)f.add(term("mixed-s"),pred(i),term("mixed-o"));
    for(unsigned i=8000;i<8016;++i){f.add(term("self"),pred(i),term("self"));f.add(term("false-s"),pred(i),term("extra-o"));f.add(term("extra-s"),pred(i),term("false-o"));}
    f.add(term("self"),pred(8016),term("marker"));
    // Two nonoverlapping dense intervals per endpoint; encoded zero fills
    // lie between intervals in both WAH streams.
    for(unsigned i=9000;i<9500;++i)f.add(term("zero-s"),pred(i),term("zero-other-o"));
    for(unsigned i=12000;i<12500;++i)f.add(term("zero-s"),pred(i),term("zero-other-o"));
    for(unsigned i=10200;i<10700;++i)f.add(term("zero-other-s"),pred(i),term("zero-o"));
    for(unsigned i=13500;i<14000;++i)f.add(term("zero-other-s"),pred(i),term("zero-o"));
    return f;
}
triplebit::Query parse(const std::string& text){std::istringstream s(text);return triplebit::parse_query(s);}
std::vector<Triple> oracle(const Fixture& f,const Graph& graph,Triple filter){
    std::vector<Triple> expected;
    for(const auto& r:f.rows){
        Triple t{graph.lookup(r[0]),graph.lookup(r[1]),graph.lookup(r[2])};
        need(t[0]&&t[1]&&t[2],"oracle lexical IDs");
        if((!filter[0]||filter[0]==t[0])&&(!filter[1]||filter[1]==t[1])&&(!filter[2]||filter[2]==t[2]))expected.push_back(t);
    }
    std::sort(expected.begin(),expected.end());return expected;
}
struct ExpectedWork {std::size_t candidate=0,common=0,so=0,os=0;};
ExpectedWork counts(const Fixture& f,const Graph& g,Triple filter){
    std::map<Id,std::size_t> s,o;
    for(const auto& r:f.rows){
        const auto p=g.lookup(r[1]);
        if(g.lookup(r[0])==filter[0])++s[p];
        if(g.lookup(r[2])==filter[2])++o[p];
    }
    ExpectedWork w;w.candidate=std::min(s.size(),o.size());
    for(auto [key,degree]:s){const auto found=o.find(key);if(found==o.end())continue;
        ++w.common;if(found->second<degree)++w.os;else ++w.so;}
    return w;
}
#ifdef TRIPLEBIT_PRIVATE_WAH_RUN_INTERSECTION_COUNTERS
using triplebit::detail::wri_work;
using triplebit::detail::wri_scan_test_hook;
std::stop_source* in_scan_stop = nullptr;
std::size_t in_scan_steps = 0;
void in_scan_request(){if(++in_scan_steps==8)in_scan_stop->request_stop();}
struct InScanHook {
    explicit InScanHook(std::stop_source& stop){
        need(!wri_scan_test_hook&&!in_scan_stop,"test hook not nested");
        in_scan_stop=&stop;in_scan_steps=0;wri_scan_test_hook=in_scan_request;
    }
    ~InScanHook(){wri_scan_test_hook=nullptr;in_scan_stop=nullptr;}
};
void clear(){wri_work={};}
void untouched(){need(wri_work.admitted==0&&wri_work.declined==0&&wri_work.code_reads==0&&wri_work.candidate_ids==0&&wri_work.degree_calls==0&&wri_work.pair_ranges==0,"negative route unchanged");}
#else
void clear(){}
void untouched(){}
#endif
#ifdef TRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
std::vector<Triple> cursor_rows(Graph::Cursor& c,const Graph& graph,Triple filter){
    c.reset(graph,filter,false);Triple t{};std::vector<Triple> got;
    while(c.next(t))got.push_back(t);
    need(!c.next(t)&&!c.next(t),"stable cursor EOF");
    return got;
}
std::vector<std::string> lexical(const Fixture& f,std::string_view s,std::string_view o){
    std::vector<std::string> out;for(const auto& t:f.rows)if(t[0]==s&&t[2]==o)out.push_back(t[1]);std::sort(out.begin(),out.end());return out;
}
std::vector<std::string> select_p(const Store& store,std::string_view s,std::string_view o,std::string tail={}){
    auto q=parse("SELECT ?p { "+std::string(s)+" ?p "+std::string(o)+" . } "+tail);
    std::vector<std::string> got;
    store.select(q,[&](const Store::Row& row){need(row.size()==1,"public lexical width");got.emplace_back(row[0]);});
    return got;
}
void compare_public(const Store& store,const Fixture& f,std::string_view s,std::string_view o){
    auto got=select_p(store,s,o);std::sort(got.begin(),got.end());need(got==lexical(f,s,o),"exact public lexical bag");
    need(store.ask(parse("ASK { "+std::string(s)+" ?p "+std::string(o)+" . }"))==!got.empty(),"ASK exact");
}
void check_case(const Fixture& f,const Graph& graph,const Store& store,Graph::Cursor& cursor,const char* name,
                std::string s,std::string o,bool admitted){
    const Triple filter{graph.lookup(s),0,graph.lookup(o)};
    need(filter[0]&&filter[2],"known endpoints");
    const auto expected=oracle(f,graph,filter);
    const auto w=counts(f,graph,filter);
    clear();auto got=cursor_rows(cursor,graph,filter);
    // Both-bound variable-predicate Cursor must yield ascending predicate ID;
    // fixed S/O means lexicographic Triple order is precisely this order.
    need(got==expected,"exact ordered cursor result");
#ifdef TRIPLEBIT_PRIVATE_WAH_RUN_INTERSECTION_COUNTERS
    const auto work=wri_work;
    need(work.common_predicates==w.common&&work.subject_order==w.so&&work.object_order==w.os&&work.pair_ranges==w.common,"exact independent paired degree/orientation and candidate checks");
    if(enabled&&admitted){need(work.admitted==1&&work.declined==0&&work.candidate_ids==0&&work.degree_calls==0&&work.code_reads>0&&work.code_reads<=w.candidate,"exact compressed structural admission");}
    else {need(work.admitted==0&&work.declined==1&&work.candidate_ids==w.candidate&&work.degree_calls==w.candidate+2*w.common&&work.code_reads==0&&work.alignments==0,"exact legacy fallback");}
    std::cout<<"WRI_WORK "<<name<<" "<<got.size()<<" "<<w.candidate<<" "<<w.common<<" "<<w.so<<" "<<w.os<<" "
             <<work.admitted<<" "<<work.declined<<" "<<work.candidate_ids<<" "<<work.degree_calls<<" "<<work.code_reads<<" "
             <<work.alignments<<" "<<work.skipped_groups<<" "<<work.pair_ranges<<"\n";
#endif
    // Stop early and reset SAME cursor; exact prefix, no hidden eager materialization.
    for(std::size_t n:{1U,2U,7U}){
        clear();cursor.reset(graph,filter,false);Triple t{};
        for(std::size_t i=0;i<std::min(n,expected.size());++i)need(cursor.next(t)&&t==expected[i],"exact prefix");
        if(n>expected.size())need(!cursor.next(t),"prefix EOF");
#ifdef TRIPLEBIT_PRIVATE_WAH_RUN_INTERSECTION_COUNTERS
        if(enabled&&admitted)need(wri_work.code_reads<=work.code_reads&&wri_work.pair_ranges<=work.pair_ranges,"bounded lazy prefix");
#endif
    }
    compare_public(store,f,s,o);
    const auto limited=select_p(store,s,o,"LIMIT 3");
    need(limited.size()==std::min<std::size_t>(3,expected.size()),"LIMIT size");
    for(std::size_t i=0;i<limited.size();++i)need(limited[i]==graph.term(expected[i][1]),"LIMIT exact prefix");
}

std::vector<Triple> drain(Graph::Cursor& cursor){
    std::vector<Triple> out;
    Triple row{};
    while(cursor.next(row))out.push_back(row);
    need(!cursor.next(row)&&!cursor.next(row),"stable lifetime EOF");
    return out;
}
void same_sequence(Graph::Cursor& cursor,std::vector<Triple> expected){
    need(drain(cursor)==expected,"copied/moved cursor exact remaining sequence");
}
void lifetime_cases(const Fixture& f,const Graph& graph){
    auto id=[&](std::string_view v){return graph.lookup(v);};
    const auto ds=id(term("dense-s")), obj=id(term("dense-o")), p=id(pred(7));
    const Triple both{ds,0,obj};
    const auto all=oracle(f,graph,both);
    need(all.size()>7,"lifetime fixture multiple rows");
    const std::vector<Triple> remaining(all.begin()+3,all.end());
    auto advance=[&](Graph::Cursor& c){
        c.reset(graph,both,false);
        Triple row{};
        for(std::size_t i=0;i<3;++i)need(c.next(row)&&row==all[i],"exact lifetime prefix");
    };
    Graph::Cursor a,b;
    advance(a);
    Graph::Cursor copy(a); same_sequence(copy,remaining);
    std::cout<<"WRI_LIFETIME copy_ctor "<<remaining.size()<<"\n";
    b.reset(graph,{ds,0,0},false); // active legacy -> copied WRI
    Triple row{}; need(b.next(row),"legacy prefix");
    b=a; same_sequence(b,remaining);
    std::cout<<"WRI_LIFETIME copy_assign "<<remaining.size()<<"\n";
    Graph::Cursor move(std::move(a)); same_sequence(move,remaining);
    std::cout<<"WRI_LIFETIME move_ctor "<<remaining.size()<<"\n";
    advance(a); // reset a moved-from cursor before reuse
    b.reset(graph,{0,0,obj},false);
    need(b.next(row),"legacy destination prefix");
    b=std::move(a); same_sequence(b,remaining);
    std::cout<<"WRI_LIFETIME move_assign "<<remaining.size()<<"\n";
    // The reverse assignment switches an active WRI destination back to an
    // active legacy iterator, preserving the already-traversed exact suffix.
    for(const auto& label:std::array<std::string,2>{"legacy_copy_assign","legacy_move_assign"}){
        Graph::Cursor legacy;
        auto expected=cursor_rows(legacy,graph,{ds,0,0});
        need(expected.size()>1,"legacy lifetime fixture");
        expected.erase(expected.begin());
        legacy.reset(graph,{ds,0,0},false);need(legacy.next(row),"legacy prefix");
        advance(a);
        if(label=="legacy_copy_assign")a=legacy;else a=std::move(legacy);
        same_sequence(a,expected);
        std::cout<<"WRI_LIFETIME "<<label<<" "<<expected.size()<<"\n";
    }
    const std::array<std::pair<const char*,Triple>,7> routes{{
        {"reset_subject",{ds,0,0}},{"reset_object",{0,0,obj}},
        {"reset_fixed",{ds,p,obj}},{"reset_predicate",{0,p,0}},
        {"reset_all",{0,0,0}},{"reset_missing",{id(term("seed-o")),0,obj}},
        {"reset_declined",{id(term("raw-s")),0,id(term("raw-o"))}}
    }};
    for(auto [label,filter]:routes){
        advance(a);
        clear();
        auto got=cursor_rows(a,graph,filter);std::sort(got.begin(),got.end());
        need(got==oracle(f,graph,filter),"reset route exact sorted lexical-ID bag");
        if(std::string_view(label)!="reset_declined")untouched();
        std::cout<<"WRI_LIFETIME "<<label<<" "<<got.size()<<"\n";
        // Reverse transition restores alternate member, never replays.
        advance(a);same_sequence(a,remaining);
    }
    std::istringstream fresh(f.rdf);
    auto next=Graph::build(fresh);
    advance(a);auto got=cursor_rows(a,next,{next.lookup(term("tiny-s")),0,next.lookup(term("tiny-o"))});
    need(got==oracle(f,next,{next.lookup(term("tiny-s")),0,next.lookup(term("tiny-o"))}),"lifetime distinct graph reset");
    std::cout<<"WRI_LIFETIME reset_graph "<<got.size()<<"\n";
    advance(a);same_sequence(a,remaining);
}
struct Temp {
    fs::path dir;
    Temp(){std::random_device r;for(unsigned i=0;i<32;++i){auto p=fs::temp_directory_path()/("triplebit-wri-"+std::to_string(r())+"-"+std::to_string(r()));
        if(::mkdir(p.c_str(),0700)==0){dir=std::move(p);return;}if(errno!=EEXIST)throw std::system_error(errno,std::generic_category(),"test directory");}
        throw std::runtime_error("unique test directory");}
    ~Temp(){std::error_code e;fs::remove_all(dir,e);}
};
void disk_and_wal(){
    Fixture f;const auto s=term("disk-s"),o=term("disk-o");
    for(unsigned i=0;i<32;++i)f.add(s,pred(i),o);
    std::istringstream in(f.rdf);auto eager=Store::build(in);Temp t;const auto path=t.dir/"seed.tb";eager.save(path);
    constexpr std::size_t budget=64*1024*1024;
    auto disk=Store::open_disk(path,budget);clear();compare_public(disk,f,s,o);untouched();
    std::istringstream del(s+" "+pred(0)+" "+o+" .\n"),ins(s+" "+pred(95)+" "+o+" .\n");
    const auto change=Store::update_snapshot(path,del,ins,budget);need(change.deleted==1&&change.inserted==1,"live WAL exact update");
    auto live=Store::open_disk(path,budget);
    f.rows.erase({s,pred(0),o});f.rows.insert({s,pred(95),o});
    clear();compare_public(live,f,s,o);untouched();
    auto old=select_p(disk,s,o);std::sort(old.begin(),old.end());need(old.size()==32&&std::find(old.begin(),old.end(),pred(0))!=old.end(),"old disk pin unchanged");
}
}
int main(){
    try{
        auto f=make();std::istringstream gin(f.rdf),sin(f.rdf);auto graph=Graph::build(gin);auto store=Store::build(sin);
        need(!graph.on_disk()&&graph.size()==f.rows.size(),"resident exact unique rows");
        Graph::Cursor cursor;
        check_case(f,graph,store,cursor,"dense",term("dense-s"),term("dense-o"),true);
        check_case(f,graph,store,cursor,"disjoint",term("even-s"),term("odd-o"),true);
        check_case(f,graph,store,cursor,"partial",term("partial-s"),term("partial-o"),true);
        check_case(f,graph,store,cursor,"tiny",term("tiny-s"),term("tiny-o"),true);
        check_case(f,graph,store,cursor,"sparse-gap",term("gap-s"),term("gap-o"),false);
        check_case(f,graph,store,cursor,"uncompressed",term("raw-s"),term("raw-o"),false);
        check_case(f,graph,store,cursor,"small",term("small-s"),term("small-o"),false);
        check_case(f,graph,store,cursor,"mixed",term("mixed-s"),term("small-o"),false);
        check_case(f,graph,store,cursor,"self",term("self"),term("self"),true);
        check_case(f,graph,store,cursor,"false-pairs",term("false-s"),term("false-o"),true);
        check_case(f,graph,store,cursor,"long-zero-disjoint",term("zero-s"),term("zero-o"),true);
        const auto ds=graph.lookup(term("dense-s")),dobj=graph.lookup(term("dense-o")),dp=graph.lookup(pred(7));
        for(const Triple filter:std::array<Triple,4>{Triple{ds,dp,dobj},Triple{ds,0,0},Triple{0,0,dobj},Triple{0,dp,0}}){
            clear();auto got=cursor_rows(cursor,graph,filter);std::sort(got.begin(),got.end());need(got==oracle(f,graph,filter),"fixed/onebound/scan exact");untouched();
        }
        clear();need(select_p(store,term("not-present"),term("dense-o")).empty(),"unknown lexical term");untouched();
        clear();need(cursor_rows(cursor,graph,{graph.lookup(term("seed-o")),0,dobj}).empty(),"known endpoint absent outgoing posting");untouched();
        const auto repeated=parse("SELECT ?p { ?x "+pred(8016)+" "+term("marker")+" . ?x ?p ?x . }");
        std::vector<std::string> repeats;
        store.select(repeated,[&](const Store::Row& row){need(row.size()==1,"repeated variable width");repeats.emplace_back(row[0]);});
        std::sort(repeats.begin(),repeats.end());need(repeats==lexical(f,term("self"),term("self")),"repeated variable exact bag");
        // Reset with a distinct immutable Graph must discard all prior span state.
        std::istringstream fresh(f.rdf);auto next_graph=Graph::build(fresh);
        clear();auto replaced=cursor_rows(cursor,next_graph,{next_graph.lookup(term("tiny-s")),0,next_graph.lookup(term("tiny-o"))});
        need(replaced==oracle(f,next_graph,{next_graph.lookup(term("tiny-s")),0,next_graph.lookup(term("tiny-o"))}),"cross graph reset exact");
        const auto q=parse("SELECT ?p { "+term("dense-s")+" ?p "+term("dense-o")+" . }");
        std::stop_source stopped;stopped.request_stop();bool cancelled=false;
        try{store.select_parallel(q,[](const Store::Row&){throw std::logic_error("cancel emitted");},1,stopped.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string(e.what()).find("cancel")!=std::string::npos;}
        need(cancelled,"pre-cancelled query");
        std::stop_source mid;std::size_t rows=0;cancelled=false;
        try{store.select_parallel(q,[&](const Store::Row&){++rows;mid.request_stop();},1,mid.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string(e.what()).find("cancel")!=std::string::npos;}
        need(cancelled&&rows==1,"mid-stream cancellation exact one prefix");
#ifdef TRIPLEBIT_PRIVATE_WAH_RUN_INTERSECTION_COUNTERS
        // Request cancellation from the actual eighth code/candidate visit,
        // during a long disjoint scan with no row return. Existing public
        // boundary must throw rather than report an ordinary empty result.
        for(bool ask_mode:{false,true}){
            const auto nohit=parse(std::string(ask_mode?"ASK":"SELECT ?p")+" { "+term("zero-s")+" ?p "+term("zero-o")+" . }");
            clear();std::stop_source during;std::size_t emitted=0;cancelled=false;
            {InScanHook hook(during);
                try{if(ask_mode)(void)store.ask_parallel(nohit,1,during.get_token());
                    else store.select_parallel(nohit,[&](const Store::Row&){++emitted;},1,during.get_token());}
                catch(const std::runtime_error& e){cancelled=std::string(e.what()).find("cancel")!=std::string::npos;}}
            need(cancelled&&during.stop_requested()&&emitted==0&&in_scan_steps>=8,"in-scan disjoint cancellation exact");
            need(wri_work.common_predicates==0&&wri_work.pair_ranges==0,"cancelled disjoint no pair");
            need(enabled?(wri_work.admitted==1&&wri_work.code_reads==in_scan_steps):(wri_work.declined==1&&wri_work.candidate_ids==in_scan_steps),"actual in-scan hook provenance");
            std::cout<<"WRI_CANCEL "<<(ask_mode?"ask":"select")<<" "<<in_scan_steps<<" "<<emitted<<"\n";
        }
#endif
        // Projection duplicates remain bag semantics, independent of WRI.
        const auto dup=parse("SELECT ?s { ?s ?p "+term("dense-o")+" . }");
        std::vector<std::string> got,expected;
        for(const auto& t:f.rows)if(t[2]==term("dense-o"))expected.push_back(t[0]);
        store.select(dup,[&](const Store::Row& row){got.emplace_back(row[0]);});
        std::sort(got.begin(),got.end());std::sort(expected.begin(),expected.end());need(got==expected,"projection duplicates exact");
        lifetime_cases(f,graph);
        disk_and_wal();
#ifdef TRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION_COMPACT
        constexpr const char* revision="compact";
#else
        constexpr const char* revision="original";
#endif
        std::cout<<"WRI_LAYOUT "<<revision<<" "<<sizeof(Graph::Cursor)<<" "<<alignof(Graph::Cursor)<<"\n";
        std::cout<<"WRI_EXACT mode "<<(enabled?"ON":"OFF")<<" cursor_bytes "<<sizeof(Graph::Cursor)<<"\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
