// Private S1 correctness fixture, compiled only with the matching friend overlay.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include "sparql/syntax.hpp"

#include <algorithm>
#include <array>
#include <exception>
#include <iostream>
#include <latch>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <tuple>

namespace {
using triplebit::Store;
using triplebit::Id;
using triplebit::Pair;
using triplebit::detail::Graph;
using triplebit::experimental::MemorySession;
using Triple = std::tuple<std::string,std::string,std::string>;
using Rows = std::set<Triple>;
using Result = std::multiset<std::vector<std::string>>;
void need(bool x,const char* reason) { if(!x) throw std::runtime_error(reason); }
constexpr auto P="<urn:p:touch>", Q="<urn:p:keep>", A="<urn:a>", B="<urn:b>", C="<urn:c>";
constexpr auto NEW="<urn:new:object>", EXTRA="<urn:p:new>";
constexpr std::array<std::size_t,5> sizes{1023,1024,2047,2048,8193};
std::string iri(const char* prefix,std::size_t n) {return "<urn:"+std::string(prefix)+":"+std::to_string(n)+">";}
std::string nt(const Triple& t) {const auto& [s,p,o]=t;return s+" "+p+" "+o+" .\n";}
Rows fixture() {
    Rows rows{{A,P,B},{B,P,C},{B,Q,C},{C,Q,A}};
    for(auto n:sizes) for(std::size_t i=0;i<n;++i)
        rows.emplace(iri("s",i),iri("edge",n),iri("o",n-i));
    need(rows.size()==14339,"fixture cardinality");
    return rows;
}
Store make(const Rows& rows) {
    std::string data;for(const auto& r:rows)data+=nt(r);
    std::istringstream in(data);return Store::build(in);
}
triplebit::Query parse(const std::string& text) {std::istringstream in(text);return triplebit::parse_query(in);}
MemorySession::Staged stage(const Store& store,const std::string& text,bool sharing,std::stop_token stop={}) {
    // All requests below have at most two flat, ground DATA operations,
    // at most one triple per operation and no prefix expansion. The actual
    // lexer charges 64 bytes/byte plus the explicit structure charges.
    constexpr std::size_t max_body=128;
    constexpr std::size_t worst=64*max_body
        + 2*4*sizeof(triplebit::detail::UpdateOperation)
        + 2*4*(sizeof(triplebit::Query::Group)+sizeof(triplebit::Query::Step))
        + 2*2*sizeof(triplebit::detail::UpdateTemplate)
        + 2*(4*sizeof(triplebit::Query::Step)+16*max_body);
    static_assert(worst < 4*1024*1024);
    need(text.size()<=max_body,"fixture update workspace proof");
    std::istringstream in(text);return MemorySession::stage(store,in,stop,sharing);
}
Result select(const Store& store,const std::string& q) {
    Result found;
    store.select(parse(q),[&](const Store::Row& row){std::vector<std::string> v;for(auto term:row)v.emplace_back(term);found.insert(std::move(v));});
    return found;
}
void all(const Store& store,const Rows& rows) {
    Result expected;for(const auto& [s,p,o]:rows)expected.insert({s,p,o});
    need(store.size()==rows.size()&&select(store,"SELECT ?s ?p ?o WHERE { ?s ?p ?o }")==expected,"full RDF bag");
    for(auto n:sizes) {
        const auto predicate=iri("edge",n); Result pairs;
        for(const auto& [s,p,o]:rows)if(p==predicate)pairs.insert({s,o});
        need(select(store,"SELECT ?s ?o WHERE { ?s "+predicate+" ?o }")==pairs,"predicate bag");
        for(auto i:{std::size_t(0),n-1}) {
            const auto s=iri("s",i),o=iri("o",n-i);
            need(store.ask(parse("ASK { "+s+" "+predicate+" "+o+" }")),"boundary ASK");
            need(select(store,"SELECT ?s WHERE { ?s "+predicate+" "+o+" }")==Result{{s}},"reverse bound scan");
            need(select(store,"SELECT ?o WHERE { "+s+" "+predicate+" ?o }")==Result{{o}},"forward bound scan");
        }
    }
    Result join;
    for(const auto& [s,p,m]:rows)if(p==P)
        for(const auto& [s2,p2,o]:rows)if(p2==Q&&m==s2)join.insert({s,o});
    need(select(store,"SELECT ?s ?o WHERE { ?s <urn:p:touch> ?m . ?m <urn:p:keep> ?o }")==join,"join bag");
    need(select(store,"SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")==
         Result{{"\""+std::to_string(rows.size())+"\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},"COUNT exact typed");
    need(!store.ask(parse("ASK { <urn:missing> <urn:p:touch> <urn:b> }")),"negative ASK");
}
}

// Access only the private overlay declarations; never cast away const or
// inspect shared ownership by retaining an additional strong reference.
namespace triplebit::detail {
struct BucketSharingTestAccess {
    using Bucket = Graph::Bucket;
    static const Graph& graph(const Store& s) {return *s.graph_;}
    static bool shared(const Store& s) {
        const auto& g=graph(s);
        for(const auto& [id,slot]:g.buckets_) {
            (void)id;need(std::holds_alternative<Graph::BucketSlot::Shared>(slot.value_)==g.share_buckets_,"slot representation");
        }
        return g.share_buckets_;
    }
    static const Bucket& bucket(const Store& s,std::string_view p) {
        const auto& g=graph(s);return g.buckets_.at(g.lookup(p)).view();
    }
    static std::weak_ptr<const Bucket> weak(const Store& s,std::string_view p) {
        const auto& g=graph(s);const auto& slot=g.buckets_.at(g.lookup(p));
        return std::get<Graph::BucketSlot::Shared>(slot.value_);
    }
    static bool same_graph(const Store& s,const Store& t) {return s.graph_==t.graph_;}
    static void ids(const Store& old,const Store& next) {
        const auto& a=graph(old);const auto& b=graph(next);
        need(b.dictionary_.size()>=a.dictionary_.size(),"dictionary shrank");
        for(std::size_t i=1;i<a.dictionary_.size();++i)
            need(a.dictionary_[i]==b.dictionary_[i]&&b.lookup(a.dictionary_[i])==i,"term ID changed");
    }
    static void directions(const Graph::Direction& x,const Graph::Direction& y,bool distinct) {
        need(x.blocks.size()==y.blocks.size()&&x.index.size()==y.index.size(),"direction structure");
        for(std::size_t i=0;i<x.blocks.size();++i) {
            const auto& a=x.blocks[i];const auto& b=y.blocks[i];
            need(a.size==b.size&&a.min_key==b.min_key&&a.max_key==b.max_key&&a.object_first==b.object_first&&a.bytes==b.bytes&&a.restarts==b.restarts,"compressed block identity");
            if(distinct)need(a.bytes.data()!=b.bytes.data()&&a.restarts.data()!=b.restarts.data(),"inline payload aliases");
            std::size_t offa=0,offb=0;
            for(std::size_t row=0;row<a.size;++row)need(a.decode(offa)==b.decode(offb),"decoded order");
            need(offa==a.bytes.size()&&offb==b.bytes.size(),"block trailing bytes");
        }
        for(std::size_t i=0;i<x.index.size();++i) {
            const auto& a=x.index[i];const auto& b=y.index[i];need(a.count==b.count,"index count");
            for(std::size_t j=0;j<a.count;++j) {
                const auto& u=a.segments[j];const auto& v=b.segments[j];
                need(std::tie(u.last_key,u.first,u.end,u.origin,u.slope,u.intercept,u.min_error,u.max_error)==
                     std::tie(v.last_key,v.first,v.end,v.origin,v.slope,v.intercept,v.min_error,v.max_error),"index segment");
            }
        }
    }
    static void same_bucket(const Store& a,const Store& b,std::string_view p,bool alias) {
        const auto& x=bucket(a,p);const auto& y=bucket(b,p);
        need((&x==&y)==alias&&x.size==y.size,"bucket identity");
        directions(x.so,y.so,!alias);directions(x.os,y.os,!alias);
    }
    static void boundaries(const Store& s) {
        for(auto n:sizes) {
            const auto& b=bucket(s,iri("edge",n));
            need(b.size==n,"boundary bucket size");
            for(const auto* d:{&b.so,&b.os}) {
                need(d->blocks.size()==(n+1023)/1024,"boundary chunk count");
                need(d->index.size()==(d->blocks.size()>=8?2:0),"indexed threshold");
                for(std::size_t i=0;i<d->blocks.size();++i)
                    need(d->blocks[i].size==std::min(std::size_t(1024),n-i*1024),"boundary chunk size");
            }
        }
    }
    static Store private_clone(const Store& s,bool enabled,std::stop_token stop={}) {
        auto copy=std::make_shared<Graph>(graph(s));copy->configure_shared_buckets(enabled,stop);
        return Store(std::move(copy));
    }
    static Store legacy_flag_control(const Store& s) {
        auto copy=std::make_shared<Graph>(graph(s));
        copy->canonical_terms_=false; // Synthetic eligibility flag control only.
        copy->configure_shared_buckets(true,{});
        return Store(std::move(copy));
    }
    static void append(const Store& a,const Store& b,std::string_view t) {
        need(graph(a).lookup(t)==0&&graph(b).lookup(t)>=graph(a).dictionary_.size(),"new term did not append");
    }
};
}

namespace {
using Access=triplebit::detail::BucketSharingTestAccess;
void unchanged(const Store& a,const Store& b,bool alias) {
    Access::same_bucket(a,b,Q,alias);
    for(auto n:sizes)Access::same_bucket(a,b,iri("edge",n),alias);
    Access::boundaries(a);Access::boundaries(b);Access::ids(a,b);
}
struct Gate {std::latch& release;~Gate(){release.count_down();}};
void run() {
    const auto expected=fixture();
    const auto base=make(expected);
    need(!Access::shared(base),"default not inline");all(base,expected);Access::boundaries(base);
    const auto inline_copy=Access::private_clone(base,false);
    need(!Access::shared(inline_copy),"default clone not inline");
    unchanged(base,inline_copy,false);Access::same_bucket(base,inline_copy,P,false);
    const auto promoted=Access::private_clone(base,true);
    need(Access::shared(promoted)&&!Access::shared(base),"promotion changed owner");
    unchanged(base,promoted,false);Access::same_bucket(base,promoted,P,false);
    all(promoted,expected);
    const auto legacy=Access::legacy_flag_control(base);
    need(!Access::shared(legacy),"legacy flag permitted sharing");
    unchanged(base,legacy,false);all(legacy,expected);
    const auto shared_copy=Access::private_clone(promoted,true);
    unchanged(promoted,shared_copy,true);Access::same_bucket(promoted,shared_copy,P,true);

    // First real opt-in stage uses a fresh independent old owner, with no
    // additional strong ref to the subsequently replaced touched bucket.
    Store live=stage(base,"INSERT DATA { <urn:c> <urn:p:touch> <urn:a> . }",true).store;
    Rows before=expected;before.emplace(C,P,A);
    need(Access::shared(live),"opt-in stage did not promote");all(live,before);
    auto touched=Access::weak(live,P);auto kept=Access::weak(live,Q);
    std::latch entered(1),release(1);
    Rows observed;std::exception_ptr error;
    {
        std::jthread reader([pin=live,&entered,&release,&observed,&error]() mutable {
            bool first=true;
            try {
                pin.select(parse("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r) {
                    need(r.size()==3,"reader row");
                    observed.emplace(std::string(r[0]),std::string(r[1]),std::string(r[2]));
                    if(first){first=false;entered.count_down();release.wait();}
                });
                need(!first&&observed.size()==pin.size(),"reader cardinality");
            } catch(...) {error=std::current_exception();if(first)entered.count_down();}
        });
        Gate gate{release};entered.wait();
        auto next=stage(live,"DELETE DATA { <urn:a> <urn:p:touch> <urn:b> . }; INSERT DATA { <urn:a> <urn:p:touch> <urn:new:object> . }",true);
        need(next.changes.deleted==1&&next.changes.inserted==1&&Access::shared(next.store),"touched stage");
        unchanged(live,next.store,true);
        need(&Access::bucket(live,P)!=&Access::bucket(next.store,P),"touched shared pointer reused");
        Access::append(live,next.store,NEW);
        live=std::move(next.store);
        need(!touched.expired()&&!kept.expired(),"old active reader lost bucket");
    } // release reader before join; its captured Store is destroyed on return.
    if(error)std::rethrow_exception(error);
    need(observed==before&&touched.expired()&&!kept.expired(),"reader pin/reclamation");
    Rows after=before;after.erase({A,P,B});after.emplace(A,P,NEW);all(live,after);

    const auto nop=stage(live,"INSERT DATA { <urn:a> <urn:p:touch> <urn:new:object> . }",false);
    need(nop.changes.inserted==0&&nop.changes.deleted==0&&Access::same_graph(live,nop.store)&&Access::shared(nop.store),"duplicate no-op/mode unchanged");
    const auto absent=stage(live,"DELETE DATA { <urn:missing> <urn:p:absent> <urn:missing2> . }",true);
    need(absent.changes.inserted==0&&absent.changes.deleted==0&&Access::same_graph(live,absent.store),"absent delete no-op");
    const auto net=stage(live,"DELETE DATA { <urn:a> <urn:p:touch> <urn:new:object> . }; INSERT DATA { <urn:a> <urn:p:touch> <urn:new:object> . }",true);
    need(net.changes.inserted==1&&net.changes.deleted==1,"net-zero actual operations");
    unchanged(live,net.store,true);Access::same_bucket(live,net.store,P,false);all(net.store,after);
    const auto created=stage(live,"INSERT DATA { <urn:a> <urn:p:new> <urn:new:object> . }",true);
    Rows added=after;added.emplace(A,EXTRA,NEW);
    need(created.changes.inserted==1&&created.changes.deleted==0,"new predicate");
    Access::append(live,created.store,EXTRA);unchanged(live,created.store,true);all(created.store,added);
    const auto erased=stage(created.store,"DELETE DATA { <urn:a> <urn:p:new> <urn:new:object> . }",true);
    need(erased.changes.inserted==0&&erased.changes.deleted==1&&Access::graph(erased.store).eager_count(0,Access::graph(erased.store).lookup(EXTRA),0)==0,"last predicate deletion");
    unchanged(created.store,erased.store,true);all(erased.store,after);

    std::stop_source stop;stop.request_stop();
    bool refused=false;
    try {(void)stage(live,"INSERT DATA { <urn:c> <urn:p:touch> <urn:new:object> . }",true,stop.get_token());}
    catch(const std::runtime_error& e){refused=std::string(e.what())=="query cancelled";}
    need(refused,"pre-cancel");
    refused=false;
    try {(void)Access::private_clone(live,false,stop.get_token());}
    catch(const std::runtime_error& e){refused=std::string(e.what())=="query cancelled";}
    need(refused&&Access::shared(live),"cancelled private materialization changed owner");
    refused=false;
    try{(void)stage(live,"INSERT DATA { <urn:c> <urn:p:touch> <urn:new:object> . }; CLEAR DEFAULT",true);}
    catch(const std::invalid_argument&){refused=true;}
    need(refused,"invalid trailing update");
    {const auto abandoned=stage(live,"INSERT DATA { <urn:c> <urn:p:touch> <urn:new:object> . }",true);
     need(abandoned.changes.inserted==1,"discarded stage");}
    all(live,after);need(Access::shared(live),"failure mutated old mode");
    // SPARQL numeric shorthand 1 is the same RDF term as typed lexical "1".
    // Typed lexical "01" has equal value but is a distinct RDF term; never
    // conflate term identity with numeric value equality.
    const std::string one="\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const std::string zero_one="\"01\"^^<http://www.w3.org/2001/XMLSchema#integer>";
    const Rows numeric{{A,Q,one}};
    const auto number=make(numeric);
    const Result original{{A,Q,one}};
    const Result expanded{{A,Q,one},{A,Q,zero_one}};
    const auto full="SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
    for(bool sharing:{false,true}) {
        const auto alias=stage(number,"INSERT DATA { <urn:a> <urn:p:keep> 1 . }",sharing);
        need(alias.changes.inserted==0&&alias.changes.deleted==0&&
             Access::same_graph(number,alias.store),"numeric shorthand term dedup");
        need(alias.store.size()==1&&select(alias.store,full)==original&&
             select(alias.store,"SELECT ?o WHERE { <urn:a> <urn:p:keep> ?o }")==Result{{one}},
             "numeric shorthand exact RDF");
        const auto distinct=stage(number,"INSERT DATA { <urn:a> <urn:p:keep> \"01\"^^<http://www.w3.org/2001/XMLSchema#integer> . }",sharing);
        need(distinct.changes.inserted==1&&distinct.changes.deleted==0&&
             !Access::same_graph(number,distinct.store)&&Access::shared(distinct.store)==sharing,
             "distinct numeric lexical term insert");
        need(distinct.store.size()==2&&select(distinct.store,full)==expanded&&
             select(distinct.store,"SELECT ?o WHERE { <urn:a> <urn:p:keep> ?o }")==Result{{one},{zero_one}},
             "distinct numeric lexical terms exact RDF");
        need(number.size()==1&&select(number,full)==original&&!Access::shared(number),
             "numeric old snapshot pinned and mode unchanged");
    }
    const auto materialized=Access::private_clone(live,false);
    need(!Access::shared(materialized)&&Access::shared(live),"private inline materialization");
    unchanged(live,materialized,false);Access::same_bucket(live,materialized,P,false);all(materialized,after);
    const auto default_stage=stage(live,"INSERT DATA { <urn:c> <urn:p:touch> <urn:new:object> . }",false);
    Rows final=after;final.emplace(C,P,NEW);
    need(!Access::shared(default_stage.store)&&Access::shared(live),"default real stage must restore inline");
    unchanged(live,default_stage.store,false);all(default_stage.store,final);all(live,after);

    // Independent ownership-only fixture: no other generation can retain Q.
    std::weak_ptr<const Access::Bucket> last;
    {auto owner=Access::private_clone(base,true);last=Access::weak(owner,Q);
     {auto duplicate=Access::private_clone(owner,true);owner=Store();need(!last.expired(),"shared bucket reclaimed too early");}
     need(last.expired(),"last shared bucket leaked");}
}
}
int main() {
    try {
        std::array<char,6> start{};
        need(static_cast<bool>(std::cin.read(start.data(),start.size()))&&std::string_view(start.data(),start.size())=="START\n","expected START");
        std::cout<<"READY bucket-sharing-test-v1\n"<<std::flush;
        run();std::cout<<"PASS S1 exact RDF, bucket sharing, immutable reader and reclamation\n"<<std::flush;
        return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
