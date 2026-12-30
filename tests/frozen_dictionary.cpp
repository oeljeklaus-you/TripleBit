// Uninstrumented public-API regression of immutable volatile dictionaries.
#if defined(__linux__)
#include "storage/memory_generation.hpp"
#endif
#include "storage/memory_session.hpp"
#include <algorithm>
#include <filesystem>
#include <iostream>
#include <optional>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string_view>
#include <tuple>
#include <vector>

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
    swap(pair(4,4),pair(4,5));swap(pair(4,5),pair(4,4));
    swap(pair(6,6),pair(6,7));swap(pair(6,7),pair(7,6));
    swap(pair(7,6),pair(6,6));
    // Crossing far-apart ordered blocks must preserve the fallback result.
    swap(pair(0,0),pair(0,4096));swap(pair(0,4096),pair(0,0));
    const auto before_noop=current;
    auto noop=stage(current,del(pair(8,9))+"; "+add(pair(9,9)));receipt(noop,0,0);
    require(all(noop.store)==wanted&&all(before_noop)==wanted,"block-pair missing and duplicate fallback");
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
    Temp temp;const auto path=temp.path/"block-pair.tb";
    current.save(path);verify_saved(path,wanted);
}

// Explicit isolated cross-build fixture: one changed 1024-row high-ID
// target block in each orientation. Two crossed edges force both delta signs
// regardless of the within-triple subject/object ID assignment order.
Triple bkr_cross_pair(char kind,std::size_t s,std::size_t o){
    const auto make=[&](char role,std::size_t i){
        return "<urn:bkr-cross:"+std::string(1,kind)+":"+std::string(1,role)+":"+std::to_string(i)+">";
    };
    return {make('s',s),make('p',0),make('o',o)};
}
Rows bkr_cross_seed(std::ostringstream* out=nullptr){
    Rows r;
    for(char kind:{'f','t'})for(std::size_t i=0;i<(kind=='f'?9000:1024);++i){
        auto row=bkr_cross_pair(kind,i,i);require(r.insert(row).second,"BKR cross unique fixture");
        if(out)*out<<rdf(row)<<'\n';
    }
    return r;
}
void bkr_cross(const std::string_view mode,const std::filesystem::path& path){
    constexpr std::size_t target=1024;
    const auto from=bkr_cross_pair('t',1,1),to=bkr_cross_pair('t',1,0);
    const auto from2=bkr_cross_pair('t',0,0),to2=bkr_cross_pair('t',0,2);
    std::ostringstream data;
    auto old_rows=bkr_cross_seed(&data);auto expected=old_rows;
    require(expected.erase(from)==1&&expected.erase(from2)==1&&expected.insert(to).second&&expected.insert(to2).second,"BKR cross independent oracle");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
    constexpr std::string_view codec="on";
#else
    constexpr std::string_view codec="off";
#endif
    if(mode=="save"){
        require(!std::filesystem::exists(path),"BKR cross fresh save");
        std::istringstream input(data.str());auto old=Store::build(input);
        auto staged=stage(old,del(from)+"; "+del(from2)+"; "+add(to)+"; "+add(to2));receipt(staged,2,2);
        require(all(old)==old_rows&&all(staged.store)==expected,"BKR cross exact old/new bags");
        staged.store.save(path);verify_saved(path,expected);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
        const auto proof=MemorySession::verify_bkr_legacy_roundtrip(staged.store,Store::open(path));
        require(proof.relative_blocks==2&&proof.legacy_bytes>=proof.stream_bytes+2*target,
                "BKR cross actual in-memory relative SO/OS");
        std::cout<<"BKR_CROSS_RELATIVE blocks="<<proof.relative_blocks<<" stream="<<proof.stream_bytes<<" legacy="<<proof.legacy_bytes<<'\n';
#endif
    }else if(mode=="check"){
        verify_saved(path,expected);
        auto eager=Store::open(path);auto disk=Store::open_disk(path,disk_budget);
        for(std::size_t i:{0u,1u,7u,8u,15u,16u,1023u}){
            auto edge=bkr_cross_pair('t',i,i==0?2:(i==1?0:i));
            require(ask(eager,edge)&&ask(disk,edge),"BKR cross restart-edge lookup");
        }
        require(!ask(eager,from)&&!ask(disk,from)&&!ask(eager,from2)&&!ask(disk,from2),"BKR cross absent removed rows");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
        auto proof=MemorySession::verify_bkr_legacy_roundtrip(eager,eager);
        require(proof.relative_blocks==0&&proof.stream_bytes==proof.legacy_bytes,"BKR cross reopened raw only");
#endif
        Temp temp;const auto mutable_file=temp.path/"cross-wal.tb";
        require(std::filesystem::copy_file(path,mutable_file),"BKR copy test snapshot");
        std::istringstream d(rdf(to)+"\n"+rdf(to2)+"\n"),i(rdf(from)+"\n"+rdf(from2)+"\n");
        auto edit=Store::update_snapshot(mutable_file,d,i,disk_budget);
        require(edit.inserted==2&&edit.deleted==2,"BKR cross raw WAL receipt");
        verify_saved(mutable_file,old_rows);Store::checkpoint(mutable_file,disk_budget);
        verify_saved(mutable_file,old_rows);
        require(all(eager)==expected&&all(disk)==expected,"BKR cross old pins unchanged");
    }else if(mode=="reject"){
        bool rejected=false;
        try{(void)Store::verify(path);}catch(const std::exception&){rejected=true;}
        require(rejected,"BKR cross corrupt raw file rejected");
    }else throw std::invalid_argument("BKR cross mode");
    std::cout<<"BKR_CROSS "<<codec<<' '<<mode<<" rows="<<expected.size()<<" PASS\n";
}
// Untimed native route witness, using exactly the prior cross fixture's
// input order and canonical two-delete/two-insert stage. Raw eager reopen
// is an independent legacy codec control. No product test hooks.
void bkr_timing_routes(){
    constexpr std::string_view on=
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
        "on";
#else
        "off";
#endif
    struct Counts { std::uint64_t queries=0,rows=0,opens=0,chunks=0,decoded=0; };
    const auto check=[&](const Store& store,char kind,bool os,std::size_t id,const Rows& exact,bool planner_empty){
        const auto probe=bkr_cross_pair(kind,id,id);
        const auto& [s,p,o]=probe;
        std::istringstream in(os? "SELECT ?v WHERE { ?v "+p+" "+o+" }"
                                     : "SELECT ?v WHERE { "+s+" "+p+" ?v }");
        const auto q=triplebit::parse_query(in);
        std::vector<std::string> want,got;
        for(const auto& r:exact)if(std::get<1>(r)==p&&(os?std::get<2>(r)==o:std::get<0>(r)==s))
            want.push_back(os?std::get<0>(r):std::get<2>(r));
        std::sort(want.begin(),want.end());
        auto profile=store.profile_runtime(q,[&](const Store::Row& row){require(row.size()==1,"BKR route projection");got.emplace_back(row[0]);});
        std::sort(got.begin(),got.end());
        require(want==got&&profile.output_rows==want.size(),"BKR exact profiled bag");
        require(profile.actual_strategy==(planner_empty?triplebit::QueryPlan::Strategy::Empty:triplebit::QueryPlan::Strategy::SerialScan)&&
                profile.patterns.size()==1&&profile.plan.patterns.size()==1,"BKR exact planner/serial route");
        const auto& scan=profile.patterns[0].probe;
        const auto& direction=profile.plan.patterns[0];
        require(scan.opens==(planner_empty?0u:1u)&&scan.disk_reads==0&&scan.disk_hits==0,"BKR resident probe");
        if(!want.empty()){
            require(!planner_empty&&scan.chunks>0&&scan.decoded_bytes>0,"BKR positive actual decoding");
            require(os?direction.os_chunks>0&&direction.so_chunks==0:direction.so_chunks>0&&direction.os_chunks==0,"BKR natural bound endpoint direction");
        }else require(scan.chunks==0&&scan.decoded_bytes==0&&direction.so_chunks==0&&direction.os_chunks==0,
                     "BKR isolated known-posting or unknown-planner negative zero decode");
        return Counts{1,want.size(),scan.opens,scan.chunks,scan.decoded_bytes};
    };
    const auto cases=[&](const Store& current,const Store& raw,const Rows& exact,
                         std::string_view label,char kind,bool os,const std::vector<std::size_t>& ids,bool rebased,bool empty,bool planner_empty=false){
        Counts a,b;
        const auto accumulate=[](Counts& x,const Counts& y){x.queries+=y.queries;x.rows+=y.rows;x.opens+=y.opens;x.chunks+=y.chunks;x.decoded+=y.decoded;};
        for(auto id:ids){
            auto x=check(current,kind,os,id,exact,planner_empty),y=check(raw,kind,os,id,exact,planner_empty);
            require(x.rows==y.rows&&x.opens==y.opens&&x.chunks==y.chunks,"BKR stable physical scan route");
            require((x.rows==0)==empty,"BKR absent class isolated");
            if(rebased&&!empty)require(x.decoded<y.decoded,"BKR high positive actually consumes fewer relative bytes");
            if(!rebased)require(x.decoded==y.decoded,"BKR raw fallback exact work equality");
            if(rebased&&empty)require(x.decoded<=y.decoded,"BKR absent relative work nonincrease");
            accumulate(a,x);accumulate(b,y);
        }
        require(a.queries==ids.size()&&b.queries==a.queries,"BKR exact route inventory");
        std::cout<<"BKR_ROUTE "<<on<<' '<<label<<' '<<a.queries<<' '<<a.rows<<' '<<a.opens<<' '<<a.chunks<<' '<<a.decoded<<' '<<b.decoded<<'\n';
    };
    const auto decoded_negative=[&](const Store& current,const Store& raw,const Rows& exact,
                                   std::string_view label,bool rebased){
        // s7 and o8 independently exist (degree 1), but their pair does not.
        // Existing both-bound tie chooses SO and checks the candidate block.
        const auto triple=bkr_cross_pair('t',7,8);
        require(!exact.contains(triple)&&exact.contains(bkr_cross_pair('t',7,7))&&exact.contains(bkr_cross_pair('t',8,8)),"BKR decoded negative independent oracle");
        const auto profile=[&](const Store& store){
            require(!ask(store,triple),"BKR decoded negative false ASK");
            std::istringstream in("ASK WHERE { "+rdf(triple)+" }");
            const auto prof=store.profile_runtime(triplebit::parse_query(in),[&](const Store::Row&){require(false,"BKR ASK callback");});
            require(prof.actual_strategy==triplebit::QueryPlan::Strategy::SerialScan&&prof.output_rows==0&&prof.patterns.size()==1&&prof.plan.patterns.size()==1,"BKR decoded negative serial");
            const auto& scan=prof.patterns[0].probe;
            const auto& dir=prof.plan.patterns[0];
            require(scan.opens==1&&scan.chunks>0&&scan.decoded_bytes>0&&scan.disk_reads==0&&scan.disk_hits==0&&dir.so_chunks>0&&dir.os_chunks==0,"BKR decoded negative exact SO physical route");
            return scan;
        };
        auto a=profile(current),b=profile(raw);
        require(a.opens==b.opens&&a.chunks==b.chunks&&(rebased?a.decoded_bytes<b.decoded_bytes:a.decoded_bytes==b.decoded_bytes),"BKR decoded negative matched route");
        std::cout<<"BKR_ROUTE "<<on<<' '<<label<<" 1 0 "<<a.opens<<' '<<a.chunks<<' '<<a.decoded_bytes<<' '<<b.decoded_bytes<<'\n';
    };
    const auto run=[&](bool high){
        std::ostringstream data;Rows old_rows;
        if(high)old_rows=bkr_cross_seed(&data);
        else for(std::size_t i=0;i<1024;++i){
            auto r=bkr_cross_pair('t',i,i);require(old_rows.insert(r).second,"BKR low fixture");data<<rdf(r)<<'\n';
        }
        auto expected=old_rows;
        const auto from=bkr_cross_pair('t',1,1),to=bkr_cross_pair('t',1,0);
        const auto from2=bkr_cross_pair('t',0,0),to2=bkr_cross_pair('t',0,2);
        require(expected.erase(from)==1&&expected.erase(from2)==1&&expected.insert(to).second&&expected.insert(to2).second,"BKR independent route oracle");
        std::istringstream input(data.str());const auto old=Store::build(input);
        auto staged=stage(old,del(from)+"; "+del(from2)+"; "+add(to)+"; "+add(to2));receipt(staged,2,2);
        Temp temp;const auto path=temp.path/"route.tb";staged.store.save(path);
        auto raw=Store::open(path);
        require(all(old)==old_rows&&all(staged.store)==expected&&all(raw)==expected,"BKR route old/current/raw exact");
        bool relative=false;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
        auto proof=MemorySession::verify_bkr_legacy_roundtrip(staged.store,raw);
        require(proof.relative_blocks==(high?2u:0u)&&proof.blocks==(high?20u:2u),"BKR actual high/low block admission");
        require(high?proof.legacy_bytes>=proof.stream_bytes+2048:proof.legacy_bytes==proof.stream_bytes,"BKR exact high/low fallback byte witness");
        std::cout<<"BKR_ROUTE_LAYOUT "<<on<<' '<<(high?"high":"low")<<' '<<proof.blocks<<' '<<proof.relative_blocks<<' '<<proof.stream_bytes<<' '<<proof.legacy_bytes<<'\n';
        relative=high;
#endif
        const std::vector<std::size_t> so{0,1,7,8,15,16,255,256,511,512,1023};
        const std::vector<std::size_t> os{0,2,7,8,15,16,255,256,511,512,1023};
        if(high){
            cases(staged.store,raw,expected,"high-SO-positive",'t',false,so,relative,false);
            cases(staged.store,raw,expected,"high-OS-positive",'t',true,os,relative,false);
            cases(staged.store,raw,expected,"high-OS-absent",'t',true,{1},relative,true);
            cases(staged.store,raw,expected,"high-OS-unknown",'t',true,{99999},false,true,true);
            decoded_negative(staged.store,raw,expected,"high-SO-decoded-negative",relative);
            const std::vector<std::size_t> filler{0,1,7,8,15,16,255,256,511,512,1023};
            cases(staged.store,raw,expected,"untouched-SO-positive",'f',false,filler,false,false);
            cases(staged.store,raw,expected,"untouched-OS-positive",'f',true,filler,false,false);
        }else{
            cases(staged.store,raw,expected,"low-SO-positive",'t',false,so,false,false);
            cases(staged.store,raw,expected,"low-OS-positive",'t',true,os,false,false);
            cases(staged.store,raw,expected,"low-OS-absent",'t',true,{1},false,true);
            cases(staged.store,raw,expected,"low-OS-unknown",'t',true,{99999},false,true,true);
            decoded_negative(staged.store,raw,expected,"low-SO-decoded-negative",false);
        }
    };
    run(true);run(false);
    std::cout<<"BKR_ROUTE_COMPLETE "<<on<<" exact 12 classes, no timings\n";
}

#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
void bkr_roundtrip(){
    constexpr std::size_t filler=9000,target=1024;
    const auto make=[](char kind,char role,std::size_t i){
        return "<urn:bkr:"+std::string(1,kind)+":"+std::string(1,role)+":"+std::to_string(i)+">";
    };
    const auto pair=[&](char kind,std::size_t s,std::size_t o){
        return Triple{make(kind,'s',s),make(kind,'p',0),make(kind,'o',o)};
    };
    Rows expected;std::ostringstream data;
    // Input order allocates >18,000 existing lexical IDs before target.
    for(char kind:{'f','t'})for(std::size_t i=0;i<(kind=='f'?filler:target);++i){
        const auto row=pair(kind,i,i);
        require(expected.insert(row).second,"BKR unique fixture");data<<rdf(row)<<'\n';
    }
    std::istringstream in(data.str());const auto old=Store::build(in);const auto old_rows=expected;
    const auto removed=pair('t',0,0), inserted=pair('t',0,1);
    auto staged=stage(old,del(removed)+"; "+add(inserted));receipt(staged,1,1);
    require(expected.erase(removed)==1&&expected.insert(inserted).second,"BKR edit oracle");
    require(all(old)==old_rows&&all(staged.store)==expected,"BKR exact old/current bags");
    Temp tmp;auto path=tmp.path/"rebased.tb";
    staged.store.save(path);verify_saved(path,expected);
    auto eager=Store::open(path);
    const auto proof=MemorySession::verify_bkr_legacy_roundtrip(staged.store,eager);
    require(proof.relative_blocks==2&&proof.legacy_bytes>=proof.stream_bytes+2*target&&proof.restart_bytes>0,
            "BKR exactly two changed target blocks rebased and legacy streams exact");
    const auto legacy=MemorySession::verify_bkr_legacy_roundtrip(eager,eager);
    require(legacy.relative_blocks==0&&legacy.stream_bytes==legacy.legacy_bytes,
            "BKR reopen has raw mode exclusively");
    std::cout<<"bkr_blocks="<<proof.blocks<<" bkr_relative_blocks="<<proof.relative_blocks
             <<" bkr_stream_bytes="<<proof.stream_bytes<<" bkr_legacy_bytes="<<proof.legacy_bytes
             <<" bkr_restart_bytes="<<proof.restart_bytes<<'\n';
    auto disk_pin=Store::open_disk(path,disk_budget);
    std::istringstream d(rdf(inserted)+"\n"),i(rdf(removed)+"\n");
    auto edit=Store::update_snapshot(path,d,i,disk_budget);
    require(edit.inserted==1&&edit.deleted==1,"BKR persisted raw WAL receipt");
    verify_saved(path,old_rows);
    Store::checkpoint(path,disk_budget);verify_saved(path,old_rows);
    require(all(disk_pin)==expected&&all(old)==old_rows&&all(staged.store)==expected,
            "BKR old eager and disk pins after checkpoint");
    std::istringstream bulk_data(data.str());const auto bulk_path=tmp.path/"bulk.tb";
    require(Store::build_snapshot(bulk_data,bulk_path,disk_budget)==old_rows.size(),"BKR independent raw bulk count");
    verify_saved(bulk_path,old_rows);auto bulk=Store::open(bulk_path);
    require(MemorySession::verify_bkr_legacy_roundtrip(bulk,bulk).relative_blocks==0,"BKR bulk raw only");
    std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{(void)stage(staged.store,del(inserted)+"; "+add(removed),stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    require(cancelled&&all(staged.store)==expected&&all(old)==old_rows,"BKR cancellation unchanged");
}
#endif

}
int main(int argc,char** argv){
    try{
        if(argc==4&&std::string_view(argv[1])=="--bkr-cross"){bkr_cross(argv[2],argv[3]);return 0;}
        if(argc==2&&std::string_view(argv[1])=="--bkr-timing-routes"){bkr_timing_routes();return 0;}
        require(argc==1,"unexpected test arguments");
        Temp temp;const auto snapshot=temp.path/"graph.tb";
        auto s=boundary_and_mixed();s.save(snapshot);verify_saved(snapshot,swapped_rows());
        wal(snapshot);blanks();endpoint_delta();block_pair_delta();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
        bkr_roundtrip();
#endif
#if defined(__linux__)
        active_reader_pin();
#endif
        std::cout<<"PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
