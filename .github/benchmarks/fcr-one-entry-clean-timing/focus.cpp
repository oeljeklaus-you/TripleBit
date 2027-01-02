// Clean fixed public FCR qualification/timing helper, no diagnostic hooks.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <filesystem>
#include <chrono>
#include <functional>
#include <limits>
#include <iostream>
#include <system_error>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
namespace {
using triplebit::Store;
namespace fd { using Word=std::uint16_t; constexpr Word na=65535; }
using Row=std::array<fd::Word,4>;

#if defined(TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE) && TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE == 1
constexpr std::uint64_t mode=1;
#elif !defined(TRIPLEBIT_EXPERIMENTAL_FCR_CYCLE_CERTIFICATE)
constexpr std::uint64_t mode=0;
#else
#error unexpected FCR mode
#endif
using Pair=std::array<std::string,2>;
void need(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::string iri(std::string s){return "<urn:fcr:"+s+">";}
std::string a(unsigned i){return iri("a:"+std::to_string(i));}
std::string b(unsigned i){return iri("b:"+std::to_string(i));}
std::string c(unsigned i){return iri("c:"+std::to_string(i));}
std::string z(unsigned i,unsigned j){return iri("z:"+std::to_string(i)+":"+std::to_string(j));}
enum Kind:fd::Word{Missing=1,Positive=2,Alternating=3,Mixed=4,DatasetSuppressed=5,FilterFalse=6,InnerMixed=7};
struct Fixture {
    std::vector<std::string> terms{""};
    std::map<std::string,fd::Word,std::less<>> ids;
    std::array<fd::Word,4> pred{};
    std::ostringstream input;
    std::vector<Row> expected;
    unsigned rows=0;
    fd::Word intern(const std::string& name){
        if(const auto it=ids.find(name);it!=ids.end())return it->second;
        need(terms.size()<=fd::na,"term id overflow");
        const auto id=static_cast<fd::Word>(terms.size());
        terms.push_back(name);ids.emplace(name,id);return id;
    }
    fd::Word lookup(std::string_view name)const{
        const auto it=ids.find(name);need(it!=ids.end(),"lexical term outside fixture");return it->second;
    }
    void add(const Pair& pair,unsigned i){
        constexpr std::array<const char*,4> pn{"p","q","r","l"};
        const auto p=iri(pn[i]);intern(pair[0]);pred[i]=intern(p);intern(pair[1]);
        input<<pair[0]<<' '<<p<<' '<<pair[1]<<" .\n";++rows;
    }
    Fixture(unsigned f,Kind kind){
        const Kind graph_kind=kind==DatasetSuppressed?Missing:kind==FilterFalse?Positive:kind;
        std::array<std::vector<Pair>,4> patterns;
        patterns[0]={{a(1),b(1)},{a(2),b(2)}};
        patterns[1]={{a(1),c(1)},{a(2),c(2)}};
        if(graph_kind==Positive)patterns[2]={{b(1),c(1)},{b(2),c(2)}};
        else if(graph_kind==Mixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(2),c(2)}};
        else if(graph_kind==InnerMixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(1),c(1)}};
        else patterns[2]={{b(1),c(2)},{b(2),c(1)}};
        if(graph_kind==Alternating){
            patterns[1].push_back({a(1),c(3)});patterns[1].push_back({a(2),c(4)});
            patterns[2].push_back({b(1),c(4)});patterns[2].push_back({b(2),c(3)});
        }
        for(unsigned i=1;i<=2;++i)for(unsigned j=0;j<f;++j)patterns[3].push_back({a(i),z(i,j)});
        for(unsigned i=0;i<3;++i)while(patterns[i].size()<2*f+2+i){
            const auto n=std::to_string(patterns[i].size()),p=std::to_string(i);
            patterns[i].push_back({iri("decoy:s:"+p+":"+n),iri("decoy:o:"+p+":"+n)});
        }
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        need(rows==8*f+9&&terms.size()<=fd::na,"fixture row/term count");
        if(kind==Positive||kind==Mixed||kind==InnerMixed){
            for(unsigned i=kind==Mixed?2:1;i<=(kind==InnerMixed?1:2);++i)for(unsigned j=0;j<f;++j)
                expected.push_back({lookup(a(i)),lookup(b(i)),lookup(c(i)),lookup(z(i,j))});
        }
    }
    explicit Fixture(const std::array<std::vector<Pair>,4>& patterns,const std::vector<std::array<std::string,4>>& output){
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        for(const auto& row:output)expected.push_back({lookup(row[0]),lookup(row[1]),lookup(row[2]),lookup(row[3])});
    }
};

triplebit::Query query(std::string text){
    std::istringstream in(text);return triplebit::parse_query(in);
}
std::string plain(std::string projection="?a ?b ?c ?z",std::string r="r",std::string suffix=""){
    return "SELECT "+projection+" WHERE { ?a <urn:fcr:p> ?b . ?a <urn:fcr:q> ?c . ?b <urn:fcr:"+r+"> ?c . ?a <urn:fcr:l> ?z . } "+suffix;
}
Store make_store(const Fixture& fixture){
    std::istringstream in(fixture.input.str());
    auto store=Store::build(in);need(store.size()==fixture.rows,"actual fixture graph rows");
    return store;
}
using Emit=std::function<void(const Store::Row&)>;
using U=std::uint64_t;
using Clock=std::chrono::steady_clock;
static_assert(Clock::is_steady);
using WireRow=std::array<fd::Word,5>;
constexpr U samples=256,ticks=1024,qual_packet=11174,timing_packet=42246;
std::array<U,9> scratch_fields{};
U scratch_absent=0,total_cases=0,total_ops=0,total_callbacks=0,total_codes=0;
void put(std::vector<unsigned char>& out,U n,unsigned bytes=8){
    need(bytes==8||(bytes==4&&n<=UINT32_MAX)||(bytes==2&&n<=UINT16_MAX),"exact integer width");
    for(unsigned i=0;i<bytes;++i)out.push_back(static_cast<unsigned char>(n>>(i*8)));
}
void plus(U& x,U y){need(y<=std::numeric_limits<U>::max()-x,"checked sum");x+=y;}
U ns(Clock::time_point a,Clock::time_point b){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(n>=0,"steady clock");return static_cast<U>(n);
}
struct Exact {
    const Fixture& fixture;std::vector<WireRow>* trace;std::size_t called=0;fd::Word phase=0;
    void operator()(const Store::Row& row){
        need(called<fixture.expected.size()&&row.size()==4,"exact row count/width");
        for(std::size_t i=0;i<4;++i)need(row[i]==fixture.terms[fixture.expected[called][i]],"exact lexical row");
        if(trace){
            WireRow r{phase,0,0,0,0};
            for(std::size_t i=0;i<4;++i)r[i+1]=fixture.lookup(row[i]);
            trace->push_back(r);
        }
        ++called;
    }
};
struct Deliberate final:std::exception {const char* what()const noexcept override{return "FCR deliberate callback";}};
template<class O> void measure(std::vector<unsigned char>& raw,bool qualify,U graph,U expected,U inner,O&& operation){
    const U id=total_cases++;std::vector<WireRow> pre,post;pre.reserve(expected);post.reserve(expected);
    need(operation(&pre)==expected&&pre.size()==expected,"exact pre");
    U ops=0,callbacks=0,api=0,wall=0;std::array<U,samples> latency{};
    if(qualify){
        callbacks=operation(static_cast<std::vector<WireRow>*>(nullptr));need(callbacks==expected,"exact qualification core");ops=1;
    }else{
        auto start=Clock::now();
        for(U i=0;i<samples;++i)for(U j=0;j<inner;++j){
            auto a=Clock::now();U count=operation(static_cast<std::vector<WireRow>*>(nullptr));auto b=Clock::now();U t=ns(a,b);
            need(count==expected&&t<=UINT32_MAX,"exact operation and sample width");plus(api,t);plus(ops,1);plus(callbacks,count);
            if(j==(i*131+id)%inner)latency[i]=t;
        }
        wall=ns(start,Clock::now());need(wall>=api&&ops==samples*inner&&callbacks==ops*expected,"exact timed totals");
    }
    need(operation(&post)==expected&&post==pre,"exact post lexical sequence");
    for(U v:std::array<U,5>{id,graph,ops,callbacks,pre.size()})put(raw,v);
    if(!qualify){put(raw,api);put(raw,wall);for(U t:latency)put(raw,t,4);}
    for(const auto& row:pre)for(auto v:row)put(raw,v,2);
    plus(total_ops,ops);plus(total_callbacks,callbacks);plus(total_codes,pre.size());
}
void base(std::vector<unsigned char>& raw,bool qualify,unsigned f,Kind kind){
    Fixture fixture(f,kind);auto store=make_store(fixture);
    auto q=query(kind==FilterFalse?plain().substr(0,plain().size()-2)+" FILTER(false) }":plain());
    const U inner=f==16?256:f==64?128:32;
    if(kind==DatasetSuppressed){
        triplebit::Dataset dataset(std::move(store));
        measure(raw,qualify,fixture.rows,0,inner,[&](auto* trace){Exact emit{fixture,trace};dataset.select(q,[&](const Store::Row& row){emit(row);},1);need(emit.called==0,"dataset exact count");return emit.called;});
    }else{
        measure(raw,qualify,fixture.rows,fixture.expected.size(),inner,[&](auto* trace){Exact emit{fixture,trace};store.select(q,[&](const Store::Row& row){emit(row);});need(emit.called==fixture.expected.size(),"baseline exact count");return emit.called;});
    }
}
struct Scratch {
    std::filesystem::path dir="fcr-analyzed";
    Scratch(){need(std::filesystem::create_directory(dir),"fresh analyzed scratch");}
    std::filesystem::path file()const{return dir/"graph.tb";}
    void check(unsigned phase)const{
        std::uintmax_t bytes=0;std::size_t files=0,dirs=0,entries=0;
        for(const auto& e:std::filesystem::recursive_directory_iterator(dir)){
            need(++entries<=32,"bounded scratch entries");
            const auto type=e.symlink_status().type();
            if(type==std::filesystem::file_type::directory)++dirs;
            else{
                need(type==std::filesystem::file_type::regular,"only regular scratch files");++files;
                const auto size=e.file_size();need(size<=65536-bytes,"bounded scratch aggregate");bytes+=size;
            }
        }
        need(files>0&&bytes>0&&phase<3,"public snapshot scratch present");
        scratch_fields[3*phase]=files;scratch_fields[3*phase+1]=dirs;scratch_fields[3*phase+2]=bytes;
    }
    void finish(){need(std::filesystem::remove_all(dir)>0&&!std::filesystem::exists(dir),"analyzed scratch absent");scratch_absent=1;}
};
void run(std::vector<unsigned char>& raw,bool qualify){
    for(unsigned f:{16U,64U,256U})for(Kind kind:{Missing,Positive,Alternating,Mixed})base(raw,qualify,f,kind);
    base(raw,qualify,16,DatasetSuppressed);base(raw,qualify,16,FilterFalse);
    for(unsigned id=1;id<=5;++id){
        Fixture fixture(16,id==4?Positive:Missing);
        auto store=make_store(fixture);auto q=query(id==3?plain("?b ?a ?c ?z"):id==4?plain("?a ?b ?c ?z","r","LIMIT 1"):id==5?plain("?a ?b ?c ?z","missing"):plain());
        if(id==2){
            Scratch scratch;
            {
                std::istringstream in(fixture.input.str());need(Store::build_snapshot(in,scratch.file())==fixture.rows,"exact public analyzed snapshot rows");scratch.check(0);
                need(Store::analyze(scratch.file())==4,"exact public analyzed predicates");scratch.check(1);
                auto analyzed=Store::open(scratch.file());need(analyzed.size()==fixture.rows,"exact analyzed resident rows");
                const auto plan=analyzed.explain(q);need(plan.patterns.size()==4,"analyzed plan pattern count");
                for(const auto& p:plan.patterns)need(p.subjects&&p.objects&&p.subjects->distinct&&p.objects->distinct,"actual attached endpoint statistics");
                measure(raw,qualify,fixture.rows,0,256,[&](auto* trace){Exact emit{fixture,trace};analyzed.select(q,[&](const Store::Row& row){emit(row);});need(emit.called==0,"analyzed count");return emit.called;});
                scratch.check(2);
            }
            scratch.finish();
        }else{
            measure(raw,qualify,fixture.rows,id==4?1U:0U,256,[&](auto* trace){
                Exact emit{fixture,trace};
                if(id==1)store.select_parallel(q,[&](const Store::Row& row){emit(row);},1);
                else store.select(q,[&](const Store::Row& row){emit(row);});
                need(emit.called==(id==4?1U:0U),"exact control count");return emit.called;
            });
        }
    }
    {
        const std::string z0=iri("z:s");
        const std::array<std::vector<Pair>,4> edges{{
            {{a(1),b(2)},{a(1),b(3)},{a(2),b(2)}},
            {{a(1),c(2)},{a(2),c(1)},{a(2),c(2)},{a(3),c(3)}},
            {{b(1),c(2)},{b(1),c(3)},{b(2),c(1)},{b(2),c(3)},{b(3),c(2)}},
            {{a(1),z0},{a(2),z0},{a(3),z0}}
        }};
        Fixture fixture(edges,{{a(1),b(3),c(2),z0},{a(2),b(2),c(1),z0}});
        auto store=make_store(fixture);auto q=query(plain());
        measure(raw,qualify,fixture.rows,2,256,[&](auto* trace){Exact emit{fixture,trace};store.select(q,[&](const Store::Row& row){emit(row);});need(emit.called==2,"wrong-final exact count");return emit.called;});
    }
    {
        Fixture positive(1,Mixed),missing(16,Missing);
        auto old=make_store(positive);auto fresh=make_store(missing);auto q=query(plain());
        measure(raw,qualify,positive.rows+missing.rows,2,256,[&](auto* trace){
            Exact first{positive,trace,0,1},again{positive,trace,0,2},negative{missing,trace,0,3};bool caught=false;
            try{old.select(q,[&](const Store::Row& row){first(row);throw Deliberate{};});}
            catch(const Deliberate& e){need(std::string_view(e.what())=="FCR deliberate callback","exact deliberate exception");caught=true;}
            need(caught&&first.called==1,"throw closure");
            old.select(q,[&](const Store::Row& row){again(row);});fresh.select(q,[&](const Store::Row& row){negative(row);});
            need(again.called==1&&negative.called==0,"same old and distinct fresh complete rechecks");return first.called+again.called+negative.called;
        });
    }
    {
        Fixture old_fixture(1,Mixed),inner_fixture(1,InnerMixed);
        auto old=make_store(old_fixture);auto inner=make_store(inner_fixture);auto q=query(plain());
        measure(raw,qualify,old_fixture.rows+inner_fixture.rows,2,256,[&](auto* trace){
            Exact outer{old_fixture,trace,0,4},nested{inner_fixture,trace,0,5};
            old.select(q,[&](const Store::Row& row){outer(row);need(outer.called==1,"single outer reentry");inner.select(q,[&](const Store::Row& inner_row){nested(inner_row);});});
            need(outer.called==1&&nested.called==1,"nested exact callbacks");return outer.called+nested.called;
        });
    }
}
}
int main(int argc,char** argv){
    try{
        const bool qualify=argc==2&&std::string_view(argv[1])=="--qualify";
        need((argc==1||qualify)&&std::filesystem::is_empty(std::filesystem::current_path()),"fixed native entry and fresh cwd");
        std::vector<unsigned char> raw;raw.reserve(timing_packet);const U size=qualify?qual_packet:timing_packet;
        for(char c:std::string_view(qualify?"FCRQUAL1":"FCRTIME1"))raw.push_back(c);
        put(raw,mode);put(raw,22);put(raw,size);
        if(!qualify)for(U i=0;i<ticks;++i){auto a=Clock::now();auto b=Clock::now();put(raw,ns(a,b));}
        run(raw,qualify);
        need(total_cases==22&&total_codes==1015&&scratch_absent==1&&(qualify?(total_ops==22&&total_callbacks==1015):(total_ops==1081344&&total_callbacks==16187392)),"exact complete roster and scratch closure");
        for(U v:std::array<U,5>{total_ops,total_callbacks,total_codes,size,scratch_absent})put(raw,v);
        for(U v:scratch_fields)put(raw,v);
        need(raw.size()==size&&std::filesystem::is_empty(std::filesystem::current_path()),"exact packet and scratch absence");
        std::cout.write(reinterpret_cast<const char*>(raw.data()),raw.size());std::cout.flush();need(bool(std::cout),"complete output");return 0;
    }catch(const std::exception& e){std::cerr<<"FCR clean verification: "<<e.what()<<'\n';return 2;}
}
