#include "storage/memory_session.hpp"
#include "storage/dpc_test.hpp"
#if defined(__linux__)
#include "storage/memory_generation.hpp"
#endif
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <iterator>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Row=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Row>;
using Ops=std::vector<std::pair<bool,std::vector<Row>>>;
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
std::string p(unsigned i){return "<urn:dpc:p"+std::to_string(i)+">";}
std::string s(unsigned i,unsigned j){return "<urn:dpc:s"+std::to_string(i)+":"+std::to_string(j)+">";}
std::string o(unsigned i,unsigned j){return "<urn:dpc:o"+std::to_string(i)+":"+std::to_string(j)+">";}
Row edge(unsigned i,unsigned j){return {s(i,j),p(i),o(i,j)};}
std::string nt(const Row& r){return std::get<0>(r)+" "+std::get<1>(r)+" "+std::get<2>(r)+" . ";}
std::string request(const Ops& ops){
    std::string text;
    for(const auto& [add,rows]:ops){if(!text.empty())text+="; ";text+=add?"INSERT DATA { ":"DELETE DATA { ";for(const auto& r:rows)text+=nt(r);text+="}";}
    return text;
}
Rows rows(const Store& store){
    std::istringstream q("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");Rows out;std::size_t count=0;
    store.select(triplebit::parse_query(q),[&](const Store::Row& r){need(r.size()==3,"row width");out.emplace(r[0],r[1],r[2]);++count;});
    need(count==store.size()&&count==out.size(),"exact RDF bag");return out;
}
bool ask(const Store& store,const Row& r){std::istringstream q("ASK WHERE { "+nt(r)+" }");return store.ask(triplebit::parse_query(q));}
std::set<std::string> endpoints(const Store& store,std::string pattern){
    std::istringstream q("SELECT ?x WHERE { "+std::move(pattern)+" }");std::set<std::string> out;std::size_t n=0;
    store.select(triplebit::parse_query(q),[&](const Store::Row& r){need(r.size()==1,"endpoint width");out.emplace(r[0]);++n;});
    need(n==out.size(),"exact endpoint bag");return out;
}
void verify_pair(const Store& store,const Rows& expected,const Row& key){
    const auto& [a,b,c]=key;std::set<std::string> left,right;
    for(const auto& [x,y,z]:expected){if(y==b&&z==c)left.insert(x);if(x==a&&y==b)right.insert(z);}
    need(endpoints(store,"?x "+b+" "+c)==left&&endpoints(store,a+" "+b+" ?x")==right&&ask(store,key)==expected.contains(key),"SO OS ASK exact");
}
struct Fixture {
    std::vector<Row> input;
    Rows expected;
    std::map<std::string,std::uint32_t> ids;
    std::map<std::string,std::vector<std::pair<std::uint32_t,std::uint32_t>>> pairs;
    void add(Row r){
        auto id=[&](const std::string& t){auto [i,inserted]=ids.try_emplace(t,static_cast<std::uint32_t>(ids.size()+1));return i->second;};
        auto a=id(std::get<0>(r));(void)id(std::get<1>(r));auto b=id(std::get<2>(r));
        need(expected.insert(r).second,"fixture duplicate");pairs[std::get<1>(r)].emplace_back(a,b);input.push_back(std::move(r));
    }
    Store build() const{std::ostringstream in;for(const auto& r:input)in<<nt(r)<<"\n";std::istringstream data(in.str());return Store::build(data);}
};
Fixture fixture(const std::vector<unsigned>& sizes,bool hub=false){
    Fixture f;for(unsigned i=0;i<sizes.size();++i)for(unsigned j=0;j<sizes[i];++j){
        auto r=edge(i,j);if(hub)std::get<0>(r)=s(i,0);f.add(std::move(r));}
    return f;
}
struct Bytes{std::uint64_t stream=0,restart=0,blocks=0,slots=0;};
Bytes payload(const Fixture& f,const std::string& omit={}){
    Bytes r;auto width=[](std::uint64_t x){std::uint64_t n=1;while(x>=128){++n;x>>=7;}return n;};
    for(const auto& [pred,pairs]:f.pairs){
        if(pred==omit)continue;++r.slots;
        r.blocks+=2*((pairs.size()+1023)/1024);
        r.restart+=4*((pairs.size()+7)/8);
        for(const auto& [x,y]:pairs){
            const auto d=std::int64_t{y}-x;
            const auto zig=[](std::int64_t v){return static_cast<std::uint64_t>(v<0?-2*v-1:2*v);};
            r.stream+=width(x)+width(zig(d))+width(y)+width(zig(-d));
        }
    }
    return r;
}
MemorySession::Staged stage(const Store& base,const Ops& ops,std::stop_token stop={}){
    std::istringstream in(request(ops));return MemorySession::stage(base,in,stop);
}
struct Expect{Rows rows;std::uint64_t deleted=0,inserted=0;};
Expect oracle(Rows r,const Ops& ops){
    Expect e{std::move(r)};for(const auto& [add,changes]:ops){for(const auto& row:Rows(changes.begin(),changes.end())){
        if(add)e.inserted+=e.rows.insert(row).second;else e.deleted+=e.rows.erase(row);}}return e;
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
namespace dpc=triplebit::experimental::dpc_test;
#endif
void check_case(std::string_view label,const Fixture& f,const Ops& ops,std::string target,bool defer,bool borrow,bool empty,bool rebuilt=true){
    auto old=f.build();const auto expected=oracle(f.expected,ops);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
    dpc::reset();
#endif
    const auto got=stage(old,ops);
    need(got.changes.deleted==expected.deleted&&got.changes.inserted==expected.inserted,"exact receipt");
    need(rows(old)==f.expected&&rows(got.store)==expected.rows,"exact old/current RDF");
    for(const auto& [add,changes]:ops)if(!changes.empty()){verify_pair(old,f.expected,changes.front());verify_pair(got.store,expected.rows,changes.front());}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
    const auto actual=dpc::read();const bool changed=expected.deleted||expected.inserted;
    Bytes want=payload(f);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DEFERRED_PREDICATE_CLONE
    if(defer&&(empty||(borrow&&!changed)))want={};
    else if(defer&&borrow&&changed)want=payload(f,target);
    need(actual.deferred==defer&&actual.borrowed==borrow&&actual.empty==empty&&actual.fallback==(defer&&!borrow&&!empty),"exact DPC route");
    need(actual.full_copies==((defer&&(borrow||empty))?0:want.slots),"exact full copies");
    need(actual.cold_copies==((defer&&borrow&&changed)?want.slots:0),"exact cold copies");
    need(actual.borrow_rows==(borrow?f.pairs.at(target).size():0),"exact borrowed target cardinality");
#else
    need(!actual.deferred&&!actual.borrowed&&!actual.empty&&!actual.fallback&&!actual.borrow_rows&&!actual.cold_copies&&actual.full_copies==want.slots,"legacy route");
#endif
    need(actual.stream_bytes==want.stream&&actual.restart_bytes==want.restart&&actual.blocks==want.blocks,"independent exact compressed copy payload");
    need(actual.callbacks==ops.size(),"exact single or multiple DATA callbacks");
    if(rebuilt)need(actual.posting_rebuilds==changed,"exact posting rebuild count");
    std::cout<<"DPC "<<label<<" "<<actual.deferred<<" "<<actual.borrowed<<" "<<actual.fallback<<" "<<actual.empty<<" "<<actual.callbacks<<" "<<actual.full_copies<<" "<<actual.cold_copies<<" "<<actual.stream_bytes<<" "<<actual.restart_bytes<<" "<<actual.blocks<<" "<<actual.borrow_rows<<" "<<actual.posting_rebuilds<<"\n";
#else
    (void)target;(void)defer;(void)borrow;(void)empty;(void)rebuilt;
    std::cout<<"DPC NOHOOK "<<label<<" "<<expected.deleted<<" "<<expected.inserted<<"\n";
#endif
}
// DELETE DATA is ground plain triples; even shorthand creates a charged
// Query::Step per row. The original parser charges 4*sizeof(Step) plus
// lexical and group charges. Its 4 MiB budget cannot admit >=4096 rows
// when sizeof(Step)>=256, so whole-bucket erase is not a native DPC route.
void check_erase_rejected(unsigned target,const Fixture& f,const std::vector<Row>& erase){
    need(erase.size()==4096&&sizeof(triplebit::Query::Step)>=256,"parser Step charge lower bound");
    const auto text=request({{false,erase}});auto old=f.build();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
    dpc::reset();
#endif
    bool rejected=false;
    try{std::istringstream in(text);(void)MemorySession::stage(old,in,{});}
    catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="line 1: SPARQL Update request exceeds its parser workspace";}
    need(rejected&&rows(old)==f.expected&&old.size()==f.expected.size(),"original parser rejected erase with unchanged exact bag");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
    const auto a=dpc::read();
    need(!a.deferred&&!a.callbacks&&!a.borrowed&&!a.fallback&&!a.empty&&!a.full_copies&&!a.cold_copies&&
         !a.stream_bytes&&!a.restart_bytes&&!a.blocks&&!a.borrow_rows&&!a.posting_rebuilds,"rejection before DPC stage or postings");
#endif
    std::cout<<"DPC ERASE_REJECT erase-"<<target<<" "<<erase.size()<<" "<<sizeof(triplebit::Query::Step)<<" "<<text.size()<<" 0 PASS\n";
}
void geometry(){
    for(unsigned n:{4095U,4096U,4097U}){auto f=fixture({n});check_case("threshold-"+std::to_string(n),f,{{false,{edge(0,n-1)}}},p(0),n>=4096,n>=4096,false);}
    for(unsigned target=0;target<3;++target){
        std::vector<unsigned> sizes(3,2048);sizes[target]=4096;auto f=fixture(sizes);
        check_case("half-"+std::to_string(target),f,{{false,{edge(target,0)}}},p(target),true,true,false);
        std::vector<Row> erase;for(unsigned i=0;i<4096;++i)erase.push_back(edge(target,i));
        check_erase_rejected(target,f,erase);
    }
    auto less=fixture({4096,4097});check_case("less-half",less,{{false,{edge(0,0)}}},p(0),true,false,false);
    auto dominant=fixture({8192,128,128,128});check_case("hot",dominant,{{false,{edge(0,0)}}},p(0),true,true,false);
    check_case("cold",dominant,{{false,{edge(1,0)}}},p(1),true,false,false);
    auto sparse=fixture(std::vector<unsigned>(64,128));check_case("sparse",sparse,{{false,{edge(5,0)}}},p(5),true,false,false);
    auto hub=fixture({8192,128},true);check_case("hub",hub,{{false,{Row{s(0,0),p(0),o(0,8191)}}}},p(0),true,true,false);
}
void semantics(){
    auto f=fixture({8192,128});
    check_case("duplicate",f,{{true,{edge(0,0),edge(0,0)}}},p(0),true,true,false);
    check_case("absent-known",f,{{false,{Row{s(0,0),p(0),o(0,1)}}}},p(0),true,true,false);
    check_case("absent-unknown",f,{{false,{Row{s(0,0),p(0),"<urn:dpc:unknown>"}}}},p(0),true,false,true);
    check_case("existing-insert",f,{{true,{Row{s(0,0),p(0),o(0,1)}}}},p(0),true,true,false);
    check_case("novel-object",f,{{true,{Row{s(0,0),p(0),"<urn:dpc:novel>"}}}},p(0),true,true,false);
    check_case("novel-subject",f,{{true,{Row{"<urn:dpc:novel-s>",p(0),o(0,0)}}}},p(0),true,true,false);
    check_case("novel-literal",f,{{true,{Row{s(0,0),p(0),"\"literal\""}}}},p(0),true,true,false);
    check_case("novel-predicate",f,{{true,{Row{s(0,0),"<urn:dpc:new-p>",o(0,0)}}}},p(0),true,false,false);
    check_case("multiple-predicate",f,{{false,{edge(0,0),edge(1,0)}}},p(0),true,false,false);
    check_case("two-ops",f,{{false,{edge(0,0)}},{true,{Row{s(0,0),p(0),o(0,1)}}}},p(0),false,false,false);
    auto old=f.build();
    // The original SPARQL transaction allocates a fresh blank scope. Its
    // generated label is intentionally nondeterministic; test exact new
    // bag by identifying the unique fresh blank row, never fixing its name.
    auto blank=stage(old,{{true,{Row{"_:dpc-new",p(0),o(0,0)}}}});
    need(blank.changes.inserted==1&&!blank.changes.deleted&&rows(old)==f.expected,"fresh blank receipt and old bag");
    auto fresh=rows(blank.store);Rows added;
    std::set_difference(fresh.begin(),fresh.end(),f.expected.begin(),f.expected.end(),std::inserter(added,added.end()));
    need(fresh.size()==f.expected.size()+1&&added.size()==1,"fresh blank bag");
    const auto& [bs,bp,bo]=*added.begin();need(bs.starts_with("_:")&&bp==p(0)&&bo==o(0,0),"fresh blank shape");
    auto blank_expected=f.expected;blank_expected.insert(*added.begin());need(fresh==blank_expected,"exact old rows plus fresh blank");
    std::cout<<"DPC BLANK FRESH PASS\n";
    const auto pin=old;bool emitted=false;
    std::istringstream q("SELECT ?o WHERE { "+s(0,0)+" "+p(0)+" ?o }");
    old.select(triplebit::parse_query(q),[&](const Store::Row& row){
        need(!emitted&&row.size()==1&&row[0]==o(0,0),"old exact callback");auto borrowed=row[0];
        auto next=stage(old,{{false,{edge(0,0)}}});need(next.changes.deleted==1&&borrowed==o(0,0)&&!ask(next.store,edge(0,0)),"live old callback");
        emitted=true;
    });
    need(emitted&&rows(pin)==f.expected,"old pin after stage");
    std::cout<<"DPC PIN PASS\n";
}
void rollback(){
    auto f=fixture({8192,128});auto old=f.build();
    std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{(void)stage(old,{{false,{edge(0,0)}}},stop.get_token());}catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    need(cancelled&&rows(old)==f.expected,"pre-cancel no change");
    bool invalid=false;try{std::istringstream in("INSERT DATA { malformed }");(void)MemorySession::stage(old,in,{});}catch(const std::exception&){invalid=true;}
    need(invalid&&rows(old)==f.expected,"invalid grammar no change");
#if defined(TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST) && defined(TRIPLEBIT_PRIVATE_MEMORY_DEFERRED_PREDICATE_CLONE)
    for(auto point:{dpc::Point::BorrowDecode,dpc::Point::ColdCopy,dpc::Point::BeforePosting}){
        dpc::reset();dpc::fault=point;bool thrown=false;try{(void)stage(old,{{false,{edge(0,0)}}});}catch(const std::bad_alloc&){thrown=true;}
        dpc::reset();need(thrown&&rows(old)==f.expected,"allocation fault no change");
        std::stop_source later;dpc::cancel=point;dpc::cancel_source=&later;
        bool stopped=false;try{(void)stage(old,{{false,{edge(0,0)}}},later.get_token());}catch(const std::runtime_error& e){stopped=std::string_view(e.what())=="query cancelled";}
        dpc::reset();need(stopped&&later.stop_requested()&&rows(old)==f.expected,"midstage cancel no change");
    }
    std::cout<<"DPC FAULT 6 PASS\n";
#else
    std::cout<<"DPC NOHOOK-OR-OFF FAULT SKIP\n";
#endif
#if defined(__linux__)
    using Owner=triplebit::experimental::MemoryGenerationOwner;Owner owner({2,2,20000,4*1024*1024});
    for(std::size_t i=0;i<f.input.size();i+=512){
        auto end=std::min(f.input.size(),i+512);std::vector<Row> chunk(f.input.begin()+i,f.input.begin()+end);
        auto r=owner.update(request({{true,chunk}}),owner.version());need(r.changes.inserted==chunk.size(),"owner seed");
    }
    const auto ver=owner.version();
    std::vector<Row> all_target;for(unsigned i=0;i<8192;++i)all_target.push_back(edge(0,i));
    const auto oversized=request({{false,all_target}});
    need(oversized.size()<=1024*1024&&sizeof(triplebit::Query::Step)>=256,"original owner input and parser bound");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
    dpc::reset();
#endif
    bool owner_rejected=false;
    try{(void)owner.update(oversized,ver);}catch(const std::runtime_error& e){owner_rejected=std::string_view(e.what())=="line 1: SPARQL Update request exceeds its parser workspace";}
    need(owner_rejected&&owner.version()==ver,"owner unchanged version after parser rejection");
    {
        auto pinned=owner.pin();Rows retained;std::size_t count=0;
        pinned.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const Store::Row& r){
            need(r.size()==3,"owner row width");retained.emplace(r[0],r[1],r[2]);++count;
        });
        need(pinned.version()==ver&&pinned.size()==f.expected.size()&&count==retained.size()&&retained==f.expected,"owner unchanged exact bag");
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
    {
        const auto a=dpc::read();
        need(!a.deferred&&!a.callbacks&&!a.borrowed&&!a.fallback&&!a.empty&&!a.full_copies&&!a.cold_copies&&
             !a.stream_bytes&&!a.restart_bytes&&!a.blocks&&!a.borrow_rows&&!a.posting_rebuilds,"owner rejection before DPC stage");
    }
#endif
    std::cout<<"DPC OWNER_ERASE_REJECT "<<all_target.size()<<" "<<sizeof(triplebit::Query::Step)<<" "<<oversized.size()<<" 0 PASS\n";
#if defined(TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST) && defined(TRIPLEBIT_PRIVATE_MEMORY_DEFERRED_PREDICATE_CLONE)
    dpc::reset();dpc::fault=dpc::Point::ColdCopy;bool owner_fault=false;
    try{(void)owner.update(request({{false,{edge(0,0)}}}),ver);}catch(const std::bad_alloc&){owner_fault=true;}
    dpc::reset();need(owner_fault&&owner.version()==ver&&owner.pin().ask("ASK WHERE { "+nt(edge(0,0))+" }"),"owner fault keeps old version");
    std::stop_source owner_stop;dpc::cancel=dpc::Point::BeforePosting;dpc::cancel_source=&owner_stop;bool owner_cancel=false;
    try{(void)owner.update(request({{false,{edge(0,0)}}}),ver,owner_stop.get_token());}catch(const std::runtime_error& e){owner_cancel=std::string_view(e.what())=="query cancelled";}
    dpc::reset();need(owner_cancel&&owner.version()==ver&&owner.pin().ask("ASK WHERE { "+nt(edge(0,0))+" }"),"owner cancel keeps old version");
    std::cout<<"DPC OWNERFAULT 2 PASS\n";
#endif
    auto duplicate=owner.update(request({{true,{edge(0,0)}}}),ver);need(duplicate.current==ver&&duplicate.previous==ver&&!duplicate.changes.inserted,"owner no-op version");
    {
        auto pin=owner.pin();
        auto r=owner.update(request({{false,{edge(0,0)}}}),ver);
        need(r.previous==ver&&r.current.revision==ver.revision+1&&pin.version()==ver&&pin.ask("ASK WHERE { "+nt(edge(0,0))+" }"),"owner old version");
        bool stale=false,busy=false;try{(void)owner.update(request({{true,{edge(0,0)}}}),ver);}catch(const Owner::Stale&){stale=true;}
        try{(void)owner.update(request({{true,{edge(0,0)}}}),r.current);}catch(const Owner::Busy&){busy=true;}
        need(stale&&busy&&owner.version()==r.current,"owner stale and retention");
    }
    auto r=owner.update(request({{true,{edge(0,0)}}}),owner.version());need(r.changes.inserted==1,"release then commit");
    std::cout<<"DPC OWNER PASS\n";
#endif
    std::cout<<"DPC ROLLBACK PASS\n";
}
struct Temp{
    std::filesystem::path pth;
    Temp(){std::random_device rng;for(unsigned i=0;i<64;++i){auto p=std::filesystem::temp_directory_path()/("triplebit-dpc-"+std::to_string(rng())+"-"+std::to_string(rng()));if(std::filesystem::create_directory(p)){pth=std::move(p);return;}}throw std::runtime_error("temp mkdir");}
    ~Temp(){std::error_code ec;if(!pth.empty())std::filesystem::remove_all(pth,ec);}
};
void checkpoint(){
    auto f=fixture({8192,128});auto old=f.build();auto r=stage(old,{{false,{edge(0,0)}}});auto wanted=f.expected;wanted.erase(edge(0,0));
    Temp tmp;auto path=tmp.pth/"graph.tb";r.store.save(path);
    need(Store::verify(path)==wanted.size()&&rows(Store::open(path))==wanted&&rows(Store::open_disk(path,2*1024*1024))==wanted&&rows(old)==f.expected,"checkpoint eager/disk exact");
    std::cout<<"DPC CHECKPOINT "<<wanted.size()<<" PASS\n";
}
void cross(std::string_view mode,const std::filesystem::path& path){
    auto f=fixture({8192,128});auto wanted=f.expected;wanted.erase(edge(0,0));
    if(mode=="cross-write"){
        need(!std::filesystem::exists(path),"fresh cross output");
        auto old=f.build();auto r=stage(old,{{false,{edge(0,0)}}});
        need(r.changes.deleted==1&&rows(old)==f.expected&&rows(r.store)==wanted,"cross write exact");
        r.store.save(path);
    }else need(mode=="cross-verify","cross mode");
    need(Store::verify(path)==wanted.size()&&rows(Store::open(path))==wanted&&rows(Store::open_disk(path,2*1024*1024))==wanted,"cross legacy exact");
    std::cout<<"DPC CROSS "<<mode<<" "<<wanted.size()<<" PASS\n";
}
}
int main(int argc,char** argv){
    try{if(argc==3){cross(argv[1],argv[2]);return 0;}need(argc==2,"single case");std::string_view c=argv[1];if(c=="geometry")geometry();else if(c=="semantics")semantics();else if(c=="rollback")rollback();else if(c=="checkpoint")checkpoint();else need(false,"unknown case");std::cout<<"PASS DPC "<<c<<"\n";return 0;}
    catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
