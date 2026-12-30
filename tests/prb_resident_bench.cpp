// Distinct resident-only protected matched benchmark; compiler-only workflow never executes it.
#include "triplebit.hpp"


#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <limits>
#include <numeric>
#include <optional>
#include <unistd.h>
#include <array>
#include <chrono>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using triplebit::Query;
using triplebit::Store;
using Rows = std::vector<std::vector<std::string>>;
using Triple = std::array<std::string,3>;
using Triples = std::vector<Triple>;
namespace {
bool prework_barrier() noexcept {
  constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
  unsigned char grant=0, extra=0;
  ssize_t k;
  do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
  if(k!=0)return false;
  do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
  if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
  do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
  if(k!=1||grant!='G')return false;
  do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
  return k==0;
}
void require(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
std::string term(const std::string& name){return "<urn:"+name+">";}
std::string index(const char* prefix,std::size_t i){return std::string(prefix)+std::to_string(i);}
Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
void append(Rows& rows,const Store::Row& row){auto& dst=rows.emplace_back();for(auto t:row)dst.emplace_back(t);}
Rows direct(const Store& store,const Query& q){Rows rows;store.select(q,[&](const auto& r){append(rows,r);});return rows;}
Rows sorted(Rows rows){std::sort(rows.begin(),rows.end());return rows;}
std::string hex(const std::string& s){const char* a="0123456789abcdef";std::string out;for(unsigned char c:s){out+=a[c>>4];out+=a[c&15];}return out;}
std::string encode(const Rows& rows){
    if(rows.empty())return "-";
    std::string s;for(const auto& row:rows){if(!s.empty())s+=';';bool first=true;for(const auto& value:row){if(!first)s+=',';first=false;s+=hex(value);}if(row.empty())s+='~';}return s;
}
std::string lexical_input(const Triples& data){
    std::ostringstream raw;for(const auto& t:data)raw<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";
    require(std::set<Triple>(data.begin(),data.end()).size()==data.size(),"fixture duplicate triple");
    return raw.str();
}
void exact_stats(const Store& store,const Triples& data,const std::set<std::string>& expected){
    Rows all;for(const auto& t:data)all.push_back({t[0],t[1],t[2]});
    require(store.size()==data.size() && sorted(direct(store,parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }")))==sorted(all),"complete resident lexical triples");
    std::set<std::string> predicates;for(const auto& t:data)predicates.insert(t[1]);
    for(const auto& p:predicates){
        const auto plan=store.explain(parse("SELECT ?s ?o WHERE { ?s "+p+" ?o . }"),1);
        require(plan.patterns.size()==1,"exact stats pattern");
        const auto& x=plan.patterns.front();
        std::map<std::string,std::size_t> so,os;std::size_t n=0,sp=0,op=0;
        for(const auto& t:data)if(t[1]==p){++n;sp=std::max(sp,++so[t[0]]);op=std::max(op,++os[t[2]]);}
        require(x.estimated_rows==n,"exact predicate rows");
        if(expected.contains(p)){
            require(x.subjects && x.objects && x.subjects->distinct==so.size() && x.subjects->peak==sp &&
                x.objects->distinct==os.size() && x.objects->peak==op,"exact analyzed endpoint stats");
        }else require(!x.subjects && !x.objects,"budget exclusion exact");
    }
}
Store analyzed(const Triples& data){
    std::set<std::string> predicates;for(const auto& t:data)predicates.insert(t[1]);
    std::istringstream src(lexical_input(data));const auto result=Store::build_analyzed(src,predicates.size());
    exact_stats(result,data,predicates);return result;
}
Store budgeted(const Triples& data,std::size_t cap,std::uint64_t minimum,const std::set<std::string>& expected){
    std::istringstream src(lexical_input(data));const auto result=Store::build_analyzed_budgeted(src,cap,minimum);
    exact_stats(result,data,expected);return result;
}
void triple(Triples& data,const std::string& s,const std::string& p,const std::string& o){data.push_back({term(s),term(p),term(o)});}
std::string patterns(std::size_t n,bool chain=false){
    std::string text;for(std::size_t i=0;i<n;++i)text+=(chain?"?"+index("v",i):"?s")+" "+term(index("p",i))+" ?"+index("v",i+(chain?1:0))+" . ";return text;
}
// Independent lexical relational join over source triples. No storage IDs,
// engine planner, stats, runtime operators or prepared state.
Rows oracle(const Triples& triples,const Query& q){
    using Binding=std::map<std::string,std::string>;
    std::vector<Binding> bindings(1);
    for(const auto& p:q.patterns){
        std::vector<Binding> next;
        const std::array terms{&p.subject,&p.predicate,&p.object};
        for(const auto& current:bindings)for(const auto& t:triples){
            auto b=current;bool match=true;
            for(std::size_t i=0;i<3;++i){
                if(!terms[i]->variable){if(terms[i]->text!=t[i])match=false;}
                else {auto it=b.find(terms[i]->text);if(it!=b.end()){if(it->second!=t[i])match=false;}else b.emplace(terms[i]->text,t[i]);}
            }
            if(match)next.push_back(std::move(b));
        }
        require(next.size()<=1024,"bounded oracle rows");bindings=std::move(next);
    }
    Rows rows;for(const auto& b:bindings){auto& row=rows.emplace_back();for(const auto& name:q.projection)row.push_back(b.at(name));}return rows;
}
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
Rows prepared(const Store& store,const Store::PreparedSelect& q){Rows rows;store.select_prepared(q,[&](const auto& r){append(rows,r);});return rows;}
template<class F> void reject(F&& f,const char* label){bool bad=false;try{f();}catch(const std::invalid_argument&){bad=true;}require(bad,label);}
template<class F> void stop(F&& f,const char* label){bool bad=false;try{f();}catch(const std::runtime_error& e){bad=std::string_view(e.what())=="query cancelled";}require(bad,label);}
#endif
using Clock=std::chrono::steady_clock;
enum class Work { SteadyDirect, SteadyPrepared, OneShotDirect, OneShotPrepared, SetupOnly };
Work work;
std::size_t class_count=0,control_count=0,call_count=0,samples_count=0;
constexpr std::size_t sample_count=2048;
constexpr std::uint64_t wall_cap=180000000000ULL;
std::uint64_t nanos(Clock::time_point a,Clock::time_point b){
    const auto x=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    require(x>0,"nonpositive clock result");return static_cast<std::uint64_t>(x);
}
std::string base64(const std::vector<unsigned char>& b){
    constexpr char chars[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string result;result.reserve((b.size()+2)/3*4);
    for(std::size_t i=0;i<b.size();i+=3){
        const auto x=(std::uint32_t(b[i])<<16)|(i+1<b.size()?std::uint32_t(b[i+1])<<8:0)|(i+2<b.size()?std::uint32_t(b[i+2]):0);
        result+=chars[(x>>18)&63];result+=chars[(x>>12)&63];result+=i+1<b.size()?chars[(x>>6)&63]:'=';result+=i+2<b.size()?chars[x&63]:'=';
    }
    return result;
}
void push32(std::vector<unsigned char>& b,std::uint64_t x){
    require(x>0 && x<=std::numeric_limits<std::uint32_t>::max(),"sample exceeds lossless uint32 bound");
    for(unsigned n=0;n<4;++n)b.push_back(static_cast<unsigned char>((x>>(8*n))&255));
}
bool prepared_arm(){return work==Work::SteadyPrepared||work==Work::OneShotPrepared||work==Work::SetupOnly;}
bool one_shot(){return work==Work::OneShotDirect||work==Work::OneShotPrepared;}
std::size_t repeats(const std::string& name,std::size_t n){
    // Fixed power-of-two counts predeclared without execution. No retuning
    // after short/failed results. Conservative finite caps are external.
    if(name.starts_with("skew"))return 8192;
    if(n>=32)return 8192;
    if(n>=16)return 16384;
    if(n>=8)return 32768;
    if(name.starts_with("missing")||n<=4)return 65536;
    return 32768;
}
std::uint64_t add(std::uint64_t a,std::uint64_t b){require(b<wall_cap && a<wall_cap-b,"sum wall cap");return a+b;}
void materialize(Rows& dst,const Store::Row& row){
    // Identical reserve/copy in direct/prepared arms, no hash-only witness.
    require(dst.size()<dst.capacity(),"bounded callback row count");
    append(dst,row);
}
void benchmark_row(const Store& store,const std::string& name,const Query& q,const Rows& lexical,bool control,bool exact_order){
    if(work==Work::SetupOnly&&control)return;
    const auto expected= q.form==Query::Form::Ask ? Rows{{store.ask(q)?"true":"false"}} : direct(store,q);
    require(exact_order?expected==lexical:sorted(expected)==sorted(lexical),"independent lexical oracle");
    const auto route=control?-1:static_cast<int>(store.explain(q,1).strategy);
    require(control||route==0||route==4||route==5||route==6,"natural serial resident route");
    if(!control)require(store.explain(q,1).workers<=1,"worker1");
    const auto calls=repeats(name,q.patterns.size());
    require(calls%sample_count==0 && calls>=sample_count && expected.size()<=32,"bounded schedule");
    // Exact sample ordinals: evenly spaced with an invariant half-stride offset.
    const auto stride=calls/sample_count;const auto offset=stride/2;
    Rows rows;
    // Exact result vector outer allocation pre-reserved equally before warmup.
    // Inner string allocations from copying each callback occur inside the API
    // clock in both arms. Clearing/verification are outside API but inside call wall.
    rows.reserve(expected.size()+1);
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    std::optional<Store::PreparedSelect> retained;
    if(work==Work::SteadyPrepared&&!control)retained.emplace(store.prepare_resident_select(q));
#else
    require(!prepared_arm(),"feature OFF cannot execute explicit prepared modes");
#endif
    const auto exec_direct=[&] {
        if(q.form==Query::Form::Ask)rows.push_back({store.ask(q)?"true":"false"});
        else store.select(q,[&](const auto& row){materialize(rows,row);});
    };
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    const auto exec_prepared=[&](const Store::PreparedSelect& plan){
        store.select_prepared(plan,[&](const auto& row){materialize(rows,row);});
    };
#endif
    auto operation=[&]()->std::uint64_t {
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
        if(!control&&work==Work::SetupOnly){
            const auto start=Clock::now();
            auto plan=store.prepare_resident_select(q);
            const auto end=Clock::now();
            exec_prepared(plan); // correctness outside setup API clock, inside call and class wall
            return nanos(start,end);
        }
#endif
        const auto start=Clock::now();
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
        if(!control&&work==Work::SteadyPrepared)exec_prepared(*retained);
        else if(!control&&work==Work::OneShotPrepared){
            // The preparation, select, and per-call plan release are all
            // inside the one-shot API clock; no hidden cached plan.
            auto plan=store.prepare_resident_select(q);exec_prepared(plan);
        }else
#endif
        exec_direct();
        return nanos(start,Clock::now());
    };
    for(unsigned i=0;i<32;++i){rows.clear();operation();require(rows==expected,"warmup ordered exact output");}
    std::vector<unsigned char> samples;samples.reserve(sample_count*8);
    std::uint64_t api_total=0,wall_total=0;
    const auto class_start=Clock::now();
    for(std::size_t i=0;i<calls;++i){
        const auto wall_start=Clock::now();
        rows.clear();const auto api=operation();
        require(rows==expected,"every timed call exact ordered output");
        const auto wall=nanos(wall_start,Clock::now());
        require(wall>=api,"call wall includes API");
        api_total=add(api_total,api);wall_total=add(wall_total,wall);
        if(i%stride==offset){push32(samples,api);push32(samples,wall);}
    }
    const auto class_wall=nanos(class_start,Clock::now());
    require(class_wall>=wall_total && samples.size()==sample_count*8,"direct measured class and exact sample count");
    ++class_count;control_count+=control;call_count+=calls;samples_count+=sample_count;
    const auto kind=control?"ordinary-control":work==Work::SetupOnly?"explicit-setup":prepared_arm()?"explicit-prepared":"ordinary";
    std::cout<<"CLASS "<<name<<' '<<route<<' '<<kind<<' '<<calls<<' '<<expected.size()<<' '<<api_total<<' '<<wall_total<<' '<<class_wall<<' '<<stride<<' '<<offset<<' '<<sample_count<<' '<<base64(samples)<<' '<<encode(expected)<<'\n';
}
void benchmark_case(const Store& store,const Triples& data,const std::string& name,const Query& q){
    benchmark_row(store,name,q,oracle(data,q),false,false);
}
void benchmark_control(const Store& store,const std::string& name,const Query& q,const Rows& expected,bool exact=false){
    benchmark_row(store,name,q,expected,true,exact);
}
void graph_shapes(){
    for(std::size_t n:{2u,4u,8u,16u,32u}){
        Triples data;for(std::size_t i=0;i<n;++i)triple(data,"s",index("p",i),index("o",i));
        const auto store=analyzed(data);
        auto q=parse("SELECT ?s WHERE { "+patterns(n)+" }");
        benchmark_case(store,data,index("star",n),q);
        auto many=q;
        many.projection.assign(n==32?96:n,"s");
        benchmark_case(store,data,index("projection",n),many);
        if(n==2)benchmark_case(store,data,"star_select_all",parse("SELECT * WHERE { "+patterns(n)+" }"));
        auto missing=q;missing.patterns.back().predicate.text=term("missing");
        benchmark_case(store,data,index("missing",n),missing);
        Triples disjoint=data;disjoint.back()[0]=term("other");
        const auto d=analyzed(disjoint);
        benchmark_case(d,disjoint,index("disjoint",n),q);
    }
    for(std::size_t n:{2u,8u,16u}){
        Triples data;for(std::size_t i=0;i<n;++i)triple(data,index("node",i),index("p",i),index("node",i+1));
        const auto store=analyzed(data);
        benchmark_case(store,data,index("chain",n),parse("SELECT ?v0 ?v"+std::to_string(n)+" WHERE { "+patterns(n,true)+" }"));
    }
    Triples data;triple(data,"s0","p0","a");triple(data,"s0","p0","b");triple(data,"s0","p1","c");triple(data,"s1","p0","b");triple(data,"s1","p1","d");
    const auto balanced=analyzed(data);
    auto two=parse("SELECT ?s WHERE { "+patterns(2)+" }");benchmark_case(balanced,data,"balanced_duplicate",two);
    auto terms=parse("SELECT ?s ?v0 ?v1 WHERE { "+patterns(2)+" }");benchmark_case(balanced,data,"balanced_terms",terms);
    Triples skew;triple(skew,"s","p1","only");for(std::size_t i=0;i<32;++i)triple(skew,"s","p0",index("o",i));
    const auto sk=analyzed(skew);benchmark_case(sk,skew,"skew_duplicate",two);benchmark_case(sk,skew,"skew_terms",terms);
    // Known exact controls, independent of runtime strategy.
    benchmark_control(balanced,"single",parse("SELECT ?s WHERE { ?s <urn:p0> ?v . }"),{{term("s0")},{term("s0")},{term("s1")}});
    benchmark_control(balanced,"distinct",parse("SELECT DISTINCT ?s WHERE { "+patterns(2)+" }"),{{term("s0")},{term("s1")}});
    benchmark_control(balanced,"ordered",parse("SELECT ?s WHERE { "+patterns(2)+" } ORDER BY ?s"),{{term("s0")},{term("s0")},{term("s1")}},true);
    benchmark_control(balanced,"window",parse("SELECT ?s WHERE { "+patterns(2)+" } ORDER BY ?s LIMIT 1 OFFSET 2"),{{term("s1")}},true);
    benchmark_control(balanced,"optional",parse("SELECT ?s WHERE { ?s <urn:p0> ?a . OPTIONAL { ?s <urn:p1> ?b . } }"),{{term("s0")},{term("s0")},{term("s1")}});
    for(const auto& x:std::vector<std::pair<std::string,std::string>>{
        {"variable_predicate","SELECT ?s WHERE { ?s ?p ?a . ?s <urn:p1> ?b . }"},
        {"repeated_predicate","SELECT ?s WHERE { ?s <urn:p0> ?a . ?s <urn:p0> ?b . }"},
        {"constant_endpoint","SELECT ?s WHERE { ?s <urn:p0> <urn:a> . ?s <urn:p1> ?b . }"},
        {"same_endpoint","SELECT ?s WHERE { ?s <urn:p0> ?s . ?s <urn:p1> ?b . }"}}){
        auto q=parse(x.second);benchmark_control(balanced,x.first,q,oracle(data,q));
    }
    const auto ask=parse("ASK WHERE { "+patterns(2)+" }");
    benchmark_control(balanced,"ask",ask,{{"true"}});
    std::ostringstream raw;for(const auto& t:data)raw<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";
    std::istringstream src(raw.str());const auto unanalyzed=Store::build(src);
    benchmark_control(unanalyzed,"unanalyzed",two,oracle(data,two));
    exact_stats(unanalyzed,data,{});
    require(!unanalyzed.explain(two).estimated_join,"ordinary no statistics fallback");
    const auto partial=budgeted(data,1,1,{term("p0")});
    const auto partial_plan=partial.explain(two,1);
    require(!partial_plan.estimated_join && partial_plan.strategy==triplebit::QueryPlan::Strategy::MergeJoin,"partial natural fallback");
    // Eligible adverse control: use the explicit API in prepared modes, not hidden natural fallback.
    benchmark_case(partial,data,"budget_partial_prepared",two);
    const auto empty=budgeted(data,2,4,{});
    const auto empty_plan=empty.explain(two,1);
    require(!empty_plan.estimated_join && empty_plan.strategy==triplebit::QueryPlan::Strategy::MergeJoin,"empty natural fallback");
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    reject([&]{empty.prepare_resident_select(two);},"empty budget unsupported");
    reject([&]{unanalyzed.prepare_resident_select(two);},"unanalyzed unsupported");
#endif
    benchmark_control(empty,"budget_empty_reject",two,oracle(data,two));
    // Full budget exact correctness-only preflight, no extra timed class.
    const auto full=budgeted(data,2,1,{term("p0"),term("p1")});
    const auto full_plan=full.explain(two,1),old=balanced.explain(two,1);
    require(full_plan.estimated_join && old.estimated_join && full_plan.strategy==old.strategy &&
        full_plan.estimated_join->first==old.estimated_join->first && full_plan.estimated_join->second==old.estimated_join->second &&
        full_plan.estimated_join->rows==old.estimated_join->rows && direct(full,two)==direct(balanced,two),"budget full exact natural equivalence");
#ifdef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
    require(prepared(full,full.prepare_resident_select(two))==direct(balanced,two),"full budget explicit correctness");
#endif
}
}
int main(int argc,char** argv){
    if(!prework_barrier())return 125; // first-main, before argument parsing, fixture, allocation or clock
    try {
        require(argc==2,"exact work mode arg");
        const std::string_view mode(argv[1]);
        if(mode=="steady-direct")work=Work::SteadyDirect;
        else if(mode=="steady-prepared")work=Work::SteadyPrepared;
        else if(mode=="one-shot-direct")work=Work::OneShotDirect;
        else if(mode=="one-shot-prepared")work=Work::OneShotPrepared;
        else if(mode=="setup-only")work=Work::SetupOnly;
        else throw std::invalid_argument("unknown work mode");
#ifndef TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP
        require(!prepared_arm(),"feature OFF cannot execute explicit prepared modes");
        constexpr int feature=0;
#else
        constexpr int feature=1;
#endif
        const auto start=Clock::now();
        std::cout<<"PRB RESIDENT MATCHED V1 "<<mode<<' '<<feature<<'\n';
        graph_shapes();
        const auto total=nanos(start,Clock::now());
        require(class_count==(work==Work::SetupOnly?29:41) && control_count==(work==Work::SetupOnly?0:12) && samples_count==class_count*sample_count && total<wall_cap,"complete bounded receipt");
        std::cout<<"DONE "<<class_count<<' '<<control_count<<' '<<call_count<<' '<<samples_count<<' '<<total<<'\n';
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
