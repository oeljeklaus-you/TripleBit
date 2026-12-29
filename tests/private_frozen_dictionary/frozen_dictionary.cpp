// Private friend-overlay test only; do not use this instrumented binary for timing.
#include "storage/graph.hpp"
#include "storage/memory_generation.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <new>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string_view>
#include <tuple>

namespace triplebit::detail {
struct FrozenDictionaryTestAccess {
    static const Graph& graph(const Store& s) { return *s.graph_; }
    static const void* owner(const Store& s) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
        return graph(s).frozen_dictionary_.get();
#else
        (void)s; return nullptr;
#endif
    }
    static std::size_t slots(const Store& s) { return graph(s).dictionary_view().size(); }
    static std::size_t keys(const Store& s) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
        if (graph(s).frozen_dictionary_) return graph(s).frozen_dictionary_->ids.size();
#endif
        return graph(s).ids_.size();
    }
    static std::size_t inline_slots(const Store& s) { return graph(s).dictionary_.size(); }
    static std::size_t inline_keys(const Store& s) { return graph(s).ids_.size(); }
    static Id lookup(const Store& s,std::string_view x) { return graph(s).lookup(x); }
    static const std::string& term(const Store& s,std::size_t id) { return graph(s).dictionary_view().at(id); }
    static auto work() { return Graph::frozen_test_work_; }
    static void reset() { Graph::frozen_test_work_.fill(0); }
    static Store normalize(const Store& s) {
        auto g=std::make_shared<Graph>(*s.graph_);
        g->canonical_terms_=false;
        g->normalize_terms();g->rebuild_postings();return Store(std::move(g));
    }
    static Store rename_blank(const Store& s) {
        auto g=std::make_shared<Graph>(*s.graph_);
        g->translate_blanks([](std::string_view label){
            if(label!="frozen-original") throw std::logic_error("unexpected blank");
            return std::string("_:frozen-renamed");
        });
        return Store(std::move(g));
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    inline static thread_local unsigned fail_stage=0;
    inline static thread_local std::stop_source* stop_source=nullptr;
    static void hook(unsigned phase) {
        if (phase==fail_stage) {
            if(stop_source) stop_source->request_stop();
            else throw std::bad_alloc();
        }
    }
    static void inject(unsigned stage,std::stop_source* stop=nullptr) {
        fail_stage=stage;stop_source=stop;Graph::frozen_test_fault_=&hook;
    }
    static void clear_hook() { Graph::frozen_test_fault_=nullptr;fail_stage=0;stop_source=nullptr; }
#endif
};
}

namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Access=triplebit::detail::FrozenDictionaryTestAccess;
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;
using Work=std::array<std::uint64_t,7>;
constexpr std::size_t below_rows=8190,threshold=16384;
constexpr std::size_t disk_budget=2*1024*1024;
const std::string predicate="<urn:frozen:p>";
const std::string long_term="<urn:frozen:long:"+std::string(256,'x')+">";
const std::string cross1="<urn:frozen:threshold-1>",cross2="<urn:frozen:threshold-2>";
const std::string novel1="<urn:frozen:novel-p>",novel2="<urn:frozen:novel-o>",novel3="<urn:frozen:novel-o2>";
void require(bool b,const char* reason){if(!b)throw std::runtime_error(reason);}
std::string subj(std::size_t i){return "<urn:frozen:s"+std::to_string(i)+">";}
std::string obj(std::size_t i){return i?("<urn:frozen:o"+std::to_string(i)+">"):long_term;}
Triple edge(std::size_t i,std::string object){return {subj(i),predicate,std::move(object)};}
Triple row(std::size_t i,bool blank=false){return {blank&&i==0?"_:frozen-original":subj(i),predicate,obj(i)};}
std::string rdf(const Triple& t){return std::get<0>(t)+" "+std::get<1>(t)+" "+std::get<2>(t)+" .";}
std::string add(const Triple& t){return "INSERT DATA { "+rdf(t)+" }";}
std::string del(const Triple& t){return "DELETE DATA { "+rdf(t)+" }";}
Rows expected_seed(std::size_t n,bool blank=false){Rows r;for(std::size_t i=0;i<n;++i)r.insert(row(i,blank));return r;}
Store seed(std::size_t n,bool blank=false){
    std::ostringstream text;for(const auto& t:expected_seed(n,blank))text<<rdf(t)<<"\n";
    std::istringstream in(text.str());return Store::build(in);
}
MemorySession::Staged stage(const Store& s,std::string request,std::stop_token stop={}){
    std::istringstream in(std::move(request));return MemorySession::stage(s,in,stop);
}
Rows all(const Store& s){
    std::istringstream query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");Rows found;std::size_t count=0;
    s.select(triplebit::parse_query(query),[&](const Store::Row& r){
        require(r.size()==3,"row width");found.emplace(r[0],r[1],r[2]);++count;
    });
    require(count==s.size()&&count==found.size(),"exact bag multiplicity");return found;
}
bool ask(const Store& s,const Triple& t){
    std::istringstream q("ASK WHERE { "+rdf(t)+" }");return s.ask(triplebit::parse_query(q));
}
void receipt(const MemorySession::Staged& r,std::uint64_t deleted,std::uint64_t inserted){
    require(r.changes.deleted==deleted&&r.changes.inserted==inserted,"exact receipt");
}
void representation(const Store& s,bool frozen){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    require((Access::owner(s)!=nullptr)==frozen,"frozen root");
    if(frozen)require(!Access::inline_slots(s)&&!Access::inline_keys(s),"no duplicated inline dictionary");
#else
    (void)frozen;require(!Access::owner(s),"OFF remains inline");
#endif
    require(Access::slots(s)==Access::keys(s)+1&&Access::term(s,0).empty(),"dictionary cardinality/reserved zero");
    for(std::size_t i=1;i<Access::slots(s);++i)require(Access::lookup(s,Access::term(s,i))==i,"dictionary exact bijection");
}
void prefix(const Store& a,const Store& b){
    require(Access::slots(b)>=Access::slots(a),"dictionary truncation");
    for(std::size_t i=0;i<Access::slots(a);++i)
        require(Access::term(a,i)==Access::term(b,i),"stable ID and lexical sequence");
}
void work_is(Work expected,const char* label) {
    auto actual=Access::work();require(actual==expected,label);
    std::cout<<"WORK "<<label;for(auto v:actual)std::cout<<" "<<v;std::cout<<"\n";
}
Rows crossed_rows(){
    auto r=expected_seed(below_rows);
    r.insert(edge(0,cross1));r.insert(edge(0,cross2));return r;
}
Rows swapped_rows(){
    auto r=crossed_rows();require(r.erase(row(1))==1,"swap oracle remove");
    require(r.insert(edge(1,obj(2))).second,"swap oracle add");return r;
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
struct Fault {
    explicit Fault(unsigned phase,std::stop_source* stop=nullptr){Access::inject(phase,stop);}
    ~Fault(){Access::clear_hook();}
};
#endif
Store boundary_and_mixed(){
    auto inline_seed=seed(below_rows);auto before=expected_seed(below_rows);
    require(Access::slots(inline_seed)==threshold-2 && all(inline_seed)==before,"below boundary first");
    representation(inline_seed,false);
    auto a=stage(inline_seed,add(edge(0,cross1)));receipt(a,0,1);representation(a.store,false);
    require(Access::slots(a.store)==threshold-1,"below boundary second");
    before.insert(edge(0,cross1));require(all(a.store)==before,"below boundary RDF");
    auto noop=stage(a.store,add(edge(0,cross1)));receipt(noop,0,0);
    require(&Access::graph(noop.store)==&Access::graph(a.store),"inline no-op identical graph");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    bool failed=false;
    {Fault hook(2);try{(void)stage(a.store,add(edge(0,cross2)));}catch(const std::bad_alloc&){failed=true;}}
    require(failed&&!Access::lookup(a.store,cross2)&&all(a.store)==before,"owner allocation failure old inline untouched");
    std::stop_source stop;failed=false;
    {Fault hook(3,&stop);try{(void)stage(a.store,add(edge(0,cross2)),stop.get_token());}
     catch(const std::runtime_error& e){failed=std::string_view(e.what())=="query cancelled";}}
    require(failed&&stop.stop_requested()&&!Access::lookup(a.store,cross2)&&all(a.store)==before,"cancel after private freeze");
#endif
    Access::reset();auto b=stage(a.store,add(edge(0,cross2)));receipt(b,0,1);representation(b.store,true);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    work_is({threshold-1,threshold-2,0,0,0,0,1},"cross-owner-move");
#else
    work_is({threshold-1,threshold-2,0,0,0,0,0},"cross-inline");
#endif
    require(Access::slots(b.store)==threshold&&Access::lookup(b.store,cross2)==threshold-1,"crossing append ID");
    prefix(a.store,b.store);require(all(b.store)==crossed_rows(),"exact crossed bag");
    const auto pin=b.store;
    const auto id=Access::lookup(pin,long_term);
    auto borrowed=std::string_view(Access::term(pin,id));const auto* address=borrowed.data();
    Access::reset();auto c=stage(pin,del(row(1))+"; "+add(edge(1,obj(2))));receipt(c,1,1);
    representation(c.store,true);prefix(pin,c.store);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    work_is({0,0,threshold,threshold-1,0,0,0},"existing-owner-share");
    require(Access::owner(c.store)==Access::owner(pin)&&Access::term(c.store,id).data()==address,
            "actual immutable owner and string share");
#else
    work_is({threshold,threshold-1,0,0,0,0,0},"existing-inline-copy");
#endif
    require(borrowed==long_term&&all(pin)==crossed_rows()&&all(c.store)==swapped_rows()&&
            ask(pin,row(1))&&!ask(c.store,row(1))&&ask(c.store,edge(1,obj(2))),"old/new exact bag and borrowed value");
    auto missing=stage(c.store,del(edge(0,"<urn:absent>")));receipt(missing,0,0);
    require(&Access::graph(missing.store)==&Access::graph(c.store),"frozen no-op graph identity");
    const Triple new1{subj(0),novel1,novel2},new2{subj(1),novel1,novel3};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    failed=false;const auto* owner=Access::owner(c.store);
    {Fault hook(1);try{(void)stage(c.store,del(edge(1,obj(2)))+"; "+add(new1));}
     catch(const std::bad_alloc&){failed=true;}}
    require(failed&&Access::owner(c.store)==owner&&!Access::lookup(c.store,novel1)&&all(c.store)==swapped_rows(),
            "first detach allocating copy failure old frozen graph untouched");
#endif
    Access::reset();auto d=stage(c.store,del(edge(1,obj(2)))+"; "+add(row(1))+"; "+add(new1)+"; "+add(new2));
    receipt(d,1,3);representation(d.store,true);prefix(c.store,d.store);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    work_is({0,0,threshold,threshold-1,threshold,threshold-1,1},"one-detach-then-refreeze");
    require(Access::owner(d.store)!=Access::owner(c.store),"novel dictionary owner distinct");
#else
    work_is({threshold,threshold-1,0,0,0,0,0},"mixed-inline-copy");
#endif
    auto expected=swapped_rows();expected.erase(edge(1,obj(2)));expected.insert(row(1));expected.insert(new1);expected.insert(new2);
    require(Access::slots(d.store)==threshold+3&&all(d.store)==expected&&all(c.store)==swapped_rows()&&
            !Access::lookup(c.store,novel1)&&borrowed==long_term,"mixed exact append and old ownership");
    auto net=stage(d.store,add(edge(0,"<urn:net-zero>"))+"; "+del(edge(0,"<urn:net-zero>")));
    receipt(net,1,1);prefix(d.store,net.store);
    require(all(net.store)==expected&&Access::slots(net.store)==threshold+4,"positive receipt netzero RDF still retains term");
    auto normalized=Access::normalize(d.store);representation(normalized,false);prefix(d.store,normalized);
    require(all(normalized)==expected&&all(d.store)==expected,"normalization materialization preserves old graph");
    return c.store;
}
void blank_detach(){
    auto s=seed(below_rows+1,true);require(Access::slots(s)==threshold,"blank threshold");
    auto r=stage(s,add(edge(1,obj(2))));receipt(r,0,1);representation(r.store,true);
    auto wanted=expected_seed(below_rows+1,true);wanted.insert(edge(1,obj(2)));
    require(all(r.store)==wanted,"blank frozen baseline");
    auto renamed=Access::rename_blank(r.store);representation(renamed,false);
    auto now=wanted;require(now.erase(row(0,true))==1,"blank rename oracle");
    now.insert({"_:frozen-renamed",predicate,long_term});
    require(all(renamed)==now&&all(r.store)==wanted,"blank detach exact old/new RDF");
    require(!Access::lookup(renamed,"_:frozen-original")&&Access::lookup(renamed,"_:frozen-renamed")&&
            Access::lookup(r.store,"_:frozen-original"),"blank detach lexical index");
}
void active_reader_pin(){
    Owner owner({2,2,10000,4*1024*1024});
    for(std::size_t i=0;i<below_rows+1;){
        auto end=std::min<std::size_t>(i+512,below_rows+1);std::string request="INSERT DATA { ";
        for(auto j=i;j<end;++j)request+=rdf(row(j))+" ";
        request+="}";auto r=owner.update(request,owner.version());
        require(r.changes.inserted==end-i&&!r.changes.deleted,"owner seed receipt");i=end;
    }
    const auto old_version=owner.version();
    Owner::Commit changed{};bool emitted=false;
    {
        auto pin=owner.pin();
        pin.select("SELECT ?o WHERE { "+subj(1)+" "+predicate+" ?o }",[&](const Store::Row& r){
            require(!emitted&&r.size()==1&&r[0]==obj(1),"old callback value");auto borrowed=r[0];
            changed=owner.update(del(row(1))+"; "+add(edge(1,obj(2))),old_version);
            require(borrowed==obj(1)&&changed.changes.deleted==1&&changed.changes.inserted==1,
                    "borrowed reader survives overlapping publication");emitted=true;
        });
        require(emitted&&pin.version()==old_version&&pin.ask("ASK WHERE { "+rdf(row(1))+" }"),"old retained pin");
        auto fresh=owner.pin();
        require(fresh.version()==changed.current&&!fresh.ask("ASK WHERE { "+rdf(row(1))+" }")&&
                fresh.ask("ASK WHERE { "+rdf(edge(1,obj(2)))+" }"),"fresh retained pin");
        bool busy=false;try{(void)owner.update(del(edge(1,obj(2))),changed.current);}catch(const Owner::Busy&){busy=true;}
        require(busy&&owner.version()==changed.current,"retention limit not bypassed");
    }
    auto restored=owner.update(del(edge(1,obj(2)))+"; "+add(row(1)),changed.current);
    require(restored.changes.deleted==1&&restored.changes.inserted==1,"release pin then commit");
}
void verify_saved(const std::filesystem::path& p,const Rows& wanted){
    auto eager=Store::open(p);representation(eager,false);
    require(all(eager)==wanted&&all(Store::open_disk(p,disk_budget))==wanted&&Store::verify(p)==wanted.size(),"eager/disk/restart exact");
}
void durable_roundtrip(const std::filesystem::path& p) {
    auto s=boundary_and_mixed();require(!std::filesystem::exists(p),"test file already exists");
    s.save(p);verify_saved(p,swapped_rows());prefix(s,Store::open(p));
}
void wal(const std::filesystem::path& p) {
    verify_saved(p,swapped_rows());auto pinned=Store::open_disk(p,disk_budget);
    const Triple after=edge(0,"<urn:wal-novel>");
    std::istringstream d(rdf(edge(0,cross2))+"\n"),a(rdf(after)+"\n");
    const auto r=Store::update_snapshot(p,d,a,disk_budget);require(r.deleted==1&&r.inserted==1,"WAL receipt");
    auto wanted=swapped_rows();wanted.erase(edge(0,cross2));wanted.insert(after);
    verify_saved(p,wanted);require(all(pinned)==swapped_rows(),"old disk pin after WAL");
    Store::checkpoint(p,disk_budget);verify_saved(p,wanted);
    auto backup=p;backup += ".backup";auto restored=p;restored += ".restored";
    require(!std::filesystem::exists(backup)&&!std::filesystem::exists(restored),"backup/restore test destination occupied");
    Store::backup(p,backup);Store::restore(backup,restored);verify_saved(restored,wanted);
    require(all(pinned)==swapped_rows(),"old disk pin after checkpoint");
}
}
int main(int argc,char** argv){
    try {
        if(argc==1){(void)boundary_and_mixed();blank_detach();active_reader_pin();}
        else if(argc==3 && std::string_view(argv[1])=="write")durable_roundtrip(argv[2]);
        else if(argc==3 && std::string_view(argv[1])=="verify")verify_saved(argv[2],swapped_rows());
        else if(argc==3 && std::string_view(argv[1])=="wal")wal(argv[2]);
        else throw std::invalid_argument("test [write|verify|wal <fresh-test-path>]");
        std::cout<<"PASS exact frozen dictionary generation, work counts, and requested compatibility mode\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
