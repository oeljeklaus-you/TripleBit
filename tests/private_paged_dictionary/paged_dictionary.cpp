// Private friend overlay fixture. Not a product test or ABI change.
#include "storage/graph.hpp"
#include "storage/memory_generation.hpp"
#include "storage/memory_session.hpp"

#include <filesystem>
#include <future>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string_view>
#include <thread>
#include <tuple>
#include <utility>
#include <vector>

namespace triplebit::detail {
struct PagedMemoryDictionaryTestAccess {
    static const Graph& graph(const Store& store) { return *store.graph_; }
    static const auto* root(const Store& store) {
#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
        return graph(store).paged_dictionary_.get();
#else
        (void)store;
        return static_cast<const void*>(nullptr);
#endif
    }
    static std::size_t inline_terms(const Store& store) { return graph(store).dictionary_.size(); }
    static std::size_t inline_ids(const Store& store) { return graph(store).ids_.size(); }
    static std::size_t size(const Store& store) { return graph(store).dictionary_size(); }
    static const std::string& term(const Store& store, std::size_t id) { return graph(store).dictionary_at(id); }
    static Id lookup(const Store& store, std::string_view term) { return graph(store).lookup(term); }
#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
    using Directory = PagedMemoryDictionary;
    static std::size_t page_size() { return Directory::page_terms; }
    static std::size_t shards() { return Directory::shard_count; }
    static const void* page(const Directory& d,std::size_t i) {return d.pages_.at(i).get();}
    static std::size_t pages(const Directory& d) { return d.pages_.size(); }
    static std::size_t shard_for(std::string_view term) { return Directory::shard_for(term); }
    static const void* shard(const Directory& d,std::size_t i) {return d.shards_.at(i).get();}
    static std::size_t bucket(const Directory& d,const std::string& key) {
        return d.shards_.at(shard_for(key))->bucket(key);
    }
    static std::size_t buckets(const Directory& d,std::size_t shard) {
        return d.shards_.at(shard)->bucket_count();
    }
    static void fail() { Directory::test_after_index_insert_ = [] { throw std::bad_alloc(); }; }
    inline static thread_local std::stop_source* cancel_source_ = nullptr;
    static void cancel(std::stop_source& source) {
        cancel_source_=&source;
        Directory::test_after_index_insert_ = [] { cancel_source_->request_stop(); };
    }
    static void reset() { Directory::test_after_index_insert_=nullptr;cancel_source_=nullptr; }
    static Store convert_back(const Store& store) {
        auto graph = std::make_shared<Graph>(*store.graph_);
        graph->materialize_inline_dictionary();
        return Store(std::move(graph));
    }
#endif
};
}

namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Access=triplebit::detail::PagedMemoryDictionaryTestAccess;
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;
void require(bool b,const char* error) { if(!b) throw std::runtime_error(error); }
const char* query="SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
const std::string long_iri="<urn:long:"+std::string(256,'x')+">";
MemorySession::Staged stage(const Store& store,const std::string& text,std::stop_token stop={}) {
    std::istringstream in(text);
    return MemorySession::stage(store,in,stop);
}
Rows all(const Store& store) {
    std::istringstream in(query);
    Rows rows;std::size_t n=0;
    store.select(triplebit::parse_query(in),[&](const Store::Row& row){
        require(row.size()==3,"row width");
        rows.emplace(std::string(row[0]),std::string(row[1]),std::string(row[2]));++n;
    });
    require(rows.size()==n&&n==store.size(),"row multiplicity");return rows;
}
using PairRows=std::multiset<std::pair<std::string,std::string>>;
PairRows endpoints(const Store& store,const std::string& text) {
    std::istringstream in(text);PairRows found;
    store.select(triplebit::parse_query(in),[&](const Store::Row& row){
        require(row.size()==2,"endpoint row shape");
        found.emplace(std::string(row[0]),std::string(row[1]));
    });
    return found;
}
void same_prefix(const Store& a,const Store& b) {
    require(Access::size(b)>=Access::size(a),"IDs truncated");
    for (std::size_t id=0;id<Access::size(a);++id) {
        require(Access::term(a,id)==Access::term(b,id),"ID mapping changed");
        if(id)require(Access::lookup(b,Access::term(a,id))==id,"lexical mapping changed");
    }
}
void exact_receipt(const MemorySession::Staged& r,std::uint64_t d,std::uint64_t i) {
    require(r.changes.deleted==d&&r.changes.inserted==i,"receipt");
}

#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
std::string label(std::string prefix,std::size_t n) { return "<urn:"+prefix+":"+std::to_string(n)+">"; }
std::string choose(std::string prefix,std::size_t wanted) {
    for(std::size_t n=0;n<100000;++n) {
        auto v=label(prefix,n);if(Access::shard_for(v)==wanted)return v;
    }
    throw std::runtime_error("bounded collision search unsuccessful");
}
struct Fail { Fail(){Access::fail();} ~Fail(){Access::reset();} };
struct StopDuringAppend {
    explicit StopDuringAppend(std::stop_source& stop) { Access::cancel(stop); }
    ~StopDuringAppend(){Access::reset();}
};
void page_shard_boundaries() {
    using D=Access::Directory;
    require(Access::page_size()==128&&Access::shards()==64,"pinned geometry");
    D old;
    const auto a=choose("a",0), b=choose("b",1);
    require(old.intern(a)==1&&old.intern(b)==2,"first IDs");
    require(old.intern(long_iri)==3,"long ID");
    while(old.size()<127) {
        auto n=old.size();require(old.intern(label("seed",n))==n,"seed ID");
    }
    const auto stable=std::string_view(old.term(3));
    auto same=old;
    require(Access::pages(old)==1 && Access::page(old,0)==Access::page(same,0),"initial shared page");
    for(std::size_t i=0;i<Access::shards();++i)
        require(Access::shard(old,i)==Access::shard(same,i),"initial shared shards");
    require(same.intern(a)==1&&Access::page(old,0)==Access::page(same,0),"existing key detached page");
    const auto key0=choose("same-shard",0);
    require(same.intern(key0)==127&&same.size()==128,"last entry in page");
    require(Access::page(old,0)!=Access::page(same,0),"shared append page not detached");
    require(Access::shard(old,0)!=Access::shard(same,0),"shared lexical shard not detached");
    for(std::size_t i=1;i<Access::shards();++i)
        require(Access::shard(old,i)==Access::shard(same,i),"unrelated shard detached");
    require(old.lookup(key0)==0&&stable==long_iri&&old.term(3)==same.term(3),"old lexical lifetime");
    auto boundary=same;
    const auto key1=choose("different-shard",1);
    require(same.intern(key1)==128&&same.size()==129&&Access::pages(same)==2,"new page boundary");
    require(Access::page(boundary,0)==Access::page(same,0),"full retained page copied");
    require(Access::shard(boundary,1)!=Access::shard(same,1),"different shard not detached");
    for(std::size_t i=0;i<Access::shards();++i)
        if(i!=1)require(Access::shard(boundary,i)==Access::shard(same,i),"unrelated shard changed");
    const auto* page=Access::page(same,1);const auto* shard=Access::shard(same,1);
    const auto key2=choose("same-private-shard",1);
    require(same.intern(key2)==129&&Access::page(same,1)==page&&Access::shard(same,1)==shard,
            "private append unnecessarily detached");
    for(std::size_t id=0;id<old.size();++id){
        require(old.term(id)==same.term(id),"old lexical order");
        if(id)require(same.lookup(old.term(id))==id,"old lexical index");
    }
    // Inject allocation failure after private index insert, before page append.
    const auto missing=choose("missing",1);
    bool failed=false;
    { Fail fault;try{(void)same.intern(missing);}catch(const std::bad_alloc&){failed=true;} }
    require(failed&&same.size()==130&&same.lookup(missing)==0&&same.lookup(key2)==129,"paired append rollback");
}

void collision_bucket() {
    // Separate exact hash-table bucket collision from shard collisions: pick
    // another distinct string that maps to an occupied bucket of a populated
    // shard, ensure no load-triggered rehash, and verify both exact lookups.
    using D=Access::Directory;D d;
    constexpr std::size_t shard=2;
    std::string occupied;
    std::size_t n=0;
    while(d.size()<25) {
        auto v=label("collide",n++);require(n<100000,"bounded seed search");
        if(Access::shard_for(v)!=shard)continue;
        if(occupied.empty())occupied=v;
        (void)d.intern(v);
    }
    const auto before=Access::buckets(d,shard);
    // The private fixture expects one remaining slot in the normal libstdc++
    // /libc++ hash-table growth regime (max_load_factor=1). Do not silently
    // claim bucket collision if that regime changes.
    require(before>=d.size(),"collision preflight would rehash");
    std::string other;
    for(std::size_t i=0;i<100000;++i) {
        auto proposed=label("collision-target",i);
        if(Access::shard_for(proposed)==shard &&
           Access::bucket(d,proposed)==Access::bucket(d,occupied)) {other=std::move(proposed);break;}
    }
    require(!other.empty()&&other!=occupied,"bounded exact bucket collision search");
    const auto id=d.intern(other);
    require(Access::buckets(d,shard)==before&&Access::bucket(d,other)==Access::bucket(d,occupied),
            "bucket collision not exercised");
    require(d.lookup(occupied)==1&&d.lookup(other)==id&&d.term(id)==other,"collision confused IDs");
}
#endif

Store initial() {
    std::istringstream in("<urn:a> <urn:p> "+long_iri+" .\n<urn:b> <urn:p> <urn:other> .\n");
    return Store::build(in);
}
Store changed_graph() {
    const auto inline_source=initial();const auto original=all(inline_source);
    require(!Access::root(inline_source)&&Access::inline_terms(inline_source)>1,"durable/default build inline");
    auto first_noop=stage(inline_source,"INSERT DATA { <urn:b> <urn:p> <urn:other> . }");
    exact_receipt(first_noop,0,0);
    require(!Access::root(first_noop.store)&&all(first_noop.store)==original,"first no-op published conversion");
#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
    bool stopped_during_conversion=false;
    std::stop_source convert_stop;
    {
        StopDuringAppend inject(convert_stop);
        try{(void)stage(inline_source,"INSERT DATA { <urn:a> <urn:p> <urn:never> . }",convert_stop.get_token());}
        catch(const std::runtime_error& e){stopped_during_conversion=std::string_view(e.what())=="query cancelled";}
    }
    require(stopped_during_conversion&&convert_stop.stop_requested()&&!Access::root(inline_source)&&all(inline_source)==original,
            "conversion cancellation rollback");
    bool failed_conversion=false;
    { Fail inject;try{(void)stage(inline_source,"INSERT DATA { <urn:a> <urn:p> <urn:never> . }");}
      catch(const std::bad_alloc&){failed_conversion=true;} }
    require(failed_conversion&&!Access::root(inline_source)&&all(inline_source)==original,"conversion allocation rollback");
#endif
    auto first=stage(inline_source,"DELETE DATA { <urn:a> <urn:p> "+long_iri+" . }; INSERT DATA { <urn:a> <urn:p> <urn:other> . }");
    exact_receipt(first,1,1);same_prefix(inline_source,first.store);
#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
    require(Access::root(first.store)&&!Access::inline_terms(first.store)&&!Access::inline_ids(first.store),"stage did not convert");
#else
    require(!Access::root(first.store)&&Access::inline_terms(first.store)>1,"macro-off stage not inline");
#endif
    const Rows first_rows{{"<urn:a>","<urn:p>","<urn:other>"},{"<urn:b>","<urn:p>","<urn:other>"}};
    require(all(first.store)==first_rows&&all(inline_source)==original,"first conversion graph");
    require(endpoints(first.store,"SELECT ?s ?p WHERE { ?s ?p <urn:other> }")==
            PairRows{{"<urn:a>","<urn:p>"},{"<urn:b>","<urn:p>"}},"incoming first stage");
    require(endpoints(inline_source,"SELECT ?p ?o WHERE { <urn:a> ?p ?o }")==
            PairRows{{"<urn:p>",long_iri}},"old outgoing inline");
    auto duplicate=stage(first.store,"INSERT DATA { <urn:b> <urn:p> <urn:other> . }");exact_receipt(duplicate,0,0);
    require(Access::root(duplicate.store)==Access::root(first.store)&&all(duplicate.store)==first_rows,"duplicate");
    auto existing=stage(first.store,"DELETE DATA { <urn:a> <urn:p> <urn:other> . }; INSERT DATA { <urn:a> <urn:p> "+long_iri+" . }");
    exact_receipt(existing,1,1);same_prefix(first.store,existing.store);
    require(Access::root(existing.store)==Access::root(first.store),"existing-ID stage cloned directory");
    require(all(existing.store)==original&&all(first.store)==first_rows,"existing stage isolation");
    const auto pinned=std::string_view(Access::term(existing.store,Access::lookup(existing.store,long_iri)));
    auto novel=stage(existing.store,"INSERT DATA { <urn:b> <urn:p> <urn:fresh> . }");
    exact_receipt(novel,0,1);same_prefix(existing.store,novel.store);
    require(Access::size(novel.store)==Access::size(existing.store)+1 &&
            Access::lookup(novel.store,"<urn:fresh>")==Access::size(existing.store)&&
            !Access::lookup(existing.store,"<urn:fresh>")&&pinned==long_iri,"stable novel mapping");
#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
    require(Access::root(novel.store)!=Access::root(existing.store),"new term did not detach directory");
    const auto& before=*Access::root(existing.store);const auto& after=*Access::root(novel.store);
    require(Access::pages(before)==1&&Access::pages(after)==1&&
            Access::page(before,0)!=Access::page(after,0),"novel append page detach");
    const auto touched=Access::shard_for("<urn:fresh>");
    for(std::size_t i=0;i<Access::shards();++i)
        require((Access::shard(before,i)!=Access::shard(after,i))==(i==touched),"novel shard scope");
    bool failed=false;
    { Fail inject;try{(void)stage(novel.store,"INSERT DATA { <urn:b> <urn:p> <urn:failure> . }");}
      catch(const std::bad_alloc&){failed=true;} }
    require(failed&&!Access::lookup(novel.store,"<urn:failure>"),"allocation failure changed old graph");
    auto inline_copy=Access::convert_back(novel.store);
    require(!Access::root(inline_copy)&&Access::inline_terms(inline_copy)==Access::size(novel.store)&&
            Access::inline_ids(inline_copy)+1==Access::size(novel.store),"materialize representation");
    same_prefix(novel.store,inline_copy);require(all(novel.store)==all(inline_copy),"materialize RDF");
#endif
    const Rows novel_rows{{"<urn:a>","<urn:p>",long_iri},{"<urn:b>","<urn:p>","<urn:other>"},{"<urn:b>","<urn:p>","<urn:fresh>"}};
    require(all(novel.store)==novel_rows&&all(existing.store)==original&&all(first.store)==first_rows,"novel graph isolation");
    require(endpoints(novel.store,"SELECT ?p ?o WHERE { <urn:b> ?p ?o }")==
            PairRows{{"<urn:p>","<urn:fresh>"},{"<urn:p>","<urn:other>"}},"outgoing novel");
    require(endpoints(novel.store,"SELECT ?s ?p WHERE { ?s ?p <urn:fresh> }")==
            PairRows{{"<urn:b>","<urn:p>"}},"incoming novel");
    require(endpoints(existing.store,"SELECT ?s ?p WHERE { ?s ?p <urn:fresh> }").empty(),
            "pinned incoming absence");
    std::stop_source cancel;cancel.request_stop();bool stopped=false;
    try{(void)stage(novel.store,"INSERT DATA { <urn:a> <urn:p> <urn:stop> . }",cancel.get_token());}
    catch (const std::runtime_error& e){stopped=std::string_view(e.what())=="query cancelled";}
    require(stopped&&all(novel.store)==novel_rows,"cancel rollback");
    return novel.store;
}

void actual_page_boundary() {
    const std::string hub="<urn:boundary:hub>",pred="<urn:boundary:p>";
    Rows rows;std::string body="INSERT DATA { ";
    for(std::size_t n=0;n<125;++n){
        const auto object="<urn:boundary:o:"+std::to_string(n)+">";
        rows.emplace(hub,pred,object);body+=hub+" "+pred+" "+object+" . ";
    }
    auto seed=stage(Store{},body+"}");exact_receipt(seed,0,125);
    require(all(seed.store)==rows&&Access::size(seed.store)==128,"actual full first page");
    const auto pinned=std::string_view(Access::term(seed.store,127));
    const auto added="<urn:boundary:new>";
    auto novel=stage(seed.store,"INSERT DATA { "+hub+" "+pred+" "+added+" . }");
    exact_receipt(novel,0,1);same_prefix(seed.store,novel.store);
    require(Access::lookup(novel.store,added)==128&&Access::size(novel.store)==129&&
            !Access::lookup(seed.store,added)&&pinned==Access::term(novel.store,127),
            "actual page crossed stable IDs");
#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
    const auto& before=*Access::root(seed.store);const auto& after=*Access::root(novel.store);
    require(Access::pages(before)==1&&Access::pages(after)==2&&
            Access::page(before,0)==Access::page(after,0),"actual full page unnecessarily copied");
    const auto touched=Access::shard_for(added);
    for(std::size_t i=0;i<Access::shards();++i)
        require((Access::shard(before,i)!=Access::shard(after,i))==(i==touched),"actual boundary shard scope");
#endif
    require(all(seed.store)==rows,"old boundary RDF");rows.emplace(hub,pred,added);
    require(all(novel.store)==rows,"new boundary RDF");
    require(endpoints(novel.store,"SELECT ?s ?p WHERE { ?s ?p <urn:boundary:new> }")==
            PairRows{{hub,pred}},"boundary incoming");
}

void pinned_reader_and_cap() {
    Owner owner({2,2,100,65536});
    const auto seeded=owner.update("INSERT DATA { <urn:a> <urn:p> "+long_iri+" . }",owner.version());
    std::promise<void> entered,release;
    auto ready=entered.get_future(),done=release.get_future();
    std::exception_ptr reader_failure;bool signalled=false;
    std::jthread reader([&]{
        try {
            auto old=owner.pin();
            old.select(query,[&](const Store::Row& row){
                require(row.size()==3&&row[2]==long_iri,"pinned long value");
                auto borrowed=row[2];entered.set_value();signalled=true;done.wait();
                require(borrowed==long_iri,"borrowed old lexical value after publish");
            });
            if(!signalled)throw std::runtime_error("expected pinned row not emitted");
        } catch (...) {
            reader_failure=std::current_exception();
            if(!signalled)entered.set_value();
        }
    });
    try {
        ready.get();
        const auto changed=owner.update("DELETE DATA { <urn:a> <urn:p> "+long_iri+" . }; INSERT DATA { <urn:a> <urn:p> <urn:new> . }",seeded.current);
        require(changed.changes.inserted==1&&changed.changes.deleted==1,"owner write");
        bool busy=false;
        try{(void)owner.update("INSERT DATA { <urn:b> <urn:p> <urn:third> . }",changed.current);}
        catch(const Owner::Busy&){busy=true;}
        require(busy,"retained bound weakened");
        release.set_value();reader.join();
        if(reader_failure)std::rethrow_exception(reader_failure);
        const auto after=owner.update("INSERT DATA { <urn:b> <urn:p> <urn:third> . }",changed.current);
        require(after.changes.inserted==1,"retained generation not reclaimed");
    } catch(...) {
        if(reader.joinable()){release.set_value();reader.join();}
        throw;
    }
}

void verify_saved(const std::filesystem::path& path) {
    const Rows expected{{"<urn:a>","<urn:p>",long_iri},{"<urn:b>","<urn:p>","<urn:other>"},{"<urn:b>","<urn:p>","<urn:fresh>"}};
    auto eager=Store::open(path);
    require(!Access::root(eager)&&all(eager)==expected,"eager reload must be inline");
    require(all(Store::open_disk(path,1<<20))==expected&&Store::verify(path)==3,"disk load/verify");
    const auto reference=changed_graph();
    same_prefix(reference,eager);
}

const Rows edited_rows{{"<urn:a>","<urn:p>",long_iri},{"<urn:b>","<urn:p>","<urn:other>"},{"<urn:b>","<urn:p>","<urn:after-wal>"}};
void verify_edited(const std::filesystem::path& path) {
    require(all(Store::open(path))==edited_rows&&all(Store::open_disk(path,1<<20))==edited_rows&&
            Store::verify(path)==3,"edited durable RDF");
}
void mutate_saved(const std::filesystem::path& path) {
    verify_saved(path);
    auto old=Store::open_disk(path,1<<20);const auto old_rows=all(old);
    std::istringstream del("<urn:b> <urn:p> <urn:fresh> .\n");
    std::istringstream add("<urn:b> <urn:p> <urn:after-wal> .\n");
    const auto receipt=Store::update_snapshot(path,del,add,1<<20);
    require(receipt.deleted==1&&receipt.inserted==1,"durable WAL receipt");
    verify_edited(path);require(all(old)==old_rows,"pinned before WAL");
    Store::checkpoint(path,1<<20);verify_edited(path);require(all(old)==old_rows,"pinned after checkpoint");
    const auto backup=path.string()+".backup",restore=path.string()+".restored";
    Store::backup(path,backup);Store::restore(backup,restore);
    verify_edited(restore);
}
}
int main(int argc,char** argv) {
    try {
        std::string start;
        require(static_cast<bool>(std::getline(std::cin,start))&&start=="START","strict START gate");
        std::cout<<"READY paged-dict-test-v1\n"<<std::flush;
        const auto mode=argc==1?std::string_view("structural"):std::string_view(argv[1]);
        if(argc==3&&mode=="write"){changed_graph().save(argv[2]);verify_saved(argv[2]);}
        else if(argc==3&&mode=="read"){verify_saved(argv[2]);}
        else if(argc==3&&mode=="edit"){mutate_saved(argv[2]);}
        else if(argc==3&&mode=="read-edited"){verify_edited(argv[2]);verify_edited(std::string(argv[2])+".restored");}
        else if(argc<=3&&mode=="structural"){
            if(argc==3)require(std::filesystem::is_directory(argv[2]),"structural scratch directory");
#ifdef TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY
            page_shard_boundaries();collision_bucket();
#endif
            (void)changed_graph();actual_page_boundary();pinned_reader_and_cap();
        } else throw std::invalid_argument("usage: paged_dictionary [write|read|edit|read-edited snapshot]");
        std::cout<<"PASS "<<mode<<"\n"<<std::flush;
        std::string exit;
        require(static_cast<bool>(std::getline(std::cin,exit))&&exit=="EXIT","strict EXIT gate");
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
