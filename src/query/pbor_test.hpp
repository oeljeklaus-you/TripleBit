#pragma once
// Temporary isolated focused witness, not a product change.
#include "triplebit.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <string_view>

namespace triplebit::detail::pbor_test {
constexpr std::size_t none=64, max_groups=8, max_routes=8;
struct Route {
    int strategy=0;
    std::size_t requested=0,reserved=0;
    bool plan=false,profile=false,forced=false;
};
struct Group {
    std::array<char,64> key{};
    std::size_t keylen=0,k=0,cap=0,first=none,second=none;
    std::uint64_t observed_mask=0,selected_mask=0;
    bool selected=false;
    std::array<std::size_t,64> sizes{},order{};
    std::size_t ordered=0,partial_seeds=0,generic_seeds=0;
    std::uint64_t partial_estimates=0,generic_estimates=0,partial_opens=0,generic_opens=0;
};
struct Trace {
    std::array<Route,max_routes> routes{};
    std::array<Group,max_groups> groups{};
    std::size_t nr=0,ng=0,public_calls=0,shapes=0;
    bool overflow=false;
    Group* current=nullptr;
};
inline thread_local Trace* active=nullptr;
struct Capture {
    explicit Capture(Trace& t) {
        if(active)throw std::logic_error("nested PBOR trace capture");
        active=&t;
    }
    ~Capture(){active=nullptr;}
    Capture(const Capture&)=delete;
    Capture& operator=(const Capture&)=delete;
};
inline void public_store() noexcept {if(active)++active->public_calls;}
inline void shape(bool ok) noexcept {if(active&&ok)++active->shapes;}
inline void route(QueryPlan::Strategy strategy,std::size_t requested,std::size_t reserved,
                  bool plan,bool profile,bool forced) noexcept {
    if(!active)return;
    active->current=nullptr;
    if(active->nr==max_routes){active->overflow=true;return;}
    active->routes[active->nr++]={static_cast<int>(strategy),requested,reserved,plan,profile,forced};
}
template<class Groups>
inline void group(std::string_view key,std::size_t k,std::size_t cap,std::size_t first,
                  std::size_t second,std::uint64_t mask,const Groups& groups) noexcept {
    if(!active)return;
    active->current=nullptr;
    if(active->ng==max_groups||key.size()>64||k>64||groups.size()!=k){
        active->overflow=true;return;
    }
    auto& g=active->groups[active->ng++];
    g.keylen=key.size();
    for(std::size_t i=0;i<key.size();++i)g.key[i]=key[i];
    g.k=k;g.cap=cap;g.first=first;g.second=second;g.observed_mask=mask;
    // Only groups visited in this iteration, never read a stale later buffer.
    for(std::size_t i=0;i<k&&(second==none||i<=second);++i)g.sizes[i]=groups[i].size();
    active->current=&g;
}
inline void selected(std::uint64_t mask,const std::array<std::size_t,32>& order,std::size_t n) noexcept {
    if(!active||!active->current)return;
    auto& g=*active->current;
    if(g.selected||n>order.size()){active->overflow=true;return;}
    g.selected=true;g.ordered=n;g.selected_mask=mask;
    for(std::size_t i=0;i<n;++i)g.order[i]=order[i];
}
inline void seed(bool partial) noexcept {
    if(!active||!active->current)return;
    auto& g=*active->current;
    ++(partial?g.partial_seeds:g.generic_seeds);
}
inline void estimate(bool partial) noexcept {
    if(!active||!active->current)return;
    auto& g=*active->current;
    if(g.second!=none)++(partial?g.partial_estimates:g.generic_estimates);
}
inline void open(bool partial) noexcept {
    if(!active||!active->current)return;
    auto& g=*active->current;
    if(g.second!=none)++(partial?g.partial_opens:g.generic_opens);
}
}
