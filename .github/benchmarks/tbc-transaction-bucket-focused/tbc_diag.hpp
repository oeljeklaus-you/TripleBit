#pragma once
#include "storage/graph.hpp"
#include <array>
#include <cstdint>
#include <map>
#include <set>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
namespace triplebit::detail {
struct TbcDiagnostic {
    using Row=std::array<std::string,3>;
    using Bag=std::set<Row>;
    enum class Fault { None, Callback, Encode, Cancel, Rebuild };
    struct Injected:std::runtime_error {Injected():std::runtime_error("TBC injected private fault"){}};
    struct Trace {
        const Graph* old=nullptr;Graph* next=nullptr;
        std::stop_source* stop=nullptr;
        Fault fault=Fault::None;
        bool admitted=false,entered=false,finished=false,fired=false,noop=false;
        bool helper_active=false;
        unsigned helper_calls=0,helper_declines=0;
        unsigned started=0,completed=0,decodes=0,encodes=0,encoded=0,rebuilds=0;
        std::uint64_t decoded_rows=0;
        std::array<std::uint64_t,40> changes{};
        std::array<Store::Edit,40> actions{};
    };
    static inline thread_local Trace* active=nullptr;
    static void need(bool ok,const char* why){if(!ok)throw std::logic_error(why);}
    static const Graph& graph(const Store& s){return *s.graph_;}
    struct Arm {
        Trace& t;explicit Arm(Trace& x):t(x){need(!active,"TBC arm nesting");active=&t;}
        ~Arm(){active=nullptr;}
        Arm(const Arm&)=delete;Arm& operator=(const Arm&)=delete;
    };
    struct Helper {
        Trace* t=nullptr;
        explicit Helper(const Graph& old){
            if(active){t=active;need(t->old==&old&&!t->helper_active&&!t->entered&&!t->next&&!t->helper_calls,"TBC exact isolated helper entry");t->helper_active=true;++t->helper_calls;}
        }
        void decline(){if(t){need(t->helper_active&&!t->entered&&!t->next&&!t->helper_declines,"TBC pre-clone helper decline");++t->helper_declines;}}
        ~Helper(){if(t)t->helper_active=false;}
        Helper(const Helper&)=delete;Helper& operator=(const Helper&)=delete;
    };
    struct Lease {
        Trace* t=nullptr;
        Lease(const Graph& old,Graph& next,bool admitted){
            if(active){t=active;need(t->old==&old&&!t->entered&&!t->next&& &old!=&next,"TBC exact private lease");need(admitted?(t->helper_active&&t->helper_calls==1&&!t->helper_declines):(!t->helper_active&&t->helper_calls==t->helper_declines),"TBC helper/clone isolation");t->next=&next;t->entered=true;t->admitted=admitted;}
        }
        ~Lease(){if(t)t->next=nullptr;}
        Lease(const Lease&)=delete;Lease& operator=(const Lease&)=delete;
    };
    static Trace* for_graph(const Graph& g){return active&&active->next==&g?active:nullptr;}
    static void inject(Trace& t,Fault fault){
        if(t.fault==fault){t.fired=true;throw Injected{};}
    }
    static void before(const Graph& g,Store::Edit edit){
        if(auto* t=for_graph(g)){
            need(t->started==t->completed&&t->started<t->actions.size(),"TBC exact callback begin");
            t->actions[t->started++]=edit;
            if(t->started==2){
                inject(*t,Fault::Callback);
                if(t->fault==Fault::Cancel){need(t->stop&&t->stop->request_stop(),"TBC exact cancellation request");t->fired=true;}
            }
        }
    }
    static void done(const Graph& g,Store::Edit edit,std::uint64_t changes){
        if(auto* t=for_graph(g)){need(t->started==t->completed+1&&t->actions[t->completed]==edit,"TBC exact callback completion");t->changes[t->completed++]=changes;}
    }
    static void decode(const Graph& g,std::uint64_t rows){
        if(auto* t=for_graph(g)){need(rows>0,"TBC full nonempty bucket");++t->decodes;t->decoded_rows+=rows;}
    }
    static void encode(){
        if(active&&active->next){++active->encodes;inject(*active,Fault::Encode);}
    }
    static void encoded(){
        if(active&&active->next){need(active->encodes==active->encoded+1,"TBC exact encoded completion");++active->encoded;}
    }
    static void rebuild(const Graph& g){
        if(auto* t=for_graph(g)){need(!t->rebuilds,"TBC one authoritative rebuild");++t->rebuilds;inject(*t,Fault::Rebuild);}
    }
    static void finish(const Graph& g,bool noop){
        if(auto* t=for_graph(g)){need(!t->finished&&t->started==t->completed,"TBC exact stage finish");t->finished=true;t->noop=noop;}
    }
    static void verify(const Store& store,const Bag& bag){
        const auto& g=graph(store);need(g.size()==bag.size(),"TBC exact graph cardinality");
        for(unsigned direction:{0U,2U}){
            std::map<Id,std::map<Id,Id>> expected;
            for(const auto& row:bag){
                const auto endpoint=g.lookup(row[direction]),predicate=g.lookup(row[1]);
                need(endpoint&&predicate,"TBC exact lexical ID");++expected[endpoint][predicate];
            }
            const auto& index=direction?g.incoming_:g.outgoing_;
            need(index.size()==expected.size(),"TBC exact posting endpoint count");
            for(const auto& [endpoint,groups]:expected){
                const auto pos=index.find(endpoint);need(pos!=index.end(),"TBC exact posting endpoint");
                const auto& posting=pos->second;need(posting.size()==groups.size(),"TBC exact posting predicate count");
                std::uint64_t total=0;
                for(const auto& [predicate,count]:groups){need(posting.degree(predicate)==count,"TBC exact posting degree");total+=count;}
                need(posting.total==total,"TBC exact posting total");
            }
        }
    }
};
}
