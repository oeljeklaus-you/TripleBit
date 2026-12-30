#include "storage/memory_session.hpp"
#include "storage/hprf_test.hpp"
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
namespace diag = triplebit::experimental::hprf_test;
using Triple = std::array<std::string,3>;
using Rows = std::set<Triple>;
using Binding = std::vector<std::string>;
using Bag = std::multiset<Binding>;
void require(bool v,const char* why){if(!v)throw std::runtime_error(why);}
std::string id(char c,unsigned n){
    auto digits=std::to_string(n);
    return "<urn:hprf:"+std::string(1,c)+std::string(6-digits.size(),'0')+digits+">";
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
    const auto w=diag::read();require(w.rebuilds==0&&w.header_checks==0&&w.folded_blocks==0&&
        w.small_buckets_bypassed==0&&w.large_buckets_checked==0&&w.legacy_nonwah_bypasses==0&&w.predicate_buckets==0&&
        w.skipped_rows==0&&w.decoded_rows==0&&w.reference_rows==0&&w.hash_updates==0&&
        w.preseal_verified==0&&w.sealed_verified==0&&w.wah_postings==0,"no trusted volatile rebuild");
}
void work(const char* name,const Rows& expected,std::uint64_t folds,bool wah=false){
#if defined(TRIPLEBIT_PRIVATE_MEMORY_HPRF) && defined(TRIPLEBIT_HPRF_WORK_COUNTERS)
    const auto rows=expected.size();
    std::map<std::string,std::uint64_t> cardinalities;
    for(const auto& t:expected)++cardinalities[t[1]];
    std::uint64_t small=0,large=0,checked=0;
    for(const auto& [predicate,n]:cardinalities){
        (void)predicate;
        if(n<1024)++small;else{++large;checked+=2*((n+1023)/1024);}
    }
    const auto w=diag::read();
    require(w.predicate_buckets==cardinalities.size(),"actual private predicate bucket count equals independent lexical cardinality, including empty");
    if(cardinalities.size()<8){
        require(!wah&&w.legacy_nonwah_bypasses==1&&w.rebuilds==1&&w.header_checks==0&&
            w.small_buckets_bypassed==0&&w.large_buckets_checked==0&&w.folded_blocks==0&&
            w.skipped_rows==0&&w.decoded_rows==0&&w.hash_updates==0&&w.reference_rows==2*rows&&
            w.preseal_verified==1&&w.sealed_verified==1&&w.wah_postings==0,
            "legacy scalar rebuild exact; no HPRF block work; independent reference verifies no WAH");
        std::cout<<"HPRF case="<<name<<" rows="<<rows<<" legacy=1 reference="<<w.reference_rows<<" wah=0 buckets="<<w.predicate_buckets<<"\n";
        return;
    }
    require(w.legacy_nonwah_bypasses==0&&w.small_buckets_bypassed==small&&w.large_buckets_checked==large&&w.header_checks==checked,
        "exact independent small-bucket bypass and large-bucket block admission");
    require(w.rebuilds==1&&w.folded_blocks==folds&&w.skipped_rows==folds*1024&&
        w.decoded_rows+w.skipped_rows==2*rows&&w.reference_rows==2*rows&&
        w.hash_updates==w.decoded_rows+w.folded_blocks&&w.preseal_verified==1&&w.sealed_verified==1,
        "exact independent preseal/sealed posting and header work");
    require(wah?w.wah_postings>0:w.wah_postings==0,"actual sealed WAH presence or exact absence");
    std::cout<<"HPRF case="<<name<<" rows="<<rows<<" folds="<<w.folded_blocks
        <<" skipped="<<w.skipped_rows<<" decoded="<<w.decoded_rows<<" hash="<<w.hash_updates
        <<" reference="<<w.reference_rows<<" headers="<<w.header_checks<<" small="<<w.small_buckets_bypassed<<" large="<<w.large_buckets_checked<<" wah="<<w.wah_postings<<" legacy=0 buckets="<<w.predicate_buckets<<"\n";
#else
    (void)expected;(void)folds;(void)wah;quiet();std::cout<<"HPRF case="<<name<<" ordinary exact bag\n";
#endif
}
const Triple marker{id('m',0),id('q',0),id('m',1)};
void fixture(const char* name,Rows rows,const Triple& key,std::uint64_t folds,bool wah=false){
    const auto old=build(rows);const auto pinned=rows;
    diag::reset();auto changed=stage(old,edit(marker,true));require(changed.changes.inserted==1&&changed.changes.deleted==0,"exact changed receipt");
    rows.insert(marker);work(name,rows,folds,wah);exact(changed.store,rows,key);exact(old,pinned,key);
    diag::reset();const auto noop=stage(changed.store,edit(marker,true));
    require(noop.changes.inserted==0&&noop.changes.deleted==0,"exact noop receipt");quiet();exact(noop.store,rows,key);
    diag::reset();std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{(void)stage(changed.store,edit(marker,false),stop.get_token());}catch(const std::runtime_error&e){cancelled=std::string(e.what())=="query cancelled";}
    require(cancelled,"exact cancellation");quiet();exact(changed.store,rows,key);
    diag::reset();auto removed=stage(changed.store,edit(marker,false));require(removed.changes.deleted==1&&removed.changes.inserted==0,"exact empty bucket removal");
    work("remove-marker-bucket",pinned,folds,wah);exact(removed.store,pinned,key);exact(changed.store,rows,key);
}
void directional(){
    Rows out,in,one,short_rows,exact_block,one_plus,full_mixed,mixed_small_wah,misaligned,cross,multi;
    const auto p=id('p',0),hub=id('h',0);
    for(unsigned i=0;i<8192;++i){
        out.insert({hub,p,id('o',i)});in.insert({id('s',i),p,hub});one.insert({id('s',i),p,id('o',i)});
    }
    for(unsigned i=0;i<1023;++i)short_rows.insert({hub,p,id('o',i)});
    for(unsigned i=0;i<1024;++i){exact_block.insert({hub,p,id('o',i)});full_mixed.insert({id('s',i),p,id('o',i)});}
    one_plus=exact_block;one_plus.insert({hub,p,id('o',1024)});
    for(unsigned pred=0;pred<12;++pred)for(unsigned i=0;i<128;++i)
        mixed_small_wah.insert({hub,id('p',pred),id('o',i)});
    misaligned.insert({id('a',0),p,id('o',6000)});
    for(unsigned i=0;i<1024;++i)misaligned.insert({hub,p,id('o',i)});
    for(unsigned i=0;i<1023;++i)misaligned.insert({id('z',0),p,id('o',3000+i)});
    cross.insert({id('a',0),p,id('o',6000)});
    for(unsigned i=0;i<2500;++i)cross.insert({hub,p,id('o',i)});
    for(unsigned i=0;i<1200;++i)cross.insert({id('z',0),p,id('o',3000+i)});
    for(unsigned pred=0;pred<12;++pred)for(unsigned i=0;i<2048;++i)multi.insert({hub,id('p',pred),id('o',i)});
    fixture("out-hub",out,{hub,p,id('o',0)},8);fixture("in-hub",in,{id('s',0),p,hub},8);
    fixture("one-to-one",one,{id('s',0),p,id('o',0)},0);
    fixture("under-block",short_rows,{hub,p,id('o',0)},0);
    fixture("exact-full-uniform",exact_block,{hub,p,id('o',0)},1);
    fixture("full-plus-partial",one_plus,{hub,p,id('o',0)},1);
    fixture("exact-full-mixed",full_mixed,{id('s',0),p,id('o',0)},0);
    fixture("many-small-predicate-wah",mixed_small_wah,{hub,p,id('o',0)},0,true);
    fixture("misaligned-hot",misaligned,{hub,p,id('o',0)},0);
    fixture("mixed-boundary",cross,{hub,p,id('o',0)},1);
    fixture("multi-predicate-wah",multi,{hub,p,id('o',0)},24,true);
}
void threshold_transition(bool potential_wah=false){
    const auto p=id('p',0),hub=id('h',0);Rows small;
    for(unsigned i=0;i<1023;++i)small.insert({hub,p,id('o',i)});
    if(potential_wah)for(unsigned pred=1;pred<8;++pred)
        small.insert({hub,id('p',pred),id('o',0)});
    const Triple edge{hub,p,id('o',1023)};
    auto before=build(small);
    diag::reset();auto full=stage(before,edit(edge,true));
    require(full.changes.inserted==1&&!full.changes.deleted,"boundary 1023 to 1024 receipt");
    auto enlarged=small;enlarged.insert(edge);
    work(potential_wah?"wah-boundary-grow-full":"boundary-grow-full",enlarged,1,potential_wah);exact(full.store,enlarged,edge);exact(before,small,edge);
    diag::reset();auto again=stage(full.store,edit(edge,false));
    require(again.changes.deleted==1&&!again.changes.inserted,"boundary 1024 to 1023 receipt");
    work(potential_wah?"wah-boundary-shrink-small":"boundary-shrink-small",small,0,potential_wah);exact(again.store,small,edge);exact(full.store,enlarged,edge);exact(before,small,edge);
}
void wah_transition(){
    const auto hub=id('h',0);
    Rows seven;for(unsigned p=0;p<7;++p)for(unsigned i=0;i<1024;++i)
        seven.insert({hub,id('p',p),id('o',i)});
    const Triple eighth{hub,id('p',7),id('o',0)};
    auto old=build(seven);auto eight=seven;eight.insert(eighth);
    const Triple within{hub,id('p',0),id('o',1024)};
    auto seven_plus=seven;seven_plus.insert(within);
    diag::reset();auto before=stage(old,edit(within,true));
    require(before.changes.inserted==1&&!before.changes.deleted,"same predicate before threshold receipt");
    work("wah-before-grow-7",seven_plus,0);exact(before.store,seven_plus,within);exact(old,seven,within);
    diag::reset();auto restored=stage(before.store,edit(within,false));
    require(restored.changes.deleted==1&&!restored.changes.inserted,"restore seven predicate receipt");
    work("wah-restore-before-grow-7",seven,0);exact(restored.store,seven,within);exact(before.store,seven_plus,within);
    old=restored.store;
    diag::reset();auto grow=stage(old,edit(eighth,true));
    require(grow.changes.inserted==1&&!grow.changes.deleted,"7 to 8 predicate exact receipt");
    work("wah-grow-8",eight,7,true);exact(grow.store,eight,eighth);exact(old,seven,{hub,id('p',0),id('o',0)});
    diag::reset();auto duplicate=stage(grow.store,edit(eighth,true));
    require(!duplicate.changes.inserted&&!duplicate.changes.deleted,"duplicate insert no rebuild");quiet();exact(duplicate.store,eight,eighth);
    diag::reset();auto shrink=stage(grow.store,edit(eighth,false));
    require(shrink.changes.deleted==1&&!shrink.changes.inserted,"8 to 7 predicate exact receipt");
    work("wah-shrink-7",seven,0);exact(shrink.store,seven,{hub,id('p',0),id('o',0)});exact(grow.store,eight,eighth);
    Rows disjoint_small,disjoint_full,mixed;
    for(unsigned p=0;p<8;++p){
        for(unsigned i=0;i<1024;++i)disjoint_full.insert({id('h',p),id('p',p),id('o',p*1024+i)});
        disjoint_small.insert({id('h',p),id('p',p),id('o',p)});
        if(p) mixed.insert({hub,id('p',p),id('o',0)});
    }
    for(unsigned i=0;i<2048;++i)mixed.insert({hub,id('p',0),id('o',i)});
    fixture("eight-disjoint-small-no-wah",disjoint_small,{hub,id('p',0),id('o',0)},0);
    fixture("eight-disjoint-full-no-wah",disjoint_full,{hub,id('p',0),id('o',0)},8);
    fixture("eight-mixed-wah",mixed,{hub,id('p',0),id('o',0)},2,true);
    Rows single{{hub,id('p',0),id('o',0)}};auto one=build(single);
    diag::reset();auto empty=stage(one,edit(*single.begin(),false));
    require(empty.changes.deleted==1&&!empty.changes.inserted,"last bucket deletion");
    work("empty-after-last-predicate",Rows{},0);exact(empty.store,Rows{},*single.begin());exact(one,single,*single.begin());
}
void coexist(){
    Rows rows;const auto p=id('p',0);for(unsigned i=0;i<8192;++i)rows.insert({id('s',i),p,id('o',i)});
    auto seed=build(rows);
    const Triple extra{id('s',0),p,id('o',1)};
    auto seeded=stage(seed,edit(extra,true));rows.insert(extra);const auto old=seeded.store;const auto pinned=rows;
    const Triple before{id('s',4),p,id('o',4)},after{id('s',4),p,id('o',5)};
    diag::reset();auto swapped=stage(old,edit(before,false)+"; "+edit(after,true));
    require(swapped.changes.deleted==1&&swapped.changes.inserted==1,"exact same-subject swap receipt");
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA)
    quiet(); // Existing P1 exact swap path; HPRF must not run.
#else
    work("same-subject-fallback",rows,0);
#endif
    rows.erase(before);rows.insert(after);exact(swapped.store,rows,after);exact(old,pinned,before);
    diag::reset();auto multi=stage(swapped.store,edit(marker,true));rows.insert(marker);
    require(multi.changes.inserted==1,"exact second predicate");work("multi-fallback",rows,0);
    const Triple b{id('s',12),p,id('o',12)},a{id('s',12),p,id('o',13)};
    diag::reset();auto pair=stage(multi.store,edit(b,false)+"; "+edit(a,true));
    require(pair.changes.deleted==1&&pair.changes.inserted==1,"exact B1-compatible multi-predicate receipt");
    work("multi-predicate-pair-fallback",rows,0);rows.erase(b);rows.insert(a);exact(pair.store,rows,a);exact(old,pinned,before);
}
struct Temp{
    std::filesystem::path path;
    Temp(){const auto root=std::filesystem::temp_directory_path();
        for(unsigned i=0;i<256;++i){auto p=root/("triplebit-hprf-test-"+std::to_string(i));if(std::filesystem::create_directory(p)){path=std::move(p);return;}}
        throw std::runtime_error("temp directory");
    }
    ~Temp(){std::error_code e;std::filesystem::remove_all(path,e);}
};
void disk_and_loader(){
    Rows rows;const auto p=id('p',0),hub=id('h',0);for(unsigned i=0;i<1200;++i)rows.insert({hub,p,id('o',i)});
    auto seed=build(rows);Temp tmp;auto file=tmp.path/"db.tb";seed.save(file);
    diag::reset();auto loaded=Store::open(file);quiet();exact(loaded,rows,{hub,p,id('o',0)});
    auto disk=Store::open_disk(file,2*1024*1024);diag::reset();bool refused=false;
    try{(void)stage(disk,edit(marker,true));}catch(const std::invalid_argument&){refused=true;}
    require(refused,"disk stage refused");quiet();
    const auto invalid=tmp.path/"bad.tb";{std::ofstream out(invalid,std::ios::binary);out.put('X');}
    diag::reset();bool rejected=false;try{(void)Store::open(invalid);}catch(const std::exception&){rejected=true;}
    require(rejected,"raw malformed snapshot still rejected");quiet();exact(seed,rows,{hub,p,id('o',0)});
}
}
int main(){try{directional();threshold_transition();threshold_transition(true);wah_transition();coexist();disk_and_loader();std::cout<<"PASS HPRF exact postings, RDF bags, old generation, fallback and cancellation\n";return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
