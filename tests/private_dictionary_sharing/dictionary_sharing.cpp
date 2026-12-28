// Private S2 structural fixture, never production or installed.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include "storage/memory_generation.hpp"
#include <algorithm>
#include <exception>
#include <filesystem>
#include <future>
#include <iostream>
#include <memory>
#include <new>
#include <set>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <tuple>
#include <vector>

using triplebit::Store;
using triplebit::Id;
using triplebit::detail::Graph;
using triplebit::experimental::MemorySession;
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;
void need(bool b,const char* m) {if(!b) throw std::runtime_error(m);}
constexpr auto A="<urn:a>",B="<urn:b>",C="<urn:c>",P="<urn:p>",Q="<urn:q>";
const std::string hello="\"hello\"", french="\"bonjour\"@fr",
    typed="\"01\"^^<http://www.w3.org/2001/XMLSchema#integer>",
    long_unicode="\""+std::string(2048,'x')+"汉字🙂\"@zh";
Rows initial() {return {{A,P,B},{B,P,C},{C,Q,A},{A,Q,hello},{B,Q,french},{C,Q,typed},{B,Q,long_unicode}};}
std::string nt(const Triple& row) {auto& [s,p,o]=row;return s+" "+p+" "+o+" .\n";}
std::string body(const Rows& rows) {std::string r;for(const auto& row:rows)r+=nt(row);return r;}
Store make(const Rows& rows) {std::istringstream in(body(rows));return Store::build(in);}
triplebit::Query query(const std::string& q) {std::istringstream in(q);return triplebit::parse_query(in);}
Rows all(const Store& s) {
    Rows out;std::size_t n=0;
    s.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
        need(r.size()==3,"row width");out.emplace(std::string(r[0]),std::string(r[1]),std::string(r[2]));++n;
    });
    need(n==out.size()&&n==s.size(),"full bag cardinality");return out;
}
void exact(const Store& s,const Rows& r) {need(all(s)==r,"full bag mismatch");}
MemorySession::Staged stage(const Store& s,const std::string& q,bool share,std::stop_token stop={}) {
    std::istringstream in(q);
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    return MemorySession::stage(s,in,stop,share);
#else
    need(!share,"ABI off cannot opt in");
    return MemorySession::stage(s,in,stop);
#endif
}
void counts(const MemorySession::Staged& s,std::uint64_t d,std::uint64_t i) {
    need(s.changes.deleted==d&&s.changes.inserted==i,"update acknowledgment");
}
namespace triplebit::detail {
struct DictionarySharingTestAccess {
    static const Graph& graph(const Store& s) {return *s.graph_;}
    static bool same_graph(const Store& a,const Store& b) {return a.graph_==b.graph_;}
    static std::vector<std::string> terms(const Store& s) {
        const auto& g=graph(s);
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
        auto t=g.dictionary_terms();
        const auto& ids=g.dictionary_read().ids;
#else
        auto t=g.dictionary_;
        const auto& ids=g.ids_;
#endif
        need(!t.empty()&&t[0].empty()&&ids.size()+1==t.size(),"ID0/map cardinality");
        need(g.lookup("")==0&&g.term(0).empty(),"ID0 empty");
        for(std::size_t i=1;i<t.size();++i) {
            need(!t[i].empty()&&g.lookup(t[i])==i&&g.term(static_cast<Id>(i))==t[i],"lexical ID bijection");
            need(ids.at(t[i])==i,"map bijection");
        }
        return t;
    }
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    using Weak=std::weak_ptr<Graph::Dictionary>;
    static bool sharing(const Store& s) {return std::holds_alternative<Graph::SharedDictionary>(graph(s).dictionary_slot_);}
    static const void* address(const Graph& g) {return &g.dictionary_read();}
    static const void* address(const Store& s) {return address(graph(s));}
    static Weak weak(const Store& s) {return std::get<Graph::SharedDictionary>(graph(s).dictionary_slot_);}
#else
    static bool sharing(const Store&) {return false;}
#endif
};
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
extern thread_local void (*dictionary_test_after_append)(const Graph&);
#endif
}
using Inspect=triplebit::detail::DictionarySharingTestAccess;
void stable(const Store& old,const Store& now,std::size_t extra) {
    const auto a=Inspect::terms(old),b=Inspect::terms(now);
    need(b.size()==a.size()+extra&&std::equal(a.begin(),a.end(),b.begin()),"existing lexical IDs unchanged");
}
constexpr auto replace="DELETE DATA { <urn:a> <urn:p> <urn:b> . }; INSERT DATA { <urn:a> <urn:p> <urn:c> . }";
constexpr auto restore="DELETE DATA { <urn:a> <urn:p> <urn:c> . }; INSERT DATA { <urn:a> <urn:p> <urn:b> . }";
constexpr auto novel="INSERT DATA { <urn:new-s> <urn:new-p> <urn:new-o> . }";
constexpr auto erase_novel="DELETE DATA { <urn:new-s> <urn:new-p> <urn:new-o> . }";
const Triple new_row{"<urn:new-s>","<urn:new-p>","<urn:new-o>"};

#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
static thread_local std::vector<const void*>* addresses=nullptr;
static thread_local int fail_after=0,calls=0;
static thread_local std::stop_source* cancel_source=nullptr;
void after_append(const Graph& g) {
    ++calls;
    if(addresses) addresses->push_back(Inspect::address(g));
    if(cancel_source) cancel_source->request_stop();
    // Simulate an allocation failing after term append, before map insertion.
    // This is a deterministic exception-injection test, not real OOM pressure.
    if(fail_after==calls) throw std::bad_alloc();
}
struct Hook {
    Hook(std::vector<const void*>* a=nullptr,int fail=0,std::stop_source* c=nullptr) {
        addresses=a;fail_after=fail;calls=0;cancel_source=c;
        triplebit::detail::dictionary_test_after_append=after_append;
    }
    ~Hook() {triplebit::detail::dictionary_test_after_append=nullptr;addresses=nullptr;fail_after=0;cancel_source=nullptr;}
};
void old_callback(Store old,Store& published,const Rows& expected_old,const Rows& expected_new) {
    const auto weak=Inspect::weak(old);
    std::promise<bool> ready;auto admitted=ready.get_future();
    std::promise<void> release;auto unblock=release.get_future().share();
    std::exception_ptr failure; bool signalled=false;Rows found;std::size_t n=0;
    std::jthread reader([&]{
        try {
            old.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
                need(r.size()==3,"old callback width");
                if(!signalled&&r[2]==long_unicode){
                    const std::string_view held=r[2];const std::string bytes(held);
                    signalled=true;ready.set_value(true);unblock.wait();
                    need(held==bytes,"borrowed lexical view changed while old query active");
                }
                found.emplace(std::string(r[0]),std::string(r[1]),std::string(r[2]));++n;
            });
        } catch(...) {failure=std::current_exception();}
        if(!signalled)ready.set_value(false);
    });
    try {
        need(admitted.get(),"reader entered callback");
        const auto next=stage(published,novel,true);
        counts(next,0,1);
        need(Inspect::address(old)!=Inspect::address(next.store),"new-ID stage must detach");
        published=next.store;
        exact(published,expected_new);
        need(!weak.expired(),"old dictionary died during callback");
    } catch(...) {release.set_value();reader.join();throw;}
    release.set_value();reader.join();
    if(failure)std::rethrow_exception(failure);
    need(n==found.size()&&found==expected_old,"old callback exact bag");
}
#endif

void deterministic(bool share) {
    auto expected=initial();auto original=make(expected);
    need(!Inspect::sharing(original),"default build not inline");Inspect::terms(original);
    auto changed=stage(original,replace,share);counts(changed,1,1);
    expected.erase({A,P,B});expected.emplace(A,P,C);
    exact(changed.store,expected);exact(original,initial());stable(original,changed.store,0);
    need(Inspect::sharing(changed.store)==share,"opt-in only sharing");
    auto current=stage(changed.store,restore,share);counts(current,1,1);expected=initial();
    exact(current.store,expected);stable(changed.store,current.store,0);
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    if(share)need(Inspect::address(current.store)==Inspect::address(changed.store),"existing IDs reuse exact dictionary");
#endif
    for(const auto* q:{"INSERT DATA { <urn:a> <urn:p> <urn:b> . }",
                       "DELETE DATA { <urn:missing> <urn:p> <urn:b> . }",
                       "INSERT DATA { <urn:a> <urn:q> \"h\\u0065llo\" . }",
                       "INSERT DATA { <urn:b> <urn:q> \"bonjour\"@FR . }"}) {
        auto z=stage(current.store,q,share);counts(z,0,0);
        need(Inspect::same_graph(z.store,current.store),"noop must preserve original graph object");exact(z.store,expected);
    }
    auto net=stage(current.store,"INSERT DATA { <urn:a> <urn:p> <urn:c> . }; DELETE DATA { <urn:a> <urn:p> <urn:c> . }",share);
    counts(net,1,1);exact(net.store,expected);stable(current.store,net.store,0);
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    if(share) {
        need(Inspect::address(current.store)==Inspect::address(net.store),"net edit with existing IDs retains dictionary");
        auto inline_next=stage(current.store,replace,false);
        need(!Inspect::sharing(inline_next.store)&&Inspect::sharing(current.store),"default stage de-shares only private graph");
        stable(current.store,inline_next.store,0);
    }
    std::vector<const void*> appended;
    auto fresh=[&]{Hook hook(&appended);return stage(current.store,novel,share);}();
    need(appended.size()==3&&appended[0]==appended[1]&&appended[1]==appended[2],"one dictionary object across new s/p/o inserts");
    if(share)need(appended[0]!=Inspect::address(current.store)&&appended[0]==Inspect::address(fresh.store),"detached dictionary identity");
#else
    auto fresh=stage(current.store,novel,share);
#endif
    counts(fresh,0,1);stable(current.store,fresh.store,3);
    auto expanded=expected;expanded.insert(new_row);exact(fresh.store,expanded);exact(current.store,expected);
    auto deleted=stage(fresh.store,erase_novel,share);
    counts(deleted,1,0);exact(deleted.store,expected);stable(fresh.store,deleted.store,0);
    auto reinserted=stage(deleted.store,novel,share);
    counts(reinserted,0,1);exact(reinserted.store,expanded);stable(deleted.store,reinserted.store,0);
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    if(share)need(Inspect::address(fresh.store)==Inspect::address(deleted.store)&&Inspect::address(deleted.store)==Inspect::address(reinserted.store),"orphan ID reuse without detach");
#endif
    const auto baseline_terms=Inspect::terms(current.store);
    std::stop_source pre;pre.request_stop();
    bool cancelled=false;
    try{(void)stage(current.store,novel,share,pre.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    need(cancelled,"pre-cancellation");
    bool invalid=false;
    try{(void)stage(current.store,std::string(novel)+"; CLEAR DEFAULT",share);}
    catch(const std::invalid_argument&){invalid=true;}
    need(invalid,"unsupported request rejection");
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    {
        std::stop_source late;Hook hook(nullptr,0,&late);bool rejected=false;
        try{(void)stage(current.store,novel,share,late.get_token());}
        catch(const std::runtime_error& e){rejected=std::string(e.what())=="query cancelled";}
        need(rejected&&calls>0&&late.stop_requested(),"mid-stage cancellation after actual append");
    }
    {
        Hook hook(nullptr,2);bool rejected=false;
        try{(void)stage(current.store,novel,share);}
        catch(const std::bad_alloc&){rejected=true;}
        need(rejected&&calls==2,"injected bad_alloc after first append and during second");
    }
#endif
    exact(current.store,expected);need(Inspect::terms(current.store)==baseline_terms,"rollback lexical ID inventory unchanged");
    auto retry=stage(current.store,novel,share);counts(retry,0,1);exact(retry.store,expanded);stable(current.store,retry.store,3);
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    if(share) {
        Inspect::Weak weak;
        Store latest;
        {
            auto owner=stage(original,replace,true);counts(owner,1,1);
            auto restored=stage(owner.store,restore,true);counts(restored,1,1);
            weak=Inspect::weak(restored.store);latest=restored.store;
            old_callback(restored.store,latest,expected,expanded);
            need(!weak.expired(),"retired dictionary remains while any old owner alive");
        }
        need(weak.expired(),"retired dictionary released by last actual owner");
        exact(latest,expanded);
    }
#endif
}

void owner_default_rollback() {
    using Owner=triplebit::experimental::MemoryGenerationOwner;
    Owner owner({2,3,100,1024*1024});
    const auto v0=owner.version();
    const auto seeded=owner.update("INSERT DATA { "+body(initial())+" }",v0);
    need(seeded.current.revision==v0.revision+1&&seeded.changes.inserted==initial().size(),"owner seed");
    const auto stable=owner.version();auto pin=owner.pin();
    auto read=[&](const auto& p){
        Rows r;std::size_t count=0;
        p.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const Store::Row& row){
            need(row.size()==3,"owner row width");r.emplace(std::string(row[0]),std::string(row[1]),std::string(row[2]));++count;
        });need(count==r.size(),"owner duplicates");return r;
    };
    need(read(pin)==initial(),"owner old pin exact");
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
    {
        Hook hook(nullptr,2);bool rejected=false;
        try{(void)owner.update(novel,stable);}catch(const std::bad_alloc&){rejected=true;}
        need(rejected&&calls==2,"owner injected bad_alloc");
    }
    {
        std::stop_source late;Hook hook(nullptr,0,&late);bool rejected=false;
        try{(void)owner.update(novel,stable,late.get_token());}
        catch(const std::runtime_error& e){rejected=std::string(e.what())=="query cancelled";}
        need(rejected&&calls>0,"owner mid-stage cancel");
    }
#else
    std::stop_source pre;pre.request_stop();bool rejected=false;
    try{(void)owner.update(novel,stable,pre.get_token());}
    catch(const std::runtime_error& e){rejected=std::string(e.what())=="query cancelled";}
    need(rejected,"stock owner pre-cancel");
#endif
    need(owner.version()==stable&&read(pin)==initial()&&read(owner.pin())==initial(),"owner rollback revision and exact RDF");
    const auto next=owner.update(novel,stable);auto expected=initial();expected.insert(new_row);
    need(next.previous==stable&&next.current.revision==stable.revision+1&&next.changes.inserted==1,"owner fresh commit");
    need(read(pin)==initial()&&read(owner.pin())==expected,"owner old/new pin exact");
}

void durable(const std::string& mode,const std::filesystem::path& root) {
    auto wanted=initial();const auto db=root/"fixture.tb", backup=root/"backup.tb", restored=root/"restored.tb";
    constexpr std::size_t budget=64*1024*1024;
    auto verify=[&](const auto& file,const Rows& expected){
        need(Store::verify(file)==expected.size(),"durable count");
        exact(Store::open(file),expected);exact(Store::open_disk(file,budget),expected);
    };
    if(mode=="seed"){
        need(!std::filesystem::exists(db),"fresh path");make(wanted).save(db);verify(db,wanted);
    } else if(mode=="read-seed") {
        verify(db,wanted);
    } else if(mode=="wal"){
        verify(db,wanted);
        const Store old=Store::open_disk(db,budget);
        auto stale=Store::begin_disk(db,budget);
        std::istringstream stale_input("<urn:stale> <urn:p> <urn:a> .\n");
        need(stale.apply(stale_input,Store::Edit::Insert)==1,"stale staged write");
        std::istringstream d(nt({A,P,B})),i(nt({A,P,C})+nt(new_row));
        const auto receipt=Store::update_snapshot(db,d,i,budget);
        need(receipt.deleted==1&&receipt.inserted==2,"WAL receipt");
        bool rejected=false;try{(void)stale.commit();}catch(const std::runtime_error& e){rejected=std::string(e.what())=="transaction conflict: database changed after begin";}
        need(rejected,"stale transaction refused");exact(old,wanted);
        wanted.erase({A,P,B});wanted.emplace(A,P,C);wanted.insert(new_row);verify(db,wanted);
    } else if(mode=="read-wal-close"){
        wanted.erase({A,P,B});wanted.emplace(A,P,C);wanted.insert(new_row);verify(db,wanted);
        const Store old=Store::open_disk(db,budget);
        Store::checkpoint(db,budget);verify(db,wanted);exact(old,wanted);
        need(!std::filesystem::exists(backup)&&!std::filesystem::exists(restored),"fresh backup paths");
        Store::backup(db,backup);Store::restore(backup,restored);verify(restored,wanted);
    } else if(mode=="read-restored"){
        wanted.erase({A,P,B});wanted.emplace(A,P,C);wanted.insert(new_row);verify(db,wanted);verify(restored,wanted);
    } else need(false,"unexpected durable mode");
}
int main(int argc,char** argv) {
    try{
        std::string start;need(static_cast<bool>(std::getline(std::cin,start))&&start=="START","strict fixture START gate");
        std::cout<<"READY dictionary-sharing-test-v1\n"<<std::flush;
        if(argc==2&&std::string(argv[1])=="inline"){deterministic(false);owner_default_rollback();}
#ifdef TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING
        else if(argc==2&&std::string(argv[1])=="share")deterministic(true);
#endif
        else if(argc==3)durable(argv[1],argv[2]);
        else need(false,"usage: inline|share or durable mode private-root");
        std::cout<<"PASS "<<argv[1]<<"\n"<<std::flush;
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
