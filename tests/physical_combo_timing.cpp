// Source-only future clean V1a/b/c1 end-to-end helper. No native execution authorized.
// PHYS_ARCH_BUNDLE=0:A0, 1:A1, 2:B, 3:C. Four independent fixed binaries per mode.
#include <triplebit.hpp>
#include "query/parallel/query_workers.hpp"
#include "storage/ordered_probe_test.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cerrno>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <openssl/evp.h>
#include <iostream>
#include <map>
#include <memory>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>

#ifndef PHYS_ARCH_BUNDLE
#error exact bundle is required
#endif
static_assert(PHYS_ARCH_BUNDLE >= 0 && PHYS_ARCH_BUNDLE < 4);
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
#error DEFAULT feature stack only
#endif
#ifdef PHYS_ARCH_DIAGNOSTIC_ONLY
#if !defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || !defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || !defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS)
#error all diagnostic-only hooks uniformly required
#endif
#include "query/basic_root_test.hpp"
#include "query/aggregate_producer_test.hpp"
#else
#if defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS)
#error no diagnostic hooks in measured helper
#endif
#endif

using triplebit::Store;
using triplebit::Query;
using Strategy=triplebit::QueryPlan::Strategy;
using Row=std::vector<std::string>;
using Bag=std::vector<Row>;
constexpr unsigned warmups=16, frame_count=256;
constexpr unsigned bundle=PHYS_ARCH_BUNDLE;
constexpr std::array<unsigned,2> a0{98304,98304};
constexpr std::array<unsigned,4> a1{49152,49152,49152,49152};
constexpr std::array<unsigned,11> b{256,256,256,128,128,128,2048,512,256,256,512};
constexpr std::array<unsigned,6> c{65536,1024,256,128,64,128};
void need(bool yes,const char* why){if(!yes)throw std::runtime_error(why);}
unsigned count(){if constexpr(bundle==0)return a0.size();else if constexpr(bundle==1)return a1.size();else if constexpr(bundle==2)return b.size();else return c.size();}
unsigned samples(unsigned n){if constexpr(bundle==0)return a0.at(n);else if constexpr(bundle==1)return a1.at(n);else if constexpr(bundle==2)return b.at(n);else return c.at(n);}
std::string I(std::string_view name){return "<urn:phys:"+std::string(name)+">";}
std::string T(std::string_view kind,unsigned n){auto d=std::to_string(n);need(d.size()<=6,"IRI fixed width");return I(std::string(kind)+std::string(6-d.size(),'0')+d);}
std::string triple(const std::string&s,const std::string&p,const std::string&o){return s+" "+p+" "+o+" .\n";}
std::string integer(std::uint64_t v){return "\""+std::to_string(v)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
Store build(const std::string& text){std::istringstream in(text);return Store::build(in);}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
std::uint64_t fnv(std::string_view s,std::uint64_t h=14695981039346656037ULL){for(unsigned char x:s){h^=x;h*=1099511628211ULL;}return h;}
std::uint64_t bag_hash(Bag rows,bool ordered){if(!ordered)std::sort(rows.begin(),rows.end());auto h=14695981039346656037ULL;for(const auto&r:rows){for(const auto&t:r){h=fnv(t,h);h=fnv(std::string_view("\0",1),h);}h=fnv(std::string_view("\xff",1),h);}return h;}
struct Temp{
    std::filesystem::path path;
    Temp(){if constexpr(bundle>=2){path=std::filesystem::temp_directory_path()/("triplebit-physical-combo-"+std::to_string(::getpid()));need(std::filesystem::create_directory(path),"fresh scratch");}}
    ~Temp(){if constexpr(bundle>=2){std::error_code ec;std::filesystem::remove_all(path,ec);}}
};
static bool prework_barrier() noexcept {
    constexpr char ready[]="B1_WORKLOAD_READY_V1\n";unsigned char grant=0,extra=0;ssize_t k;
    do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);if(k!=0)return false;
    do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
    do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);if(k!=1||grant!='G')return false;
    do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);return k==0;
}

// Exact expected bag (including multiplicity); no engine used as truth.
struct Verify {
    Bag expected, out;
    std::map<Row,std::pair<std::size_t,std::size_t>> counts;
    std::vector<std::size_t> seen;
    bool ordered;
    std::size_t used=0,width=0;
    Verify(Bag want,bool ord):expected(std::move(want)),out(expected.size()),ordered(ord){
        if(!expected.empty())width=expected.front().size();
        for(const auto&r:expected){
            need(r.size()==width,"exact expected uniform width");
            auto v=counts.try_emplace(r,std::make_pair(counts.size(),std::size_t{0}));
            ++v.first->second.second;
        }
        for(auto&r:out)r.resize(width);
        seen.resize(counts.size());
    }
    void clear(){used=0;}
    void emit(const Store::Row&r){need(used<out.size()&&r.size()==width,"bounded materialized callback");auto& row=out[used++];for(std::size_t i=0;i<width;++i)row[i]=r[i];}
    void check(){
        need(used==expected.size(),"exact output multiplicity/cardinality");
        if(ordered){need(out==expected,"exact ordered lexical output");return;}
        std::fill(seen.begin(),seen.end(),0);
        for(const auto&r:out){auto it=counts.find(r);need(it!=counts.end()&&++seen[it->second.first]<=it->second.second,"unexpected/duplicate beyond exact multiplicity");}
        for(const auto&[r,slot]:counts){(void)r;need(seen[slot.first]==slot.second,"missing lexical binding");}
    }
};

// Exact snapshot family digest outside timer, including WAL/descriptor
// sidecars. No path dependent bytes: sort local leaf names. Reject other
// file types and bounded volume. Digest is also checked after each class.
std::string family_sha(const std::filesystem::path& dir){
    if constexpr(bundle<2){need(dir.empty(),"resident family must be empty");return "-";}
    else {
    if(dir.empty())return "-";
    std::vector<std::filesystem::path> files;
    std::uintmax_t total=0;
    for(const auto& item:std::filesystem::directory_iterator(dir)){
        need(item.symlink_status().type()==std::filesystem::file_type::regular,"exact regular snapshot family");
        const auto n=item.file_size();need(n<=64*1024*1024&&total<=64*1024*1024-n,"bounded snapshot family");
        total+=n;files.push_back(item.path());
    }
    need(!files.empty()&&files.size()<=64,"bounded snapshot files");std::sort(files.begin(),files.end());
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> ctx(EVP_MD_CTX_new(),EVP_MD_CTX_free);
    need(bool(ctx)&&EVP_DigestInit_ex(ctx.get(),EVP_sha256(),nullptr)==1,"snapshot SHA256 setup");
    auto feed=[&](const char* x,std::size_t n){need(EVP_DigestUpdate(ctx.get(),x,n)==1,"snapshot hash");};
    std::array<char,65536> buf{};const char nul=0;
    for(const auto& path:files){
        const auto name=path.filename().string(),sz=std::to_string(std::filesystem::file_size(path));
        feed(name.data(),name.size());feed(&nul,1);feed(sz.data(),sz.size());feed(&nul,1);
        std::ifstream in(path,std::ios::binary);need(bool(in),"snapshot bytes");
        std::uintmax_t consumed=0;
        while(in){in.read(buf.data(),buf.size());const auto n=in.gcount();if(n>0){feed(buf.data(),static_cast<std::size_t>(n));consumed+=n;}}
        need(in.eof()&&consumed==std::filesystem::file_size(path),"complete stable snapshot bytes");
    }
    std::array<unsigned char,32> hash{};unsigned size=0;
    need(EVP_DigestFinal_ex(ctx.get(),hash.data(),&size)==1&&size==hash.size(),"exact snapshot SHA256");
    constexpr char digits[]="0123456789abcdef";std::string result;
    for(auto x:hash){result.push_back(digits[x>>4]);result.push_back(digits[x&15]);}return result;
    }
}

// B8/B9 same graph except exact WAL insertion; ordered slice oracle independent.
struct Late{std::string nt;Bag all;};
Late late(){Late x;const auto seed=I("seed"),target=I("target"),hub=I("hub");
    for(unsigned i=0;i<5120;++i){
        if(i<1024&&i%7==0)continue;
        const auto key=T("k",i);
        if(i==1){for(unsigned j=0;j<1300;++j){const auto v=T("v",10000+j);x.nt+=triple(key,target,v);x.all.push_back({key,v});}}
        else {const auto v=T("v",i);x.nt+=triple(key,target,v);if(i<1024)x.all.push_back({key,v});}
    }
    for(unsigned i=0;i<1024;++i)x.nt+=triple(T("k",i),seed,hub);
    std::sort(x.all.begin(),x.all.end());need(x.all.size()==2176,"independent late witness cardinality");return x;
}
Bag slice(const Bag& rows,std::size_t first,std::size_t n){need(first+n<=rows.size(),"exact bounded slice");return Bag(rows.begin()+first,rows.begin()+first+n);}

// Aggregate producer enum codes identical to reviewed private header; no
// dependency on diagnostic header in no-hook build. -1 means not required.
struct Fixture {
    Store store;std::string data,query,mutation;std::filesystem::path family;
    Bag want;bool ordered=false,ask=false,saturated=false;bool truth=false;
    unsigned requested=1,workers=1;
    Strategy intended=Strategy::SerialScan,actual=Strategy::SerialScan;
    int producer=-1,producer_actual=-1,pair=-1;
    std::optional<std::uint64_t> scans,groups,input;
};
Fixture basic_fixture(unsigned cls,const Temp& tmp){
    Fixture f;const auto p=I("p"),q=I("q"),r=I("r"),a=I("a"),bb=I("b");
    auto select=[&](std::string vars,std::string body){return "SELECT "+vars+" WHERE { "+body+" }";};
    auto BGP=[&](std::string s,std::string pred,std::string o){return s+" "+pred+" "+o+" . ";};
    if constexpr(bundle<2){
        f.data=triple(a,p,bb)+triple(bb,p,bb)+triple(bb,q,a);
        if constexpr(bundle==0){
            f.query=select("?o",BGP(cls==0?I("missing"):a,p,"?o"))+(cls==1?" LIMIT 0":"");
            f.intended=f.actual=Strategy::Empty;f.workers=0;
        }else{
            if(cls==0){f.query="SELECT * WHERE { }";f.want={{}};f.intended=f.actual=Strategy::Identity;}
            else if(cls==1){f.query=select("?o",BGP(a,p,"?o"));f.want={{bb}};}
            else if(cls==2){f.query=select("?pred",BGP(bb,"?pred",a));f.want={{q}};}
            else {f.query="ASK WHERE { "+BGP("?x",p,"?x")+" }";f.ask=true;f.truth=true;f.requested=2;}
        }
        f.store=build(f.data);return f;
    }
    if constexpr(bundle==2){
        if(cls<=2){
            for(unsigned i=0;i<16384;++i){auto s=T("s",i),o=T("o",i);f.data+=triple(s,p,o);if(i<(cls==0?1023:1024))f.want.push_back({s,o});}
            f.query=select("?s ?o",BGP("?s",p,"?o"))+" LIMIT "+std::to_string(f.want.size());f.ordered=true;f.requested=2;
            if(cls!=0){f.intended=Strategy::ParallelScan;f.actual=cls==1?Strategy::ParallelScan:Strategy::SerialScan;f.workers=cls==1?2:1;f.saturated=cls==2;}
        }else if(cls<=6){
            const unsigned left=cls==6?64:4096,right=cls==6?2048:4096;
            for(unsigned i=0;i<left;++i){f.data+=triple(T("s",i),p,T("x",i));f.want.push_back({T("s",i),T("o",i)});}
            for(unsigned i=0;i<right;++i)f.data+=triple(T("x",i),q,T("o",i));
            f.query=select("?s ?o",BGP("?s",p,"?x")+BGP("?x",q,"?o"));
            if(cls==3||cls==4){f.requested=2;f.intended=Strategy::ParallelJoin;f.actual=cls==3?Strategy::ParallelJoin:Strategy::MergeJoin;f.workers=cls==3?2:1;f.saturated=cls==4;}
            else f.intended=f.actual=cls==5?Strategy::MergeJoin:Strategy::IndexedJoin;
        }else if(cls==7){
            for(unsigned i=0;i<512;++i){f.data+=triple(T("s",i),p,T("x",i))+triple(T("x",i),q,T("y",i))+triple(T("y",i),r,T("o",i));f.want.push_back({T("s",i),T("o",i)});}
            f.query=select("?s ?o",BGP("?s",p,"?x")+BGP("?x",q,"?y")+BGP("?y",r,"?o"));f.intended=f.actual=Strategy::SemiJoin;
        }else if(cls==8||cls==9){
            auto x=late();f.data=std::move(x.nt);f.query=select("?k ?v",BGP("?k",I("seed"),I("hub"))+BGP("?k",I("target"),"?v"))+" ORDER BY ?k ?v LIMIT 17 OFFSET 1021";
            f.family=tmp.path/std::to_string(cls);need(std::filesystem::create_directory(f.family),"fresh snapshot family");auto path=f.family/"state.tb";build(f.data).save(path);need(Store::analyze(path)==2,"exact analyzed pair predicates");
            auto old=Store::open_disk(path,8*1024*1024);const auto wanted=slice(x.all,1021,17);
            auto verify_old=[&]{Verify o(wanted,true);old.select(parse(f.query),[&](const auto& row){o.emit(row);});o.check();};verify_old();
            if(cls==9){
                f.mutation=triple(T("k",0),I("target"),I("v-new"));std::istringstream ins(f.mutation),del("");
                const auto changes=Store::update_snapshot(path,del,ins,8*1024*1024);need(changes.inserted==1&&!changes.deleted,"exact live WAL insertion");
                x.all.push_back({T("k",0),I("v-new")});std::sort(x.all.begin(),x.all.end());verify_old();
                f.store=Store::open_disk(path,8*1024*1024);
            }else f.store=old;
            f.want=slice(x.all,1021,17);f.ordered=true;f.intended=f.actual=Strategy::Algebra;f.pair=cls==8?1:0;return f;
        }else{
            const auto opt=I("opt");for(unsigned i=0;i<256;++i){auto s=T("r",i),v=T("v",i),w=T("w",i),z=T("z",i);f.data+=triple(s,p,v)+triple(s,p,w)+triple(v,q,z)+triple(w,q,z)+triple(v,opt,I("defined"));if(i>=7&&i<26)f.want.push_back({s});}
            const auto bgp=BGP("?s",p,"?x")+BGP("?x",q,"?z");
            f.query=select("DISTINCT ?s","{ "+bgp+" OPTIONAL { "+BGP("?x",opt,"?v")+"} } UNION { "+bgp+"}")+" ORDER BY ?s LIMIT 19 OFFSET 7";
            f.ordered=true;f.intended=f.actual=Strategy::Algebra;
        }
        f.store=build(f.data);return f;
    }
    if constexpr(bundle==3){
        f.intended=f.actual=Strategy::Algebra;
        if(cls==0||cls==5){
            for(unsigned i=0;i<16384;++i)f.data+=triple(T("s",i),p,T("o",i));
            if(cls==0){f.query=select("(COUNT(*) AS ?n) (COUNT(?absent) AS ?u)",BGP("?s",p,"?o"));f.want={{integer(16384),integer(0)}};f.producer=f.producer_actual=1;f.scans=0;}
            else {f.query=select("(COUNT(DISTINCT ?o) AS ?n)",BGP("?s",p,"?o"));f.want={{integer(16384)}};f.producer=f.producer_actual=0;}
        }else if(cls==1){
            for(unsigned i=0;i<32768;++i){auto s=T("s",i);f.data+=triple(s,p,i%4?I("other"):s);}
            f.data+=triple(p,p,p);
            f.query=select("(COUNT(*) AS ?n) (COUNT(?x) AS ?b) (COUNT(?absent) AS ?u)",BGP("?x",p,"?x"));f.want={{integer(8193),integer(8193),integer(0)}};f.producer=f.producer_actual=2;f.scans=32769;f.requested=f.workers=2;
        }else if(cls==2){
            for(unsigned i=0;i<4096;++i){auto h=T("h",i);for(unsigned j=0;j<4;++j)f.data+=triple(h,p,T("a",i*4+j));for(unsigned j=0;j<3;++j)f.data+=triple(h,q,T("b",i*3+j));}
            f.query=select("(COUNT(*) AS ?n)",BGP("?h",p,"?a")+BGP("?h",q,"?b"));f.want={{integer(49152)}};f.producer=f.producer_actual=3;
        }else{
            for(unsigned i=0;i<9000;++i)f.data+=triple(T("s",i),p,I("target"));
            f.input=9000;f.producer=4;
            if(cls==3){f.query=select("?o (COUNT(?s) AS ?n)",BGP("?s",p,"?o"))+" GROUP BY ?o";f.want={{I("target"),integer(9000)}};f.groups=1;f.producer_actual=5;}
            else {f.query=select("?s (COUNT(?o) AS ?n)",BGP("?s",p,"?o"))+" GROUP BY ?s ORDER BY ?s";for(unsigned i=0;i<9000;++i)f.want.push_back({T("s",i),integer(1)});f.groups=9000;f.ordered=true;f.producer_actual=0;}
            f.family=tmp.path/std::to_string(cls);need(std::filesystem::create_directory(f.family),"fresh snapshot family");auto path=f.family/"state.tb";build(f.data).save(path);f.store=Store::open_disk(path,1024*1024);return f;
        }
        f.store=build(f.data);return f;
    }
    throw std::logic_error("unknown bundle");
}
#ifdef PHYS_ARCH_DIAGNOSTIC_ONLY
using RS=triplebit::detail::BasicRootStage;using RO=triplebit::detail::BasicRootObservation;
using PS=triplebit::detail::OrderedProbeStage;using AS=triplebit::detail::AggregateProducerStage;using AK=triplebit::detail::AggregateProducerKind;
thread_local unsigned ordered_pairs=0;thread_local std::vector<std::pair<unsigned,unsigned>> producers;
thread_local std::array<std::uint64_t,12> root_counts{};
thread_local RO dispatched{};
struct Diagnostic {
    decltype(triplebit::detail::basic_root_observer) old_root;
    decltype(triplebit::detail::ordered_probe_test_hook) old_pair;
    decltype(triplebit::detail::aggregate_producer_test_hook) old_aggregate;
    explicit Diagnostic(bool aggregate):old_root(triplebit::detail::basic_root_observer),old_pair(triplebit::detail::ordered_probe_test_hook),old_aggregate(triplebit::detail::aggregate_producer_test_hook){
        ordered_pairs=0;producers.clear();root_counts.fill(0);dispatched={};
        triplebit::detail::basic_root_observer=[](const RO& e){
            auto& n=root_counts.at(unsigned(e.stage));need(n<1000000,"bounded root event tally");++n;
            if(e.stage==RS::Dispatch)dispatched=e;
        };
        triplebit::detail::ordered_probe_test_hook=[](PS stage){if(stage==PS::Pair)++ordered_pairs;};
        if(aggregate)triplebit::detail::aggregate_producer_test_hook=[](AS stage,AK kind){need(producers.size()<64,"bounded actual producer events");producers.emplace_back(unsigned(stage),unsigned(kind));};
    }
    ~Diagnostic(){triplebit::detail::basic_root_observer=old_root;triplebit::detail::ordered_probe_test_hook=old_pair;triplebit::detail::aggregate_producer_test_hook=old_aggregate;}
};
void verify_roots(const Fixture& f,bool unprofiled){
    auto get=[](RS stage){return root_counts.at(unsigned(stage));};
    if(f.actual==Strategy::Algebra){need(get(RS::AlgebraBarrier)>0,"actual algebra scope barrier");return;}
    for(const auto k:{RS::Planned,RS::ReserveRequest,RS::Bound,RS::Dispatch})need(get(k)==1,"one actual root plan/bind/dispatch");
    need(dispatched.intended==f.intended&&dispatched.actual==f.actual&&dispatched.actual_workers==f.workers,"exact consumed root descriptor");
    if(unprofiled)need(get(RS::Describe)==0&&get(RS::ExplainEstimate)==0,"no hidden explanation work in ordinary query");
}
#else
// Existing original ordered-probe hook only in a preclock admission profile.
// No new test macro, hook unset/restored before warmup and measured execution.
thread_local unsigned preclock_pairs=0;
struct PreclockPair {
    decltype(triplebit::detail::ordered_probe_test_hook) old;
    explicit PreclockPair(bool enabled):old(triplebit::detail::ordered_probe_test_hook){
        need(old==nullptr,"no preexisting timed hook");preclock_pairs=0;
        if(enabled)triplebit::detail::ordered_probe_test_hook=[](auto stage){if(stage==triplebit::detail::OrderedProbeStage::Pair)++preclock_pairs;};
    }
    ~PreclockPair(){triplebit::detail::ordered_probe_test_hook=old;}
};
#endif
void verify_profile(const Fixture& f,const Query& q,Verify& v){
#ifdef PHYS_ARCH_DIAGNOSTIC_ONLY
    Diagnostic trace(f.producer>=0);
#else
    PreclockPair trace(f.pair>=0);
#endif
    v.clear();
    const auto profile=f.store.profile_runtime(q,[&](const Store::Row& row){v.emit(row);},f.requested);
    if(!f.ask)v.check();
    need(profile.actual_strategy==f.actual&&profile.plan.strategy==f.intended&&profile.workers==f.workers,"exact actual/intended root and worker count, no forced route");
    if(f.scans)need(profile.algebra.scans.rows==*f.scans,"exact actual aggregate scan rows");
    if(f.groups)need(profile.algebra.aggregate_groups==*f.groups,"exact group count");
    if(f.input)need(profile.algebra.aggregate_input_rows==*f.input,"exact aggregate logical input");
    if(f.producer>=0){
        constexpr std::array<std::string_view,5> labels{"","eager-index-count","count-id-scan","factorized-star-count","bounded-group-id-count"};
        std::vector<std::string> found;for(const auto& label:profile.plan.operators)for(unsigned i=1;i<labels.size();++i)if(label==labels[i])found.push_back(label);
        need(found==(f.producer?std::vector<std::string>{std::string(labels.at(f.producer))}:std::vector<std::string>{}),"exact intended producer label");
        if(f.producer_actual==5)need(profile.algebra.group_spill_runs==0,"complete bounded ID group");
        if(f.producer==2)need(profile.algebra.count_batches==513,"exact count chunk batches");
    }
#ifdef PHYS_ARCH_DIAGNOSTIC_ONLY
    verify_roots(f,false);
    if(f.pair>=0)need(ordered_pairs==unsigned(f.pair),"actual composed ordered-pair admission/fallback; fail closed if unreachable");
    if(f.producer>=0){
        std::vector<std::pair<unsigned,unsigned>> want{{unsigned(AS::Selected),unsigned(f.producer)}};
        if(f.producer==4){want.emplace_back(unsigned(AS::Trial),4);if(f.producer_actual==0)want.emplace_back(unsigned(AS::PreOutputFallback),4);}
        want.emplace_back(unsigned(AS::Actual),unsigned(f.producer_actual));need(producers==want,"exact actual producer and bounded fallback order");
    }
    std::cout<<"DIAG "<<unsigned(f.intended)<<' '<<unsigned(f.actual)<<' '<<f.workers<<' '<<ordered_pairs<<' '<<f.producer<<' '<<f.producer_actual<<' '<<profile.output_rows<<' '<<profile.algebra.scans.rows<<' '<<profile.algebra.aggregate_groups<<'\n';
#else
    if(f.pair>=0)need(preclock_pairs==unsigned(f.pair),"actual no-hook preclock pair admission/fallback; refuse timing if not proven");
#endif
}
// Separate cancellation proof before timing. Never time a failed request.
void cancel_checks(){
    const auto a=I("a"),p=I("p"),bb=I("b");auto store=build(triple(a,p,bb)+triple(bb,p,bb));
    const auto q=parse("SELECT ?o WHERE { ?s "+p+" ?o }");
    auto test=[&](bool before){std::stop_source stop;if(before)stop.request_stop();unsigned emitted=0;bool cancelled=false;
        try{store.select_parallel(q,[&](const Store::Row&){++emitted;stop.request_stop();},1,stop.get_token());}
        catch(const std::runtime_error&e){cancelled=std::string_view(e.what())=="query cancelled";}
        need(cancelled&&emitted==unsigned(!before),"exact cancellation before or after first emit");};test(true);test(false);
    need(!store.ask(parse("ASK WHERE { "+a+" "+p+" "+a+" }")),"exact known ASK miss");
}
void run_class(unsigned cls,const Temp& tmp,unsigned cap){
    auto f=basic_fixture(cls,tmp);const auto q=parse(f.query);Verify verify(f.want,f.ordered);
    std::unique_ptr<triplebit::detail::QueryWorkers> occupied;
    if(f.saturated){occupied=std::make_unique<triplebit::detail::QueryWorkers>(cap);need(occupied->size()==cap,"actual full worker reservation");}
    verify_profile(f,q,verify);
    const auto snapshot_sha=family_sha(f.family);
    bool actual_ask=false;
    auto exec=[&]{if(f.ask){actual_ask=f.store.ask_parallel(q,f.requested);}else f.store.select_parallel(q,[&](const Store::Row& row){verify.emit(row);},f.requested);};
    auto check=[&]{if(f.ask)need(actual_ask==f.truth,"exact ASK result");else verify.check();};
    // CLASS exact fingerprint of raw fixture bytes, mutation, query and
    // complete independent expected result (full check every native call).
    // mode and worker capacity are bound by independent provider/arm proof.
    const auto count=samples(cls);
    std::cout<<"CLASS "<<cls<<' '<<count<<' '<<warmups<<' '<<f.want.size()<<' '<<unsigned(f.ask)<<' '<<unsigned(f.truth)<<' '<<unsigned(f.ordered)<<' '<<fnv(f.data)<<' '<<fnv(f.mutation)<<' '<<fnv(f.query)<<' '<<bag_hash(f.want,f.ordered)<<' '<<snapshot_sha<<'\n'<<std::flush;
#ifdef PHYS_ARCH_DIAGNOSTIC_ONLY
    {Diagnostic trace(f.producer>=0);verify.clear();exec();check();verify_roots(f,true);if(f.pair>=0)need(ordered_pairs==unsigned(f.pair),"ordinary actual composed ordered pair");}
    need(snapshot_sha==family_sha(f.family),"immutable snapshot family");return;
#else
    need(triplebit::detail::ordered_probe_test_hook==nullptr,"preclock hook cleared before timing");
    std::vector<std::uint64_t> ns(count);
    for(unsigned i=0;i<warmups+count;++i){verify.clear();
        const auto start=std::chrono::steady_clock::now();exec();const auto end=std::chrono::steady_clock::now();
        check();if(i<warmups)continue;
        const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
        need(elapsed>0&&elapsed<10000000000LL,"finite positive sample");ns[i-warmups]=elapsed;
    }
    need(snapshot_sha==family_sha(f.family),"immutable snapshot family");
    for(unsigned offset=0;offset<count;offset+=frame_count){
        const auto used=std::min(frame_count,count-offset);std::array<char,frame_count*5> packed{};std::size_t size=0;
        for(unsigned k=0;k<used;++k){auto x=ns[offset+k];do{const auto byte=static_cast<unsigned char>(x&0x7f);x>>=7;need(size<packed.size(),"canonical wire cap");packed[size++]=static_cast<char>(byte|(x?0x80:0));}while(x);}
        std::cout<<"TIMES "<<cls<<' '<<offset<<' '<<used<<' '<<size<<'\n';std::cout.write(packed.data(),static_cast<std::streamsize>(size));std::cout<<'\n';
    }
    std::cout<<std::flush;need(bool(std::cout),"exact raw class receipt");
#endif
}
int main(){
    if(!prework_barrier())return 2;
    try{
        const auto cap=triplebit::detail::query_worker_limit();need(cap>=2&&cap<=8,"actual safe worker capacity 2..8");
        Temp temp;cancel_checks();
#ifdef PHYS_ARCH_DIAGNOSTIC_ONLY
        std::cout<<"SCOPE PHYSICAL-COMBO-DIAGNOSTIC-V1 "<<bundle<<' '<<cap<<"\n";
#else
        std::cout<<"SCOPE PHYSICAL-COMBO-LEB128-V1 "<<bundle<<' '<<cap<<"\n";
#endif
        unsigned total=0;for(unsigned cls=0;cls<count();++cls){run_class(cls,temp,cap);total+=samples(cls);}
        std::cout<<"DONE "<<bundle<<' '<<count()<<' '<<total<<"\n";return std::cout?0:2;
    }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
}
