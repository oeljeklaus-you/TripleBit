// Static focused MJS correctness fixture. Not a benchmark.
#include <triplebit.hpp>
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
using Rows=std::vector<std::vector<std::string>>;
using RowsByKey=std::map<unsigned,std::vector<std::string>>;
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_MERGE_SKIP
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string key(unsigned n){std::ostringstream o;o<<"<urn:k"<<std::setw(8)<<std::setfill('0')<<n<<'>';return o.str();}
std::string value(char c,unsigned n){std::ostringstream o;o<<"<urn:"<<c<<std::setw(8)<<std::setfill('0')<<n<<'>';return o.str();}
Query parse(const std::string& q){std::istringstream i(q);return triplebit::parse_query(i);}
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
        auto [p,rows]=run(store,"SELECT ?k { "+f.bgp()+" }",force);
        require(p.actual_strategy==triplebit::QueryPlan::Strategy::MergeJoin,"actual eligible merge strategy");
        require(rows==f.keys(),"exact sorted projected key multiset and order");
        const auto physical=p.patterns[0].merge.rows+p.patterns[1].merge.rows;
        if(enabled)require(physical<f.row_count(),"actual fewer physical merge rows");
        else require(physical==f.row_count(),"legacy exact complete physical scan");
        std::cout<<"gap "<<incoming<<" "<<force<<" "<<rows.size()<<" rows\n";
    }
    {
        auto [p,rows]=run(store,"SELECT ?k ?a ?b { "+f.bgp()+" }");
        std::sort(rows.begin(),rows.end());require(rows==f.full_bag(),"independent full RDF tuple bag");
    }
    {
        auto [p,rows]=run(store,"SELECT DISTINCT ?k { "+f.bgp()+" } LIMIT 4 OFFSET 2");
        require(rows==f.keys(2,4,true),"exact DISTINCT/OFFSET/LIMIT");
    }
    {
        auto q=parse("ASK { "+f.bgp()+" }");auto p=store.profile_join(q,Store::JoinAlgorithm::Merge,[](const Store::Row&){});
        require(p.output_rows==1,"exact ASK first witness");
    }

}
void boundaries_and_streaming(bool incoming){
    Fixture f;f.incoming=incoming;
    // 1023 rows below key 2, then equal key2 straddles block and
    // restart boundaries. Key3 has both peer groups larger than cap2048.
    f.add(1,1023,0);f.add(2,1025,2);f.add(3,2050,2051);
    auto store=f.build();
    auto [p,rows]=run(store,"SELECT ?k { "+f.bgp()+" } LIMIT 2069");
    require(rows==f.keys(0,2069),"exact duplicate boundary and streamed equal group prefix");
    require(p.merge_streamed_groups>0,"actual high-degree group streaming");
    // Callback-triggered stop while streaming a matched group.
    std::stop_source stop;bool cancelled=false;std::size_t emitted=0;
    try{store.profile_join(parse("SELECT ?k { "+f.bgp()+" }"),Store::JoinAlgorithm::Merge,[&](const Store::Row&){if(++emitted==2051)stop.request_stop();},stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    require(cancelled&&emitted==2051,"streamed matched group cancellation");
}
void dense_and_cooldown(){
    for(unsigned gap:{1U,33U,41U}){
        Fixture f;
        for(unsigned k=1;k<=16384;++k)f.add(k,1,gap==1||k%gap==0||k==16384?1:0);
        auto store=f.build();auto [p,rows]=run(store,"SELECT ?k { "+f.bgp()+" }");
        require(rows==f.keys(),"exact dense/near threshold result");
        const auto physical=p.patterns[0].merge.rows+p.patterns[1].merge.rows;
        if(gap<=33||!enabled)require(physical==f.row_count(),"dense/small-gap complete scan");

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
        auto [p,rows]=run(store,q);
        require(rows==expected,"exact bound/repeated fallback");
    }
    {
      bool refused=false;
      try{run(store,"SELECT ?k { ?k ?p <urn:fixed> . ?k <urn:q> <urn:fixed> }");}
      catch(const std::invalid_argument&){refused=true;}
      require(refused,"variable predicate cannot force Merge");
    }
    {
      std::stop_source stop;stop.request_stop();bool cancelled=false;std::size_t rows=0;
      try{store.profile_join(parse("SELECT ?k { ?k <urn:p> <urn:fixed> . ?k <urn:q> <urn:fixed> }"),Store::JoinAlgorithm::Merge,[&](const Store::Row&){++rows;},stop.get_token());}
      catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
      require(cancelled&&rows==0,"pre-cancel exact fallback");
    }
    struct Temp{
        std::filesystem::path path;
        Temp(){std::random_device r;for(int i=0;i<16;++i){path=std::filesystem::temp_directory_path()/("triplebit-mjs-"+std::to_string(r())+"-"+std::to_string(r()));if(std::filesystem::create_directory(path))return;}throw std::runtime_error("scratch directory");}
        ~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}
    } temp;
    auto path=temp.path/"graph.tb";store.save(path);
    std::istringstream wal("<urn:novel> <urn:p> <urn:fixed> .\n<urn:novel> <urn:q> <urn:fixed> .\n");
    require(Store::edit_snapshot(path,wal,Store::Edit::Insert,64*1024*1024)==2,"WAL insertion");
    auto disk=Store::open_disk(path,64*1024*1024);
    auto [p,rows]=run(disk,"SELECT ?k { ?k <urn:p> <urn:fixed> . ?k <urn:q> <urn:fixed> }",false);
    expected.push_back({"<urn:novel>"});std::sort(rows.begin(),rows.end());std::sort(expected.begin(),expected.end());
    require(rows==expected&&p.actual_strategy!=triplebit::QueryPlan::Strategy::MergeJoin,"exact disk/WAL fallback");
}
int main(){
    try{
        for(bool incoming:{false,true}){positive(incoming);boundaries_and_streaming(incoming);}
        dense_and_cooldown();disqualifying();
        std::cout<<"MJS exact no-hook qualification (no timing)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
