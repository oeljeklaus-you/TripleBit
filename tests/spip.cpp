#include "storage/memory_session.hpp"
#include "storage/spip_test.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
namespace diag = triplebit::experimental::spip_test;
using Triple = std::array<std::string,3>;
using Rows = std::set<Triple>;
using Binding = std::vector<std::string>;
using Bag = std::multiset<Binding>;
void require(bool v,const char* why){if(!v)throw std::runtime_error(why);}
std::string id(char c,unsigned n){
    auto digits=std::to_string(n);
    return "<urn:spip:"+std::string(1,c)+std::string(6-digits.size(),'0')+digits+">";
}
std::string nt(const Triple& t){return t[0]+" "+t[1]+" "+t[2]+" . ";}
std::string edit(const Triple&t,bool ins){return std::string(ins?"INSERT DATA { ":"DELETE DATA { ")+nt(t)+" }";}
Store build(const Rows& rows){std::ostringstream out;for(const auto&t:rows)out<<nt(t)<<"\n";std::istringstream in(out.str());return Store::build(in);}
MemorySession::Staged stage(const Store& s,const std::string& text,std::stop_token stop={}){
    std::istringstream in(text);return MemorySession::stage(s,in,stop);
}
void query(const Store&s,const Rows& expected,const std::array<std::string,3>& constants){
    constexpr std::array<const char*,3> var{"?s","?p","?o"};
    std::string text="SELECT";for(std::size_t i=0;i<3;++i)if(constants[i].empty())text+=" "+std::string(var[i]);
    text+=" WHERE { ";for(std::size_t i=0;i<3;++i)text+=(constants[i].empty()?var[i]:constants[i])+" ";
    text+="}";std::istringstream in(text);Bag actual,wanted;
    s.select(triplebit::parse_query(in),[&](const Store::Row&r){actual.emplace(r.begin(),r.end());});
    for(const auto&t:expected){
        bool match=true;Binding b;
        for(std::size_t i=0;i<3;++i)if(constants[i].empty())b.push_back(t[i]);else if(constants[i]!=t[i])match=false;
        if(match)wanted.insert(std::move(b));
    }
    require(actual==wanted,"exact RDF projected bag");
}
void exact(const Store&s,const Rows& rows,const Triple& key){
    require(s.size()==rows.size(),"exact RDF cardinality");
    query(s,rows,{});query(s,rows,{key[0],"",""});query(s,rows,{"","",key[2]});
    query(s,rows,{key[0],"",key[2]});query(s,rows,{key[0],key[1],""});query(s,rows,{"",key[1],key[2]});
}
void quiet(){
    const auto w=diag::read();
    require(!w.rebuilt&&!w.endpoints&&!w.reference_rows&&!w.inline_postings&&!w.singleton_capacity,"no SPIP observed private full rebuild");
}
void work(const char* name,const Rows& rows){
#ifdef TRIPLEBIT_SPIP_WORK_COUNTERS
    const auto w=diag::read();
    std::map<std::string,std::set<std::string>> outgoing,incoming;
    std::set<std::string> predicates;
    for(const auto& t:rows){outgoing[t[0]].insert(t[1]);incoming[t[2]].insert(t[1]);predicates.insert(t[1]);}
    std::uint64_t endpoints=0,entries=0,singletons=0;
    for(const auto* side:{&outgoing,&incoming})for(const auto& [key,ps]:*side){(void)key;++endpoints;entries+=ps.size();singletons+=ps.size()==1;}
    require(w.rebuilt==1&&w.buckets==predicates.size()&&w.endpoints==endpoints&&w.logical_entries==entries&&
            w.singleton_entries==singletons&&w.reference_rows==2*rows.size()&&w.posting_size==w.reference_size&&
            w.posting_alignment==w.reference_alignment&&w.posting_size>0,"independent exact endpoint count and unchanged Posting representation layout");
#if defined(TRIPLEBIT_PRIVATE_MEMORY_SPIP)
    const bool admitted=predicates.size()==1;
#else
    const bool admitted=false;
#endif
    if(admitted){
        require(w.inline_postings==endpoints&&!w.legacy_singletons&&!w.singleton_capacity&&!w.vector_capacity&&!w.wah_postings,
                "all actual singleton postings inline, no owned vector capacity");
    }else{
        require(!w.inline_postings&&w.legacy_singletons==singletons&&w.singleton_capacity>=singletons,
                "exact legacy first vector storage on fallback");
    }
    std::cout<<"SPIP case="<<name<<" rows="<<rows.size()<<" buckets="<<w.buckets<<" endpoints="<<w.endpoints
             <<" entries="<<w.logical_entries<<" singleton="<<w.singleton_entries
             <<" inline="<<w.inline_postings<<" legacy="<<w.legacy_singletons
             <<" singleton_capacity="<<w.singleton_capacity<<" vector_capacity="<<w.vector_capacity
             <<" wah="<<w.wah_postings<<" reference_rows="<<w.reference_rows
             <<" sizeof="<<w.posting_size<<" alignof="<<w.posting_alignment<<"\n";
#else
    (void)name;(void)rows;quiet();
#endif
}
void fixture(const char* name,Rows rows,const Triple& key){
    diag::reset();const auto old=build(rows);quiet();const auto pinned=rows;
    const Triple marker{id('m',0),key[1],id('m',1)};
    require(!rows.contains(marker),"fresh same-predicate novel endpoints");
    diag::reset();auto changed=stage(old,edit(marker,true));require(changed.changes.inserted==1&&changed.changes.deleted==0,"exact changed receipt");
    rows.insert(marker);work(name,rows);exact(changed.store,rows,key);exact(old,pinned,key);
    diag::reset();const auto noop=stage(changed.store,edit(marker,true));require(!noop.changes.inserted&&!noop.changes.deleted,"exact unchanged receipt");quiet();exact(noop.store,rows,key);
    diag::reset();std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{(void)stage(changed.store,edit(marker,false),stop.get_token());}catch(const std::runtime_error&e){cancelled=std::string(e.what())=="query cancelled";}
    require(cancelled,"exact cancelled stage");quiet();
    diag::reset();auto removed=stage(changed.store,edit(marker,false));require(removed.changes.deleted==1&&!removed.changes.inserted,"exact removal");
    work("remove-same-predicate-novel",pinned);exact(removed.store,pinned,key);exact(changed.store,rows,key);
}
void directional(){
    Rows out,in,one,wide,multi;
    const auto p=id('p',0),hub=id('h',0);
    for(unsigned i=0;i<8192;++i){
        out.insert({hub,p,id('o',i)});in.insert({id('s',i),p,hub});one.insert({id('s',i),p,id('o',i)});
    }
    fixture("aligned-out",out,{hub,p,id('o',0)});
    fixture("aligned-in",in,{id('s',0),p,hub});
    fixture("one-to-one",one,{id('s',0),p,id('o',0)});
    for(unsigned pred=0;pred<12;++pred)for(unsigned i=0;i<32;++i)wide.insert({hub,id('p',pred),id('o',i)});
    fixture("many-predicate-wah",wide,{hub,p,id('o',0)});
    multi=one;for(unsigned i=0;i<64;++i)multi.insert({id('s',i),id('p',1),id('o',i)});
    fixture("two-predicate-adverse",multi,{id('s',0),p,id('o',0)});
}
void transition(){
    const Triple a{id('s',0),id('p',0),id('o',0)},b{id('s',0),id('p',1),id('o',0)};
    auto start=build({a});Rows rows{a};auto cur=start;
    diag::reset();auto empty=stage(cur,edit(a,false));require(empty.changes.deleted==1&&!empty.changes.inserted,"exact 1->0");
    rows.clear();work("transition-empty",rows);exact(empty.store,rows,a);exact(cur,{a},a);cur=empty.store;
    diag::reset();auto one=stage(cur,edit(a,true));require(one.changes.inserted==1&&!one.changes.deleted,"exact 0->1");
    rows.insert(a);work("transition-one",rows);exact(one.store,rows,a);exact(cur,{},a);cur=one.store;
    diag::reset();auto two=stage(cur,edit(b,true));require(two.changes.inserted==1&&!two.changes.deleted,"exact 1->2");
    rows.insert(b);work("transition-two",rows);exact(two.store,rows,a);exact(cur,{a},a);cur=two.store;
    diag::reset();auto back=stage(cur,edit(b,false));require(back.changes.deleted==1&&!back.changes.inserted,"exact 2->1");
    rows.erase(b);work("transition-back-one",rows);exact(back.store,rows,a);exact(cur,{a,b},a);cur=back.store;
    diag::reset();auto finish=stage(cur,edit(a,false));require(finish.changes.deleted==1&&!finish.changes.inserted,"exact final 1->0");
    work("transition-final-empty",{});exact(finish.store,{},a);exact(cur,{a},a);exact(start,{a},a);
}
void coexist(){
    Rows rows;const auto p=id('p',0);for(unsigned i=0;i<8192;++i)rows.insert({id('s',i),p,id('o',i)});
    auto seed=build(rows);const Triple extra{id('s',0),p,id('o',1)};
    diag::reset();auto seeded=stage(seed,edit(extra,true));rows.insert(extra);require(seeded.changes.inserted==1&&!seeded.changes.deleted,"existing term stage");
    work("existing-term-frozen-seed",rows);const auto old=seeded.store;const auto pinned=rows;
    const Triple before{id('s',4),p,id('o',4)},after{id('s',4),p,id('o',5)};
    diag::reset();auto swapped=stage(old,edit(before,false)+"; "+edit(after,true));
    require(swapped.changes.deleted==1&&swapped.changes.inserted==1,"exact P1/B1-compatible receipt");
    rows.erase(before);rows.insert(after);
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA)
    quiet(); // P1 frozen owner/legacy override, no full rebuild.
#else
    work("same-subject-full",rows);
#endif
    exact(swapped.store,rows,after);exact(old,pinned,before);
    const Triple marker{id('m',0),id('p',1),id('m',1)};
    diag::reset();auto multi=stage(swapped.store,edit(marker,true));rows.insert(marker);
    require(multi.changes.inserted==1&&!multi.changes.deleted,"exact novel predicate");
    work("multi-fallback",rows);exact(multi.store,rows,marker);exact(old,pinned,before);
    const Triple x{id('s',12),p,id('o',12)},y{id('s',12),p,id('o',13)};
    diag::reset();auto pair=stage(multi.store,edit(x,false)+"; "+edit(y,true));rows.erase(x);rows.insert(y);
    require(pair.changes.inserted==1&&pair.changes.deleted==1,"exact B1-compatible multi-predicate receipt");work("multi-pair-fallback",rows);exact(pair.store,rows,y);exact(old,pinned,before);
}
struct Temp{
    std::filesystem::path path;
    Temp(){const auto root=std::filesystem::temp_directory_path();
        for(unsigned i=0;i<256;++i){auto p=root/("triplebit-spip-test-"+std::to_string(i));if(std::filesystem::create_directory(p)){path=std::move(p);return;}}
        throw std::runtime_error("temp directory");
    }
    ~Temp(){std::error_code e;std::filesystem::remove_all(path,e);}
};
void disk_wal(){
    Rows rows;const auto p=id('p',0),hub=id('h',0);for(unsigned i=0;i<1200;++i)rows.insert({hub,p,id('o',i)});
    auto seed=build(rows);const Triple marker{id('m',0),p,id('m',1)};diag::reset();auto changed=stage(seed,edit(marker,true));rows.insert(marker);
    require(changed.changes.inserted==1&&!changed.changes.deleted,"exact snapshot source changed receipt");work("inline-save-source",rows);
    Temp tmp;auto file=tmp.path/"db.tb";diag::reset();changed.store.save(file);quiet();
    auto verify=[&](const Rows& wanted){
        auto eager=Store::open(file);auto disk=Store::open_disk(file,2*1024*1024);
        exact(eager,wanted,{hub,p,id('o',0)});exact(disk,wanted,{hub,p,id('o',0)});
        require(Store::verify(file)==wanted.size(),"independent snapshot index verification");quiet();
    };
    verify(rows);auto pinned=Store::open_disk(file,2*1024*1024);auto old=rows;
    bool refused=false;try{(void)stage(pinned,edit(marker,false));}catch(const std::invalid_argument&){refused=true;}
    require(refused,"disk stage refused");quiet();
    const Triple after{hub,p,id('w',0)};
    std::istringstream del(nt(marker)),ins(nt(after));
    const auto r=Store::update_snapshot(file,del,ins,2*1024*1024);require(r.deleted==1&&r.inserted==1,"exact WAL receipt");
    rows.erase(marker);rows.insert(after);verify(rows);exact(pinned,old,{hub,p,id('o',0)});
    Store::checkpoint(file,2*1024*1024);verify(rows);exact(pinned,old,{hub,p,id('o',0)});exact(changed.store,old,{hub,p,id('o',0)});
    auto invalid=tmp.path/"invalid.tb";{std::ofstream out(invalid,std::ios::binary);out.put('X');}
    bool rejected=false;try{(void)Store::open(invalid);}catch(const std::exception&){rejected=true;}
    require(rejected,"invalid snapshot remains rejected");quiet();
}
}
int main(){try{directional();transition();coexist();disk_wal();std::cout<<"PASS SPIP exact singleton posting degrees, vector capacity, old pins, fallbacks, snapshot and WAL\n";return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
