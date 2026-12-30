// Synthetic source-only V1a API overhead benchmark; never run in compile job.
#include <triplebit.hpp>
#include "storage/ordered_probe_test.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <iostream>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>

#if defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR)
#error Helper must be compiled without product feature modes or diagnostic macro
#endif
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
using triplebit::Store;
using triplebit::QueryProfile;
using triplebit::detail::OrderedProbeStage;
using Clock=std::chrono::steady_clock;
using Rows=std::vector<std::vector<std::string>>;
constexpr std::size_t memory=8*1024*1024;
constexpr std::uint64_t timer_cap=175000000000ULL;
void require(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    require(n>0&&static_cast<std::uint64_t>(n)<timer_cap,"positive bounded timer");
    return static_cast<std::uint64_t>(n);
}
std::string iri(const char* name,unsigned i){return "<urn:"+std::string(name)+":"+std::to_string(i)+">";}
triplebit::Query parse(const std::string&s){std::istringstream in(s);return triplebit::parse_query(in);}
struct Focus {std::string_view label;std::uint64_t rows,hash;std::array<std::uint64_t,4> stages;std::array<std::uint64_t,12> probe;};
constexpr std::array<Focus,22> focused{{
    {"os-1023-wide",2175,13925391077537757161ULL, {0, 0, 0, 0}, {1, 1023, 1, 1, 0, 4906, 876, 2175, 877, 3, 874, 77618}},
    {"os-1024-equal",1024,10974641052425169323ULL, {1, 1024, 1022, 2}, {1, 1024, 1, 1, 0, 4064, 1, 1024, 1024, 1, 1023, 85476}},
    {"os-1024-small",1023,4034777514601100527ULL, {0, 0, 0, 0}, {1023, 1023, 1023, 1, 1022, 67782, 1, 1023, 1, 1, 0, 3006}},
    {"os-1024-wide",2176,12990985706084656385ULL, {1, 1024, 874, 4}, {1, 1024, 1, 1, 0, 4911, 1, 2176, 878, 3, 875, 77732}},
    {"os-1024-wide-costed-allvar",2176,12990985706084656385ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4911, 877, 2176, 878, 3, 875, 77732}},
    {"os-1024-wide-folded",2177,13054364074196406763ULL, {1, 1024, 874, 5}, {1, 1024, 1, 1, 0, 4911, 1, 2177, 879, 4, 875, 77773}},
    {"os-1024-wide-repeated",0,14695981039346656037ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4911, 1024, 6422528, 7168, 7168, 0, 20404224}},
    {"os-1024-wide-swapped",2176,12990985706084656385ULL, {1, 1024, 874, 4}, {1, 2176, 878, 3, 875, 77732, 1, 1024, 1, 1, 0, 4911}},
    {"os-1024-wide-variable",2176,12990985706084656385ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4911, 877, 2176, 878, 3, 875, 77732}},
    {"os-1024-wide-wal",2177,13054364074196406763ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4911, 1024, 2177, 878, 3, 875, 77732}},
    {"os-1025-wide",2177,15408488089550894031ULL, {1, 1025, 875, 4}, {1, 1025, 2, 2, 0, 4916, 1, 2177, 879, 3, 876, 77807}},
    {"so-1023-wide",2175,13925391077537757161ULL, {0, 0, 0, 0}, {1, 1023, 1, 1, 0, 4904, 876, 2175, 877, 3, 874, 77620}},
    {"so-1024-equal",1024,10974641052425169323ULL, {1, 1024, 1022, 2}, {1, 1024, 1, 1, 0, 4065, 1, 1024, 1024, 1, 1023, 85476}},
    {"so-1024-small",1023,4034777514601100527ULL, {0, 0, 0, 0}, {1023, 1023, 1023, 1, 1022, 67785, 1, 1023, 1, 1, 0, 3006}},
    {"so-1024-wide",2176,12990985706084656385ULL, {1, 1024, 874, 4}, {1, 1024, 1, 1, 0, 4909, 1, 2176, 878, 3, 875, 77734}},
    {"so-1024-wide-costed-allvar",2176,12990985706084656385ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4907, 877, 2176, 878, 3, 875, 77734}},
    {"so-1024-wide-folded",2177,13054364074196406763ULL, {1, 1024, 874, 5}, {1, 1024, 1, 1, 0, 4909, 1, 2177, 879, 4, 875, 77775}},
    {"so-1024-wide-repeated",0,14695981039346656037ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4909, 1024, 6422528, 7168, 7168, 0, 19204096}},
    {"so-1024-wide-swapped",2176,12990985706084656385ULL, {1, 1024, 874, 4}, {1, 2176, 878, 3, 875, 77734, 1, 1024, 1, 1, 0, 4909}},
    {"so-1024-wide-variable",2176,12990985706084656385ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4909, 877, 2176, 878, 3, 875, 77734}},
    {"so-1024-wide-wal",2177,13054364074196406763ULL, {0, 0, 0, 0}, {1, 1024, 1, 1, 0, 4909, 1024, 2177, 878, 3, 875, 77734}},
    {"so-1025-wide",2177,15408488089550894031ULL, {1, 1025, 875, 4}, {1, 1025, 2, 2, 0, 4914, 1, 2177, 879, 3, 876, 77809}},
}};
const Focus* focus(std::string_view label){
    const auto f=std::find_if(focused.begin(),focused.end(),[&](const auto& w){return w.label==label;});
    return f==focused.end()?nullptr:&*f;
}
struct Cell {
    std::array<char,64> b{};
    std::uint8_t n=0;
    std::string_view view()const{return {b.data(),n};}
    void set(std::string_view v){require(v.size()<=b.size(),"bounded lexical term");n=static_cast<std::uint8_t>(v.size());std::copy(v.begin(),v.end(),b.begin());}
};
struct Row {
    std::array<Cell,2> cells{};
    std::uint8_t n=0;
    bool operator==(const Row& x)const{
        if(n!=x.n)return false;
        for(unsigned i=0;i<n;++i)if(cells[i].view()!=x.cells[i].view())return false;
        return true;
    }
    bool operator<(const Row& x)const{
        for(unsigned i=0;i<std::min(n,x.n);++i){const auto a=cells[i].view(),b=x.cells[i].view();if(a!=b)return a<b;}
        return n<x.n;
    }
};
template<class Terms> void copy_row(Row& out,const Terms& in){
    require(in.size()<=2,"bounded projection");out.n=static_cast<std::uint8_t>(in.size());
    for(unsigned i=0;i<out.n;++i)out.cells[i].set(in[i]);
}
std::vector<Row> convert(const Rows& rows){std::vector<Row> result(rows.size());for(std::size_t i=0;i<rows.size();++i)copy_row(result[i],rows[i]);return result;}
std::uint64_t digest(const std::vector<Row>& rows){
    std::uint64_t h=14695981039346656037ULL;
    const auto byte=[&](unsigned char b){h^=b;h*=1099511628211ULL;};
    for(const auto& row:rows){for(unsigned i=0;i<row.n;++i){for(unsigned char b:row.cells[i].view())byte(b);byte(0);}byte(255);}
    return h;
}
struct Bits {
    std::vector<unsigned char> bytes;
    std::size_t length=0;
    void put(bool b){
        require(length<4*1024*1024,"bounded histogram bits");
        if(length%8==0)bytes.push_back(0);
        if(b)bytes.back()|=static_cast<unsigned char>(1U<<(7-length%8));
        ++length;
    }
    void gamma(std::uint64_t x){
        require(x>0,"positive gamma");
        unsigned width=0;for(auto y=x;y;y>>=1)++width;
        for(unsigned k=1;k<width;++k)put(false);
        for(unsigned k=width;k>0;--k)put((x>>(k-1))&1);
    }
};
std::string base64(const std::vector<unsigned char>& b){
    constexpr std::string_view alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;out.reserve((b.size()+2)/3*4);
    for(std::size_t i=0;i<b.size();i+=3){
        unsigned v=unsigned(b[i])<<16;
        if(i+1<b.size())v|=unsigned(b[i+1])<<8;
        if(i+2<b.size())v|=b[i+2];
        out+=alphabet[(v>>18)&63];out+=alphabet[(v>>12)&63];
        out+=i+1<b.size()?alphabet[(v>>6)&63]:'=';
        out+=i+2<b.size()?alphabet[v&63]:'=';
    }
    return out;
}
thread_local std::array<std::uint64_t,4> route{};
struct ProbeObserve {
    decltype(triplebit::detail::ordered_probe_test_hook) old;
    ProbeObserve():old(triplebit::detail::ordered_probe_test_hook){
        require(old==nullptr,"unexpected preexisting hook");
        route={};triplebit::detail::ordered_probe_test_hook=[](OrderedProbeStage s){++route.at(static_cast<std::size_t>(s));};
    }
    ~ProbeObserve(){triplebit::detail::ordered_probe_test_hook=old;}
};
struct Witness {
    unsigned strategy=0;
    std::size_t workers=0;
    std::array<std::uint64_t,4> stages{};
    std::vector<std::uint64_t> probes, parallel;
    bool operator==(const Witness&)const=default;
};
Witness summarize(const QueryProfile& p){
    Witness w;w.strategy=static_cast<unsigned>(p.actual_strategy);w.workers=p.workers;w.stages=route;
    for(const auto& x:p.patterns){const auto&s=x.probe;w.probes.insert(w.probes.end(),{s.opens,s.rows,s.chunks,s.disk_reads,s.disk_hits,s.decoded_bytes});const auto& t=x.parallel;w.parallel.insert(w.parallel.end(),{t.opens,t.rows,t.chunks,t.disk_reads,t.disk_hits,t.decoded_bytes,x.parallel_decoded_rows});}
    return w;
}
std::size_t stdout_bytes=sizeof("B1_WORKLOAD_READY_V1\n")-1,classes=0,total_calls=0;
void line(const std::string& s){require(stdout_bytes+s.size()+1<=1024*1024-128,"stdout bound");stdout_bytes+=s.size()+1;std::cout<<s<<'\n';}
void run_case(const Store& store,const std::string& label,const std::string& query_text,Rows expected,
              bool exact_sequence,std::size_t calls,std::size_t workers=1,bool ask=false,bool truth=false){
    require(calls>0&&calls<=524288,"fixed count limit");
    const auto q=parse(query_text);
    auto oracle=convert(expected);
    std::sort(oracle.begin(),oracle.end());
    std::vector<Row> observed(ask?0:oracle.size()),exact;
    std::size_t emitted=0;
    const std::function<void(const Store::Row&)> collect=[&](const auto& r){require(emitted<observed.size(),"result row limit");copy_row(observed[emitted++],r);};
    auto verify_bag=[&]{
        require(emitted==observed.size(),"exact row count");
        auto tmp=observed;std::sort(tmp.begin(),tmp.end());require(tmp==oracle,"exact independent bag");
    };
    const auto preclock=[&]{
        emitted=0;ProbeObserve observe;
        auto profile=store.profile_runtime(q,collect,workers);
        auto witness=summarize(profile);
        if(ask){require(profile.output_rows==static_cast<std::uint64_t>(truth),"profile ASK exact");}
        else verify_bag();
        return witness;
    };
    auto pre=preclock();
    require(triplebit::detail::ordered_probe_test_hook==nullptr,"no measured hook");
    if(workers==4){
        const auto intended=label=="eager-parallel-scan"?triplebit::QueryPlan::Strategy::ParallelScan:triplebit::QueryPlan::Strategy::ParallelJoin;
        require(pre.workers==4&&pre.strategy==static_cast<unsigned>(intended),"actual preclock parallel strategy and workers");
    }
    else require(pre.workers<=1,"serial preclock workers");
    if(exact_sequence&&!ask)exact=observed;
    const auto rows=ask?static_cast<std::uint64_t>(truth):static_cast<std::uint64_t>(oracle.size());
    std::uint64_t hash=ask?static_cast<std::uint64_t>(truth):digest(exact_sequence?exact:oracle);
    if(const auto* f=focus(label)){
        require(exact_sequence&&!ask&&rows==f->rows&&hash==f->hash&&pre.stages==f->stages,"exact prior focused lexical and stage witness");
        require(pre.probes.size()==f->probe.size()&&std::equal(pre.probes.begin(),pre.probes.end(),f->probe.begin()),"exact prior focused work witness");
    }
    std::vector<std::uint64_t> times;times.reserve(calls);
    std::uint64_t sum=0;
    const auto wall_begin=Clock::now();
    for(std::size_t i=0;i<calls;++i){
        emitted=0;bool matched=false;
        const auto a=Clock::now();
        if(ask)matched=store.ask_parallel(q,workers);
        else store.select_parallel(q,collect,workers);
        const auto b=Clock::now();
        const auto dt=ns(a,b);require(sum<timer_cap-dt,"all API sum cap");sum+=dt;times.push_back(dt);
        if(ask)require(matched==truth,"exact per-call ASK");
        else {
            require(emitted==observed.size(),"exact per-call row count");
            if(exact_sequence)require(observed==exact,"exact per-call raw sequence");
            else{std::sort(observed.begin(),observed.end());require(observed==oracle,"exact per-call bag");}
        }
    }
    const auto wall=ns(wall_begin,Clock::now());require(sum<=wall,"all API elapsed included in wall");
    // No profiling or timing observer during API measurement. Recheck route outside.
    const auto post=preclock();
    require(triplebit::detail::ordered_probe_test_hook==nullptr&&pre==post,"exact pre/post actual route and work");
    if(exact_sequence&&!ask)require(observed==exact,"postclock exact raw sequence");
    std::sort(times.begin(),times.end());
    Bits encoded;std::uint64_t prior=0,distinct=0;
    for(std::size_t i=0;i<times.size();){
        std::size_t j=i+1;while(j<times.size()&&times[j]==times[i])++j;
        encoded.gamma(times[i]-prior);encoded.gamma(j-i);prior=times[i];++distinct;i=j;
    }
    std::ostringstream header;
    header<<"CLASS "<<label<<' '<<calls<<' '<<rows<<' '<<hash<<' '<<workers<<' '<<pre.strategy<<' '<<pre.workers<<' '<<sum<<' '<<wall<<' '<<distinct<<' '<<encoded.length;
    for(auto x:pre.stages)header<<' '<<x;
    header<<' '<<pre.probes.size();for(auto x:pre.probes)header<<' '<<x;
    header<<' '<<pre.parallel.size();for(auto x:pre.parallel)header<<' '<<x;
    line(header.str());line("B64 "+base64(encoded.bytes));++classes;total_calls+=calls;
}
struct Fixture {
    bool incoming=false,small=false,equal=false;
    unsigned seed=1024;
};
unsigned target_count(Fixture f){return f.small?f.seed-1:f.equal?f.seed:f.seed+4096;}
bool present(Fixture f,unsigned i){return f.small||f.equal||i>=f.seed||i%7!=0;}
unsigned multiplicity(Fixture f,unsigned i){return !f.small&&!f.equal&&i==1?1300:1;}
std::string value(Fixture f,unsigned i,unsigned j){const auto n=multiplicity(f,i);return iri("v",i==1&&n>1?target_count(f)+j:i);}
std::string rdf_data(Fixture f){
    std::ostringstream data;
    for(unsigned i=0;i<target_count(f);++i){
        if(!present(f,i))continue;
        for(unsigned j=0;j<multiplicity(f,i);++j){const auto k=iri("k",i),v=value(f,i,j);data<<(f.incoming?v:k)<<" <urn:target> "<<(f.incoming?k:v)<<" .\n";}
    }
    for(unsigned i=0;i<f.seed;++i){const auto k=iri("k",i);data<<(f.incoming?std::string("<urn:hub>"):k)<<" <urn:seed> "<<(f.incoming?k:std::string("<urn:hub>"))<<" .\n";}
    return data.str();
}
Rows expected_join(Fixture f,bool wal=false){
    Rows result;
    for(unsigned i=0;i<std::min(f.seed,target_count(f));++i)if(present(f,i))
        for(unsigned j=0;j<multiplicity(f,i);++j)result.push_back({iri("k",i),value(f,i,j)});
    if(wal)result.push_back({iri("k",0),"<urn:wal-value>"});
    return result;
}
Rows expected_target(Fixture f){
    Rows result;for(unsigned i=0;i<target_count(f);++i)if(present(f,i))
        for(unsigned j=0;j<multiplicity(f,i);++j)result.push_back({iri("k",i),value(f,i,j)});
    return result;
}
Store make_eager(Fixture f){std::istringstream input(rdf_data(f));return Store::build(input);}
std::string left(Fixture f){return f.incoming?"<urn:hub> <urn:seed> ?k":"?k <urn:seed> <urn:hub>";}
std::string right(Fixture f){return f.incoming?"?v <urn:target> ?k":"?k <urn:target> ?v";}
std::string join_text(Fixture f){return "SELECT ?k ?v { "+left(f)+" . "+right(f)+" }";}
void disk_class(const std::filesystem::path& path,Fixture f,const std::string& shape,std::size_t calls){
    {const auto eager=make_eager(f);eager.save(path);}
    if(f.seed==1024&&!f.small&&!f.equal)require(Store::analyze(path)==2,"exact analyzed fixture");
    const auto label=(f.incoming?std::string("os"):std::string("so"))+"-"+std::to_string(f.seed)+(f.small?"-small":f.equal?"-equal":"-wide")+(shape.empty()?"":"-"+shape);
    std::string text=join_text(f);Rows expected=expected_join(f);
    if(shape=="swapped")text="SELECT ?k ?v { "+right(f)+" . "+left(f)+" }";
    if(shape=="variable"){const auto from=f.incoming?"<urn:hub> ?p ?k":"?k ?p <urn:hub>";text="SELECT ?k ?v { "+std::string(from)+" . "+right(f)+" }";}
    if(shape=="costed-allvar"){const std::string from=f.incoming?"?hub <urn:seed> ?k":"?k <urn:seed> ?hub";text="SELECT ?k ?v { "+from+" . "+right(f)+" }";}
    if(shape=="repeated"){text="SELECT ?k ?v { "+left(f)+" . ?v <urn:target> ?v }";expected.clear();}
    if(shape=="wal"||shape=="folded"){
        const auto k=iri("k",0),v=std::string("<urn:wal-value>");
        std::istringstream insert((f.incoming?v:k)+" <urn:target> "+(f.incoming?k:v)+" .");
        auto writer=Store::begin_disk(path,memory);writer.apply(insert,Store::Edit::Insert);writer.commit();
        if(shape=="folded")Store::checkpoint(path,memory);
        expected=expected_join(f,true);
    }
    // Existing focused proof pins exact raw sequence including small-target order.
    run_case(Store::open_disk(path,memory),label,text,std::move(expected),true,calls);
}
Store tiny(){
    std::ostringstream data;
    for(unsigned i=0;i<8;++i)data<<iri("s",i)<<" <urn:p> "<<iri("o",i)<<" .\n";
    std::istringstream in(data.str());return Store::build(in);
}
void tiny_cases(const std::filesystem::path& path,const std::string_view cohort){
    {const auto s=tiny();s.save(path);}
    const auto disk=Store::open_disk(path,memory);
    if(cohort=="tiny-limit"){
        run_case(disk,"tiny-limit0","SELECT ?o { <urn:s:0> <urn:p> ?o } LIMIT 0",{},true,524288);
        run_case(disk,"tiny-missing","ASK { <urn:missing> <urn:p> <urn:o:0> }",{},true,524288,1,true,false);
    } else if(cohort=="tiny-point"){
        run_case(disk,"tiny-hit","ASK { <urn:s:0> <urn:p> <urn:o:0> }",{},true,262144,1,true,true);
        run_case(disk,"tiny-miss","ASK { <urn:s:0> <urn:p> <urn:o:7> }",{},true,262144,1,true,false);
    } else {
        run_case(disk,"tiny-bound","SELECT ?o { <urn:s:0> <urn:p> ?o }",{{"<urn:o:0>"}},true,65536);
        run_case(disk,"tiny-no-shared","SELECT ?a ?b { <urn:s:0> <urn:p> ?a . <urn:s:1> <urn:p> ?b }",{{"<urn:o:0>","<urn:o:1>"}},true,65536);
    }
}
void eager_cases(){
    run_case(tiny(),"eager-small","SELECT ?a ?b { <urn:s:0> <urn:p> ?a . <urn:s:1> <urn:p> ?b }",{{"<urn:o:0>","<urn:o:1>"}},false,1024);
    for(bool incoming:{false,true}){
        const Fixture f{incoming,false,false,1024};
        run_case(make_eager(f),incoming?"eager-os-wide":"eager-so-wide",join_text(f),expected_join(f),false,1024);
    }
    const Fixture broad{false,false,false,12288};
    run_case(make_eager(broad),"eager-parallel-scan","SELECT ?k ?v { ?k <urn:target> ?v }",expected_target(broad),false,1024,4);
    run_case(make_eager(broad),"eager-parallel-join",join_text(broad),expected_join(broad),false,1024,4);
}
}
int main(int argc,char** argv){
    if(!prework_barrier())return 70;
    try{
        require(argc==2,"exact cohort argument");
        const std::string cohort=argv[1];
        require(cohort=="wide-so"||cohort=="wide-os"||cohort=="repeat-so"||cohort=="repeat-os"||cohort=="tiny-limit"||cohort=="tiny-point"||cohort=="tiny-bound"||cohort=="eager-controls","exact cohort");
        const auto dir=std::filesystem::temp_directory_path()/("triplebit-physical-v1a-pair-"+std::to_string(::getpid()));
        require(std::filesystem::create_directory(dir),"fresh isolated fixture directory");
        struct Cleanup{std::filesystem::path dir;~Cleanup(){std::error_code ec;std::filesystem::remove_all(dir,ec);}} cleanup{dir};
        line("PHYSICAL_V1A_BENCH_V1 "+cohort);
        if(cohort=="wide-so"||cohort=="wide-os"){
            const bool os=cohort=="wide-os";unsigned i=0;
            const auto go=[&](Fixture f,const std::string& shape){
                const auto sub=dir/std::to_string(i++);
                require(std::filesystem::create_directory(sub),"fresh one-class scratch");
                disk_class(sub/"fixture.tb",f,shape,1024);
                require(std::filesystem::remove_all(sub)>0&&!std::filesystem::exists(sub),"class scratch retired");
            };
            go({os,false,false,1023},"");go({os,false,false,1024},"");go({os,false,false,1024},"swapped");go({os,false,false,1024},"variable");go({os,false,false,1024},"costed-allvar");go({os,false,false,1024},"wal");go({os,false,false,1024},"folded");go({os,false,false,1025},"");go({os,true,false,1024},"");go({os,false,true,1024},"");
        }else if(cohort=="repeat-so"||cohort=="repeat-os"){
            disk_class(dir/"repeat.tb",{cohort=="repeat-os",false,false,1024},"repeated",64);
        }else if(cohort=="eager-controls")eager_cases();
        else tiny_cases(dir/"tiny.tb",cohort);
        line("END "+std::to_string(classes)+' '+std::to_string(total_calls));
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
