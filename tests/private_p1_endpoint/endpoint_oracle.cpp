// Private friend-overlay oracle: not a timed binary. Uniform compile switch.
#include "storage/graph.hpp"
#include "storage/memory_generation.hpp"
#include "storage/memory_session.hpp"
#include <filesystem>
#include <iostream>
#include <map>
#include <new>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <tuple>
namespace triplebit::detail {
struct EndpointDeltaTestAccess {
    static const Graph& graph(const Store& s) { return *s.graph_; }
    static const void* owner(const Store& s) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        return graph(s).frozen_endpoints_.get();
#else
        (void)s; return nullptr;
#endif
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    inline static thread_local unsigned phase=0;
    inline static thread_local std::stop_source* cancel=nullptr;
    static void fault(unsigned n){
        if(n==phase){if(cancel)cancel->request_stop();else throw std::bad_alloc();}
    }
    static void arm(unsigned n,std::stop_source* stop=nullptr){phase=n;cancel=stop;Graph::endpoint_test_fault_=&fault;}
    static void disarm(){Graph::endpoint_test_fault_=nullptr;phase=0;cancel=nullptr;}
#endif
    static std::size_t overrides(const Store& s) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        return graph(s).incoming_overrides_.size();
#else
        (void)s; return 0;
#endif
    }
    static bool wellformed(const Store& s) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        const auto& g=graph(s);
        if(!g.frozen_endpoints_)return g.incoming_overrides_.empty();
        if(!g.outgoing_.empty()||!g.incoming_.empty()||g.incoming_overrides_.size()>1024)return false;
        Id previous=0;
        for(const auto& [id,value]:g.incoming_overrides_){
            if(id<=previous)return false;
            previous=id;
            const auto p=g.frozen_endpoints_->incoming.find(id);
            const auto original=p==g.frozen_endpoints_->incoming.end()?0:p->second.total;
            if(original==(value?value->total:0))return false;
        }
#endif
        return true;
    }
    static std::uint64_t actual(const Store& s,std::string_view lexical,bool incoming) {
        const auto& g=graph(s); const auto id=g.lookup(lexical);
        if(!id)return 0;
        const auto* p=incoming?g.posting(g.incoming_,id):g.posting(g.outgoing_,id);
        if(!p)return 0;
        const auto count=g.eager_count(incoming?0:id,0,incoming?id:0);
        if(p->total!=count)throw std::runtime_error("posting/count mismatch");
        const auto groups=g.eager_predicate_counts(incoming?0:id,incoming?id:0,65536,{});
        std::uint64_t sum=0;Graph::Posting::Iterator it;
        for(const auto& [pred,degree]:groups){
            if(p->degree(pred)!=degree||it.next(*p)!=pred)throw std::runtime_error("posting iterator/degree mismatch");
            sum+=degree;
        }
        if(sum!=count||groups.size()!=p->size())throw std::runtime_error("posting group cardinality mismatch");
        return count;
    }
};
}
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Access=triplebit::detail::EndpointDeltaTestAccess;
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;
void require(bool v,const char* message){if(!v)throw std::runtime_error(message);}
const std::string p="<urn:p1:p>";
std::string subject(unsigned i){return "<urn:p1:s"+std::to_string(i)+">";}
std::string object(unsigned i){return "<urn:p1:o"+std::to_string(i)+">";}
Triple edge(unsigned i,unsigned j){return {subject(i),p,object(j)};}
std::string rdf(const Triple& t){return std::get<0>(t)+" "+std::get<1>(t)+" "+std::get<2>(t)+" .";}
std::string add(const Triple& t){return "INSERT DATA { "+rdf(t)+" }";}
std::string del(const Triple& t){return "DELETE DATA { "+rdf(t)+" }";}
auto stage(const Store& s,std::string request,std::stop_token stop={}){
    std::istringstream in(std::move(request));return MemorySession::stage(s,in,stop);
}
void receipt(const MemorySession::Staged& r,std::uint64_t d,std::uint64_t i){
    require(r.changes.deleted==d&&r.changes.inserted==i,"exact receipt");
}
Store seed(const Rows& rows){
    std::ostringstream out;for(const auto& t:rows)out<<rdf(t)<<"\n";
    std::istringstream in(out.str());return Store::build(in);
}
void exact(const Store& s,const Rows& wanted){
    Rows got;std::size_t count=0;
    std::istringstream q("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    s.select(triplebit::parse_query(q),[&](const Store::Row& row){
        require(row.size()==3,"row width");got.emplace(row[0],row[1],row[2]);++count;
    });
    require(count==wanted.size()&&got==wanted,"exact RDF bag");
    std::map<std::string,std::uint64_t> outgoing,incoming;
    for(const auto& [subject,predicate,object]:wanted){++outgoing[subject];++incoming[object];}
    for(unsigned i=0;i<8192;++i){
        const auto a=subject(i),b=object(i);
        require(Access::actual(s,a,false)==outgoing[a]&&Access::actual(s,b,true)==incoming[b],"exact endpoint degree");
    }
    require(Access::wellformed(s),"endpoint representation");
}
void representation(const Store& s,const void* expected,std::size_t count){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    require(Access::owner(s)==expected&&Access::overrides(s)==count,"owner/overlay identity");
#else
    (void)expected;(void)count;require(!Access::owner(s)&&!Access::overrides(s),"OFF inline");
#endif
}
Store swap(const Store& s,Rows& wanted,const Triple& before,const Triple& after){
    auto r=stage(s,del(before)+"; "+add(after));receipt(r,1,1);
    require(wanted.erase(before)==1&&wanted.insert(after).second,"test exact set change");return r.store;
}
struct Temp {
    std::filesystem::path path;
    Temp(){
        std::random_device rng;
        for(unsigned i=0;i<64;++i){
            auto test=std::filesystem::temp_directory_path()/("triplebit-p1-"+std::to_string(rng())+"-"+std::to_string(i));
            if(std::filesystem::create_directory(test)){path=std::move(test);return;}
        }
        throw std::runtime_error("cannot reserve unique test directory");
    }
    ~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}
};
void verify_saved(const std::filesystem::path& path,const Rows& expected){
    auto eager=Store::open(path);
    exact(eager,expected);require(Store::verify(path)==expected.size(),"snapshot verification");
    auto disk=Store::open_disk(path,2*1024*1024);
    Rows got;std::size_t count=0;std::istringstream q("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    disk.select(triplebit::parse_query(q),[&](const Store::Row& row){got.emplace(row[0],row[1],row[2]);++count;});
    require(got==expected&&count==expected.size(),"disk snapshot exact");
}
void durable(const Store& s,const Rows& expected){
    Temp temp;const auto path=temp.path/"graph.tb";
    s.save(path);verify_saved(path,expected);
}
Rows cross_rows(){
    Rows wanted;for(unsigned i=0;i<8192;++i)wanted.insert(edge(i,i));
    wanted.insert(edge(0,1));wanted.erase(edge(1,1));wanted.insert(edge(1,4097));
    return wanted;
}
void cross_write(const std::filesystem::path& path){
    Rows wanted;for(unsigned i=0;i<8192;++i)wanted.insert(edge(i,i));
    auto init=stage(seed(wanted),add(edge(0,1)));receipt(init,0,1);wanted.insert(edge(0,1));
    auto store=swap(init.store,wanted,edge(1,1),edge(1,4097));
    require(wanted==cross_rows(),"cross oracle source");
    store.save(path);verify_saved(path,wanted);
}
void cross_wal(const std::filesystem::path& path){
    auto wanted=cross_rows();verify_saved(path,wanted);
    auto pinned=Store::open_disk(path,2*1024*1024);
    const Triple replacement{subject(1),p,"<urn:p1:wal>"};
    std::istringstream d(rdf(edge(1,4097))+"\n"),a(rdf(replacement)+"\n");
    auto r=Store::update_snapshot(path,d,a,2*1024*1024);
    require(r.deleted==1&&r.inserted==1,"cross WAL receipt");
    wanted.erase(edge(1,4097));wanted.insert(replacement);verify_saved(path,wanted);
    Store::checkpoint(path,2*1024*1024);verify_saved(path,wanted);
    auto backup=path;backup+=".backup";auto restored=path;restored+=".restored";
    Store::backup(path,backup);Store::restore(backup,restored);verify_saved(restored,wanted);
    std::istringstream query("ASK WHERE { "+rdf(edge(1,4097))+" }");
    require(pinned.ask(triplebit::parse_query(query)),"retained old disk pin");
}
void active_reader(){
    using Owner=triplebit::experimental::MemoryGenerationOwner;
    Owner owner({2,2,10000,4*1024*1024});
    for(unsigned i=0;i<8192;i+=512){
        std::string req="INSERT DATA { ";
        for(unsigned j=i;j<i+512;++j)req+=rdf(edge(j,j))+" ";
        req+="}";auto r=owner.update(req,owner.version());require(r.changes.inserted==512&&!r.changes.deleted,"seed owner receipt");
    }
    const auto version=owner.version();Owner::Commit changed{};bool emitted=false;
    {
        auto pin=owner.pin();
        pin.select("SELECT ?s WHERE { ?s "+p+" "+object(1)+" }",[&](const Store::Row& row){
            require(!emitted&&row.size()==1&&row[0]==subject(1),"incoming old callback");
            auto borrowed=row[0];changed=owner.update(del(edge(1,1))+"; "+add(edge(1,4097)),version);
            require(borrowed==subject(1)&&changed.changes.deleted==1&&changed.changes.inserted==1,"old posting pin survives update");
            emitted=true;
        });
        require(emitted&&pin.version()==version&&pin.ask("ASK WHERE { "+rdf(edge(1,1))+" }"),"old retained reader exact");
        auto fresh=owner.pin();require(fresh.version()==changed.current&&!fresh.ask("ASK WHERE { "+rdf(edge(1,1))+" }")&&fresh.ask("ASK WHERE { "+rdf(edge(1,4097))+" }"),"fresh reader exact");
        bool busy=false;try{(void)owner.update(del(edge(1,4097)),changed.current);}catch(const Owner::Busy&){busy=true;}
        require(busy&&owner.version()==changed.current,"retention limit unchanged");
    }
    auto restored=owner.update(del(edge(1,4097))+"; "+add(edge(1,1)),changed.current);
    require(restored.changes.deleted==1&&restored.changes.inserted==1,"release pin then commit");
}
void fault_controls(const Store& active,const Rows& wanted){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    auto root=Access::owner(active);
    const auto request=del(edge(10,10))+"; "+add(edge(10,4106));
    // The removed endpoint becomes a tombstone: use two positive postings
    // in a separate update to exercise both allocation hooks.
    for(unsigned phase: {2U,4U,5U,6U}){
        Access::arm(phase);bool failed=false;
        try{(void)stage(active,request);}catch(const std::bad_alloc&){failed=true;}
        Access::disarm();require(failed,"fault propagation");
        require(Access::owner(active)==root&&Access::overrides(active)==0,"fault old owner unchanged");
        exact(active,wanted);
    }
    std::stop_source stop;Access::arm(6,&stop);bool cancelled=false;
    try{(void)stage(active,request,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    Access::disarm();require(cancelled,"post-overlay cancellation");exact(active,wanted);
    // Seed already has object1 degree two and object4097 degree one.
    // Changing subject0's extra edge creates two nonzero overrides.
    Access::arm(3);bool failed=false;
    try{(void)stage(active,del(edge(0,1))+"; "+add(edge(0,4097)));}catch(const std::bad_alloc&){failed=true;}
    Access::disarm();require(failed,"first posting allocation fault");exact(active,wanted);
    Access::arm(1);failed=false;
    try{(void)stage(active,add(edge(10,11)));}catch(const std::bad_alloc&){failed=true;}
    Access::disarm();require(failed,"root freeze allocation fault");exact(active,wanted);
    auto expected=wanted;auto recovered=swap(active,expected,edge(10,10),edge(10,4106));
    representation(recovered,root,2);exact(recovered,expected);
#else
    (void)active;(void)wanted;
#endif
}
void unsupported(const Store& base,const Rows& expected){
    const Triple typed{subject(10),p,"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"};
    const Triple other{subject(11),"<urn:p1:other>",object(11)};
    auto check=[&](const std::string& request,Rows desired,std::uint64_t d,std::uint64_t i,bool frozen){
        auto r=stage(base,request);receipt(r,d,i);exact(r.store,desired);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        require((Access::owner(r.store)!=nullptr)==frozen&&Access::owner(r.store)!=Access::owner(base),"unsupported fallback");
        require(Access::overrides(r.store)==0,"fallback empty overlay");
#else
        (void)frozen;
#endif
    };
    auto one=expected;one.erase(edge(10,10));check(del(edge(10,10)),one,1,0,true);
    auto two=expected;two.erase(edge(10,10));two.insert(typed);check(del(edge(10,10))+"; "+add(typed),two,1,1,true);
    auto multi=expected;multi.insert(other);check(add(other),multi,0,1,false);
    // BLANK insertion creates a fresh lexical label; check exact count and
    // all original triples via ASK rather than inventing its scoped name.
    auto blank=stage(base,"INSERT DATA { "+subject(20)+" "+p+" _:p1fresh . }");receipt(blank,0,1);
    require(blank.store.size()==expected.size()+1&&Access::actual(blank.store,subject(20),false)==2,"blank fallback");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    require(Access::owner(blank.store)!=Access::owner(base)&&!Access::overrides(blank.store),"blank rebuild");
#endif
    exact(base,expected);
    Rows small;for(unsigned i=0;i<128;++i)small.insert(edge(i,i));
    auto s=seed(small);auto change=stage(s,add(edge(0,1)));receipt(change,0,1);
    require(!Access::owner(change.store),"small remains inline");
    Rows dense;for(unsigned i=0;i<64;++i)for(unsigned j=0;j<64;++j)dense.insert(edge(i,j));
    auto ds=seed(dense);auto dc=stage(ds,add(edge(0,64)));receipt(dc,0,1);
    require(!Access::owner(dc.store),"dense low-endpoint remains inline");
}
void run(){
    Rows wanted;for(unsigned i=0;i<8192;++i)wanted.insert(edge(i,i));
    auto seed_store=seed(wanted);
    // A changed stage, not initial build, freezes the canonical owner.
    const auto extra=edge(0,1);
    auto initial=stage(seed_store,add(extra));receipt(initial,0,1);
    wanted.insert(extra);auto active=initial.store;auto root=Access::owner(active);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    require(root!=nullptr,"initial owner");
#endif
    exact(active,wanted);fault_controls(active,wanted);unsupported(active,wanted);const auto old=active;const auto old_rows=wanted;
    active=swap(active,wanted,edge(0,0),edge(0,4096));
    representation(active,root,2);exact(active,wanted);exact(old,old_rows);
    active=swap(active,wanted,edge(0,4096),edge(0,0));
    representation(active,root,0);exact(active,wanted);
    const auto noop=stage(active,add(edge(0,0)));receipt(noop,0,0);
    require(&Access::graph(noop.store)==&Access::graph(active),"no-op identity");
    for(unsigned i=1;i<=511;++i)active=swap(active,wanted,edge(i,i),edge(i,4096+i));
    representation(active,root,1022);
    active=swap(active,wanted,edge(512,512),edge(512,4097));
    representation(active,root,1023);
    active=swap(active,wanted,edge(513,513),edge(513,4097));
    representation(active,root,1024);exact(active,wanted);durable(active,wanted);
    auto capped=active;const auto capped_rows=wanted;
    active=swap(active,wanted,edge(514,514),edge(514,4610));
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    require(Access::owner(active)&&Access::owner(active)!=root,"cap full rebuild");
#endif
    representation(active,Access::owner(active),0);exact(active,wanted);exact(capped,capped_rows);
    // Existing-ID different subject is intentionally unsupported.
    const auto different=stage(active,del(edge(515,515))+"; "+add(edge(516,515)));receipt(different,1,1);
    wanted.erase(edge(515,515));wanted.insert(edge(516,515));
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    require(Access::owner(different.store)!=Access::owner(active),"different-subject fallback");
#endif
    exact(different.store,wanted);active=different.store;
    const Triple novel{subject(517),p,"<urn:p1:novel>"};
    const auto novelty=stage(active,del(edge(517,517))+"; "+add(novel));receipt(novelty,1,1);
    wanted.erase(edge(517,517));wanted.insert(novel);
    require(Access::actual(novelty.store,"<urn:p1:novel>",true)==1,"novel degree");
    exact(novelty.store,wanted);
    std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{(void)stage(novelty.store,add(edge(518,519)),stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled,"cancellation");exact(novelty.store,wanted);exact(old,old_rows);
}
}
int main(int argc,char** argv){try{
    if(argc==1){run();active_reader();}
    else if(argc==3&&std::string_view(argv[1])=="write")cross_write(argv[2]);
    else if(argc==3&&std::string_view(argv[1])=="verify")verify_saved(argv[2],cross_rows());
    else if(argc==3&&std::string_view(argv[1])=="wal")cross_wal(argv[2]);
    else throw std::invalid_argument("test [write|verify|wal path]");
    std::cout<<"PASS endpoint owner/overlay/receipt/cap/RDF oracle\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
