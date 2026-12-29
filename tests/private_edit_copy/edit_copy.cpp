// Independent private S3 correctness fixture, not built into product binaries.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include "storage/memory_generation.hpp"
#include <algorithm>
#include <filesystem>
#include <future>
#include <iostream>
#include <iterator>
#include <map>
#include <memory>
#include <new>
#include <numeric>
#include <set>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <tuple>
#include <vector>

using triplebit::Store;using triplebit::Id;using triplebit::Pair;
using triplebit::detail::Graph;using triplebit::experimental::MemorySession;
using Triple=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Triple>;using Bag=std::multiset<std::vector<std::string>>;
void need(bool b,const char* m){if(!b)throw std::runtime_error(m);}
constexpr auto A="<urn:a>",B="<urn:b>",C="<urn:c>",P="<urn:p>",Q="<urn:q>";
const std::string Long="\""+std::string(2048,'x')+"汉字🙂\"@zh";
std::string iri(const char* prefix,std::size_t n){return "<urn:"+std::string(prefix)+":"+std::to_string(n)+">";}
std::string nt(const Triple& r){auto& [s,p,o]=r;return s+" "+p+" "+o+" .\n";}
std::string body(const Rows& r){std::string b;for(const auto& t:r)b+=nt(t);return b;}
Rows fixture(){
    Rows r{{A,P,B},{A,P,C},{B,P,A},{C,Q,C},{B,Q,Long},{A,Q,"\"hello\""},
           {B,Q,"\"bonjour\"@fr"},{C,Q,"\"01\"^^<http://www.w3.org/2001/XMLSchema#integer>"}};
    // Dense predicate IDs and repeated endpoint ensure compressed posting,
    // smaller endpoints remain literal. Several degrees unequal across directions.
    for(std::size_t i=0;i<18;++i){r.emplace(A,iri("dense",i),B);r.emplace(C,iri("dense",i),B);}
    for(std::size_t i=0;i<2049;++i)r.emplace(iri("s",i),"<urn:wide>",iri("o",2049-i));
    for(std::size_t i=0;i<1025;++i)r.emplace(A,"<urn:wide>",iri("o",i));
    return r;
}
Store make(const Rows& r){std::istringstream in(body(r));return Store::build(in);}
triplebit::Query parse(const std::string& q){std::istringstream in(q);return triplebit::parse_query(in);}
Bag select(const Store& s,const std::string& q){
    Bag out;s.select(parse(q),[&](const Store::Row& row){std::vector<std::string> v;for(auto x:row)v.emplace_back(x);out.insert(std::move(v));});return out;
}
Rows all(const Store& s){
    Rows r;std::size_t n=0;
    s.select(parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& x){
        need(x.size()==3,"row width");r.emplace(std::string(x[0]),std::string(x[1]),std::string(x[2]));++n;
    });
    need(n==r.size()&&n==s.size(),"full bag duplicates");return r;
}
void exact(const Store& s,const Rows& r){
    need(all(s)==r,"full RDF bag");
    Bag join;for(const auto& [x,p,m]:r)if(p==P)
        for(const auto& [y,q,z]:r)if(q==Q&&m==y)join.insert({x,z});
    need(select(s,"SELECT ?s ?o WHERE { ?s <urn:p> ?m . ?m <urn:q> ?o }")==join,"join bag");
    need(select(s,"SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")==
      Bag{{"\""+std::to_string(r.size())+"\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},"typed count");
    need(s.ask(parse("ASK { <urn:b> <urn:p> <urn:a> }"))&&!s.ask(parse("ASK { <urn:missing> <urn:p> <urn:b> }")),"point ASK");
}
MemorySession::Staged stage(const Store& s,const std::string& text,std::stop_token stop={}){
    std::istringstream in(text);return MemorySession::stage(s,in,stop);
}
void counts(const MemorySession::Staged& s,std::uint64_t d,std::uint64_t i){need(s.changes.deleted==d&&s.changes.inserted==i,"exact edit receipt");}
constexpr auto replacement="DELETE DATA { <urn:a> <urn:p> <urn:b> . }; INSERT DATA { <urn:c> <urn:p> <urn:b> . }";
constexpr auto netzero="INSERT DATA { <urn:c> <urn:p> <urn:b> . }; DELETE DATA { <urn:c> <urn:p> <urn:b> . }";
constexpr auto novel="INSERT DATA { <urn:new-s> <urn:new-p> <urn:new-o> . }";
constexpr auto erase_novel="DELETE DATA { <urn:new-s> <urn:new-p> <urn:new-o> . }";
const Triple New{"<urn:new-s>","<urn:new-p>","<urn:new-o>"};

namespace triplebit::detail {
struct EditCopyTestAccess {
    using Degrees=std::map<Id,std::map<Id,Id>>;
    using Group=std::map<Id,std::vector<Pair>>;
    using Stats=std::vector<std::tuple<Id,std::uint64_t,Id,Id,Id,Id,Id,Id>>;
    static const Graph& get(const Store& s){return *s.graph_;}
    static bool same(const Store& a,const Store& b){return a.graph_==b.graph_;}
    static const auto& terms(const Store& s){return get(s).dictionary_;}
    static Store dataset_blanks_fixture(const Store& s) {
        auto g=std::make_shared<Graph>(get(s));
        g->visible_blanks_=DatasetBlanks{"fixture_scope_", ""};
        return Store(std::move(g));
    }
    static Stats stats(const std::vector<Graph::PredicateStats>& s){
        Stats r;for(const auto& x:s)r.emplace_back(x.predicate,x.rows,x.subjects.distinct,x.subjects.mode,x.subjects.peak,x.objects.distinct,x.objects.mode,x.objects.peak);return r;
    }
    static Stats stored_stats(const Store& s){return stats(get(s).statistics_);}
    static void stable(const Store& a,const Store& b,std::size_t extra){
        const auto& x=terms(a);const auto& y=terms(b);
        need(y.size()==x.size()+extra&&std::equal(x.begin(),x.end(),y.begin()),"stable lexical IDs");
    }
    static void direction(const Graph::Direction& actual,const std::vector<Pair>& oracle,bool os){
        auto encoded=Graph::encode(oracle,os);
        need(actual.blocks.size()==encoded.blocks.size()&&actual.index.size()==encoded.index.size(),"SO/OS block/index count");
        std::vector<Pair> decoded;
        for(std::size_t i=0;i<actual.blocks.size();++i){
            const auto& a=actual.blocks[i];const auto& b=encoded.blocks[i];
            need(a.size==b.size&&a.min_key==b.min_key&&a.max_key==b.max_key&&a.object_first==os&&
                 a.bytes==b.bytes&&a.restarts==b.restarts,"SO/OS exact encode");
            std::size_t off=0;for(std::size_t j=0;j<a.size;++j)decoded.push_back(a.decode(off));
            need(off==a.bytes.size(),"SO/OS entire payload decoded");
        }
        need(decoded==oracle,"SO/OS independent ordered pairs");
        for(std::size_t i=0;i<actual.index.size();++i){
            const auto& x=actual.index[i];const auto& y=encoded.index[i];
            need(x.count==y.count,"index segment count");
            for(std::size_t j=0;j<x.count;++j){
                const auto& a=x.segments[j];const auto& b=y.segments[j];
                need(std::tie(a.last_key,a.first,a.end,a.origin,a.slope,a.intercept,a.min_error,a.max_error)==
                     std::tie(b.last_key,b.first,b.end,b.origin,b.slope,b.intercept,b.min_error,b.max_error),"index segment exact");
            }
        }
    }
    static void posting(const Graph& g,const Graph::Postings& actual,const Degrees& expected,bool incoming,bool require_mix){
        need(actual.size()==expected.size(),"exact endpoint set");
        bool saw_compressed=false,saw_literal=false;
        for(const auto& [id,degrees]:expected){
            const auto& a=actual.at(id);Graph::Posting b;
            for(const auto& [pred,n]:degrees){b.entries.emplace_back(pred,n);b.total+=n;}
            b.seal();
            need(a.total==b.total&&a.size()==degrees.size()&&a.first_group==b.first_group&&a.entries==b.entries&&a.bits==b.bits&&a.counts==b.counts,"posting exact encoded payload");
            saw_compressed|=!a.bits.empty();saw_literal|=a.bits.empty();
            Graph::Posting::Iterator it;
            for(const auto& [pred,n]:degrees){
                need(it.next(a)==pred&&a.degree(pred)==n,"independent degree+iterator");
                need(g.eager_count(incoming?0:id,pred,incoming?id:0)==n,"exact eager degree");
            }
            need(it.next(a)==0&&a.degree(0)==0,"posting iterator exhaustion/missing");
            need(g.eager_count(incoming?0:id,0,incoming?id:0)==a.total,"eager total");
            const auto found=g.eager_predicate_counts(incoming?0:id,incoming?id:0,degrees.size(),{});
            std::vector<std::pair<Id,std::uint64_t>> want;
            for(const auto& [pred,n]:degrees)want.emplace_back(pred,n);
            need(found==want,"eager group exact");
        }
        if(require_mix)need(saw_compressed&&saw_literal,"actual compressed and literal posting paths");
        for(Id id=1;id<g.dictionary_.size();++id)if(!expected.contains(id))
            need(g.eager_count(incoming?0:id,0,incoming?id:0)==0,"orphan/absent endpoint");
    }
    static void check(const Store& s,const Rows& r,bool want_stats,bool require_mix=true){
        const auto& g=get(s);need(!g.on_disk()&&!g.has_dataset_blanks(),"eager scope");
        need(!g.dictionary_.empty()&&g.dictionary_[0].empty()&&g.ids_.size()+1==g.dictionary_.size(),"ID0/map cardinality");
        for(std::size_t i=1;i<g.dictionary_.size();++i)
            need(g.lookup(g.dictionary_[i])==i&&g.term(static_cast<Id>(i))==g.dictionary_[i]&&g.ids_.at(g.dictionary_[i])==i,"term/id bijection");
        Group so,os;Degrees out,in;
        for(const auto& [s,p,o]:r){
            Id si=g.lookup(s),pi=g.lookup(p),oi=g.lookup(o);need(si&&pi&&oi,"oracle IDs found");
            so[pi].emplace_back(si,oi);os[pi].emplace_back(oi,si);++out[si][pi];++in[oi][pi];
        }
        need(g.buckets_.size()==so.size()&&g.triple_count_==r.size(),"exact bucket and graph cardinality");
        Stats expected;
        auto summarize=[](const std::vector<Pair>& rows){
            std::map<Id,Id> d;for(const auto& [key,value]:rows){(void)value;++d[key];}
            Id mode=0,peak=0;for(const auto& [key,n]:d)if(n>peak){mode=key;peak=n;}
            return std::tuple{static_cast<Id>(d.size()),mode,peak};
        };
        for(auto& [p,rows]:so){
            auto& inverse=os.at(p);std::sort(rows.begin(),rows.end());std::sort(inverse.begin(),inverse.end());
            const auto& b=g.buckets_.at(p);
            need(b.size==rows.size()&&g.eager_count(0,p,0)==rows.size(),"exact predicate size");
            direction(b.so,rows,false);direction(b.os,inverse,true);
            auto [sd,sm,sp]=summarize(rows);auto [od,om,op]=summarize(inverse);
            expected.emplace_back(p,rows.size(),sd,sm,sp,od,om,op);
        }
        posting(g,g.outgoing_,out,false,require_mix);posting(g,g.incoming_,in,true,require_mix);
        need(g.eager_count(0,0,0)==r.size(),"whole graph eager count");
        need(stats(g.collect_statistics())==expected,"recalculated stats oracle");
        need(want_stats?stats(g.statistics_)==expected:g.statistics_.empty(),"stored stats semantics");
    }
    static void indexed_control(const Store& s,const Rows& rows){
        const auto& g=get(s);
        need(rows.size()==7169&&g.buckets_.size()==1&&g.size()==rows.size(),"indexed 7169-row control");
        const auto pid=g.lookup("<urn:index-p>");need(pid!=0,"indexed predicate");
        const auto& bucket=g.buckets_.at(pid);
        std::vector<Pair> so,os;
        for(const auto& [sub,pred,obj]:rows){
            need(pred=="<urn:index-p>","independent indexed predicate");
            auto a=g.lookup(sub),b=g.lookup(obj);need(a&&b,"indexed control term IDs");
            so.emplace_back(a,b);os.emplace_back(b,a);
        }
        std::sort(so.begin(),so.end());std::sort(os.begin(),os.end());
        // The 3074-row structural predicate covers compressed blocks but not
        // the eight-block index eligibility. This isolated build proves both.
        need(bucket.so.blocks.size()==8&&bucket.os.blocks.size()==8&&
             bucket.so.index.size()==2&&bucket.os.index.size()==2,"actual indexed SO/OS directions");
        direction(bucket.so,so,false);direction(bucket.os,os,true);
        for(const auto* d:{&bucket.so,&bucket.os}){
            const auto& pairs=d==&bucket.so?so:os;
            for(std::size_t i:{std::size_t(0),std::size_t(1023),std::size_t(1024),std::size_t(7168)}){
                auto key=pairs.at(i).first;
                auto [first,last]=d->chunk_range(key);
                auto lo=std::lower_bound(d->blocks.begin(),d->blocks.end(),key,
                  [](const Graph::Block& b,Id k){return b.max_key<k;});
                auto hi=std::upper_bound(lo,d->blocks.end(),key,
                  [](Id k,const Graph::Block& b){return k<b.min_key;});
                need(first==static_cast<std::size_t>(lo-d->blocks.begin())&&
                     last==static_cast<std::size_t>(hi-d->blocks.begin())&&first<last,"indexed chunk range oracle");
            }
        }
    }
    static void clone(const Graph& before,const Graph& next){
        need(before.dictionary_==next.dictionary_&&before.ids_==next.ids_&&before.size()==next.size()&&
             before.buckets_.size()==next.buckets_.size()&&before.canonical_terms_==next.canonical_terms_&&
             !before.visible_blanks_&&!next.visible_blanks_&&
             before.disk_==next.disk_&&before.memory_budget_==next.memory_budget_&&
             before.wal_terms_.size()==next.wal_terms_.size()&&before.disk_changes_.size()==next.disk_changes_.size()&&
             before.disk_insertions_==next.disk_insertions_&&before.overlay_estimates_==next.overlay_estimates_,"copied non-derived graph fields");
        for(const auto& [id,b]:before.buckets_){
            const auto& n=next.buckets_.at(id);need(b.size==n.size,"clone bucket size");
            for(const auto* old:{&b.so,&b.os}){
                const auto& now=old==&b.so?n.so:n.os;
                need(old->blocks.size()==now.blocks.size(),"clone blocks");
                for(std::size_t i=0;i<old->blocks.size();++i)
                    need(old->blocks[i].bytes==now.blocks[i].bytes&&old->blocks[i].restarts==now.blocks[i].restarts,"clone exact encoded bytes");
            }
        }
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_EDIT_COPY
        need(next.outgoing_.empty()&&next.incoming_.empty()&&next.statistics_.empty(),"actual private stage omits only derived fields");
#else
        need(next.outgoing_.size()==before.outgoing_.size()&&next.incoming_.size()==before.incoming_.size()&&stats(next.statistics_)==stats(before.statistics_),"stock full clone control");
#endif
    }
};
extern thread_local void (*edit_copy_test_hook)(int,const Graph&,const Graph&);
}
using Inspect=triplebit::detail::EditCopyTestAccess;
thread_local int calls[3]={},fail_phase=-1,cancel_phase=-1;
thread_local std::stop_source* stop_source=nullptr;
void hook(int phase,const Graph& old,const Graph& next){
    need(phase>=0&&phase<3,"hook phase");
    ++calls[phase];if(phase==0)Inspect::clone(old,next);
    if(phase==cancel_phase&&stop_source)stop_source->request_stop();
    if(phase==fail_phase)throw std::bad_alloc();
}
struct Hook {
    Hook(int fail=-1,int cancel=-1,std::stop_source* stop=nullptr){
        std::fill(std::begin(calls),std::end(calls),0);fail_phase=fail;cancel_phase=cancel;stop_source=stop;
        triplebit::detail::edit_copy_test_hook=hook;
    }
    ~Hook(){triplebit::detail::edit_copy_test_hook=nullptr;stop_source=nullptr;fail_phase=cancel_phase=-1;}
};

void indexed_control(){
    Rows rows;
    for(std::size_t i=0;i<7169;++i)
        rows.emplace(iri("index-s",i),"<urn:index-p>",iri("index-o",i));
    auto store=make(rows);Inspect::indexed_control(store,rows);
    need(all(store)==rows,"indexed control full RDF bag");
    for(std::size_t i:{std::size_t(0),std::size_t(1023),std::size_t(1024),std::size_t(7168)})
        need(store.ask(parse("ASK { "+iri("index-s",i)+" <urn:index-p> "+iri("index-o",i)+" }")),"indexed point hit");
    need(!store.ask(parse("ASK { <urn:index-s:7169> <urn:index-p> <urn:index-o:7169> }")),"indexed point miss");
}

void structural(const std::filesystem::path& work){
    auto rows=fixture();auto built=make(rows);auto db=work/"analyzed.tb";
    need(!std::filesystem::exists(db),"fresh analyze fixture");built.save(db);
    need(Store::analyze(db)>0,"actual statistics generated");
    auto old=Store::open(db);auto stats=Inspect::stored_stats(old);
    need(!stats.empty(),"eager opened old stats");Inspect::check(old,rows,true);exact(old,rows);
    for(const auto* statement:{"INSERT DATA { <urn:a> <urn:p> <urn:b> . }",
          "DELETE DATA { <urn:unknown> <urn:p> <urn:b> . }",
          "INSERT DATA { <urn:a> <urn:q> \"h\\u0065llo\" . }",
          "INSERT DATA { <urn:b> <urn:q> \"bonjour\"@FR . }"}){
        Hook h;auto z=stage(old,statement);counts(z,0,0);
        need(Inspect::same(old,z.store)&&calls[0]==1&&calls[2]==0,"no-op original graph, no rebuild");
        need(Inspect::stored_stats(z.store)==stats,"no-op old stats");
    }
    MemorySession::Staged edited=[&]{Hook h;auto r=stage(old,replacement);counts(r,1,1);
        need(calls[0]==1&&calls[1]==2&&calls[2]==1,"actual clone/edit/rebuild visits");return r;}();
    auto changed=rows;changed.erase({A,P,B});changed.emplace(C,P,B);
    exact(edited.store,changed);Inspect::check(edited.store,changed,false);Inspect::stable(old,edited.store,0);
    exact(old,rows);Inspect::check(old,rows,true);
    auto net=stage(old,netzero);counts(net,1,1);need(!Inspect::same(net.store,old),"positive counters net-zero new graph");
    exact(net.store,rows);Inspect::check(net.store,rows,false);Inspect::stable(old,net.store,0);
    auto fresh=stage(old,novel);counts(fresh,0,1);auto expanded=rows;expanded.insert(New);
    exact(fresh.store,expanded);Inspect::check(fresh.store,expanded,false);Inspect::stable(old,fresh.store,3);
    auto gone=stage(fresh.store,erase_novel);counts(gone,1,0);exact(gone.store,rows);Inspect::check(gone.store,rows,false);Inspect::stable(fresh.store,gone.store,0);
    auto reinserted=stage(gone.store,novel);counts(reinserted,0,1);exact(reinserted.store,expanded);Inspect::stable(gone.store,reinserted.store,0);
    for(int phase=0;phase<3;++phase){
        Hook h(phase);bool caught=false;
        try{(void)stage(old,replacement);}catch(const std::bad_alloc&){caught=true;}
        need(caught&&calls[phase]>0,"deterministic injected allocation exception");
        exact(old,rows);need(Inspect::stored_stats(old)==stats,"fault old stats retained");
    }
    for(int phase=1;phase<=2;++phase){
        std::stop_source stop;Hook h(-1,phase,&stop);bool caught=false;
        try{(void)stage(old,replacement,stop.get_token());}
        catch(const std::runtime_error& e){caught=std::string(e.what())=="query cancelled";}
        need(caught&&calls[phase]>0&&stop.stop_requested(),"deterministic cancel after edit/rebuild");
        exact(old,rows);need(Inspect::stored_stats(old)==stats,"cancel old stats retained");
    }
    auto disk=Store::open_disk(db,64*1024*1024);bool rejected=false;
    try{(void)stage(disk,novel);}catch(const std::invalid_argument&){rejected=true;}
    need(rejected,"disk input refused");
    {
        auto scoped=Inspect::dataset_blanks_fixture(old);Hook h;bool refused=false;
        try{(void)stage(scoped,novel);}catch(const std::invalid_argument& e){refused=std::string(e.what())=="memory session requires a standalone eager graph";}
        need(refused&&calls[0]==0,"dataset blanks refused before clone");
    }
    for(auto bad:{"INSERT { <urn:a> <urn:p> <urn:new> } WHERE {}","INSERT DATA { GRAPH <urn:g> { <urn:a> <urn:p> <urn:new> } }"}){
        Hook h;bool refused=false;try{(void)stage(old,bad);}catch(const std::invalid_argument&){refused=true;}
        catch(const std::runtime_error& e){refused=std::string(e.what()).starts_with("line ");}
        need(refused&&calls[0]==0,"unsupported update rejected before clone");
    }
    need(Store::verify(db)==rows.size(),"original analyzed snapshot unchanged");exact(Store::open(db),rows);
}

Rows pinned_rows(const triplebit::experimental::MemoryGenerationOwner::ReadPin& pin){
    Rows rows;std::size_t n=0;
    pin.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const Store::Row& x){
        need(x.size()==3,"pin row width");rows.emplace(std::string(x[0]),std::string(x[1]),std::string(x[2]));++n;
    });need(n==rows.size(),"pin duplicate");return rows;
}
void directional_update(){
    // Small independent endpoint oracle: touched predicate P persists,
    // Q disappears, and A/Y moves to R. Query both posting directions.
    constexpr auto X="<urn:x>",Y="<urn:y>",Z="<urn:z>",R="<urn:r>";
    Rows old_rows{{A,P,X},{B,P,X},{A,Q,Y},{C,R,Z}};
    Rows new_rows{{B,P,X},{A,R,Y},{C,R,Z}};
    auto old=make(old_rows);
    auto update="DELETE DATA { <urn:a> <urn:p> <urn:x> . <urn:a> <urn:q> <urn:y> . }; INSERT DATA { <urn:a> <urn:r> <urn:y> . }";
    auto changed=stage(old,update);counts(changed,2,1);
    need(all(changed.store)==new_rows&&all(old)==old_rows,"directional exact RDF old/new");
    Inspect::check(changed.store,new_rows,false,false);Inspect::check(old,old_rows,false,false);
    need(select(changed.store,"SELECT ?p ?o WHERE { <urn:a> ?p ?o }")==Bag{{R,Y}},"new outgoing posting");
    need(select(changed.store,"SELECT ?s ?p WHERE { ?s ?p <urn:x> }")==Bag{{B,P}},"new incoming retained P");
    need(select(changed.store,"SELECT ?s ?p WHERE { ?s ?p <urn:y> }")==Bag{{A,R}},"new incoming moved to R");
    need(select(changed.store,"SELECT ?s ?o WHERE { ?s <urn:q> ?o }").empty(),"removed predicate empty");
    need(select(old,"SELECT ?p ?o WHERE { <urn:a> ?p ?o }")==Bag{{P,X},{Q,Y}},"old outgoing retained");
    need(select(old,"SELECT ?s ?p WHERE { ?s ?p <urn:x> }")==Bag{{A,P},{B,P}},"old incoming retained");
    using Owner=triplebit::experimental::MemoryGenerationOwner;
    Owner owner({2,3,64,1024*1024});auto v0=owner.version();
    auto seed=owner.update("INSERT DATA { "+body(old_rows)+" }",v0);
    need(seed.changes.inserted==4,"directional owner seed");
    auto v=owner.version();auto pinned=owner.pin();
    auto noop=owner.update("INSERT DATA { <urn:a> <urn:p> <urn:x> . }; DELETE DATA { <urn:missing> <urn:p> <urn:x> . }",v);
    need(noop.changes.deleted==0&&noop.changes.inserted==0&&noop.current==v&&owner.version()==v,"true no-op owner revision");
    auto same=owner.update("DELETE DATA { <urn:a> <urn:p> <urn:x> . }; INSERT DATA { <urn:a> <urn:p> <urn:x> . }",v);
    need(same.changes.deleted==1&&same.changes.inserted==1&&same.current.revision==v.revision+1,"delete/reinsert positive receipt one revision");
    {auto after_same=owner.pin();need(pinned_rows(after_same)==old_rows&&pinned_rows(pinned)==old_rows,"delete/reinsert unchanged RDF");}
    // The second pin has been released before publishing another revision.
    auto next=owner.update(update,same.current);
    need(next.changes.deleted==2&&next.changes.inserted==1&&next.current.revision==same.current.revision+1,"directional owner changed receipt revision");
    auto fresh=owner.pin();need(pinned_rows(fresh)==new_rows&&pinned_rows(pinned)==old_rows,"directional owner pinned old/new");
}

void owner_semantics(){
    using Owner=triplebit::experimental::MemoryGenerationOwner;
    // Small owner seed, avoiding M0's 4 MiB parser staging budget for bulk graph.
    Rows expected{{A,P,B},{B,P,A},{B,Q,Long},{C,Q,C}};
    Owner owner({2,3,64,1024*1024});const auto v0=owner.version();
    auto seed=owner.update("INSERT DATA { "+body(expected)+" }",v0);need(seed.changes.inserted==4&&seed.current.revision==v0.revision+1,"owner seed");
    auto v=owner.version();
    {
        auto old=owner.pin();auto noop=owner.update("INSERT DATA { <urn:a> <urn:p> <urn:b> . }",v);
        need(noop.previous==v&&noop.current==v&&owner.version()==v&&pinned_rows(old)==expected,"owner no-op revision");
        for(int phase:{0,1,2}){
            Hook h(phase);bool caught=false;try{(void)owner.update(replacement,v);}catch(const std::bad_alloc&){caught=true;}
            need(caught&&calls[phase]>0&&owner.version()==v&&pinned_rows(old)==expected,"owner rollback exception+revision");
        }
        std::stop_source stop;{Hook h(-1,1,&stop);bool caught=false;
            try{(void)owner.update(replacement,v,stop.get_token());}catch(const std::runtime_error& e){caught=std::string(e.what())=="query cancelled";}
            need(caught&&calls[1]>0&&owner.version()==v&&pinned_rows(old)==expected,"owner rollback cancel+revision");}
    }
    auto net=owner.update(netzero,v);need(net.changes.inserted==1&&net.changes.deleted==1&&net.current.revision==v.revision+1,"net-zero positive receipt increments revision");v=net.current;
    auto old=owner.pin();std::promise<bool> ready;auto admitted=ready.get_future();std::promise<void> release;auto unblock=release.get_future().share();
    bool signalled=false;Rows captured;std::exception_ptr fail;
    std::jthread reader([&]{
        try{old.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const Store::Row& row){
            if(!signalled&&row[2]==Long){std::string_view borrowed=row[2];std::string copy(borrowed);signalled=true;ready.set_value(true);unblock.wait();need(borrowed==copy,"old borrowed term stable across publish");}
            captured.emplace(std::string(row[0]),std::string(row[1]),std::string(row[2]));
        });}catch(...){fail=std::current_exception();}
        if(!signalled)ready.set_value(false);
    });
    auto next_expected=expected;next_expected.erase({A,P,B});next_expected.emplace(C,P,B);
    try{
        need(admitted.get(),"old pin callback barrier");
        auto commit=owner.update(replacement,v);need(commit.previous==v&&commit.current.revision==v.revision+1&&commit.changes.deleted==1&&commit.changes.inserted==1,"one committed revision");
        auto fresh=owner.pin();need(pinned_rows(fresh)==next_expected&&fresh.version()==commit.current,"new pin exact");
        bool stale=false;try{(void)owner.update(novel,v);}catch(const Owner::Stale&){stale=true;}need(stale,"stale expected revision refused");
    }catch(...){release.set_value();reader.join();throw;}
    release.set_value();reader.join();if(fail)std::rethrow_exception(fail);
    need(captured==expected&&pinned_rows(old)==expected&&old.version()==v,"actual old callback and pin unchanged");
}

void durable(const std::string& mode,const std::filesystem::path& work){
    auto rows=fixture();auto db=work/"fixture.tb",archive=work/"backup.tb",restored=work/"restored.tb";
    constexpr std::size_t disk=64*1024*1024;
    auto verify=[&](const auto& path,const Rows& expected){need(Store::verify(path)==expected.size(),"durable verify count");exact(Store::open(path),expected);exact(Store::open_disk(path,disk),expected);};
    if(mode=="seed"){need(!std::filesystem::exists(db),"fresh fixture");make(rows).save(db);verify(db,rows);}
    else if(mode=="read-seed")verify(db,rows);
    else if(mode=="wal"){
        verify(db,rows);auto pin=Store::open_disk(db,disk);auto stale=Store::begin_disk(db,disk);
        std::istringstream attempted("<urn:stale> <urn:p> <urn:a> .\n");need(stale.apply(attempted,Store::Edit::Insert)==1,"stale pending edit");
        std::istringstream d(nt({A,P,B})),i(nt({C,P,B})+nt(New));auto receipt=Store::update_snapshot(db,d,i,disk);
        need(receipt.deleted==1&&receipt.inserted==2,"durable WAL receipt");bool conflict=false;
        try{(void)stale.commit();}catch(const std::runtime_error& e){conflict=std::string(e.what())=="transaction conflict: database changed after begin";}
        need(conflict,"stale durable conflict");exact(pin,rows);rows.erase({A,P,B});rows.emplace(C,P,B);rows.insert(New);verify(db,rows);
    }else if(mode=="checkpoint-backup"){
        rows.erase({A,P,B});rows.emplace(C,P,B);rows.insert(New);verify(db,rows);auto pin=Store::open_disk(db,disk);
        Store::checkpoint(db,disk);verify(db,rows);exact(pin,rows);
        need(!std::filesystem::exists(archive)&&!std::filesystem::exists(restored),"fresh backup");
        Store::backup(db,archive);Store::restore(archive,restored);verify(restored,rows);
    }else if(mode=="read-restored"){
        rows.erase({A,P,B});rows.emplace(C,P,B);rows.insert(New);verify(db,rows);verify(restored,rows);
    }else need(false,"unknown durable mode");
}
int main(int argc,char** argv){
    try{
        std::string start;need(static_cast<bool>(std::getline(std::cin,start))&&start=="START","strict fixture START gate");
        std::cout<<"READY edit-copy-test-v1\n"<<std::flush;
        need(argc==3,"usage: structural|seed|read-seed|wal|checkpoint-backup|read-restored private-directory");
        auto work=std::filesystem::canonical(argv[2]);need(std::filesystem::is_directory(work),"private directory");
        const std::string mode=argv[1];if(mode=="structural"){structural(work);indexed_control();directional_update();owner_semantics();}else durable(mode,work);
        std::cout<<"PASS "<<mode<<"\n"<<std::flush;
        // The observer must record exact PASS before permitting exit-time LSan.
        std::string exit_gate;
        need(static_cast<bool>(std::getline(std::cin,exit_gate))&&exit_gate=="EXIT","strict fixture EXIT gate");
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
