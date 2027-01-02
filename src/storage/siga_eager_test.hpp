#pragma once
// Isolated test-only observation of exact eager posting product stages.
#include "graph.hpp"
#include "sparql/syntax.hpp"
#include <algorithm>
#include <array>
#include <limits>
#include <map>
#include <new>
#include <set>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace triplebit::detail {
struct SigaEagerTest {
    using Key=std::array<Id,3>; // predicate, subject, object
    using Row=std::array<std::string,3>;
    using Bag=std::set<Row>;
    using Event=std::pair<Store::Edit,Key>;
    enum class Fault { None, BeforeWitness, Witness, Mutation, MapAllocation, Seal, AfterIndex, BeforePublish, CancelIndex };
    struct Injected final : std::runtime_error { Injected():std::runtime_error("SIGA eager exact injected fault"){} };
    static void need(bool x,const char* msg){if(!x)throw std::logic_error(msg);}
    // Bounded diagnostic-only route marks; no product allocation or clocks.
    using Route=std::array<std::size_t,8>; // helper, term, high, semantic9, probes, unknown, private, generic
    static inline thread_local Route* route_active=nullptr;
    static void mark(std::size_t i){
        if(!route_active)return;
        need(i<6,"SIGA exact route mark");
        auto& n=(*route_active)[i];++n;
        need(n<=(i==4?16u:1u),"SIGA bounded route mark");
    }
    static void clone(bool admitted){
        if(!route_active)return;
        auto& r=*route_active;
        need(!r[6]&&!r[7],"SIGA never clone/fallback twice");
        ++r[admitted?6:7];
        need(!admitted||(r[0]==1&&!r[1]&&!r[2]&&!r[3]),"SIGA private clone after exact admitted route");
    }
    struct RouteArm {
        explicit RouteArm(Route& r){need(!route_active&&r==Route{},"SIGA exact route arm");route_active=&r;}
        ~RouteArm(){route_active=nullptr;}
        RouteArm(const RouteArm&)=delete;RouteArm& operator=(const RouteArm&)=delete;
    };
    struct Trace {
        Route route{};
        const Store* expected=nullptr;
        const Bag* desired=nullptr;
        const Graph* before=nullptr;
        Graph* next=nullptr;
        std::stop_source* cancel=nullptr;
        Fault fault=Fault::None;
        std::vector<Event> events;
        std::size_t callbacks=0,witnesses=0,groups=0,mutations=0,attempts=0,selected=0,projected=0,
            rebuild_start=0,rebuilt=0,so_rows=0,os_rows=0,copied_so=0,copied_os=0,sealed_so=0,sealed_os=0,
            verified=0;
        bool entered=false,admitted=false,finished=false,noop=false,fired=false;
    };
    static inline thread_local Trace* active=nullptr;
    static const Graph& graph(const Store& s){return *s.graph_;}
    static Key key(const Graph& g,const Row& row){
        const auto s=g.lookup(row[0]),p=g.lookup(row[1]),o=g.lookup(row[2]);
        need(s&&p&&o&&g.term(s)==row[0]&&g.term(p)==row[1]&&g.term(o)==row[2],"SIGA exact lexical dictionary IDs");
        return {p,s,o};
    }
    static void verify_maps(const Graph& g,const Bag& rows){
        need(!g.on_disk()&&rows.size()==g.size(),"SIGA exact eager size");
        using Counts=std::map<Id,std::map<Id,Id>>;
        Counts wanted[2];
        for(const auto& row:rows){
            const auto k=key(g,row);
            ++wanted[0][k[1]][k[0]];++wanted[1][k[2]][k[0]];
        }
        for(unsigned d=0;d<2;++d){
            const auto& map=d?g.incoming_:g.outgoing_;
            need(map.size()==wanted[d].size(),"SIGA complete endpoint-map cardinality");
            for(const auto& [id,counts]:wanted[d]){
                const auto* actual=g.posting(map,id);need(actual!=nullptr,"SIGA complete exact endpoint membership");
                Graph::Posting expected;
                Graph::Posting::Iterator it;
                for(const auto& [p,n]:counts){
                    expected.entries.emplace_back(p,n);expected.total+=n;
                    need(actual->degree(p)==n&&it.next(*actual)==p,"SIGA exact predicate degree and iterator");
                }
                need(it.next(*actual)==0&&actual->total==expected.total&&actual->size()==counts.size(),"SIGA exact endpoint total and rank exhaustion");
                expected.seal();
                need(actual->entries==expected.entries&&actual->bits==expected.bits&&actual->counts==expected.counts&&
                    actual->first_group==expected.first_group,"SIGA complete canonical raw sealed equality");
            }
        }
    }
    struct Arm {
        RouteArm route;
        explicit Arm(Trace& a):route(a.route){need(!active&&a.expected&&a.desired&&a.cancel&&!a.entered&&!a.next,"SIGA exact arm");active=&a;}
        ~Arm(){active=nullptr;}
        Arm(const Arm&)=delete;Arm& operator=(const Arm&)=delete;
    };
    struct Lease {
        Trace* t=nullptr;
        Lease(const Store& current,const Graph& base,Graph& next,bool admitted){
            if(!active)return;
            auto& a=*active;need(a.expected==&current&&!a.entered&&&base!=&next&&a.next==nullptr&&next.size()==base.size(),
                "SIGA bound private Graph");
            a.before=&base;a.next=&next;a.entered=true;a.admitted=admitted;t=&a;
        }
        ~Lease(){if(t)t->next=nullptr;}
        Lease(const Lease&)=delete;Lease& operator=(const Lease&)=delete;
    };
    static Trace* trace(const Graph& g){return active&&active->next==&g?active:nullptr;}
    static void inject(Trace& t,Fault f){
        if(t.fault!=f)return;
        need(!t.fired,"SIGA single injected fault");t.fired=true;
        if(f==Fault::MapAllocation)throw std::bad_alloc{};
        if(f==Fault::CancelIndex){t.cancel->request_stop();return;}
        throw Injected{};
    }
    static void before_witness(Graph& g){if(auto* t=trace(g))inject(*t,Fault::BeforeWitness);}
    static void callback(Graph& g){if(auto* t=trace(g))++t->callbacks;}
    static void witness(Graph& g,const Graph::TripleGroups& groups){
        if(auto* t=trace(g)){++t->witnesses;t->groups+=groups.size();inject(*t,Fault::Witness);}
    }
    static void group(Graph& g,Id predicate,Store::Edit edit,const std::vector<Pair>& changes,const std::vector<Pair>& old,
                      const std::vector<Pair>& merged){
        if(auto* t=trace(g)){
            const bool insert=edit==Store::Edit::Insert;
            const auto before=t->events.size();
            for(auto [s,o]:changes){
                const bool present=std::binary_search(old.begin(),old.end(),Pair{s,o});
                if(present!=insert){
                    need(t->events.size()<128,"SIGA bounded actual semantic events");
                    t->events.push_back({edit,{predicate,s,o}});
                }
            }
            need(t->events.size()-before==(insert?merged.size()-old.size():old.size()-merged.size()),"SIGA exact authoritative group delta");
        }
    }
    static void mutated(Graph& g){if(auto* t=trace(g)){++t->mutations;inject(*t,Fault::Mutation);}}
    static void allocation(Graph& g){if(auto* t=trace(g))inject(*t,Fault::MapAllocation);}
    static void seal(Graph& g){if(auto* t=trace(g))inject(*t,Fault::Seal);}
    static void attempt(Graph& g){if(auto* t=trace(g))++t->attempts;}
    static void select_projection(Graph& g){if(auto* t=trace(g))++t->selected;}
    static void copy(Graph& g,bool incoming){if(auto* t=trace(g))++(incoming?t->copied_os:t->copied_so);}
    static void touched_seal(Graph& g,bool incoming){if(auto* t=trace(g)){++(incoming?t->sealed_os:t->sealed_so);inject(*t,Fault::Seal);}}
    static void rebuild_begin(Graph& g){if(auto* t=trace(g))++t->rebuild_start;}
    static void rebuild_block(Graph& g,bool outgoing,std::size_t n){if(auto* t=trace(g))(outgoing?t->so_rows:t->os_rows)+=n;}
    static void index_done(Graph& g,bool projection){
        if(auto* t=trace(g)){
            ++(projection?t->projected:t->rebuilt);
            verify_maps(g,*t->desired);++t->verified;
            inject(*t,Fault::AfterIndex);inject(*t,Fault::CancelIndex);
        }
    }
    static void result(Graph& g,const Store::UpdateResult& result){
        if(auto* t=trace(g)){
            auto ins=std::count_if(t->events.begin(),t->events.end(),[](const auto& e){return e.first==Store::Edit::Insert;});
            need(result.inserted==std::uint64_t(ins)&&result.deleted==t->events.size()-std::size_t(ins),"SIGA exact result vs actual semantic events");
            if(!result.inserted&&!result.deleted){t->noop=true;t->finished=true;}
        }
    }
    static void before_publish(Graph& g){if(auto* t=trace(g)){need(t->verified==1,"SIGA index complete before publication");inject(*t,Fault::BeforePublish);t->finished=true;}}
};
} // namespace triplebit::detail
