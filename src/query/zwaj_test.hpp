#pragma once
// Correctness-only observation; no product API, no allocation in hooks.
#include <array>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <string_view>
#include "triplebit.hpp"

namespace triplebit::detail::zwaj_test {
constexpr std::size_t none=64, max_groups=16, max_routes=16, max_k=64;
struct Route { int strategy=0; std::size_t requested=0,reserved=0; bool merge=false,profile=false,forced=false,group=false; };
struct Group {
    std::array<char,64> key{}; std::size_t keylen=0,k=0,cap=0,first=none,second=none;
    bool peers=false,shape=false,cardinality=false,certify=false;
    std::array<std::size_t,max_k> sizes{};
    std::uint8_t direct=0; // 0 none,1 singleton,2 streamed
    bool generic=false,cleanup=false;
    std::size_t singles=0,prefix=0,tail=0,tail_adv=0,legacy_tail_adv=0;
};
struct Trace {
    std::array<Route,max_routes> routes{};
    std::array<Group,max_groups> groups{};
    std::size_t nr=0,ng=0,public_calls=0,dataset_calls=0,shapes=0;
    bool overflow=false;
};
inline thread_local Trace* active=nullptr;
struct Capture {
    explicit Capture(Trace& t) { if (active) throw std::logic_error("nested ZWAJ trace capture"); active=&t; }
    ~Capture(){active=nullptr;}
    Capture(const Capture&)=delete;
    Capture& operator=(const Capture&)=delete;
};
inline void public_store() noexcept {if(active) ++active->public_calls;}
inline void dataset() noexcept {if(active) ++active->dataset_calls;}
inline void route(QueryPlan::Strategy strategy,std::size_t requested,std::size_t reserved,bool profile,bool forced,bool group) noexcept {
    if(!active)return;
    if(active->nr==max_routes){active->overflow=true;return;}
    active->routes[active->nr++]={static_cast<int>(strategy),requested,reserved,strategy==QueryPlan::Strategy::MergeJoin,profile,forced,group};
}
template<class Groups>
inline Group* group(std::string_view key,std::size_t k,std::size_t cap,std::size_t first,std::size_t second,bool peers,bool shape,const Groups& groups) noexcept {
    if(!active)return nullptr;
    if(active->ng==max_groups||key.size()>64||k>max_k||groups.size()!=k){active->overflow=true;return nullptr;}
    auto& g=active->groups[active->ng++];
    g.keylen=key.size();for(std::size_t i=0;i<key.size();++i)g.key[i]=key[i];
    g.k=k;g.cap=cap;g.first=first;g.second=second;g.peers=peers;g.shape=shape;
    // A second overflow leaves later groups stale: never read them.
    if(peers)for(std::size_t i=0;i<k;++i)g.sizes[i]=groups[i].size();
    return &g;
}
inline void cardinality(Group* g) noexcept {if(g)g->cardinality=true;}
inline void certify(Group* g,bool ok) noexcept {if(g){g->certify=true;if(ok&&active)++active->shapes;}}
inline void validate(Group* g) noexcept {if(g)g->shape=true;}
inline void admitted(Group* g,bool streamed) noexcept {if(g)g->direct=streamed?2:1;}
inline void single(Group* g) noexcept {if(g)++g->singles;}
inline void direct_row(Group* g,bool tail) noexcept {if(g){if(tail)++g->tail;else ++g->prefix;}}
inline void advance(Group* g) noexcept {if(g)++g->tail_adv;}
inline void legacy_advance(Group* g) noexcept {if(g)++g->legacy_tail_adv;}
inline void cleanup(Group* g,bool valid) noexcept {if(g){g->cleanup=valid;if(!valid&&active)active->overflow=true;}}
inline void generic(Group* g) noexcept {if(g)g->generic=true;}
}
