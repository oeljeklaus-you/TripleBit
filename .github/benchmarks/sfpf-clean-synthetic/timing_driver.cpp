// Fixed original-clean SFPF timing. No scoped observer or profile inside measured loops.
#include "triplebit.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <exception>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#if defined(TRIPLEBIT_PRIVATE_SCAN_FILTER_PROJECT_FUSION) && TRIPLEBIT_PRIVATE_SCAN_FILTER_PROJECT_FUSION == 1
constexpr unsigned mode=1;
#elif !defined(TRIPLEBIT_PRIVATE_SCAN_FILTER_PROJECT_FUSION)
constexpr unsigned mode=0;
#else
#error fixed exact matched clean roles
#endif
namespace {
using Clock=std::chrono::steady_clock;
using U=std::uint64_t;
using triplebit::Store;
using triplebit::Query;
using Triple=std::array<std::string,3>;
using Row=std::vector<std::string>;
using Rows=std::vector<Row>;
using Pattern=std::array<std::string,3>;
constexpr unsigned samples=384,warmups=32;
#include "fixtures.hpp"
void need(bool ok,const char* why){if(!ok)throw std::logic_error(why);}
std::string iri(std::string_view s){return "<urn:sfp:"+std::string(s)+">";}
std::string e(unsigned i){std::ostringstream x;x<<'e'<<std::setw(5)<<std::setfill('0')<<i;return iri(x.str());}
const auto p=iri("p"),q=iri("q"),anchor=iri("anchor");
struct Fixture {
    std::vector<Triple> raw,unique;
    std::map<std::string,unsigned> ids;
    explicit Fixture(std::vector<Triple> rows):raw(std::move(rows)){
        std::set<Triple> seen;
        for(const auto& t:raw){
            for(const auto& x:t)if(!ids.contains(x))ids.emplace(x,static_cast<unsigned>(ids.size()+1));
            if(seen.insert(t).second)unique.push_back(t);
        }
    }
    Store store()const{
        std::ostringstream data;for(const auto& t:raw)data<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";
        std::istringstream in(data.str());auto s=Store::build(in);
        need(s.size()==unique.size(),"exact graph cardinality");return s;
    }
};
Fixture make(bool sparse){
    std::vector<Triple> rows;
    for(unsigned i=1;i<=(sparse?16384u:1024u);++i)rows.push_back({e(i),anchor,e(i)});
    if(sparse){
        for(unsigned i=0;i<4096;++i)rows.push_back({e(2*i+1),p,e(8192+i)});
        for(unsigned i=0;i<2048;++i)rows.push_back({e(4*i+1),p,e(4*i+1)});
    }else for(unsigned i=1;i<=256;++i)for(unsigned j=1;j<=32;++j)rows.push_back({e(i),p,e(j)});
    rows.insert(rows.end(),{{p,p,e(1)},{e(1),p,p},{p,p,p},{e(2),q,q},{q,p,q}});
    rows.push_back(rows.front());return Fixture(std::move(rows));
}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
bool variable(const std::string& x){return !x.empty()&&x.front()=='?';}
Rows oracle(const Fixture& f,const Pattern& a,const std::vector<std::string>& projection,U offset=0,std::optional<U> limit={}){
    std::vector<Triple> matches;
    for(const auto& t:f.unique){
        bool ok=true;
        for(unsigned i=0;i<3;++i){
            if(!variable(a[i])&&a[i]!=t[i])ok=false;
            for(unsigned j=0;j<i;++j)if(variable(a[i])&&a[i]==a[j]&&t[i]!=t[j])ok=false;
        }
        if(ok)matches.push_back(t);
    }
    const bool reversed=variable(a[0])&&!variable(a[2]);
    const auto key=[&](const Triple& t){return std::array{f.ids.at(t[1]),f.ids.at(t[reversed?2:0]),f.ids.at(t[reversed?0:2])};};
    std::sort(matches.begin(),matches.end(),[&](const auto& x,const auto& y){return key(x)<key(y);});
    Rows result;
    for(const auto& t:matches){
        if(offset){--offset;continue;}if(limit&&*limit==0)break;
        Row row;for(const auto& x:projection){
            const auto v=std::find(a.begin(),a.end(),"?"+x);
            need(v!=a.end(),"oracle bound projection");row.push_back(t[static_cast<std::size_t>(v-a.begin())]);
        }
        result.push_back(std::move(row));if(limit)--*limit;
    }
    return result;
}
Rows expected_rows(const Fixture& f,const Spec& s){
    auto rows=oracle(f,s.pattern,s.projection,s.offset,s.limit);const std::string_view kind=s.kind;
    if(kind=="distinct"){
        std::set<Row> seen;std::erase_if(rows,[&](const auto& r){return !seen.insert(r).second;});
    }else if(kind=="order")std::sort(rows.begin(),rows.end(),std::greater<>{});
    else if(kind=="filter")std::erase_if(rows,[](const auto& r){return r[0]!=e(1);});
    else if(kind=="join")std::erase_if(rows,[&](const auto& r){
        return std::find(f.unique.begin(),f.unique.end(),Triple{r[0],anchor,r[0]})==f.unique.end();
    });
    else need(kind=="basic","exact case kind");
    if(s.bag)std::sort(rows.begin(),rows.end());
    return rows;
}
U fingerprint(const Rows& rows){
    U h=14695981039346656037ULL;
    const auto byte=[&](unsigned char v){h^=v;h*=1099511628211ULL;};
    const auto word=[&](std::size_t n){need(n<=UINT32_MAX,"bounded lexical field");for(unsigned j=0;j<4;++j)byte(static_cast<unsigned char>(n>>(8*j)));};
    for(const auto& row:rows){word(row.size());for(const auto& x:row){word(x.size());for(unsigned char c:x)byte(c);}}
    return h;
}
template<class R>U folded(const R& row){
    U v=row.size()+1;
    for(std::string_view t:row){
        need(t.size()>=3,"bounded sink lexical field");
        v=v*131+t.size();v=v*131+static_cast<unsigned char>(t[t.size()-2]);v=v*131+static_cast<unsigned char>(t[t.size()-3]);
    }
    return v;
}
U folded_rows(const Rows& rows){U total=0;for(const auto& row:rows)total+=folded(row);return total;}
bool row_equal(const Store::Row& row,const Row& wanted){
    return row.size()==wanted.size()&&std::equal(row.begin(),row.end(),wanted.begin());
}
Query query(const Spec& s){
    auto result=parse(s.query);result.projection=s.projection;
    need(result.form==Query::Form::Select&&result.projection.size()==s.width,"exact public SELECT shape");
    if(s.target)need(result.patterns.size()==1&&!result.group&&!result.distinct&&!result.has_dataset_clause()&&
        result.order.empty()&&result.aggregates.empty()&&s.workers==1&&s.width>=1&&s.width<=3,"exact source-derived fusion eligible query");
    return result;
}
U exact_select(const Store& store,const Query& query,const Rows& want,unsigned workers,bool bag){
    std::size_t count=0;Rows observable;observable.reserve(want.size());
    store.select_parallel(query,[&](const Store::Row& row){
        need(count<want.size(),"exact complete callback count");
        if(!bag)need(row_equal(row,want[count]),"exact lexical sequence");
        Row copy;copy.reserve(row.size());for(auto x:row)copy.emplace_back(x);
        observable.push_back(std::move(copy));++count;
    },workers);
    if(bag)std::sort(observable.begin(),observable.end());
    need(observable==want,"exact full lexical sequence or multiplicity bag");
    return fingerprint(observable);
}
unsigned strategy(const triplebit::QueryPlan& plan,const Spec& s){
    const auto r=static_cast<unsigned>(plan.strategy);
    need(r==s.plan_a||r==s.plan_b,"frozen known strategy");
    if(s.workers==1)need(plan.workers==1,"exact serial planned worker");
    else need((r==2&&plan.workers==1)||(r==3&&plan.workers==2),"known worker2 planned route");
    return r;
}
void u32(std::vector<unsigned char>& b,U n){need(n<=UINT32_MAX,"u32");for(unsigned i=0;i<4;++i)b.push_back(static_cast<unsigned char>(n>>(8*i)));}
void u64(std::vector<unsigned char>& b,U n){for(unsigned i=0;i<8;++i)b.push_back(static_cast<unsigned char>(n>>(8*i)));}
U ns(Clock::time_point a,Clock::time_point b){const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(n>=0,"clock");return static_cast<U>(n);}
struct Deliberate final:std::exception{const char* what()const noexcept override{return "SFPF clean deliberate";}};
unsigned untimed_controls(){
    unsigned passed=0;
    {
    auto sparse_f=make(true);auto sparse=sparse_f.store();
    auto point=parse("SELECT ?s ?p WHERE { ?s ?p "+e(8192)+" . }");
    exact_select(sparse,point,oracle(sparse_f,{"?s","?p",e(8192)},{"s","p"}),1,false);++passed;
    auto missing=parse("SELECT ?s ?o WHERE { ?s <urn:sfp:missing> ?o . }");
    exact_select(sparse,missing,{},1,false);++passed;
    auto zero=parse("SELECT ?s ?o WHERE { ?s "+p+" ?o . } LIMIT 0");exact_select(sparse,zero,{},1,false);++passed;
    auto ask=parse("ASK WHERE { ?s "+p+" ?o . }");need(sparse.ask(ask),"clean true ASK");++passed;
    }
    auto dense_f=make(false);auto dense=dense_f.store();
    const auto query0=query(cases[0]);const auto want=expected_rows(dense_f,cases[0]);
    std::stop_source stop;std::size_t count=0;
    try{
        dense.select_parallel(query0,[&](const Store::Row& row){
            need(count<65&&row_equal(row,want[count]),"exact stopped lexical prefix");
            if(++count==65)stop.request_stop();
        },1,stop.get_token());
        need(false,"expected cancellation");
    }catch(const std::runtime_error& x){need(std::string_view(x.what())=="query cancelled"&&count==65,"exact clean cancellation");}
    ++passed;count=0;
    try{
        dense.select(query0,[&](const Store::Row& row){
            need(count<65&&row_equal(row,want[count]),"exact thrown lexical prefix");
            if(++count==65)throw Deliberate{};
        });need(false,"expected callback throw");
    }catch(const Deliberate& x){need(std::string_view(x.what())=="SFPF clean deliberate"&&count==65,"exact clean callback throw");}
    ++passed;
    exact_select(dense,query0,want,1,false);++passed;
    count=0;
    dense.select(query0,[&](const Store::Row& row){
        need(count<want.size()&&row_equal(row,want[count]),"exact reentrant outer");
        if(++count==1)exact_select(dense,query0,want,1,false);
    });
    need(count==want.size(),"exact reentrant outer finish");++passed;
    return passed;
}
void one(unsigned ordinal,const Spec& s,std::vector<unsigned char>& out){
    // Destroy the generator/oracle lookup maps after preparing the fixture, so
    // no extra graph is resident in the measured class. The same lexical
    // expected result remains for pre/post clean validation in both roles.
    auto prepared=[&]{
        auto f=make(s.sparse);auto store=f.store();auto rows=expected_rows(f,s);
        return std::pair{std::move(store),std::move(rows)};
    }();
    auto& store=prepared.first;const auto& want=prepared.second;
    const auto qr=query(s);
    need(store.size()==s.graph&&want.size()==s.rows&&fingerprint(want)==s.fnv&&folded_rows(want)==s.fold,"immutable independent fixture/oracle pins");
    const auto plan=store.explain(qr,s.workers);
    const auto r=strategy(plan,s);
    const auto before=exact_select(store,qr,want,s.workers,s.bag);
    U count=0,fold=0;
    const auto emit=[&](const Store::Row& row){
        need(row.size()==s.width&&count<s.rows,"bounded timing sink callback");
        ++count;fold+=folded(row);
    };
    const auto call=[&]{store.select_parallel(qr,emit,s.workers);};
    const auto reset=[&]{count=0;fold=0;};
    const auto verify=[&]{need(count==s.rows&&fold==s.fold,"exact timed sink count and lightweight lexical fold");};
    for(unsigned i=0;i<warmups;++i){reset();call();verify();}
    std::array<U,samples> latency{};U total=0,observed_callbacks=0,observed_fold=0;
    const auto wall_begin=Clock::now();
    for(unsigned sample=0;sample<samples;++sample)
        for(unsigned inner=0;inner<s.inner;++inner){
            reset();const auto a=Clock::now();call();const auto b=Clock::now();
            const U dt=ns(a,b);need(dt>0&&dt<=UINT32_MAX&&total<=175000000000ULL-dt,"bounded actual API time");
            total+=dt;if(inner==sample%s.inner)latency[sample]=dt;
            verify();observed_callbacks+=count;observed_fold+=fold;
        }
    const U wall=ns(wall_begin,Clock::now());
    need(wall>=total&&wall<=175000000000ULL,"bounded actual class wall");
    const auto after=exact_select(store,qr,want,s.workers,s.bag);
    const auto after_plan=store.explain(qr,s.workers);
    need(strategy(after_plan,s)==r&&after_plan.workers==plan.workers&&after_plan.operators==plan.operators&&store.size()==s.graph,"exact clean plan and immutable graph");
    const U calls=U{samples}*s.inner;
    need(before==s.fnv&&after==s.fnv&&observed_callbacks==calls*s.rows&&observed_fold==calls*s.fold,"exact measured denominator and clean semantics");
    for(U n:{U{ordinal},U{s.graph},U{s.rows},U{s.width},U{s.inner},calls,U{warmups},U{s.target},U{s.workers},U{r},U{plan.workers},U{s.bag}})u32(out,n);
    for(U n:{total,wall,before,after,s.fold,observed_fold,observed_callbacks})u64(out,n);
    for(auto d:latency)u32(out,d);
}
}
int main(int argc,char**){
    try{
        need(argc==1&&cases.size()==17,"zero args fixed roster");
        const auto controls=untimed_controls();need(controls==8,"exact clean untimed control closure");
        std::vector<unsigned char> out;out.reserve(32768);
        for(char c:std::string_view("SFPFP001"))out.push_back(c);
        u32(out,mode);u32(out,cases.size());u32(out,samples);u32(out,warmups);u32(out,controls);
        std::array<U,1024> clock{};for(auto& n:clock){const auto a=Clock::now();const auto b=Clock::now();n=ns(a,b);}
        std::sort(clock.begin(),clock.end());u32(out,clock.front());u32(out,clock[511]);u32(out,clock[1013]);
        U measured=0,callbacks=0;for(const auto& s:cases){measured+=U{samples}*s.inner;callbacks+=U{samples}*s.inner*s.rows;}
        need(measured==226560&&callbacks==134480640,"exact fixed denominator");
        u64(out,measured);u64(out,callbacks);u64(out,U{warmups}*cases.size());
        for(unsigned i=0;i<cases.size();++i)one(i,cases[i],out);
        for(char c:std::string_view("SFPF_TIMING_CLOSED"))out.push_back(c);
        need(out.size()==27962&&out.size()<=32768,"bounded exact raw packet");
        std::cout.write(reinterpret_cast<const char*>(out.data()),static_cast<std::streamsize>(out.size()));
        need(std::cout.good(),"exact raw packet output");return 0;
    }catch(const std::exception& e){std::cerr<<"SFPF clean timing failure: "<<e.what()<<'\n';return 2;}
}
