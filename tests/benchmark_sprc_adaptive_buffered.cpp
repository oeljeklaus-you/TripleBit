// Current adaptive posting source; exact lossless buffered classes, real B1 common, no profiling hooks.
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <bit>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unistd.h>
#include <vector>
#if defined(TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS) || defined(TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS) || defined(TRIPLEBIT_TEST_POSTING_WORK_COUNTERS) || defined(TRIPLEBIT_TEST_ADAPTIVE_DIRECTORY_FAULT) || defined(TRIPLEBIT_EXPERIMENTAL_POSTING_RANK_CHECKPOINTS) || defined(TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK)
#error No diagnostic timing hooks or incompatible posting representation
#endif
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || !defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || !defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error Actual B1 frozen P1 common mode required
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
using Clock=std::chrono::steady_clock;
using triplebit::Id;
using triplebit::detail::Graph;
using triplebit::detail::Triple;
using Counts=std::vector<std::pair<Id,std::uint64_t>>;
static_assert(sizeof(Id)==4&&sizeof(std::pair<Id,Id>)==8,"exact typed capacity receipt units");
void require(bool pass,const char* where){if(!pass)throw std::runtime_error(where);}
std::uint64_t elapsed(Clock::time_point a,Clock::time_point b){
    const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    require(n>0&&n<10000000000LL,"sample time bound");return static_cast<std::uint64_t>(n);
}
constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
true;
#else
false;
#endif
std::string term(const std::string& part,unsigned i=0){return "<urn:sprc-read:"+part+":"+std::to_string(i)+">";}
struct Fingerprint {
    std::uint64_t value=14695981039346656037ULL;
    void byte(unsigned char c){value^=c;value*=1099511628211ULL;}
    void string(std::string_view s){for(unsigned char c:s)byte(c);byte(0);}
    void number(std::uint64_t n){for(unsigned i=0;i<64;i+=8)byte(static_cast<unsigned char>(n>>i));}
};
struct LongSpec {std::string_view name;std::size_t old_samples,samples,stride;};
constexpr std::array<LongSpec,28> long_plan{{
    {"SO_early_hit",4096,4096,5},
    {"SO_early_miss",4096,4096,5},
    {"SO_mid_hit",4096,4096,3},
    {"SO_mid_miss",4096,4096,3},
    {"SO_late_hit",4096,4096,4},
    {"SO_late_miss",4096,4096,4},
    {"SO_small",2048,2048,28},
    {"SO_sparse",2048,2048,43},
    {"SO_dense",2048,2048,12},
    {"OS_early_hit",4096,4096,5},
    {"OS_early_miss",4096,4096,5},
    {"OS_mid_hit",4096,4096,3},
    {"OS_mid_miss",4096,4096,3},
    {"OS_late_hit",4096,4096,4},
    {"OS_late_miss",4096,4096,4},
    {"OS_small",2048,2048,30},
    {"OS_sparse",2048,2048,41},
    {"OS_dense",2048,2048,12},
    {"overlap",1024,1024,1},
    {"disjoint",1024,1024,1},
    {"small_overlap",1024,2048,40},
    {"SO_variable",1024,1024,1},
    {"OS_variable",1024,1024,1},
    {"small_variable",1024,2048,31},
    {"sparse_variable",1024,2048,57},
    {"full_scan_p",1024,2048,552},
    {"SO_enum",1024,2048,10},
    {"OS_enum",1024,2048,10},
 }};
// Exact two groups fixed before any measurement: balanced sqrt(call counts)
// gives a provable lossless gamma-histogram bound under 180s total actual API
// nanoseconds. No cross-group comparison, no sample selection.
constexpr std::array<std::string_view,12> group_a{
    "SO_early_miss","SO_mid_miss","SO_late_miss","SO_small",
    "OS_early_miss","OS_mid_miss","OS_late_miss","OS_dense",
    "OS_variable","small_variable","full_scan_p","OS_enum"};
std::string_view active_group;
std::ostringstream* receipt=nullptr;
std::size_t class_count=0,call_count=0;
std::uint64_t total_api=0,total_class_wall=0;
bool selected(std::string_view name){
    const bool a=std::find(group_a.begin(),group_a.end(),name)!=group_a.end();
    return active_group=="A"?a:!a;
}
const LongSpec& schedule(std::string_view name,std::size_t old_samples){
    const auto it=std::find_if(long_plan.begin(),long_plan.end(),[&](const auto& x){return x.name==name;});
    require(it!=long_plan.end()&&it->old_samples==old_samples&&it->samples*it->stride<=1130496,"fixed complete invocations");
    return *it;
}
std::uint64_t bounded_ns(Clock::time_point s,Clock::time_point e){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(e-s).count();
    require(n>0&&n<180000000000LL,"whole-class wall bound");return static_cast<std::uint64_t>(n);
}
void capture(std::vector<std::uint64_t>& ns,std::uint64_t& total,std::uint64_t n){
    require(total<180000000000ULL-n,"bounded all-call clock");
    total+=n;ns.push_back(n); // ALL native invocations, no stride downsampling.
}
struct Gamma {
    std::vector<std::uint8_t> bytes;
    std::size_t bits=0;
    void bit(bool b){
        require(bits<8*1048576ULL,"bounded compressed histogram");
        if(bits%8==0)bytes.push_back(0);
        if(b)bytes.back()|=static_cast<std::uint8_t>(0x80U>>(bits%8));
        ++bits;
    }
    void positive(std::uint64_t n){
        require(n>0,"gamma positive");
        const auto w=std::bit_width(n);
        for(unsigned i=1;i<w;++i)bit(false);
        for(unsigned i=w;i>0;--i)bit((n>>(i-1))&1U);
    }
};
std::string b64(const std::vector<std::uint8_t>& bytes){
    constexpr char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string result;result.reserve(4*((bytes.size()+2)/3));
    for(std::size_t i=0;i<bytes.size();i+=3){
        std::uint32_t v=std::uint32_t{bytes[i]}<<16;
        if(i+1<bytes.size())v|=std::uint32_t{bytes[i+1]}<<8;
        if(i+2<bytes.size())v|=bytes[i+2];
        result.push_back(alphabet[(v>>18)&63]);result.push_back(alphabet[(v>>12)&63]);
        result.push_back(i+1<bytes.size()?alphabet[(v>>6)&63]:'=');
        result.push_back(i+2<bytes.size()?alphabet[v&63]:'=');
    }
    return result;
}
void emit(std::string_view name,std::string_view kind,std::size_t ops,std::size_t rows,std::uint64_t hash,
          std::size_t warm,const LongSpec& plan,std::uint64_t total,std::uint64_t class_wall,std::vector<std::uint64_t>& ns){
    const auto calls=plan.samples*plan.stride;
    require(ns.size()==calls&&ops>0&&ops<=256&&total>0&&total<=class_wall,"every exact latency");
    std::sort(ns.begin(),ns.end());Gamma histogram;std::size_t distinct=0;std::uint64_t prior=0,check_sum=0;
    for(std::size_t i=0;i<ns.size();){
        const auto n=ns[i];auto j=i+1;while(j<ns.size()&&ns[j]==n)++j;
        require(n>prior&&n<10000000000ULL&&(j-i)<180000000000ULL/n+1,"exact histogram bound");
        const auto width=j-i;require(check_sum<=total&&width<=(total-check_sum)/n,"exact histogram sum");
        check_sum+=n*width;histogram.positive(n-prior);histogram.positive(width);
        prior=n;i=j;++distinct;
    }
    require(check_sum==total&&total_api<180000000000ULL-total&&total_class_wall<180000000000ULL-class_wall,"all latencies retained");
    const auto encoded=b64(histogram.bytes);
    (*receipt)<<"CLASS "<<name<<" "<<kind<<" "<<ops<<" "<<rows<<" "<<hash<<" "<<warm<<" "
           <<calls<<" "<<distinct<<" "<<histogram.bits<<" "<<total<<" "<<class_wall<<"\nHIST "<<encoded<<"\n";
    const auto buffered=static_cast<std::streamoff>(receipt->tellp());
    require(buffered>=0&&buffered<1048576-256,"lossless buffered output <=1MiB, never truncate");
    ++class_count;call_count+=calls;total_api+=total;total_class_wall+=class_wall;
}

}
namespace triplebit::detail {
// Inspect only before timing; never a diagnostic profiling hook.
struct PostingRankTestAccess {
    static void witness(const Graph& graph,Id endpoint,bool incoming,bool compressed,bool eligible){
        const auto* p=graph.posting(incoming?graph.incoming_:graph.outgoing_,endpoint);
        require(p!=nullptr,"posting witness");
        require((!p->bits.empty())==compressed,"compressed policy witness");
        require((p->first_group&(std::uint64_t{1}<<63))==0,"untagged raw stream");
        if(compressed)require((!p->entries.empty())==(enabled&&eligible),"typed directory policy");
        if(eligible)require(p->size()==4096,"exact eligible hub cardinality");
    }
    static void hub_policy(std::ostream& out,const Graph& graph,Id endpoint,bool incoming,const std::vector<Id>& predicates){
        witness(graph,endpoint,incoming,true,true);
        const auto& p=*graph.posting(incoming?graph.incoming_:graph.outgoing_,endpoint);
        std::vector<Id> want;
        for(std::size_t i=0;i<8192;i+=2)want.push_back(predicates.at(i));
        require(std::is_sorted(want.begin(),want.end())&&want.size()==4096,"exact hub predicate domain");
        require(p.first_group==0&&p.bits.size()==1171&&p.counts.size()==want.size(),"exact current raw stream fixture");
        std::uint64_t group=p.first_group;std::size_t rank=0,records=0;
        std::uint64_t second_group=0;std::size_t second_rank=0;
        for(std::size_t i=0;i<p.bits.size();++i){
            if(i%64==0){
                const auto pivot=group*7U;
                const auto exact=static_cast<std::size_t>(std::lower_bound(want.begin(),want.end(),pivot,
                    [](Id id,std::uint64_t g){return id<g;})-want.begin());
                require(rank==exact,"independent checkpoint rank/prefix");
                if(enabled){
                    require(records<p.entries.size()&&p.entries[records].first==group&&p.entries[records].second==rank,
                            "actual typed checkpoint exact");
                }
                if(records==1){second_group=group;second_rank=rank;}
                ++records;
            }
            const unsigned code=p.bits[i];
            const auto groups=code<128?1U:code&63U;
            require(code>0&&groups>0,"raw literal/fill valid");
            for(unsigned j=0;j<groups;++j) {
                const auto mask=code<128?code:((code&64U)?127U:0U);
                for(unsigned b=0;b<7;++b)if(mask&(1U<<b)){
                    require(rank<want.size()&&want[rank]==(group+j)*7U+b,"raw stream exact predicate order");
                    const auto expected=incoming?1U:(2U+(rank<16));
                    require(p.counts[rank]==expected,"raw stream exact count order");
                    ++rank;
                }
            }
            group+=groups;
        }
        require(rank==want.size()&&records==19&&second_group==64&&second_rank==223,"exact hub checkpoint geometry");
        require(p.bits.capacity()>=p.bits.size()&&p.counts.capacity()>=p.counts.size(),"actual vector capacities");
        if(enabled){
            require(p.entries.size()==records&&p.entries.capacity()>=records&&
                    p.bits.capacity()+p.entries.capacity()*sizeof(std::pair<Id,Id>)+4<want.size()*sizeof(Id),
                    "actual typed directory capacity budget");
        }else require(p.entries.empty()&&p.entries.capacity()==0,"raw control no directory allocation");
        for(const auto& [label,start]:std::array<std::pair<std::string_view,unsigned>,3>{{{"early",0},{"mid",2048},{"late",4032}}})
            for(bool hit:{true,false})for(unsigned i=0;i<256;++i){
                const auto target=std::uint64_t{predicates.at(2*(start+(i*29)%64)+(hit?0:1))}/7U;
                if(label=="early")require(target>=p.first_group&&target-p.first_group<64,"actual early raw-route geometry");
                else require(target>=second_group,"actual mid/late directory-route geometry");
            }
        // Small exact observation before any class timer, not allocator/RSS.
        out<<"POLICY "<<(incoming?"OS":"SO")<<" "<<p.first_group<<" "<<p.bits.size()<<" "<<p.bits.capacity()<<" "
           <<p.entries.size()<<" "<<p.entries.capacity()<<" "<<p.counts.size()<<" "<<p.counts.capacity()<<" "
           <<second_group<<" "<<second_rank<<"\n";
    }
};
}
namespace {
struct Raw {std::string s,p,o;};
struct Fixture {
    Graph graph;
    std::vector<Triple> unique;
    std::vector<Id> predicates;
    Fixture(Graph g,std::vector<Triple> rows,std::vector<Id> ps)
        :graph(std::move(g)),unique(std::move(rows)),predicates(std::move(ps)){}
};
Fixture build(){
    constexpr unsigned N=16384;
    const auto p=[](unsigned i){return term("p",i);};
    std::vector<Raw> raw;std::ostringstream rdf;
    auto add=[&](std::string s,std::string pr,std::string o){
        rdf<<s<<" "<<pr<<" "<<o<<" .\n";raw.push_back({std::move(s),std::move(pr),std::move(o)});
    };
    // Intern all predicate IDs in order, including known misses.
    for(unsigned i=0;i<N;++i)add(term("seed-s"),p(i),term("seed-o"));
    // Actual high-degree compressed hubs and sorted count variation.
    for(unsigned i=0;i<8192;i+=2){
        add(term("hub"),p(i),term("target"));
        add(term("hub"),p(i),term("extra",i));
        if(i<32)add(term("hub"),p(i),term("small-overlap"));
    }
    for(unsigned i=1;i<8192;i+=2)add(term("odd-source"),p(i),term("odd-target"));
    for(unsigned i=0;i<16;++i)add(term("small-s"),p(i),term("small-o"));
    for(unsigned i=0;i<10;++i)add(term("sparse-s"),p(i*1700),term("sparse-o"));
    for(unsigned i=0;i<8192;++i)add(term("dense-s"),p(i),term("dense-o"));
    add(term("hub"),p(0),term("target")); // duplicate RDF row
    std::istringstream input(rdf.str());auto graph=Graph::build(input);std::set<Triple> unique;
    for(const auto& r:raw){Triple t{graph.lookup(r.s),graph.lookup(r.p),graph.lookup(r.o)};
        require(t[0]&&t[1]&&t[2],"fixture term");unique.insert(t);}
    require(!graph.on_disk()&&graph.size()==unique.size(),"resident unique fixture");
    std::vector<Id> predicates;predicates.reserve(N);
    for(unsigned i=0;i<N;++i){const auto id=graph.lookup(p(i));require(id!=0,"known predicate");predicates.push_back(id);}
    return Fixture(std::move(graph),{unique.begin(),unique.end()},std::move(predicates));
}
std::vector<Triple> oracle(const Fixture& f,Triple pattern){
    std::vector<Triple> out;for(const auto& t:f.unique)
        if((!pattern[0]||pattern[0]==t[0])&&(!pattern[1]||pattern[1]==t[1])&&(!pattern[2]||pattern[2]==t[2]))out.push_back(t);
    return out;
}
constexpr std::size_t degree_ops=256;
void degree(const Fixture& f,std::string name,Id endpoint,bool incoming,const std::array<unsigned,degree_ops>& indices,
            std::size_t samples){
    if(!selected(name))return;
    std::array<Id,degree_ops> ps{};std::array<std::uint64_t,degree_ops> want{},actual{};
    Fingerprint hash;std::size_t rows=0;
    for(std::size_t i=0;i<degree_ops;++i){
        ps[i]=f.predicates.at(indices[i]);
        want[i]=oracle(f,incoming?Triple{0,ps[i],endpoint}:Triple{endpoint,ps[i],0}).size();
        rows+=want[i];hash.number(want[i]);
    }
    auto run_batch=[&](){
        for(std::size_t i=0;i<degree_ops;++i)
            actual[i]=f.graph.eager_count(incoming?0:endpoint,ps[i],incoming?endpoint:0);
    };
    for(unsigned w=0;w<16;++w){run_batch();require(actual==want,"degree warm exact");}
    const auto& plan=schedule(name,samples);std::vector<std::uint64_t> ns;ns.reserve(plan.samples*plan.stride);std::uint64_t total=0;
    const auto class_start=Clock::now();
    for(std::size_t i=0;i<plan.samples*plan.stride;++i){auto start=Clock::now();run_batch();auto end=Clock::now();
        require(actual==want,"every timed degree batch exact");capture(ns,total,elapsed(start,end));}
    emit(name,"degree_batch",degree_ops,rows,hash.value,16,plan,total,bounded_ns(class_start,Clock::now()),ns);
}
void degree_classes(const Fixture& f,bool incoming){
    const auto dir=incoming?"OS_":"SO_";const auto hub=f.graph.lookup(term(incoming?"target":"hub"));
    triplebit::detail::PostingRankTestAccess::witness(f.graph,hub,incoming,true,true);
    for(const auto& [position,start]:std::array<std::pair<std::string_view,unsigned>,3>{{{"early",0},{"mid",2048},{"late",4032}}})
        for(bool hit:{true,false}){
            std::array<unsigned,degree_ops> probe{};
            for(unsigned i=0;i<degree_ops;++i)probe[i]=2*(start+(i*29)%64)+(hit?0:1);
            degree(f,std::string(dir)+std::string(position)+(hit?"_hit":"_miss"),hub,incoming,probe,4096);
        }
    for(std::string shape:{"small","sparse","dense"}){
        const auto endpoint=f.graph.lookup(term(shape+(incoming?"-o":"-s")));
        triplebit::detail::PostingRankTestAccess::witness(f.graph,endpoint,incoming,shape!="sparse",false);
        std::array<unsigned,degree_ops> probe{};
        for(unsigned i=0;i<degree_ops;++i){
            if(shape=="small")probe[i]=(i*11)%32;
            else if(shape=="sparse")probe[i]=(i%10)*1700+(i/10)%2;
            else probe[i]=(i%2?8192U:0U)+(i*1543)%8192;
        }
        degree(f,std::string(dir)+shape,endpoint,incoming,probe,2048);
    }
}
void cursor_class(const Fixture& f,std::string_view name,Triple pattern,std::size_t samples=1024){
    if(!selected(name))return;
    const auto expected=oracle(f,pattern);Graph::Cursor cursor;
    std::vector<Triple> actual;actual.reserve(expected.size());const auto capacity=actual.capacity();
    auto run_query=[&](){cursor.reset(f.graph,pattern,false);Triple t{};while(cursor.next(t))actual.push_back(t);};
    const auto exact=[&](){std::sort(actual.begin(),actual.end());require(actual==expected&&actual.capacity()==capacity,"exact cursor bag and capacity");};
    Fingerprint h;std::vector<std::array<std::string_view,3>> lexical;lexical.reserve(expected.size());
    for(const auto t:expected)lexical.push_back({f.graph.term(t[0]),f.graph.term(t[1]),f.graph.term(t[2])});
    std::sort(lexical.begin(),lexical.end());for(const auto& t:lexical)for(auto s:t)h.string(s);
    for(unsigned i=0;i<16;++i){actual.clear();run_query();exact();}
    const auto& plan=schedule(name,samples);std::vector<std::uint64_t> ns;ns.reserve(plan.samples*plan.stride);std::uint64_t total=0;
    const auto class_start=Clock::now();
    for(std::size_t i=0;i<plan.samples*plan.stride;++i){actual.clear();auto start=Clock::now();run_query();auto end=Clock::now();exact();capture(ns,total,elapsed(start,end));}
    emit(name,"cursor",1,expected.size(),h.value,16,plan,total,bounded_ns(class_start,Clock::now()),ns);
}
void enum_class(const Fixture& f,bool incoming){
    const auto name=incoming?"OS_enum":"SO_enum";if(!selected(name))return;
    const auto hub=f.graph.lookup(term(incoming?"target":"hub"));
    const auto expected_rows=oracle(f,incoming?Triple{0,0,hub}:Triple{hub,0,0});
    std::map<Id,std::uint64_t> counts;for(const auto t:expected_rows)++counts[t[1]];
    const Counts expected(counts.begin(),counts.end());
    std::vector<std::pair<std::string_view,std::uint64_t>> lexical;
    for(auto [id,count]:expected)lexical.emplace_back(f.graph.term(id),count);
    std::sort(lexical.begin(),lexical.end());Fingerprint h;
    for(auto [term,count]:lexical){h.string(term);h.number(count);}
    auto run=[&](){return f.graph.eager_predicate_counts(incoming?0:hub,incoming?hub:0,expected.size(),{});};
    for(unsigned i=0;i<16;++i)require(run()==expected,"enumeration warm exact");
    const auto& plan=schedule(name,1024);std::vector<std::uint64_t> ns;ns.reserve(plan.samples*plan.stride);std::uint64_t total=0;
    const auto class_start=Clock::now();
    for(std::size_t i=0;i<plan.samples*plan.stride;++i){auto start=Clock::now();const auto actual=run();auto end=Clock::now();
        require(actual==expected,"every enumeration exact sorted count bag");capture(ns,total,elapsed(start,end));}
    emit(name,"enum",1,expected.size(),h.value,16,plan,total,bounded_ns(class_start,Clock::now()),ns);
}
}
int main(int argc,char** argv){
    if(!prework_barrier())return 125;
    try{
        require(argc==2,"exact one fixed cohort");active_group=argv[1];require(active_group=="A"||active_group=="B","fixed cohort only");
        auto start=Clock::now();
        std::ostringstream out;receipt=&out;
        out<<"SPRC ADAPTIVE BUFFERED V1 "<<(enabled?"ON":"OFF")<<" "<<active_group<<"\n";
        const auto f=build();
        auto lookup=[&](const std::string& p){return f.graph.lookup(term(p));};
        const auto hub=lookup("hub"),target=lookup("target");
        triplebit::detail::PostingRankTestAccess::hub_policy(out,f.graph,hub,false,f.predicates);
        triplebit::detail::PostingRankTestAccess::hub_policy(out,f.graph,target,true,f.predicates);
        degree_classes(f,false);degree_classes(f,true);
        cursor_class(f,"overlap",{hub,0,target});
        cursor_class(f,"disjoint",{hub,0,lookup("odd-target")});
        cursor_class(f,"small_overlap",{hub,0,lookup("small-overlap")});
        cursor_class(f,"SO_variable",{hub,0,0});
        cursor_class(f,"OS_variable",{0,0,target});
        cursor_class(f,"small_variable",{lookup("small-s"),0,0});
        cursor_class(f,"sparse_variable",{lookup("sparse-s"),0,0});
        cursor_class(f,"full_scan_p",{0,f.predicates.at(0),0});
        enum_class(f,false);enum_class(f,true);
        const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
        std::size_t expected_classes=0,expected_calls=0;for(const auto& spec:long_plan)if(selected(spec.name)){++expected_classes;expected_calls+=spec.samples*spec.stride;}
        require(class_count==expected_classes&&call_count==expected_calls&&total_api<=total_class_wall&&total_class_wall<=static_cast<std::uint64_t>(wall)&&wall>0&&wall<180000000000LL,"exact complete whole-class receipt");
        out<<"DONE "<<class_count<<" "<<call_count<<" "<<total_api<<" "<<total_class_wall<<" "<<wall<<"\n";
        const auto body=out.str();require(body.size()+sizeof("B1_WORKLOAD_READY_V1\n")-1<=1048576,"absolute stdout cap");
        std::cout.write(body.data(),static_cast<std::streamsize>(body.size()));std::cout<<std::flush;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
