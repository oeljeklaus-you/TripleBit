// Static focused MJS correctness fixture. Not a benchmark.
#include <triplebit.hpp>
#include "storage/merge_skip_test.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <map>
#include <random>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

using Store=triplebit::Store;
using Query=triplebit::Query;
using Stage=triplebit::detail::MergeSkipStage;
using Rows=std::vector<std::vector<std::string>>;
using RowsByKey=std::map<unsigned,std::vector<std::string>>;
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_MERGE_SKIP
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
#ifndef TRIPLEBIT_MERGE_SKIP_WORK_COUNTERS
#error "Focused MJS test requires diagnostic hooks in all linked translation units"
#endif
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string key(unsigned n){std::ostringstream o;o<<"<urn:k"<<std::setw(8)<<std::setfill('0')<<n<<'>';return o.str();}
std::string value(char c,unsigned n){std::ostringstream o;o<<"<urn:"<<c<<std::setw(8)<<std::setfill('0')<<n<<'>';return o.str();}
Query parse(const std::string& q){std::istringstream i(q);return triplebit::parse_query(i);}
struct CursorWork {
    std::size_t advances=0,attempts=0,headers=0,anchors=0,jumps=0,skipped=0,cooldowns=0;
    std::size_t cooldown_at=0;
    bool has_cooldown=false;
};
thread_local std::map<const void*,CursorWork> work;
thread_local std::stop_source* stop_hook=nullptr;
thread_local Stage stop_stage=Stage::AnchorProbe;
thread_local bool cancel_fired=false;
void hook(const void* ptr,Stage stage,std::size_t count){
    auto& x=work[ptr];
    switch(stage){
        case Stage::Advance: ++x.advances; break;
        case Stage::Attempt:
            require(x.advances>=32,"32 successful row advances before an attempt");
            if(x.has_cooldown){require(x.advances-x.cooldown_at>=4096,"4096 actual advance cooldown");x.has_cooldown=false;}
            ++x.attempts;break;
        case Stage::HeaderProbe:++x.headers;break;
        case Stage::AnchorProbe:++x.anchors;break;
        case Stage::Jump:require(count>0,"strict unread row skip");++x.jumps;x.skipped+=count;break;
        case Stage::Cooldown:require(count==4096,"exact cooldown");++x.cooldowns;x.cooldown_at=x.advances;x.has_cooldown=true;break;
    }
    if(stop_hook&&!cancel_fired&&stage==stop_stage){cancel_fired=true;stop_hook->request_stop();}
}
struct Hook {
    decltype(triplebit::detail::merge_skip_test_hook) old;
    Hook():old(triplebit::detail::merge_skip_test_hook){work.clear();cancel_fired=false;triplebit::detail::merge_skip_test_hook=hook;}
    ~Hook(){triplebit::detail::merge_skip_test_hook=old;stop_hook=nullptr;}
};
CursorWork total(){
    CursorWork t;
    for(const auto& [ptr,x]:work){(void)ptr;t.advances+=x.advances;t.attempts+=x.attempts;t.headers+=x.headers;t.anchors+=x.anchors;t.jumps+=x.jumps;t.skipped+=x.skipped;t.cooldowns+=x.cooldowns;}
    return t;
}
struct Fixture {
    RowsByKey p,q;
    unsigned max_key=0;
    bool incoming=false;
    void add(unsigned k,unsigned p_count,unsigned q_count){
        max_key=std::max(max_key,k);
        for(unsigned v=0;v<p_count;++v)p[k].push_back(value('p',v));
        for(unsigned v=0;v<q_count;++v)q[k].push_back(value('q',v));
    }
    std::size_t row_count()const{std::size_t n=0;for(const auto& [k,v]:p){(void)k;n+=v.size();}for(const auto& [k,v]:q){(void)k;n+=v.size();}return n;}
    Store build()const{
        std::ostringstream s;
        // Preserve dictionary insertion order independent of physical direction.
        // This unrelated predicate is never scanned by the tested BGP.
        for(unsigned i=1;i<=max_key;++i)s<<"<urn:seed> <urn:order> "<<key(i)<<" .\n";
        const auto emit=[&](const RowsByKey& rows,const char* pred){
            for(const auto& [k,vals]:rows)for(const auto& v:vals){
                if(incoming)s<<v<<' '<<pred<<' '<<key(k)<<" .\n";
                else s<<key(k)<<' '<<pred<<' '<<v<<" .\n";
            }
        };
        emit(p,"<urn:p>");emit(q,"<urn:q>");
        std::istringstream i(s.str());return Store::build(i);
    }
    std::string bgp()const {
        return incoming?"?a <urn:p> ?k . ?b <urn:q> ?k":"?k <urn:p> ?a . ?k <urn:q> ?b";
    }
    Rows keys(std::size_t offset=0,std::size_t limit=0,bool distinct=false)const{
        Rows out;
        for(const auto& [k,vals]:p){
            const auto it=q.find(k);if(it==q.end())continue;
            const auto n=distinct?1:vals.size()*it->second.size();
            for(std::size_t j=0;j<n;++j){
                if(offset){--offset;continue;}
                out.push_back({key(k)});
                if(limit&&out.size()==limit)return out;
            }
        }
        return out;
    }
    Rows full_bag()const{
        Rows out;
        for(const auto& [k,v]:p){auto it=q.find(k);if(it==q.end())continue;for(auto& a:v)for(auto& b:it->second)out.push_back({key(k),a,b});}
        std::sort(out.begin(),out.end());return out;
    }
};
std::pair<triplebit::QueryProfile,Rows> run(const Store& store,const std::string& query,bool force=true){
    Rows out;auto emit=[&](const Store::Row& row){out.emplace_back(row.begin(),row.end());};
    auto q=parse(query);
    auto p=force?store.profile_join(q,Store::JoinAlgorithm::Merge,emit):store.profile_runtime(q,emit);
    return {p,out};
}
Fixture gap_case(bool incoming){
    Fixture f;f.incoming=incoming;
    // Equal cardinality, disjoint alternating 512-key runs with small exact
    // intersection. Both normal and explicit MergeJoin should select the
    // same orientation. Last shared key forces full cursor consumption.
    for(unsigned k=1;k<=8192;++k){
        const bool left=((k-1)/512)%2==0;
        const bool common=k%512==0;
        f.add(k,left||common?1:0,!left||common?1:0);
    }
    return f;
}
void positive(bool incoming){
    auto f=gap_case(incoming);auto store=f.build();
    for(bool force:{false,true}){
        Hook h;
        auto [p,rows]=run(store,"SELECT ?k { "+f.bgp()+" }",force);
        require(p.actual_strategy==triplebit::QueryPlan::Strategy::MergeJoin,"actual eligible merge strategy");
        require(rows==f.keys(),"exact sorted projected key multiset and order");
        const auto t=total();const auto physical=p.patterns[0].merge.rows+p.patterns[1].merge.rows;
        if(enabled){
            require(t.jumps>0&&t.skipped>0&&t.attempts>0,"actual MJS witness");
            require(t.advances==physical&&physical+t.skipped==f.row_count(),"exact real next rows + bypassed rows");
            require(t.headers>=t.attempts,"actual header probes");
        }else require(t.attempts==0&&t.skipped==0&&physical==f.row_count(),"legacy exact complete physical scan");
        std::cout<<"gap "<<incoming<<" "<<force<<" "<<rows.size()<<" rows\n";
    }
    {
        Hook h;
        auto [p,rows]=run(store,"SELECT ?k ?a ?b { "+f.bgp()+" }");
        std::sort(rows.begin(),rows.end());require(rows==f.full_bag(),"independent full RDF tuple bag");
    }
    {
        Hook h;
        auto [p,rows]=run(store,"SELECT DISTINCT ?k { "+f.bgp()+" } LIMIT 4 OFFSET 2");
        require(rows==f.keys(2,4,true),"exact DISTINCT/OFFSET/LIMIT");
    }
    {
        Hook h;
        auto q=parse("ASK { "+f.bgp()+" }");auto p=store.profile_join(q,Store::JoinAlgorithm::Merge,[](const Store::Row&){});
        require(p.output_rows==1,"exact ASK first witness");
    }
    for(auto stage:{Stage::HeaderProbe,Stage::AnchorProbe}){
        if(!enabled)break;
        Hook h; std::stop_source stop; stop_hook=&stop;stop_stage=stage;
        bool cancelled=false;std::size_t rows=0;
        try{store.profile_join(parse("SELECT ?k { "+f.bgp()+" }"),Store::JoinAlgorithm::Merge,[&](const Store::Row&){++rows;},stop.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
        require(cancel_fired&&cancelled&&rows==0,"pre-output cancellation inside header/anchor proof");
    }
}
void boundaries_and_streaming(bool incoming){
    Fixture f;f.incoming=incoming;
    // 1023 rows below key 2, then equal key2 straddles block and
    // restart boundaries. Key3 has both peer groups larger than cap2048.
    f.add(1,1023,0);f.add(2,1025,2);f.add(3,2050,2051);
    auto store=f.build();
    Hook h;
    auto [p,rows]=run(store,"SELECT ?k { "+f.bgp()+" } LIMIT 2069");
    require(rows==f.keys(0,2069),"exact duplicate boundary and streamed equal group prefix");
    require(p.merge_streamed_groups>0,"actual high-degree group streaming");
    if(enabled)require(total().skipped>0,"strict duplicate-preserving skip executed");
    // Callback-triggered stop while streaming a matched group. Discard
    // prior per-cursor diagnostic state before a fresh query can reuse an
    // address; the production cursor keeps no shared state.
    work.clear();
    std::stop_source stop;bool cancelled=false;std::size_t emitted=0;
    try{store.profile_join(parse("SELECT ?k { "+f.bgp()+" }"),Store::JoinAlgorithm::Merge,[&](const Store::Row&){if(++emitted==2051)stop.request_stop();},stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    require(cancelled&&emitted==2051,"streamed matched group cancellation");
}
void dense_and_cooldown(){
    for(unsigned gap:{1U,33U,41U}){
        Fixture f;
        for(unsigned k=1;k<=16384;++k)f.add(k,1,gap==1||k%gap==0||k==16384?1:0);
        auto store=f.build();Hook h;auto [p,rows]=run(store,"SELECT ?k { "+f.bgp()+" }");
        require(rows==f.keys(),"exact dense/near threshold result");
        const auto t=total();
        if(gap<=33||!enabled)require(t.attempts==0&&t.jumps==0&&t.cooldowns==0,"no dense speculation");
        else require(t.cooldowns>0&&t.anchors>0,"actual failed witness cooldown");
    }
}
void disqualifying(){
    // Both merge inputs bound or repeated: no candidate admission.
    std::ostringstream s;
    for(unsigned i=1;i<=2048;++i){
      s<<key(i)<<" <urn:p> <urn:fixed> .\n"<<key(i)<<" <urn:q> <urn:fixed> .\n"
       <<key(i)<<" <urn:r> "<<key(i)<<" .\n"<<key(i)<<" <urn:s> "<<key(i)<<" .\n";
    }
    std::istringstream i(s.str());auto store=Store::build(i);
    Rows expected;for(unsigned n=1;n<=2048;++n)expected.push_back({key(n)});
    for(auto q:{"SELECT ?k { ?k <urn:p> <urn:fixed> . ?k <urn:q> <urn:fixed> }","SELECT ?k { ?k <urn:r> ?k . ?k <urn:s> ?k }"}){
        Hook h;auto [p,rows]=run(store,q);
        require(rows==expected&&total().attempts==0,"exact bound/repeated fallback");
    }
    {
      Hook h;bool refused=false;
      try{run(store,"SELECT ?k { ?k ?p <urn:fixed> . ?k <urn:q> <urn:fixed> }");}
      catch(const std::invalid_argument&){refused=true;}
      require(refused&&total().attempts==0,"variable predicate cannot force Merge");
    }
    {
      Hook h;std::stop_source stop;stop.request_stop();bool cancelled=false;std::size_t rows=0;
      try{store.profile_join(parse("SELECT ?k { ?k <urn:p> <urn:fixed> . ?k <urn:q> <urn:fixed> }"),Store::JoinAlgorithm::Merge,[&](const Store::Row&){++rows;},stop.get_token());}
      catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
      require(cancelled&&rows==0&&total().attempts==0,"pre-cancel exact fallback");
    }
    struct Temp{
        std::filesystem::path path;
        Temp(){std::random_device r;for(int i=0;i<16;++i){path=std::filesystem::temp_directory_path()/("triplebit-mjs-"+std::to_string(r())+"-"+std::to_string(r()));if(std::filesystem::create_directory(path))return;}throw std::runtime_error("scratch directory");}
        ~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}
    } temp;
    auto path=temp.path/"graph.tb";store.save(path);
    std::istringstream wal("<urn:novel> <urn:p> <urn:fixed> .\n<urn:novel> <urn:q> <urn:fixed> .\n");
    require(Store::edit_snapshot(path,wal,Store::Edit::Insert,64*1024*1024)==2,"WAL insertion");
    auto disk=Store::open_disk(path,64*1024*1024);Hook h;
    auto [p,rows]=run(disk,"SELECT ?k { ?k <urn:p> <urn:fixed> . ?k <urn:q> <urn:fixed> }",false);
    expected.push_back({"<urn:novel>"});std::sort(rows.begin(),rows.end());std::sort(expected.begin(),expected.end());
    require(rows==expected&&total().attempts==0&&p.actual_strategy!=triplebit::QueryPlan::Strategy::MergeJoin,"exact disk/WAL fallback");
}
int main(){
    try{
        for(bool incoming:{false,true}){positive(incoming);boundaries_and_streaming(incoming);}
        dense_and_cooldown();disqualifying();
        std::cout<<"MJS exact focused qualification (no timing)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
