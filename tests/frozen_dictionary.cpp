// Uninstrumented public-API regression of immutable volatile dictionaries.
#if defined(__linux__)
#include "storage/memory_generation.hpp"
#endif
#include "storage/memory_session.hpp"
#include <algorithm>
#include <filesystem>
#include <iostream>
#include <new>
#include <optional>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string_view>
#include <tuple>

namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
#if defined(__linux__)
using Owner=triplebit::experimental::MemoryGenerationOwner;
#endif
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;
constexpr std::size_t below_rows=8190;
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
Rows crossed_rows(){
    auto r=expected_seed(below_rows);
    r.insert(edge(0,cross1));r.insert(edge(0,cross2));return r;
}
Rows swapped_rows(){
    auto r=crossed_rows();require(r.erase(row(1))==1,"swap oracle remove");
    require(r.insert(edge(1,obj(2))).second,"swap oracle add");return r;
}

Store boundary_and_mixed(){
    // 8190 disjoint subject/object pairs + predicate + reserved ID0
    // produce 16382 slots. Each novel object adds one slot.
    auto inline_seed=seed(below_rows);auto before=expected_seed(below_rows);
    require(all(inline_seed)==before,"below boundary first");
    auto a=stage(inline_seed,add(edge(0,cross1)));receipt(a,0,1);
    before.insert(edge(0,cross1));require(all(a.store)==before,"below boundary second");
    auto noop=stage(a.store,add(edge(0,cross1)));receipt(noop,0,0);
    require(all(noop.store)==before,"below boundary no-op");
    auto b=stage(a.store,add(edge(0,cross2)));receipt(b,0,1);
    require(all(b.store)==crossed_rows()&&all(a.store)==before,"exact crossed and old bag");
    auto pin=b.store;
    // The portable Store path retains the old Graph throughout a live
    // callback, independently of the Linux-only generation coordinator.
    std::optional<MemorySession::Staged> changed;
    std::istringstream query("SELECT ?o WHERE { "+subj(1)+" "+predicate+" ?o }");
    pin.select(triplebit::parse_query(query),[&](const Store::Row& r){
        require(!changed&&r.size()==1&&r[0]==obj(1),"old callback value");
        auto borrowed=r[0];
        changed.emplace(stage(pin,del(row(1))+"; "+add(edge(1,obj(2)))));
        require(borrowed==obj(1),"old callback survives private generation creation");
    });
    require(changed.has_value(),"old callback emitted");
    auto c=std::move(*changed);receipt(c,1,1);
    require(all(pin)==crossed_rows()&&all(c.store)==swapped_rows()&&
            ask(pin,row(1))&&!ask(c.store,row(1))&&ask(c.store,edge(1,obj(2))),"old/new exact bag");
    auto missing=stage(c.store,del(edge(0,"<urn:absent>")));receipt(missing,0,0);
    require(all(missing.store)==swapped_rows(),"frozen no-op");
    const Triple new1{subj(0),novel1,novel2},new2{subj(1),novel1,novel3};
    auto d=stage(c.store,del(edge(1,obj(2)))+"; "+add(row(1))+"; "+add(new1)+"; "+add(new2));
    receipt(d,1,3);
    auto expected=swapped_rows();expected.erase(edge(1,obj(2)));expected.insert(row(1));expected.insert(new1);expected.insert(new2);
    require(all(d.store)==expected&&all(c.store)==swapped_rows()&&!ask(c.store,new1),"novel detach preserves old owner");
    auto net=stage(d.store,add(edge(0,"<urn:net-zero>"))+"; "+del(edge(0,"<urn:net-zero>")));
    receipt(net,1,1);require(all(net.store)==expected,"positive receipt net-zero RDF");
    std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{(void)stage(d.store,add(edge(0,"<urn:cancelled>")),stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled&&all(d.store)==expected,"pre-cancelled update unchanged");
    return c.store;
}
void blanks(){
    auto s=seed(below_rows+1,true);auto r=stage(s,add(edge(1,obj(2))));receipt(r,0,1);
    auto wanted=expected_seed(below_rows+1,true);wanted.insert(edge(1,obj(2)));
    require(all(r.store)==wanted&&all(s)==expected_seed(below_rows+1,true),"blank generation exact");
}
#if defined(__linux__)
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

#endif  // Linux-only MemoryGenerationOwner (atomic shared_ptr).
struct Temp {
    std::filesystem::path path;
    Temp(){
        std::random_device rand;
        for(unsigned i=0;i<64;++i){
            auto trial=std::filesystem::temp_directory_path()/("triplebit-frozen-dictionary-"+std::to_string(rand())+"-"+std::to_string(i));
            if(std::filesystem::create_directory(trial)){path=std::move(trial);return;}
        }
        throw std::runtime_error("failed to allocate fresh test directory");
    }
    ~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}
};
void verify_saved(const std::filesystem::path& p,const Rows& wanted){
    auto eager=Store::open(p);
    require(all(eager)==wanted&&all(Store::open_disk(p,disk_budget))==wanted&&Store::verify(p)==wanted.size(),"eager/disk/restart exact");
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

std::set<std::string> endpoint_rows(const Store& s,std::string pattern){
    std::istringstream query("SELECT ?x WHERE { "+std::move(pattern)+" }");
    std::set<std::string> found;std::size_t n=0;
    s.select(triplebit::parse_query(query),[&](const Store::Row& r){
        require(r.size()==1,"endpoint row width");found.emplace(r[0]);++n;
    });
    require(n==found.size(),"exact endpoint bag");return found;
}
void endpoint_delta(){
    // 8192 distinct endpoint pairs exercise the eligible single-predicate
    // graph. A changed stage seeds the optional immutable endpoint owner.
    constexpr std::size_t n=8192;
    auto before=expected_seed(n);
    auto initial=stage(seed(n),add(edge(0,obj(1))));receipt(initial,0,1);
    before.insert(edge(0,obj(1)));
    const auto old=initial.store;auto current=old;auto wanted=before;
    auto swap=[&](std::size_t subject,std::size_t from,std::size_t to){
        const auto removed=edge(subject,obj(from)),inserted=edge(subject,obj(to));
        auto result=stage(current,del(removed)+"; "+add(inserted));receipt(result,1,1);
        require(wanted.erase(removed)==1&&wanted.insert(inserted).second,"oracle change");
        current=std::move(result.store);
    };
    auto incoming=[&](const Store& s,std::size_t object){
        return endpoint_rows(s,"?x "+predicate+" "+obj(object));
    };
    auto outgoing=[&](const Store& s,std::size_t subject){
        return endpoint_rows(s,subj(subject)+" "+predicate+" ?x");
    };
    swap(1,1,4097);
    require(incoming(old,1)==std::set<std::string>{subj(0),subj(1)}&&
            incoming(current,1)==std::set<std::string>{subj(0)}&&
            incoming(current,4097)==std::set<std::string>{subj(1),subj(4097)}&&
            outgoing(old,1)==std::set<std::string>{obj(1)}&&
            outgoing(current,1)==std::set<std::string>{obj(4097)},"old/new bound endpoints");
    swap(1,4097,1);
    require(all(current)==before,"restore shared root posting");
    swap(2,2,4098);
    require(incoming(current,2).empty()&&incoming(old,2)==std::set<std::string>{subj(2)},"zero-degree endpoint");
    auto novel=stage(current,add(edge(2,novel1)));receipt(novel,0,1);
    auto expected=wanted;expected.insert(edge(2,novel1));
    require(all(novel.store)==expected&&all(current)==wanted&&all(old)==before,"fallback and retained exact RDF");
    Temp temp;const auto path=temp.path/"endpoint.tb";
    current.save(path);verify_saved(path,wanted);
}


// Uninstrumented compressed-block pair regression, also exercises the
// endpoint-postings combination and the ordinary fallback configurations.
void block_pair_delta(){
    constexpr std::size_t n=8192;
    const std::string pred="<urn:block-pair:p>";
    const std::string other="<urn:block-pair:other>";
    auto id=[](char kind,std::size_t i){
        auto digits=std::to_string(i);
        return "<urn:block-pair:"+std::string(1,kind)+std::string(5-digits.size(),'0')+digits+">";
    };
    auto pair=[&](std::size_t subject,std::size_t object){return Triple{id('s',subject),pred,id('o',object)};};
    Rows wanted;std::ostringstream data;
    for(std::size_t i=0;i<n;++i){const auto t=pair(i,i);wanted.insert(t);data<<rdf(t)<<"\n";}
    std::istringstream in(data.str());
    // Changed staging crosses the existing frozen-dictionary threshold.
    auto initial=stage(Store::build(in),add(pair(0,1)));receipt(initial,0,1);
    auto seeded=stage(initial.store,del(pair(0,1)));receipt(seeded,1,0);
    require(all(seeded.store)==wanted,"block-pair exact seeded bag");
    const auto pinned=seeded.store;const auto pinned_rows=wanted;auto current=pinned;
    auto verify=[&](const Store& store,const Rows& rows,const Triple& removed,const Triple& inserted){
        for(const auto& [s,p,o]:{removed,inserted}){
            std::set<std::string> incoming,outgoing;
            for(const auto& t:rows){
                if(std::get<1>(t)==p&&std::get<2>(t)==o)incoming.insert(std::get<0>(t));
                if(std::get<0>(t)==s&&std::get<1>(t)==p)outgoing.insert(std::get<2>(t));
            }
            require(endpoint_rows(store,"?x "+p+" "+o)==incoming&&
                    endpoint_rows(store,s+" "+p+" ?x")==outgoing,"block-pair exact bound SO/OS");
        }
        require(all(store)==rows&&ask(store,removed)==rows.contains(removed)&&
                ask(store,inserted)==rows.contains(inserted),"block-pair full bag membership");
    };
    auto swap=[&](const Triple& removed,const Triple& inserted){
        auto r=stage(current,del(removed)+"; "+add(inserted));receipt(r,1,1);
        require(wanted.erase(removed)==1&&wanted.insert(inserted).second,"block-pair independent set edit");
        verify(r.store,wanted,removed,inserted);current=std::move(r.store);
    };
    // Neighboring fixed-rank pairs and inverse changes exercise both
    // compressed directions. The subject-changing case cannot use P1's
    // same-subject endpoint overlay and must rebuild authoritative postings.
    const auto initial_payloads = MemorySession::inspect_block_sharing(pinned,pinned);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_C1_BLOCK_PAYLOADS
    constexpr bool c1=true;
#else
    constexpr bool c1=false;
#endif
    require(initial_payloads.before_blocks==16&&initial_payloads.after_blocks==16&&
            initial_payloads.before_sealed==(c1?16:0)&&initial_payloads.before_stream>0&&
            initial_payloads.before_restarts==16*256,"C1 warmed exact payload shape");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_C1_TEST_FAULTS
    // Both injected faults occur after exactly one new immutable owner has
    // actually been constructed, before allocation of the second changed
    // block. Fault is at allocation boundary, not an OS-level OOM assertion.
    for (auto kind : {MemorySession::C1Fault::Cancel, MemorySession::C1Fault::Allocation}) {
        std::istringstream request(del(pair(4,4))+"; "+add(pair(4,5)));
        std::size_t completed=0;bool stopped=false;
        try{(void)MemorySession::stage_c1_fault(current,request,kind,1,completed);}
        catch(const std::bad_alloc&){stopped=kind==MemorySession::C1Fault::Allocation;}
        catch(const std::runtime_error& e){
            stopped=kind==MemorySession::C1Fault::Cancel&&std::string_view(e.what())=="query cancelled";
        }
        const auto unchanged=MemorySession::inspect_block_sharing(pinned,current);
        require(stopped&&completed==1&&all(current)==wanted&&all(pinned)==pinned_rows&&
                unchanged.shared_blocks==16&&unchanged.shared_stream==initial_payloads.before_stream&&
                unchanged.shared_restarts==initial_payloads.before_restarts,
                "C1 deterministic mid-freeze fault leaves both live pins unchanged");
        std::cout<<"c1_fault="<<(kind==MemorySession::C1Fault::Cancel?"cancel":"allocation")
                 <<" c1_fault_sealed="<<completed<<" c1_live_unchanged="<<unchanged.shared_blocks<<'\n';
    }
#endif
    swap(pair(4,4),pair(4,5));
    const auto payloads=MemorySession::inspect_block_sharing(pinned,current);
    require(payloads.before_blocks==16&&payloads.after_blocks==16&&
            payloads.before_sealed==(c1?16:0)&&payloads.after_sealed==(c1?16:0)&&
            payloads.shared_blocks==(c1?14:0)&&
            payloads.shared_restarts==(c1?14*256:0)&&
            payloads.before_stream==initial_payloads.before_stream&&
            (c1?(payloads.shared_stream>0&&payloads.shared_stream<payloads.before_stream):payloads.shared_stream==0),
            "C1 exact two changed-block payloads");
    require(all(pinned)==pinned_rows,"C1 old pin remains exact");
    std::cout<<"c1_shared="<<payloads.shared_blocks<<" c1_before_stream="<<payloads.before_stream
             <<" c1_after_stream="<<payloads.after_stream<<" c1_shared_stream="<<payloads.shared_stream
             <<" c1_before_restarts="<<payloads.before_restarts<<" c1_after_restarts="<<payloads.after_restarts
             <<" c1_shared_restarts="<<payloads.shared_restarts<<'\n';
    // The exact same snapshot serialization path must handle both owners.
    Temp c1temp;const auto c1path=c1temp.path/"shared-payload.tb";
    current.save(c1path);verify_saved(c1path,wanted);
    const auto reopened=Store::open(c1path);
    require(MemorySession::inspect_block_sharing(reopened,reopened).before_sealed==0,
            "C1 ordinary reopen remains inline");
    swap(pair(4,5),pair(4,4));
    swap(pair(6,6),pair(6,7));swap(pair(6,7),pair(7,6));
    swap(pair(7,6),pair(6,6));
    // Crossing far-apart ordered blocks must preserve the fallback result.
    swap(pair(0,0),pair(0,4096));swap(pair(0,4096),pair(0,0));
    const auto before_noop=current;
    auto noop=stage(current,del(pair(8,9))+"; "+add(pair(9,9)));receipt(noop,0,0);
    require(all(noop.store)==wanted&&all(before_noop)==wanted,"block-pair missing and duplicate fallback");
    const auto noop_identity=MemorySession::inspect_block_sharing(before_noop,noop.store);
    require(noop_identity.shared_blocks==noop_identity.before_sealed &&
            noop_identity.before_stream==noop_identity.after_stream &&
            noop_identity.before_restarts==noop_identity.after_restarts,
            "C1 exact no-op retains all immutable owners");
    auto net=stage(current,del(pair(8,8))+"; "+add(pair(8,8)));receipt(net,1,1);
    require(all(net.store)==wanted,"block-pair identical pair fallback");
    current=std::move(net.store);
    const Triple second{id('s',2),other,id('o',3)};
    auto multi=stage(current,add(second));receipt(multi,0,1);wanted.insert(second);current=std::move(multi.store);
    swap(pair(12,12),pair(12,13)); // multi-predicate posting rebuild
    const Triple novel{id('s',13),pred,"<urn:block-pair:novel>"};
    swap(pair(13,13),novel); // novel term detaches frozen dictionary
    require(all(pinned)==pinned_rows,"block-pair retained generation unchanged");
    std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{(void)stage(current,del(pair(14,14))+"; "+add(pair(14,15)),stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled&&all(current)==wanted,"block-pair cancellation unchanged");
    bool invalid=false;
    try{(void)stage(current,del(pair(14,14))+"; DELETE WHERE { ?s ?p ?o }");}
    catch(const std::exception&){invalid=true;}
    require(invalid&&all(current)==wanted&&all(pinned)==pinned_rows,
            "C1 invalid private update does not alter live pins");
    Temp temp;const auto path=temp.path/"block-pair.tb";
    current.save(path);verify_saved(path,wanted);
}

}
int main(){
    try{
        Temp temp;const auto snapshot=temp.path/"graph.tb";
        auto s=boundary_and_mixed();s.save(snapshot);verify_saved(snapshot,swapped_rows());
        wal(snapshot);blanks();endpoint_delta();block_pair_delta();
#if defined(__linux__)
        active_reader_pin();
#endif
        std::cout<<"PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
