// Private test overlay only. No performance counters or hooks in product source.
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include "storage/memory_generation.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <filesystem>
#include <iostream>
#include <limits>
#include <map>
#include <new>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string_view>
#include <vector>

namespace {
using triplebit::Store;using triplebit::Id;using triplebit::Pair;
using Lex=std::array<std::string,3>;using Facts=std::set<Lex>;
using Session=triplebit::experimental::MemorySession;
using Owner=triplebit::experimental::MemoryGenerationOwner;
void need(bool b,const char* label){if(!b)throw std::runtime_error(label);}
std::vector<unsigned> events;
unsigned fault=99;std::stop_source* stop_source=nullptr;
struct Fault {
    Fault(unsigned phase,std::stop_source* stop=nullptr){fault=phase;stop_source=stop;}
    ~Fault(){fault=99;stop_source=nullptr;}
};
constexpr bool enabled=
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
    true;
#else
    false;
#endif
const std::string P="<urn:b1:p>",Q="<urn:b1:q>",A="<urn:b1:activate>";
std::string iri(std::string_view type,unsigned i){return "<urn:b1:"+std::string(type)+":"+std::to_string(i)+">";}
Lex row(unsigned s,unsigned o){return {iri("s",s),P,iri("o",o)};}
Lex filler(unsigned s,unsigned o){return {iri("f",s),Q,iri("g",o)};}
std::string nt(const Lex& f){return f[0]+" "+f[1]+" "+f[2]+" .\n";}
std::string update(Store::Edit e,const Facts& f){
 std::string text=e==Store::Edit::Insert?"INSERT DATA {\n":"DELETE DATA {\n";
 for(const auto& t:f)text+=nt(t);return text+"}";
}
std::string swap_request(const Lex& a,const Lex& b){return update(Store::Edit::Delete,{a})+"; "+update(Store::Edit::Insert,{b});}
Session::Staged stage(const Store& s,const std::string& req,std::stop_token stop={}){std::istringstream in(req);return Session::stage(s,in,stop);}
triplebit::Query query(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
bool ask(const Store& s,const Lex& f){return s.ask(query("ASK WHERE { "+nt(f)+" }"));}
Facts all(const Store& s){
 Facts rows;std::size_t count=0;s.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){
  need(r.size()==3,"full row width");rows.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])});++count;});
 need(count==rows.size()&&count==s.size(),"exact RDF multiplicity");return rows;
}
}

namespace triplebit::detail {
void b1_test_event(unsigned event){
    events.push_back(event);
    if(event==fault){if(stop_source)stop_source->request_stop();else throw std::bad_alloc();}
}
struct B1BlockPairTestAccess {
    static const Graph& graph(const Store& s){return *s.graph_;}
    static const void* owner(const Store& s){return graph(s).frozen_dictionary_.get();}
    static std::size_t slots(const Store& s){return graph(s).dictionary_view().size();}
    static bool same_block(const Graph::Block& a,const Graph::Block& b){
        return a.min_key==b.min_key&&a.max_key==b.max_key&&a.size==b.size&&a.object_first==b.object_first&&a.bytes==b.bytes&&a.restarts==b.restarts;
    }
    static std::vector<Pair> decode_direction(const Graph::Direction& d){
        std::vector<Pair> result;for(const auto& block:d.blocks){
            std::size_t offset=0;for(std::size_t j=0;j<block.size;++j){
                if(j%Graph::Block::restart_interval==0)need(block.restarts.at(j/Graph::Block::restart_interval)==offset,"restart exact");
                result.push_back(block.decode(offset));
                need(block.at(j)==result.back(),"restart decode exact");
            }
            need(offset==block.bytes.size(),"all block bytes consumed");
        }
        return result;
    }
    static std::pair<Id,Pair> numeric(const Store& s,const Lex& f){
        const auto& g=graph(s);const auto id=[&](const std::string& term){const auto x=g.lookup(term);need(x&&g.term(x)==term,"exact lexical ID");return x;};
        return {id(f[1]),{id(f[0]),id(f[2])}};
    }
    static void verify(const Store& s,const Facts& want){
        const auto& g=graph(s);
        using Counts=std::map<Id,std::map<Id,Id>>;
        Counts outgoing,incoming;std::map<Id,std::vector<Pair>> groups;
        for(const auto& f:want){const auto [p,pair]=numeric(s,f);groups[p].push_back(pair);++outgoing[pair.first][p];++incoming[pair.second][p];}
        need(g.buckets_.size()==groups.size()&&g.triple_count_==want.size(),"exact bucket inventory");
        const auto direction=[&](const Graph::Direction& actual,const std::vector<Pair>& truth,bool reverse){
            const auto ref=Graph::encode(truth,reverse);
            need(actual.blocks.size()==ref.blocks.size()&&actual.index.size()==ref.index.size(),"canonical full partition/index inventory");
            for(std::size_t q=0;q<ref.blocks.size();++q)need(same_block(actual.blocks[q],ref.blocks[q]),"exact canonical full-reference encoded bytes and restarts");
            need(decode_direction(actual)==truth,"independent numeric RDF reference order");
            std::set<Id> keys;for(const auto& b:actual.blocks){keys.insert(b.min_key);keys.insert(b.max_key);if(b.min_key>1)keys.insert(b.min_key-1);if(b.max_key<std::numeric_limits<Id>::max())keys.insert(b.max_key+1);}
            for(const auto& [key,val]:truth){(void)val;keys.insert(key);}
            for(auto key:keys){
                const auto low=std::lower_bound(actual.blocks.begin(),actual.blocks.end(),key,[](const auto& b,Id k){return b.max_key<k;});
                const auto high=std::upper_bound(low,actual.blocks.end(),key,[](Id k,const auto& b){return k<b.min_key;});
                need(actual.chunk_range(key)==std::pair{static_cast<std::size_t>(low-actual.blocks.begin()), static_cast<std::size_t>(high-actual.blocks.begin())},"learned chunk range exact independent binary search");
            }
        };
        for(auto& [id,v]:groups){
            std::sort(v.begin(),v.end());const auto it=g.buckets_.find(id);need(it!=g.buckets_.end()&&it->second.size==v.size(),"bucket exact size");
            direction(it->second.so,v,false);for(auto& [a,b]:v)std::swap(a,b);std::sort(v.begin(),v.end());direction(it->second.os,v,true);
        }
        const auto index=[&](const Graph::Postings& actual,const Counts& oracle,bool reverse){
            need(actual.size()==oracle.size(),"all distinct posting endpoints");
            for(const auto& [key,ps]:oracle){const auto it=actual.find(key);need(it!=actual.end(),"posting endpoint present");
                std::uint64_t total=0;Graph::Posting::Iterator itp;need(it->second.size()==ps.size(),"posting group size");
                for(const auto& [p,n]:ps){total+=n;need(itp.next(it->second)==p&&it->second.degree(p)==n,"posting exact iterator/degree");
                    need((reverse?g.eager_count(0,p,key):g.eager_count(key,p,0))==n,"bound eager count");}
                need(total==it->second.total,"posting total");
            }
        };
        index(g.outgoing_,outgoing,false);index(g.incoming_,incoming,true);
    }
    static void untouched(const Store& old,const Store& after,const Lex& removed){
        const auto [p,pair]=numeric(old,removed);const auto& a=graph(old).buckets_.at(p);const auto& b=graph(after).buckets_.at(p);
        const auto compare=[&](const Graph::Direction& x,const Graph::Direction& y,Pair former){
            const auto old_rows=decode_direction(x);const auto pos=std::lower_bound(old_rows.begin(),old_rows.end(),former);
            need(pos!=old_rows.end()&&*pos==former,"old removed rank exact");
            const auto changed=static_cast<std::size_t>(pos-old_rows.begin())/Graph::block_rows;
            need(x.blocks.size()==y.blocks.size(),"same cardinality partitions");
            for(std::size_t i=0;i<x.blocks.size();++i){
                if(i!=changed)need(same_block(x.blocks[i],y.blocks[i]),"every untargeted block byte/restart identical");
                else need(!same_block(x.blocks[i],y.blocks[i]),"exactly one target block changed");
            }
        };
        compare(a.so,b.so,pair);compare(a.os,b.os,{pair.second,pair.first});
        for(const auto& [pred,bucket]:graph(old).buckets_){if(pred==p)continue;const auto& after_bucket=graph(after).buckets_.at(pred);
            need(bucket.size==after_bucket.size,"unrelated bucket size");
            for(const auto* old_dir:{&bucket.so,&bucket.os}){const auto* new_dir=old_dir==&bucket.so?&after_bucket.so:&after_bucket.os;
                need(old_dir->blocks.size()==new_dir->blocks.size(),"unrelated bucket partition");
                for(std::size_t i=0;i<old_dir->blocks.size();++i)need(same_block(old_dir->blocks[i],new_dir->blocks[i]),"unrelated bucket block unchanged");}
        }
    }
};
}

namespace {
using Access=triplebit::detail::B1BlockPairTestAccess;
struct Seed {Store store;Facts facts;};
Seed seed(unsigned n,bool equal_span=false){
    Facts f;std::ostringstream text;
    for(unsigned i=0;i<n;++i){const auto t=equal_span&&i<=1024?row(0,i):row(i,i);need(f.insert(t).second,"seed unique");text<<nt(t);}
    for(unsigned i=0;i<8192&&i+n<8192;++i){const auto t=filler(i,i);f.insert(t);text<<nt(t);}
    // Dense equal-key fixture has fewer unique subjects; retain extra IDs so
    // both controls definitely cross the prior frozen-dictionary threshold.
    if(equal_span)for(unsigned i=10000;i<11000;++i){const auto t=filler(i,i);f.insert(t);text<<nt(t);}
    const std::array<Lex,3> special{{{iri("s",0),Q,"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
                                    {iri("s",0),Q,"<urn:b1:\xC3\xA9>"},
                                    {iri("s",0),Q,"<urn:b1:long:"+std::string(257,'x')+">"}}};
    for(const auto& t:special){f.insert(t);text<<nt(t);}
    std::istringstream in(text.str());const auto before=Store::build(in);
    const Lex activation={iri("s",0),A,iri("o",0)};f.insert(activation);
    auto changed=stage(before,update(Store::Edit::Insert,{activation}));need(changed.changes.inserted==1&&changed.changes.deleted==0,"freeze activation receipt");
    need(Access::slots(changed.store)>=16384&&Access::owner(changed.store),"exact frozen baseline owner");
    need(all(changed.store)==f,"frozen baseline exact RDF");return {changed.store,std::move(f)};
}
const std::vector<unsigned> fused_events{1,2,3,4,5,6,7,8};
void control(const Seed& old,const Lex& removed,const Lex& inserted,bool eligible){
    auto want=old.facts;const auto d=want.erase(removed);const auto i=want.insert(inserted).second;
    const auto* root=Access::owner(old.store);events.clear();auto r=stage(old.store,swap_request(removed,inserted));
    const auto expect=enabled&&eligible?fused_events:(d||i?std::vector<unsigned>{0,0,8}:std::vector<unsigned>{0,0});
    need(events==expect,"exact B1 admission/fallback callback trace");
    need(r.changes.deleted==d&&r.changes.inserted==i,"exact sequential DATA receipt");
    need(all(old.store)==old.facts&&all(r.store)==want,"old/new exact RDF bags");
    need(ask(r.store,removed)==want.contains(removed)&&ask(r.store,inserted)==want.contains(inserted),"exact touched ASK");
    Access::verify(r.store,want);Access::verify(old.store,old.facts);
    if(eligible){need(d==1&&i&&Access::owner(r.store)==root,"existing dictionary shared exactly");Access::untouched(old.store,r.store,removed);}
    if(!d&&!i)need(&Access::graph(old.store)==&Access::graph(r.store),"no-op Store identity");
}
void boundaries(){
    // Bucket caps and partial last block; n>=8192 enables learned index.
    for(unsigned n:{4095U,4096U,4097U,8191U,8192U,8193U,65536U,65537U}){
        const auto f=seed(n);control(f,row(0,0),row(0,1),n>=4096&&n<=65536);
        if(n==4097)control(f,row(4096,4096),row(4096,4095),true);
        if(n==8192){
            // Adjacent equal-key boundary new insertion remains same rank:
            // exact *pair* bounds admit although its key is also next block's key.
            control(f,row(1023,1023),row(1023,1024),true);
            control(f,row(1024,1024),row(1024,1023),true);
            control(f,row(1025,1025),row(1025,1024),true);
            control(f,row(2047,2047),row(2047,2048),true);
            control(f,row(2048,2048),row(2048,2047),true);
            control(f,row(1023,1023),row(1023,1025),false); // SO same, OS crosses
            control(f,row(1023,1023),row(1025,1023),false); // OS same, SO crosses
            auto crossed=stage(f.store,swap_request(row(1023,1023),row(1023,1024)));
            auto changed=f.facts;changed.erase(row(1023,1023));changed.insert(row(1023,1024));
            // After the first accepted swap the OS equal key spans blocks;
            // conservative inverse uses original S3 path and restores bytes.
            control({crossed.store,changed},row(1023,1024),row(1023,1023),false);
        }
    }
    const auto e=seed(8192,true);control(e,row(0,1),row(0,1025),false); // old SO key spans two blocks
}
void fallback(){
    const auto f=seed(8192);const auto old=row(0,0),absent=row(0,1),existing=row(1,1);
    control(f,absent,existing,false);control(f,absent,row(0,2),false);control(f,old,existing,false);control(f,old,old,false);
    control(f,old,{old[0],Q,old[2]},false);control(f,old,{old[0],P,"<urn:b1:novel>"},false);
    control(f,old,{old[0],P,"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"},false);
    control(f,old,{old[0],P,"<urn:b1:\xC3\xA9>"},false);
    control(f,old,{old[0],P,"<urn:b1:long:"+std::string(257,'x')+">"},false);
    events.clear();auto reverse=stage(f.store,update(Store::Edit::Insert,{absent})+"; "+update(Store::Edit::Delete,{old}));
    auto want=f.facts;want.erase(old);want.insert(absent);need(reverse.changes.inserted==1&&reverse.changes.deleted==1&&events==std::vector<unsigned>({0,0,8})&&all(reverse.store)==want,"reverse op fallback");
    events.clear();auto multi=stage(f.store,update(Store::Edit::Delete,{old,existing})+"; "+update(Store::Edit::Insert,{absent}));
    want.erase(existing);need(multi.changes.inserted==1&&multi.changes.deleted==2&&events==std::vector<unsigned>({0,0,8})&&all(multi.store)==want,"multi triple fallback");
    events.clear();auto blank=stage(f.store,update(Store::Edit::Delete,{old})+"; INSERT DATA { _:b "+P+" "+old[2]+" . }");
    want=f.facts;want.erase(old);auto actual=all(blank.store);unsigned extras=0;
    for(const auto& t:actual)if(!want.contains(t)){need(t[0].starts_with("_:")&&t[1]==P&&t[2]==old[2],"blank insertion shape");++extras;}
    need(blank.changes.deleted==1&&blank.changes.inserted==1&&events==std::vector<unsigned>({0,0,8})&&extras==1&&actual.size()==want.size()+1&&std::includes(actual.begin(),actual.end(),want.begin(),want.end())&&all(f.store)==f.facts,"blank fallback and old exact");
    bool refused=false;events.clear();try{(void)stage(f.store,swap_request(old,absent)+"; CLEAR DEFAULT");}catch(const std::invalid_argument&){refused=true;}
    need(refused&&events.empty()&&all(f.store)==f.facts,"unsupported trailing op fails before any callback");
}
void faults(){
    const auto f=seed(8192);const auto removed=row(0,0),inserted=row(0,1);const auto req=swap_request(removed,inserted);
    std::stop_source pre;pre.request_stop();bool failed=false;events.clear();try{(void)stage(f.store,req,pre.get_token());}catch(const std::runtime_error& e){failed=std::string_view(e.what())=="query cancelled";}
    need(failed&&events.empty()&&all(f.store)==f.facts,"pre-cancel before callbacks");
    if(enabled){
        for(unsigned phase:{1U,3U,4U,5U,6U,7U,8U}){
            events.clear();failed=false;{Fault hook(phase);try{(void)stage(f.store,req);}catch(const std::bad_alloc&){failed=true;}}
            need(failed&&events.size()==phase&&events.back()==phase&&all(f.store)==f.facts,"deterministic private allocation failure rollback");
            control(f,removed,inserted,true);
        }
        std::stop_source stop;events.clear();failed=false;{Fault hook(2,&stop);try{(void)stage(f.store,req,stop.get_token());}catch(const std::runtime_error& e){failed=std::string_view(e.what())=="query cancelled";}}
        need(failed&&events==std::vector<unsigned>({1,2})&&all(f.store)==f.facts,"cancel after local delete receipt preserves original");
        control(f,removed,inserted,true);
        // Actual generation owner uses stage privately. Seed in bounded
        // chunks, then hold the old read pin through a rejected update and
        // an explicitly fresh successful update; no hidden retry or revision.
        Owner owner(Owner::Limits{});for(unsigned b=0;b<8192;b+=256){Facts rows;for(unsigned i=b;i<b+256;++i)rows.insert(row(i,i));(void)owner.update(update(Store::Edit::Insert,rows),owner.version());}
        auto pin=owner.pin();const auto version=owner.version();const auto askold="ASK WHERE { "+nt(removed)+" }",asknew="ASK WHERE { "+nt(inserted)+" }";
        std::stop_source stopped;events.clear();failed=false;{Fault hook(2,&stopped);try{(void)owner.update(req,version,stopped.get_token());}catch(const std::runtime_error& e){failed=std::string_view(e.what())=="query cancelled";}}
        need(failed&&owner.version()==version&&pin.version()==version&&pin.ask(askold)&&!pin.ask(asknew)&&events==std::vector<unsigned>({1,2}),"owner revision and old pin unchanged on failure");
        events.clear();const auto result=owner.update(req,version);auto next=owner.pin();
        need(result.previous==version&&result.current.revision==version.revision+1&&result.changes.deleted==1&&result.changes.inserted==1&&events==fused_events&&next.ask(asknew)&&!next.ask(askold)&&pin.ask(askold)&&!pin.ask(asknew),"fresh stage one revision and disjoint immutable pins");
    }
}
constexpr std::size_t disk_budget=2*1024*1024;
Facts disk_want(){auto f=seed(8192).facts;f.erase(row(1023,1023));f.insert(row(1023,1024));return f;}
void verify_saved(const std::filesystem::path& path,const Facts& expected){
    auto eager=Store::open(path);need(all(eager)==expected,"saved eager exact RDF");Access::verify(eager,expected);
    need(all(Store::open_disk(path,disk_budget))==expected,"saved disk exact RDF");
}
void durable(const std::filesystem::path& path){
    need(!std::filesystem::exists(path),"fresh durable destination");const auto f=seed(8192);
    const auto r=stage(f.store,swap_request(row(1023,1023),row(1023,1024)));
    const auto want=disk_want();need(r.changes.deleted==1&&r.changes.inserted==1&&all(r.store)==want,"saved source exact receipt/RDF");
    r.store.save(path);verify_saved(path,want);const auto reopened=Store::open(path);
    for(const auto& lex:want)need(Access::numeric(r.store,lex)==Access::numeric(reopened,lex),"saved exact ID order");
}
void wal(const std::filesystem::path& path){
    const auto before=disk_want();verify_saved(path,before);const auto pinned=Store::open_disk(path,disk_budget);
    const auto removed=row(1023,1024);const Lex inserted={removed[0],removed[1],"<urn:b1:wal>"};
    std::istringstream d(nt(removed)),a(nt(inserted));const auto r=Store::update_snapshot(path,d,a,disk_budget);
    need(r.deleted==1&&r.inserted==1,"saved WAL exact receipt");auto want=before;want.erase(removed);want.insert(inserted);
    verify_saved(path,want);need(all(pinned)==before,"old saved disk pin after WAL");
    Store::checkpoint(path,disk_budget);verify_saved(path,want);
    auto backup=path;backup+=".backup";auto restore=path;restore+=".restored";
    need(!std::filesystem::exists(backup)&&!std::filesystem::exists(restore),"fresh backup/restore destinations");
    Store::backup(path,backup);Store::restore(backup,restore);verify_saved(restore,want);
    need(all(pinned)==before,"old saved disk pin after checkpoint and backup");
}
void w0_admission(){
    // Untimed product-shaped control. These are the same four lane names,
    // 16 ordered 512-row seed requests and exact 16 warm +128 measured-prefix
    // requests from the retained writer. Event hooks exist ONLY in test core.
    const auto wiri=[](unsigned lane,char kind,unsigned i){char b[40];const auto n=std::snprintf(b,sizeof b,"<urn:w0:l%u:%c%05u>",lane,kind,i);need(n>0&&static_cast<std::size_t>(n)<sizeof b,"w0 IRI");return std::string(b);};
    for(unsigned lane=0;lane<4;++lane){
        Owner owner(Owner::Limits{2,2,8192,1024*1024});const auto p="<urn:w0:l"+std::to_string(lane)+":p00>";
        const auto triple=[&](unsigned s,unsigned o){return wiri(lane,'s',s)+" "+p+" "+wiri(lane,'o',o)+" .";};
        for(unsigned k=0;k<16;++k){std::string q="INSERT DATA { ";for(unsigned i=k*512;i<(k+1)*512;++i){if(i!=k*512)q+=' ';q+=triple(i,i);}q+=" }";
            const auto prev=owner.version();events.clear();const auto r=owner.update(q,prev);
            need(r.previous==prev&&r.current.revision==k+1&&r.changes.inserted==512&&r.changes.deleted==0&&events==std::vector<unsigned>({0,8}),"w0 exact seed receipt/fallback");}
        unsigned warm_hits=0,timed_hits=0;std::set<unsigned> changed;
        for(unsigned j=0;j<144;++j){const unsigned i=2*((31*j)%4096);need(changed.insert(i).second,"w0 unique edit target");
            const auto q="DELETE DATA { "+triple(i,i)+" }; INSERT DATA { "+triple(i,i+1)+" }";
            const auto prev=owner.version();events.clear();const auto r=owner.update(q,prev);
            need(r.previous==prev&&r.current.revision==17+j&&r.changes.deleted==1&&r.changes.inserted==1,"w0 exact swap receipt");
            if(events==fused_events){++(j<16?warm_hits:timed_hits);}
            else need(events==std::vector<unsigned>({0,0,8}),"w0 exact fallback event trace");
        }
        auto pin=owner.pin();Facts actual,want;std::size_t count=0;
        pin.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const Store::Row& r){need(r.size()==3,"w0 width");actual.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])});++count;});
        for(unsigned i=0;i<8192;++i)want.insert({wiri(lane,'s',i),p,wiri(lane,'o',i+static_cast<unsigned>(changed.contains(i)))});
        need(count==8192&&actual==want&&pin.size()==8192&&pin.version().revision==160,"w0 exact final RDF/count/revision");
        need(warm_hits==(enabled?16U:0U)&&timed_hits==(enabled?128U:0U),"w0 actual narrow admission did not match preflight model");
        std::cout<<"ADMISSION lane="<<lane<<" warm_hits="<<warm_hits<<" timed_hits="<<timed_hits<<" final_rows=8192 revision=160\n";
    }
}
}
int main(int argc,char** argv){try{
    if(argc==1){boundaries();fallback();faults();}
    else if(argc==2&&std::string_view(argv[1])=="admission")w0_admission();
    else if(argc==3&&std::string_view(argv[1])=="write")durable(argv[2]);
    else if(argc==3&&std::string_view(argv[1])=="verify")verify_saved(argv[2],disk_want());
    else if(argc==3&&std::string_view(argv[1])=="wal")wal(argv[2]);
    else throw std::invalid_argument("B1 test [write|verify|wal <path>]");
    std::cout<<"PASS B1 exact rank/encoded bytes/restart/posting/old pin and fault regression mode="<<(enabled?"on":"off")<<"\n";return 0;
}catch(const std::exception& e){std::cerr<<"FAIL B1 "<<e.what()<<"\n";return 1;}}
